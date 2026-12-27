#!/usr/bin/env python3
"""
ABYSS BOAT の Windows 11 対応版を、別のフォルダに作ります。元のゲームは変更しません。

  python make_win11.py --game 元のフォルダ --out 新しいフォルダ
                       --dgvoodoo dgVoodoo2_87_8.zip --ffmpeg ffmpeg.exe
                       [--mode window|fullscreen] [--display 1|2]
"""
import argparse
import glob
import hashlib
import os
import re
import shutil
import subprocess
import sys
import zipfile

import convert_movies
import patch_exe

# 動作を確認した dgVoodoo2 2.87.8 の MS/x86/D3D8.dll
DGV_SHA256 = "b146e52ab045ce870174ca888a14c3e40b43cf3c7f3c4321737066b63db5ff93"
EXE_NAME = {"window": "AbyssBoat_Window.exe", "fullscreen": "AbyssBoat_Fullscreen.exe"}


def conf_values(mode):
    v = {"ScalingMode": "stretched_ar", "CaptureMouse": "false", "DesktopBitDepth": "16",
         "FullscreenAttributes": "fake", "dgVoodooWatermark": "false"}
    if mode == "window":
        v.update(FullScreenMode="false", AppControlledScreenMode="false")
    return v


def edit_conf(text, values):
    for key, value in values.items():
        text, n = re.subn(r"(?m)^(%s[ \t]*=)[^\r\n]*" % key, r"\g<1> " + value, text)
        if n != 1:
            raise ValueError("dgVoodoo.conf の %s が想定と違います (%d 件)" % (key, n))
    return text


def read_dgvoodoo(path):
    with zipfile.ZipFile(path) as z:
        names = {n.replace("\\", "/").lower(): n for n in z.namelist()}
        try:
            return (z.read(names["ms/x86/d3d8.dll"]),
                    z.read(names["dgvoodoo.conf"]).decode("utf-8"))
        except KeyError as e:
            raise ValueError("dgVoodoo2 の zip に %s がありません" % e)


def game_config_source(ready):
    """設定画面の「標準」を、exe の既定のボタンに合わせたもの。"""
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "game_config.pyw")
    with open(path, "rb") as f:
        text = f.read()
    old = b"READY_DEFAULT = 6 "
    if text.count(old) != 1:
        raise ValueError("game_config.pyw の内容が想定と違います。")
    return text.replace(old, b"READY_DEFAULT = %d " % patch_exe.READY_NUMBER[ready])


def find_ffmpeg(path):
    """ffmpeg の絶対パス。Indeo 5 を読めることも確かめる。"""
    found = os.path.abspath(path) if os.path.isfile(path) else shutil.which(path)
    if not found:
        raise ValueError("ffmpeg が見つかりません: %s" % path)
    try:
        listing = subprocess.run([found, "-v", "error", "-decoders"], check=True, stdin=subprocess.DEVNULL,
                                 stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                 creationflags=convert_movies.NO_WINDOW).stdout
    except (OSError, subprocess.CalledProcessError) as e:
        raise ValueError("ffmpeg を実行できません: %s (%s)" % (found, e))
    if b" indeo5 " not in listing:
        raise ValueError("この ffmpeg は Indeo 5 の動画を読めません: %s" % found)
    return found


def make(a):
    exe = os.path.join(a.game, "AbyssBoat.exe")
    # コピーを始める前に、足りないものを調べる
    if not os.path.isfile(exe):
        raise ValueError("AbyssBoat.exe が見つかりません。--game の場所を確かめてください: %s" % a.game)
    if not glob.glob(os.path.join(a.game, "movie", "*.avi")):
        raise ValueError("ゲームのフォルダに movie フォルダの動画がありません: %s" % a.game)
    if not os.path.isfile(a.dgvoodoo):
        raise ValueError("dgVoodoo2 の zip が見つかりません: %s" % a.dgvoodoo)
    with open(exe, "rb") as f:
        new_exe = patch_exe.build(f.read(), a.mode, a.display, ready=a.ready_button,
                                  settings=a.settings)
    dll, conf = read_dgvoodoo(a.dgvoodoo)
    if hashlib.sha256(dll).hexdigest() != DGV_SHA256:
        print("[注意] dgVoodoo2 が確認済みの 2.87.8 と違います。このまま続けます。")
    conf = edit_conf(conf, conf_values(a.mode))
    if os.path.exists(a.out):
        raise ValueError("出力先がすでにあります。別の名前にするか、いらなければ消してください: %s" % a.out)
    ffmpeg = find_ffmpeg(a.ffmpeg)

    os.makedirs(a.out)
    try:
        fill(a, ffmpeg, new_exe, dll, conf)
    except BaseException:
        shutil.rmtree(a.out, ignore_errors=True)    # 今作ったフォルダだけ。作りかけを残さない
        raise
    print("完成しました。起動するファイル: %s" % os.path.join(a.out, EXE_NAME[a.mode]))


def fill(a, ffmpeg, new_exe, dll, conf):
    """新しく作ったフォルダに、必要なものをすべて入れる。"""
    print("ゲームデータをコピーしています...")
    data = glob.glob(os.path.join(a.game, "*.PAK"))
    if not data:
        raise ValueError("PAK ファイルが見つかりません: %s" % a.game)
    for name in ("AbyssBoat.INI", "readme.txt", "SAVEFILE.DAT"):
        p = os.path.join(a.game, name)
        if os.path.exists(p):
            data.append(p)
    for p in data:
        shutil.copy2(p, a.out)
    if a.settings == "ini":
        with open(os.path.join(a.out, "AbyssBoat.INI"), "ab") as f:
            f.write(patch_exe.ini_section(a.ready_button).replace("\n", "\r\n").encode("cp932"))
        with open(os.path.join(a.out, "ゲーム設定.pyw"), "xb") as f:
            f.write(game_config_source(a.ready_button))

    print("動画を変換しています...")
    convert_movies.convert_all(ffmpeg, os.path.join(a.game, "movie"),
                               os.path.join(a.out, "movie"), a.mode)

    for name, blob in (("dgv8.dll", dll), ("D3D8.dll", dll),
                       ("dgVoodoo.conf", conf.encode("utf-8")), (EXE_NAME[a.mode], new_exe)):
        with open(os.path.join(a.out, name), "xb") as f:
            f.write(blob)


def main():
    ap = argparse.ArgumentParser(description="ABYSS BOAT の Windows 11 対応版を作ります。")
    ap.add_argument("--game", required=True, help="インストール済みのゲームのフォルダ")
    ap.add_argument("--out", required=True, help="新しく作るフォルダ")
    ap.add_argument("--dgvoodoo", required=True, help="公式配布の dgVoodoo2 の zip")
    ap.add_argument("--ffmpeg", required=True, help="ffmpeg.exe の場所")
    ap.add_argument("--mode", choices=("window", "fullscreen"), default="window")
    ap.add_argument("--display", type=int, choices=(1, 2), default=1)
    ap.add_argument("--settings", choices=("ini", "original"), default="ini",
                    help="ini はスティックの判定、ボタン、メニューバーの線、窓の大きさを AbyssBoat.INI で"
                         "変えられる(既定)。original は元のまま")
    ap.add_argument("--ready-button", choices=("menu", "rb"), default="menu",
                    help="Xbox 系パッドで武器を構えるボタン(既定は元のままの menu)")
    a = ap.parse_args()
    try:
        make(a)
    except (ValueError, OSError, zipfile.BadZipFile, subprocess.CalledProcessError) as e:
        print("[ERROR] %s" % e)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
