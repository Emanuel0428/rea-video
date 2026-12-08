# Visual Review Rules

Supplement to the workflow in section 1 of SKILL.md: how visual findings are combined with tool results, and several types of cases that are easy to misclassify.

## Fusion Rules

Based on empirical results (repository `eval/RESULTS.md`):

- When there is only one source of visual review (VLM alone or you alone), visual results can select only from the tool's top two candidates (an agent's visual review can select outside the top two if the fusion result lands exactly on that category). Do not change tool classifications when it has hard frame-rate or source evidence for “AI / live action / digital human” (24→30 repeated frames, native 24fps, native high frame rate ≥48fps, camera metadata, AIGC marker). For ordinary 30fps videos, pixel noise alone cannot distinguish live action from 30fps generated video; use the fused visual result. A transcoded shot with 24→30 repeated frames must not be reclassified as live action just because it “looks real.” If a shot itself has no repeated frames (native 30fps cadence), your live-action judgment is accepted, even if the whole video was not labeled native 30fps because its AI opening was mixed in; when none of the tool's top three candidates reaches 0.4 and your selected category is only slightly behind the second candidate, your judgment also takes precedence. Visual review is most useful for distinguishing 3D / code animation / screen recording. Exceptions are 2D animation, stop motion, and film footage: tools cannot measure these types, so accept your classification directly, but if only one source reviewed the images, keep “to be confirmed” in the conclusion.
- If both VLM and you have answered, classify the broad category first (generated / rendered / live action / screen recording / still image), then the subtype. If either of you supports the tool's top choice (same subtype or same broad category, such as the tool classifying AI video while you classify digital human), keep the tool's top-choice broad category; if both of you disagree with the tool, follow normal fusion.
- Shots marked “disagreement” (tool and VLM conflict on whether they are live action) must be reviewed: verify whether the evidence VLM described is actually visible in the screenshot; VLM can fabricate reasons.
- Shots listed in `review_tasks.json` as “the user changed the tool's classification from X to Y n times before” are types the user has repeatedly corrected; prioritize these.

## Rules When You Cannot Inspect Images (Important)

First confirm whether you can inspect images yourself (read `storyboard.jpg`, `shots/*.jpg`, and describe what is shown). **If you cannot inspect images and VLM is off:**

- **Do not overturn the tool's production-method classification** (live action / AI / 3D / code / screen recording). Pixel statistics (number of colors, flat regions, noise) are precisely the evidence the tool already used; repeating them will only yield the same or a worse conclusion. In tests, agents unable to view images classified AI-generated pencil sketches as “white-background layout cards” and glass-like 3D elements as “code interfaces.”
- What you can and should do: check the timeline and cut points, use the OCR text track to catch transcription errors, inspect levels in `stems/` to determine whether there is voice, read metadata (AIGC markers, platform-transcoding markers), and list low-confidence shots from the tool under “Open Questions.”
- Start the response by making clear that no visual model inspected the footage, so it is currently impossible to tell whether it is live action or AI; tool results are only leanings, and frame rate / noise evidence can be altered by interpolation or transcoding. Keep shots marked “live action or AI to be confirmed” exactly as they are; do not choose a side for the tool.
- Then tell the user how to add visual review: configure a model that can inspect images (set `GEMINI_API_KEY`, or `REA_VLM_BASE_URL` / `REA_VLM_API_KEY` / `REA_VLM_MODEL`, see `setup.md`) and rerun with `--vlm`, or use an agent that can inspect images.

## Source / Reference Footage: State Counterevidence Before Calling It AI

For realistic or handcrafted videos with a single continuous shot, no AIGC marker, and no 24→30 repeated frames (stop motion, overhead lifestyle videos, handmade miniature scenes), tools often classify them as AI. If visual review finds no clear AI artifacts (deformation, texture flicker, physics errors, garbled text), **do not assign high confidence**: write “AI or live action / stop motion to be confirmed (leaning X),” list evidence for both sides, and keep confidence at or below 0.7.

## Film Explainers and Montages: First Determine Whether Clips Come from Film or TV

When an image is embedded within letterboxing, tools will note “film-footage clues” in the evidence and mark the shot “AI video or film footage to be confirmed” or “live action or film footage to be confirmed.” The tool cannot determine who shot it; you must inspect it visually:

- Recognizable actors or series, production-scale lighting and sets, extras, channel logo or platform watermark, legible text within the scene → `film_footage`.
- Overly perfect faces, different characters that look alike, incorrect hands and text, drifting textures → `ai_video` (AI short-drama explainers use the same layout as explainers about live-action dramas; do not classify based on layout alone).
- Label the creator's own talking-head footage, inserted screenshots, and AI visuals individually by shot.
- Use `live_action` only for footage shot by the creator or client.

## Platform-Transcoded Videos (Files Downloaded from WeChat / Douyin / TikTok)

When metadata includes `Tencent CAPD MTS`, `Wxmm_`, or `vid:v…`, the tool sets `video_context.transcoded`. Recompression can erase sensor noise and introduce fake interpolation cadence, so:

- Noise-based evidence is invalid; “no noise” no longer indicates AI. The tool will mark these shots “live action or AI to be confirmed.”
- Evidence that remains reliable: 24→30 repeated frames (generation models often output 24fps; a native 30fps video with no repeats looks more like direct phone footage), AIGC hidden markers, and visual content (real hands, real surroundings, natural physics—this last one requires visual review or VLM).
- When evidence conflicts, prioritize **regular 24→30 repeated frames + AIGC hidden marker** over “no AI artifacts found visually”; do not reclassify the shot as live action. At most, write “leaning AI; live action to be confirmed.” Conversely, classify as live action only when the full video is native 30fps, has no repeated frames or AIGC marker, and looks normal on visual inspection.
- Files that have been recompressed and had their platform markers removed (download tools strip metadata; sample videos in repository `docs/cases/videos/`) will not be marked transcoded, but may also have fake interpolation cadence. For shots with only “sharpness cycles” and no repeated frames, the tool marks “AI or live action to be confirmed”; visual review can directly change the classification.
