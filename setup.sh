#!/usr/bin/env bash
# Download the data and build the map. Run from anywhere:  ./setup.sh
set -euo pipefail
cd "$(dirname "$0")"

if ! command -v 7zz >/dev/null && ! command -v 7z >/dev/null && ! command -v 7za >/dev/null; then
  echo "7-Zip is needed to unpack the archives."
  echo "  macOS:  brew install sevenzip"
  echo "  Linux:  sudo apt install 7zip"
  exit 1
fi

# Use the active virtual environment if there is one, otherwise make one here.
if [ -z "${VIRTUAL_ENV:-}" ]; then
  [ -d .venv ] || python3 -m venv .venv
  source .venv/bin/activate
fi

pip install --quiet -r requirements.txt
python ingest.py            # about 360 MB of downloads, one to two minutes
python map/build_map.py
echo "Done. Open map/bicing_map.html in a browser."
