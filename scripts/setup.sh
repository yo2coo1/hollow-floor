#!/usr/bin/env bash
# Installs everything the Hollow Floor pipeline needs on a fresh Ubuntu machine (GitHub Actions runner or a small server).
# Idempotent: every step checks first, so re-running is safe. No secrets here; they come from the environment.
#   bash scripts/setup.sh            full install (render + voice + sound tools)
#   bash scripts/setup.sh --light    only what a no-render run needs
set -euo pipefail
cd "$(dirname "$0")/.."
log() { echo "== $*"; }
have() { command -v "$1" >/dev/null 2>&1; }
SUDO=""; [ "$(id -u)" != 0 ] && SUDO="sudo"

log "python packages"
python3 -m pip install -q -r requirements-cloud.txt
[ "${1:-}" = "--light" ] && exit 0

if ! have ffmpeg; then log "ffmpeg"; $SUDO apt-get update -qq && $SUDO apt-get install -y -qq ffmpeg; fi
if ! have node || [ "$(node -p 'process.versions.node.split(".")[0]')" -lt 20 ]; then
  log "node 22"; curl -fsSL https://deb.nodesource.com/setup_22.x | $SUDO bash - >/dev/null && $SUDO apt-get install -y -qq nodejs
fi
log "node packages"; [ -d node_modules/three ] && [ -d node_modules/puppeteer ] || npm ci --no-audit --no-fund
# Chrome for the three.js renderer: the runner's own Chrome if present, else Playwright's Chromium
if [ -z "${CHROME_PATH:-}" ] && ! have google-chrome; then
  log "chromium (playwright)"; npx -y playwright install --with-deps chromium >/dev/null
fi

log "expressive voice (Chatterbox, CPU, own venv)"
[ -x .venv-cbx/bin/python ] || python3 -m venv .venv-cbx
.venv-cbx/bin/python -c "import chatterbox" 2>/dev/null || .venv-cbx/bin/pip install -q --extra-index-url https://download.pytorch.org/whl/cpu -r requirements-voice.txt

log "voice model files"
mkdir -p models
for f in kokoro-v1.0.int8.onnx voices-v1.0.bin; do
  [ -f "models/$f" ] || curl -sSfL -o "models/$f" "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/$f"
done

# Earshot is optional in the cloud: videos use the pre-made library in sfx/. Installed only to (re)build that library.
if [ "${HF_EARSHOT:-0}" = 1 ] && ! have earshot; then
  log "earshot"; python3 -m pip install -q "git+https://github.com/Leonxlnx/earshot" || echo "earshot install failed: using the stored sfx/ library"
fi
log "done"
