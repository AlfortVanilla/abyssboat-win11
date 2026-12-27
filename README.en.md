# abyssboat-win11

[日本語](README.md)

A tool that makes **ABYSS BOAT** (Leaf / AQUAPLUS, Japanese) playable on Windows 11.
It builds a patched copy of your own game in a separate folder. The original game is not modified.

A step-by-step guide for beginners is available in Japanese: [docs/GUIDE.md](docs/GUIDE.md).

## What it fixes

- Garbled text and backgrounds
- Movies that do not play (Indeo 5)
- A small window that cannot be moved (windowed version; the size is also selectable)
- Crashes in areas without sound and in the aiming scene
- Gamepad input being lost when the stick is tilted diagonally

The causes and fixes are described in [docs/TECHNICAL.md](docs/TECHNICAL.md) (Japanese).

## Test status

Tested on one PC with Windows 11 Pro (64-bit). The windowed version worked with both one and two monitors.

| | Windowed | Fullscreen |
|---|---|---|
| Startup, opening movie, loading a save, moving around | Tested | Tested |
| Mouse position, gamepad controls | Tested | Tested |
| Changes made in the settings screen, aiming scene | Tested | Not tested |
| Playing through to the ending | Tested (*) | Not tested |

(*) Using a test build in which the player takes no damage.

Windows 10 and other PCs have not been tested. **The windowed version is recommended.**

## Requirements

- An installed copy of ABYSS BOAT
- Python 3 (tested with 3.10 and 3.14; no extra packages), which runs this tool
- The [dgVoodoo2](https://github.com/dege-diosg/dgVoodoo2/releases) zip (tested with 2.87.8).
  It translates the drawing commands of old games (Direct3D 8) for current Windows. Here it fixes the garbled
  text and backgrounds and scales the picture. It is placed in the output folder and runs whenever you play.
- [ffmpeg](https://www.gyan.dev/ffmpeg/builds/) (a regular build is fine; tested with 7.1.1 essentials).
  The game's movies use Indeo 5, an old format that current Windows cannot play. ffmpeg is used once, while building,
  to convert them. The tool checks that your build can read Indeo 5.
- About 500 MB of free disk space

## Usage

Double-click `かんたん作成.pyw`, choose the files on the screen (in Japanese) and press the button at the bottom.
You can create the windowed version (recommended) or the fullscreen version. The dgVoodoo2 and ffmpeg zip files can be used without extracting them.

### Command line

Use the command line for more options, such as using the second display.
Here `--ffmpeg` needs `ffmpeg.exe` itself, extracted from the zip.

```bat
python tools\make_win11.py --game "C:\Games\AbyssBoat" --out "C:\Games\AbyssBoat_Win11" ^
    --dgvoodoo "dgVoodoo2_87_8.zip" --ffmpeg "ffmpeg.exe" --mode window
```

Then start `AbyssBoat_Window.exe` from Explorer.

To change the window size, stick sensitivity, gamepad buttons or menu bar line, double-click `ゲーム設定.pyw`
in the output folder (the screen is in Japanese), or edit `[Pad]` and `[Display]` in `AbyssBoat.INI`.
Changes take effect the next time the game starts.

### Options

| Option | Meaning |
|---|---|
| `--mode window` | Windowed (default) |
| `--mode fullscreen` | Fullscreen. The exe is named `AbyssBoat_Fullscreen.exe` |
| `--settings original` | Keep the original stick, button and menu bar behavior. The default (`ini`) lowers the stick threshold from 90% to 50% so that diagonal input is not lost, and makes the threshold, the buttons, the menu bar line and the window size (windowed version) configurable |
| `--ready-button rb` | On Xbox-style gamepads, ready the weapon with RB instead of the Menu button |
| `--display 2` | Make Direct3D use the second display (default: 1) |

If the original folder contains save data (`SAVEFILE.DAT`), it is copied as well.

## Notes

- Only the exact version of `AbyssBoat.exe` that was tested is supported. With any other version the tool stops without creating anything.
- Antivirus software may block the patched exe.
- Quit with EXIT on the title menu. The window's close button may not work.
- ENTER may not respond on the menu right after startup. Click with the mouse instead.
- The in-game gamepad configuration screen does not open. Use `ゲーム設定.pyw` instead.

## Not included

This repository does not contain the game's executable, movies or data, dgVoodoo2, or ffmpeg.
You need a legitimately obtained copy of the game. This is an unofficial tool, not affiliated with AQUAPLUS.

## License

MIT License. See [LICENSE](LICENSE). It covers only the tools and documents in this repository.
