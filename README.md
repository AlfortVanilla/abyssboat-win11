# abyssboat-win11

[English](README.en.md)

> **準備中です。** ウィンドウ版でエンディングまで進めることは確認しました(体力が減らないテスト用の exe を使用)。
> 全画面版と、画面が1枚の環境は、まだ確認していません。

**ABYSS BOAT**(Leaf / AQUAPLUS)を Windows 11 で遊べるようにするツールです。
手持ちのゲームから、対応版を別のフォルダに作ります。元のゲームは変更しません。

## 直るもの

- 文字や背景の表示崩れ
- 再生できない動画(Indeo 5)
- 小さくて動かせない窓(ウィンドウ版。大きさも選べます)
- 音のない場所や、狙って撃つ場面で落ちる不具合

原因と仕組みは [docs/TECHNICAL.md](docs/TECHNICAL.md) にあります。

## 必要なもの

- インストール済みの ABYSS BOAT
- Python 3(3.10 で確認。追加のパッケージは不要)
- [dgVoodoo2](https://github.com/dege-diosg/dgVoodoo2/releases) の zip(2.87.8 で確認)
- ffmpeg(Indeo 5 を読めるもの)
- 空き容量 約 500MB

## 使い方

```bat
python tools\make_win11.py --game "C:\Games\AbyssBoat" --out "C:\Games\AbyssBoat_Win11" ^
    --dgvoodoo "dgVoodoo2_87_8.zip" --ffmpeg "ffmpeg.exe" --mode window
```

終わったら、`AbyssBoat_Window.exe` をエクスプローラーから起動します。

| 指定 | 意味 |
|---|---|
| `--mode window` | ウィンドウ表示(既定) |
| `--mode fullscreen` | 全画面表示。exe は `AbyssBoat_Fullscreen.exe` |
| `--settings original` | スティックとボタンの処理、メニューバーの絵を元のままにする。既定(`ini`)は、斜めでも入力が消えないように判定を 90% → 50% にゆるめ、判定、ボタン、メニューバー右側の線(元のまま・なめらか)、窓の大きさ(ウィンドウ版)を変えられるようにする。設定は、出力先の `ゲーム設定.pyw` をダブルクリックするか、`AbyssBoat.INI` の `[Pad]` と `[Display]` を編集する |
| `--ready-button rb` | Xbox 系パッドで、武器を構えるボタンの既定をメニューから RB に変える |
| `--display 2` | Direct3D に2番目の画面を使わせる(既定は 1) |

元のフォルダにセーブデータ(`SAVEFILE.DAT`)があれば、一緒にコピーします。

## 注意

- 対応するのは、動作を確認した版の `AbyssBoat.exe` だけです。違う版なら何もせずに止まります。
- ウイルス対策ソフトが、作った exe の起動を止めることがあります。
- 終了にはタイトルメニューの EXIT を使ってください。

## 同梱していないもの

ゲームの実行ファイル・動画・データ、dgVoodoo2、ffmpeg は含みません。
正規に入手したゲームが必要です。これは非公式のツールで、アクアプラスとは関係ありません。

## ライセンス

MIT License。[LICENSE](LICENSE) を参照してください。対象はこのリポジトリのツールと文書だけです。
