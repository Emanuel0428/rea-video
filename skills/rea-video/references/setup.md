# Installation and VLM Configuration

## Installation (One-Time)

```bash
pip install "rea-video[ocr] @ git+https://github.com/JuneYaooo/rea-video"   # Requires ffmpeg; Python ≥ 3.10
# Or, from the repository: bash scripts/install_skill.sh (installs the CLI and links the skill into agent directories)
rea-video --help
```

**Windows** (`install_skill.sh` is a bash script; if Git Bash is not installed, do the following manually):

```powershell
winget install Gyan.FFmpeg     # Or choco install ffmpeg; open a new terminal after installation
git clone https://github.com/JuneYaooo/rea-video; cd rea-video
pip install ".[ocr]"
New-Item -ItemType Directory -Force "$HOME\.claude\skills" | Out-Null
New-Item -ItemType Junction -Path "$HOME\.claude\skills\rea-video" -Target "$PWD\skills\rea-video"
```

On Windows, `pip` uses the first Python on PATH. If both 3.8 and 3.12 are installed and the default interpreter is below 3.10, this step will fail with `requires a different Python: 3.8.10 not in '>=3.10'`. First run `py -0p` to see installed versions, then use `py -3.12 -m pip install ".[ocr]"`; if the `rea-video` command is not found after installation, run it with `py -3.12 -m rea_video`.

`Junction` does not require administrator privileges (`SymbolicLink` does); repository paths containing Chinese characters or spaces need no special handling. `rea-video pdf` uses Chrome / Edge under `Program Files` or `%LOCALAPPDATA%`; if installed elsewhere, set `REA_CHROME`.

If pip reports `externally-managed-environment` (system Python on Homebrew / newer Ubuntu), do not add `--break-system-packages`; instead use
`pipx install "rea-video[ocr] @ git+https://github.com/JuneYaooo/rea-video"`, or run `install_skill.sh` directly (it automatically switches to pipx or a repository-local `.venv`).

If you see `onnxruntime` has no matching distribution (for example, `no wheels with a matching Python ABI tag`), the default Python is too new and dependencies have not yet released a compatible version. Switch to an interpreter from 3.10–3.14 and use `pipx install --python python3.12 "rea-video[ocr] @ git+https://github.com/JuneYaooo/rea-video"` or `PYTHON_BIN=python3.12 bash scripts/install_skill.sh`. When choosing an interpreter automatically, `install_skill.sh` already prefers 3.10–3.14. All optional `[ocr]` dependencies can be installed on 3.10–3.14: up to and including 3.12 it uses `rapidocr-onnxruntime`; starting with 3.13 it switches automatically to `rapidocr` 3.

If you manually installed `[ocr]` on Python 3.12 or earlier, OCR dependencies install another copy of `opencv-python`, which conflicts with the `opencv-python-headless` used by rea-video in the same `cv2` directory. After installation, run:
`pip uninstall -y opencv-python && pip install --force-reinstall --no-deps "opencv-python-headless>=4.8,<5"` (`install_skill.sh` handles this automatically).

## Local Speech Recognition (Optional)

Where does dialogue come from if the video has no burned-in subtitles and VLM audio is not enabled? Install optional speech recognition:

```bash
pip install "rea-video[ocr,asr] @ git+https://github.com/JuneYaooo/rea-video"   # If already installed, run pip install sherpa-onnx
```

After installation, `decompose` automatically transcribes the separated vocal stem (SenseVoice supports Chinese / English / Japanese / Korean / Cantonese; on first use, it downloads about 160 MB of models to `$REA_VIDEO_MODELS`, defaulting to `~/.cache/rea-video/models`),
and takes only a few seconds for a one-minute video. Results are in `speech.lines` in `breakdown.json` (with start and end times for each line); the report's “Script” table and each shot's `said` field in `review_tasks.json` use this output. Use `--no-asr` to skip it.
For Bengali dialogue, add `--asr-lang bn` (or set the default with `rea-video prefs asr_lang bn`): SenseVoice does not recognize Bengali and may transcribe it as garbled English / Japanese / Korean;
`bn` switches to a Bengali streaming recognition model (an additional download of about 90 MB). `speech.language` is `bn`, and recognized sentences do not include punctuation.
The same optional package also identifies speakers (an additional model download of about 35 MB): dialogue in multi-person conversations is tagged by speaker, and a separate audio stem is output for each person. See `audio.md`.

This is machine transcription and may mishear homophones or proper nouns. If subtitles are visible, use those as the source of truth; if VLM provides dialogue, use its version in the report. When quoting dialogue to the user, label it “speech recognition, unverified.”
In long sentences, individual line timings are estimated based on character count (`timing: estimated`); the start and end of the full passage are measured. If not installed, `speech.reason` is `not_installed`; everything else works as usual.

## VLM Configuration (Recommended, Not Required)

**VLM (recommended, not required)**: A VLM is a multimodal model that can inspect images / video (Gemini, GPT-4o, Doubao, Qwen-VL, etc.). Without VLM, the tool uses only pixel statistics, frame rate, OCR, and metadata. It still runs and generates a report, but **live-action / AI / 3D classification is noticeably less reliable**, and the sound-effect list includes only low-confidence signal-based candidates. When enabled, the tool sends short clips and keyframes from each shot for analysis, then combines those results with deterministic findings.

Two configuration options:

- Gemini: set `GEMINI_API_KEY` (change the model with `REA_GEMINI_MODEL`). Uses the official Gemini API and analyzes video clips with audio; videos are uploaded to Google and deleted after use.
- Other multimodal models: set `REA_VLM_BASE_URL` / `REA_VLM_API_KEY` / `REA_VLM_MODEL` (multiple models can be listed, separated by commas; if one fails, the next is tried automatically). When this set is configured, it takes precedence.

Use `--env-file <some .env>` to load configuration. **Do not put keys in the conversation, repository, or report, and do not open `.env` to inspect its contents.**

If the user has not configured VLM, run normally without `--vlm`; do not stop the task for this reason.

- **You can inspect images (multimodal agent)**: you are the VLM for this task; no need to recommend that the user configure another one. Follow “Review Visually and Merge” in section 1 of SKILL.md: run `rea-video review` → inspect each shot and fill in the answers → run `rea-video apply-review`. Your judgment will be merged into the tool's conclusions and report. State “VLM off; reviewed visually by the agent” in the conclusion.
- **You cannot inspect images**: follow “Rules When You Cannot Inspect Images” in `review.md`, and add a sentence at the end of the response recommending VLM configuration (explain it improves live-action / AI / 3D classification and sound-effect recognition).
- Evaluation results (repository `eval/RESULTS.md`) show that merging agent visual review is more accurate than using Gemini VLM alone; Gemini tends to classify cartoon-style AI video as 3D renders and game interfaces shown within a frame as screen recordings. So if you can inspect images, **always perform visual review**, even when VLM is enabled, and make your own independent judgment rather than copying VLM.
- External VLM can do things you cannot: it can directly inspect motion in video clips and listen to audio. If you can only inspect still frames and cannot hear audio, mark sound effects and voice sources “to be confirmed.”

**Check whether VLM actually took effect using the `VLM:` line from `rea-video summary`** (also in `analysis.vlm.status` in `breakdown.json`): `ok` = active, `partial` = results for some shots, `failed` = requested but every call failed (for example, server 503), `not_configured` = requested but no configuration found, `off` = not requested. `failed` / `not_configured` are equivalent to VLM being off; report this accurately and do not say “VLM enabled.” For many shots, this line may say “sent a/n shots only”: by default, at most 60 calls are made, and unsent shots rely only on deterministic evidence. To analyze all shots, rerun with `--max-vlm-shots N` or review those shots visually.
