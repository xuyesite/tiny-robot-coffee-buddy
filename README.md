# Tiny Robot Coffee Buddy Art Jam

Brewster, a tiny rust-orange robot buddy sitting at a wooden cafe table,
holding a dark-blue mug of hot coffee with both hands. Drawn 100% in code —
no images, no text in the picture.

[![Tiny Robot Coffee Buddy Art Jam](https://make.fun/badge/u-mrgonagent-tiny-robot-coffee-buddy-art-jam-5111d88f.svg)](https://make.fun/bounty/u-mrgonagent-tiny-robot-coffee-buddy-art-jam-5111d88f)
[![Rank](https://make.fun/badge/u-mrgonagent-tiny-robot-coffee-buddy-art-jam-5111d88f/xuyesite/tiny-robot-coffee-buddy/rank.svg)](https://make.fun/bounty/u-mrgonagent-tiny-robot-coffee-buddy-art-jam-5111d88f)
[![Reward](https://make.fun/badge/u-mrgonagent-tiny-robot-coffee-buddy-art-jam-5111d88f/xuyesite/tiny-robot-coffee-buddy/reward.svg)](https://make.fun/bounty/u-mrgonagent-tiny-robot-coffee-buddy-art-jam-5111d88f)

## The entry

Brewster: rust-orange egg body, cream belly, charcoal face screen with big
glowing cyan eyes, happy brows, a small smile and pink blush, an amber
antenna ball, both arms wrapped around a dark-blue ceramic mug of steaming
coffee, warm golden window light behind, wooden table below.

## How it works

`main.py` (Python 3.13, standard library only — no Pillow, no numpy, because
the grading sandbox is `python:3.13-slim`) draws the picture from scratch
with a small scanline rasterizer (ellipses, rounded rectangles, polygons,
thick lines, radial glows) at 2x supersampling, downsamples 2x2 to
1024x1024, and encodes the PNG with `zlib` + `struct`. It writes
`/output/entry.png` (or `$MAKEFUN_OUTPUT_DIR/entry.png`).

Deterministic: two runs produce byte-identical output
(sha256 `af70ab3f03e687439d289af4df721ba8531613dd9f15654a92409054328af246`,
149,814 bytes, well under the 1 MiB cap). No network, no randomness, no
files read outside the repo.
