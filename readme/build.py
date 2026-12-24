#!/usr/bin/env python3
"""profile.json に書いた欄を、GitHub のデータで埋めて、プロフィール README と SVG の画像にする。

作るもの：README.md（丸ごと）と assets/gen/ の画像。画像は 1 つの欄につきダーク用とライト用の 2 枚。
このファイルは誰のプロフィールにも使える。人ごとに違うことは、すべて profile.json に書く。

  python3 readme/build.py                 GitHub から取得して作る
  python3 readme/build.py --save F        取得したものを F（JSON）にも書き出す
  python3 readme/build.py --data F        F に書き出したものを使う。F に無いものだけ取得する

環境変数（どちらも無くてよい）
  GITHUB_TOKEN   付けると API の回数の上限が上がる。Actions では自動で入る
  PROFILE_TOKEN  languages の欄で "private": true にしたときに要る。非公開のリポジトリも数えるため。
                 fine-grained token にし、Repository access は All repositories、権限は Metadata: Read-only だけにする

要るのは Python の標準ライブラリだけ。文字は glyphs.json にある Geist の輪郭を画像に埋め込む。
作り直しは、全部の画像ができて検査に通ったときだけ入れ替える。どこかで止まれば、前の README と画像が残る。
"""
import argparse, html, json, os, re, shutil, sys, tempfile, time
import urllib.error, urllib.parse, urllib.request
from html.parser import HTMLParser
from xml.etree import ElementTree

HERE = os.path.dirname(os.path.abspath(__file__))  # readme/
ROOT = os.path.dirname(HERE)                         # リポジトリの直下
GEN = 'assets/gen'  # 作った画像の置き場（このフォルダーは build.py だけが書く）
MAX_BYTES = 80_000
W, M = 840, 32  # 画像の幅と左右の余白。スマホ（約 340px）で 0.4 倍になるので、字は 26 以上にする

# == 色 ==
# 地の色（差し色以外）。seg は積み上げの棒の 2 番目以降の灰色
BASE = {
    'dark': dict(paper='#0a0c10', card='#15181d', mark='#20242a', muted='#22262c', fg='#eceef1', label='#cdd1d6',
                 subtle='#959aa1', line='#22262b', strong='#2c3138', seg=['#b3b7bd', '#878c93', '#62676e', '#4a4f56']),
    'light': dict(paper='#f6f7f8', card='#eaedef', mark='#dde1e4', muted='#e2e6e9', fg='#14181d', label='#4b5158',
                  subtle='#626870', line='#dcdfe2', strong='#c7cbcf', seg=['#8f959c', '#a8adb3', '#bfc3c8', '#d2d5d9']),
}
# 差し色の組み合わせ。profile.json の "palette" で名前を選ぶか、同じ形の辞書を直接書く
#   accent：グラフと棒の色　point：一点だけの色（今週の棒、Live の点、落款）　seal：名前の右下に落款の四角を置くか
#   色は伝統色そのままではなく、どちらのテーマでも字として読める明るさ（コントラスト比 4.5 以上）に合わせてある
PALETTES = {
    'araishu': dict(  # 洗朱
        dark=dict(accent='#e39a80', point='#e39a80'), light=dict(accent='#a8503a', point='#a8503a'), seal=False),
    'ainezu': dict(  # 藍鼠＋洗朱：全体は藍鼠、洗朱は落款と今週の棒だけ
        dark=dict(accent='#a3b5ca', point='#e39a80'), light=dict(accent='#4a5f78', point='#a8503a'), seal=True),
    'yamabuki': dict(dark=dict(accent='#e6b85c', point='#e6b85c'), light=dict(accent='#8a5d10', point='#8a5d10'), seal=False),
    'kakishibu': dict(dark=dict(accent='#d1a07c', point='#d1a07c'), light=dict(accent='#8a4b2e', point='#8a4b2e'), seal=False),
    'sabiasagi': dict(dark=dict(accent='#8fbcb8', point='#8fbcb8'), light=dict(accent='#3b6c69', point='#3b6c69'), seal=False),
}

# == 名前の線の字形 ==
# 直線だけの字。高さ 230、幅は既定 150（WIDTH にあるものは別）、字の間 50、空白は 100
LETTERS = {
    'A': ['M0 230L75 0L150 230', 'M30 138H120'], 'B': ['M0 0V230H115L150 195V150L115 115H0', 'M0 0H105L140 35V80L105 115'],
    'C': ['M150 0H0V230H150'], 'D': ['M0 0V230H100L150 180V50L100 0Z'], 'E': ['M150 0H0V230H150', 'M0 115H120'],
    'F': ['M150 0H0V230', 'M0 115H120'], 'G': ['M150 0H0V230H150V120H80'], 'H': ['M0 0V230', 'M150 0V230', 'M0 115H150'],
    'I': ['M0 0V230'], 'J': ['M150 0V230H0V160'], 'K': ['M0 0V230', 'M150 0L0 150', 'M50 100L150 230'],
    'L': ['M0 0V230H150'], 'M': ['M0 230V0L80 150L160 0V230'], 'N': ['M0 230V0L150 230V0'], 'O': ['M0 0H150V230H0Z'],
    'P': ['M0 230V0H150V115H0'], 'Q': ['M0 0H150V230H0Z', 'M95 175L150 230'], 'R': ['M0 230V0H150V115H0', 'M60 115L150 230'],
    'S': ['M150 0H0V115H150V230H0'], 'T': ['M0 0H150', 'M75 0V230'], 'U': ['M0 0V230H150V0'], 'V': ['M0 0L75 230L150 0'],
    'W': ['M0 0L40 230L80 80L120 230L160 0'], 'X': ['M0 0L150 230', 'M150 0L0 230'], 'Y': ['M0 0L75 115L150 0', 'M75 115V230'],
    'Z': ['M0 0H150L0 230H150'],
}
WIDTH = {'I': 0, 'M': 160, 'W': 160}

# glyphs.json に形がない記号は、近い ASCII に直してから描く（リポジトリの説明や PR の題に混ざることがある）
TYPOGRAPHIC = str.maketrans({'\u2018': "'", '\u2019': "'", '\u201c': '"', '\u201d': '"', '\u00a0': ' '})

def load(name):
    with open(os.path.join(HERE, name), encoding='utf-8') as f:
        return json.load(f)


GLYPHS, CONF = load('glyphs.json'), load('profile.json')
USER = CONF['user']
_pal = CONF.get('palette', 'araishu')
PALETTE = PALETTES[_pal] if isinstance(_pal, str) else _pal
THEMES = {t: dict(BASE[t], **PALETTE[t], seg=[PALETTE[t]['accent']] + BASE[t]['seg']) for t in BASE}


class Stop(Exception):
    """これ以上作れないときに投げる。main が受け取り、ファイルを 1 つも書き換えずに終わる"""


# == 取得 ==
API = 'https://api.github.com'


def fetch_text(url, what=None, *, private=False):
    """url の中身を文字列で返す。一時的な失敗（5xx・429・通信の切断）は 3 回まで間を空けて試す。
    what を渡すと、失敗のメッセージに url ではなく what を書く。Actions のログは公開されるので、
    非公開リポジトリの名前が入る url はこれで伏せる"""
    headers = {'User-Agent': 'profile-readme-build'}
    if url.startswith(API + '/'):
        headers['Accept'] = 'application/vnd.github+json'
        token = os.environ.get('PROFILE_TOKEN' if private else 'GITHUB_TOKEN')
    else:
        token = None
    problem = ''
    for attempt in range(3):
        if attempt:
            time.sleep(5 * attempt)
        try:
            request = urllib.request.Request(url, headers=headers)
            if token:
                # リダイレクト先には認証情報を引き継がない。
                request.add_unredirected_header('Authorization', 'Bearer ' + token)
            with urllib.request.urlopen(request, timeout=30) as res:
                return res.read().decode('utf-8')
        except urllib.error.HTTPError as e:
            problem = f'HTTP {e.code}'
            if e.code < 500 and e.code != 429:
                break  # 直らない失敗（404 や権限なし）は試し直さない
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            problem = type(e).__name__
    raise Stop(f'{what or url} を取得できませんでした（{problem}）')


def gh(path, what=None, *, private=False):
    return json.loads(fetch_text(f'{API}/{path}', what, private=private))


def gh_all(path, *, private=False):
    """一覧の API を、最後のページまで読む"""
    joint = '&' if '?' in path else '?'
    found, page = [], 1
    while True:
        batch = gh(f'{path}{joint}per_page=100&page={page}', private=private)
        found.extend(batch)
        if len(batch) < 100:
            return found
        page += 1


def search_total(kind, query):
    """検索に当たった数だけを返す（kind は issues か commits）"""
    return gh(f'search/{kind}?per_page=1&q=' + urllib.parse.quote(query))['total_count']


class CalendarReader(HTMLParser):
    """プロフィールの貢献カレンダーのページから、日ごとの数を拾う。
    日付は表のマス（data-date を持つ要素）にあり、数はそのマスを指す tool-tip の文の先頭にある
    （"3 contributions on ..." か "No contributions on ..."）"""

    def __init__(self):
        super().__init__()
        self.date_of, self.count_of = {}, {}
        self._tip, self._words = None, []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if a.get('data-date') and a.get('id'):
            self.date_of[a['id']] = a['data-date']
        elif tag == 'tool-tip' and a.get('for'):
            self._tip, self._words = a['for'], []

    def handle_data(self, data):
        if self._tip:
            self._words.append(data)

    def handle_endtag(self, tag):
        if tag == 'tool-tip' and self._tip:
            head = ''.join(self._words).split()[:1]
            number = head[0].replace(',', '') if head else ''
            self.count_of[self._tip] = int(number) if number.isdigit() else 0
            self._tip = None

    def days(self):
        return {self.date_of[k]: n for k, n in self.count_of.items() if k in self.date_of}


class Data:
    """取得結果。必要になったものだけ取りにいき、--save で保存できる"""

    def __init__(self, cache):
        self.cache = cache

    def _get(self, key, fn):
        if key not in self.cache:
            self.cache[key] = fn()
        return self.cache[key]

    def days(self):
        """日ごとの貢献の数。プロフィールのカレンダーと同じ数（非公開の分を出す設定なら、それも含む）"""
        def fetch():
            reader = CalendarReader()
            reader.feed(fetch_text(f'https://github.com/users/{USER}/contributions'))
            found = reader.days()
            if len(found) < 300:
                raise Stop(f'貢献のカレンダーから {len(found)} 日分しか読めませんでした（ページの作りが変わったかもしれない）')
            return dict(sorted(found.items()))
        return self._get('days', fetch)

    @staticmethod
    def repos(private):
        """自分が持つリポジトリ（fork は除く）。private なら非公開も含める。名前を保存しないよう、キャッシュしない"""
        if private:
            if not os.environ.get('PROFILE_TOKEN'):
                raise Stop('非公開リポジトリを数えるには PROFILE_TOKEN が要ります')
            if gh('user', private=True)['login'].lower() != USER.lower():
                raise Stop('PROFILE_TOKEN が profile.json の user のものではありません')
            listed = gh_all('user/repos?affiliation=owner&visibility=all', private=True)
        else:
            listed = [r for r in gh_all(f'users/{USER}/repos?type=owner') if not r['private']]
        return [dict(name=r['name'], stars=r['stargazers_count'], private=r['private']) for r in listed if not r['fork']]

    def languages(self, private):
        """言語ごとのコード量（bytes）の合計と、数えたリポジトリの数"""
        def fetch():
            repos, total = self.repos(private), {}
            for i, r in enumerate(repos, 1):
                # 非公開の名前は、失敗のメッセージにも出さない
                what = f'{i} 件目のリポジトリ（非公開）の言語' if r['private'] else None
                for lang, size in gh(f'repos/{USER}/{r["name"]}/languages', what, private=r['private']).items():
                    total[lang] = total.get(lang, 0) + size
            return dict(repos=len(repos), bytes=total)
        return self._get('languages:private' if private else 'languages:public', fetch)

    def stats(self):
        def fetch():
            commits = search_total('commits', f'author:{USER}')
            own = search_total('commits', f'author:{USER} user:{USER}')
            pr = search_total('issues', f'author:{USER} type:pr')
            merged = search_total('issues', f'author:{USER} type:pr is:merged')
            pr_open = search_total('issues', f'author:{USER} type:pr is:open')
            iss = search_total('issues', f'author:{USER} type:issue')
            iss_open = search_total('issues', f'author:{USER} type:issue is:open')
            repos = self.repos(False)
            stars = sorted(((r['name'], r['stars']) for r in repos if r['stars']), key=lambda kv: -kv[1])
            return [
                dict(name='Commits', parts=[('Own repos', own), ('Other repos', commits - own)]),
                dict(name='Pull requests', parts=[('Merged', merged), ('Open', pr_open), ('Closed', pr - merged - pr_open)]),
                dict(name='Issues', parts=[('Closed', iss - iss_open), ('Open', iss_open)]),
                dict(name='Stars', parts=stars[:3] + ([(f'{len(stars) - 3} others', sum(v for _, v in stars[3:]))] if len(stars) > 3 else [])),
                dict(name='Repositories', parts=[('Public', len(repos))]),
            ]
        return self._get('stats', fetch)

    def oss(self, min_stars):
        """他人の公開リポジトリ（star が min_stars 以上）にマージされた PR"""
        def fetch():
            found = {}
            query = urllib.parse.quote(f'author:{USER} type:pr is:merged -user:{USER}')
            for it in gh(f'search/issues?per_page=100&q={query}')['items']:
                owner, name = it['repository_url'].rstrip('/').split('/')[-2:]
                full = f'{owner}/{name}'
                if full not in found:
                    info = gh('repos/' + full)
                    ok = not info['private'] and info['stargazers_count'] >= min_stars
                    found[full] = dict(repo=full, url=info['html_url'], stars=info['stargazers_count'],
                                       desc=info['description'] or '', prs=[]) if ok else None
                if found[full]:
                    when = (it.get('pull_request') or {}).get('merged_at') or it['closed_at']
                    pr = {'number': it['number'], 'title': it['title'], 'url': it['html_url'], 'date': when[:10]}
                    found[full]['prs'].append(pr)
            return sorted((o for o in found.values() if o), key=lambda o: -o['stars'])
        return self._get(f'oss:{min_stars}', fetch)


# == 描画の部品 ==
class Canvas:
    """1 枚の SVG。字は使った分だけ <defs> に入れ、<use> で並べる"""

    def __init__(self, theme, width=W):
        self.t, self.w, self.parts, self.ids, self.css = THEMES[theme], width, [], {}, ''

    def color(self, c):
        return c if c.startswith('#') else self.t[c]

    def clean(self, s):
        s = s.translate(TYPOGRAPHIC)
        return ''.join(ch if ch in GLYPHS['sans']['glyphs'] else '?' for ch in s)

    def measure(self, s, size, font='sans'):
        g = GLYPHS[font]
        return sum(g['glyphs'][ch]['adv'] for ch in self.clean(s)) * size / g['upm']

    def text(self, x, y, s, size=26, color='label', font='sans', anchor='start', cls=''):
        g, s = GLYPHS[font], self.clean(s)
        w = self.measure(s, size, font)
        x -= {'start': 0, 'middle': w / 2, 'end': w}[anchor]
        uses, adv = [], 0
        for ch in s:
            if ch != ' ':
                key = (font, ch)
                if key not in self.ids:
                    self.ids[key] = f'{font[0]}{len(self.ids)}'
                uses.append(f'<use href="#{self.ids[key]}" x="{adv}"/>')
            adv += g['glyphs'][ch]['adv']
        c = f' class="{cls}"' if cls else ''
        self.parts.append(f'<g{c} fill="{self.color(color)}" transform="translate({x:.1f} {y:.1f}) scale({size / g["upm"]:.4g})">{"".join(uses)}</g>')
        return w

    def rect(self, x, y, w, h, color, cls='', style=''):
        c = f' class="{cls}"' if cls else ''
        s = f' style="{style}"' if style else ''
        self.parts.append(f'<rect{c}{s} x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" fill="{self.color(color)}"/>')

    def raw(self, s):
        self.parts.append(s)

    def wrap(self, s, size, width, font='sans'):
        lines, cur = [], ''
        for word in self.clean(s).split(' '):
            nxt = f'{cur} {word}' if cur else word
            if cur and self.measure(nxt, size, font) > width:
                lines.append(cur)
                cur = word
            else:
                cur = nxt
        return lines + [cur] if cur else lines

    def render(self, height, label, bg='paper', bg_x=0, bg_w=None):
        defs = ''.join(f'<path id="{i}" d="{GLYPHS[f]["glyphs"][ch]["d"]}"/>' for (f, ch), i in self.ids.items())
        css = f'<style>@media (prefers-reduced-motion:no-preference){{{self.css}}}</style>' if self.css else ''
        return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.w}" height="{height}" viewBox="0 0 {self.w} {height}" '
                f'role="img" aria-label="{html.escape(label)}">{css}<defs>{defs}</defs>'
                f'<rect x="{bg_x}" width="{bg_w or self.w}" height="{height}" rx="2" fill="{self.color(bg)}"/>{"".join(self.parts)}</svg>')


# 動き。どれも表示した直後に 1 回だけ動き、prefers-reduced-motion のときは動かない（render で囲む）
#   up：下から伸びる棒　across：左から伸びる棒と罫線　show：遅れて浮かぶ字　name：名前の線を引く　stamp：落款を押す
#   始まる時刻をずらすときは、要素の style に animation-delay を書く
MOTION = ('@keyframes rise{0%{transform:scaleY(.001)}}'
          '@keyframes reach{0%{transform:scaleX(.001)}}'
          '@keyframes appear{0%{opacity:0}}'
          '@keyframes ink{0%{stroke-dashoffset:1}100%{stroke-dashoffset:0}}'
          '@keyframes press{0%{opacity:0;transform:scale(1.5)}}'
          '.up,.across,.stamp{transform-box:fill-box}'
          '.up{transform-origin:center bottom;animation:rise .6s ease-out backwards}'
          '.across{transform-origin:left center;animation:reach .5s ease-out backwards}'
          '.show{animation:appear .6s ease-in-out 1.2s backwards}'
          '.name path{stroke-dasharray:1;animation:ink 1.2s ease-in-out backwards}'
          '.stamp{transform-origin:center;animation:press .4s ease-out 1.6s backwards}')


def header(c, title, right=''):
    """見出し：左に大きな題、右に小さな補足、下に罫線。罫線の y を返す"""
    c.text(M, 84, title, 44, 'fg')
    if right:
        c.text(W - M, 84, right, 26, 'subtle', anchor='end')
    c.rect(M, 112, W - 2 * M, 1, 'strong')
    return 112


def arrow(c, x, y, color='subtle'):
    """右上を指す矢印（x, y は右上の角）"""
    c.raw(f'<path d="M{x - 14} {y + 14}L{x} {y}M{x - 11} {y}H{x}V{y + 11}" fill="none" stroke="{c.color(color)}" stroke-width="2.4"/>')


def wordmark(c, text, x, y, width, stroke, animate):
    """名前を線の字で描く。高さを返す"""
    paths, pos = [], 0
    for ch in text.upper():
        if ch == ' ':
            pos += 100
            continue
        if ch not in LETTERS:
            raise Stop(f'wordmark に使えない字です: {ch!r}（A〜Z と空白だけ）')
        delay = f' style="animation-delay:{len(paths) * .12:.2f}s"' if animate else ''
        paths.append(f'<path pathLength="1"{delay} transform="translate({pos} 0)" d="{"".join(LETTERS[ch])}"/>')
        pos += WIDTH.get(ch, 150) + 50
    bw, bh = pos - 50, 230
    seal = bh * .26 if PALETTE.get('seal') else 0  # 落款の四角の一辺
    if seal:
        bw += 40 + seal
    pad = stroke / 2
    height = width * (bh + stroke) / (bw + stroke)
    cls = ' class="name"' if animate else ''
    stamp = (f'<rect class="stamp" x="{bw - seal + pad}" y="{bh - seal + pad}" width="{seal}" height="{seal}" '
             f'fill="{c.color("point")}"/>' if seal else '')
    c.raw(f'<svg{cls} x="{x}" y="{y}" width="{width}" height="{height:.1f}" viewBox="{-pad} {-pad} {bw + stroke} {bh + stroke}">'
          f'<g fill="none" stroke="{c.color("fg")}" stroke-width="{stroke}" stroke-linecap="square" stroke-linejoin="miter">'
          f'{"".join(paths)}</g>{stamp}</svg>')
    if animate:
        c.css = MOTION  # 落款は、線を引き終えてから押す（.stamp の遅れ）
    return height


def bar(c, y, parts, total, delay=0.0):
    """積み上げの横棒。合計が 0 なら空の棒"""
    x, width = M, W - 2 * M
    if not total:
        c.rect(x, y, width, 10, 'muted')
        return
    for i, (_, v) in enumerate(parts):
        w = width * v / total
        if w > 0:
            c.rect(x, y, max(w - 2, 1), 10, c.t['seg'][min(i, 4)], cls='across', style=f'animation-delay:{delay + i * .08:.2f}s')
        x += w


def legend(c, y, parts):
    """■ 名前 値 を横に並べる。収まらなければ折り返す。最後の行の y を返す"""
    x = M
    for i, (name, v) in enumerate(parts):
        val = f'{v:,}'
        need = 18 + c.measure(name + ' ', 24) + c.measure(val, 24, 'mono') + 28
        if x > M and x + need > W - M:
            x, y = M, y + 38
        c.rect(x, y - 16, 10, 10, c.t['seg'][min(i, 4)])
        x += 18
        x += c.text(x, y, name + ' ', 24, 'label')
        x += c.text(x, y, val, 24, 'fg', font='mono') + 28
    return y


def slug(s):
    return re.sub(r'[^a-z0-9]+', '-', s.lower()).strip('-')


# == 欄 ==
# 各欄は (README に書く行, {画像の名前: theme -> SVG}) を返す
def picture(name, alt, width='100%', href=None):
    img = (f'<picture><source media="(prefers-color-scheme: dark)" srcset="{GEN}/{name}-dark.svg">'
           f'<img src="{GEN}/{name}-light.svg" width="{width}" alt="{html.escape(alt)}"></picture>')
    return f'<a href="{html.escape(href)}">{img}</a>' if href else img


def sec_hero(s, data):
    def draw(theme):
        c = Canvas(theme)
        y = 64 + wordmark(c, CONF.get('wordmark', USER), M, 64, W - 2 * M, 22, True) + 48
        c.rect(M, y, W - 2 * M, 1, 'strong', cls='across', style='animation-delay:.9s')
        c.css = MOTION
        y += 60
        for line in s.get('lines', []):
            c.text(M, y, line, 28, 'fg', cls='show')
            y += 40
        if s.get('link'):
            c.text(W - M - 22, y - 40, s['link']['text'], 28, 'subtle', anchor='end', cls='show')
            arrow(c, W - M, y - 58)
        if s.get('tags'):
            y += 6
            c.rect(M, y - 26, W - 2 * M, 1, 'line')
            y += 34
            x = M
            for i, tag in enumerate(s['tags']):
                sep = ' / ' if i else ''
                if x + c.measure(sep + tag, 26) > W - M:
                    x, y, sep = M, y + 38, ''
                if sep:
                    x += c.text(x, y, sep, 26, 'subtle', cls='show')
                x += c.text(x, y, tag, 26, 'label', cls='show')
            y += 12
        return c.render(y + (72 if s.get('tags') else 32), ' / '.join([USER] + s.get('lines', []) + s.get('tags', [])))
    href = (s.get('link') or {}).get('url')
    return [picture('hero', USER, href=href)], {'hero': draw}


def sec_contributions(s, data):
    days = list(data.days().items())
    total = sum(v for _, v in days)  # GitHub の「in the last year」と同じく、カレンダーに出ている日を全部足す
    weeks = [days[start:start + 7] for start in range(0, len(days), 7)]  # カレンダーの 1 列 = 1 週

    def draw(theme):
        c = Canvas(theme)
        c.css = MOTION
        y = header(c, s.get('title', 'GitHub'), '@' + USER)
        c.text(M, y + 64, 'Contributions in the last year', 28, 'label')
        c.text(W - M, y + 64, f'{total:,}', 28, 'fg', anchor='end')
        top, base = y + 96, y + 212
        slot = (W - 2 * M) / len(weeks)
        peak = max([sum(v for _, v in wk) for wk in weeks] + [1])
        last_label = -99
        for i, wk in enumerate(weeks):
            v, bx = sum(n for _, n in wk), M + i * slot
            if v:
                hgt = max(3, (base - top) * v / peak)
                c.rect(bx + slot * .2, base - hgt, slot * .6, hgt, 'point' if i == len(weeks) - 1 else 'accent',
                       cls='up', style=f'animation-delay:{i * .012:.3f}s')
            month = int(wk[0][0][5:7])
            if i > 0 and int(weeks[i - 1][0][0][5:7]) != month and bx - last_label > 40:
                c.text(bx + slot / 2, base + 44, str(month), 26, 'subtle', font='mono', anchor='middle')
                last_label = bx
        c.rect(M, base, W - 2 * M, 1, 'line')
        return c.render(base + 84, f'Contributions in the last year: {total:,}')
    return [picture('contributions', f'Contributions in the last year: {total:,}')], {'contributions': draw}


def sec_languages(s, data):
    private = s.get('private', False)
    found = data.languages(private)
    totals, n_repos = found['bytes'], found['repos']
    top = sorted(totals.items(), key=lambda kv: (-kv[1], kv[0]))[:s.get('top', 6)]
    whole = sum(totals.values()) or 1
    langs = [(k, v / whole) for k, v in top]
    if s.get('other', True) and whole > sum(v for _, v in top):
        langs.append(('Other', 1 - sum(p for _, p in langs)))
    label = 'Languages: ' + ', '.join(f'{k} {p * 100:.1f}%' for k, p in langs)

    def draw(theme):
        c = Canvas(theme)
        c.css = MOTION
        y = header(c, s.get('title', 'Languages'), s.get('note', f'{n_repos} repositories, by code size'))
        y += 50
        bar(c, y, langs, sum(p for _, p in langs))
        y += 64
        col = (W - 2 * M - 40) / 2
        rows = (len(langs) + 1) // 2
        for i, (name, p) in enumerate(langs):
            cx, cy = M + (i // rows) * (col + 40), y + (i % rows) * 46
            c.rect(cx, cy - 16, 12, 12, c.t['seg'][min(i, 4)])
            c.text(cx + 24, cy, name, 28, 'label')
            c.text(cx + col, cy, f'{p * 100:.1f}%', 26, 'fg', font='mono', anchor='end')
            if i % rows < rows - 1:
                c.rect(cx + 24, cy + 18, col - 24, 1, 'line')
        return c.render(y + (rows - 1) * 46 + 48, label)
    return [picture('languages', label)], {'languages': draw}


def section_head(title, right=''):
    def draw(theme):
        c = Canvas(theme)
        header(c, title, right)
        return c.render(132, title)
    return draw


def group_card(g, n):
    """まとまりの見出しのカード。items（名前を出さない取り組みの短い説明と言語）があればカードの中に並べる"""
    items = g.get('items', [])

    def draw(theme):
        c = Canvas(theme)
        c.text(28, 70, g['title'], 44, 'fg')
        c.text(W - 28, 70, f'{n} project' + ('s' if n != 1 else ''), 26, 'subtle', anchor='end')
        y = 116
        for line in c.wrap(g.get('desc', ''), 26, W - 56):
            c.text(28, y, line, 26, 'label')
            y += 38
        if items:
            y += 4
        for it in items:
            c.rect(28, y - 6, W - 56, 1, 'line')
            y += 40
            lang_w = c.measure(it.get('lang', ''), 26, 'mono')
            for j, line in enumerate(c.wrap(it['text'], 28, W - 56 - lang_w - 32)):
                c.text(28, y + j * 40, line, 28, 'fg')
                if j == 0 and it.get('lang'):
                    c.text(W - 28, y, it['lang'], 26, 'subtle', font='mono', anchor='end')
                last = j
            y += last * 40 + 30
        return c.render(y + (8 if items else 4), group_alt(g), bg='card')
    return draw


def group_alt(g):
    parts = [f'{g["title"]}: {g.get("desc", "")}'] + [f'{it["text"]} ({it["lang"]})' if it.get('lang') else it['text']
                                                    for it in g.get('items', [])]
    return ' / '.join(parts)


def tile(p, side=None):
    """作品のタイル。side が None なら全幅、'l' か 'r' なら半幅（2 枚で 840）"""
    def draw(theme):
        full = side is None
        cw, hgt = (W, 360) if full else (416, 264)
        x0 = 4 if side == 'r' else 0
        c = Canvas(theme, W if full else 420)
        left, right = x0 + (28 if full or side == 'l' else 32), x0 + cw - 28
        c.raw(f'<clipPath id="cv"><rect x="{x0}" width="{cw}" height="{hgt}" rx="2"/></clipPath><g clip-path="url(#cv)">')
        c.text(x0 + cw * .3, hgt * .58, p['name'], 224 if full else 164, 'mark')  # 背景の大きな名前（はみ出た分は切る）
        c.raw('</g>')
        if p.get('live'):
            c.raw(f'<circle cx="{left + 5}" cy="39" r="5" fill="{c.color("point")}"/>')
            c.text(left + 18, 48, p.get('label') or 'Live', 26, 'label')
        elif p.get('private'):
            c.text(left, 48, 'Private', 26, 'subtle')
        elif p.get('label'):
            c.text(left, 48, p['label'], 26, 'label', font='mono')
        if p.get('lang'):
            c.text(right, 48, p['lang'], 26, 'subtle', font='mono', anchor='end')
        if p.get('category'):
            c.text(left, hgt - 88, p['category'], 26, 'label')
        size = 56 if full else 40
        size = min(size, size * (right - left) / max(c.measure(p['name'], size), 1))  # 長い名前は縮めて収める
        c.text(left, hgt - 28, p['name'], size, 'fg')
        return c.render(hgt, alt_of(p), bg='card', bg_x=x0, bg_w=cw)
    return draw


def alt_of(p):
    extra = ', '.join(v for v in (p.get('category'), 'Private' if p.get('private') else p.get('label'), p.get('lang')) if v)
    return f'{p["name"]} — {extra}' if extra else p['name']


def layout(projects):
    """タイルの並び：2 枚ずつ。wide は 1 枚で全幅。奇数で余った 1 枚も全幅"""
    rows, pending = [], []
    for p in projects:
        if p.get('wide'):
            rows += [pending] if pending else []
            rows.append([p])
            pending = []
        else:
            pending.append(p)
            if len(pending) == 2:
                rows.append(pending)
                pending = []
    return rows + ([pending] if pending else [])


def tiles(projects, images, prefix=''):
    lines = []
    for row in layout(projects):
        cells = []
        for p, side in zip(row, [None] if len(row) == 1 else ['l', 'r']):
            name = f'tile-{prefix}{slug(p["name"])}'
            images[name] = tile(p, side)
            href = None if p.get('private') else p.get('url')
            cells.append(picture(name, alt_of(p), '100%' if side is None else '50%', href))
        lines.append(''.join(cells))
    return lines


def sec_projects(s, data):
    """作品。groups があればまとまりごとに見出しのカードを付ける。projects だけなら平たく並べる
    名前を出したくない取り組みは、projects ではなく group の items に説明だけを書く"""
    groups = s.get('groups') or [dict(projects=s.get('projects', []))]
    size = lambda g: len(g.get('projects', [])) + len(g.get('items', []))
    n = sum(size(g) for g in groups)
    head = 'head-' + slug(s.get('title', 'Projects'))
    images = {head: section_head(s.get('title', 'Projects'), s.get('note', f'{n} projects'))}
    lines = [picture(head, s.get('title', 'Projects'))]
    for g in groups:
        if g.get('title'):
            name = 'group-' + slug(g['title'])
            images[name] = group_card(g, size(g))
            lines.append(picture(name, group_alt(g), href=g.get('url')))
        lines += tiles(g.get('projects', []), images)
    return lines, images


def sec_oss(s, data):
    found = data.oss(s.get('min_stars', 100))
    if not found:
        return [], {}  # まだ無ければ欄ごと出さない
    n = sum(len(o['prs']) for o in found)
    images = {'head-oss': section_head(s.get('title', 'OSS Contributions'), f'{n} merged PR' + ('s' if n > 1 else ''))}
    lines = [picture('head-oss', 'OSS Contributions')]
    for o in found:
        def draw(theme, o=o):
            c = Canvas(theme)
            c.text(28, 62, o['repo'], 34, 'fg')
            c.text(W - 28, 62, f'{o["stars"]:,}', 28, 'fg', font='mono', anchor='end')
            c.text(W - 28 - c.measure(f'{o["stars"]:,}', 28, 'mono') - 10, 62, 'Stars', 26, 'subtle', anchor='end')
            y = 116
            for line in c.wrap(o['desc'], 26, W - 56):
                c.text(28, y, line, 26, 'label')
                y += 38
            for pr in o['prs']:
                c.rect(28, y - 10, W - 56, 1, 'line')
                y += 34
                c.text(28, y, f'#{pr["number"]}', 26, 'subtle', font='mono')
                c.text(W - 28, y, pr['date'], 26, 'subtle', font='mono', anchor='end')
                for line in c.wrap(pr['title'], 28, 470):
                    c.text(144, y, line, 28, 'fg')
                    y += 40
            return c.render(y + 10, o['repo'], bg='card')
        name = 'oss-' + slug(o['repo'])
        images[name] = draw
        alt = f'{o["repo"]} ({o["stars"]} stars): ' + '; '.join(f'#{p["number"]} {p["title"]} ({p["date"]})' for p in o['prs'])
        lines.append(picture(name, alt, href=o['prs'][0]['url'] if len(o['prs']) == 1 else o['url']))
    return lines, images


def sec_stats(s, data):
    stats = data.stats()

    def draw(theme):
        c = Canvas(theme)
        c.css = MOTION
        y = header(c, s.get('title', 'Stats'))
        for k, st in enumerate(stats):
            parts = [(n, v) for n, v in st['parts'] if v] or st['parts'][:1]
            tot = sum(v for _, v in st['parts'])
            y += 58
            c.text(M, y, st['name'], 28, 'label')
            c.text(W - M, y + 2, f'{tot:,}', 40, 'fg', font='mono', anchor='end')
            y += 26
            bar(c, y, parts, tot, delay=.3 + k * .1)
            y = (legend(c, y + 52, parts) if tot else y + 10) + 32
            if k < len(stats) - 1:
                c.rect(M, y, W - 2 * M, 1, 'line')
        return c.render(y + 40, 'Stats: ' + '; '.join(f'{st["name"]} {sum(v for _, v in st["parts"]):,}' for st in stats))
    return [picture('stats', 'Stats')], {'stats': draw}


def sec_skills(s, data):
    rows = s['rows']
    label = 'Skills — ' + ' / '.join(f'{r["label"]}: {", ".join(r["items"])}' for r in rows)

    def draw(theme):
        c = Canvas(theme)
        y = header(c, s.get('title', 'Skills'))
        for i, r in enumerate(rows):
            y += 46
            labels, values = c.wrap(r['label'], 26, 250), c.wrap(', '.join(r['items']), 28, W - M - 308)
            for j, line in enumerate(labels):
                c.text(M, y + j * 42, line, 26, 'label')
            for j, line in enumerate(values):
                c.text(308, y + j * 42, line, 28, 'fg')
            y += (max(len(labels), len(values)) - 1) * 42 + 26
            if i < len(rows) - 1:
                c.rect(M, y, W - 2 * M, 1, 'line')
        return c.render(y + 40, label)
    return [picture('skills', label)], {'skills': draw}


def sec_footer(s, data):
    def draw(theme):
        c = Canvas(theme)
        wordmark(c, CONF.get('wordmark', USER), M, 52, 220, 30, False)
        c.rect(M, 152, W - 2 * M, 1, 'strong')
        c.text(M, 196, s.get('left', USER), 26, 'subtle')
        if s.get('right'):
            c.text(W - M, 196, s['right'], 26, 'subtle', anchor='end')
        return c.render(232, ' — '.join(v for v in (USER, s.get('right')) if v))
    return [picture('footer', USER, href=s.get('url'))], {'footer': draw}


def sec_markdown(s, data):
    """画像にせず、Markdown をそのまま書く"""
    return [s['text']], {}


SECTIONS = dict(hero=sec_hero, contributions=sec_contributions, languages=sec_languages, projects=sec_projects,
                oss=sec_oss, stats=sec_stats, skills=sec_skills, footer=sec_footer, markdown=sec_markdown)


# == 組み立て ==
def build(data, out):
    """out に画像を書き、README.md の中身を返す"""
    blocks, images = [], {}
    for s in CONF['sections']:
        if s['type'] not in SECTIONS:
            raise Stop(f'知らない欄の種類です: {s["type"]}（使えるのは {", ".join(SECTIONS)}）')
        lines, imgs = SECTIONS[s['type']](s, data)
        for name in imgs:
            if name in images:
                raise Stop(f'画像の名前が重なりました: {name}（同じ種類の欄を 2 つ置くときは title を変える）')
        images.update(imgs)
        if lines:
            blocks.append('\n'.join(lines))
    for name, draw in images.items():
        for theme in THEMES:
            svg = draw(theme)
            ElementTree.fromstring(svg)  # XML として壊れていないか
            if len(svg.encode()) > MAX_BYTES:
                raise Stop(f'{name}-{theme}.svg が大きすぎます（{len(svg.encode()):,} bytes）')
            with open(os.path.join(out, f'{name}-{theme}.svg'), 'w', encoding='utf-8') as f:
                f.write(svg)
    note = '<!-- このファイルは readme/build.py が readme/profile.json から作る。直接書き換えない -->'
    return note + '\n\n' + '\n\n'.join(blocks) + '\n'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--data')
    ap.add_argument('--save')
    args = ap.parse_args()
    cache = json.load(open(args.data, encoding='utf-8')) if args.data else {}
    data = Data(cache)
    tmp = tempfile.mkdtemp()
    try:
        readme = build(data, tmp)
    except Stop as e:
        print('止めました（何も変えていません）:', e, file=sys.stderr)
        sys.exit(1)
    finally:
        if args.save:
            with open(args.save, 'w', encoding='utf-8') as f:
                json.dump(cache, f, ensure_ascii=False, indent=1)
    gen = os.path.join(ROOT, GEN)
    if os.path.isdir(gen):
        shutil.rmtree(gen)
    shutil.move(tmp, gen)
    os.chmod(gen, 0o755)
    with open(os.path.join(ROOT, 'README.md'), 'w', encoding='utf-8') as f:
        f.write(readme)
    print(f'{len(os.listdir(gen))} 枚の画像と README.md を作り直しました')


if __name__ == '__main__':
    main()
