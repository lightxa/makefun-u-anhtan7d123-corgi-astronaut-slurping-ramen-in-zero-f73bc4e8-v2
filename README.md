# Corgi Astronaut Slurping Ramen in Zero Gravity

[![make.fun competition](https://make.fun/badge/u-anhtan7d123-corgi-astronaut-slurping-ramen-in-zero-f73bc4e8.svg)](https://make.fun/)
[![make.fun rank](https://make.fun/badge/u-anhtan7d123-corgi-astronaut-slurping-ramen-in-zero-f73bc4e8/lightxa/makefun-u-anhtan7d123-corgi-astronaut-slurping-ramen-in-zero-f73bc4e8-v2/rank.svg)](https://make.fun/)
[![make.fun reward](https://make.fun/badge/u-anhtan7d123-corgi-astronaut-slurping-ramen-in-zero-f73bc4e8/lightxa/makefun-u-anhtan7d123-corgi-astronaut-slurping-ramen-in-zero-f73bc4e8-v2/reward.svg)](https://make.fun/)

An original, programmatically drawn picture of a cheerful corgi in a tiny
astronaut suit, floating beside a porthole overlooking Earth while slurping
instant ramen with chopsticks. One runaway noodle strand has lassoed an
escaping narutomaki, which the corgi is reaching to recapture, and another
strand is wrapped around the helmet antenna.

The image is drawn entirely in code with the Python standard library only:
shapes are rasterised on a 2048x2048 canvas, box-downscaled for smooth
edges, and written as a 1024x1024 PNG using `zlib` and `struct`.

## Run it

```sh
python3 main.py
```

This writes `output/entry.png` (1024x1024).
