# What the Tool Can Break Down

## How the Visuals Were Made

Each shot is assigned to one of the following 11 categories. “Measurable by the tool” means it can be determined offline without visual inspection; the rest require a vision model or an agent to inspect the frames.

| Category | Common examples | Measurable by tool | Evaluation videos |
|---|---|---|---|
| Live action | Talking head, vlog, product demo, store visit | ✓ | 5 |
| AI-generated video | Text-to-video / image-to-video, AI short drama | ✓ | 24 |
| Digital human | A portrait animated to speak from audio | Partial | 0 |
| 3D render | Blender / C4D explainers, product animation | ✓ | 14 |
| 2D animation | Hand-drawn, Live2D, AE character animation | ✗ Visual review | 0 |
| Stop motion | Clay, felt, or paper puppets filmed frame by frame | ✗ Visual review | 0 |
| Film footage | Clips from movies / TV / dramas used in commentary, montages, or highlight reels | ✗ Visual review (tool provides clues only) | 8 |
| Code / template | Kinetic typography, UI, charts, slide-style cards | ✓ | 16 |
| Screen recording / screenshot | Software walkthroughs, websites | ✓ | 11 |
| Still-image motion | Zooming and panning across a still image | ✓ | 3 |
| Static frame | A still image or card held on screen | ✓ | 5 |

The report also identifies these separately for each shot:

- Post-production overlays: subtitles, styled text, titles, graphic overlays, and layout templates. Text on physical objects (packaging, signs) is kept separate from subtitles where possible. See “Editing and Packaging” below.
- Real materials: screen recordings, screenshots, photos, and video clips embedded in the picture; the original files are needed for a remake. Products, logos, and people in AI visuals are listed as reference images for the remake.
- AI processing applied to live action (identified visually): face swaps, lip-sync, stylization, AI outfit changes, background removal or replacement, adding or removing objects, and beautification. The remake plan specifies what to film first, then which AI processing step and model to use.

## How Live-Action Footage Was Shot

| Aspect | What the analysis provides |
|---|---|
| Framing | Shot size (wide to extreme close-up), camera height, composition |
| Camera setup | Handheld / gimbal / tripod, pan / tilt / tracking, phone or camera, slow motion / time-lapse / speed changes |
| Lighting | Key-light direction and height; contrast ratio; soft or hard light; color temperature; background blur; rim light, eye light, and visible fixtures |
| Lighting setup | 12 setups with equipment lists: frontal soft light, key + fill, single-side hard light, backlight, night ambient light, low-key, high-key, colored ambience (RGB / neon), product still life, direct outdoor sun, overcast outdoors, and outdoor backlight |
| Color grading | Style (natural, teal and orange, Japanese, film, black and white, dark, high saturation), saturation, contrast, black levels, and warm / cool balance |
| Editing | Pacing, jump cuts, punch-in cuts, proportion of inserted footage, and beat sync |
| Format | Talking head, tabletop, handheld product demo, vlog |

Contrast ratio, softness, color temperature, and grading are measured from pixels; the light source, rim light, whether the scene is outdoors, and capture speed are added through visual review. Both sources are shown side by side in the report.

## Editing and Packaging

The entire video is analyzed on one timeline rather than split by shot (a subtitle line or sticker often spans multiple cuts).

| Item | How it is measured | Output |
|---|---|---|
| Subtitle timeline | OCR at 2 fps tracks each line at a stable position, then grayscale frames at 10 fps align its start and end to about 0.1 seconds; two-line captions are combined into one | `packaging/subtitles.srt` |
| Text styling | Measured from pixels: text and outline colors and width, background-box color, gradients, alternate keyword colors (including changes timed to speech), size, slant, and weight | Style column in the report |
| Text classification | Subtitles (consecutive lines at the same position), styled text (at least two traits such as large / colored / slanted / thickly outlined / multicolored / animated), titles (persistent at the top), callouts (chapter cards, labels tracking objects), and text within the picture | Type for each text item |
| Entrance / exit | Appears instantly, scales in, fades, slides, or types on; whether it bounces or changes color mid-line | Report and ASS animation |
| Stickers / GIFs / picture-in-picture | A clearly bounded element that stays still over moving footage; remains unchanged while the surrounding shot changes; appears or disappears as a whole midway through a shot (marked “possible” for live action); or moves in a fixed loop, indicating a GIF | Time, position, screenshot (`packaging/sticker_XX.jpg`). Recall is about 50% in tests; visual review fills in missed items |
| Sound-effect timing | Align each effect to the nearest on-screen event (subtitle / styled text / sticker appearance or cut, within ±0.2 s); with VLM off, transient sounds around styled-text and sticker appearances are added as low-confidence candidates | “Corresponding visual” column in the sound-effect table |

The tool also exports `packaging/overlays.ass` (with colors, outlines, positions, and pop-in animations; burn it in with `ffmpeg -vf ass=`, replacing the font with the one used in the original) and `packaging/timeline.json`.

The font and sticker content cannot be measured from pixels; a VLM or agent identifies them visually. Objects naturally appear in 3D, animation, and layout-based scenes, so only stickers that persist across cuts or loop are counted in those shots. Other elements are listed as “picture content” and can be verified visually if needed. See [eval/RESULTS.md](../eval/RESULTS.md) for evaluation results.

## Sound

- Voice: human or AI-generated speech, plus the spoken script.
- Music: BPM, key, sections, and whether it is AI-generated or library music.
- Sound effects: timestamp and type for each effect, and the on-screen event it aligns with (subtitle / styled text / sticker appearance or cut).

## Special Moments

Magic reveals, plot twists, climaxes, and continuity errors are moments worth isolating. Identifying them requires understanding the content, so a visual reviewer (VLM or agent) finds them: first read the dialogue, on-screen text, and overall video summary to establish the sequence; then enlarge each segment and identify four keyframes (initial state, method / key action, moment of change, reaction). Audio and visual candidates (an exclamation, surprised tone, laughter, a sudden increase in voice volume, or a pause after fast movement) only indicate where to look. Explain each moment in 3–6 steps, identify the frame where the object actually changes (often before it is revealed or someone reacts), circle only what is certain, and distinguish what is visible from what is inferred (the method, where a prop came from) and why viewers missed it. Mark the change frame by frame to show how the object moves rather than simply appearing. For each moment, export a numbered diagram with frame-by-frame steps, a slow-motion clip of the change (0.2 seconds per frame, with timestamps), a reveal clip (real time → enlarged slow-motion change → freeze → reaction), and the source clip with audio and keyframes. See `moments` in [cli.md](cli.md).
