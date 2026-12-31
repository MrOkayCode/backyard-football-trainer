"""Runs the trainer against fake_game.py."""
import ctypes, os, subprocess, sys, tempfile, time
here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(here))
import finder as F, trainer as T
assert F.GAME_EXE == 'football.exe'
def start(tag):
    f = subprocess.Popen([sys.executable, os.path.join(here, 'fake_game.py'), tag], stdout=subprocess.PIPE)
    f.stdout.readline()
    return f
f0 = start('0')
try: assert T.Session(f0.pid).state()['down'] == 1           # plain array ids work too
finally: f0.kill()
fake = start('1')
try:
    s = T.Session(fake.pid)
    gm, V = s.game, s.game.var
    put = lambda n, v: s.mem.write(gm.g + n * 4, (v & 0xFFFFFFFF).to_bytes(4, 'little'))
    tput = lambda t, c, v: s.mem.write(gm.team_at(t, c), v.to_bytes(4, 'little'))
    g_all = lambda: s.mem.read(gm.g, 2400)
    heap = gm.checked(F.STATS) - 28 - 0x2000                   # all arrays of the fake game
    h_all = lambda: s.mem.read(heap, 0x6000)
    before, arrays = g_all(), h_all()
    assert s.my_team() == 1 and gm.checked(F.STATS) != gm.array(V(324), F.SHAPES[F.STATS])
    # down
    assert not s.bump('down', -1)[0]
    for i in (2, 3, 4): assert s.bump('down', 1)[0] and V(F.DOWN) == i
    assert not s.bump('down', 1)[0]
    for i in range(3): assert s.bump('down', -1)[0]
    # yards to go, both directions
    assert s.bump('togo', -1)[0] and (V(F.TO_GO), V(F.MARKER)) == (1900, 5000)
    assert s.bump('togo', 1)[0] and g_all() == before
    put(F.DIRECTION, -1); put(F.MARKER, 1100); assert s.bump('togo', -1)[0] and V(F.MARKER) == 3100 - 1900
    put(F.DIRECTION, 1); put(F.MARKER, 5100); put(F.TO_GO, 60); assert s.bump('togo', -1)[0] and V(F.TO_GO) == 100
    assert not s.bump('togo', -1)[0]
    put(F.MARKER, 5100); put(F.TO_GO, 2000); assert g_all() == before
    # ball
    assert s.bump('ball', 1)[0] and (V(F.BALL), V(F.TO_GO), V(F.MARKER)) == (3600, 1500, 5100)
    assert s.bump('ball', -1)[0] and g_all() == before
    put(F.DOWN, 3)
    for _ in range(4): ok, text = s.bump('ball', 1)
    assert 'first down' in text and (V(F.BALL), V(F.DOWN), V(F.MARKER), V(F.TO_GO)) == (5100, 1, 7100, 2000)
    for _ in range(20): s.bump('ball', 1)
    assert V(F.BALL) == 11000 and not s.bump('ball', 1)[0] and s.state()['goal'] and F.spot(s.state()) == 'Opp 1'
    put(F.PHASE, 2); assert not s.bump('ball', -1)[0]; put(F.PHASE, 0)
    for n, v in ((F.BALL, 3100), (F.MARKER, 5100), (F.TO_GO, 2000), (F.DOWN, 1)): put(n, v)
    assert g_all() == before and h_all() == arrays, 'something else changed'
    # score, clock and quarter
    assert s.bump('score1', 1)[0] and s.bump('score2', -1)[0] and s.state()['score'] == {1: 8, 2: 13}
    s.bump('score1', -1); s.bump('score2', 1); assert h_all() == arrays
    tput(2, F.T_SCORE, 0); assert not s.bump('score2', -1)[0]; tput(2, F.T_SCORE, 14)
    assert s.state()['clock'] == 45 and s.bump('clock', 1)[0] and V(F.CLOCK) == 1100
    for _ in range(9): s.bump('clock', -1)
    assert V(F.CLOCK) == 20 and not s.bump('clock', -1)[0]
    put(F.CLOCK, 900)
    assert not s.bump('quarter', -1)[0] and s.bump('quarter', 1)[0] and V(F.QUARTER) == 2; put(F.QUARTER, 5)
    assert not s.bump('quarter', -1)[0]; put(F.QUARTER, 1)
    # refused: online, play being decided, extra point, kickoff, off the field
    every = ('down', 'togo', 'ball', 'clock', 'score1', 'quarter')
    for n, v, back, which in ((F.ONLINE, 1, 0, every), (F.PLAY_OVER, 1, 0, every), (F.STAGE, 10, 6, every[:3]), (F.STAGE, 7, 6, every[:3])):
        put(n, v); now = g_all()
        for what in which: assert not s.bump(what, 1)[0], (n, what)
        assert g_all() == now and h_all() == arrays; put(n, back)
    book = gm.team(1, F.T_PLAYBOOK)
    tput(1, F.T_PLAYBOOK, 0); assert s.state() is None and not s.bump('down', 1)[0] and s.players() == []
    assert not s.add_powerup(601)[0] and not s.max_team()[0]; tput(1, F.T_PLAYBOOK, book)
    # frozen clock
    assert s.hold_clock(True); put(F.CLOCK, 890); s.hold_clock(True); assert V(F.CLOCK) == 900
    s.bump('clock', -1); assert V(F.CLOCK) == 700; put(F.CLOCK, 695); s.hold_clock(True); assert V(F.CLOCK) == 700
    put(F.QUARTER, 2); put(F.CLOCK, 1200); s.hold_clock(True); put(F.CLOCK, 1199); s.hold_clock(True); assert V(F.CLOCK) == 1200
    put(F.PLAY_OVER, 1); put(F.CLOCK, 1190); s.hold_clock(True); assert V(F.CLOCK) == 1190; put(F.PLAY_OVER, 0)
    s.hold_clock(False); put(F.CLOCK, 900); s.hold_clock(False); assert V(F.CLOCK) == 900
    put(F.ONLINE, 1); assert not s.hold_clock(True); put(F.ONLINE, 0); put(F.QUARTER, 1); assert g_all() == before
    # power-ups: four per side, your playbook only
    a1, a2 = gm.playbook(1), gm.playbook(2)
    row = lambda a, r: s.mem.ints(a + r * 6, 3, 2)
    for p in (601, 602, 602, 604): assert s.add_powerup(p)[0]
    assert not s.add_powerup(603)[0] and s.add_powerup(653)[0]
    assert [row(a1, r) for r in (16, 17, 18, 19, 20, 21, 41)] == [(0, 0, 0), (0, 601, 0), (0, 602, 0), (0, 602, 0), (0, 604, 0), (0, 0, 0), (0, 653, 0)]
    assert not any(s.mem.read(a2, 294)) and s.powerups()[602] == 2
    use = lambda r: s.mem.write(a1 + r * 6 + 2, b'\0\0')
    use(18); assert s.powerups()[602] == 1; s.keep_powerups(True); assert s.powerups()[602] == 1
    use(17); s.keep_powerups(True); assert row(a1, 17) == (0, 601, 0) and row(a1, 18) == (0, 0, 0)
    s.keep_powerups(False); use(17); s.keep_powerups(True); assert row(a1, 17) == (0, 0, 0)
    s.keep_powerups(False)
    tput(2, F.T_CONTROL, 3); assert s.my_team() is None and not s.add_powerup(601)[0] and not s.keep_powerups(True); tput(2, F.T_CONTROL, 2)
    tput(1, F.T_CONTROL, 2); tput(2, F.T_CONTROL, 5); assert s.my_team() == 2 and s.players()[0][1] == 'You: Alexis Paige'
    tput(1, F.T_CONTROL, 1); tput(2, F.T_CONTROL, 2)
    for r in (19, 20, 41): use(r)
    assert h_all() == arrays
    # stats: only the chosen bytes change, bad input is refused, undo restores
    at = gm.checked(F.STATS); stats = lambda: s.mem.read(at, 156 * 24); old = stats()
    assert len(s.players()) == 14 and s.players()[0][1] == 'You: Pablo Sanchez' and s.players()[3][1] == 'You: Your custom kid'
    want = bytearray(old); want[25 * 24 + 4], want[25 * 24 + 13] = 255, 90
    assert s.set_ratings(25, {4: 255, 13: 90})[0] and stats() == want
    s.set_ratings(25, {4: 50}); assert s.undo(25)[0] and stats() == old
    for bad in ({4: 256}, {5: 101}, {14: 256}, {11: 256}, {10: 101}, {4: -1}, {2: 5}, {21: 1}): assert not s.set_ratings(25, bad)[0]
    assert not s.set_ratings(100, {4: 50})[0]
    for beyond in (False, True):
        want = bytearray(old)
        for p in gm.roster(1):
            for c in T.RATINGS: want[p * 24 + c] = 255 if beyond and c in (3, 4, 7, 11, 14) else 100
        assert s.max_team(beyond)[0] and stats() == want and s.undo_team()[0] and stats() == old
    put(F.ONLINE, 1); assert not s.max_team()[0] and not s.set_ratings(25, {4: 1})[0]; put(F.ONLINE, 0)
    assert g_all() == before and h_all() == arrays, 'something else changed'
    # the windows
    beeped = []
    T.winsound.Beep = lambda *a: beeped.append(a)
    T.SETTINGS = os.path.join(tempfile.mkdtemp(), 'settings.json')      # not the user's own
    app = T.App(fake.pid)
    def spin(t):
        end = time.time() + t
        while time.time() < end: app.root.update(); time.sleep(0.02)
    spin(0.5); print('hotkeys unavailable:', app.hot.failed or 'none')
    press = lambda i: (ctypes.WinDLL('user32').PostThreadMessageW(app.hot.tid, 0x0312, i, 0), spin(0.3))
    press(1); press(1); press(2); press(4)
    assert (V(F.DOWN), V(F.TO_GO)) == (2, 1900) and app.nums['down']['text'] == 2 and app.nums['togo']['text'] == 19
    assert app.heads['score1']['text'] == 'YOU (ball)' and app.nums['ball']['text'] == 'Own 20' and app.nums['clock']['text'] == '0:45'
    press(5); assert app.freeze.get(); put(F.CLOCK, 880); spin(0.3); assert V(F.CLOCK) == 900
    press(5); put(F.CLOCK, 880); spin(0.3); assert V(F.CLOCK) == 880 and not app.freeze.get() and len(beeped) == 6
    app.beeps.set(False); app.bump('clock', 1); assert len(beeped) == 6 and T.load_settings() == {'beeps': False, 'size': 1}
    app.act(lambda x: x.add_powerup(603), True); app.act(lambda x: x.add_powerup(651), True); app.endless.set(True); spin(0.3)
    use(17); spin(0.3); assert app.uses[603]['text'] == 1 and row(a1, 17) == (0, 603, 0)
    app.edit_stats(); ed = app.editor; spin(0.3)
    assert ed.pick.get() == 'You: Pablo Sanchez' and ed.vars[4].get() == str(old[25 * 24 + 4])
    ed.vars[4].set('abc'); ed.apply(); assert 'whole numbers' in ed.msg['text']
    ed.vars[4].set('101'); ed.apply(); assert ed.msg['text'] == 'Speed must be from 0 to 100'
    ed.beyond.set(True); ed.max_buttons[4].invoke(); ed.max_buttons[5].invoke(); ed.max_buttons[14].invoke(); assert ed.vars[14].get() == '255'; ed.vars[14].set(old[25 * 24 + 14])
    assert (ed.vars[4].get(), ed.vars[5].get()) == ('255', '100') and stats() == old
    ed.apply(); assert app.session.ratings(25)[4] == 255 and ed.msg['text'] == '2 stats changed'
    ed.team_max.invoke(); assert app.session.ratings(20)[4] == 255 and app.session.ratings(31)[4] == old[31 * 24 + 4]
    if len(sys.argv) > 1:
        from PIL import ImageGrab
        spin(0.5)
        for n, w in (('main', app.root), ('editor', ed.win)):
            ImageGrab.grab(window=int(w.wm_frame(), 16)).save(os.path.join(sys.argv[1], n + '.png'))
    # resizing: drag the corner, an edge, and past both limits; back at 1 everything is where it started
    class At:
        def __init__(self, x, y, w): self.x, self.y, self.x_root, self.y_root = x, y, x + w.winfo_x(), y + w.winfo_y()
    def pull(win, x, y, dx, dy):
        a, b = At(x, y, win.win), At(x, y, win.win); b.x_root += dx; b.y_root += dy
        win.grab(a); win.drag(b); win.drag(b); win.let_go(b); spin(0.2)
    place = lambda c: {i: ([round(v, 3) for v in c.coords(i)], float(c.itemcget(i, 'width')) if c.type(i) not in ('image', 'window') else 0) for i in c.find_all()}
    for win in (app.x, ed.x):
        first, size = place(win.c), lambda: (win.win.winfo_width(), win.win.winfo_height())
        assert size() == (win.w, win.h)
        a = At(win.w - 3, 100, win.win); win.grab(a); t0 = time.time()
        for i in range(60): a.x_root += 4; win.drag(a); win.catch_up(); win.win.update()
        print(f'dragging: {(time.time() - t0) / 60 * 1000:.0f} ms a step')
        if len(sys.argv) > 1: ImageGrab.grab(window=int(win.win.wm_frame(), 16)).save(os.path.join(sys.argv[1], f'drag{win.w}.png'))
        a.x_root -= 240; win.drag(a); win.let_go(a); spin(0.2); assert win.photo is None and win.f == 1 and size() == (win.w, win.h) and place(win.c) == first
        pull(win, win.w - 3, win.h - 3, win.w // 2, 0); assert abs(win.f - 1.5) < .01 and size() == (round(win.w * win.f), round(win.h * win.f))
        assert all(w.winfo_width() == w.winfo_reqwidth() for w, _ in win.widgets if hasattr(w, 'zoom'))
        if len(sys.argv) > 1:
            win.win.lift(); spin(0.5); ImageGrab.grab(window=int(win.win.wm_frame(), 16)).save(os.path.join(sys.argv[1], f'big{win.w}.png'))
        right = win.win.winfo_x() + size()[0]; pull(win, 1, 200, 200, 0); assert win.f < 1.5 and abs(win.win.winfo_x() + size()[0] - right) <= 1
        for x, y, dx, dy in ((200, 1, 0, -60), (1, 1, -60, 0), (-2, 1, -60, 60), (-2, 1, 40, 0)):      # top edge and corners
            was, low = win.f, win.win.winfo_y() + size()[1]; left = win.win.winfo_x()
            pull(win, x % size()[0], y, dx, dy); assert win.f != was and abs(win.win.winfo_y() + size()[1] - low) <= 1 and (x == 1 or win.win.winfo_x() == left)
        pull(win, 200, size()[1] - 1, 0, 9999); assert size()[0] <= win.win.winfo_screenwidth() and size()[1] <= win.win.winfo_screenheight()
        pull(win, size()[0] - 1, 200, -9999, 0); assert win.f == win.SMALLEST
        if len(sys.argv) > 1:
            win.win.lift(); spin(0.5); ImageGrab.grab(window=int(win.win.wm_frame(), 16)).save(os.path.join(sys.argv[1], f'small{win.w}.png'))
        if win is app.x: assert T.load_settings()['size'] == .75
        t0 = time.time(); win.resize(1.4); win.win.update(); print(f'redraw: {time.time() - t0:.3f} s')
        win.resize(1); spin(0.2); assert place(win.c) == first and size() == (win.w, win.h)
    ed.team_undo.invoke(); assert stats() == old
    tput(1, F.T_PLAYBOOK, 0); spin(0.3); assert app.session and app.nums['down']['text'] == '-' and app.endless.get()
    ed.apply(); print('editor off the field:', ed.msg['text']); tput(1, F.T_PLAYBOOK, book); spin(0.3)
    assert app.nums['down']['text'] == 2
    fake.kill(); fake.wait(); spin(0.5); ed.load()
    assert app.session is None and 'Not connected' in ed.msg['text']; print('after game closes:', app.msg['text'])
    print('ALL PASSED')
finally:
    fake.kill()
