# readme/

このリポジトリの README.md と `assets/gen/` の画像を作る仕組みです。設定ファイル 1 つと GitHub のデータから、プロフィール README を SVG 画像で組み立てます。見た目と作りの考え方は [4ltena のプロフィール](https://github.com/4ltena)を参考にしました（コードは含みません）。

人ごとに違うことは `profile.json` にだけ書きます。`build.py` は誰のプロフィールでも動きます。

中身を変えるときは `profile.json` を直して main に push します。Actions が README.md と画像を作り直します。README.md と `assets/gen/` は手で直しません。

## 構成

```text
README.md                      build.py が丸ごと作る（手で直さない）
assets/gen/*.svg               build.py が丸ごと作る画像（手で直さない）
readme/profile.json            設定：誰の、どの欄を、どの順で、どの色で
readme/build.py                作る仕組み（Python の標準ライブラリだけ）
readme/glyphs.json             Geist・Geist Mono の文字の輪郭
readme/OFL-Geist.txt           フォントのライセンス
readme/make_glyphs.py          フォントから glyphs.json を作る（字を足すときだけ使う）
.github/workflows/rebuild.yml  毎日 6:17（日本時間）と readme/ の変更時に build.py を動かす
LICENSE                        コードのライセンス（MIT）
NOTICE.md                      ファイルごとのライセンスの範囲と、参考にしたものの表記
```

## profile.json の書き方

| 項目 | 意味 |
|---|---|
| `user` | GitHub のユーザー名 |
| `wordmark` | 見出しとフッターに線の字で描く名前（A〜Z と空白） |
| `palette` | 差し色。名前（下の表）か、`{"dark": {"accent", "point"}, "light": {...}, "seal": bool}` を直接書く |
| `sections` | 欄を上から順に並べる |

欄の種類（`type`）：

| type | 中身 | 主な項目 |
|---|---|---|
| `hero` | 名前の線の字と一言 | `lines`、`tags`、`link`（`text`・`url`） |
| `contributions` | 直近 1 年の貢献（週ごとの棒） | `title` |
| `languages` | 言語ごとのコード量の割合 | `private`（非公開も数える）、`top`、`other`、`note` |
| `projects` | 作品のタイル。`groups` でまとまりに分けられる | `title`、`groups`（`title`・`desc`・`items`・`projects`）または `projects` |
| `oss` | 他人のリポジトリにマージされた PR。無ければ欄ごと出さない | `min_stars` |
| `stats` | コミット・PR・Issue・Star・公開リポジトリの数 | `title` |
| `skills` | 技術の表 | `rows`（`label`・`items`） |
| `footer` | 小さな名前と罫線 | `left`、`right`、`url` |
| `markdown` | 画像にせず Markdown をそのまま書く | `text` |

作品（`projects` の 1 件）の項目：`name`、`url`、`category`、`lang`、`label`（版など）、`live`（左上に差し色の点）、`private`（左上に Private と書き、リンクを付けない）、`wide`（1 枚で全幅）。タイルは 2 枚ずつ横に並び、数が奇数なら最後の 1 枚を全幅にします。

名前を出したくない取り組み（非公開のリポジトリなど）は、タイルにせず、まとまり（`groups` の 1 件）の `items` に `{"text": 説明, "lang": 言語}` だけを書きます。まとまりのカードの中に、名前のない 1 行として並びます。`profile.json` は公開するリポジトリに置くので、ここにも非公開の名前を書かないでください。

差し色の名前：

| 名前 | 色 |
|---|---|
| `araishu` | 洗朱（今の設定） |
| `ainezu` | 藍鼠。洗朱は名前の右下の落款（四角）と今週の棒だけ |
| `yamabuki` | 山吹 |
| `kakishibu` | 柿渋 |
| `sabiasagi` | 錆浅葱 |

色は伝統色そのままではなく、どちらのテーマでも字として読める明るさ（コントラスト比 4.5 以上）に合わせてあります。

## 作りの要点

- **字の埋め込み**：README の画像は Web フォントを読めないので、Geist の輪郭を `<defs>` に入れ、`<use>` で並べる。どの端末でも同じ見た目になる。
- **欄の型**：左に大きな題、右に小さな補足、下に罫線。左右の余白は 32、字は 26 以上（スマホで 0.4 倍ほどに縮むため）。
- **タイル**：全幅は幅 840、半幅は幅 420 の画像を `width="50%"` で 2 枚続けて置く。背景に名前を大きく薄く描き、はみ出た分を切る。
- **動き**：名前の線を引く、罫線と棒が伸びる、字が浮かぶ。`prefers-reduced-motion` のときは動かさない。
- **安全な作り直し**：画像はすべて一時フォルダーに作り、XML として読めるか・大きすぎないかを確かめてから入れ替える。途中で止まれば何も変えない。

## トークン

| 名前 | 要るとき | 中身 |
|---|---|---|
| `GITHUB_TOKEN` | いつも（Actions では自動で入る） | API の回数制限を緩めるためだけ |
| `PROFILE_TOKEN` | `languages` で `"private": true` のとき | fine-grained token。権限は Metadata の Read-only だけ。有効期限を設け、集計対象だけを選択する。全件を集計するときは All repositories を選ぶ |

`PROFILE_TOKEN` が無いのに `"private": true` にすると、何も変えずに止まります（前日の画像が残ります）。非公開リポジトリの名前は README にも保存するデータにも残らず、件数と言語ごとの量だけを使います。取得に失敗したときのメッセージでも、非公開リポジトリは「n 件目のリポジトリ（非公開）」と書き、名前を出しません（Actions のログは公開されるため）。

### GitHub Actions の設定

Environment `profile-build` を作り、Deployment branches and tags で Branch の `main` だけを許可します。非公開分を集計する場合は、ここに Environment secret として `PROFILE_TOKEN` を登録します。同名の Repository secret は残しません。本人確認、非公開分を含む一覧取得、非公開リポジトリの言語取得にだけこのトークンを使います。

生成ジョブは読み取り専用です。公開ジョブは同じ実行の成果物（保存期間1日）を検査し、README と SVG の変更だけを main に push します。途中で main が進んだ場合は最新版で再実行してください。手動実行も main に限定しています。

## 使い方

手元で作り直すとき（リポジトリの直下で実行）：

```bash
PROFILE_TOKEN=$(gh auth token) python3 readme/build.py --save /tmp/data.json   # 取得して、取得結果も保存
python3 readme/build.py --data /tmp/data.json                                   # 保存した結果で作り直す（見た目を直すとき）
```

ほかの人が自分のプロフィールに使うとき：

1. 公開リポジトリ `<user>/<user>` を作る。
2. このリポジトリの MIT と OFL のファイル（[../NOTICE.md](../NOTICE.md) の表を参照）を写し、`readme/profile.json` を自分の内容で書く。
3. 非公開も数えるなら、上の「トークン」の権限で fine-grained token を作り、Secrets に `PROFILE_TOKEN` として入れる。
4. push すると Actions の「Rebuild profile README」が動き、README.md と画像ができる。

字を足すとき（フォントは https://cdn.jsdelivr.net/npm/geist@1.10.0/dist/fonts/ から取得）：

```bash
uv run --no-project --with fonttools python readme/make_glyphs.py Geist-Regular.ttf GeistMono-Regular.ttf
```

画像の中の字は英語（ASCII）だけです。日本語を使うなら、日本語フォントの輪郭を glyphs.json に足す必要があります。

## ライセンス

| ファイル | ライセンス | 理由 |
|---|---|---|
| `readme/build.py`、`readme/make_glyphs.py`、`readme/README.md`、workflow | MIT（`LICENSE`） | ほかの人が自分のプロフィールに流用できるようにする。短く、条件が「著作権表示を残す」だけで分かりやすい。Apache-2.0 は特許の条項があり、この規模には重い |
| `readme/glyphs.json` | OFL 1.1（`readme/OFL-Geist.txt`） | Geist の輪郭から作ったもので、フォントの OFL を引き継ぐ必要がある |
| `readme/profile.json`、`README.md`、`assets/gen/` | 付けない | 自分のことを書いた中身なので、流用は許さない |

範囲は `NOTICE.md` に英語で書き、参考にした 4ltena さんのプロフィールの名前もそこに出しています。
