# capsule-cinema

An open-source local generation workflow: https://github.com/JuneYaooo/capsule-cinema

## What It Can Do

rea-video handles the breakdown and remake plan; capsule-cinema handles generation, assembly, and acceptance checks. `rea-video remake` / `remake-run` / `assemble` delegate to it.

## Cost

- capsule-cinema itself is free and open source; it runs locally.
- Users configure models and keys themselves; model calls are billed by the model platform.
- Before generating, run `--dry-run` to show the user the number and cost of calls; proceed only after they agree.

## When the User Wants to Use It: Set It Up and Connect It

Set it up and connect it for the user so they can start directly. Before installing, explain what will be installed and where it comes from; the user decides about paid actions. Do not ask again for information already known (reference video, report, what to replace).

1. If it is not installed (`rea-video remake-plan` reports that the repository cannot be found), follow the installation instructions at https://raw.githubusercontent.com/JuneYaooo/capsule-cinema/main/docs/install.md; after installation, run `rea-video prefs capsule_root <installation directory>` to record the location. Use the Python environment with its dependencies installed for `remake-run` (`--python`).
2. Ask the user to enter their own keys in `.env` in the installation directory. Tell them only which variable names to set; do not ask them to paste keys into the conversation.
3. Ask which model and what they want to replace, following “Remake” in SKILL.md; generate a plan with `rea-video plan`, then create jobs, run dry-run, generate, and assemble them back into the original timeline as described below.

## Running It

`prepare` calls `rea-video remake-plan` to create jobs and the handoff file `remake/handoff.json` from the plan in the report's second part (one job per call for each unit, using the final prompts in `remake/prompts.json`). If the plan check contains ❌, it will not create jobs. `run` generates; `assemble` splits the output back into individual shots at the original cut points, assembles it, and validates the structure. The plan does not accommodate the execution environment: if capsule-cinema does not yet support a model, `remake-run` will error. In that case, give the prompts and references in `remake/refs/` to the user to generate on the model's own platform.

Generation must use capsule-cinema's own Python environment. `rea-video remake-run` / `capsule-draft` automatically searches `$CAPSULE_CINEMA_PYTHON` or `<capsule-root>/.venv/bin/python`; you can also specify it with `--python`.

```bash
CC=$CAPSULE_CINEMA_ROOT   # capsule-cinema repository path
cd $CC
python3.12 scripts/remake_reference.py recipes /abs/out/ref                 # First check whether there is a suitable recipe; if so, use it; otherwise continue with the general workflow below
python3.12 scripts/remake_reference.py prepare /abs/out/ref                 # Create jobs and handoff files; no charge
python3.12 scripts/remake_reference.py run /abs/out/ref/remake/jobs.json --dry-run   # Show the user the jobs first; --only G2 runs just one unit
python3.12 scripts/remake_reference.py run /abs/out/ref/remake/jobs.json    # Run after user approval (billed)
python3.12 scripts/remake_reference.py assemble /abs/out/ref                # Reassemble on the original timeline + compare.mp4 + structural validation
rea-video capsule-draft out/ref/breakdown.json --capsule-root $CC --capsule-name xxx [--write-capsule]
```

- The `executor` values in jobs.json:
  - `capsule_cinema`: call a model to generate
  - `local_ffmpeg`: rebuild a still image locally
  - `keep_original`: retain the original, e.g. code-rendered visuals, screen recordings, or real materials
- `user_assets`: real materials the user needs to provide for this shot. Generation results are approximations; remind the user of this.
- `capsule-draft`: injects breakdown results through capsule-cinema's built-in `tool_factory` without modifying capsule-cinema code; generated recipe drafts default to `review_required`.
