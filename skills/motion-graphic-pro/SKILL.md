---
name: motion-graphic-pro
description: >-
  Create fast-paced, studio-grade motion graphic videos with professional cinema
  transitions, optical shutter motion blur, color harmonization, and beat-synced
  sound design. Use when the user asks to edit or generate motion videos from
  uploaded photos/clips, build fast Reels/TikTok/Shorts promos with smooth
  professional transitions, or create programmatic React motion graphics with
  Remotion (@remotion/transitions, @remotion/motion-blur, light leaks).
---

# Motion Graphic Pro (Remotion & 60fps Cinema Engine)

Produce agency-grade, fast-paced vertical (`1080×1920`, `9:16`) or landscape
(`1920×1080`, `16:9`) motion videos at **60 fps** with smooth velocity-ramped
transitions, multi-sample optical motion blur, cohesive color grading, and
frame-accurate sound design.

## 1. Choose the Right Engine

Pick the engine that matches the user's request:

1. **Instant Photo-to-Motion Cinema Engine (Python / OpenCV / FFmpeg)** —
   **Default** when the user uploads images/photos/collages and wants an
   immediate, fast-paced MP4 with seamless whip-pans, hyper-zooms, diagonal
   shutter wipes, spin-zoom match-cuts, and beat-locked audio.
   - Use bundled scripts:
     - [`scripts/generate_synced_audio.py`](./scripts/generate_synced_audio.py)
     - [`scripts/render_motion_video.py`](./scripts/render_motion_video.py)
   - Full choreography specs: [`references/transitions-playbook.md`](./references/transitions-playbook.md)

2. **Remotion v4 Programmatic React Engine (`remotion-dev`)** — Use when the
   user asks for Remotion specifically, kinetic typography, animated data charts,
   captions/subtitles, lower-thirds, UI/SaaS product demos, interactive preview
   in Remotion Studio, or reusable React video templates.
   - Full Remotion v4 setup & `<TransitionSeries>` recipes:
     [`references/remotion-integration.md`](./references/remotion-integration.md)
   - Official plugin repo: `https://github.com/remotion-dev/antigravity-plugin`

---

## 2. Mandatory Pre-Production Inspection

Before rendering any video from user assets:

1. **Inspect every uploaded image visually** (`view_file`) and check exact pixel
   dimensions and format (`file *.png *.jpg`).
2. **Respect exact user ordering**: If the user specifies an order (e.g., `13 → 18`
   or `25 → 27`), preserve it verbatim. Otherwise sort naturally by filename number.
3. **Check resolution & upscaling**:
   - If inputs are smaller than `1080×1920` (e.g. `576×1024`), upscale cleanly
     with `cv2.INTER_LANCZOS4` and mild edge-preserving denoise before sharpening.
4. **Check framing & subject safety**:
   - Identify faces, helmets, top-edge subjects, group edges, or banners/logos.
   - Never crop heads/helmets or clip group photos during zoom/pan pushes — use
     `--safe-framing` (modest `1.01× → 1.055×` scale, generous top headroom).
5. **No unsolicited text overlays**: Do not invent company names, watermarks, or
   captions unless the user explicitly provides text/CTA/logo.

---

## 3. Fast-Paced Transition Choreography (`160 BPM`, 60 fps)

Every cut lands dead-on a `160 BPM` musical bar (`1.50s` = `90 frames` per clip,
with a `2.00s` = `120 frames` hero finale + `0.55s` slate fade-out):

| Transition | Timing Window | Technique | Optical Polish |
| :--- | :--- | :--- | :--- |
| **Intro Reveal** | `0.00s – 0.43s` | Exponential zoom-out shutter reveal (`1.38 → 1.04`) | 15-sample blur + soft highlight bloom |
| **Hyper-Zoom Punch-In** | `±16f` on beat | Speed-ramp forward zoom (`1.11 → 2.56` → `0.76 → 1.04`) | 21-sample radial blur + RGB chromatic split + 4f cross-weld |
| **Panoramic Whip-Pan** | `±16f` on beat | Seamless `2W×H` feathered strip horizontal whip | 19-sample motion blur + cyan-silver anamorphic light streak |
| **38° Diagonal Blade Wipe** | `±18f` on beat | 4 staggered 38° architectural blades (quintic ease) | Translucent glass-steel leading glint + soft 3D drop shadow |
| **Vertical FPV Whip-Tilt** | `±16f` on beat | Seamless `W×2H` feathered strip vertical whip-tilt | 19-sample blur + vertical RGB split + warm bloom |
| **Hero Spin-Zoom Finale** | `±16f` on beat | Continuous `+26°` → `-24° → 0°` spin-zoom match-cut | 21-sample rotational blur + chromatic split + highlight flash |

See [`references/transitions-playbook.md`](./references/transitions-playbook.md)
for exact zero-pop boundary equations, color grading presets (`architectural`,
`indoor`, `vibrant`), and motion-tile overscan (`BORDER_REFLECT_101`) rules.

---

## 4. Quick Execution Workflow (Photo-to-Motion Engine)

### Step 1: Ensure dependencies
```bash
command -v ffmpeg || (sudo apt-get update -qq && sudo apt-get install -y -qq ffmpeg)
python3 -c "import cv2, numpy, scipy" 2>/dev/null || pip install -q numpy opencv-python-headless scipy
```

### Step 2: Render video with beat-synced soundtrack
```bash
python3 scripts/render_motion_video.py \
  --images /path/to/1.png /path/to/2.png /path/to/3.png \
  --output /home/antigravity/video_motion_pro.mp4 \
  --preset architectural
```
Useful flags:
- `--preset architectural | indoor | vibrant` (use `indoor` for people/seminars/collages to keep skin tones natural and framing extra-safe).
- `--clip-sec 1.50` (adjust clip pacing; default `1.50s` @ `160 BPM`, fast & punchy).
- `--finale-sec 2.00` (hero finale duration before fade-out).
- `--safe-framing` (restricts zoom headroom for group photos, helmets, or text banners).
- `--no-audio` (exports silent video track only).

### Step 3: Mandatory Visual & Technical QA
Always verify before delivering the MP4 to the user:
1. Run `ffprobe` to confirm `1080×1920`, `60/1 fps`, `h264 High`, `yuv420p`, `aac 48000Hz stereo`, exact duration, and `+faststart` moov atom.
2. Extract and inspect **two contact sheets** (`view_file`) with non-overlapping top header labels:
   - **Hero Clips Sheet**: intro, mid-frame of every clip, and outro (check color balance, sharpening, zero clipped heads/helmets/text).
   - **Transitions Sheet**: `pre / peak- / cut / catch / lock` frames across every transition (confirm liquid-smooth motion blur, zero mirror seams, zero black borders).
3. If any edge crop, blur stepping, or over-exposure appears, fix the pose/grade and re-render before returning the file.

---

## 5. Remotion v4 Workflow (React Programmatic Video)

When using Remotion (`remotion-dev`):
1. Install official Remotion plugin in Antigravity CLI (when on desktop/CLI):
   ```bash
   agy plugin install https://github.com/remotion-dev/antigravity-plugin
   ```
2. Scaffold a Remotion project and add transitions + motion blur packages:
   ```bash
   npx create-video@latest --yes --blank --no-tailwind my-motion-video
   cd my-motion-video
   npx remotion add @remotion/transitions @remotion/motion-blur
   ```
3. Use `<TransitionSeries>` with `motionBlur={{shutterAngle: 180, samples: 16}}`,
   `springTiming({config: {damping: 200}, durationInFrames: 20})`, and
   `<TransitionSeries.Overlay>` light leaks — see
   [`references/remotion-integration.md`](./references/remotion-integration.md)
   for complete TSX templates and `npx remotion render` export settings.
