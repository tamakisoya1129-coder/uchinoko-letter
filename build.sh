#!/bin/bash
pip install -r requirements.txt

mkdir -p fonts
wget -q "https://github.com/google/fonts/raw/main/ofl/zenmarugothic/ZenMaruGothic-Bold.ttf" -O fonts/ZenMaruGothic-Bold.ttf || true
wget -q "https://github.com/google/fonts/raw/main/ofl/zenmarugothic/ZenMaruGothic-Medium.ttf" -O fonts/ZenMaruGothic-Medium.ttf || true
