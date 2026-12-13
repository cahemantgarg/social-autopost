#!/usr/bin/env bash
# Install Python packages, headless Chromium and fonts for the slide renderer.
set -e
pip install -q -r requirements.txt
python -m playwright install --with-deps chromium
sudo apt-get install -y -q fonts-noto-color-emoji
mkdir -p ~/.fonts
for w in Regular Medium SemiBold Bold ExtraBold; do
  curl -sL --retry 3 -o ~/.fonts/Poppins-$w.ttf https://github.com/google/fonts/raw/main/ofl/poppins/Poppins-$w.ttf
done
fc-cache -f
