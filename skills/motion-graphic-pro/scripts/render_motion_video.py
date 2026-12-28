#!/usr/bin/env python3
"""
Universal 60fps Cinema Motion Video Renderer (1080x1920 9:16 or custom WxH).
Accepts ANY ordered list of 2+ images and applies the signature fast-paced
transition suite with 19-21 sample optical shutter blur, CIE-Lab adaptive grading,
Lanczos-4 upscaling, zero-pop boundary math, and beat-synced soundtrack.

Usage:
  python3 render_motion_video.py \
    --images 1.png 2.png 3.png 4.png 5.png 6.png \
    --output video_motion_pro.mp4 \
    --preset architectural
"""

import argparse
import math
import os
import subprocess
import sys
import tempfile
import time
from multiprocessing import Pool, cpu_count
import cv2
import numpy as np

# Worker globals (initialized once per worker process)
G_CFG = {}
G_IMAGES = []
G_VIGNETTE = None
G_DIAG_BASE = None
G_DIAG_STAGGER = None
G_H_STRIPS = {}
G_V_STRIPS = {}


def clamp01(x):
    return 0.0 if x <= 0.0 else (1.0 if x >= 1.0 else x)


def ease_out_quint(t):
    t = clamp01(t)
    return 1.0 - (1.0 - t) ** 5


def ease_out_quart(t):
    t = clamp01(t)
    return 1.0 - (1.0 - t) ** 4


def ease_out_expo(t, k=9.0):
    t = clamp01(t)
    if t >= 1.0:
        return 1.0
    return (1.0 - math.pow(2.0, -k * t)) / (1.0 - math.pow(2.0, -k))


def ease_in_out_whip(t):
    t = clamp01(t)
    if t < 0.5:
        return 0.5 * ((2.0 * t) ** 4.2)
    return 1.0 - 0.5 * ((2.0 * (1.0 - t)) ** 4.2)


def smoothstep(t):
    t = clamp01(t)
    return t * t * (3.0 - 2.0 * t)


def grade_image(bgr, preset="architectural", was_upscaled=False):
    presets = {
        "architectural": (0.18, 1.07, 0.14, 1.24),
        "indoor":        (0.09, 1.04, 0.10, 1.18),
        "vibrant":       (0.10, 1.04, 0.11, 1.20),
    }
    clahe_a, sat_b, cont_a, sharp_a = presets.get(preset, presets["architectural"])

    if was_upscaled:
        bgr = cv2.bilateralFilter(bgr, d=5, sigmaColor=12, sigmaSpace=12)

    lab = cv2.cvtColor(bgr, cv2.COLOR_BGR2LAB)
    l_ch, a_ch, b_ch = cv2.split(lab)
    clahe = cv2.createCLAHE(clipLimit=1.7, tileGridSize=(8, 8))
    l_eq = clahe.apply(l_ch)
    l_blend = cv2.addWeighted(l_ch, 1.0 - clahe_a, l_eq, clahe_a, 0)
    graded = cv2.cvtColor(cv2.merge([l_blend, a_ch, b_ch]), cv2.COLOR_LAB2BGR)

    x = np.linspace(0.0, 1.0, 256, dtype=np.float32)
    s_curve = x - cont_a * np.sin(2.0 * np.pi * x) / (2.0 * np.pi) * 2.2
    graded = cv2.LUT(graded, np.clip(s_curve * 255.0, 0, 255).astype(np.uint8))

    hsv = cv2.cvtColor(graded, cv2.COLOR_BGR2HSV).astype(np.float32)
    hsv[:, :, 1] = np.clip(hsv[:, :, 1] * sat_b, 0, 255)
    graded = cv2.cvtColor(hsv.astype(np.uint8), cv2.COLOR_HSV2BGR)

    blur = cv2.GaussianBlur(graded, (0, 0), sigmaX=1.15)
    graded = cv2.addWeighted(graded, sharp_a, blur, -(sharp_a - 1.0), 0)
    return graded


def load_fit_image(path, w, h, preset):
    img = cv2.imread(path, cv2.IMREAD_COLOR)
    if img is None:
        raise FileNotFoundError(f"Cannot read image: {path}")
    ih, iw = img.shape[:2]
    # Center-crop to exact target aspect ratio before clean resize
    target_ar = w / h
    src_ar = iw / ih
    if abs(src_ar - target_ar) > 1e-3:
        if src_ar > target_ar:
            new_w = int(round(ih * target_ar))
            x0 = (iw - new_w) // 2
            img = img[:, x0:x0 + new_w]
        else:
            new_h = int(round(iw / target_ar))
            y0 = (ih - new_h) // 2
            img = img[y0:y0 + new_h, :]
    was_upscaled = (img.shape[1] < w or img.shape[0] < h)
    if img.shape[1] != w or img.shape[0] != h:
        interp = cv2.INTER_LANCZOS4 if was_upscaled else cv2.INTER_AREA
        img = cv2.resize(img, (w, h), interpolation=interp)
    return grade_image(img, preset=preset, was_upscaled=was_upscaled)


def build_h_strip(img_l, img_r, w, h):
    strip = np.zeros((h, w * 2, 3), dtype=np.uint8)
    strip[:, :w] = img_l
    strip[:, w:] = img_r
    seam = 20
    ramp = np.linspace(0.0, 1.0, seam * 2, dtype=np.float32)[None, :, None]
    blend = img_l[:, w - seam * 2:w].astype(np.float32) * (1.0 - ramp) + img_r[:, :seam * 2].astype(np.float32) * ramp
    strip[:, w - seam:w + seam] = np.clip(blend, 0, 255).astype(np.uint8)
    return strip


def build_v_strip(img_t, img_b, w, h):
    strip = np.zeros((h * 2, w, 3), dtype=np.uint8)
    strip[:h, :] = img_t
    strip[h:, :] = img_b
    seam = 24
    ramp = np.linspace(0.0, 1.0, seam * 2, dtype=np.float32)[:, None, None]
    blend = img_t[h - seam * 2:h, :].astype(np.float32) * (1.0 - ramp) + img_b[:seam * 2, :].astype(np.float32) * ramp
    strip[h - seam:h + seam, :] = np.clip(blend, 0, 255).astype(np.uint8)
    return strip


def assign_transitions(n_clips):
    """
    Choose signature transition sequence for N clips:
    Always finishes with hero 'spin_zoom' into the final clip!
    For 3 clips -> ['whip_h', 'spin_zoom']
    For 6 clips -> ['hyper_zoom', 'whip_h', 'diag_blade', 'whip_v', 'spin_zoom']
    """
    n_trans = n_clips - 1
    if n_trans <= 0:
        return []
    if n_trans == 1:
        return ["spin_zoom"]
    if n_trans == 2:
        return ["whip_h", "spin_zoom"]
    cycle = ["hyper_zoom", "whip_h", "diag_blade", "whip_v"]
    seq = [cycle[i % len(cycle)] for i in range(n_trans - 1)]
    seq.append("spin_zoom")
    return seq


def init_worker(cfg):
    global G_CFG, G_IMAGES, G_VIGNETTE, G_DIAG_BASE, G_DIAG_STAGGER, G_H_STRIPS, G_V_STRIPS
    cv2.setNumThreads(1)
    G_CFG = cfg
    w, h = cfg["w"], cfg["h"]
    G_IMAGES = [load_fit_image(p, w, h, cfg["preset"]) for p in cfg["images"]]

    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    nx = (xx - w * 0.5) / (w * 0.5)
    ny = (yy - h * 0.5) / (h * 0.5)
    r2 = nx * nx * 0.75 + ny * ny * 0.85
    G_VIGNETTE = (1.0 - 0.12 * np.clip((r2 - 0.36) / 1.15, 0.0, 1.0) ** 1.6)[:, :, None].astype(np.float32)

    theta = math.radians(38.0)
    proj = (xx / w) * math.cos(theta) + (1.0 - yy / h) * math.sin(theta)
    G_DIAG_BASE = ((proj - proj.min()) / (proj.max() - proj.min() + 1e-6)).astype(np.float32)
    perp = -(xx / w) * math.sin(theta) + (1.0 - yy / h) * math.cos(theta)
    perp_n = (perp - perp.min()) / (perp.max() - perp.min() + 1e-6)
    G_DIAG_STAGGER = (np.floor(perp_n * 4.0).clip(0, 3) * 0.055).astype(np.float32)

    G_H_STRIPS = {}
    G_V_STRIPS = {}
    for t_idx, t_kind in enumerate(cfg["transitions"]):
        if t_kind == "whip_h":
            G_H_STRIPS[t_idx] = build_h_strip(G_IMAGES[t_idx], G_IMAGES[t_idx + 1], w, h)
        elif t_kind == "whip_v":
            G_V_STRIPS[t_idx] = build_v_strip(G_IMAGES[t_idx], G_IMAGES[t_idx + 1], w, h)


def warp_cam(img, s, tx, ty, rot, w, h):
    M = cv2.getRotationMatrix2D((w * 0.5, h * 0.5), rot, s)
    M[0, 2] += tx
    M[1, 2] += ty
    return cv2.warpAffine(img, M, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT_101)


def sample_shutter(pose_fn, img, f_c, span, n_samp, w, h, bias=0.0):
    if n_samp <= 1 or span <= 0.01:
        s, tx, ty, rot = pose_fn(f_c)
        return warp_cam(img, s, tx, ty, rot, w, h).astype(np.float32)
    offsets = np.linspace((-0.5 + bias) * span, (0.5 + bias) * span, n_samp)
    weights = 0.5 + 0.5 * np.cos(0.9 * np.pi * np.linspace(-1.0, 1.0, n_samp))
    weights /= np.sum(weights)
    acc = np.zeros((h, w, 3), dtype=np.float32)
    for dt, wt in zip(offsets, weights):
        s, tx, ty, rot = pose_fn(f_c + dt)
        acc += warp_cam(img, s, tx, ty, rot, w, h).astype(np.float32) * float(wt)
    return acc


def chromatic_split(frame, strength, mode, w, h):
    if strength <= 0.001:
        return frame
    b, g, r = cv2.split(frame)
    if mode == "radial":
        ds = 0.020 * strength
        Mr = cv2.getRotationMatrix2D((w * 0.5, h * 0.5), 0.0, 1.0 + ds)
        Mb = cv2.getRotationMatrix2D((w * 0.5, h * 0.5), 0.0, 1.0 - ds)
    elif mode == "horizontal":
        dx = 14.0 * strength
        Mr = np.float32([[1, 0, +dx], [0, 1, 0]])
        Mb = np.float32([[1, 0, -dx], [0, 1, 0]])
    else:
        dy = 15.0 * strength
        Mr = np.float32([[1, 0, 0], [0, 1, -dy]])
        Mb = np.float32([[1, 0, 0], [0, 1, +dy]])
    r = cv2.warpAffine(r, Mr, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT_101)
    b = cv2.warpAffine(b, Mb, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT_101)
    return cv2.merge([b, g, r])


def optical_flash(frame, intensity, color_bgr=(255.0, 245.0, 230.0)):
    if intensity <= 0.001:
        return frame
    glow = np.array(color_bgr, dtype=np.float32)[None, None, :]
    return frame + (255.0 - frame) * (intensity * 0.65) * (glow / 255.0)


def anamorphic_streak(frame, u, intensity, w, h):
    if intensity <= 0.001:
        return frame
    yy = np.arange(h, dtype=np.float32)
    yc = h * (0.44 + 0.06 * math.sin(u * math.pi))
    yp = np.exp(-0.5 * ((yy - yc) / (h * 0.075)) ** 2)
    yk = np.exp(-0.5 * ((yy - yc) / (h * 0.012)) ** 2)
    xx = np.arange(w, dtype=np.float32)
    xc = w * (1.25 - 1.50 * u)
    xp = np.exp(-0.5 * ((xx - xc) / (w * 0.33)) ** 2)
    mw = (yp[:, None] * xp[None, :])[:, :, None]
    mk = (yk[:, None] * xp[None, :])[:, :, None]
    tw = np.array([255.0, 225.0, 175.0], dtype=np.float32)[None, None, :]
    tk = np.array([255.0, 250.0, 240.0], dtype=np.float32)[None, None, :]
    return frame + (mw * tw * 0.42 + mk * tk * 0.58) * intensity


def clip_pose(clip_idx, f):
    """Unified zero-pop camera curve for clip `clip_idx` evaluated at global frame `f`."""
    cf = G_CFG["clip_frames"]
    n_clips = len(G_IMAGES)
    trans = G_CFG["transitions"]
    safe = G_CFG["safe_framing"]
    f0 = clip_idx * cf
    f1 = f0 + (G_CFG["finale_frames"] if clip_idx == n_clips - 1 else cf)
    local_f = f - f0
    span_f = f1 - f0

    in_kind = trans[clip_idx - 1] if clip_idx > 0 else "intro"
    out_kind = trans[clip_idx] if clip_idx < n_clips - 1 else "outro"

    s_base = 1.02 if safe else 1.04
    s_drift = 0.04 if safe else 0.065

    # Entry ramp
    if in_kind == "intro" and local_f <= 26.0:
        e = ease_out_expo(local_f / 26.0, 9.0)
        return (1.35 + (s_base - 1.35) * e, -16.0 * (1.0 - e), 54.0 * (1.0 - e), -3.6 * (1.0 - e))
    if in_kind == "hyper_zoom" and local_f <= 22.0:
        u = clamp01(local_f / 22.0)
        e = ease_out_expo(u, 15.0)
        er = ease_out_quint(u)
        return (0.76 + (s_base - 0.76) * e, 12.0 * er, 0.0, -5.4 * (1.0 - er))
    if in_kind == "spin_zoom" and local_f <= 28.0:
        u = clamp01(local_f / 28.0)
        e = ease_out_quint(u)
        return (1.54 + (s_base - 1.54) * e, 0.0, 12.0 * (1.0 - e), -24.0 * (1.0 - e))
    if in_kind == "diag_blade" and local_f <= 18.0:
        u = clamp01((local_f + 18.0) / 36.0)
        e = ease_out_quart(u)
        return (1.22 + (s_base - 1.22) * e, -36.0 * (1.0 - e), 40.0 * (1.0 - e), -1.6 * (1.0 - e))

    # Exit ramp (only for hyper_zoom / spin_zoom; whips & diag_blade handle their own blending)
    if out_kind == "hyper_zoom" and f >= f1 - 16.0:
        u = max(0.0, (f - (f1 - 16.0)) / 16.0)
        e = u ** 3.5
        return (s_base + s_drift + 1.45 * e, 0.0, -14.0 - 48.0 * e, 5.2 * e)
    if out_kind == "spin_zoom" and f >= f1 - 16.0:
        u = max(0.0, (f - (f1 - 16.0)) / 16.0)
        e = u ** 3.5
        return (s_base + s_drift + 0.92 * e, 0.0, -10.0 * max(0.0, 1.0 - e), 26.0 * e)

    # Living steady drift between entry & exit (smooth zero-pop endpoints!)
    t_start = 26.0 if in_kind == "intro" else (22.0 if in_kind == "hyper_zoom" else (28.0 if in_kind == "spin_zoom" else (18.0 if in_kind == "diag_blade" else 16.0)))
    t_end = span_f - (0.0 if out_kind == "outro" else (18.0 if out_kind == "diag_blade" else 16.0))
    u = clamp01((local_f - t_start) / max(1.0, t_end - t_start))
    e_u = (1.0 - (1.0 - u) ** 1.35) if out_kind == "outro" else u
    s = s_base + s_drift * e_u
    tx = (12.0 * (1.0 - smoothstep(u))) if in_kind == "hyper_zoom" else (10.0 * math.sin(u * math.pi) if not safe else 0.0)
    ty = 0.0 if (safe or out_kind == "outro") else (-14.0 * smoothstep(u))
    return (s, tx, ty, 0.0)


def render_frame(f):
    w, h = G_CFG["w"], G_CFG["h"]
    cf = G_CFG["clip_frames"]
    total_f = G_CFG["total_frames"]
    trans = G_CFG["transitions"]
    n_clips = len(G_IMAGES)
    ff = float(f)

    # Check if frame falls inside a strip/blade transition window centered on any cut beat
    for t_idx, t_kind in enumerate(trans):
        cut_f = (t_idx + 1) * cf
        if t_kind == "whip_h" and (cut_f - 16) <= f < (cut_f + 16):
            u = clamp01((ff - (cut_f - 16.0)) / 32.0)
            bell = math.sin(math.pi * u)
            n_samp = 19 if bell > 0.35 else (11 if bell > 0.12 else 5)
            span = 1.15 * (0.25 + 0.75 * bell)
            offsets = np.linspace(-0.5 * span, 0.5 * span, n_samp)
            weights = 0.5 + 0.5 * np.cos(0.9 * np.pi * np.linspace(-1.0, 1.0, n_samp))
            weights /= np.sum(weights)
            s0, tx0, ty0, _ = clip_pose(t_idx, cut_f - 16.0)
            s1, tx1, ty1, _ = clip_pose(t_idx + 1, cut_f + 16.0)
            scx0, scy0 = w * 0.5 - tx0 / s0, h * 0.5 - ty0 / s0
            scx1, scy1 = w * 1.5 - tx1 / s1, h * 0.5 - ty1 / s1
            acc = np.zeros((h, w, 3), dtype=np.float32)
            strip = G_H_STRIPS[t_idx]
            for dt, wt in zip(offsets, weights):
                uu = clamp01((ff + dt - (cut_f - 16.0)) / 32.0)
                ee = ease_in_out_whip(uu)
                bb = math.sin(math.pi * uu)
                sc = (s0 * (1.0 - ee) + s1 * ee) - 0.042 * (bb ** 1.6)
                rot = -2.6 * (bb ** 1.4)
                cx = scx0 * (1.0 - ee) + scx1 * ee
                cy = scy0 * (1.0 - ee) + scy1 * ee
                M = cv2.getRotationMatrix2D((cx, cy), rot, sc)
                M[0, 2] += w * 0.5 - cx
                M[1, 2] += h * 0.5 - cy
                acc += cv2.warpAffine(strip, M, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT_101).astype(np.float32) * float(wt)
            frame = chromatic_split(acc, 0.62 * (bell ** 2.2), "horizontal", w, h)
            frame = anamorphic_streak(frame, u, 0.58 * (bell ** 2.0), w, h)
            break

        elif t_kind == "whip_v" and (cut_f - 16) <= f < (cut_f + 16):
            u = clamp01((ff - (cut_f - 16.0)) / 32.0)
            bell = math.sin(math.pi * u)
            n_samp = 19 if bell > 0.35 else (11 if bell > 0.12 else 5)
            span = 1.15 * (0.25 + 0.75 * bell)
            offsets = np.linspace(-0.5 * span, 0.5 * span, n_samp)
            weights = 0.5 + 0.5 * np.cos(0.9 * np.pi * np.linspace(-1.0, 1.0, n_samp))
            weights /= np.sum(weights)
            s0, tx0, ty0, _ = clip_pose(t_idx, cut_f - 16.0)
            s1, tx1, ty1, _ = clip_pose(t_idx + 1, cut_f + 16.0)
            scx0, scy0 = w * 0.5 - tx0 / s0, h * 0.5 - ty0 / s0
            scx1, scy1 = w * 0.5 - tx1 / s1, h * 1.5 - ty1 / s1
            acc = np.zeros((h, w, 3), dtype=np.float32)
            strip = G_V_STRIPS[t_idx]
            for dt, wt in zip(offsets, weights):
                uu = clamp01((ff + dt - (cut_f - 16.0)) / 32.0)
                ee = ease_in_out_whip(uu)
                bb = math.sin(math.pi * uu)
                sc = (s0 * (1.0 - ee) + s1 * ee) + 0.048 * (bb ** 1.5)
                rot = 1.8 * (bb ** 1.5)
                cx = scx0 * (1.0 - ee) + scx1 * ee
                cy = scy0 * (1.0 - ee) + scy1 * ee
                M = cv2.getRotationMatrix2D((cx, cy), rot, sc)
                M[0, 2] += w * 0.5 - cx
                M[1, 2] += h * 0.5 - cy
                acc += cv2.warpAffine(strip, M, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT_101).astype(np.float32) * float(wt)
            frame = chromatic_split(acc, 0.68 * (bell ** 2.2), "vertical", w, h)
            frame = optical_flash(frame, 0.22 * (bell ** 2.6), (220.0, 242.0, 255.0))
            break

        elif t_kind == "diag_blade" and (cut_f - 18) <= f < (cut_f + 18):
            u = clamp01((ff - (cut_f - 18.0)) / 36.0)
            bell = math.sin(math.pi * u)
            im_a = sample_shutter(lambda x: clip_pose(t_idx, x), G_IMAGES[t_idx], ff, 0.75, 7 if bell > 0.15 else 1, w, h)
            im_b = sample_shutter(lambda x: clip_pose(t_idx + 1, x), G_IMAGES[t_idx + 1], ff, 0.95, 11 if bell > 0.15 else 1, w, h)
            lu = np.clip((u - G_DIAG_STAGGER) / (1.0 - 3.0 * 0.055), 0.0, 1.0)
            em = np.where(lu < 0.5, 16.0 * (lu ** 5), 1.0 - ((-2.0 * lu + 2.0) ** 5) / 2.0)
            th = -0.06 + 1.12 * em
            a3 = np.clip((th - G_DIAG_BASE) / 0.022 + 0.5, 0.0, 1.0)[:, :, None]
            eg = np.exp(-0.5 * (np.abs(G_DIAG_BASE - th) / 0.020) ** 2) * (bell ** 0.75)
            sh = np.exp(-0.5 * (np.maximum(0.0, G_DIAG_BASE - th) / 0.028) ** 2) * (G_DIAG_BASE > th) * (bell ** 0.65)
            comp = im_a * (1.0 - 0.30 * sh[:, :, None]) * (1.0 - a3) + im_b * a3
            glint = np.array([255.0, 246.0, 230.0], dtype=np.float32)[None, None, :]
            frame = comp + (255.0 - comp) * (eg[:, :, None] * 0.36) * (glint / 255.0)
            break

        elif t_kind in ("hyper_zoom", "spin_zoom") and (cut_f - 2) <= f < (cut_f + 2):
            mw = smoothstep((ff - (cut_f - 2.5)) / 4.0)
            fa = sample_shutter(lambda x: clip_pose(t_idx, x), G_IMAGES[t_idx], ff, 1.15, 21, w, h, bias=-0.3)
            fb = sample_shutter(lambda x: clip_pose(t_idx + 1, x), G_IMAGES[t_idx + 1], max(float(cut_f), ff), 1.20, 21, w, h, bias=0.4)
            frame = fa * (1.0 - mw) + fb * mw
            pe = math.exp(-0.5 * ((ff - (cut_f - 0.2)) / 1.8) ** 2)
            frame = cv2.GaussianBlur(frame, (0, 0), sigmaX=1.35 * pe + 0.3)
            frame = chromatic_split(frame, 0.88 * pe, "radial", w, h)
            frame = optical_flash(frame, 0.27 * pe)
            break
    else:
        # Standard clip frame (intro / living drift / zoom-spin entry or exit ramp)
        c_idx = min(n_clips - 1, f // cf)
        f0 = c_idx * cf
        f1 = f0 + (G_CFG["finale_frames"] if c_idx == n_clips - 1 else cf)
        lf = ff - f0
        in_kind = trans[c_idx - 1] if c_idx > 0 else "intro"
        out_kind = trans[c_idx] if c_idx < n_clips - 1 else "outro"

        if in_kind == "intro" and lf <= 26.0:
            frame = sample_shutter(lambda x: clip_pose(c_idx, x), G_IMAGES[c_idx], ff, 0.95, 15 if lf < 14 else 5, w, h, bias=0.25)
            fade = smoothstep(lf / 10.0)
            slate = np.array([18.0, 11.0, 7.0], dtype=np.float32)[None, None, :]
            frame = slate * (1.0 - fade) + frame * fade
            frame = optical_flash(frame, math.exp(-0.5 * ((lf - 7.0) / 4.2) ** 2) * 0.14)
        elif in_kind in ("hyper_zoom", "spin_zoom") and lf <= 28.0:
            dur_in = 22.0 if in_kind == "hyper_zoom" else 28.0
            u = clamp01(lf / dur_in)
            ns = 21 if u < 0.35 else (9 if u < 0.65 else 3)
            frame = sample_shutter(lambda x: clip_pose(c_idx, x), G_IMAGES[c_idx], ff, 1.05 * (1.0 - 0.65 * u), ns, w, h, bias=0.25)
            frame = chromatic_split(frame, 0.82 * ((1.0 - u) ** 2.6), "radial", w, h)
            frame = optical_flash(frame, 0.25 * ((1.0 - u) ** 3.6))
        elif out_kind in ("hyper_zoom", "spin_zoom") and ff >= f1 - 16.0:
            u = clamp01((ff - (f1 - 16.0)) / 16.0)
            ns = 21 if u > 0.42 else 9
            frame = sample_shutter(lambda x: clip_pose(c_idx, x), G_IMAGES[c_idx], ff, 1.05, ns, w, h, bias=-0.2)
            frame = chromatic_split(frame, 0.88 * (u ** 2.3), "radial", w, h)
            frame = optical_flash(frame, 0.26 * (u ** 3.0))
        else:
            frame = sample_shutter(lambda x: clip_pose(c_idx, x), G_IMAGES[c_idx], ff, 0.0, 1, w, h)

    frame *= G_VIGNETTE
    fade_start = total_f - 34
    if f >= fade_start:
        e_out = smoothstep((ff - fade_start) / 33.0)
        slate = np.array([18.0, 11.0, 7.0], dtype=np.float32)[None, None, :]
        frame = frame * (1.0 - e_out) + slate * e_out
    return np.clip(frame, 0.0, 255.0).astype(np.uint8)


def worker_chunk(indices):
    return [(i, render_frame(i).tobytes()) for i in indices]


def main():
    ap = argparse.ArgumentParser(description="Render fast-paced 60fps cinema motion video from images.")
    ap.add_argument("--images", nargs="+", required=True, help="Ordered list of input images (2+)")
    ap.add_argument("--output", required=True, help="Output MP4 file path")
    ap.add_argument("--width", type=int, default=1080)
    ap.add_argument("--height", type=int, default=1920)
    ap.add_argument("--fps", type=int, default=60)
    ap.add_argument("--clip-sec", type=float, default=1.50, help="Seconds per clip (default 1.50s @ 160 BPM)")
    ap.add_argument("--finale-sec", type=float, default=2.00, help="Seconds for hero finale clip")
    ap.add_argument("--preset", choices=["architectural", "indoor", "vibrant"], default="architectural")
    ap.add_argument("--safe-framing", action="store_true", help="Gentle framing for faces/helmets/banners")
    ap.add_argument("--no-audio", action="store_true", help="Skip synthesized soundtrack")
    args = ap.parse_args()

    if len(args.images) < 2:
        sys.exit("Error: provide at least 2 images via --images")

    t0 = time.time()
    clip_frames = int(round(args.clip_sec * args.fps))
    finale_frames = int(round(args.finale_sec * args.fps))
    total_frames = (len(args.images) - 1) * clip_frames + finale_frames
    transitions = assign_transitions(len(args.images))
    safe_framing = args.safe_framing or (args.preset == "indoor")

    cfg = {
        "images": [os.path.abspath(p) for p in args.images],
        "w": args.width,
        "h": args.height,
        "fps": args.fps,
        "clip_frames": clip_frames,
        "finale_frames": finale_frames,
        "total_frames": total_frames,
        "transitions": transitions,
        "preset": args.preset,
        "safe_framing": safe_framing,
    }

    audio_wav = None
    tmp_dir = tempfile.mkdtemp(prefix="motion_pro_")
    if not args.no_audio:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from generate_synced_audio import generate_soundtrack
        audio_wav = os.path.join(tmp_dir, "soundtrack.wav")
        generate_soundtrack(audio_wav, len(args.images), args.clip_sec, args.finale_sec)

    os.makedirs(os.path.dirname(os.path.abspath(args.output)), exist_ok=True)
    ffmpeg_log = os.path.join(tmp_dir, "ffmpeg.log")
    cmd = [
        "ffmpeg", "-y",
        "-f", "rawvideo", "-vcodec", "rawvideo",
        "-s", f"{args.width}x{args.height}",
        "-pix_fmt", "bgr24", "-r", str(args.fps), "-i", "-",
    ]
    if audio_wav:
        cmd += ["-i", audio_wav, "-map", "0:v:0", "-map", "1:a:0"]
    cmd += [
        "-c:v", "libx264", "-preset", "medium", "-crf", "18",
        "-maxrate", "14M", "-bufsize", "28M",
        "-profile:v", "high", "-level", "4.2", "-pix_fmt", "yuv420p",
        "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
    ]
    if audio_wav:
        cmd += ["-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-shortest"]
    cmd += ["-movflags", "+faststart", args.output]

    print(f"Rendering {len(args.images)} clips ({total_frames} frames, {args.width}x{args.height} @ {args.fps}fps)...", flush=True)
    print(f"Transitions: {' -> '.join(transitions)}", flush=True)

    with open(ffmpeg_log, "wb") as logf:
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=logf)
        n_workers = max(1, cpu_count())
        batch = n_workers * 8
        with Pool(processes=n_workers, initializer=init_worker, initargs=(cfg,)) as pool:
            for sf in range(0, total_frames, batch):
                ef = min(total_frames, sf + batch)
                frames_b = list(range(sf, ef))
                chunks = [frames_b[i::n_workers] for i in range(n_workers)]
                chunks = [c for c in chunks if c]
                flat = {idx: raw for res in pool.map(worker_chunk, chunks) for idx, raw in res}
                for idx in range(sf, ef):
                    proc.stdin.write(flat[idx])
                if ef % 96 == 0 or ef == total_frames:
                    print(f"  Progress: {ef}/{total_frames} ({100.0 * ef / total_frames:.0f}%) - {time.time() - t0:.1f}s", flush=True)
        proc.stdin.close()
        ret = proc.wait()

    if ret != 0:
        with open(ffmpeg_log, "r", errors="ignore") as f:
            print("FFMPEG ERROR:\n", f.read(), file=sys.stderr)
        sys.exit(ret)

    mb = os.path.getsize(args.output) / (1024 * 1024)
    print(f"DONE! Rendered {args.output} ({mb:.2f} MB) in {time.time() - t0:.1f}s", flush=True)


if __name__ == "__main__":
    main()
