# Recreate by Writing Code

Code-rendered, motion-graphics, and illustrated-animation shots were originally made with code, so recreate them the same way: ask a strong coding model (such as Claude Opus 5.5 or later, or the Gemini 4 series) to write animation code directly from the breakdown and render it to MP4, producing an editable project. This is closer to the original than the quick draft from rea-video's `code-remake`.

You can write HTML / CSS / Canvas animations directly, or use an existing open-source framework; let the user choose:

| Framework | What it is | Cost and requirements |
|---|---|---|
| [HyperFrames](https://github.com/heygen-com/hyperframes) | HTML video framework; author HTML / CSS animations and render them to MP4 | Free (Apache-2.0), local rendering, requires Node.js 22 or later; the Studio app has separate paid plans, which are not needed to recreate code-rendered shots |
| [Remotion](https://www.remotion.dev) | Build videos with React components and render them frame by frame to MP4 | Free for individuals and small teams; companies need a license. Requires Node.js |

## Installation

HyperFrames, in Claude Code:

```bash
claude plugin marketplace add heygen-com/hyperframes
claude plugin install hyperframes@hyperframes
```

In other coding assistants (Codex, Cursor, etc.), run `npx hyperframes skills update` once. After installation, ask the assistant to create the video using its skill.

For Remotion, run `npx create-video@latest` to create a project, then ask the assistant to build it.

## What to Provide

Give these materials to the coding model and say: “Recreate the timing and visuals; do not use pixels from the original video.”

1. `video/rhythm.md`: each cut and transition time, transition type and duration, and keyframes for each shot (time + type, such as action start / settle, turning point, element entering or leaving, composition change, etc.). The @number after each time is the original frame number; follow frame numbers, not rounded seconds (the project must use the same frame rate). Place animation keyframes accordingly and use easing in between.
2. Keyframe images for each shot, `shots/shot_XXX.jpg`, and the report's “Code Compositing” section: layout, palette (color values), elements, and their entrance animations.
3. Audio: use `stems/music.wav` as the BGM, or choose another track based on the BPM and mood in `video/sound.md`; sound-effect timestamps are also in `video/sound.md`.
4. Subtitles and callouts: `packaging/timeline.json` (timing, position, style).

To recreate only selected shots, specify the shot numbers and time ranges; other shots can use the original as placeholders. Save completed clips in `remake/mine.json` and use `rea-video remake out/ref` to assemble them back into the original timeline (see `diy.md`).
