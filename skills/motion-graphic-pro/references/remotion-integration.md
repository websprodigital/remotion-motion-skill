# Remotion v4 Integration Guide (`remotion-dev`)

Use this reference when building programmatic React motion graphic videos,
animated typography, captions, or SaaS video pipelines powered by
[Remotion](https://github.com/remotion-dev/remotion).

## 1. Connecting Official Remotion Skills to Antigravity

Remotion maintains an official Google Antigravity plugin and skills catalog:
- **Official Antigravity Plugin:** `https://github.com/remotion-dev/antigravity-plugin`
- **Official Agent Skills Repo:** `https://github.com/remotion-dev/skills`
- **Core Remotion Monorepo:** `https://github.com/remotion-dev/remotion`

Install directly with the Antigravity CLI:
```bash
agy plugin install https://github.com/remotion-dev/antigravity-plugin
agy plugin list
```

## 2. Scaffolding a Fast-Paced Remotion Video Project

```bash
npx create-video@latest --yes --blank --no-tailwind my-motion-video
cd my-motion-video
npx remotion add @remotion/transitions @remotion/motion-blur
```

## 3. Professional `<TransitionSeries>` with Native Motion Blur

Remotion v4 supports real multi-sample motion blur directly on
`<TransitionSeries.Transition>` via `motionBlur={{shutterAngle: 180, samples: 16}}`
and additive light-leak overlays via `<TransitionSeries.Overlay>`.

```tsx
import React from 'react';
import {
  AbsoluteFill,
  Img,
  interpolate,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from 'remotion';
import {
  TransitionSeries,
  linearTiming,
  springTiming,
} from '@remotion/transitions';
import {slide} from '@remotion/transitions/slide';
import {wipe} from '@remotion/transitions/wipe';
import {fade} from '@remotion/transitions/fade';

const KenBurnsSlide: React.FC<{src: string; zoomFrom?: number; zoomTo?: number}> = ({
  src,
  zoomFrom = 1.03,
  zoomTo = 1.10,
}) => {
  const frame = useCurrentFrame();
  const {durationInFrames} = useVideoConfig();
  const scale = interpolate(frame, [0, durationInFrames], [zoomFrom, zoomTo], {
    extrapolateRight: 'clamp',
  });

  return (
    <AbsoluteFill style={{overflow: 'hidden', backgroundColor: '#070b12'}}>
      <Img
        src={staticFile(src)}
        style={{
          width: '100%',
          height: '100%',
          objectFit: 'cover',
          transform: `scale(${scale})`,
        }}
      />
    </AbsoluteFill>
  );
};

export const FastMotionReel: React.FC<{images: string[]}> = ({images}) => {
  const CLIP_FRAMES = 108; // 1.80s @ 60fps (overlaps 18f transition -> 1.50s effective beat!)
  const TRANS_FRAMES = 18; // 0.30s snappy transition

  return (
    <TransitionSeries>
      {images.map((img, i) => (
        <React.Fragment key={img}>
          <TransitionSeries.Sequence durationInFrames={i === images.length - 1 ? 132 : CLIP_FRAMES}>
            <KenBurnsSlide src={img} />
          </TransitionSeries.Sequence>
          {i < images.length - 1 && (
            <TransitionSeries.Transition
              presentation={
                i % 3 === 0
                  ? slide({direction: 'from-right'})
                  : i % 3 === 1
                    ? wipe({direction: 'from-bottom-left'})
                    : slide({direction: 'from-bottom'})
              }
              timing={springTiming({
                config: {damping: 200, stiffness: 220},
                durationInFrames: TRANS_FRAMES,
              })}
              motionBlur={{shutterAngle: 180, samples: 16}}
            />
          )}
        </React.Fragment>
      ))}
    </TransitionSeries>
  );
};
```

## 4. Custom Optical Motion Blur (`<HtmlInCanvasMotionBlur>`)

For custom zoom-punch, spin-zoom match-cuts, or kinetic typography outside
`<TransitionSeries.Transition>`:

```tsx
import {HtmlInCanvasMotionBlur} from '@remotion/motion-blur';
import {useVideoConfig} from 'remotion';

export const MotionBlurredScene: React.FC<{children: React.ReactNode}> = ({children}) => {
  const {width, height} = useVideoConfig();
  return (
    <HtmlInCanvasMotionBlur width={width} height={height} samples={16} shutterAngle={180}>
      {children}
    </HtmlInCanvasMotionBlur>
  );
};
```

## 5. Rendering High-Quality 60fps Vertical MP4 from Remotion

Register your composition in `src/Root.tsx` with `width={1080} height={1920} fps={60}`
and calculate exact overlapping duration:

```ts
// Total duration = sum(sequenceDurations) - sum(transitionDurations)
const totalDurationInFrames =
  (images.length - 1) * 108 + 132 - (images.length - 1) * 18;
```

Preview and render:
```bash
npx remotion studio
npx remotion render src/index.ts FastMotionReel out/video_motion_pro.mp4 \
  --codec=h264 --crf=18 --pixel-format=yuv420p --audio-bitrate=192k
```
