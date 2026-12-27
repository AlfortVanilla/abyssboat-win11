# abyssboat-win11

[日本語](README.md)

> **Work in progress.** The windowed version has been played through to the ending
> (using a test build in which the player takes no damage).
> The fullscreen version and single-monitor PCs have not been fully tested yet.

A tool that makes **ABYSS BOAT** (Leaf / AQUAPLUS, Japanese) playable on Windows 11.
It builds a patched copy of your own game in a separate folder. The original game is not modified.

## What it fixes

- Garbled text and backgrounds
- Movies that do not play (Indeo 5)
- A small window that cannot be moved (windowed version; the size is also selectable)
- Crashes in areas without sound and in the aiming scene

The causes and fixes are described in [docs/TECHNICAL.md](docs/TECHNICAL.md) (Japanese).

## Requirements

- An installed copy of ABYSS BOAT
- Python 3 (tested with 3.10; no extra packages)
- The [dgVoodoo2](https://github.com/dege-diosg/dgVoodoo2/releases) zip (tested with 2.87.8)
- ffmpeg with Indeo 5 decoding support
- About 500 MB of free disk space

## Usage

```bat
python tools\make_win11.py --game "C:\Games\AbyssBoat" --out "C:\Games\AbyssBoat_Win11" ^
    --dgvoodoo "dgVoodoo2_87_8.zip" --ffmpeg "ffmpeg.exe" --mode window
```

Then start `AbyssBoat_Window.exe` from Explorer.

| Option | Meaning |
|---|---|
| `--mode window` | Windowed (default) |
| `--mode fullscreen` | Fullscreen. The exe is named `AbyssBoat_Fullscreen.exe` |
| `--settings original` | Keep the original stick, button and menu bar behavior. The default (`ini`) lowers the stick threshold from 90% to 50% so that diagonal input is not lost, and makes the threshold, the buttons, the menu bar line and the window size (windowed version) configurable |
| `--ready-button rb` | On Xbox-style gamepads, ready the weapon with RB instead of the Menu button |
| `--display 2` | Make Direct3D use the second display (default: 1) |

To change the settings, double-click `ゲーム設定.pyw` in the output folder (the screen is in Japanese),
or edit `[Pad]` and `[Display]` in `AbyssBoat.INI`.

If the original folder contains save data (`SAVEFILE.DAT`), it is copied as well.

## Notes

- Only the exact version of `AbyssBoat.exe` that was tested is supported. With any other version the tool stops without creating anything.
- Antivirus software may block the patched exe.
- Quit with EXIT on the title menu.

## Not included

This repository does not contain the game's executable, movies or data, dgVoodoo2, or ffmpeg.
You need a legitimately obtained copy of the game. This is an unofficial tool, not affiliated with AQUAPLUS.

## License

MIT License. See [LICENSE](LICENSE). It covers only the tools and documents in this repository.
