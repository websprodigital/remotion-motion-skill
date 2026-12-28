# Transitions & Cinema Motion Playbook

Reference specification for achieving After Effects / Premiere Pro-level motion
transitions at **60 fps** with zero visual artifacts.

## 1. Six Core Principles of Professional Motion Edits

1. **Zero Black Edges (`BORDER_REFLECT_101` Motion Tile)**
   Every affine warp (`scale`, `tx`, `ty`, `rot`) uses OpenCV `BORDER_REFLECT_101`
   mirror overscan (identical to After Effects *Motion Tile -> Mirror Edges*).
   Any zoom-catch scaling below `1.0×` (e.g., `0.76× → 1.04×`) must use fast
   exponential easing (`k = 15.0`) so scale clears `>= 1.00×` within 4 frames
   (~66 ms) while masked by peak radial shutter motion blur.
2. **True Multi-Sample Temporal Shutter Blur**
   Never apply flat Gaussian blur as fake motion blur. Sample the exact camera
   trajectory at `N` sub-frame instants across `[f - span/2, f + span/2]` using
   raised-cosine weights:
   - Living slow drift: `1` sample (tack-sharp imagery)
   - Gentle entry/exit: `5–9` samples
   - High-velocity whip/zoom/spin peaks: `19–21` samples (`shutter_span = 1.05–1.25` frames)
   - On 4-frame peak cross-welds (`cut ± 2f`), add a tiny `sigma = 1.35` optical
     softening pass to dissolve high-frequency metallic-truss micro-echoes.
3. **Zero-Pop Mathematical Boundary Continuity**
   When handing off from a single-image `warp_camera(s, tx, ty, rot=0)` around
   center `(W/2, H/2)` into a panoramic `2W×H` or `W×2H` whip strip, match the
   exact mapped source center coordinate:
   ```python
   start_cx = W * 0.5 - tx / scale
   start_cy = H * 0.5 - ty / scale
   ```
   This guarantees `0.00 px` jump on transition entry and exit frames.
4. **Momentum-Matched Cuts**
   Outgoing and incoming camera motion must share direction and sign across cut
   beats:
   - Hyper-Zoom Punch-In: Outgoing scales UP (`1.11 → 2.56`), incoming continues
     scaling UP (`0.76 → 1.04`).
   - Spin-Zoom Finale: Outgoing rotates `+26°`, incoming enters from `-24° → 0°`
     (same `+dθ/dt` angular velocity sign!).
5. **Beat-Locked Tempo (`160 BPM` / `80 BPM` Half-Time)**
   At `160 BPM`: `1 beat = 0.375s`, `1 bar (4 beats) = 1.500s = 90 frames @ 60fps`.
   Every transition midpoint peaks dead-on the downbeat (`f = 90, 180, 270, ...`)
   synchronized to bandpass-swept pink-noise whooshes and pitch-swept sub-drops.
6. **Subject-Aware Grading & Safe Framing**
   - **Architectural / Outdoor (`architectural`)**: CIE-Lab CLAHE (`0.14–0.26`),
     filmic S-curve (`0.12–0.16`), vibrance (`1.06–1.10`), unsharp mask (`1.24`).
   - **Indoor / People / Collages (`indoor`)**: Gentle CLAHE (`0.08–0.10`), soft
     S-curve (`0.09–0.10`), natural skin-safe vibrance (`1.04`), light sharpening
     (`1.18`), modest zoom (`1.01 → 1.055`) to prevent clipping heads or banners.
   - **Vibrant Daylight (`vibrant`)**: Light CLAHE (`0.08–0.12`), balanced S-curve
     (`0.10–0.12`), subtle vibrance (`1.04`).

## 2. Easing Curves

```python
# Snappy whip S-curve (explosive velocity right at midpoint u=0.5)
def ease_in_out_whip(t):
    return 0.5 * ((2 * t) ** 4.2) if t < 0.5 else 1.0 - 0.5 * ((2 * (1 - t)) ** 4.2)

# Fast exponential catch (clears 0.76x -> 1.00x in 4 frames)
def ease_out_expo(t, k=15.0):
    return (1.0 - 2.0 ** (-k * t)) / (1.0 - 2.0 ** (-k))

# Silky quintic settle (zero bounce overshoot)
def ease_out_quint(t):
    return 1.0 - (1.0 - t) ** 5
```

## 3. H.264 Social-Ready Export Profile

Use visually lossless yet fast-uploading social-media H.264 settings:

```bash
ffmpeg -y -f rawvideo -vcodec rawvideo -s 1080x1920 -pix_fmt bgr24 -r 60 -i - \
  -i soundtrack.wav -map 0:v:0 -map 1:a:0 \
  -c:v libx264 -preset medium -crf 18 -maxrate 14M -bufsize 28M \
  -profile:v high -level 4.2 -pix_fmt yuv420p \
  -color_primaries bt709 -color_trc bt709 -colorspace bt709 \
  -c:a aac -b:a 192k -ar 48000 -movflags +faststart -shortest output.mp4
```

- Always set `cv2.setNumThreads(1)` inside each `multiprocessing.Pool` worker to
  prevent thread contention across CPU cores.
- Redirect `ffmpeg` stderr to a log file (never unread `subprocess.PIPE`) to
  avoid pipe deadlocks on long renders.
