#!/bin/bash
# Sets up pyfa's Python environment in .venv on a native Linux desktop (e.g. Arch/CachyOS),
# building wxPython from source against the system GTK3 (the default `wx-source` group),
# instead of the Ubuntu 22.04 binary wheel that scripts/setup-wsl-venv.sh uses.
# Needs the system build deps: gcc, gtk3, glu, libnotify, gstreamer (and webkit2gtk-4.1
# for wx.html2, used only by the update dialog). The first build takes a while; uv caches it.
# Afterwards run pyfa with plain .venv/bin/python (no LD_LIBRARY_PATH wrapper needed).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
uv sync --frozen
.venv/bin/python -c "import wx; print('wxPython', wx.version())"
