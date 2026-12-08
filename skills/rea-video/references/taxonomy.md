# Production-Method Categories and Common Confusions

## 11 Categories of Underlying Visuals

| Label | Category | Typical evidence | Remake route |
|---|---|---|---|
| live_action | Live action | Sensor noise σ>1, temporal noise >0.8, per-pixel unchanged ratio <0.55, handheld shake, native 60fps, camera metadata | Live-action footage (provided by user) or approximate with AI image-to-video |
| ai_video | AI-generated video | Photo-like texture without sensor noise, 24→30 repeated frames or interpolation cycles, smoothly floating camera movement; VLM sees distorted fingers, text, objects, or flickering texture | capsule-cinema first/last-frame generation |
| avatar | Talking digital human | Fixed, front-facing camera; only the mouth and head move; driven by audio | TTS / cloning + digital human |
| cg_3d | 3D render | Flat-shaded / clean materials but background is not pixel-frozen; stable geometry, no deformation | Blender/C4D, or approximate with AI first/last frames |
| code_render | Code / template render | Flat regions >20%, <70 colors, many horizontal / vertical straight edges; pixel-frozen background with only local elements moving; no material texture (smooth color gradients, large saturated solid-color areas, glow on dark backgrounds, fractal / shader color fields); bright areas on dark backgrounds consist entirely of tiny bright points / thin lines (particles, point clouds, wireframes) | Rebuild with Remotion / HTML; report gives methods by visual type (particles → Three.js, color fields → GLSL, gradients → CSS blur, charts → SVG/D3) |
| screen_capture | Screen recording / screenshot | Large light-colored interface, dense small text, low saturation, full-page scrolling | Record the real interface (provided by user) |
| still_motion | Still image with push/pull | Inlier ratio under rigid transform >95%, residual <0.3px, no residual after compensation, no 24fps source-frame-rate signature | One image + local ffmpeg rebuild using measured parameters |
| static_hold | Static frame | More than 85% of frames are pixel-identical repeats | One image |
| anim_2d | 2D animation | Tools cannot measure this; inspect visually: stable linework and flat color regions, characters with rigged or frame-by-frame movement, commonly “on twos” | Character design sheets + first/last-frame generation; use AE / Live2D / Spine for precise lip-sync or motion |
| stop_motion | Stop motion | Tools cannot measure this; inspect visually: real materials (clay, felt, paper), jerky movement, slight flicker between frames, consistent lighting on the same object | Prefer real shooting (fixed camera, about 12 frames per second); AI can only approximate it |
| film_footage | Film / TV footage | Tools cannot measure this; evidence only: image embedded within letterboxing, 24/25fps source. Visually check for recognizable actors or series, professional lighting and shot/reverse-shot coverage, large ensembles and constructed sets, channel logos or platform watermarks | Find and edit the corresponding original footage (copyright belongs to the rights holder; commercial use requires a license); otherwise shoot with the same shot size and lighting or approximate with AI |

`anim_2d` / `stop_motion` / `film_footage` are classified only through visual inspection: if only one source has inspected the images, mark the conclusion “to be confirmed”; remove that qualifier only when both VLM and the agent have reviewed them.

Use `live_action` only for footage shot by the video creator or client; clips cut from existing movies, TV shows, or short dramas are always `film_footage`, even if they look like live action.

## AI Edits to Live Action (`ai_edits`)

When the underlying footage is live action or stop motion, check whether it has been processed with AI and record it in `ai_edits`. The remake plan will add “AI edits to apply after filming” after the shoot sessions:

| kind | Category | What to look for | Remake |
|---|---|---|---|
| face_swap | Face swap | Flickering around face edges and hairline; inconsistent skin tone / lighting between face and neck; facial features drift in profile | R12 video-editing model face replacement |
| lip_sync | Lip sync / dialogue replacement | Mouth and jaw do not move in sync; blurry teeth; different image quality only around the mouth | R13 lip-sync redubbing |
| restyle | Full-shot stylization / repaint | Human movement but anime / oil-painting / clay style; texture drifts between frames | R12 video-editing model |
| outfit_swap | AI outfit replacement | Clothing texture flickers; blurred edges where clothing meets arms | R05 try-on image + video |
| bg_replace | Background removal / replacement | Halo or jagged edges around hair; inconsistent lighting direction between person and background; incorrect background perspective | Green-screen keying or R12 |
| object_edit | Add / remove / replace object | Object edges flicker; missing shadows | R12 |
| beautify | Beauty filter / face slimming | Overly smooth skin; straight background lines bend near the face | Beauty filter in Jianying or similar |

## Quick Reference for Classification

| Observation | Indicates |
|---|---|
| Adjacent frames are pixel-identical; no change from first to last | Static frame; if it is a flat-shaded rendered card, classify as code-rendered |
| Entire frame scales / translates as one rigid transform, with no residual after compensation and **no** frame-rate signature from a 24fps source | Still image with push/pull |
| Many flat-shaded color regions, few colors, many horizontal / vertical straight edges | Render (code or 3D); if the background is pixel-identical frame to frame and only local elements move → 2D code animation |
| About 20% repeated frames, cycle of 4–6 (24→30) | Source is 24fps: AI generation / 3D / film or TV footage, not native phone footage |
| A 16:9 or wider image embedded in the middle of a vertical video with letterboxing, title above, and narration subtitles below | Film-explainer layout → likely film footage; AI cinematic shorts may also add letterboxing, so inspect visually |
| On-screen “year ·《title》,” channel logo, platform watermark, or quick cuts between clips with very different styles and color grading | Film montage / iconic-scene compilation → likely film footage |
| Only sharpness cycles, without repeated frames (interpolation) | Weak evidence: interpolation and recompression can both create this; confirm visually |
| Native ≥48fps with no repeats and no interpolation cycles | Usually phone / camera footage |
| Clear sensor and temporal noise, handheld shake | Live action |
| Platform-transcoded file: native 30fps throughout, no repeated frames in live-action-style shots | Likely live-action footage shot on a phone (after transcoding, noise evidence is unreliable; use frame rate) |
| Nearly monochrome, flat visuals using only a handful of colors | Interface / document animation (code-rendered), not 3D |
| Bright regions on a near-black background consist almost entirely of tiny points or thin lines, with no continuous shaded surfaces | Particle / point-cloud / wireframe graphics (code-rendered), not a 3D object, AI, or night footage |
| Almost no fine texture across the whole image: smooth color gradients, large saturated solid-color regions, glow on dark backgrounds, or rainbow color fields | Code-drawn gradients / vectors / shader visuals, not a 3D render (3D has material textures such as fabric or wood grain); still true when the entire frame moves |
| Music fills the video and the voice is singing (many sustained pitches) | Music video → song is likely AI-generated |
| Spoken narration + background BGM | Regular music bed → likely an existing library track (to be confirmed; AI workflows often use Suno) |
| Noise floor jumps at cuts | Audio follows the segments: native AI-video audio or live production audio |
| File contains GB 45438 AIGC hidden marker Label=1 | Declared AI-generated (only indicates the video as a whole was declared; still classify each shot individually) |
| Numerous small-text items in a light-colored panel | Embedded interface screenshot → real material |
| Loud, pitched sound remains during gaps in voice | BGM is present |
| Large near-black area with grain, uneven highlights, and faces | Night / low-light live action (flat dark regions caused by transcoding shadow areas are not a render indicator) |
| Face occupies ≥6% of the frame and is present for the whole shot while speaking | Live-action or digital-human close-up; flat wall / clothing regions do not count as evidence of rendering |

## Common Confusions (Check Each During Review)

**Live action vs. AI video**
- Live action: noise grain changes frame to frame; hands, text, and distant people look normal; physics are correct (fabric, liquid, collisions).
- AI: skin and lighting are overly perfect; background people or text are garbled; object edges “boil”; movement floats slowly; shots often freeze at the end.
- Frame rate: 24fps source (AI / film) vs. native 60fps (phone). Note: AI interpolated to 60fps leaves a sharpness cycle, `sharp_period_ac>0.45`.
- Deterministic analysis is weakest for this pair; **always combine VLM and your own visual inspection**.

**AI video in a cartoon 3D style vs. true 3D render**
- True 3D: geometry and materials remain stable frame to frame; hair and fabric follow physics; loops can be precise; many flat regions and few colors.
- AI: the same object deforms slightly within a shot; texture flickers; noise looks more photographic (>100 colors).
- Many “3D cartoon” accounts on Douyin use AI generation, but without an explicit marker, report only a leaning.

**Dark-background particle graphics vs. 3D render vs. AI video / night live action**
- Particle graphics (code-rendered): organs, human bodies, Earth, molecules, etc. are assembled from thousands of glowing points or thin lines, without continuous shading; often paired with a chapter card in the upper-left, leader-line labels, and animated numbers. Can be made with Three.js or AE Plexus / Trapcode; recreate as a code project.
- 3D render: continuous surface shading, materials, and shadows.
- Night live action / AI: highlights are objects and bokeh with shading, grain, or deformation.
- During review, `description` must specify what shape the particles form in each shot, their color and movement (particle flow, morphing, push-in / orbit), and the positions of callouts and numbers. Use this description in the report's “Code Compositing” shot-by-shot table. If you write only “particle background,” the remake will be just a blob of light.

**Code-drawn gradients / glow / color fields vs. 3D render**
- Code visuals: almost no fine texture across the frame, just smooth gradients, solid-color regions, glow, and text; common examples include gradient-spot backgrounds, frosted-glass cards, neon text, CSS 3D flip cards, fractal zooms, and plasma shaders. Even if the entire frame moves (drifting background, breathing glow), it is still code-rendered.
- 3D render: objects have material textures (fabric, wood grain, metal, plastic grain), cast shadows, and interact through lighting.
- A flat poster with added film grain: if removing the grain leaves solid-color regions, classify as code-rendered. When grain is heavy (tool measures noise σ≥3), the tool may not see through it; inspect visually.
- A smooth gradient slowly changing color can be mistaken for a cross-dissolve. The tool excludes it based on whether the rate of change is steady; if review shows one continuous background animation split into multiple shots, treat it as one shot.

**Code-rendered visuals vs. screen recordings / screenshots**
- Code-rendered: large type, brand colors, crisp vectors, animated element entrances.
- Screenshot: light background, dense small text, interface controls (buttons, icons, navigation), often scaled or scrolled as a whole.
- If a template contains an embedded screenshot, the underlying shot is code-rendered; list the screenshot separately under “Real Materials.”

**How to describe code-rendered shots**
- The tool measures the “Shot-by-shot motion timeline” in the report's “Code Compositing” section: position, appearance time, direction, speed curve, and color value of each element; elements appearing sequentially are combined into one “every X seconds” entry. The keyframe strip is `shots/shot_XXX_strip.jpg`; element screenshots and numbered composite are `shots/shot_XXX_elements.jpg`.
- Refer to them by number in `description`, specifying what each element is (for example, “1–12: rounded icon cards, popping in one after another”); do not repeat measured values.

**Still-image push/pull vs. slow AI-video push-in**
- Push/pull: rendered by the editing software at the timeline frame rate; every frame differs, with no 24→30 repeat pattern.
- AI push-in: has repeated-frame patterns from a 24fps source; the subject often has subtle movement (breathing, blinking).

**2D animation vs. code animation vs. AI animation-style video**
- 2D animation: characters perform; linework is stable and frame-accurate, often animated on twos (changes every two frames).
- Code animation: entrances and easing for text, graphics, and UI; no character performance.
- AI animation-style video: linework drifts between frames, details deform, 24fps source signature.

**Stop motion vs. AI video vs. live action**
- Stop motion: the same physical object is moved frame by frame; lighting is constant; slight flicker and staccato motion between frames; material shows fingerprints and rough edges.
- AI imitation of stop motion: the material itself changes between frames (clay texture drifts); no real stop-motion cadence.
- Tools often classify stop motion as AI (similar frame-rate patterns); during visual review, focus on material stability.

**Film footage vs. AI short drama vs. creator-shot live action**
- Film footage: recognizable actors or series; professional production lighting (key, rim, practical light sources in the set), depth of field, and shot / reverse-shot coverage; large ensembles, constructed sets and props, stunt doubles and wires in action scenes; text in the scene (signs, newspapers, screens) is legible; often has channel logos, platform watermarks, opening / closing credits, or a widescreen image embedded in letterboxing.
- AI short drama: faces are overly perfect and different characters look alike; hands, teeth, or text are wrong; few background people, often blurry; object and clothing textures drift frame to frame; shots are often 5–10-second solo close-ups. Disclaimers such as “cinematic effect” or “for dramatic purposes” are also common in AI short-drama explainers and are not evidence on their own.
- Creator-shot live action: the creator or client appears in talking-head videos, vlogs, unboxings, etc., shot on a phone or by a small crew without production-scale sets and crowds.
- If an explainer video inserts the creator's own talking-head footage or AI visuals, label each shot individually.
- When tools use only pixels, they may misclassify film footage as “AI video” or “live action” and mark it “to be confirmed”; correct the classification during review.

**Game visuals vs. 3D render vs. screen recording**
- Gameplay, game commentary, and game montages: underlying category is `screen_capture` (a recording of a game rendered in real time on screen), not `cg_3d`. Look for HUD elements such as health bars, mini-maps, crosshairs, skill icons, damage numbers, and chat boxes. For a remake, record the game name (if recognizable), viewpoint, and HUD positions in `description`.
- Game CG promos and cutscenes: no HUD, cinematic camera direction; classify as `cg_3d`.
- Both tools and VLM may classify game visuals with HUD as 3D or as a screen-recorded interface; use the HUD as the deciding evidence.

**Motion comics / comic dramas vs. 2D animation vs. AI video**
- Static comic panels with only push / pull / pan → `still_motion`; local animation over panels such as blinking, floating hair, or moving mouths → `anim_2d`; linework drifts and details deform frame to frame → `ai_video`.
- Motion comics often use AI images + local animation. Set `image_source` to `ai_image` or hand-drawn based on details such as linework and fingers.

**Static frames: AI image vs. real photo vs. rendered card**
- Rendered card (flat-shaded, few colors) → classify as code-rendered.
- The deterministic layer cannot distinguish AI images from real photos; defer to VLM. If indeterminate, write “image material (real/AI to be confirmed).”

## Cuts

- Hard cut: a spike in histogram distance and pixel difference, with more than 25% of the frame changing. An element popping in does not count as a cut.
- Jump cut / punch-in cut: same camera and background, but the person's position or shot size jumps in one frame. The changed area may be only 17% or more, but it is at least 2.5 times greater than the change in nearby frames; both adjacent frames are stable, and the image does not return to the pre-cut view.
- Flash, muzzle flash, strobe: the image brightens for one or two frames and then returns to the same image; not a cut. A flash-to-white transition that reveals a new image afterward is still a cut.
- Short shots: keep stable shots between two clean hard cuts, with a minimum duration of 0.12 seconds (rapid-fire inserts, opening cover frame); closer boundaries are part of the same transition, so retain only the strongest one.
- Cross-dissolve: middle frames are linear blends of the two endpoint frames (α between 0.2–0.8, residual <0.2); use optical flow to exclude push / pull motion.
- Fade in / out: brightness falls close to black or rises close to white and then returns.
- Transitions without a hard cut: count a boundary only when the image is stable before the transition, there is a transition in the middle, and the image is stable afterward; the endpoint images differ, and the middle can be explained as a fade / dissolve / wipe / slide. Do not count simple brightening / darkening of the same scene, or push-in and pan within a shot.
- Crop letterboxing and fixed top / bottom banners before measuring; transitions in the image inside letterboxing should not be diluted by the black bars.

**Transition types** (each shot's `transition`: `type`, start / end `start` / `end`, `duration`; directional transitions include `direction`)

| type | What it looks like | How to identify it |
|---|---|---|
| `fade` | Via black / white (`via`) | A solid black or white frame in the middle; the same image fades darker or brighter on either side |
| `flash` | White flash or light leak burning out, then revealing a new image | Middle approaches all white but is not a flat frame; or the first frame after the cut is very bright and then dims |
| `dissolve` | Cross-dissolve | Every middle frame is a linear blend of the two endpoint frames |
| `wipe` | Wipe (straight edge, circular, blinds, clock) | Examined by region: each area shows either the old or the new image, and the area of the new image increases steadily; `direction` is the direction the edge travels; `center_out` / `edges_in` indicate a circular opening / closing |
| `slide` | Slide (`mode`: `push` moves old and new together, `cover` slides the new image in, `reveal` slides the old image away) | Middle frames can be reconstructed by translating the endpoint images along a straight edge |
| `whip` | Whip pan: rapid pan with motion blur; the cut is hidden in the blur | Frames before and after the hard cut shift a long distance in one direction, with details smeared |
| `zoom` / `spin` | Zoom / spin into the next shot | Large scale or rotation changes estimated frame by frame across the hard cut |
| `blur` | Defocus and return to focus | Detail is significantly lower on both sides of the hard cut than during the rest of the shot |
| `glitch` | Glitch: offsets and old / new images flashing back and forth | Multiple hard jumps in the interval, with the image sometimes jumping back to the old shot |
| `shake` | Shaking around the cut | Large frame-to-frame displacements that cancel each other out |

Recognize whip, zoom, spin, blur, and shake only around a hard cut; the same movements without a hard cut are camera movement within a shot.
- Motion-graphics beat: inside a long shot, “hold → animation → hold”; if the held images differ by more than 12%, record it as an in-shot beat, not a cut.
