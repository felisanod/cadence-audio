#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
test -x venv/bin/python || python3 -m venv venv
venv/bin/pip install uv
venv/bin/uv python install 3.12
venv/bin/pip install --upgrade --target .deps --python-version 312 --only-binary=:all: -r requirements.txt
venv/bin/pip download --no-deps --python-version 312 --only-binary=:all: -d wheels PyQt5==5.15.11 PyQt5-Qt5==5.15.19 imageio-ffmpeg==0.8.2
mkdir -p bin/media
unzip -p wheels/imageio_ffmpeg-0.8.2-*.whl '*/binaries/ffmpeg-*' > bin/media/ffmpeg
chmod 755 bin/media/ffmpeg
test -x bin/deno || ./fetch-deno.sh
