#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
"${PYTHON:-python3}" -m PyInstaller --noconfirm --onefile --name worker_bin \
  --exclude-module numpy --exclude-module pandas --exclude-module matplotlib \
  --exclude-module IPython --exclude-module scipy --exclude-module PySide6 \
  --exclude-module pdf2docx --exclude-module tkinter --exclude-module pytest \
  --exclude-module cryptography --exclude-module Crypto worker.py
