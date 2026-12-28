# Motion Graphic Pro — Remotion & 60fps Cinema Transition Skill

Skill & plugin khusus untuk **Google Antigravity** (kompatibel dengan ekosistem [Remotion](https://github.com/remotion-dev/remotion) dan [Remotion Antigravity Plugin](https://github.com/remotion-dev/antigravity-plugin)) untuk membuat **video motion graphic bertempo cepat dengan transisi profesional 60 fps**.

## Fitur Utama

- **Dual Engine Motion Graphics**
  1. **60fps Cinema Photo-to-Motion Engine** (`scripts/render_motion_video.py` + `scripts/generate_synced_audio.py`): langsung merender MP4 `1080×1920` (atau `16:9`) `60 fps` dari daftar gambar apa pun (2, 3, 6, 12, hingga 24+ gambar) dengan urutan kustom.
  2. **Remotion v4 React Video Integration** (`references/remotion-integration.md`): panduan lengkap `@remotion/transitions`, `motionBlur={{shutterAngle: 180, samples: 16}}`, `@remotion/motion-blur`, dan `LightLeakOverlay`.
- **5 Transisi Sinematik Tanpa Jeda (*Zero-Pop*)**
  - **Intro Optical Shutter Reveal** (zoom-out cepat + *highlight bloom*)
  - **Hyper-Zoom Punch-In + Radial Chromatic Split** (*21-sample radial motion blur*)
  - **Seamless Horizontal Whip-Pan + Anamorphic Light Streak** (*19-sample motion blur*)
  - **38° Diagonal Multi-Blade Architectural Shutter Wipe** (*glass-steel edge glint* & bayangan 3D)
  - **Seamless Vertical FPV Whip-Tilt Up + Warm Bloom**
  - **Hero Spin-Zoom Match-Cut → Finale**
- **Audio Beat `160 BPM` + SFX Tersinkronisasi Otomatis** (`48 kHz` stereo AAC) — *whoosh* stereo dan *sub-impact* dikunci presisi pada setiap frame perpindahan.
- **Color Grading Adaptif & Safe Framing** — preset `architectural`, `indoor` (aman untuk wajah, helm, dan spanduk), serta `vibrant`.

## Cara Memasang di Antigravity

### 1. Pasang Skill ini (Antigravity Plugin / Workspace Skill)
```bash
# Via Antigravity CLI (sebagai plugin):
agy plugin install https://github.com/websprodigital/remotion-motion-skill

# Atau salin folder skill ke workspace project Anda:
mkdir -p .agents/skills
cp -r skills/motion-graphic-pro .agents/skills/
```

### 2. Pasang juga Plugin Resmi Remotion (`remotion-dev`)
```bash
agy plugin install https://github.com/remotion-dev/antigravity-plugin
agy plugin list
```

## Cara Pakai Cepat (CLI Renderer 60fps)

```bash
python3 skills/motion-graphic-pro/scripts/render_motion_video.py \
  --images 1.png 2.png 3.png 4.png 5.png 6.png \
  --output video_motion_pro.mp4 \
  --preset architectural
```

Untuk foto orang / seminar / kolase (framing aman & warna kulit natural):
```bash
python3 skills/motion-graphic-pro/scripts/render_motion_video.py \
  --images 25.png 26.png 27.png \
  --output video_motion_pro.mp4 \
  --preset indoor --safe-framing
```

## Struktur Repositori

```text
remotion-motion-skill/
├── .antigravity-plugin/
│   └── plugin.json
├── README.md
└── skills/
    └── motion-graphic-pro/
        ├── SKILL.md
        ├── references/
        │   ├── transitions-playbook.md
        │   └── remotion-integration.md
        └── scripts/
            ├── generate_synced_audio.py
            └── render_motion_video.py
```

## Referensi Resmi Remotion
- [remotion-dev/remotion](https://github.com/remotion-dev/remotion)
- [remotion-dev/antigravity-plugin](https://github.com/remotion-dev/antigravity-plugin)
- [remotion-dev/skills](https://github.com/remotion-dev/skills)
