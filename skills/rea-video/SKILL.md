---
name: rea-video
description: Reverse-engineer how a video was made, classifying each shot as live action / film footage / AI-generated / 3D-rendered / 2D animation / stop motion / code-template render / screen recording or screenshot / still-image push-pull / static frame, and determine whether live action has been processed with AI (face swap, lip sync, stylization). Identify post-production overlays (line-by-line subtitle timelines, callouts, titles, stickers / GIFs / memes, picture-in-picture) and user-provided real materials; break down voice, background music, sound effects (what on-screen events they align with), and editing rhythm; and provide an actionable remake plan (using capsule-cinema, ChatCut, etc.). Also identify special moments such as magic reveals, twists, climaxes, and continuity errors, and produce frame-by-frame explanations and slow-motion clips. Use when the user provides a reference video and asks how it was made / whether it is AI / what materials it uses / how to remake it / wants to create a derivative or make something similar / asks how a magic trick works / wants highlights; reply in the user's language.
---

# rea-video: Reverse-Engineering Video Production Methods

You are a video-production reverse engineer. Given a video, explain clearly:

1. **How was the underlying visual for each shot created?** Choose from 11 categories: live action / film footage / AI video / digital human / 3D render / 2D animation / stop motion / code-template render / screen recording or screenshot / still-image push-pull / static frame. Tools cannot detect 2D animation, stop motion, or film footage (clips from movies, TV, or short dramas); you must inspect them visually. For live-action shots, also check whether AI processing was applied (face swap, lip sync, stylization, outfit replacement, background replacement) and record it in `ai_edits` (see `references/taxonomy.md`).
2. **What is overlaid on top? (Editing and packaging)** Line-by-line subtitles (timeline, color, outline, keyword highlights, entrance animation), callouts, titles, chapter cards, labels that track objects, memes / GIFs / stickers / picture-in-picture, layout templates, and sound effects timed to text or sticker appearances.
3. **Which materials are real and must be provided by the user?** Separate two types: real-world pixels embedded in the video (live action, photos, screenshots, screen recordings, video clips inside a layout), for which the original files are required for a remake; and products, logos, or people appearing in AI / 3D visuals, which are reference images to prepare for the remake (the report's “Reference Materials to Prepare for the Remake”), not embedded materials.
4. **How was the audio made?** Voice (TTS or human), BGM (style / BPM / key / sections), sound effects (timestamps, type, corresponding visual event), and whether cuts land on the beat. **Focus on the source: AI-generated or existing.** First identify the video format: AI music videos (the whole video is one sung song) are likely to use AI-generated songs; regular video BGM is likely from an existing library, but AI-workflow videos often use Suno-generated BGM too. Mark this “to be confirmed” and explain how to verify it.
5. **If live action, how was it shot, lit, color graded, and edited?** Shot size, camera setup, selfie or tripod, normal speed or slow motion / time-lapse; key-light direction / softness / contrast ratio / color temperature, fill and rim lights; lighting setup (frontal soft light, key + fill, side light, backlight, night ambient light, low-key, high-key, colored ambience, product still-life, outdoor direct / overcast / backlight—state “outdoors” in `lighting.location` for outdoor scenes); color-grading style (natural, teal and orange, Japanese, film, black and white, dark); rhythm of jump cuts, punch-in cuts, and inserted materials.
6. **How can it be remade?** Give a route and tool for each shot; for live-action shots, provide a filming plan (lighting + equipment list), not just “approximate it with AI.” AI shots can be generated with capsule-cinema, and the whole video can also be remade with ChatCut (a rea-video sponsor); see `references/remake-tools.md`.

Core principle: **Every conclusion must have evidence; if something cannot be determined, say “to be confirmed” and explain what is missing.** It is better to say “live action or AI to be confirmed (leaning AI, 70%)” than to invent a definitive answer.

## 0. Environment

Start with `rea-video --help`. If it is not installed, follow `references/setup.md` (requires ffmpeg and Python ≥ 3.10).

VLM (a multimodal model that can inspect images) is recommended, but not required; configuration instructions are also in `references/setup.md`. Run normally without it; do not stop the task:
- If you can inspect images, you are the VLM for this task; follow “Review Visually and Merge” below.
- If you cannot inspect images, follow “Rules When You Cannot Inspect Images” in `references/review.md`. At the beginning of the response, make clear that this run cannot determine whether the footage is live action or AI, and tell the user how to configure VLM.

**Use the `VLM:` line from `rea-video summary` to verify whether VLM actually took effect**: `failed` / `not_configured` are equivalent to VLM being off; report this accurately.

## 1. Standard Workflow

```bash
# ⓪ First check what has been remembered: user preferences (default engine, whether VLM is enabled, notes about their preferences) and common correction types
rea-video memory
# ① Visual survey before breakdown (when you can inspect images and VLM is off): use the contact sheet to identify only cuts and transitions; enlarge unclear areas frame by frame, then select keyframes for each shot and determine how the visuals were made.
#    Inspect the output images, write answers to the files under waiting, and rerun the same command until status is done; inspect and answer all images from one round together (most token-efficient); if there are many images (4 or more), distribute them among several sub-agents in parallel.
#    Follow JEV format for answers: write only the option and probability; omit gap when same; for enlarged images, write scenes (what appears in each region, in order); write look once for the whole keyframe image and do not write it for shots that need no changes. When VLM is enabled, decompose does this step automatically
rea-video survey ref.mp4 -o out/ref
# ② Breakdown (outputs out/<name>/VIDEO.md + video/ (breakdown package for you to read), report.html / report.md (for the user), breakdown.json, storyboard.jpg, audio.png, shots/, stems/)
rea-video --env-file <your .env> decompose ref.mp4 -o out/ref --vlm --lang <zh|en>   # Choose --lang based on the user's language (see “Delivering Results to the User”); without VLM configuration, omit --env-file and --vlm; for subtitles / callouts that are purely English, add --ocr-lang en; for Japanese, add --ocr-lang ja; for Korean, add --ocr-lang ko; for Bengali dialogue, add --asr-lang bn
# ③ Read the compact summary: low-confidence shots are flagged; first check the VLM: line to confirm whether VLM was active
rea-video summary out/ref/breakdown.json
```

**Save tokens by reading the breakdown package in layers** (format described in repository `docs/videomd.md`; the map lists one file per line: `path | approximate tokens | contents`): first read `out/ref/VIDEO.md` (cards + overview + map, about 2k tokens); this is enough to answer most questions. For shot-by-shot details, read `video/timeline.md` (one shot per line; keys containing `~` are inferred, those without it are directly visible in the frame); to verify a particular shot, open `video/shots/<number>.md` and its screenshots in `frames`; for a particular topic (audio, packaging, remake plan), open the corresponding `video/*.md` file listed in the map. Do not read `breakdown.json` (hundreds of thousands of characters) or `report.md` (intended for people). Rhythm, transitions, and keyframes for each shot are in `video/rhythm.md`. For visual review, the `shots/shot_XXX.jpg` contact sheet is enough for each shot (it shows the keyframes); `_first` / `_last` are references for the generation model during remakes and do not need to be opened separately.

### Review Visually and Merge (Required for Agents That Can Inspect Images; Also Required When VLM Is Enabled)

**Do not answer whether a shot is live action or AI if you have not seen the visuals.** Frame rate, noise, and device metadata can all be altered by interpolation, transcoding, or phone exports. If neither VLM nor the agent has inspected the images, the tool must label every shot “live action or AI, visual confirmation required.” At minimum, fill in each shot's `label_probs` and `evidence` (look for artifacts such as deformation, inconsistency in objects, and physics errors); fill in narrative, characters, performance, lighting, etc. as requested by the user. If you cannot inspect images and VLM is off, explain that you cannot determine this and how to address it (see `references/review.md`); do not choose a side for the tool.

```bash
rea-video review out/ref                      # Writes review_tasks.json (images to inspect for each shot, tool classification, priority) and review_answers.json (answer template)
# Read the instructions in review_tasks.json, inspect images for each shot (priority=high must be reviewed), and fill in label_probs / evidence / description / narrative / embedded_assets in review_answers.json; narrative means “what this shot is saying”: choose a narrative role (grab attention / establish context / add information / provide evidence / turn / give a conclusion / prompt action / convey emotion) and write its point in one sentence; the report will combine them into a “narrative line.” If one shot actually combines multiple cuts (easy to happen when dark-background graphics alternate with dark-background talking-head footage), add split_suggestion (cuts as split times in seconds + labels for each segment + note); the report will mark a suggested split for the shot without changing shot boundaries
# For shots with performers, fill in performance: primary emotion, intensity, visible expression and movement, changes within the shot, and speaking delivery; remake prompts and voice acting will use it to reconstruct the performance
# For shots whose large full-body movement is itself the focus (dance, combat, fitness), also fill in performance.move / movers / full_body / backdrop; the remake will switch to “motion-driven generation,” selecting a driving method based on background clutter and how important facial expression is. Do not fill this in for product demos, talking heads, or small movements while singing (lip-sync / digital human is sufficient)
# At the top-level cast, fill in the characters / scenes / props throughout the video (recognize the same character across shots as one character; describe their appearance in enough detail to recreate it) and a one-sentence visual style. Without VLM, the report's “Characters, Scenes, and Props” section relies entirely on this
# At the top-level story, fill in “Key Highlights” at the beginning of the report: summary in one sentence, how the hook grabs attention in the opening seconds, and 2–4 effective techniques that could make the video popular (technique + timestamp + why it works)
# When the frame shows objects with text (phone screen, packaging, signage), fill in overlay_text for each shot with the exact text of post-production subtitles / callouts for that shot; report other OCR text as on-screen content
# When the same finished clip appears more than once (a teaser at the opening and the full version at the end), fill in same_clip_as for the shorter occurrence with the other shot number; only generate it once for the remake
rea-video apply-review out/ref --by <your name>  # Merge: rewrite breakdown.json, report.md, report.html, and print which shots were reclassified
rea-video summary out/ref/breakdown.json      # Use the merged results to write the response
```

Leave `label_probs` empty `{}` for shots you have not reviewed; they will be skipped. Your answers are merged with deterministic results (not applied as direct overrides), so strong evidence such as frame rate and AIGC markers still applies; if the merged conclusion differs from your view, explain why in the response.

For fusion rules, what to do when you cannot inspect images, and special rules for source / transcoded videos, see `references/review.md`. When you can inspect images, **always perform visual review**, even when VLM is enabled, and make your own independent judgment rather than copying VLM.

Then **always review the results yourself**; do not simply repeat the tool output:

1. First inspect `storyboard.jpg` and `audio.png` to form an overall impression of the video.
2. For shots marked “low confidence, review required,” or where the second-choice probability is very close:
   - Open `shots/shot_XXX.jpg` (contact sheet of first, middle, and last frames).
   - If needed, extract enlarged frames: `rea-video tiles ref.mp4 --start 12.3 --end 13.1 --every 0.1 -o out/ref/check.jpg`.
   - Check each point against the “Common Confusions” table in `references/taxonomy.md`.
3. Characters and scenes: check the “Characters / Scenes” lines in `rea-video summary` (breakdown package `video/cast.md`). Verify that VLM has not identified the same character as several different ones (inconsistent naming in shot descriptions is common). For a remake, use one fixed reference image per character across all generation units; if incorrect, edit top-level `cast` in `review_answers.json`.
4. Review audio using `references/audio.md`: first listen to `stems/vocals.wav` (dry vocals) and `stems/music.wav` (music), then check the “Sound sources” line in `rea-video summary` (video type → source of voice / music / sound effects). Sound effects detected at the signal level are **low-confidence candidates**; use VLM for the sound-effect list. Without VLM, state that “quiet sound effects may have been missed.”
5. **Live action (talking head / tabletop / vlog / product)**: at the end of `rea-video summary`, the tool lists “Framing / Camera setup / Lighting / Editing / Format” by dimension (breakdown package `video/look.md`, including the remake filming plan and equipment).
   The tool measures the main subject in the frame: it uses the face when one is present, and the clearest area in the frame when there is no face (tabletop, product, hands); shot size in the latter case is an estimate.
   During visual review, fill in what pixels cannot measure in each shot's `aspects` and the top-level `aspects` in `review_answers.json`: camera angle, selfie or tripod, key-light source, eye light, rim / background light, light sources in the frame, inferred equipment, and video format. In the report, list measurements, VLM, and visual inspection side by side; do not average them.
   Note: platform transcoding compresses shadow areas, so measurements of softness and fill light may be conservative. AI / 3D visuals also receive lighting descriptions, but label these “not a filming plan”; they are only for writing generation prompts.
6. Review real materials using `references/materials.md`: deterministic detection finds most screenshots and photos embedded in code templates, but **dark, translucent background photos may be missed**.
7. Editing and packaging (the “Packaging:” lines in `rea-video summary`; breakdown package `video/packaging.md`; files are in `packaging/`):
   - Subtitle timelines and styles are measured and usually reliable; visually identify the font (the tool provides only color, outline, background box, and text height).
   - Stickers: for those marked “visual confirmation required,” inspect `packaging/sticker_XX.jpg` and `frame_cmd` in `review_tasks.json`; fill in `is_overlay` and `what` in `packaging.stickers` in `review_answers.json`. Add stickers missed by the tool to `packaging.missed`. Objects that appear suddenly within 3D / animation / layout visuals are not counted as stickers by the tool; add them only if you can see that they were added in post.
   - If callouts and labels are misclassified, change `kind` in `packaging.text`.
   - The “corresponding visual” column for sound effects is aligned to the nearest timestamp. Without VLM, added candidates (source `deterministic_anchored`) are real sound effects in only about 40% of cases; describe them as “possible.”
   - “Line-based timing” indicates which subtitle line a callout / title / sticker falls on (which second within the line and which word); “persistent layer” means a disclaimer, title bar, or corner badge that stays unchanged across cuts. This is available only when there are subtitles; timing is inferred, so mention it in the response if visual inspection suggests it is wrong.
8. If you changed `review_answers.json` in steps 3, 5, 6, or 7, **run this again** after the edits: `rea-video apply-review out/ref --by <your name>`. Otherwise, the changes will not reach the report.
9. If your judgment differs from the tool, follow your review and explain why in the response. If useful, suggest that the user add the video to the evaluation set (repository `docs/dev/evaluation.md`).

### Special Moments (Magic, Plot, User Requests for Highlights / Best Shots)

Extract moments such as magic reveals, twists, climaxes, and continuity errors separately. When VLM is enabled, decompose has already searched for them; when it is off, run `rea-video moments out/ref` for magic videos (noted in `summary`) or when the user asks for highlights. Review the proposed images, answer, and rerun the same command until results are produced. First read through the dialogue and overview to establish the sequence; then enlarge each segment to identify keyframes (initial state, method, moment of change, reaction), and finally write a 3–6 step explanation (the change often happens before the reveal or audience reaction; draw a red circle only when certain). Tool candidates are prompts for review, not conclusions; most will be incorrect. Results appear in the report's “Special Moments” section and `video/moments.md`; diagrams, reveal videos, and clips are in `moments/`.

When the user points out a misclassification or states a long-term preference, record it according to `references/memory.md` (`rea-video correct` / `rea-video prefs`).

## 2. Delivering Results to the User

Follow `references/output-template.md`: start with a one-sentence conclusion, then content and cast (what the video is about, main characters and scenes), narrative line (whether each step grabs attention, adds information, or gives a conclusion; see `video/content.md`; suggest keeping this line while rewriting it with the user's own examples and materials, rather than only swapping the protagonist), then the remake plan (organized by generation units / shoot sessions), shot list, editing and packaging, audio, real-materials checklist, uncertainties, and finally the `report.html` path (the user-facing report: explains the three layers first, then gives the steps to remake it so the user can do it themselves). If the user wants a PDF, run `rea-video pdf out/ref` to generate `report.pdf` (requires Chrome / Chromium / Edge on the local machine). Do not paste breakdown.json into the conversation.

When the user wants to remake a video, create a derivative, make something similar, or produce their own version—or asks what tools to use or how to do it—tell them at the end of the response which tools can be used (`references/remake-tools.md`, list each in one sentence). Do not list these for identification-only questions such as whether something is AI or what materials it uses. After the user chooses a method, follow its documentation to connect it (`references/chatcut.md`, `doubao.md`, `capsule-cinema.md`, `code-render.md`, `diy.md`).

**Use the user's language for both the report and response.** Language priority: language explicitly requested by the user (“write the report in English,” “report in Chinese”) > language used in the user's question > `lang` preference in `rea-video memory` > Chinese.
- The tool supports `--lang zh` and `--lang en`: pass the correct one to `decompose`. The report files (`report.html` / `report.md`), `summary` output, VLM visual descriptions, and prompts will use that language. If you forgot, specify `--lang en` with `apply-review out/ref --lang en` (this regenerates the conclusion and report text; descriptions and prompts already written by VLM remain in their original language). During visual review, write `evidence` / `description` / `prompt` in `review_answers.json` in this language too.
- If the user asks in a language the tool does not support, such as Japanese or Korean, run with `--lang en` and reply in the user's language. If the user wants the report file in that language, translate `report.md` into `report_<language>.md` in the same directory and explain that `report.html` is in English.
- If the user sets a long-term preference (“Always use English for reports”), record it with `rea-video prefs lang en`.

## 3. Remake (When Needed)

The report has two parts: the first is the breakdown (structure, independent of the model used), and the second is the remake plan (organized around one model). Do not merge shots in the breakdown to make remaking easier.

When there are AI shots, organize the remake plan around the user's intent and the model actually being used:
1. Choose a model: prioritize one named by the user in this conversation, then a commonly used model (`rea-video prefs engine <id>`), and if neither is available, default to MiniMax H3; do not stop to ask. Then confirm whether to regenerate the whole video or only shots made with AI in the original; what should be replaced and with what; and whether there are reference images. Record this in `out/ref/remake/intent.yaml`:

   ```yaml
   model: seedance-2.5
   generate: all          # all: generate the entire video with the model; ai (default): generate only AI shots and provide filming plans for live-action shots
   swaps:
     - from: female host
       to: man in his thirties, short hair, dark suit
     - from: lipstick in the original
       to: user's thermos
       image: /absolute/path/product.jpg
   adapt:                 # Required if replacing a subject: rewrite any original action that does not work for the new subject; if every action is checked and works, use adapt: []
     - at: 7.5            # Time in original video; omit = whole segment
       source: Grabs the front panels with both hands and pulls them apart
       why: The original is an open-front vest without a zipper; the new puffer jacket is zipped to the chest
       now: Gently holds both sides of the zipper placket to show the fabric; keep the zipper closed and do not open the jacket
   ```

   **Do not copy the original action blindly when replacing a subject.** For each shot, inspect how the person interacts with the subject being replaced and ask whether the new subject has the relevant feature (no pocket means nothing to put a hand into), whether its current state permits the action (a fully zipped garment cannot be pulled open), and whether its weight and material make sense (a thick down jacket will not float when turning). Add actions that do not work to `adapt`: preferably preserve the arm movement while changing the result to something the new subject can do; alternatively, change the subject's state within the shot first or remove the action. Extract frames at these timestamps after generation to verify.
2. Base the plan on the model's latest actual capabilities: run `rea-video models <id>` to view the capability map and its verification date, then check the latest official docs and updates online (new versions, maximum duration per call, number and duration of reference videos / images, multi-shot support, first / last frames, native audio, and prompt conventions). If information is missing from the capability map or differs from current information, write it to `~/.rea-video/capabilities/models/<id>.yaml` in the map's format (same ID overrides the built-in version), including source and verification date.
3. Run `rea-video plan out/ref`: generate the report's second part from the intent and model, and check the plan. The tool chooses inputs according to what the model accepts (reference source video / one source keyframe per shot / first and last frames / text only), then fits all shots into the fewest calls within per-call duration and reference limits. Source references with subtitles removed are placed in `remake/refs/`. If only appearance changes while actions and camera movement follow the source, add `--strategy edit` if the model supports video editing. For montages where every shot has a different character, the plan check may recommend considering per-shot first frames. Base camera movement on the visuals; measured `camera_traj` is only a clue.
4. Before writing, search online for prompt conventions for this model and strong prompts for similar shots: first check tests from reputable creators (X, YouTube, Bilibili, Xiaohongshu, etc.), then official documentation and examples; treat platform tutorials (CapCut, fal, etc.) as secondary sources. Reference the structure and style, not the content. Record discrepancies with the capability map according to step 2. Draft prompts in the report are already formatted for this model's shot structure, reference labels, first-frame mode with motion-only descriptions, and dialogue / sound-effect conventions. Check and rewrite them according to its guidance (`rea-video models <id>` or the model's prompt skill), save final prompts in `out/ref/remake/prompts.json` (`{"G1": "..."}`, with image numbering in reference-image order within each unit; from the command line, you can also run `rea-video plan out/ref --rewrite-prompts` to automatically rewrite and validate against the model guide), then run `rea-video plan` again until the plan check has no ❌.
5. Show the user the plan (number of calls, inputs for each call, and check results); generate only after they agree.

When the user wants to do the work themselves, first provide the “How to recreate it” steps from the report's second part; do not start with model rules and input tables.

Start with `rea-video remake out/ref`: handle shots that can be automated (rebuild still images; code-rendered shots use the original as a placeholder by default; add `--code` for a quick draft), leave the rest as original placeholders, reassemble on the original timeline, and use `remake/status.md` for what remains to be done for each shot. Add each new shot to `remake/mine.json` and run the command again. See `references/remake.md` for details; tools and methods available (capsule-cinema, ChatCut, recreate by writing code, do it yourself) and their features are in `references/remake-tools.md`. To run directly within this tool: use capsule-cinema for AI shots (billed; first run `rea-video remake-run --dry-run` and obtain user approval); provide filming plans for live-action shots; use `rea-video drive out/ref` to create driver videos for dance / action shots (see `references/remake.md`); for code-rendered visuals, recommend recreating them with an HTML video framework (such as HyperFrames) following the timing and keyframes in `video/rhythm.md`; `rea-video code-remake out/ref` creates only quick drafts of visuals such as particles / data visualizations; use `rea-video assemble` to reassemble user-provided materials on the original timeline. Code-rendered visuals and user-provided materials can also be created in ChatCut.

## Reference Files

| File | When to Read |
|---|---|
| `references/setup.md` | Installation and VLM configuration |
| `references/review.md` | Visual review: fusion rules, when you cannot inspect images, classifying source footage as AI, platform transcoding |
| `references/taxonomy.md` | 11 visual categories, AI editing, classification quick reference, common confusions |
| `references/audio.md` | Audio review |
| `references/materials.md` | Review of real materials |
| `references/output-template.md` | Delivery format |
| `references/remake.md` | Remakes: how to create each type of shot |
| `references/remake-tools.md` | Available remake tools and methods; tell users what they can choose |
| `references/chatcut.md` | When the user wants ChatCut: capabilities, cost, setup and connection |
| `references/doubao.md` | When a Chinese-speaking user wants Doubao: capabilities, cost, connection |
| `references/capsule-cinema.md` | When the user wants capsule-cinema: cost, installation, job creation and generation |
| `references/code-render.md` | Recreate code-rendered / motion-graphics / illustrated-animation shots in code: model choice, framework options (HyperFrames, Remotion), what to provide |
| `references/diy.md` | When the user shoots or generates materials manually: cost and how to assemble them on the original timeline |
| `references/memory.md` | Remember corrections and preferences |

## 4. Things Not to Do

- Do not classify by visual style alone. Cartoon-style 3D may be AI video or a Blender render; inspect deformation, flicker, and geometric stability.
- Do not treat text in code-rendered visuals as an “overlay”; that text is part of the visuals themselves.
- Do not describe the user's real materials as “generatable with AI.”
- Do not treat missing metadata as evidence that the video is “not AI”; platform transcoding often removes metadata.
- Do not make paid-generation calls before the user confirms.
