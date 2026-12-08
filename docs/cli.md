# CLI Reference

You normally do not need to type these commands yourself: give the repository and video to an agent, and it will use the workflow in [SKILL.md](../skills/rea-video/SKILL.md). This page is for running commands directly or seeing what the agent is doing.

## Installation

Requires Python ≥ 3.10 and ffmpeg (macOS: `brew install ffmpeg`; Ubuntu: `apt install ffmpeg`).

```bash
git clone <repository> && cd rea-video
pip install -e ".[ocr]"          # numpy / opencv / pillow / pyyaml / onnxruntime + optional OCR
rea-video --help
bash scripts/install_skill.sh    # Optional: install the CLI and link the skill into common agent directories
```

Installing `[ocr]` manually also installs `opencv-python`, which conflicts with the `opencv-python-headless` package used by rea-video because both provide the `cv2` directory. After installation, run:
`pip uninstall -y opencv-python && pip install --force-reinstall --no-deps "opencv-python-headless>=4.8,<5"` (`install_skill.sh` does this automatically).

Claude Code can also install the skill as a plugin (the CLI still requires `pip install`; the skill checks for it on startup):

```text
/plugin marketplace add JuneYaooo/rea-video
/plugin install rea-video@rea-video
```

The first breakdown automatically downloads an approximately 67 MB voice-separation model to `~/.cache/rea-video/models`. A 30-second video takes about one minute without VLM.

After installing the skill, ask Claude Code, Codex, or zcode: “Break down this video xxx.mp4 and assess whether it was AI-generated.” The agent follows [SKILL.md](../skills/rea-video/SKILL.md): check memory, analyze, review selected frames, then deliver using the template.

## Quick Start

```bash
# 1. Deterministic analysis only (offline and free)
rea-video decompose ref.mp4 -o out/ref

# 2. Add a VLM (recommended, but optional) for more accurate live-action / AI / 3D classification
#    Use Gemini directly (change the model with REA_GEMINI_MODEL); video clips include audio
export GEMINI_API_KEY=...
rea-video decompose ref.mp4 -o out/ref --vlm
#    For another multimodal model:
#    export REA_VLM_BASE_URL=https://.../v1 REA_VLM_API_KEY=... REA_VLM_MODEL=gpt-4o
#    Or put configuration in a file:
#    rea-video --env-file <path> decompose ref.mp4 -o out/ref --vlm
#    If all VLM calls fail, processing continues. The report and `rea-video summary` show that
#    all calls failed and the run is equivalent to one without VLM.

open out/ref/report.html

# 3. Without VLM, let a vision-capable agent (zcode, Claude Code, etc.) inspect the frames
rea-video survey ref.mp4 -o out/ref  # Review the overview, then inspect uncertain sections until done
rea-video decompose ref.mp4 -o out/ref   # Split shots using survey's cut points
rea-video review out/ref             # Create per-shot image-review tasks and an answer template
rea-video apply-review out/ref --by zcode   # Merge the agent's answers into findings and the report

# 4. User corrections and preferences are saved in ~/.rea-video (override with REA_VIDEO_HOME)
rea-video correct out/ref --shots 3 --label still_motion --note "This is stop motion"
rea-video prefs vlm on && rea-video prefs --note "Keep reports concise"
rea-video memory

# Separate audio only: stems/original.wav (original), vocals.wav (dry vocals),
# music.wav (music), effects.wav (sound effects)
rea-video stems ref.mp4 -o out/ref
```

Separation uses two models on the local CPU. They are downloaded on first use to `$REA_VIDEO_MODELS` (default: `~/.cache/rea-video/models`):

- Vocals and music: UVR MDX-Net Inst HQ 3 (about 67 MB).
- Speaker diarization (only with `rea-video[asr]`): pyannote segmentation 3.0 + 3D-Speaker CAM++ (about 35 MB total). With multiple speakers, each gets a `stems/voice_S1.wav`… file and the transcript identifies the speaker.
- Sound effects: multilingual BandIt v2 (about 149 MB; Watcharasupat, Wu, Orife, [arXiv 2407.07275](https://arxiv.org/abs/2407.07275), weights under CC BY-SA 4.0). It separates dialogue, music, and effects; the effects stem is used for the report's sound-effect table and preview clips. Processing takes about 1.5 times the audio duration. If the model cannot be downloaded, effects are detected from the original mix.

Audio separation and transcription use a machine-dependent number of threads: performance cores on Apple chips and physical cores elsewhere, capped at the process's available cores (including container limits) and at 8. Set `REA_VIDEO_THREADS` to override. Thread-count differences are below 16-bit audio precision and can be ignored.

Example output (mixed production):

```
Conclusion: Hybrid production: code/template rendering 59% + AI-generated video 41%; overlays: subtitles and titles (composited in code/editing software)
#1 00:00.000 1.38s Code/template rendering → R01 Remotion reconstruction
#2 00:01.375 2.50s AI-generated video (24fps source, no sensor noise…) → R07 First/last-frame generation (capsule-cinema)
...
```

## Reconstruct with capsule-cinema

```bash
CC=~/code/github/capsule-cinema   # Repository path; alternatively set CAPSULE_CINEMA_ROOT or save it once with rea-video prefs capsule_root $CC
rea-video plan out/ref --model seedance-2.5                                      # Create and validate a reconstruction plan from remake/intent.yaml and model guidance
rea-video remake-plan out/ref/breakdown.json --capsule-root $CC                  # Convert generation units into jobs and handoff files
rea-video remake-run out/ref/remake/jobs.json                                    # Send jobs to capsule-cinema (billable; try --dry-run first)
rea-video assemble out/ref/breakdown.json out/ref/remake/results.json            # Assemble and validate; --overlays restores subtitles and titles
rea-video capsule-draft out/ref/breakdown.json --capsule-root $CC --capsule-name my_remake
```

- Static-image pans and zooms are reconstructed locally using measured scale and translation.
- For code-rendered shots and screen recordings, the report provides text tracks and layout information for Remotion reconstruction.
- Subtitles, titles, and stickers are excluded from generation prompts. Text is removed from source references and overlaid after generation with `assemble --overlays`.
- `capsule-draft` injects breakdown results into capsule-cinema's `tool_factory` to create a reusable recipe draft without modifying capsule-cinema.

See [capsule-cinema.md](capsule-cinema.md).

## Commands

| Command | Description |
|---|---|
| `decompose VIDEO [--vlm] [--no-ocr] [--ocr-lang zh\|en\|ja\|ko] [--lang zh\|en] [--no-packaging] [--max-vlm-shots N] [--no-asr] [--asr-lang auto\|bn] [--no-speakers] [--no-moments]` | Analyze a video and write `breakdown.json`, `report.html/md`, a video package (`VIDEO.md` + `video/`), storyboard, first/last frames, `packaging/` assets, and audio-effect clips under `sfx/`. `--lang en` uses English for conclusions, reports, summaries, and VLM descriptions (default: Chinese). `--no-packaging` skips overlay analysis. `--ocr-lang en`, `ja`, or `ko` selects a language-specific OCR model; Japanese and Korean models download on first use. `--max-vlm-shots N` caps VLM calls (default 60). Optional `rea-video[asr]` adds local speech recognition; use `--asr-lang bn` for Bengali. |
| `survey VIDEO [-o OUT_DIR] [--vlm] [--no-detail] [--workers N]` | Build an overview, resolve uncertain transitions and cut points, and select keyframes for each shot. A vision-capable agent can answer the generated review tasks; `--vlm` uses the configured model. Results are saved to `survey/timeline.json` and used by `decompose`. |
| `review OUT_DIR` | Generate per-shot image-review tasks (`review_tasks.json`) and an answer template (`review_answers.json`). |
| `moments OUT_DIR [--vlm] [--no-vlm] [--redo]` | Find and explain special moments such as a magic reveal, plot twist, climax, or continuity error. Exports annotated frames, slow-motion/reveal clips, and source clips under `moments/`. |
| `apply-review OUT_DIR [ANSWERS] [--by NAME] [--lang zh\|en]` | Merge agent image-review answers with deterministic findings and regenerate the breakdown and report. `--lang` can change the report language. |
| `correct OUT_DIR --shots N --label L [--real yes/no] [--note]` | Correct a classification, update the report, and save the correction in memory for future analyses. |
| `prefs [KEY VALUE] [--note TEXT]` | Set preferences such as the default engine, VLM use/configuration, reviewer name, report language (`lang zh\|en`), or free-text agent guidance. |
| `memory [--export-labels YAML]` | Review saved preferences and correction patterns, or export corrections as evaluation samples. |
| `probe VIDEO` | Inspect metadata clues such as recording device, implicit AIGC markers, C2PA data, and editor signatures. |
| `summary breakdown.json` | Print a compact conclusion and flag low-confidence shots for review. |
| `videomd OUT_DIR` | Regenerate the video package (`VIDEO.md` + `video/`) from `breakdown.json`; see [videomd.md](videomd.md). Also generated by `decompose` and `apply-review`. |
| `videomd OUT_DIR --check` | Validate a video package and list any issues. |
| `pdf OUT_DIR` | Print `report.html` to `report.pdf` using local Chrome / Chromium / Edge (`REA_CHROME` sets the executable path). |
| `tiles VIDEO --start --end --every [--grid]` | Extract and tile frames for close inspection. `--grid` overlays a 0.1-unit coordinate grid for locating annotations. |
| `frames OUT_DIR [--every 0.25] [--points 4000] [--all]` | Split code-rendered shots into scenes and export full-size keyframes, extracted graphic layers, sampled points, and scene metadata. Runs automatically when `decompose` detects a code-rendered shot. |
| `compare REF REMAKE [--scenes frames/scenes.json] [-o DIR]` | Compare reconstructed graphic layers frame by frame and report position, overlap, and color differences. `-o` writes `compare.json` and a side-by-side image of the worst frame. |
| `drive OUT_DIR [--shots 3-7] [--depth] [--no-clean] [--prefer 10] [--max 15]` | Prepare dance/action shots as motion-driving clips, aligned character frames, music, and route prompts. `--depth` also creates a depth video (requires transformers + torch). |
| `drive OUT_DIR --join [RESULTS]` | Align and join generated segments (default `drive/results.json`), split by shot, and write `remake/mine.json` for comparison. |
| `eval labels.yaml` | Evaluate classification accuracy and cut-point F1 on labeled samples. |
| `capsule breakdown.json` | Export capsule-cinema's video-analysis JSON. |
| `models [ID]` | List generation models in the capability map, or show prompt-writing and keyframe guidance for a model. `models keyframes` shows general keyframe guidance. |
| `plan OUT_DIR [--model ID] [--generate ai\|all]` | Create the second part of the report from `remake/intent.yaml`: generation units, inputs, prompt drafts, and validation. Final model-specific prompts in `remake/prompts.json` are checked for format. |
| `remake-plan` | Convert generation units from a plan into jobs and handoff files. |
| `remake` / `assemble` | Hand off reconstruction to capsule-cinema, assemble the result, and validate it. |
| `remake-run JOBS [--dry-run] [--only G2\|2,5\|shot_002] [--capsule-root]` | Run capsule-cinema reconstruction jobs (billable). Exits nonzero if any job fails to produce a video. |
| `capsule-draft breakdown.json` | Generate a capsule-cinema capsule draft. |

## Workflow (design goal; currently implemented through breakdown and AI-shot reconstruction)

```
Ingest ─► Decompose ─► Video IR ─► Plan ─► Reconstruct ─► Verify ─► Remix
```

| Stage | Status |
|---|---|
| Ingest, Decompose, Video IR (`breakdown.json`) | Available; these are the repository's core features. |
| Plan | Available: assigns a reconstruction route to each shot and creates capsule-cinema jobs for AI-generated shots. |
| Reconstruct | Partial: capsule-cinema handles AI shots and static-image pans/zooms are reconstructed locally. Code layers provide text tracks and layouts but do not yet generate a Remotion project. |
| Verify | Partial: `assemble` creates a comparison video; automated scoring is not implemented. |
| Remix | Not started. |

1. **Ingest:** probe metadata, extract frames, and separate audio.
2. **Decompose:** deterministic CV measures timing and position (cuts, OCR tracks, segmentation, camera motion, beats, and word alignment); VLM interprets semantics (shot intent, performance, and style).
3. **Video IR:** represent the timeline as tracks and clips. Each clip records its rendering method (`code` / `gen` / `footage` / `audio`), parameters, evidence, and unknowns.
4. **Plan:** read the [capability map](../rea_video/capabilities/README.md), route each generation unit to a primitive and model, and produce a Shot Recipe with cost estimates and user-confirmation points.
5. **Reconstruct:** render code layers with tools such as Remotion, call generation models, create audio with TTS/music/effects, and combine the result.
6. **Verify:** check cut alignment, OCR text, layout IoU, perceptual similarity, subject consistency, motion, beats, and lip sync. An agent can iteratively repair the lowest-scoring shots.
7. **Remix:** when changing subjects, products, copy, language, or aspect ratio, rerender only the affected layers.

## Two Modes

- **fidelity:** align structure, pacing, camera movement, text, and motion graphics, and evaluate them with metrics.
- **adapt:** retain why the original works (for example, its hook, reveal, or pacing) while rewriting the content for a new theme.

The modes can be mixed by layer; for example, use fidelity for pacing and camera movement and adapt for characters and copy.

`rea-video clean-paths <dir> [--apply]` removes local machine paths from an existing breakdown package for sharing. By default it only reports them. Paths still required to run generation jobs are retained and listed.
