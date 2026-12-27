#!/usr/bin/env python3
"""
movie フォルダの AVI (Indeo 5) を Motion JPEG に変換します。元の動画は変更しません。

  python convert_movies.py --ffmpeg ffmpeg.exe --movdir 元のmovie --outdir 出力先
                           [--mode window|fullscreen]

fullscreen では、16:9 の画面で横に伸びないよう左右に黒帯を付けます。
音声は無変換でコピーします。
"""
import argparse
import glob
import os
import struct
import subprocess
import sys

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)     # 画面から使うとき、黒い窓を出さない


def read_header(path):
    """AVI ヘッダから (FOURCC, 幅, 高さ, コマ数) を読む。"""
    with open(path, "rb") as f:
        d = f.read(0x2000)
    if d[:4] != b"RIFF" or d[8:12] != b"AVI ":
        raise ValueError("%s: AVI ではありません" % path)
    i = d.index(b"avih") + 8
    frames, = struct.unpack_from("<I", d, i + 16)
    w, h = struct.unpack_from("<II", d, i + 32)
    j = d.index(b"strf", d.index(b"vids")) + 8
    return d[j + 16:j + 20], w, h, frames


def convert(ffmpeg, src, dst, mode):
    cmd = [ffmpeg, "-v", "error", "-n", "-i", src, "-map", "0:v:0", "-map", "0:a?"]
    if mode == "fullscreen":
        cmd += ["-vf", "pad=856:480:108:0:black"]
    cmd += ["-c:v", "mjpeg", "-q:v", "2", "-pix_fmt", "yuvj420p", "-c:a", "copy", dst]
    subprocess.run(cmd, check=True, stdin=subprocess.DEVNULL, creationflags=NO_WINDOW)
    before, after = read_header(src), read_header(dst)
    if after[0] != b"MJPG" or before[3] != after[3]:
        raise ValueError("%s: 変換結果が正しくありません (%r -> %r)" % (dst, before, after))
    return after


def convert_all(ffmpeg, movdir, outdir, mode):
    files = sorted(glob.glob(os.path.join(movdir, "*.avi")))
    if not files:
        raise ValueError("AVI が見つかりません: %s" % movdir)
    os.makedirs(outdir, exist_ok=True)
    for n, src in enumerate(files, 1):
        name = os.path.basename(src)
        dst = os.path.join(outdir, name)
        if os.path.exists(dst):
            raise ValueError("出力先がすでにあります: %s" % dst)
        _, w, h, frames = convert(ffmpeg, src, dst, mode)
        print("  [%d/%d] %s  %dx%d  %d コマ" % (n, len(files), name, w, h, frames))
    return len(files)


def main():
    ap = argparse.ArgumentParser(description="ABYSS BOAT の動画を Motion JPEG に変換します。")
    ap.add_argument("--ffmpeg", required=True)
    ap.add_argument("--movdir", required=True)
    ap.add_argument("--outdir", required=True)
    ap.add_argument("--mode", choices=("window", "fullscreen"), default="window")
    a = ap.parse_args()
    try:
        convert_all(a.ffmpeg, a.movdir, a.outdir, a.mode)
    except (ValueError, OSError, subprocess.CalledProcessError) as e:
        print("[ERROR] %s" % e)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
