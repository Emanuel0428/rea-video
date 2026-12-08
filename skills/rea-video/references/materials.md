# User-Provided Real Materials

**Definition**: Pixels in the frame that were not generated or rendered by the production team, but brought in from the real world. This includes live-action video, real photos, web/app screenshots, screen recordings, video clips played within a layout, and overlaid logos / product images. The user must provide the original files for a remake; **do not suggest generating these with AI**.

**Keep separate from “reference materials”**: Products, logos, and people appearing in AI video, digital-human, or 3D visuals are pixels created by a model or renderer, so they are not real materials. Record them in `material.references`; the report calls them “reference materials to prepare for the remake,” and they are supplied to the model as reference images (`@imageN`). Products in live-action footage are props and are also recorded as references.

## How the Tool Labels Them

- **Full frame**:
  - Live action → live-action video material
  - Screen recording / screenshot → screen recording or interface screenshot (a still image is a screenshot)
  - Still / push-pull from a photo or screenshot → real photo or screenshot
  - Still image with unknown source (VLM not enabled) → “image material (real/AI to be confirmed)”; do not count as real material
- **Embedded** (detected only in rendered visuals: code-rendered, screen-recorded, 3D, or rendered cards):
  - Photo-texture region: high grayscale entropy, not flat-shaded, and outside the subtitle band → photo / image material; **label “real or AI to be confirmed”** (an image embedded in a template may also be AI-generated). Confirm with VLM or inspect it yourself.
  - Light-colored panel + at least 6 small-text items in one frame → interface screenshot (count directly as real material)
  - Motion within a region while surrounding areas remain still → embedded video clip or screen recording
- **VLM**: entries in `embedded_assets` with `is_real_material=true`. If the underlying image is a rendered layout (code, screen recording, still), count it as embedded material. A VLM `real_footage` entry should be recorded as an “embedded video clip” (it may itself be AI-generated). If the underlying image is AI video / digital human / live action, or a product, logo, or person in 3D, record it as reference material.

## Known Misses

- Dark, translucent photos used as atmospheric backgrounds (for example, mediank's NASA background image): texture contrast is too low for deterministic detection. Inspect the background when you see a dark template.
- Dark-theme web screenshots: they are not light-colored panels and may not be detected; look for a browser or interface frame.
- Small logos or product images overlaid on live-action or AI visuals: the deterministic layer does not run embedded-image detection on photo backgrounds (to avoid false positives); rely on VLM.

## Empty B-roll from Stock Libraries

Live-action establishing shots unrelated to the main subject—city aerials, time-lapses, landscapes, business people, close-ups of hands—are often licensed from stock libraries rather than shot by the creator. The tool labels them “live-action video material.” In visual review, note “likely stock footage” in `description`; list them separately from creator-shot footage in the deliverables. For a remake, find similar footage from a stock site; do not ask the user for the original.

The same applies to film footage (`film_footage`): state in the deliverables “find the corresponding original footage; commercial use requires authorization,” rather than describing it as the user's own material.

## How to List Them in Deliverables

List each item with: shot number, time, material type, position in the frame, content description, and “What you need to provide for the remake: …”.
