#!/usr/bin/env python3
"""
AbyssBoat.exe から Windows 11 対応版の exe を作ります。元の exe は変更しません。

  python patch_exe.py AbyssBoat.exe 出力.exe --mode window
  python patch_exe.py AbyssBoat.exe 出力.exe --mode fullscreen --display 2

変更点の意味は docs/TECHNICAL.md を参照してください。
"""
import argparse
import hashlib
import os
import struct
import sys

# 動作を確認した AbyssBoat.exe (430,080 バイト、2001-12-03 ビルド)
KNOWN_SHA256 = "79797915ec025000ab5f11c4a3f10d4ed568cb7bfe0d5ef9afbcb4c407e43dce"
BASE = 0x400000                 # この exe の .text/.rdata は ファイル位置 = VA - BASE
WINDOW_SIZE = (1286, 989)       # 枠を含む大きさ(拡大率を掛ける前)

# d3d8.dll への「アダプタ番号 0」の指定。push 0 (6A 00) と push edi (57)
ADAPTER_PUSH0 = (0x433B53, 0x433B97, 0x433BC8, 0x433BEB, 0x433C14, 0x433C41,
                 0x433C65, 0x433C99, 0x433CBF, 0x433D3C)
ADAPTER_EDI = (0x433E1F, 0x433E51, 0x433EA7)


# --- ウィンドウ版のマウス座標の換算 ---
# ゲームは窓の中身が 640x480 である前提で座標を使う。窓を広げた分を換算するため、
# 次の3つの API の呼び出しを、.text の末尾の空き領域に置いた処理へ向ける。
IAT_SCREEN_TO_CLIENT = 0x4581D8
IAT_CLIENT_TO_SCREEN = 0x4581CC
IAT_CLIP_CURSOR = 0x458240
IAT_GET_CLIENT_RECT = 0x45823C
HWND_VAR = 0x951918             # ゲームが窓のハンドルを置く場所
CAVE = 0x457500                 # .text の末尾。0x458000 まで未使用


def _d(value):
    return struct.pack("<I", value)


def _call(iat):
    return b"\xFF\x15" + _d(iat)


def mouse_code():
    """(コード全体, {元の IAT: 差し替え先のポインタの VA}) を返す。"""
    enter = bytes.fromhex("53" "56" "83EC10"        # push ebx; push esi; sub esp,16
                          "8B5C241C" "8B742420")    # ebx=hwnd; esi=POINT*
    leave = bytes.fromhex("83C410" "5E" "5B" "C20800")
    get_rect = bytes.fromhex("54" "53") + _call(IAT_GET_CLIENT_RECT)
    api = bytes.fromhex("56" "53")                  # push esi; push ebx

    def shrink(rect_off, pt_off, base):             # v = v * base / 窓の大きさ
        body = (b"\x8B\x46" + bytes([pt_off]) + b"\x69\xC0" + _d(base) +
                bytes.fromhex("99" "F7F9") + b"\x89\x46" + bytes([pt_off]))
        return (b"\x8B\x4C\x24" + bytes([rect_off]) + b"\x85\xC9\x7E" +
                bytes([len(body)]) + body)

    def grow(rect_off, pt_off, base):               # v = v * 窓の大きさ / base (切り上げ)
        body = (b"\x8B\x46" + bytes([pt_off]) + bytes.fromhex("0FAFC1" "05") + _d(base - 1) + b"\x99" +
                b"\xB9" + _d(base) + b"\xF7\xF9" + b"\x89\x46" + bytes([pt_off]))
        return (b"\x8B\x4C\x24" + bytes([rect_off]) + b"\x85\xC9\x7E" +
                bytes([len(body)]) + body)

    s2c = (enter + api + _call(IAT_SCREEN_TO_CLIENT) + get_rect +
           shrink(8, 0, 640) + shrink(12, 4, 480) + b"\xB8" + _d(1) + leave)
    c2s = (enter + get_rect + grow(8, 0, 640) + grow(12, 4, 480) +
           api + _call(IAT_CLIENT_TO_SCREEN) + leave)

    def widen(rect_off, lo, hi, base):              # hi = lo + (hi - lo) * 窓の大きさ / base
        body = (b"\x8B\x46" + bytes([hi]) + b"\x2B\x46" + bytes([lo]) +
                bytes.fromhex("0FAFC1" "99") + b"\xB9" + _d(base) + b"\xF7\xF9" +
                b"\x03\x46" + bytes([lo]) + b"\x89\x46" + bytes([hi]))
        return (b"\x8B\x4C\x24" + bytes([rect_off]) + b"\x85\xC9\x7E" +
                bytes([len(body)]) + body)

    scale = (bytes.fromhex("54") + b"\xFF\x35" + _d(HWND_VAR) + _call(IAT_GET_CLIENT_RECT) +
             widen(8, 0, 8, 640) + widen(12, 4, 12, 480))
    clip = (bytes.fromhex("56" "83EC10" "8B742418" "85F6") + b"\x74" + bytes([len(scale)]) +
            scale + b"\x56" + _call(IAT_CLIP_CURSOR) + bytes.fromhex("83C410" "5E" "C20400"))

    code = b"\0" * 12                               # 先頭の3語が差し替え先のポインタ
    slots, heads = {}, []
    for n, (iat, body) in enumerate(((IAT_SCREEN_TO_CLIENT, s2c),
                                     (IAT_CLIENT_TO_SCREEN, c2s), (IAT_CLIP_CURSOR, clip))):
        code += b"\xCC" * (-len(code) % 16)
        slots[iat] = CAVE + 4 * n
        heads.append(CAVE + len(code))
        code += body
    return struct.pack("<3I", *heads) + code[12:], slots


def patch_mouse(out):
    code, slots = mouse_code()
    cave = CAVE - BASE
    if any(out[cave:cave + len(code)]):
        raise ValueError("換算処理を置く領域が空いていません。")
    for iat, want in ((IAT_SCREEN_TO_CLIENT, 16), (IAT_CLIENT_TO_SCREEN, 38), (IAT_CLIP_CURSOR, 7)):
        hits, pos = [], out.find(_d(iat))
        while pos >= 0:
            if out[pos - 2:pos] not in (b"\xFF\x15", b"\x8B\x1D", b"\x8B\x2D", b"\x8B\x3D"):
                raise ValueError("0x%06X の命令が想定と違います。" % (pos - 2 + BASE))
            hits.append(pos)
            pos = out.find(_d(iat), pos + 4)
        if len(hits) != want:
            raise ValueError("API 0x%06X の呼び出しの数が想定と違います。" % iat)
        for pos in hits:
            out[pos:pos + 4] = _d(slots[iat])
    out[cave:cave + len(code)] = code
    grow_text(out)


# --- 狙って撃つ場面: 照準を画面の中に収める ---
# 元の処理は照準の位置を確かめずに描くため、マウスやスティックで画面の外へ出ると、
# 照準が消え、下へ大きく出ると画面のメモリの外へ書いて落ちる。
# さらに、右端で止める処理が、横ではなく縦の位置に 640 を書いている(元の不具合)。
AIM_CAVE = 0x457B00
AIM_RIGHT = 0x41BF86            # 右端で止める処理
AIM_HOOK = 0x41BF90             # 位置が変わったかを調べ、変わっていればカーソルを動かす処理
AIM_MOVED, AIM_SAME = 0x41BF9C, 0x41BFCB
AIM_MIN, AIM_MAX_X, AIM_MAX_Y = 18, 640 - 19, 480 - 19    # 照準の絵は 37x37、中心から 18


def aim_code():
    """edi=照準の POINT、ecx と edx=動かす前の位置。"""
    code = bytes.fromhex("8B07" "33C1" "335704" "0BC2")     # eax = 動いていれば 0 以外
    for off, high in ((0, AIM_MAX_X), (4, AIM_MAX_Y)):
        code += (b"\x8B\x4F" + bytes([off]) +               # mov ecx, [edi+off]
                 b"\x83\xF9" + bytes([AIM_MIN]) + b"\x7D\x05" + b"\xB9" + _d(AIM_MIN) +
                 b"\x81\xF9" + _d(high) + b"\x7E\x05" + b"\xB9" + _d(high) +
                 b"\x89\x4F" + bytes([off]))
    code += bytes.fromhex("85C0" "0F85")
    code += struct.pack("<i", AIM_MOVED - (AIM_CAVE + len(code) + 4))
    return code + b"\xE9" + struct.pack("<i", AIM_SAME - (AIM_CAVE + len(code) + 5))


def patch_aim(out):
    code = aim_code()
    cave, right, hook = AIM_CAVE - BASE, AIM_RIGHT - BASE, AIM_HOOK - BASE
    if any(out[cave:cave + len(code)]):
        raise ValueError("照準の処理を置く領域が空いていません。")
    if out[right:right + 10] != bytes.fromhex("C786C000000080020000") or \
            out[hook:hook + 12] != bytes.fromhex("390F75083996C0000000742F"):
        raise ValueError("照準を動かす処理が想定と違います。")
    out[right:right + 10] = bytes.fromhex("C70780020000" "90909090")
    out[hook:hook + 12] = b"\xE9" + struct.pack("<i", AIM_CAVE - (AIM_HOOK + 5)) + b"\x90" * 7
    out[cave:cave + len(code)] = code
    grow_text(out)


def grow_text(out):
    """.text の VirtualSize を、末尾に置いた処理を含む大きさに広げる(何度呼んでもよい)。"""
    pe, = struct.unpack_from("<I", out, 0x3C)
    sect = pe + 24 + struct.unpack_from("<H", out, pe + 20)[0]
    if out[sect:sect + 8] != b".text\0\0\0" or \
            struct.unpack_from("<I", out, sect + 8)[0] not in (0x564F8, 0x57000):
        raise ValueError(".text セクションが想定と違います。")
    struct.pack_into("<I", out, sect + 8, 0x57000)


# --- スティックの判定とボタンの割り当てを AbyssBoat.INI の [Pad] から読む ---
# 元の処理は軸の値(-1000〜1000)が 900 を超えたときだけ「押した」とみなすため、
# 斜めに倒すと縦も横も届かず、入力が消える。軸の処理 2 つを次のものに差し替える。
#   ・StickPress(%)を超えたら押した、その 8 割以下に戻ったら離した(境目でのばたつきを防ぐ)
#   ・「押した瞬間」の印は、離した状態から押したときだけ付ける(キーボードと同じ)
PAD_CAVE = 0x457700
INI_HOOK = 0x4329CA             # 設定ファイルを読む関数の出口。[esp+4] がファイルのパス
IAT_GET_PROFILE_INT = 0x4580D4
STICK_TABLE = 0x434AE4          # 入力の種類ごとの飛び先の表。先頭の2つが横軸と縦軸
STICK_DONE = 0x434A5C           # ecx を入力の状態として保存し、次の入力へ進む既存の処理
PAD_VARS = 0x954F00             # .data の末尾の未使用領域。押す・離す・それぞれの負の値
STICK_DEFAULT = 50              # 有効なのは 10〜90
BUTTON_BASE = 0x09004400        # これにボタン番号(1〜)を足すと、そのボタンを指す
BUTTON_MAX = 12
READY_NUMBER = {"menu": 8, "rb": 6}

# --- メニューバーの線をなめらかにする([Display] の MenuBarSmooth) ---
# メニューバーの絵 (MENUWND.LGF、640x20、15bit 色) の右側には、灰色から黒へ 20 段で変わる線がある。
# 絵を読み込んだ直後に、4x4 の網点で段を目立たなくした線を上書きする。データのファイルは変えない。
MENU_CALL = 0x42FBAD            # 絵を読み込む関数の呼び出し
LOAD_FILE = 0x434B60            # (種類, 名前, 受け取るポインタ)。失敗なら 0
MENU_NAME = 0x45FFE8            # "MENUWND.LGF" の文字列
MENU_FLAG = 0x954F10
MENU_ROWS, MENU_ROW, MENU_WIDTH = 4, 14, 640
# 元の線の (段の始まりの x, 明るさ 0〜31)。この間をなめらかに結ぶ
MENU_STEPS = ((198, 23), (210, 22), (220, 21), (228, 20), (237, 19), (245, 18), (253, 17),
              (262, 16), (271, 15), (278, 14), (288, 13), (298, 12), (307, 11), (319, 10),
              (332, 9), (348, 8), (363, 7), (382, 6), (407, 5))
DITHER = (0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5)


def menu_levels():
    """線の左端から右端の一定の部分の手前まで、明るさ x 8 の表。"""
    first, last = MENU_STEPS[0][0], MENU_STEPS[-1][0]
    points = [(first, 24)]                          # 24 はバーの地の明るさ
    for (x, level), (following, _) in zip(MENU_STEPS, MENU_STEPS[1:]):
        points.append(((x + following - 1) / 2, level))
    points.append((last, MENU_STEPS[-1][1]))
    table = []
    for x in range(first, last):
        for (x0, v0), (x1, v1) in zip(points, points[1:]):
            if x0 <= x <= x1:
                table.append(int((v0 + (v1 - v0) * (x - x0) / (x1 - x0)) * 8 + 0.5))
                break
    return bytes(table)


def menu_code(base):
    """(コード全体, 差し替え先の VA)。base はコードを置く VA。"""
    levels = menu_levels()
    data = bytes(DITHER) + levels
    data += b"\xCC" * (-len(data) % 16)
    entry = base + len(data)
    start = 12 + (MENU_ROW * MENU_WIDTH + MENU_STEPS[0][0]) * 2
    pixel = (b"\x0F\xB6\x81" + _d(base + 16) +             # movzx eax, 明るさ[ecx]
             bytes.fromhex("03C0" "8BD9" "83E303") +        # eax*=2; ebx = ecx & 3
             b"\x0F\xB6\x9C\x13" + _d(base) +               # movzx ebx, 網点[ebx+edx]
             bytes.fromhex("03C3" "C1E804" "69C021040000" "6689044F" "41") +  # 灰色にして書く
             b"\x81\xF9" + _d(len(levels)))
    pixel += b"\x72" + struct.pack("b", -(len(pixel) + 2))  # jb 次の画素
    row = b"\x33\xC9" + pixel + b"\x81\xC7" + _d(MENU_WIDTH * 2) + bytes.fromhex("83C204" "83FA") + \
        bytes([MENU_ROWS * 4])
    row += b"\x72" + struct.pack("b", -(len(row) + 2))      # jb 次の行
    draw = b"\x8D\xBE" + _d(start) + b"\x33\xD2" + row      # lea edi,[esi+始点]; xor edx,edx
    size = b"\x81\x7E\x04" + struct.pack("<HH", MENU_WIDTH, 20)   # cmp [esi+4], 640x20
    work = b"\x60" + bytes.fromhex("8B44242C" "8B30") + size + b"\x75" + bytes([len(draw)]) + draw + b"\x61"
    code = bytes.fromhex("FF74240C") * 3                    # 引数 3 つをそのまま渡す
    code += b"\xE8" + struct.pack("<i", LOAD_FILE - (entry + len(code) + 5)) + bytes.fromhex("83C40C")
    tests = ((b"\x85\xC0", b"\x74"),                       # 失敗なら何もしない
             (b"\x81\x7C\x24\x08" + _d(MENU_NAME), b"\x75"),   # 別の絵
             (b"\x83\x3D" + _d(MENU_FLAG) + b"\0", b"\x74"))     # 設定が「元のまま」
    rest = len(work)
    parts = []
    for test, jump in reversed(tests):
        if rest > 127:
            raise ValueError("飛び先が遠すぎます。")
        parts.insert(0, test + jump + bytes([rest]))
        rest += len(parts[0])
    return data + code + b"".join(parts) + work + b"\xC3", entry


# --- 窓の大きさ([Display] の WindowPixels。ウィンドウ版だけ) ---
# 設定は窓を作った直後、Direct3D の準備の前に読まれる。そこで窓の中身を指定の幅と 4:3 の高さにする。
# 大きさが変わる様子が見えないよう、窓は隠して作り、大きさを決めてから表示する。
SIZE_CAVE = 0x457B80
SIZE_MIN, SIZE_MAX = 320, 3840  # 画面の実際のドット数。この範囲の外なら、標準の大きさ
IAT_GET_DC, IAT_RELEASE_DC = 0x458248, 0x45824C
IAT_GET_DEVICE_CAPS, IAT_GET_SYSTEM_METRICS = 0x458024, 0x458238
IAT_GET_MODULE, IAT_GET_PROC = 0x458180, 0x458098
IAT_GET_WINDOW_RECT = 0x458258
IAT_SET_WINDOW_POS = 0x45821C
IAT_SHOW_WINDOW = 0x458270
IAT_SET_FOREGROUND = 0x45826C
WINDOW_STYLE = 0x430CAB         # 窓を作るときのスタイルを積む命令
STYLE_FRAME, STYLE_VISIBLE = 0x82C80000, 0x10000000


def size_code():
    """(コード全体, 入口の VA)。esi=設定ファイルのパス。ebx と edi は壊す。"""
    data = b"WindowPixels\0" + b"Display\0"
    data += b"\xCC" * (-len(data) % 16)
    hwnd = b"\xFF\x35" + _d(HWND_VAR)                      # push [窓]
    # 標準の幅 = 1280 x 拡大率。高さが画面に収まるまで 320 ずつ縮める(640 まで)
    auto = (bytes.fromhex("6A00") + _call(IAT_GET_DC) + bytes.fromhex("8BF8" "6A58" "57") +
            _call(IAT_GET_DEVICE_CAPS) + bytes.fromhex("8BD8" "57" "6A00") + _call(IAT_RELEASE_DC) +
            bytes.fromhex("6A01") + _call(IAT_GET_SYSTEM_METRICS) +
            bytes.fromhex("8D0C9B" "C1E902" "2BC1" "8BF8"    # edi = 画面の高さ - 120 x 拡大率
                          "6BC328" "99" "B903000000" "F7F9"  # eax = 1280 x 拡大率
                          "8D0C40" "C1E902" "3BCF" "7E0E" "3D80020000" "7E07" "2D40010000" "EBE8"))
    work = (bytes.fromhex("83E0FC" "8BD8" "8D3C40" "C1EF02") +  # ebx=幅(4 の倍数); edi=幅*3/4
            bytes.fromhex("83EC20" "8BC4" "50") + hwnd + _call(IAT_GET_WINDOW_RECT) +
            bytes.fromhex("8D442410" "50") + hwnd + _call(IAT_GET_CLIENT_RECT) +
            # 外側の大きさ = 中身 + 枠 (今の外側 - 今の中身)
            bytes.fromhex("8B442408" "2B0424" "2B442418" "03C3"
                          "8B4C240C" "2B4C2404" "2B4C241C" "03CF") +
            bytes.fromhex("6A16" "51" "50" "6A00" "6A00" "6A00") + hwnd +  # 位置と前後関係はそのまま
            _call(IAT_SET_WINDOW_POS) + bytes.fromhex("83C420"))
    code = (b"\x56" + b"\x6A\x00" + b"\x68" + _d(SIZE_CAVE) + b"\x68" + _d(SIZE_CAVE + 13) +
            _call(IAT_GET_PROFILE_INT) + b"\x8D\x88" + struct.pack("<i", -SIZE_MIN) +
            b"\x81\xF9" + _d(SIZE_MAX - SIZE_MIN) + b"\x76" + bytes([len(auto)]) + auto + work +
            b"\x6A\x05" + hwnd + _call(IAT_SHOW_WINDOW) +       # SW_SHOW
            hwnd + _call(IAT_SET_FOREGROUND) + b"\xC3")
    return data + code, SIZE_CAVE + len(data)


# --- 高 DPI 対応を宣言する(ウィンドウ版だけ) ---
# 宣言しないと、dgVoodoo2 が広げた絵を Windows がもう一度伸ばし、細かい文字がつぶれる。
# 窓を1つも作らないうちに SetProcessDPIAware を呼ぶ。この API がなければ何もしない。
DPI_CAVE = 0x457D00
DPI_CALL, REGISTER = 0x4309D9, 0x430BF0     # WinMain の最初の呼び出し(窓クラスの登録)


def dpi_code():
    """(コード全体, 入口の VA)"""
    data = b"user32.dll\0" + b"SetProcessDPIAware\0"
    data += b"\xCC" * (-len(data) % 16)
    code = (b"\x68" + _d(DPI_CAVE) + _call(IAT_GET_MODULE) + bytes.fromhex("85C0" "7414") +
            b"\x68" + _d(DPI_CAVE + 11) + b"\x50" + _call(IAT_GET_PROC) +
            bytes.fromhex("85C0" "7402" "FFD0"))
    at = DPI_CAVE + len(data)
    return data + code + b"\xE9" + struct.pack("<i", REGISTER - (at + len(code) + 5)), at


def pad_buttons(ready):
    """(キーの名前, 既定のボタン番号, 割り当て表の項目の VA)"""
    row = 0x46008C                                  # 割り当て表の 0 番の「操作の種類」
    return (("Action", 1, row + 40 * 2), ("Dash", 2, row + 40 * 3),
            ("Ready", READY_NUMBER[ready], row + 40 * 4),
            ("Cancel", 3, row + 40 * 5), ("Camp", 4, row + 40 * 6))


def pad_code(ready, resize=None):
    """(コード全体, [横軸の処理, 縦軸の処理], 設定を読む処理) を返す。

    resize は、窓の大きさを変える処理の VA(ウィンドウ版だけ)。
    """
    press, release, neg_press, neg_release = (PAD_VARS + 4 * i for i in range(4))

    def side(held, edge, on, off, jump):
        # held は状態の ah 側のビット。eax=変更前の状態、ecx=新しい状態、edx=軸の値
        cmp_ = lambda var: b"\x3B\x15" + _d(var)
        mark = (b"\x81\xC9" + _d(held << 8) +               # or ecx, held
                b"\xF6\xC4" + bytes([held]) + b"\x75\x03" +  # test ah, held; jne +3
                b"\x83\xC9" + bytes([edge]))                # or ecx, edge
        return (b"\xF6\xC4" + bytes([held]) + b"\x74\x08" +  # test ah, held; je 押す側の判定
                cmp_(off) + b"\xEB\x06" + cmp_(on) + jump + bytes([len(mark)]) + mark)

    code, heads = b"", []
    for plus, minus in (((0x04, 1), (0x10, 4)),              # 右、左
                        ((0x20, 8), (0x08, 2))):             # 後ろ、前
        code += b"\xCC" * (-len(code) % 16)
        heads.append(PAD_CAVE + len(code))
        code += b"\x8B\xC1" + b"\x80\xE5" + bytes([0xFF & ~(plus[0] | minus[0])])
        code += side(*plus, press, release, b"\x7E")         # jle
        code += side(*minus, neg_press, neg_release, b"\x7D")  # jge
        code += b"\xE9" + struct.pack("<i", STICK_DONE - (PAD_CAVE + len(code) + 5))

    # 文字列と表
    def text(value):
        nonlocal code
        va = PAD_CAVE + len(code)
        code += value.encode("ascii") + b"\0"
        return va
    code += b"\xCC" * (-len(code) % 16)
    section, stick_key = text("Pad"), text("StickPress")
    display, smooth_key = text("Display"), text("MenuBarSmooth")
    rows = [(text(name), default, va) for name, default, va in pad_buttons(ready)]
    code += b"\0" * (-len(code) % 16)
    table = PAD_CAVE + len(code)
    code += b"".join(struct.pack("<3I", *r) for r in rows)
    table_end = PAD_CAVE + len(code)
    code += b"\xCC" * (-len(code) % 16)
    loader = PAD_CAVE + len(code)

    read = b"\x68" + _d(section) + _call(IAT_GET_PROFILE_INT)
    head = (bytes.fromhex("53" "55" "57" "8D742410") +       # push ebx,ebp,edi; esi=パス
            b"\x56" + b"\x6A" + bytes([STICK_DEFAULT]) + b"\x68" + _d(stick_key) + read +
            bytes.fromhex("8D48F6" "83F950" "7605" "B8") + _d(STICK_DEFAULT) +  # 10〜90 以外は既定
            bytes.fromhex("8D0CC500000000" "6BC00A") +       # ecx=eax*8; eax=eax*10
            b"\xA3" + _d(press) + b"\x89\x0D" + _d(release) +
            bytes.fromhex("F7D8" "F7D9") +                   # neg eax; neg ecx
            b"\xA3" + _d(neg_press) + b"\x89\x0D" + _d(neg_release) +
            b"\x56" + b"\x6A\x00" + b"\x68" + _d(smooth_key) + b"\x68" + _d(display) +
            _call(IAT_GET_PROFILE_INT) + b"\xA3" + _d(MENU_FLAG))
    if resize:
        head += b"\xE8" + struct.pack("<i", resize - (loader + len(head) + 5))
    head += bytes.fromhex("33ED") + b"\xBF" + _d(table)     # ebp=使ったボタン; edi=表
    store = (b"\x05" + _d(BUTTON_BASE) + bytes.fromhex("8B4F08" "8901" "83C70C") +
             b"\x81\xFF" + _d(table_end))                   # 割り当て表へ書き、次の行へ
    default = b"\xBF" + _d(table) + b"\x8B\x47\x04" + store
    default += b"\x72" + struct.pack("b", 5 - (len(default) + 2))
    ask = b"\x56" + bytes.fromhex("FF7704" "FF37") + read + bytes.fromhex("8D48FF" "83F9") + bytes([BUTTON_MAX - 1])
    dup = bytes.fromhex("0FABC5")                            # bts ebp, eax (使用済みなら CF)
    tail_len = 2 + len(dup) + 2 + len(store) + 2 + 2         # ja, bts, jc, store, jb, jmp
    loop = ask + b"\x77" + bytes([tail_len - 2]) + dup + b"\x72" + bytes([len(store) + 4]) + store
    loop += b"\x72" + struct.pack("b", -(len(loop) + 2)) + b"\xEB" + bytes([len(default)])
    leave = bytes.fromhex("5F5D5B" "5E" "81C404010000" "C3")
    code += head + loop + default + leave
    return code, heads, loader


def patch_settings(out, ready, mode="window"):
    resize = None
    if mode == "window":
        sizer, resize = size_code()
        at = SIZE_CAVE - BASE
        if any(out[at:at + len(sizer)]):
            raise ValueError("窓の大きさの処理を置く領域が空いていません。")
        out[at:at + len(sizer)] = sizer
        dpi, entry = dpi_code()
        at, call = DPI_CAVE - BASE, DPI_CALL - BASE
        if SIZE_CAVE + len(sizer) > DPI_CAVE or any(out[at:at + len(dpi)]) or \
                out[call:call + 5] != b"\xE8" + struct.pack("<i", REGISTER - (DPI_CALL + 5)):
            raise ValueError("起動時の処理が想定と違います。")
        out[at:at + len(dpi)] = dpi
        out[call:call + 5] = b"\xE8" + struct.pack("<i", entry - (DPI_CALL + 5))
        at = WINDOW_STYLE - BASE
        if out[at:at + 5] != push32(STYLE_FRAME | STYLE_VISIBLE):
            raise ValueError("窓を作る処理が想定と違います。")
        out[at:at + 5] = push32(STYLE_FRAME)
    code, heads, loader = pad_code(ready, resize)
    code += b"\xCC" * (-len(code) % 16)
    menu, menu_entry = menu_code(PAD_CAVE + len(code))
    code += menu
    cave, table, hook = PAD_CAVE - BASE, STICK_TABLE - BASE, INI_HOOK - BASE
    if PAD_CAVE + len(code) > AIM_CAVE or any(out[cave:cave + len(code)]):
        raise ValueError("設定の処理を置く領域が空いていません。")
    if struct.unpack_from("<2I", out, table) != (0x434881, 0x4348D9):
        raise ValueError("入力の処理の表が想定と違います。")
    if out[hook:hook + 8] != bytes.fromhex("5E81C404010000C3"):
        raise ValueError("設定を読む関数の出口が想定と違います。")
    call = MENU_CALL - BASE
    if out[call:call + 5] != b"\xE8" + struct.pack("<i", LOAD_FILE - (MENU_CALL + 5)):
        raise ValueError("絵を読み込む呼び出しが想定と違います。")
    out[cave:cave + len(code)] = code
    out[call:call + 5] = b"\xE8" + struct.pack("<i", menu_entry - (MENU_CALL + 5))
    struct.pack_into("<2I", out, table, *heads)
    out[hook:hook + 5] = b"\xE9" + struct.pack("<i", loader - (INI_HOOK + 5))
    grow_text(out)


def ini_section(ready="menu"):
    """AbyssBoat.INI に足す内容(cp932 で書く)。"""
    d = {name: default for name, default, _ in pad_buttons(ready)}
    return """
[Pad]
; スティックの反応する位置(%%)。小さいほど軽く倒して反応。10〜90
StickPress=%d
; ボタン番号 1=A 2=B 3=X 4=Y 5=LB 6=RB 7=View 8=Menu 9=左スティック押し 10=右スティック押し
; 同じ番号は2度使えません(重複や範囲外があると、ボタンはすべて既定に戻ります)
; 決定・攻撃
Action=%d
; ダッシュ
Dash=%d
; 武器を構える
Ready=%d
; キャンセル
Cancel=%d
; キャンプ画面
Camp=%d

[Display]
; メニューバー右側の線 0=元のまま 1=なめらか
MenuBarSmooth=0
; 窓の中身の幅(画面の実際のドット数)。高さは幅の 3/4。0=標準(画面に合わせる)、320〜3840
WindowPixels=0
""" % (STICK_DEFAULT, d["Action"], d["Dash"], d["Ready"], d["Cancel"], d["Camp"])


def push32(value):
    return b"\x68" + struct.pack("<I", value)


def patch_list(mode, display, size=WINDOW_SIZE, ready="menu"):
    """(VA, 元のバイト列, 新しいバイト列) の一覧を返す。"""
    # インポート名。Windows の互換機能が d3d8.dll の呼び出しに割り込むのを避ける
    patches = [(0x45C04A, b"d3d8.dll\0", b"dgv8.dll\0")]
    # 音なしの場所で、-1 番の音を読もうとして止まる不具合の修正。
    # 空きチャンネルなし、または音の番号が負なら、-1 を返す既存の処理 (0x42C988) へ飛ぶ
    patches.append((0x42C90B,
                    bytes.fromhex("83FBFF" "7508" "5E" "0BC0" "5B" "59" "C21000"),
                    bytes.fromhex("83FBFF" "7478" "837C241400" "7C71" "90")))
    if ready == "rb":
        # DirectInput の割り当て表 4 番 (Ready Weapon) の操作の種類
        patches.append((0x46012C, _d(0x09004408), _d(0x09004406)))
    if display == 2:
        patches += [(a, b"\x6A\x00", b"\x6A\x01") for a in ADAPTER_PUSH0]
        patches += [(a, b"\x57", b"\x53") for a in ADAPTER_EDI]   # push ebx (=1)
    if mode == "window":
        w, h = size
        patches += [
            (WINDOW_STYLE, push32(0x92080000), push32(STYLE_FRAME | STYLE_VISIBLE)),   # 枠とタイトルバー
            (0x430C9D, push32(480), push32(h)),
            (0x430CA2, push32(640), push32(w)),
            (0x430CA7, b"\x6A\x00", b"\x6A\x28"),                 # 初期位置 y
            (0x430CA9, b"\x6A\x00", b"\x6A\x28"),                 # 初期位置 x
            # 動画の再生時に窓を動画の大きさへ変える処理を飛ばす (0x41EC38 へ)
            (0x41EBAE, bytes.fromhex("528D542418"), bytes.fromhex("E985000000")),
        ]
    return patches


def build(data, mode="window", display=1, size=WINDOW_SIZE, ready="menu", settings="original"):
    digest = hashlib.sha256(data).hexdigest()
    if digest != KNOWN_SHA256:
        raise ValueError(
            "確認済みの AbyssBoat.exe と一致しません。\n"
            "  期待: %s\n  実際: %s\n"
            "別の版か、すでに書き換えたファイルです。何も変更していません。" % (KNOWN_SHA256, digest))
    out = bytearray(data)
    for va, old, new in patch_list(mode, display, size, ready):
        off = va - BASE
        if len(old) != len(new) or out[off:off + len(old)] != old:
            raise ValueError("0x%06X の内容が想定と違います。" % va)
        out[off:off + len(new)] = new
    if mode == "window":
        patch_mouse(out)
    if settings == "ini":
        patch_settings(out, ready, mode)
    patch_aim(out)
    return bytes(out)


def main():
    ap = argparse.ArgumentParser(description="ABYSS BOAT の Windows 11 対応版 exe を作ります。")
    ap.add_argument("source", help="元の AbyssBoat.exe")
    ap.add_argument("output", help="作る exe(既存のファイルには上書きしません)")
    ap.add_argument("--mode", choices=("window", "fullscreen"), default="window")
    ap.add_argument("--display", type=int, choices=(1, 2), default=1,
                    help="Direct3D に渡す画面の番号(既定 1)")
    ap.add_argument("--ready-button", choices=("menu", "rb"), default="menu",
                    help="Xbox 系パッドで武器を構えるボタン(既定は元のままの menu)")
    ap.add_argument("--settings", choices=("ini", "original"), default="ini",
                    help="ini はスティックの判定、ボタン、メニューバーの線、窓の大きさを AbyssBoat.INI で"
                         "変えられる(既定)。original は元のまま")
    a = ap.parse_args()
    if os.path.exists(a.output):
        print("[ERROR] 出力先がすでにあります: %s" % a.output)
        return 2
    with open(a.source, "rb") as f:
        data = f.read()
    try:
        out = build(data, a.mode, a.display, ready=a.ready_button, settings=a.settings)
    except ValueError as e:
        print("[ERROR] %s" % e)
        return 2
    with open(a.output, "xb") as f:
        f.write(out)
    print("作成: %s\nSHA-256: %s" % (a.output, hashlib.sha256(out).hexdigest()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
