#!/usr/bin/env python3
"""
ABYSS BOAT の Windows 11 対応版を、画面で場所を選んで作ります。

ダブルクリックで開きます。元のゲームは変更しません。
"""
import argparse
import contextlib
import ctypes
import glob
import hashlib
import os
import queue
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import tkinter as tk
import uuid
import webbrowser
import zipfile
from tkinter import filedialog, messagebox, ttk

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "tools"))
sys.dont_write_bytecode = True
try:
    import make_win11
    import patch_exe
except ImportError:
    make_win11 = None

TITLE = "ABYSS BOAT かんたん作成"
DGV_PAGE = "https://github.com/dege-diosg/dgVoodoo2/releases/tag/v2.87.8"
FFMPEG_PAGE = "https://www.gyan.dev/ffmpeg/builds/"
OUT_NAMES = {"window": "AbyssBoat_Win11", "fullscreen": "AbyssBoat_Fullscreen"}
FREE_NEEDED = 600 * 1024 * 1024
MOVIES = 15
GOOD, BAD, PLAIN = "#070", "#b00", "#555"


# --- ファイルを探す・調べる ---
def downloads():
    """「ダウンロード」フォルダ。場所を変えていても見つける。"""
    guid = (ctypes.c_byte * 16).from_buffer_copy(uuid.UUID("374DE290-123F-4565-9164-39C4925E467B").bytes_le)
    out = ctypes.c_wchar_p()
    if ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(guid), 0, None, ctypes.byref(out)) == 0:
        return out.value
    return os.path.join(os.path.expanduser("~"), "Downloads")


def places():
    return [HERE, os.path.dirname(HERE), downloads()]


def newest(patterns, check, folders):
    """条件に合う中で、いちばん新しいもの。なければ空文字。"""
    for folder in folders:
        hits = {p for pattern in patterns for p in glob.glob(os.path.join(glob.escape(folder), pattern))}
        for path in sorted(hits, key=os.path.getmtime, reverse=True):
            if check(path)[0]:
                return path
    return ""


def member(path, pattern):
    """zip の中で、pattern に合う最初の名前。zip でなければ None。"""
    try:
        with zipfile.ZipFile(path) as z:
            return next((n for n in z.namelist() if re.search(pattern, n.replace("\\", "/"), re.I)), None)
    except (OSError, zipfile.BadZipFile):
        return None


def check_game(path):
    if not path:
        return False, "「選ぶ」を押して、ゲームの AbyssBoat.exe を選んでください。"
    try:
        with open(path, "rb") as f:
            digest = hashlib.sha256(f.read()).hexdigest()
    except OSError:
        return False, "開けません。選び直してください。"
    if digest != patch_exe.KNOWN_SHA256:
        return False, "確認した版と違うか、すでに書き換えた exe です。この版には対応していません。"
    folder = os.path.dirname(path)
    if not glob.glob(os.path.join(glob.escape(folder), "*.PAK")) or \
            not glob.glob(os.path.join(glob.escape(folder), "movie", "*.avi")):
        return False, "同じフォルダに、ゲームのデータ(PAK と movie)がありません。"
    return True, "対応している版です。"


def check_dgv(path):
    if not path:
        return False, "配布ページから dgVoodoo2_87_8.zip をダウンロードしてください。"
    if not (member(path, r"^ms/x86/d3d8\.dll$") and member(path, r"^dgvoodoo\.conf$")):
        return False, "dgVoodoo2 の zip ではないようです。dgVoodoo2_87_8.zip を選んでください。"
    if re.search(r"_(dbg|dev)", os.path.basename(path), re.I):
        return False, "これは開発者向けです。名前に _dbg や _dev が付かないものを選んでください。"
    try:
        dll, _ = make_win11.read_dgvoodoo(path)
    except (OSError, ValueError, zipfile.BadZipFile):
        return False, "zip が壊れているようです。ダウンロードし直してください。"
    if hashlib.sha256(dll).hexdigest() != make_win11.DGV_SHA256:
        return True, "使えますが、確認した版(2.87.8)とは違います。"
    return True, "使えます(zip のままで大丈夫です)。"


def check_ffmpeg(path):
    if not path:
        return False, "配布ページから ffmpeg-release-essentials.zip をダウンロードしてください。"
    if os.path.basename(path).lower() == "ffmpeg.exe" and os.path.isfile(path):
        return True, "使えます。"
    if not member(path, r"(^|/)ffmpeg\.exe$"):
        return False, "中に ffmpeg.exe がありません。ffmpeg-release-essentials.zip を選んでください。"
    return True, "使えます(zip のままで大丈夫です)。"


def check_out(path):
    if os.path.exists(path):
        return False, "同じ名前のフォルダがもうあります。「変える」で別の場所を選んでください。"
    parent = path
    while not os.path.isdir(parent):
        parent, old = os.path.dirname(parent), parent
        if parent == old:
            return False, "この場所には作れません。"
    if shutil.disk_usage(parent).free < FREE_NEEDED:
        return False, "空き容量が足りません(600MB ほど必要です)。"
    return True, "ここに新しく作ります。元のゲームはそのまま残ります。"


def free_name(parent, mode):
    """parent の中で、まだ使われていない作成先の名前。"""
    path, n = os.path.join(parent, OUT_NAMES[mode]), 2
    while os.path.exists(path):
        path, n = os.path.join(parent, "%s_%d" % (OUT_NAMES[mode], n)), n + 1
    return os.path.normpath(path)


# --- 作成 ---
class Lines:
    """print の内容を、1 行ずつ画面へ渡す。"""
    def __init__(self, send):
        self.send, self.rest = send, ""

    def write(self, text):
        *lines, self.rest = (self.rest + text).split("\n")
        for line in lines:
            self.send(line)

    def flush(self):
        pass


def create(game, dgv, ffmpeg, out, mode):
    """対応版を作り、起動する exe の場所を返す。"""
    with tempfile.TemporaryDirectory() as temp:
        if os.path.basename(ffmpeg).lower() != "ffmpeg.exe":
            print("ffmpeg を取り出しています...")
            name = member(ffmpeg, r"(^|/)ffmpeg\.exe$")
            target = os.path.join(temp, "ffmpeg.exe")
            with zipfile.ZipFile(ffmpeg) as z, z.open(name) as src, open(target, "wb") as dst:
                shutil.copyfileobj(src, dst)
            ffmpeg = target
        make_win11.make(argparse.Namespace(
            game=os.path.dirname(game), out=out, dgvoodoo=dgv, ffmpeg=ffmpeg,
            mode=mode, display=1, settings="ini", ready_button="menu"))
    return os.path.join(out, make_win11.EXE_NAME[mode])


# --- 画面 ---
class App:
    ROWS = (("game", "1. ゲーム", "AbyssBoat.exe", "選ぶ", None),
            ("dgv", "2. dgVoodoo2", "画面を映すためのソフト", "選ぶ", DGV_PAGE),
            ("ffmpeg", "3. ffmpeg", "動画を変換するソフト", "選ぶ", FFMPEG_PAGE),
            ("out", "5. 作る場所", "", "変える", None))
    MODES = (("window", "ウィンドウ(おすすめ)"), ("fullscreen", "全画面(メインの画面に表示)"))
    CHECKS = {"game": check_game, "dgv": check_dgv, "ffmpeg": check_ffmpeg, "out": check_out}

    def __init__(self, root):
        self.root, self.queue, self.running, self.done = root, queue.Queue(), False, None
        self.paths = {"game": "", "dgv": "", "ffmpeg": "", "out": free_name("C:\\Games", "window")}
        self.labels, self.notes, self.buttons, self.ok = {}, {}, [], {}
        root.title(TITLE)
        root.resizable(False, False)
        frame = ttk.Frame(root, padding=16)
        frame.grid()
        ttk.Label(frame, text="Windows 11 で遊べる ABYSS BOAT を作ります。元のゲームは変更しません。").grid(
            row=0, column=0, sticky="w", pady=(0, 10))
        self.mode = tk.StringVar(value="window")
        box = ttk.LabelFrame(frame, text="4. 表示のしかた", padding=(10, 6))
        box.grid(row=4, column=0, sticky="ew", pady=4)
        for n, (mode, label) in enumerate(self.MODES):
            radio = ttk.Radiobutton(box, text=label, value=mode, variable=self.mode, command=self.change_mode)
            radio.grid(row=0, column=n, padx=(0, 24))
            self.buttons.append(radio)
        for n, (key, title, about, button, page) in zip((1, 2, 3, 5), self.ROWS):
            box = ttk.LabelFrame(frame, text=title + ("  (%s)" % about if about else ""), padding=(10, 6))
            box.grid(row=n, column=0, sticky="ew", pady=4)
            box.columnconfigure(0, weight=1)
            self.labels[key] = ttk.Label(box, width=72, anchor="w")
            self.labels[key].grid(row=0, column=0, sticky="w")
            self.notes[key] = ttk.Label(box, width=72, anchor="w")
            self.notes[key].grid(row=1, column=0, sticky="w")
            bar = ttk.Frame(box)
            bar.grid(row=0, column=1, rowspan=2, padx=(8, 0))
            choose = ttk.Button(bar, text=button, width=14, command=lambda k=key: self.choose(k))
            choose.grid(row=1)
            self.buttons.append(choose)
            if page:
                ttk.Button(bar, text="配布ページを開く", width=14,
                           command=lambda p=page: webbrowser.open(p)).grid(row=0, pady=(0, 4))
        self.message = ttk.Label(frame, wraplength=640)
        self.message.grid(row=6, column=0, sticky="w", pady=(10, 6))
        self.bar = ttk.Progressbar(frame, maximum=MOVIES + 2)
        self.bar.grid(row=7, column=0, sticky="ew")
        self.start_button = ttk.Button(frame, text="作成する", command=self.start)
        self.start_button.grid(row=8, column=0, pady=(12, 0), ipadx=24, ipady=4)
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.bind("<FocusIn>", lambda e: e.widget is root and self.search())
        self.search()
        self.refresh()

    def search(self):
        """まだ選んでいないものを、ツールのフォルダとダウンロードから探す。"""
        if self.running or self.done:
            return
        found = False
        for key, patterns in (("dgv", ["dgVoodoo2_*.zip"]), ("ffmpeg", ["ffmpeg*.zip", "ffmpeg.exe"])):
            if not self.paths[key]:
                self.paths[key] = newest(patterns, self.CHECKS[key], places())
                found = found or bool(self.paths[key])
        if found:
            self.refresh()

    def refresh(self):
        for key, path in self.paths.items():
            self.ok[key], note = self.CHECKS[key](path)
            shown = path if len(path) <= 70 else path[:25] + "…" + path[-44:]
            self.labels[key].config(text=shown or "(まだ選んでいません)")
            self.notes[key].config(text=("✓ " if self.ok[key] else "→ ") + note,
                                   foreground=GOOD if self.ok[key] else BAD if path else PLAIN)
        ready = all(self.ok.values())
        self.start_button.config(state="normal" if ready else "disabled")
        self.say("準備ができました。「作成する」を押してください。" if ready else
                 "→ が付いている所をそろえると、「作成する」が押せるようになります。")

    def say(self, text, color="#333"):
        self.message.config(text=text, foreground=color)

    def change_mode(self):
        """作る場所の名前を、表示のしかたに合わせる。親フォルダはそのまま。"""
        self.paths["out"] = free_name(os.path.dirname(self.paths["out"]), self.mode.get())
        self.refresh()

    def choose(self, key):
        if key == "out":
            path = filedialog.askdirectory(parent=self.root, title="どこに作りますか?")
            path = path and free_name(path, self.mode.get())
        else:
            kinds = {"game": [("ABYSS BOAT", "AbyssBoat.exe")],
                     "dgv": [("dgVoodoo2 の zip", "*.zip")],
                     "ffmpeg": [("ffmpeg", "*.zip ffmpeg.exe")]}[key]
            path = filedialog.askopenfilename(parent=self.root, filetypes=kinds,
                                              initialdir=None if key == "game" else downloads())
        if path:
            self.paths[key] = os.path.normpath(path)
            self.refresh()

    def start(self):
        self.refresh()
        if self.running or not all(self.ok.values()):
            return
        self.running = True
        for b in self.buttons + [self.start_button]:
            b.config(state="disabled")
        self.bar.config(value=0)
        self.say("始めています...")
        threading.Thread(target=self.work, args=(dict(self.paths), self.mode.get()), daemon=True).start()
        self.root.after(100, self.poll)

    def work(self, p, mode):
        try:
            with contextlib.redirect_stdout(Lines(lambda line: self.queue.put(("line", line)))):
                self.queue.put(("done", create(p["game"], p["dgv"], p["ffmpeg"], p["out"], mode)))
        except PermissionError as e:
            self.queue.put(("error", "書き込めませんでした。「作る場所」を変えてみてください。\n\n%s" % e))
        except subprocess.CalledProcessError:
            self.queue.put(("error", "動画の変換に失敗しました。ffmpeg をダウンロードし直してみてください。"))
        except Exception as e:                      # 画面のない所で消えないよう、必ず知らせる
            self.queue.put(("error", str(e) or repr(e)))

    def poll(self):
        while not self.queue.empty():
            kind, value = self.queue.get()
            if kind == "line":
                step = re.match(r"\s*\[(\d+)/(\d+)\]", value)
                if step:
                    self.bar.config(value=1 + int(step.group(1)))
                    self.say("動画を変換しています... (%s/%s)" % step.groups())
                elif not value.startswith("完成"):
                    self.say(value)
            else:
                self.finish(kind, value)
                return
        self.root.after(100, self.poll)

    def finish(self, kind, value):
        self.running = False
        if kind == "error":
            self.bar.config(value=0)
            for b in self.buttons:
                b.config(state="normal")
            self.refresh()
            self.say("作成できませんでした。", BAD)
            messagebox.showerror(TITLE, "作成できませんでした。\n\n" + value, parent=self.root)
            return
        self.done = value
        self.bar.config(value=MOVIES + 2)
        self.say("完成しました! 「フォルダを開く」を押し、%s をダブルクリックすると遊べます。"
                 % os.path.basename(value), GOOD)
        self.start_button.config(text="フォルダを開く", state="normal", command=self.reveal)

    def reveal(self):
        subprocess.Popen('explorer /select,"%s"' % self.done)

    def close(self):
        if self.running:
            messagebox.showinfo(TITLE, "作成中です。終わるまでお待ちください。", parent=self.root)
        else:
            self.root.destroy()


def main():
    try:
        ctypes.WinDLL("shcore").SetProcessDpiAwareness(1)    # 文字がぼやけるのを防ぐ
    except (OSError, AttributeError):
        pass
    root = tk.Tk()
    if make_win11 is None:
        root.withdraw()
        messagebox.showerror(TITLE, "tools フォルダが見つかりません。\n\n"
                             "ダウンロードした zip を右クリックし、「すべて展開」をしてから開いてください。")
        return 2
    App(root)
    root.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
