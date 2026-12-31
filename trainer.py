"""Backyard Football (1999, Steam) trainer: downs, score, clock, power-ups and player stats.

    python trainer.py

Start it before or after the game; it connects by itself. Hotkeys work while
the game has focus. Offline games only.
"""
import argparse, ctypes, json, os, queue, struct, sys, threading, winsound
import tkinter as tk
from tkinter import ttk
from ctypes import wintypes as wt
import finder as F
import xp

VERSION = '1.1.0'
TITLE = 'Backyard Football trainer'
# Created next to the program the first time you change an option
SETTINGS = os.path.join(os.path.dirname(os.path.abspath(sys.executable if getattr(sys, 'frozen', False) else __file__)),
                        'trainer-settings.json')

CTRL, NOREPEAT = 0x0002, 0x4000
# (modifier, virtual key, label, what, change) -- edit here to change hotkeys
HOTKEYS = [
    (CTRL, 0x26, 'Ctrl+Up', 'down', +1),
    (CTRL, 0x28, 'Ctrl+Down', 'down', -1),
    (CTRL, 0x27, 'Ctrl+Right', 'togo', +1),
    (CTRL, 0x25, 'Ctrl+Left', 'togo', -1),
    (CTRL, 0x20, 'Ctrl+Space', 'freeze', 0),
]
YARD, FIRST_DOWN, GOALS = 100, 2000, (1100, 11100)    # a first down is 20 yards here
AFTER_TOUCHDOWN, KICKOFFS = 10, (1, 3, 5, 7, 8)       # values of STAGE
OFFENSIVE = {601: 'Sonic Boom', 602: 'Leap Frog', 603: 'Hocus Pocus', 604: 'Super Punt'}
DEFENSIVE = {651: 'Spring Loaded', 652: 'Cough Drop', 653: 'Chameleon'}
POWERUPS = {**OFFENSIVE, **DEFENSIVE}
SLOTS = {'offense': range(17, 21), 'defense': range(41, 45)}      # rows of the playbook
# Editable columns of the player table, with the community wiki's names. 2 (intelligence), 8 (throwing)
# and 9 (tackling) only fill the bars on the pick screen, as far as the scripts show.
RATINGS = {4: 'Speed', 3: 'Coordination', 5: 'Eye', 7: 'Arm', 10: 'Blocking', 11: 'Resisting',
           12: 'Aggression', 13: 'Kick power', 14: 'Kick accuracy'}
# What each does in the scripts
NOTES = {4: 'running speed', 3: 'catching', 5: 'catching', 7: 'speed of passes', 10: 'making tackles, blocking',
         11: 'tackles, breaking them, blocking', 12: 'blocking', 13: 'kick distance', 14: 'fewer bad kicks'}
# These may go past 100. The rest stay at 100 by choice, not because the game stops there.
UNCAPPED, BYTE_MAX = (4, 3, 7, 11, 14), 255
CUSTOM = (147, 148)               # the game saves these two kids with your season

F.k32.WriteProcessMemory.argtypes = [wt.HANDLE, ctypes.c_void_p, ctypes.c_void_p,
                                     ctypes.c_size_t, ctypes.POINTER(ctypes.c_size_t)]
REFUSED = 'Windows refused the change'


def highest(column, beyond):
    return BYTE_MAX if beyond and column in UNCAPPED else 100


class RWMem(F.Mem):
    RIGHTS = F.QUERY | F.READ | 0x0008 | 0x0020     # + VM_OPERATION, VM_WRITE

    def write(self, addr, data):
        n = ctypes.c_size_t()
        return bool(F.k32.WriteProcessMemory(self.h, addr, data, len(data), ctypes.byref(n))) and n.value == len(data)

    def close(self):
        F.k32.CloseHandle(self.h)


class Session:
    """Connection to one running game."""
    def __init__(self, pid):
        self.mem = RWMem(pid)
        self.held = None          # (quarter, clock) while the clock is frozen
        self.kept = {}            # playbook row -> power-up, while they never run out
        self.edits = {}           # player -> {column: (value before, value written)}
        try:
            snap = self.mem.snapshot()
            stats = F.find_stats(self.mem, snap)
            for _, g in F.find_globals(self.mem, snap):
                arr = F.find_arrays(self.mem, snap, g, stats)
                if arr:
                    self.game = F.Game(self.mem, g, arr)
                    return
            raise LookupError('Game found. Waiting for it to finish loading...')
        except BaseException:
            self.mem.close()
            raise

    def state(self):
        """The scoreboard, None off the field. Raises EOFError if the game has gone."""
        if any(self.game.var(n) != F.CONST[n] for n in (29, 30, 31, 32)) or not self.game.checked(F.STATS):
            raise EOFError
        return F.state(self.game)

    def put(self, num, value):
        return self.mem.write(self.game.g + num * 4, struct.pack('<i', value))

    def ready(self):
        """(state, None) when it is safe to change something, else (None, reason)."""
        if self.game.var(F.ONLINE):
            return None, 'Online game: changes are off'
        s = self.state()
        if not s:
            return None, 'Get on the field first'
        if s['over']:
            return None, 'The play is being decided, try again'
        return s, None

    def my_team(self):
        """1 or 2 for the only human team, else None."""
        human = [t for t in (1, 2) if self.game.team(t, F.T_CONTROL) in F.HUMAN]
        other = [t for t in (1, 2) if self.game.team(t, F.T_CONTROL) == 2]
        return human[0] if len(human) == len(other) == 1 and not self.game.var(F.ONLINE) else None

    # --- scoreboard -------------------------------------------------------------
    def bump(self, what, change):
        """Change one number on the scoreboard. Returns (ok, message)."""
        s, why = self.ready()
        if not s:
            return False, why
        if what in ('score1', 'score2'):
            return self.add_points(int(what[-1]), change, s)
        if what == 'clock':
            return self.add_time(change * 10, s)
        if what == 'quarter':
            new = s['quarter'] + change
            if s['quarter'] > 4 or not 1 <= new <= 4:
                return False, 'The quarter can only be 1 to 4'
            if not self.put(F.QUARTER, new):
                return False, REFUSED
            return True, f'Quarter: {s["quarter"]} -> {new}'
        if s['stage'] == AFTER_TOUCHDOWN:
            return False, 'Not during the extra point'
        if s['phase'] == 0 and s['stage'] in KICKOFFS or not 1 <= s['down'] <= 4:
            return False, 'Not before a kickoff'
        if what == 'down':
            new = s['down'] + change
            if not 1 <= new <= 4:
                return False, f'Already on down {s["down"]}'
            return (True, f'Down: {s["down"]} -> {new}') if self.put(F.DOWN, new) else (False, REFUSED)
        if what == 'togo':
            return self.move_marker(change, s)
        return self.move_ball(change * 5, s)

    def add_points(self, t, change, s):
        new = s['score'][t] + change
        if not 0 <= new <= 99:
            return False, 'The score can only be 0 to 99'
        if not self.mem.write(self.game.team_at(t, F.T_SCORE), struct.pack('<i', new)):
            return False, REFUSED
        return True, f'Score: {s["score"][t]} -> {new}'

    def add_time(self, seconds, s):
        tick = 60 // self.game.var(F.FRAME_TIME)      # clock ticks per second
        now = self.game.var(F.CLOCK)
        new = max(tick, min(5 * 60 * tick, now + seconds * tick))
        if new == now:
            return False, 'The clock is as far as it goes'
        if not self.put(F.CLOCK, new):
            return False, REFUSED
        if self.held:
            self.held = (s['quarter'], new)
        return True, f'Clock: {new // tick // 60}:{new // tick % 60:02}'

    def move_marker(self, yards, s):
        """Yards to go. The first-down marker is what counts; the yards follow from it."""
        new = max(YARD, min(50 * YARD, s['togo'] + yards * YARD))
        if new == s['togo']:
            return False, 'Yards to go can only be 1 to 50'
        at = self.game.var(F.BALL) + new * self.game.var(F.DIRECTION)
        if not (self.put(F.MARKER, at) and self.put(F.TO_GO, new)):
            return False, REFUSED
        return True, f'Yards to go: {s["togo"] / YARD:.0f} -> {new / YARD:.0f}'

    def move_ball(self, yards, s):
        """Move the ball towards the offense's goal (+) or back (-), between plays."""
        if s['phase'] != 0:
            return False, 'Move the ball while you are choosing a play'
        way, ball, marker = self.game.var(F.DIRECTION), self.game.var(F.BALL), self.game.var(F.MARKER)
        new = max(GOALS[0] + YARD, min(GOALS[1] - YARD, ball + yards * YARD * way))
        if new == ball:
            return False, 'The ball is already at the goal line'
        writes, note = [(F.BALL, new)], ''
        if (marker - new) * way <= 0:                 # past the marker: that is a first down
            marker, note = new + FIRST_DOWN * way, ', first down'
            writes += [(F.DOWN, 1), (F.MARKER, marker)]
        if not all(self.put(n, v) for n, v in writes + [(F.TO_GO, (marker - new) * way)]):
            return False, REFUSED
        return True, f'Ball: {F.spot(s)} -> {F.spot(self.state())}{note}'

    def hold_clock(self, on):
        """Call often. While on, puts back the time that ticked away. False = not possible."""
        if not on or self.game.var(F.ONLINE):
            self.held = None
            return not on
        s = self.state()
        if not s:
            self.held = None
            return True
        now, quarter = self.game.var(F.CLOCK), self.game.var(F.QUARTER)
        if not self.held or self.held[0] != quarter or now > self.held[1]:
            self.held = (quarter, now)
        elif now < self.held[1] and not s['over']:
            self.put(F.CLOCK, self.held[1])
        return True

    # --- power-ups, your team only -----------------------------------------------
    def slots(self):
        """(playbook address, {row: power-up}) of the human team, or (None, {})."""
        t = self.my_team()
        a = t and self.state() and self.game.playbook(t)
        v = a and self.mem.ints(a, 49 * 3, 2)
        if not v:
            return None, {}
        return a, {r: v[r * 3 + 1] for side in SLOTS.values() for r in side}

    def powerups(self):
        have = list(self.slots()[1].values())
        return {p: have.count(p) for p in POWERUPS}

    def add_powerup(self, p):
        s, why = self.ready()
        if not s:
            return False, why
        a, have = self.slots()
        if not a:
            return False, 'This needs one human team, offline'
        side = 'offense' if p in OFFENSIVE else 'defense'
        free = [r for r in SLOTS[side] if have[r] == 0]
        if not free:
            return False, f'You already have four {side} power-ups. Use one first'
        if not self.mem.write(a + (free[0] * 3 + 1) * 2, struct.pack('<h', p)):
            return False, REFUSED
        return True, f'{POWERUPS[p]} added. Shows the next time you choose a play'

    def keep_powerups(self, on):
        """Call often. While on, puts back every power-up you use."""
        if not on:
            self.kept = {}
            return True
        if self.game.var(F.ONLINE):
            return False
        if not self.state():
            self.kept = {}
            return True
        a, have = self.slots()
        if not a:
            return False
        for r, p in have.items():
            if p in POWERUPS:
                self.kept[r] = p
            elif p == 0 and r in self.kept:
                self.mem.write(a + (r * 3 + 1) * 2, struct.pack('<h', self.kept[r]))
        return True

    # --- stats of any player in this game -----------------------------------------
    def players(self):
        """[(player id, label)] of both teams."""
        if not self.state():
            return []
        mine = self.my_team()
        out = []
        for t in ((2, 1) if mine == 2 else (1, 2)):
            side = f'Team {t}' if mine is None else 'You' if t == mine else 'Opponent'
            out += [(p, f'{side}: {F.name(p)}') for p in self.game.roster(t)]
        return out

    def ratings(self, p):
        a = self.game.checked(F.STATS)
        v = a and p in dict(self.players()) and self.mem.read(a + p * F.COLS, F.COLS)
        return {c: v[c] for c in RATINGS} if v else None

    def set_ratings(self, p, new):
        """Write {column: value}. Returns (ok, message)."""
        if self.game.var(F.ONLINE):
            return False, 'Online game: changes are off'
        if any(c not in RATINGS or not 0 <= v <= highest(c, True) for c, v in new.items()):
            return False, 'That is too high or too low for this stat'
        now, a = self.ratings(p), self.game.checked(F.STATS)
        if not now or not a:
            return False, 'That player is not in the current game'
        new = {c: v for c, v in new.items() if v != now[c]}
        mine = self.edits.setdefault(p, {})
        for c, v in new.items():
            if not self.mem.write(a + p * F.COLS + c, bytes([v])):
                return False, REFUSED
            # keep the oldest value unless the game has changed it since our edit
            first = mine[c][0] if c in mine and mine[c][1] == now[c] else now[c]
            mine[c] = (first, v)
        return True, f'{len(new)} stat{"" if len(new) == 1 else "s"} changed'

    def undo(self, p):
        """Put back this player's stats, skipping any the game has since reset."""
        now, mine = self.ratings(p), self.edits.get(p, {})
        if not now:
            return False, 'That player is not in the current game'
        ok, text = self.set_ratings(p, {c: old for c, (old, put) in mine.items() if now[c] == put})
        if ok:
            self.edits.pop(p, None)
        return ok, text

    def whole_team(self, do, done):
        """Run do(player) for each player of the human team. Returns (ok, message)."""
        t = self.state() and self.my_team()
        if not t:
            return False, 'This needs one human team on the field, offline'
        team = self.game.roster(t)
        for p in team:
            ok, text = do(p)
            if not ok:
                return False, text
        return True, done.format(len(team))

    def max_team(self, beyond=False):
        best = {c: highest(c, beyond) for c in RATINGS}
        return self.whole_team(lambda p: self.set_ratings(p, best), 'Your {} players now have 100 in everything'
                               + (', or 255 where allowed' if beyond else ''))

    def undo_team(self):
        return self.whole_team(self.undo, 'Your {} players are back to their own stats')


def load_settings():
    try:
        with open(SETTINGS, encoding='utf-8') as f:
            got = json.load(f)
        size = got.get('size', 1)
        return {'beeps': got.get('beeps') is not False, 'size': size if type(size) in (int, float) and .1 < size < 10 else 1}
    except (OSError, ValueError, AttributeError):
        return {'beeps': True, 'size': 1}


def save_settings(values):
    try:
        with open(SETTINGS, 'w', encoding='utf-8') as f:
            json.dump(values, f)
        return True
    except OSError:                   # for example a read-only folder
        return False


class Hotkeys(threading.Thread):
    """Global hotkeys, delivered to a queue as (what, change)."""
    def __init__(self, out):
        super().__init__(daemon=True)
        self.out, self.failed, self.ready = out, [], threading.Event()

    def run(self):
        u = ctypes.WinDLL('user32')
        self.tid = F.k32.GetCurrentThreadId()
        for i, (mod, vk, label, *_) in enumerate(HOTKEYS):
            if not u.RegisterHotKey(None, i + 1, mod | NOREPEAT, vk):
                self.failed.append(label)
        self.ready.set()
        msg = wt.MSG()
        while u.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            if msg.message == 0x0312 and 1 <= msg.wParam <= len(HOTKEYS):
                self.out.put(HOTKEYS[msg.wParam - 1][3:])


class StatEditor:
    """Window for editing one player at a time. Nothing is written until Apply."""
    def __init__(self, app):
        self.app, self.ids, self.loaded, self.player = app, [], {}, None
        self.win = tk.Toplevel(app.root)
        box_h = 60 + len(RATINGS) * 23
        x = xp.Window(self.win, 'Player stats', 580, 228 + box_h)
        c, bottom = x.c, 82 + box_h
        x.pane(xp.TITLE_H, x.h - 34)
        self.pick = x.place(ttk.Combobox(c, state='readonly', width=38, style='XP.TCombobox', font=xp.FONT), 14, 42)
        self.pick.bind('<<ComboboxSelected>>', lambda e: self.load())
        self.pick['postcommand'] = self.refresh
        self.vars, self.max_buttons, self.limited = {}, {}, {}
        x.group(14, 74, 552, box_h, 'Ratings')
        for i, (n, text) in enumerate(RATINGS.items()):
            y = 104 + i * 23
            c.create_text(26, y + 10, text=text, anchor='w', font=xp.FONT, fill=xp.NAVY)
            c.create_text(406, y + 10, text=NOTES[n], anchor='w', font=xp.SMALL, fill='#4A5E94')
            v = self.vars[n] = tk.StringVar(self.win)
            self.limited[n] = (x.place(xp.Meter(c, v, 150), 134, y + 2), x.place(xp.Number(c, v), 296, y))
            self.max_buttons[n] = x.place(xp.Button(c, '100', lambda k=n: self.fill([k]), 40, 19, font=xp.SMALL), 354, y)
        self.beyond = tk.BooleanVar(self.win, value=False)
        x.place(xp.Check(c, 'Up to 255: speed, coordination, arm, resisting, kick accuracy', self.beyond, 360), 24, 106 + len(RATINGS) * 23)
        self.beyond.trace_add('write', lambda *_: self.set_limits())
        at = 14
        for text, do, width, kind in (('Apply', self.apply, 90, 'green'), ('Fill with 100', lambda: self.fill(RATINGS), 100, 'plain'),
                                      ('Undo my edits', self.undo, 104, 'plain'), ('Reload', self.load, 74, 'plain')):
            x.place(xp.Button(c, text, do, width, 25, kind, '#6779D8', xp.BOLD if kind == 'green' else xp.FONT), at, bottom + 8)
            at += width + 8
        c.create_text(14, bottom + 56, text='Your whole team:', anchor='w', font=xp.FONT, fill='#FFFFFF')
        self.team_max = x.place(xp.Button(c, 'Everyone to 100', lambda: self.team('max_team', self.beyond.get()), 118, 25, 'green', '#6779D8', xp.BOLD), 130, bottom + 43)
        self.team_undo = x.place(xp.Button(c, 'Undo for everyone', lambda: self.team('undo_team'), 126, 25, 'plain', '#6779D8', xp.FONT), 256, bottom + 43)
        c.create_text(14, bottom + 89, anchor='w', font=xp.SMALL, fill='#FFFFFF',
                      text='Edits last until the title screen. Your season saves custom kids: undo those first.')
        x.taskbar(x.h - 34, 34)
        self.msg = xp.CanvasText(c, 14, x.h - 16, '', anchor='w', font=xp.FONT, fill='#FFFFFF')
        x.resize(app.x.f)
        self.x, wide = x, round(x.w * x.f)
        r = app.root
        left = r.winfo_x() + r.winfo_width() + 8
        if left + wide > r.winfo_screenwidth() and r.winfo_x() < r.winfo_screenwidth():
            left = max(0, r.winfo_x() - wide - 8)
        x.show(left, r.winfo_y())
        self.refresh()
        if self.ids:
            self.pick.current(0)
            self.load()

    def refresh(self):
        def get(s):
            found = s.players()
            self.ids = [p for p, _ in found]
            self.pick['values'] = [t for _, t in found]
            if not found:
                self.pick.set('')
                self.player, self.loaded = None, {}
                self.msg['text'] = 'Get on the field first'
        self.guard(get)

    def guard(self, do):
        """Run do(session); returns its result, or None when there is no game."""
        s = self.app.session
        if s:
            try:
                s.state()             # raises if the variables have gone
                return do(s)
            except (EOFError, TypeError):
                pass
        self.ids, self.loaded, self.player = [], {}, None
        self.pick['values'] = []
        self.pick.set('')
        self.msg['text'] = 'Not connected to a game yet'
        return None

    def load(self):
        i = self.pick.current()
        if not 0 <= i < len(self.ids):
            return
        p = self.ids[i]
        got = self.guard(lambda s: s.ratings(p))
        self.player, self.loaded = (p, got) if got else (None, {})
        for c, v in self.vars.items():
            v.set(self.loaded.get(c, ''))

    def set_limits(self):
        for c in UNCAPPED:
            top, b = highest(c, self.beyond.get()), self.max_buttons[c]
            for control in self.limited[c]:
                control.top = top
            self.limited[c][0].show()
            b.args = (str(top), *b.args[1:])
            b.show()
        self.msg['text'] = 'Speed, coordination, arm, resisting and kick accuracy can now go to 255' if self.beyond.get() else 'Stats go up to 100'

    def fill(self, columns):
        for c in columns:
            self.vars[c].set(highest(c, self.beyond.get()))
        self.msg['text'] = 'Press Apply to use these values'

    def finish(self, result):
        if result:
            self.load()
            self.msg['text'] = result[1]

    def apply(self):
        if self.player is None:
            self.msg['text'] = 'Pick a player first'
            return
        try:                          # only the fields you changed are written
            new = {c: int(v.get()) for c, v in self.vars.items() if v.get().strip() != str(self.loaded[c])}
        except ValueError:
            self.msg['text'] = 'Stats must be whole numbers'
            return
        for c, v in new.items():
            top = highest(c, self.beyond.get())
            if not 0 <= v <= top:
                self.msg['text'] = f'{RATINGS[c]} must be from 0 to {top}'
                return
        self.finish(self.guard(lambda s: s.set_ratings(self.player, new)))

    def team(self, what, *args):
        self.finish(self.guard(lambda s: getattr(s, what)(*args)))

    def undo(self):
        if self.player is not None:
            self.finish(self.guard(lambda s: s.undo(self.player)))


class App:
    def __init__(self, pid=None):
        self.pid, self.session, self.wait = pid, None, 0
        self.root = r = tk.Tk()
        xp.style_combobox(r)
        self.q = queue.Queue()
        self.hot = Hotkeys(self.q)
        self.hot.start()
        self.hot.ready.wait(2)
        warn = 24 if self.hot.failed else 0
        self.x = x = xp.Window(r, TITLE, 560, 512 + warn)
        self.icon = xp.icon()
        r.iconphoto(True, self.icon)
        c = x.c
        x.place(xp.Button(c, '_', x.minimize, 21, 21, 'title', '#0058F0', focus=False), x.w - 50, 5)
        self.build_board(x)
        self.build_team(x, 262)
        if warn:
            c.create_rectangle(0, 478, x.w, 478 + warn, fill='#FFFFE1', outline='#808080')
            c.create_text(12, 490, anchor='w', font=xp.SMALL, text='Hotkeys in use by another program: ' + ', '.join(self.hot.failed))
        x.taskbar(x.h - 34, 34)
        self.editor = None
        x.place(xp.Button(c, 'player stats', self.edit_stats, 112, 30, 'green', '#245DD7', ('Trebuchet MS', -15, 'bold italic')), 2, x.h - 32)
        self.msg = xp.CanvasText(c, 124, x.h - 16, 'Looking for the game...', anchor='w', width=x.w - 146, font=xp.SMALL, fill='#FFFFFF')
        x.resize(load_settings()['size'])
        x.resized = self.save_options
        x.show(int(r.winfo_screenwidth() - x.w * x.f) // 2, int(max(0, min(80, r.winfo_screenheight() - x.h * x.f))), taskbar=True)
        self.tick()

    def build_board(self, x):
        """Scoreboard standing on the field."""
        c, top = x.c, xp.TITLE_H
        x.picture(xp.EDGE, top, xp.field(x.w - 2 * xp.EDGE, 232))
        for post in (110, x.w - 122):
            c.create_rectangle(post, top + 204, post + 12, top + 226, fill='#7A5230', outline='#4E3218')
        c.create_rectangle(24, top + 14, x.w - 24, top + 210, fill='#FFFFFF', outline='#0B3D1E')
        c.create_rectangle(27, top + 17, x.w - 27, top + 207, fill='#0E5B2C', outline='#0B3D1E')
        keys = {(w, n): label for _, _, label, w, n in HOTKEYS}
        self.nums, self.heads = {}, {}
        rows = ((('score1', 'TEAM 1', ''), ('quarter', 'QUARTER', ''), ('clock', 'CLOCK', '10 seconds'), ('score2', 'TEAM 2', '')),
                (('down', 'DOWN', ''), ('togo', 'YARDS TO GO', ''), ('ball', 'BALL ON', '5 yards, between plays')))
        for j, row in enumerate(rows):
            for i, (what, head, hint) in enumerate(row):
                mid, y = 27 + (2 * i + 1) * (x.w - 54) // (2 * len(row)), top + 20 + j * 88
                wide = {'ball': 40, 'clock': 34}.get(what, 22)
                self.heads[what] = xp.CanvasText(c, mid, y + 10, head, font=xp.BOLD, fill='#FFFFFF')
                c.create_rectangle(mid - wide, y + 21, mid + wide, y + 59, fill='#062E16', outline='#3E9A5F')
                self.nums[what] = xp.CanvasText(c, mid, y + 40, '-', font=('Tahoma', -18 if what == 'ball' else -24, 'bold'), fill='#FFE14A')
                for text, change, left, kind in (('-', -1, mid - wide - 26, 'blue'), ('+', 1, mid + wide + 3, 'green')):
                    x.place(xp.Button(c, text, lambda w=what, n=change: self.bump(w, n), 23, 24, kind, '#0E5B2C'), left, y + 28)
                hot = ' / '.join(keys[what, n] for n in (-1, 1) if (what, n) in keys).replace(' / Ctrl+', ' / ')
                c.create_text(mid, y + 69, text=hot or hint, font=xp.SMALL, fill='#BFE8CB')

    def build_team(self, x, top):
        c = x.c
        x.pane(top, top + 216)
        self.uses = {}
        for left, title, items in ((14, 'Offense power-ups', OFFENSIVE), (193, 'Defense power-ups', DEFENSIVE)):
            x.group(left, top + 12, 170, 136, title)
            for i, (n, text) in enumerate(items.items()):
                y = top + 43 + i * 25
                c.create_text(left + 10, y + 10, text=text, anchor='w', font=xp.FONT, fill=xp.NAVY)
                self.uses[n] = xp.CanvasText(c, left + 124, y + 10, '-', font=xp.BOLD, fill=xp.LINK)
                x.place(xp.Button(c, '+', lambda p=n: self.act(lambda s: s.add_powerup(p), True), 24, 21, 'green'), left + 138, y)
        x.group(372, top + 12, 174, 136, 'Options')
        self.freeze = tk.BooleanVar(self.root, value=False)
        x.place(xp.Check(c, 'Freeze clock', self.freeze, 150), 380, top + 42)
        key = next((label for _, _, label, what, _ in HOTKEYS if what == 'freeze'), '')
        c.create_text(400, top + 61, anchor='nw', font=xp.SMALL, fill='#4A5E94', text=key)
        self.endless = tk.BooleanVar(self.root, value=False)
        x.place(xp.Check(c, 'Unlimited power-ups', self.endless, 150), 380, top + 82)
        self.beeps = tk.BooleanVar(self.root, value=load_settings()['beeps'])
        x.place(xp.Check(c, 'Beeps', self.beeps, 150), 380, top + 112)
        self.beeps.trace_add('write', lambda *_: self.save_options())
        c.create_text(16, top + 160, anchor='nw', font=xp.SMALL, fill='#FFFFFF', width=x.w - 32,
                      text='Up to four power-ups on each side. Changes show on the field the next time the game redraws its '
                           'scoreboard.\nIn a season, the game saves the score and any power-ups you have left.')

    def save_options(self):
        if not save_settings({'beeps': self.beeps.get(), 'size': round(self.x.f, 3)}):
            self.msg['text'] = 'Could not save this option. It lasts until you close the trainer'

    def edit_stats(self):
        if self.editor and self.editor.win.winfo_exists():
            self.editor.win.lift()
        else:
            self.editor = StatEditor(self)

    def blank(self):
        for n in (*self.nums.values(), *self.uses.values()):
            n['text'] = '-'
        self.heads['score1']['text'], self.heads['score2']['text'] = 'TEAM 1', 'TEAM 2'

    def lost(self, text):
        if self.session:
            self.session.mem.close()
        self.session, self.wait = None, 20
        self.msg['text'] = text
        self.blank()

    def connect(self):
        pid = self.pid
        if not pid:
            hits = F.find_game()
            if len(hits) != 1:
                return self.lost('Game not running.' if not hits else 'More than one copy of the game is running.')
            pid = hits[0][0]
        try:
            self.session = Session(pid)
            self.msg['text'] = 'Connected.'
        except (LookupError, SystemExit) as e:
            self.lost(str(e))
        except (EOFError, TypeError):
            self.lost('Game is still loading...')

    def bump(self, what, change):
        self.act(lambda s: s.bump(what, change), change > 0)

    def act(self, do, up):
        ok, text = False, 'Not connected to a game yet'
        if self.session:
            try:
                ok, text = do(self.session)
            except (EOFError, TypeError):
                return self.lost('Lost the game. Reconnecting...')
        self.msg['text'] = text
        self.beep((880 if up else 520) if ok else 200)

    def beep(self, freq):
        """Audible confirmation, for when the game covers this window."""
        if self.beeps.get():
            threading.Thread(target=winsound.Beep, args=(freq, 90), daemon=True).start()

    def show(self, s):
        if not s:
            return self.blank()
        mine = self.session.my_team()
        for t in (1, 2):
            who = f'TEAM {t}' if mine is None else 'YOU' if t == mine else 'THEM'
            self.heads[f'score{t}']['text'] = who + (' (ball)' if s['offense'] == t else '')
            self.nums[f'score{t}']['text'] = s['score'][t]
        self.nums['quarter']['text'] = 'OT' if s['quarter'] == 5 else s['quarter']
        self.nums['clock']['text'] = f'{s["clock"] // 60}:{s["clock"] % 60:02}'
        kick = s['stage'] == AFTER_TOUCHDOWN or not 1 <= s['down'] <= 4
        self.nums['down']['text'] = '-' if kick else s['down']
        self.nums['togo']['text'] = '-' if kick else round(s['togo'] / YARD)
        self.nums['ball']['text'] = F.spot(s)
        for p, n in self.session.powerups().items():
            self.uses[p]['text'] = n if mine else '-'

    def tick(self):
        if self.session:
            try:
                self.show(self.session.state())
                if not self.session.hold_clock(self.freeze.get()):
                    self.freeze.set(False)
                    self.msg['text'] = 'Online game: changes are off'
                if not self.session.keep_powerups(self.endless.get()):
                    self.endless.set(False)
                    self.msg['text'] = 'Unlimited power-ups needs one human team, offline'
            except (EOFError, TypeError):
                self.lost('Lost the game. Reconnecting...')
        elif self.wait:
            self.wait -= 1
        else:
            self.connect()
        while not self.q.empty():
            what, change = self.q.get()
            if what == 'freeze':
                self.freeze.set(not self.freeze.get())
                self.msg['text'] = 'Clock frozen' if self.freeze.get() else 'Clock running'
                self.beep(880 if self.freeze.get() else 520)
            else:
                self.bump(what, change)
        self.root.after(100, self.tick)


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--pid', type=int)
    pid = ap.parse_args().pid
    user = ctypes.WinDLL('user32')
    user.FindWindowW.restype = ctypes.c_void_p
    user.FindWindowW.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p]
    already = user.FindWindowW('TkTopLevel', TITLE)
    if already:                       # started twice: show the one that is open
        user.ShowWindow(ctypes.c_void_p(already), 9)
        user.SetForegroundWindow(ctypes.c_void_p(already))
        sys.exit()
    # own taskbar button with our icon, instead of sharing Python's
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID('BackyardFootball.Trainer')
    try:
        App(pid).root.mainloop()
    except Exception as e:            # there is no console to show it in
        user.MessageBoxW(None, f'The trainer could not start.\n\n{type(e).__name__}: {e}', TITLE, 0x10)
        raise
