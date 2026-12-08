# rea-video: Instructions for Agents

- First-time setup: run `bash scripts/install_skill.sh` (installs the CLI and links the skill into common agent directories; requires ffmpeg and Python ≥ 3.10), then verify with `rea-video --help`.
- When a user asks to break down a video, identify how it was made, identify real materials, analyze music and sound effects, or remake it, **read `skills/rea-video/SKILL.md` first**, follow its workflow, and review low-confidence shots.
- Repository layout:
  - `skills/rea-video/`: the agent skill (workflow + references); contains usage instructions only, not developer documentation
  - `rea_video/`: CLI and breakdown logic; the model capability map is in `rea_video/capabilities/`, and capsule-cinema integration scripts are in `rea_video/integrations/`
  - `docs/`: user documentation; `docs/dev/` contains developer documentation (expanding the evaluation set and adding filming dimensions)
  - `eval/`: local evaluation set (only `eval/RESULTS.md` is checked in); `tests/`: local tests; both are listed in `.gitignore` and are not checked in
- Development conventions:
  - Set up the development environment with `pip install -e ".[ocr,dev]"` (`dev` includes pytest and jsonschema, required for tests and capability-map validation)
  - After changing rules, run `python3 -m pytest -q` and `rea-video eval eval/labels.yaml` / `eval/holdout*.yaml`, then update results in `eval/RESULTS.md`
  - After changing the capability map, run `python3 scripts/validate_capabilities.py --matrix`
- Never commit secrets; configure VLM through `--env-file`.
