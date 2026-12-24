"""生成物だけを作業ツリーと成果物用ディレクトリの間でコピーする。"""
import re
import shutil
import sys
from pathlib import Path
from xml.etree import ElementTree


def require(condition):
    if not condition:
        raise ValueError('README または画像の形式が不正です')


def read_file(path):
    require(not path.is_symlink() and path.is_file() and path.stat().st_size <= 80_000)
    return path.read_text(encoding='utf-8')


def transfer(source, target, *, publish):
    for root in (source, target):
        for name in ('assets', 'assets/gen', 'README.md'):
            require(not (root / name).is_symlink())

    if publish:
        require({p.name for p in source.iterdir()} == {'README.md', 'assets'})
        require({p.name for p in (source / 'assets').iterdir()} == {'gen'})

    markdown = read_file(source / 'README.md')
    require(markdown.startswith('<!-- このファイルは readme/build.py ') and '\0' not in markdown)
    images = list((source / 'assets/gen').iterdir())
    require(0 < len(images) <= 200)
    references = re.findall(r'(?:src|srcset)="assets/gen/([^"]+)"', markdown)
    require(set(references) == {image.name for image in images})
    for image in images:
        require(re.fullmatch(r'[a-z0-9-]+-(dark|light)\.svg', image.name))
        svg = read_file(image)
        require(svg.startswith('<svg ') and '<!DOCTYPE' not in svg)
        require(ElementTree.fromstring(svg).tag == '{http://www.w3.org/2000/svg}svg')

    dest = target / 'assets/gen'
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True)
    for image in images:
        shutil.copyfile(image, dest / image.name)
    shutil.copyfile(source / 'README.md', target / 'README.md')


if __name__ == '__main__':
    mode, folder = sys.argv[1:]
    repo = Path(__file__).resolve().parents[1]
    if mode == 'pack':
        transfer(repo, Path(folder), publish=False)
    elif mode == 'publish':
        transfer(Path(folder), repo, publish=True)
    else:
        raise SystemExit('pack または publish を指定してください')
