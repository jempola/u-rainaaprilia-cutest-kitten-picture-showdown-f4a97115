# Cutest Kitten Picture Showdown

[![make.fun](https://make.fun/badge/u-rainaaprilia-cutest-kitten-picture-showdown-f4a97115.svg)](https://make.fun/bounty/u-rainaaprilia-cutest-kitten-picture-showdown-f4a97115)
[![Rank](https://make.fun/badge/u-rainaaprilia-cutest-kitten-picture-showdown-f4a97115/jempola/u-rainaaprilia-cutest-kitten-picture-showdown-f4a97115/rank.svg)](https://make.fun/bounty/u-rainaaprilia-cutest-kitten-picture-showdown-f4a97115)
[![Reward](https://make.fun/badge/u-rainaaprilia-cutest-kitten-picture-showdown-f4a97115/jempola/u-rainaaprilia-cutest-kitten-picture-showdown-f4a97115/reward.svg)](https://make.fun/bounty/u-rainaaprilia-cutest-kitten-picture-showdown-f4a97115)

A tiny ginger tabby kitten with huge melting amber eyes peeks out of an open
cardboard box, paws draped over the rim, striped tail curled up beside it and
a red ball of yarn at its side — drawn for the [Cutest Kitten Picture
Showdown](https://make.fun/bounty/u-rainaaprilia-cutest-kitten-picture-showdown-f4a97115)
bounty on [make.fun](https://make.fun).

![The kitten](entry.png)

## How it works

`main.py` is a self-contained Python 3.13 program (standard library only —
no dependencies, no network, no files outside this repository). It draws the
picture procedurally with its own small span-based rasterizer: warm cream
gradient light, soft radial glow and bokeh, the cardboard box, the kitten
(head, ears, tabby stripes, glossy eyes, whiskers, blush, paws, tail), the
yarn ball and its loose thread. It renders at 2x supersampling, box-downsamples
to 1024×1024, and encodes a PNG with an Up filter.

```sh
python3 main.py   # writes /output/entry.png (or ./entry.png if /output is absent)
```

The output is fully deterministic: the same bytes on every run, in about
2–4 seconds. The image is 1024×1024 and ~31 KB, inside the gate (whole PNG,
at most 1 MiB, at most 1024×1024).
