"""Read-only finder for Backyard Football (1999, Steam).

Locates the script variables and tables in the running game and prints them
live. The process is opened with query + read rights only, so this program
cannot change the game.

    python finder.py              find, then watch until Ctrl+C
    python finder.py --once       find, print once, exit
"""
import argparse, ctypes, json, os, re, struct, sys, time
from ctypes import wintypes as wt

HERE = os.path.dirname(os.path.abspath(__file__))
SIG = json.load(open(os.path.join(HERE, 'signatures.json')))
ROWS = {int(k): v for k, v in SIG['rows'].items()}
FIXED = SIG['columns']            # looks and handedness: columns no one edits
NAMES = {int(k): v for k, v in SIG['names'].items()}
CONST = {int(k): v for k, v in SIG['const'].items()}
GAME_EXE = 'football.exe'         # exact name, so nothing else is ever opened

# Script variables, by number
FRAME_TIME, ONLINE = 2, 284
STATS, TEAMS, ROSTERS = 292, 333, 319                 # hold array ids
HOME, AWAY = 307, 308                                 # rows of ROSTERS
MODE, STAGE, CLOCK, QUARTER = 317, 318, 330, 411
BALL, MARKER, TO_GO, DOWN = 381, 384, 385, 383        # positions in 1/100 yard; the field is 1100-11100
PLAY_OVER, PHASE, DIRECTION = 386, 473, 472           # phase 0 choosing a play, 1 at the line, 2 running
OFFENSE = 414                                         # team 1 or 2
# Columns of TEAMS
T_CONTROL, T_ROSTER, T_SCORE, T_PLAYBOOK = 12, 13, 15, 24
BYTE, INT16, INT32 = 3, 5, 6                          # engine array types
# (type, first column, last column, first row, last row)
SHAPES = {STATS: (BYTE, 0, 23, 0, 155), TEAMS: (INT32, 1, 24, 1, 2), ROSTERS: (INT16, 0, 40, 0, 16)}
PLAYBOOK_SHAPE = (INT16, 0, 2, 0, 48)
COLS, NROWS = 24, 156
HUMAN = (1, 3, 4, 5)                                  # mouse, keyboard, joysticks; 2 = computer

k32 = ctypes.WinDLL('kernel32', use_last_error=True)
QUERY, READ = 0x0400, 0x0010      # PROCESS_QUERY_INFORMATION | PROCESS_VM_READ

class PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [('dwSize', wt.DWORD), ('cntUsage', wt.DWORD), ('pid', wt.DWORD),
                ('heap', ctypes.c_size_t), ('module', wt.DWORD), ('threads', wt.DWORD),
                ('parent', wt.DWORD), ('pri', wt.LONG), ('flags', wt.DWORD),
                ('exe', wt.WCHAR * 260)]


class MBI(ctypes.Structure):
    _fields_ = [('base', ctypes.c_size_t), ('alloc', ctypes.c_size_t),
                ('allocprot', wt.DWORD), ('part', wt.WORD), ('size', ctypes.c_size_t),
                ('state', wt.DWORD), ('protect', wt.DWORD), ('type', wt.DWORD)]


k32.CreateToolhelp32Snapshot.restype = wt.HANDLE
k32.CreateToolhelp32Snapshot.argtypes = [wt.DWORD, wt.DWORD]
k32.Process32FirstW.argtypes = k32.Process32NextW.argtypes = [wt.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
k32.OpenProcess.restype = wt.HANDLE
k32.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
k32.CloseHandle.argtypes = [wt.HANDLE]
k32.VirtualQueryEx.restype = ctypes.c_size_t
k32.VirtualQueryEx.argtypes = [wt.HANDLE, ctypes.c_void_p, ctypes.POINTER(MBI), ctypes.c_size_t]
k32.ReadProcessMemory.argtypes = [wt.HANDLE, ctypes.c_void_p, ctypes.c_void_p,
                                  ctypes.c_size_t, ctypes.POINTER(ctypes.c_size_t)]


def find_game():
    snap = k32.CreateToolhelp32Snapshot(2, 0)
    e = PROCESSENTRY32W()
    e.dwSize = ctypes.sizeof(e)
    hits, ok = [], k32.Process32FirstW(snap, ctypes.byref(e))
    while ok:
        if e.exe.lower() == GAME_EXE:
            hits.append((e.pid, e.exe))
        ok = k32.Process32NextW(snap, ctypes.byref(e))
    k32.CloseHandle(snap)
    return hits


class Mem:
    RIGHTS = QUERY | READ

    def __init__(self, pid):
        self.h = k32.OpenProcess(self.RIGHTS, False, pid)
        if not self.h:
            err = ctypes.get_last_error()
            hint = ' The game is probably running as administrator.' if err == 5 else ''
            sys.exit(f'Could not open process {pid} (Windows error {err}).{hint}')

    def read(self, addr, size):
        buf = ctypes.create_string_buffer(size)
        got = ctypes.c_size_t()
        if not k32.ReadProcessMemory(self.h, addr, buf, size, ctypes.byref(got)) or got.value != size:
            return None
        return buf.raw

    def ints(self, addr, count, width=4):
        d = self.read(addr, count * width)
        return d and struct.unpack('<%d%s' % (count, {1: 'B', 2: 'h', 4: 'i'}[width]), d)

    def u32(self, addr):
        d = self.read(addr, 4)
        return struct.unpack('<I', d)[0] if d else None

    def snapshot(self):
        """[(base, bytes)] of readable, writable memory below 4 GB."""
        out, a, m = [], 0x10000, MBI()
        while a < 0xFFFF0000 and k32.VirtualQueryEx(self.h, a, ctypes.byref(m), ctypes.sizeof(m)):
            if m.state == 0x1000 and not m.protect & 0x101 and m.protect & 0xCC:
                d = self.read(m.base, m.size)
                if d is not None:
                    if out and out[-1][0] + len(out[-1][1]) == m.base:
                        out[-1] = (out[-1][0], out[-1][1] + d)
                    else:
                        out.append((m.base, d))
            a = m.base + m.size
        return out


def enc(vals, w):
    return struct.pack('<%d%s' % (len(vals), {1: 'B', 2: 'h', 4: 'i'}[w]), *vals)


def aid(v):                       # HE99 may tag array ids with 0x33539000
    v &= 0xFFFFFFFF
    return v & 0xFFF if v >> 12 == 0x33539 else v


def find_globals(mem, snap):
    """[(score, address of g0)], best first."""
    found, pat = {}, enc([CONST[n] for n in (29, 30, 31, 32)], 4)
    for base, d in snap:
        i = d.find(pat)
        while i >= 0:
            a = base + i - 29 * 4
            v = mem.ints(a, 600)
            if v:
                s = sum(v[g] == x for g, x in CONST.items()) / len(CONST)
                if s >= 0.8:
                    found[a] = s
            i = d.find(pat, i + 1)
    return sorted(((s, a) for a, s in found.items()), reverse=True)


def find_stats(mem, snap):
    """[(score, address)] of each copy of the player table (the game keeps two)."""
    found, first, n = {}, FIXED[0], len(FIXED)
    for r in (31, 58, 90):
        pat = re.compile(re.escape(bytes(ROWS[r])) + b'.{%d}' % (COLS - n) + re.escape(bytes(ROWS[r + 1])), re.S)
        for base, d in snap:
            for m in pat.finditer(d):
                a = base + m.start() - r * COLS - first
                t = a not in found and mem.read(a, NROWS * COLS)
                if t:
                    found[a] = sum(list(t[p * COLS + first:p * COLS + first + n]) == v for p, v in ROWS.items()) / len(ROWS)
    return sorted(((s, a) for a, s in found.items() if s >= 0.9), reverse=True)


def find_arrays(mem, snap, g, stats):
    """Work out array id -> address. Returns {table, header, shape}, or None."""
    ids = {n: aid((mem.ints(g + n * 4, 1) or (0,))[0]) for n in SHAPES}
    if not all(0 < i < 4096 for i in ids.values()):
        return None
    for _, s in stats:
        # the array's own description sits a little before its data
        shape = next((h for h in range(20, 72, 4) if mem.ints(s - h, 5) == SHAPES[STATS]), None)
        if not shape:
            continue
        for h in range(shape, 72, 4):
            pat = struct.pack('<I', s - h)
            for base, d in snap:
                i = d.find(pat)
                while i >= 0:
                    arr = dict(table=base + i - ids[STATS] * 4, header=h, shape=shape)
                    if all(Game(mem, g, arr).checked(n) for n in SHAPES):
                        return arr
                    i = d.find(pat, i + 1)
    return None


class Game:
    def __init__(self, mem, g, arr):
        self.m, self.g, self.arr = mem, g, arr

    def var(self, n):
        v = self.m.ints(self.g + n * 4, 1)
        if v is None:
            raise EOFError
        return v[0]

    def array(self, ident, shape):
        """Address of an array's data, or None if it is not the expected shape.
        Looked up each time: the engine may move arrays."""
        ident = aid(ident)
        p = 0 < ident < 4096 and self.m.u32(self.arr['table'] + ident * 4)
        a = p and p + self.arr['header']
        return a if a and self.m.ints(a - self.arr['shape'], 5) == shape else None

    def checked(self, n):
        return self.array(self.var(n), SHAPES[n])

    def team_at(self, t, column):
        a = self.checked(TEAMS)
        if not a:
            raise EOFError
        return a + ((t - 1) * 24 + column - 1) * 4

    def team(self, t, column):
        v = self.m.ints(self.team_at(t, column), 1)
        if v is None:
            raise EOFError
        return v[0]

    def playbook(self, t):
        """Address of a team's playbook. It exists only while you are on the field."""
        return self.array(self.team(t, T_PLAYBOOK), PLAYBOOK_SHAPE)

    def on_field(self):
        return bool(1 <= self.var(QUARTER) <= 5 and self.var(OFFENSE) in (1, 2) and self.var(DIRECTION) in (1, -1)
                    and self.var(FRAME_TIME) > 0 and self.playbook(1) and self.playbook(2))

    def roster(self, t):
        a, row = self.checked(ROSTERS), self.team(t, T_ROSTER)
        if not a or not 0 <= row <= 16:
            return ()
        return tuple(p for p in self.m.ints(a + (row * 41 + 13) * 2, 7, 2) or () if 0 < p < NROWS)


def name(p):
    if p in (147, 148):
        return 'Your custom kid' if p == 147 else 'Custom kid 2'
    return NAMES.get(p) or (f'Practice Bot {p - 149}' if 150 <= p <= 155 else f'Kid #{p}')


def state(gm):
    """What is on the scoreboard, or None when no game is being played."""
    if not gm.on_field():
        return None
    ball, way = gm.var(BALL), gm.var(DIRECTION)
    gone = (ball - 1100 if way == 1 else 11100 - ball) / 100       # yards from the offense's own goal
    return dict(down=gm.var(DOWN), togo=gm.var(TO_GO), goal=not 1100 < gm.var(MARKER) < 11100, gone=gone,
                quarter=gm.var(QUARTER), clock=max(0, gm.var(CLOCK)) * gm.var(FRAME_TIME) // 60,
                score={t: gm.team(t, T_SCORE) for t in (1, 2)}, control={t: gm.team(t, T_CONTROL) for t in (1, 2)},
                offense=gm.var(OFFENSE), stage=gm.var(STAGE), phase=gm.var(PHASE), over=gm.var(PLAY_OVER))


def spot(s):
    y = round(s['gone'])
    return '50' if y == 50 else f'Own {y}' if y < 50 else f'Opp {100 - y}'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--pid', type=int)
    ap.add_argument('--once', action='store_true')
    args = ap.parse_args()
    log = open(os.path.join(HERE, 'finder_report.txt'), 'w', encoding='utf-8')

    def say(s=''):
        print(s, flush=True)
        log.write(s + '\n')
        log.flush()

    pid = args.pid
    if not pid:
        hits = find_game()
        if len(hits) != 1:
            sys.exit('Backyard Football is not running. Start a game, then run this again.' if not hits
                     else f'Several copies are running, choose one with --pid: {hits}')
        pid = hits[0][0]
    mem, t0 = Mem(pid), time.time()
    snap = mem.snapshot()
    say(f'Read {sum(len(d) for _, d in snap) / 1e6:.0f} MB of game memory')
    stats, globs = find_stats(mem, snap), find_globals(mem, snap)
    for s, a in stats[:4]:
        say(f'Player table: 0x{a:08X}, {s:.0%} match. Before it: ' + (mem.read(a - 48, 48) or b'').hex(' ', 4))
    for s, a in globs[:4]:
        say(f'Variables: 0x{a:08X}, {s:.0%} match')
    arr = gm = None
    for _, g in globs:
        arr = find_arrays(mem, snap, g, stats)
        if arr:
            gm = Game(mem, g, arr)
            break
    say(f'Arrays: {arr}\nSearch took {time.time() - t0:.1f} s')
    if not gm:
        say('Not everything was found. Get past the title screen and try again.')
        return 1
    last = None
    try:
        while True:
            now = state(gm)
            if now != last:
                if now and not last:
                    for t in (1, 2):
                        say(f'Team {t}, control {now["control"][t]}: ' + ', '.join(map(name, gm.roster(t))))
                last = now
                say(f"{time.strftime('%H:%M:%S')}  " + ('not on the field' if not now else
                    f"Q{now['quarter']} {now['clock'] // 60}:{now['clock'] % 60:02}  score {now['score'][1]}-{now['score'][2]}  "
                    f"team {now['offense']} has the ball  down {now['down']} and {now['togo'] / 100:.1f}, {spot(now)}  "
                    f"[stage {now['stage']} phase {now['phase']} over {now['over']}]"))
            if args.once:
                return 0
            time.sleep(0.2)
    except KeyboardInterrupt:
        say('Stopped.')
    except (EOFError, TypeError):
        say('Lost the game (closed, or its memory moved).')
    return 0


if __name__ == '__main__':
    sys.exit(main())
