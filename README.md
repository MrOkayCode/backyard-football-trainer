# Backyard Football Trainer

*apologies for the very Claude vernacular*

Trainer for the original Backyard Football from 1999 (the one on Steam). Windows only, offline games only. Sibling of my [Backyard Baseball trainer](https://github.com/MrOkayCode/backyard-baseball-trainer).

![screenshot](docs/screenshot.png)

## Features

- Edit any player's stats, or max out your whole team with one button. There's a checkbox that lets speed, coordination, arm, resisting and kick accuracy go up to 255. You get a team of tiny speed demons who sack every play and return every kick for a TD
- Change the score, down, yards to go, quarter and clock
- Move the ball
- Freeze the clock
- Give yourself power-ups (Sonic Boom, Hocus Pocus, Cough Drop, etc.), or never run out of them
- Looks like Windows XP

![player stats](docs/stats.png)

## Download

Grab the exe from [Releases](../../releases) and run it. No install.

Or run it from source with Python 3.10+, no dependencies:

```
git clone https://github.com/MrOkayCode/backyard-football-trainer
cd backyard-football-trainer
python trainer.py
```

It hooks in once you're on the field, so it doesn't matter if you open the game or the trainer first.

## Hotkeys

| Keys | |
|---|---|
| Ctrl+Up / Ctrl+Down | down +1 / -1 |
| Ctrl+Right / Ctrl+Left | yards to go +1 / -1 |
| Ctrl+Space | freeze clock on / off |

These are global, so they won't work in your other programs while the trainer is open. To change them, edit `HOTKEYS` at the top of `trainer.py`.

A low beep means it didn't work, usually because a play is being decided. You can turn the beeps off in the options. That gets saved to a small `trainer-settings.json` next to the trainer.

## What the stats do

This is from reading the game's own scripts.

| Stat | What it does |
|---|---|
| Speed | running speed |
| Coordination | catching, and forcing fewer fumbles when tackling |
| Eye | catching |
| Arm | how fast passes fly |
| Blocking | blocking and making tackles |
| Resisting | breaking tackles, making tackles, blocking, and how hard you shove people |
| Aggression | blocking |
| Kick power | kick distance |
| Kick accuracy | fewer bad kicks |

## Is this a virus?

No, but Windows will probably complain because the exe isn't signed. Your antivirus might too, since it's a PyInstaller exe that messes with another program's memory (which is what a trainer is).

It only touches `football.exe`, doesn't go online, doesn't need admin, and doesn't modify your game files or saves. The game does its own saving though, see below. The code's all here if you want to check, and you can always skip the exe and run the Python version.

The release exe is built by GitHub Actions, not on my PC. If you have the GitHub CLI you can verify that:

```
gh attestation verify BackyardFootballTrainer.exe --repo MrOkayCode/backyard-football-trainer
```

## Known issues

- Stat editing works in the real Steam game. The other buttons pass their tests against a fake game but haven't been properly checked in the real one. If something's off, open an issue
- In a season, the game saves the score, your leftover power-ups and your custom kids. Undo your edits to custom kids if you don't want to keep them
- Other stat edits only last until you go back to the title screen
- It's supposed to turn itself off in online games, but that's untested. Don't use it online, don't be that guy
- Made for the Steam version only. Don't expect it to work with ScummVM or the other Backyard games

## Building

```
pip install -r requirements-build.txt
pyinstaller --noconfirm trainer.spec
```

You can run the tests without the game: `python tests/test_trainer.py`

If you're curious how it finds everything in memory, see [how-it-works.md](docs/how-it-works.md).

## License

MIT. Fan project, not affiliated with whoever owns Backyard Football these days. No game files included.
