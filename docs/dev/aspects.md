# Filming Analysis Dimensions (Aspects): How to Extend Them

Each dimension is a module under `rea_video/aspects/` that handles the full workflow for one question. Adding a dimension does not require changes to the pipeline, prompts, review templates, reports, or evaluations:

| Step | Method | Output |
|---|---|---|
| Per-shot measurement | `measure(ctx)`: sampled frames in `ctx.frames`, per-frame subjects in `ctx.subjects` (face / clearest region / frame center), motion and texture features in `ctx.features` | `shot.aspects.<key>.measured` |
| Visual-review questions | `shot_fields` / `video_fields`: `Field(key, display name, question, prefer)` | Automatically included in VLM prompts and `review_answers.json` |
| Per-shot interpretation | `interpret(shot)` | `shot.aspects.<key>.result` |
| Video-level summary | `summarize(shots, b)`: returns `result` (evaluable values), `lines` (summary lines), and `fields` (comparison of measurements / VLM / visual review / conclusion) | `breakdown.aspects.<key>` |
| Evaluation | `check(gt, summary)`, which by default compares fields in `result` | Define `aspects: {<key>: {<field>: acceptable value}}` in `eval/*.yaml` |

For fields with `prefer="seen"`, use the visual-review conclusion (agent takes precedence over VLM). For `prefer="measured"`, use the measurement and show visual-review findings alongside it.

Existing dimensions: `framing` (shot size, camera angle, composition), `camera` (handheld / static, camera movement, lens, equipment), `lighting` (key-light direction, contrast ratio, softness, color temperature, lighting setup + equipment; add entries to the `SETUPS` rule table), `editing` (pacing, number of camera setups, jump cuts, punch-in cuts, pauses cut from speech, proportion of inserts), and `format` (talking head / tabletop / handheld product shots / vlog).

To add a dimension, create an `Aspect` subclass, call `register(...)` at the end of the module, and import it in dependency order in `aspects/__init__.py`. Dimensions that depend on others (for example, `format` depends on `editing`) must come after them.
