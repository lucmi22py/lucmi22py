"""Geist の TTF から、README の画像に埋め込む文字の輪郭（profile/readme/glyphs.json）を作る。

使い方（fontTools はこのときだけ使う。build.py は標準ライブラリだけで動く）：
  uv run --no-project --with fonttools python readme/make_glyphs.py Geist-Regular.ttf GeistMono-Regular.ttf

フォントは https://cdn.jsdelivr.net/npm/geist@1.10.0/dist/fonts/ から取得する（OFL）。
輪郭は y を反転して保存する（SVG は下向きが正のため）。
フォントは OFL なので、glyphs.json も OFL のまま（readme/OFL-Geist.txt）。
"""
import json
import os
import sys

from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont

# 埋め込む文字：ASCII と、README でよく使う記号
CHARS = ''.join(chr(c) for c in range(0x20, 0x7F)) + '·•↗→←—–…©'
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'glyphs.json')


def extract(path):
    font = TTFont(path)
    cmap, gs = font.getBestCmap(), font.getGlyphSet()
    glyphs = {}
    for ch in CHARS:
        name = cmap.get(ord(ch))
        if name is None:
            continue
        pen = SVGPathPen(gs)
        gs[name].draw(TransformPen(pen, (1, 0, 0, -1, 0, 0)))
        glyphs[ch] = {'adv': gs[name].width, 'd': pen.getCommands()}
    return {'upm': font['head'].unitsPerEm, 'glyphs': glyphs}


def main():
    sans, mono = sys.argv[1:3]
    data = {'sans': extract(sans), 'mono': extract(mono)}
    with open(OUT, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, separators=(',', ':'))
    print(OUT, {k: len(v['glyphs']) for k, v in data.items()})


if __name__ == '__main__':
    main()
