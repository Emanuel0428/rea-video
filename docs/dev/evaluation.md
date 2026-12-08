# Expanding the Evaluation Set

Install the development dependencies first: `pip install -e ".[ocr,dev]"`.

1. Add an entry to `eval/labels.yaml` (or create another YAML file):
   - `label`: can be a list of acceptable labels
   - `segments`: ground-truth segments
   - `real_material`: whether real materials were used
   - `cuts` / `cut_tolerance`: ground-truth cut points
   - `audio`: `{voice, music, sfx, bpm, key}`
2. Record the source of each ground-truth label in the `source` field, in order of reliability: production records (`timeline.json`, `manifest`, `cues.py`) > platform AIGC labels > manual inspection (mark visual estimates as “uncertain”).
3. Run `rea-video eval eval/xxx.yaml -o out/eval_xxx`. When changing only classification rules, there is no need to decode the video again: evaluation reclassifies cached features. Changes to video measurement code (decoding, shot detection, features, audio, packaging) trigger automatic re-decoding, so new code is not scored on stale features. Use `--fresh` to rerun everything or `--only id` to re-decode only the specified video. If a listed path cannot be found, the tool uses the backup at `eval/media/<id>.<extension>`; any remaining missing files are listed under `missing` in the summary. `by_resolution` / `by_camera` in the summary split accuracy and error direction by resolution tier and camera movement. Compare these before and after a rule change to see whether errors concentrate in a particular kind of footage.
4. Prevent overfitting by keeping at least one holdout set that is **run for the first time only after the rule change**. Record its results in `eval/RESULTS.md`.

## Benchmarks for Transitions and Speakers

There are no existing annotated videos for these two tasks, so evaluate them using synthetic samples with known answers:

```bash
# Transitions: take visually stable shots from the supplied videos, pair them with 47 transitions (ffmpeg xfade plus custom whip-pan / rotate / zoom / glitch / shake / blur effects),
# each at 0.3 / 0.6 / 1.0 seconds. A transition is detected if exactly one boundary is reported and it falls inside the transition; its type is correct if it belongs to the right family.
python3 scripts/bench_transitions.py a.mp4 b.mp4 c.mp4 --out out/bench_transitions --pairs 5

# Speakers: each input is a video of one person speaking. Dry speech is divided into 2–7 second clips and alternated into a dialogue; music (`--music`) and interruptions (`--overlap`) can be added.
python3 scripts/bench_speakers.py a.mp4 b.mp4 c.mp4 --out out/bench_speakers --music bgm.mp4
```

After changing `shots.py` / `transitions.py`, check both sides: use the synthetic benchmark to verify transition types, and the ground-truth cut points in `eval/film.yaml`, `koubo.yaml`, and `daihuo.yaml` to check for over- or under-detection in real footage.
For cut-point evaluation, a labeled cut counts as found if it falls within a transition’s start and end times (the annotator and detector may choose different frames within a half-second wipe).

