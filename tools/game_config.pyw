#!/usr/bin/env python3
"""
ABYSS BOAT の設定画面。AbyssBoat.INI の [Pad] と [Display] を書き換えます。

ゲームのフォルダ(AbyssBoat.INI がある場所)に置いて、ダブルクリックで開きます。
変更は、次にゲームを起動したときから効きます。
"""
import ctypes
import os
import sys
import tkinter as tk
from tkinter import messagebox, ttk

READY_DEFAULT = 6               # 「武器を構える」の標準。make_win11.py が指定に合わせて書き換える
STICK_KEY, STICK_DEFAULT, STICK_MIN, STICK_MAX = "StickPress", 50, 10, 90
SMOOTH_KEY = "MenuBarSmooth"    # 0=元のまま 1=なめらか
SIZE_KEY = "WindowPixels"       # 窓の中身の幅(画面の実際のドット数)。0=標準
SIZE_MIN, SIZE_MAX = 320, 3840
SIZE_POS, SIZE_FRAME = 40, (20, 43)     # 窓の最初の位置と、枠・タイトルバーの分(拡大率を掛ける前)
BUTTON_MAX = 12
ACTIONS = (("Action", "決定・攻撃", 1), ("Dash", "ダッシュ", 2),
           ("Ready", "武器を構える", READY_DEFAULT),
           ("Cancel", "キャンセル", 3), ("Camp", "キャンプ画面", 4))
BUTTON_NAMES = ("A", "B", "X", "Y", "LB", "RB", "View", "Menu",
                "左スティック押し", "右スティック押し", "ボタン11", "ボタン12")
LABELS = ["%d: %s" % (i + 1, n) for i, n in enumerate(BUTTON_NAMES)]


# --- AbyssBoat.INI の読み書き ---
def section(key):
    return "Display" if key in (SMOOTH_KEY, SIZE_KEY) else "Pad"


def _kernel32():
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.GetPrivateProfileIntW.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_int, ctypes.c_wchar_p]
    k.GetPrivateProfileIntW.restype = ctypes.c_int
    k.WritePrivateProfileStringW.argtypes = [ctypes.c_wchar_p] * 4
    k.WritePrivateProfileStringW.restype = ctypes.c_int
    return k


def defaults():
    values = {key: number for key, _, number in ACTIONS}
    values[STICK_KEY] = STICK_DEFAULT
    values[SMOOTH_KEY] = 0
    values[SIZE_KEY] = 0
    return values


def problem(values):
    """ゲームが受け付けない値なら、その理由を返す。問題がなければ None。"""
    if not STICK_MIN <= values[STICK_KEY] <= STICK_MAX:
        return "スティックの反応位置は %d〜%d にしてください。" % (STICK_MIN, STICK_MAX)
    used = {}
    for key, label, _ in ACTIONS:
        number = values[key]
        if not 1 <= number <= BUTTON_MAX:
            return "「%s」のボタンを選んでください。" % label
        if number in used:
            return "%s が「%s」と「%s」の両方に使われています。" % (
                BUTTON_NAMES[number - 1], used[number], label)
        used[number] = label
    return None


def load(path):
    """(値, 注意)。ゲームと同じく、感度とボタンを別々に、使えない値なら標準に置き換える。"""
    k, base = _kernel32(), defaults()
    values = {key: k.GetPrivateProfileIntW(section(key), key, number, path) for key, number in base.items()}
    values[SMOOTH_KEY] = int(values[SMOOTH_KEY] != 0)
    notes = []
    if values[SIZE_KEY] != 0 and not SIZE_MIN <= values[SIZE_KEY] <= SIZE_MAX:
        values[SIZE_KEY] = 0
        notes.append("窓の大きさ")
    if not STICK_MIN <= values[STICK_KEY] <= STICK_MAX:
        values[STICK_KEY] = STICK_DEFAULT
        notes.append("感度")
    if problem(values):
        values.update({key: number for key, _, number in ACTIONS})
        notes.append("ボタン")
    return values, notes


def save(path, values):
    reason = problem(values)
    if reason:
        raise ValueError(reason)
    k = _kernel32()
    for key, number in values.items():
        if not k.WritePrivateProfileStringW(section(key), key, str(number), path):
            raise ctypes.WinError(ctypes.get_last_error())
    if load(path) != (values, []):
        raise OSError("書き込んだ内容を確かめられませんでした。")


# --- 窓の大きさの選択肢 ---
def main_screen():
    """(拡大率, 作業領域の幅, 高さ, 画面の高さ)。ゲームの窓は、いつもメインの画面に出る。"""
    user32, gdi32 = ctypes.WinDLL("user32"), ctypes.WinDLL("gdi32")
    user32.GetDC.restype = ctypes.c_void_p
    gdi32.GetDeviceCaps.argtypes = [ctypes.c_void_p, ctypes.c_int]
    user32.ReleaseDC.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    dc = user32.GetDC(None)
    scale = gdi32.GetDeviceCaps(dc, 88) / 96            # LOGPIXELSX
    user32.ReleaseDC(None, dc)
    area = (ctypes.c_long * 4)()
    user32.SystemParametersInfoW(0x30, 0, area, 0)      # SPI_GETWORKAREA
    return scale, area[2] - area[0], area[3] - area[1], user32.GetSystemMetrics(1)


def standard_width(scale, screen):
    """標準の窓の幅。ゲームと同じ計算。"""
    dpi = round(scale * 96)
    width = dpi * 40 // 3
    while width * 3 // 4 > screen - dpi * 5 // 4 and width > 640:
        width -= 320
    return width // 4 * 4


def size_choices(scale, width, height, screen, current=0):
    """[(設定の値, 表示)]。元の 640x480 の何倍かで、画面に収まるものだけを並べる。"""
    shown = lambda w: "%d×%d" % (w, w * 3 // 4)
    choices = [(0, "標準(%s)" % shown(standard_width(scale, screen)))]
    for half in range(2, 25):                           # 1 倍から 0.5 倍きざみ
        w = 320 * half
        h = w * 3 // 4
        if SIZE_MIN <= w <= SIZE_MAX and w + SIZE_POS + SIZE_FRAME[0] * scale <= width and \
                h + SIZE_POS + SIZE_FRAME[1] * scale <= height:
            choices.append((w, "%g倍(%s)" % (half / 2, shown(w))))
    if current not in [value for value, _ in choices]:
        choices.append((current, "今の設定(%s)" % shown(current // 4 * 4)))
    return choices


# --- パッドの状態(Windows の標準機能。表示にだけ使う) ---
class JoyInfoEx(ctypes.Structure):
    _fields_ = [(n, ctypes.c_uint32) for n in (
        "size", "flags", "x", "y", "z", "r", "u", "v", "buttons", "number", "pov", "r1", "r2")]


class Pad:
    def __init__(self):
        self.dll = ctypes.WinDLL("winmm")
        self.index, self.wait = None, 0

    def read(self):
        """(x, y, 押しているボタンの番号)。x と y は -100〜100。つながっていなければ None。"""
        info = JoyInfoEx()
        info.size, info.flags = ctypes.sizeof(info), 0xFF
        if self.index is None:
            if self.wait > 0:               # 探すのは重いことがあるので、間を空ける
                self.wait -= 1
                return None
            self.wait = 60
            for i in range(self.dll.joyGetNumDevs()):
                if self.dll.joyGetPosEx(i, ctypes.byref(info)) == 0:
                    self.index = i
                    break
            else:
                return None
        if self.dll.joyGetPosEx(self.index, ctypes.byref(info)) != 0:
            self.index = None
            return None
        axis = lambda v: max(-100.0, min(100.0, (v - 32767.5) / 327.675))
        return axis(info.x), axis(info.y), [i + 1 for i in range(32) if info.buttons >> i & 1]


# --- 画面 ---
class App:
    SIZE, MARGIN = 190, 15

    def __init__(self, root, path):
        self.root, self.path, self.pad, self.held = root, path, Pad(), [0, 0]
        root.title("ABYSS BOAT 設定")
        root.resizable(False, False)
        frame = ttk.Frame(root, padding=14)
        frame.grid()

        left = ttk.LabelFrame(frame, text="スティックの感度", padding=10)
        left.grid(row=0, column=0, sticky="ns")
        self.canvas = tk.Canvas(left, width=self.SIZE, height=self.SIZE, bg="white",
                                highlightthickness=1, highlightbackground="#999")
        self.canvas.grid(row=0, column=0, columnspan=2)
        self.move = ttk.Label(left, text="", anchor="center")
        self.move.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(6, 4))
        self.stick = tk.IntVar()
        self.scale = tk.Scale(left, from_=STICK_MIN, to=STICK_MAX, orient="horizontal", variable=self.stick,
                              length=self.SIZE, showvalue=False, command=lambda _: self.changed())
        self.scale.grid(row=2, column=0, columnspan=2)
        ttk.Label(left, text="← 軽く倒して反応").grid(row=3, column=0, sticky="w")
        ttk.Label(left, text="深く →").grid(row=3, column=1, sticky="e")
        self.percent = ttk.Label(left, anchor="center")
        self.percent.grid(row=4, column=0, columnspan=2, sticky="ew", pady=(4, 0))

        right = ttk.LabelFrame(frame, text="ボタン", padding=10)
        right.grid(row=0, column=1, sticky="ns", padx=(12, 0))
        self.boxes = {}
        for i, (key, label, _) in enumerate(ACTIONS):
            ttk.Label(right, text=label).grid(row=i, column=0, sticky="w", pady=5)
            box = ttk.Combobox(right, values=LABELS, state="readonly", width=20)
            box.grid(row=i, column=1, padx=(12, 0))
            box.bind("<<ComboboxSelected>>", lambda _: self.changed())
            box.bind("<MouseWheel>", lambda _: "break")      # うっかり回して変わるのを防ぐ
            self.boxes[key] = box
        self.pressed = ttk.Label(right, text="")
        self.pressed.grid(row=8, column=0, columnspan=2, sticky="w", pady=(14, 0))
        ttk.Label(right, text="LT・RT・十字キーは割り当てられません。", foreground="#666").grid(
            row=9, column=0, columnspan=2, sticky="w", pady=(4, 0))

        screen = ttk.LabelFrame(frame, text="画面", padding=10)
        screen.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(12, 0))
        ttk.Label(screen, text="メニューバー右側の線").grid(row=0, column=0, padx=(0, 16))
        self.smooth = tk.IntVar()
        for value, label in ((0, "元のまま"), (1, "なめらか")):
            ttk.Radiobutton(screen, text=label, value=value, variable=self.smooth,
                            command=self.changed).grid(row=0, column=value + 1, padx=(0, 16))

        ttk.Label(screen, text="窓の大きさ").grid(row=1, column=0, sticky="w", pady=(10, 0))
        self.size = ttk.Combobox(screen, state="readonly", width=24)
        self.size.grid(row=1, column=1, columnspan=2, sticky="w", pady=(10, 0))
        self.size.bind("<<ComboboxSelected>>", lambda _: self.changed())
        self.size.bind("<MouseWheel>", lambda _: "break")

        self.status = ttk.Label(frame, text="", wraplength=500)
        self.status.grid(row=2, column=0, columnspan=2, sticky="w", pady=(12, 8))
        bar = ttk.Frame(frame)
        bar.grid(row=3, column=0, columnspan=2, sticky="ew")
        bar.columnconfigure(1, weight=1)
        ttk.Button(bar, text="標準に戻す", command=lambda: self.show(defaults())).grid(row=0, column=0)
        self.save_button = ttk.Button(bar, text="保存", command=self.save)
        self.save_button.grid(row=0, column=2, padx=6)
        ttk.Button(bar, text="閉じる", command=self.close).grid(row=0, column=3)
        root.protocol("WM_DELETE_WINDOW", self.close)

        self.saved, notes = load(path)
        self.sizes = size_choices(*main_screen(), self.saved[SIZE_KEY])
        self.size.config(values=[label for _, label in self.sizes])
        self.show(self.saved)
        if notes:
            self.say("%sの設定に使えない値があり、ゲームでは標準として扱われています。"
                     "保存すると直ります。" % "と".join(notes), "#b00")
            self.saved = None
        self.tick()

    def values(self):
        v = {key: box.current() + 1 for key, box in self.boxes.items()}
        v[STICK_KEY] = self.stick.get()
        v[SMOOTH_KEY] = self.smooth.get()
        v[SIZE_KEY] = self.sizes[self.size.current()][0]
        return v

    def show(self, values):
        for key, box in self.boxes.items():
            box.current(values[key] - 1)
        self.stick.set(values[STICK_KEY])
        self.smooth.set(values[SMOOTH_KEY])
        self.size.current([value for value, _ in self.sizes].index(values[SIZE_KEY]))
        self.changed()

    def say(self, text, color="#333"):
        self.status.config(text=text, foreground=color)

    def changed(self):
        self.percent.config(text="%d%% 倒すと反応(標準は %d%%)" % (self.stick.get(), STICK_DEFAULT))
        reason = problem(self.values())
        self.save_button.config(state="disabled" if reason else "normal")
        if reason:
            self.say(reason + " 保存するには別のボタンにしてください。", "#b00")
        elif self.values() != self.saved:
            self.say("まだ保存していません。")
        else:
            self.say("保存されている設定です。")

    def save(self):
        values = self.values()
        try:
            save(self.path, values)
        except (OSError, ValueError) as e:
            messagebox.showerror("保存できませんでした", str(e), parent=self.root)
            return False
        self.saved = values
        self.say("保存しました。次にゲームを起動したときから効きます。", "#070")
        return True

    def close(self):
        if self.values() != self.saved and not problem(self.values()):
            answer = messagebox.askyesnocancel("ABYSS BOAT 設定", "変更を保存しますか？", parent=self.root)
            if answer is None or (answer and not self.save()):
                return
        self.root.destroy()

    def direction(self, x, y):
        """ゲームと同じ規則(押す位置と、その 8 割で離す位置)で、軸の状態を求める。"""
        press = self.stick.get()
        for i, v in enumerate((x, y)):
            old = self.held[i]
            keep = old and v * old > press * 0.8
            self.held[i] = old if keep else (1 if v > press else -1 if v < -press else 0)
        turn, go = self.held
        words = [w for w in ({-1: "前進", 1: "後退"}.get(go), {-1: "左", 1: "右"}.get(turn)) if w]
        if go == 1:
            words = words[:1]               # 後退中の左右は、ゲームでは無視される
        return " + ".join(words) if words else "反応なし"

    def tick(self):
        state = self.pad.read()
        c, s, m = self.canvas, self.SIZE, self.MARGIN
        mid, r = s / 2 + 1, s / 2 - m
        p = self.stick.get() / 100 * r
        c.delete("all")
        c.create_rectangle(mid - p, mid - p, mid + p, mid + p, fill="#e4e4e4", outline="")
        for v in (mid - p, mid + p):
            c.create_line(v, m, v, s - m, fill="#7aa7d8", dash=(3, 3))
            c.create_line(m, v, s - m, v, fill="#7aa7d8", dash=(3, 3))
        c.create_rectangle(m, m, s - m + 2, s - m + 2, outline="#999")
        if state:
            x, y, buttons = state
            word = self.direction(x, y)
            px, py = mid + x / 100 * r, mid + y / 100 * r
            c.create_oval(px - 6, py - 6, px + 6, py + 6, outline="",
                          fill="#c0392b" if word == "反応なし" else "#1e8449")
            self.move.config(text="今の動き: " + word)
            names = [BUTTON_NAMES[b - 1] if b <= BUTTON_MAX else str(b) for b in buttons]
            self.pressed.config(text="押しているボタン: " + (", ".join(names) or "なし"))
        else:
            self.held = [0, 0]
            self.move.config(text="パッドが見つかりません")
            self.pressed.config(text="")
        self.root.after(30, self.tick)


def main():
    try:
        ctypes.WinDLL("shcore").SetProcessDpiAwareness(1)    # 文字がぼやけるのを防ぐ
    except (OSError, AttributeError):
        pass
    root = tk.Tk()
    path = os.path.join(os.path.dirname(os.path.abspath(sys.argv[0])), "AbyssBoat.INI")
    if not os.path.isfile(path):
        root.withdraw()
        messagebox.showerror("ABYSS BOAT 設定",
                             "AbyssBoat.INI が見つかりません。\nこのファイルを、ゲームのフォルダに置いてください。")
        return 2
    App(root, path)
    root.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
