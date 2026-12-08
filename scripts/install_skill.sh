#!/usr/bin/env bash
# Link the rea-video skill into common agent skill directories and install the CLI. Safe to rerun.
# PYTHON_BIN=python3.12 bash scripts/install_skill.sh   # Select a Python interpreter
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"

# ---- Windows (Git Bash / MSYS / Cygwin) ----
# Windows pip cannot read paths such as /c/Users/...; convert them to C:\Users\... first. The venv executable is in Scripts/ rather than bin/.
# ln -s would copy a directory instead of linking it by default, so the skill uses a directory junction.
IS_WIN=0
case "$(uname -s)" in MINGW*|MSYS*|CYGWIN*) IS_WIN=1 ;; esac
PIP_ROOT="$ROOT"
VENV_BIN="bin"
if [ "$IS_WIN" -eq 1 ]; then
  PIP_ROOT="$(cygpath -w "$ROOT")"
  VENV_BIN="Scripts"
fi

# ---- ffmpeg ----
if ! command -v ffmpeg >/dev/null 2>&1 || ! command -v ffprobe >/dev/null 2>&1; then
  echo "⚠ ffmpeg / ffprobe not found; rea-video cannot run. Install with: macOS 'brew install ffmpeg', Ubuntu/Debian 'sudo apt install ffmpeg', Windows 'winget install Gyan.FFmpeg'" >&2
fi

# ---- Python >= 3.10 ----
# onnxruntime only provides prebuilt packages for released Python versions; very new interpreters (such as a newly released 3.15) may not be supported.
# Automatic selection prefers 3.10–3.14, falling back to newer versions only if needed.
py_ok() { "$1" -c 'import sys; sys.exit(sys.version_info < (3, 10))' 2>/dev/null; }
py_known() { "$1" -c 'import sys; sys.exit(not ((3, 10) <= sys.version_info[:2] <= (3, 14)))' 2>/dev/null; }
CANDIDATES="python3 python3.14 python3.13 python3.12 python3.11 python3.10 python"  # Windows usually has only python
PY="${PYTHON_BIN:-}"
if [ -z "$PY" ]; then
  for c in $CANDIDATES; do
    if command -v "$c" >/dev/null 2>&1 && py_known "$c"; then PY="$c"; break; fi
  done
fi
if [ -z "$PY" ]; then
  for c in $CANDIDATES; do
    if command -v "$c" >/dev/null 2>&1 && py_ok "$c"; then
      PY="$c"
      echo "⚠ Found only $("$c" --version 2>&1); onnxruntime may not have a package for this version yet. If installation fails, install Python 3.12 and rerun with PYTHON_BIN=python3.12 bash $0" >&2
      break
    fi
  done
fi
if [ -z "$PY" ] || ! py_ok "$PY"; then
  echo "✗ Python ≥ 3.10 is required (current ${PY:-python3}: $("${PY:-python3}" --version 2>&1 || echo not installed))." >&2
  echo "  macOS: brew install python@3.12; Ubuntu: sudo apt install python3.12 python3.12-venv; Windows: winget install Python.Python.3.12; then run PYTHON_BIN=python3.12 bash $0" >&2
  exit 1
fi
echo "Using ${PY} ($("$PY" --version 2>&1))"
install_failed() {
  echo "✗ Installation failed; see the output above." >&2
  if ! py_known "$PY"; then
    echo "  $("$PY" --version 2>&1) is too new; dependencies such as onnxruntime may not have a package for it yet. Use a 3.10–3.14 interpreter: PYTHON_BIN=python3.12 bash $0" >&2
  else
    echo "  Retry with another interpreter: PYTHON_BIN=python3.12 bash $0" >&2
  fi
  exit 1
}

# On Python ≤ 3.12, the rapidocr-onnxruntime OCR dependency installs opencv-python, which shares the cv2 directory with rea-video's opencv-python-headless.
# The later package overwrites the earlier one (rapidocr 3 on Python 3.13+ does not install it, so this is skipped).
# Keep only the headless build: remove opencv-python, then force-reinstall the headless package (uninstalling removes shared files).
dedupe_cv() {  # Argument: a command that can run pip, e.g. python -m pip / pipx runpip rea-video
  if "$@" show opencv-python >/dev/null 2>&1; then
    "$@" uninstall -y opencv-python >/dev/null
    "$@" install --force-reinstall --no-deps "opencv-python-headless>=4.8,<5" >/dev/null
    echo "Removed duplicate opencv-python; keeping only opencv-python-headless"
  fi
}

# Plugin directories can move during upgrades or uninstalls. When installed from here, the CLI does not reference that directory, and the plugin provides the skill.
EDITABLE="-e"
VENV="$ROOT/.venv"
PLUGIN_COPY=0
case "$ROOT" in
  */plugins/cache/*|*/plugins/marketplaces/*|*/.tmp/marketplaces/*)
    EDITABLE=""
    VENV="$HOME/.local/share/rea-video/venv"
    PLUGIN_COPY=1
    ;;
esac

# ---- Install the CLI: pip -> (if system Python blocks installation) pipx -> isolated venv ----
log="$(mktemp)"
trap 'rm -f "$log"' EXIT
if "$PY" -m pip install $EDITABLE "$PIP_ROOT[ocr]" 2>&1 | tee "$log"; [ "${PIPESTATUS[0]}" -eq 0 ]; then
  dedupe_cv "$PY" -m pip
elif grep -qi "externally-managed" "$log"; then
  echo "System Python does not allow direct pip installation (PEP 668); switching to an isolated environment." >&2
  if command -v pipx >/dev/null 2>&1; then
    pipx install --force --python "$PY" $EDITABLE "$PIP_ROOT[ocr]" || install_failed
    dedupe_cv pipx runpip rea-video
  else
    mkdir -p "$(dirname "$VENV")"
    "$PY" -m venv "$VENV" || install_failed
    "$VENV/$VENV_BIN/python" -m pip install $EDITABLE "$PIP_ROOT[ocr]" || install_failed
    dedupe_cv "$VENV/$VENV_BIN/python" -m pip
    mkdir -p "$HOME/.local/bin"
    ln -sfn "$VENV/$VENV_BIN/rea-video" "$HOME/.local/bin/rea-video"
    echo "Installed to ${VENV}; command linked to ~/.local/bin/rea-video"
    case ":$PATH:" in *":$HOME/.local/bin:"*) ;; *) echo "⚠ ~/.local/bin is not in PATH; add it to your shell configuration." >&2 ;; esac
  fi
else
  install_failed
fi

if [ "$PLUGIN_COPY" -eq 1 ]; then
  echo "done. Try: rea-video --help"
  exit 0
fi

# ---- Link the skill only to installed agents (if none are found, link to ~/.claude/skills) ----
targets=()
for home in "$HOME/.claude" "$HOME/.codex" "$HOME/.agents" "$HOME/.gemini"; do
  [ -d "$home" ] && targets+=("$home/skills")
done
[ ${#targets[@]} -eq 0 ] && targets=("$HOME/.claude/skills")
for dir in "${targets[@]}"; do
  mkdir -p "$dir"
  dest="$dir/rea-video"
  if [ -e "$dest" ] && [ ! -L "$dest" ]; then
    # ln -sfn creates the link inside a real directory and still reports success
    echo "⚠ $dest is a real directory (perhaps an old manual copy); skipping. Remove or rename it, then rerun." >&2
    continue
  fi
  if [ "$IS_WIN" -eq 1 ]; then
    # Git Bash treats junctions as symbolic links (-L is true); remove the old junction before rerunning (rmdir removes only the junction, not its target)
    [ -L "$dest" ] && cmd //c rmdir "$(cygpath -w "$dest")"
    cmd //c mklink //J "$(cygpath -w "$dest")" "$(cygpath -w "$ROOT/skills/rea-video")" >/dev/null
  else
    ln -sfn "$ROOT/skills/rea-video" "$dest"
  fi
  echo "linked $dest"
done
echo "done. Try: rea-video --help"
