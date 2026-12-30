# How it works

The game runs its scripts on an engine that keeps all script variables in one block of memory.
Addresses change every time the game starts, so the trainer searches for them.

## Finding the data (`finder.py`)

1. Find the process named `football.exe`.
2. Search its memory for the player table, using values that never change: the columns for the
   kids' looks (`columns` and `rows` in `signatures.json`). The game keeps two copies of this table.
3. Search for the variable block, using variables that always hold the same number (`const`).
4. Find the engine's list of arrays, and check it against the player, team and roster tables. This
   also tells the trainer which copy of the player table is the live one.

`python finder.py --once` prints what it finds. It opens the game with read rights only.

## Changing it (`trainer.py`)

| Feature | What is written |
|---|---|
| Down, quarter, clock | one variable each |
| Score | one value in the team table |
| Yards to go | two variables: the first-down marker, which is what counts, and the yards shown |
| Ball | the ball's position and the yards to go. Moving it past the marker also gives a first down |
| Freeze clock | the clock, put back ten times a second |
| Power-ups | empty slots of your team's playbook, four for offense and four for defense |
| Unlimited power-ups | puts back each slot you use, ten times a second |
| Player stats | only the values you changed |

Positions are in hundredths of a yard, with the goal lines at 1100 and 11100. A first down is 20 yards.

Each stat is one byte, so 255 is the most it can hold.

## Rules it follows

- Before it writes to an array, it checks that array's type and size.
- Changes to the scoreboard are refused while a play is being decided. The down, yards to go and ball
  can't be changed before a kickoff or during an extra point, and the ball only moves while you are
  choosing a play.
- Team features need exactly one human team.
- Every change is refused if the game's online variable is set.
