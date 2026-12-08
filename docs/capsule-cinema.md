# capsule-cinema Integration

`remake`, `remake-run`, and `assemble` call `<capsule-root>/scripts/remake_reference.py`. `capsule-draft` runs `rea_video/integrations/to_capsule.py` in **capsule-cinema's own Python environment** (reading its `.env`). The interpreter is selected in this order: `--python` > `$CAPSULE_CINEMA_PYTHON` > `<capsule-root>/.venv/bin/python`. rea-video itself depends only on numpy/opencv/pillow/pyyaml.

```bash
CC=~/code/github/capsule-cinema          # capsule-cinema repository

# 1) Analyze (VLM is recommended; reuse capsule-cinema's Gemini configuration)
rea-video --env-file $CC/.env decompose ref.mp4 -o out/ref --vlm

# 2a) Generate a capsule draft (without changing capsule-cinema code; inject rea-video's analysis through tool_factory)
rea-video capsule-draft out/ref/breakdown.json \
    --capsule-root $CC --capsule-name my_ref_remake            # Add --write-capsule to write the result to capsules/

# 2b) Remake: plan from the intent and model → create jobs → generate with capsule-cinema → restore the original timeline and export a comparison
rea-video plan out/ref --model seedance-2.5               # Reads out/ref/remake/intent.yaml; final prompts go in remake/prompts.json
rea-video remake-plan out/ref/breakdown.json --capsule-root $CC
rea-video remake-run out/ref/remake/jobs.json --dry-run   # Preview the jobs
rea-video remake-run out/ref/remake/jobs.json             # Run for real (incurs costs)
rea-video assemble out/ref/breakdown.json out/ref/remake/results.json
```

- Generated shots: each generation call in a unit becomes a job. Inputs follow the plan (source video reference / one source keyframe per shot / first and last frames / text only), and prompts use the final versions in `remake/prompts.json`. Jobs are not created if plan validation fails.
- Still-image motion and static frames: no model call is needed; `assemble` recreates them locally using the measured zoom and pan parameters.
- Code-rendered and screen-recorded shots: the source is kept by default (`keep_original`). To rebuild them, use Remotion to implement the text tracks and layout from the report.
- Run only part of the plan: use `remake-run ... --only G2` for a generation unit, or `--only 2,5` / `--only shot_002` for units containing those shots. If any shot fails to produce a video, the command exits nonzero and records details in `results.json`.
- If capsule-cinema is not at the default path (`~/code/github/capsule-cinema`), set it once with `rea-video prefs capsule_root <path>` or pass `--capsule-root` each time. `remake-run` must match `remake-plan`; execution is refused if the path in `jobs.json` does not match.
