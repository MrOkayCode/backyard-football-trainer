"""Starts the built .exe against fake_game.py and checks that its window opens. Used by the release build."""
import ctypes, os, subprocess, sys, time
here = os.path.dirname(os.path.abspath(__file__))
u = ctypes.WinDLL('user32')
u.FindWindowW.restype = ctypes.c_void_p
u.FindWindowW.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p]
window = lambda: u.FindWindowW('TkTopLevel', 'Backyard Football trainer')     # an error box has another class
assert not window(), 'close the trainer first'
fake = subprocess.Popen([sys.executable, os.path.join(here, 'fake_game.py'), '1'], stdout=subprocess.PIPE)
fake.stdout.readline()
exe = subprocess.Popen([os.path.abspath(sys.argv[1]), '--pid', str(fake.pid)])
try:
    end = time.time() + 40
    while not window() and time.time() < end:
        assert exe.poll() is None, f'closed with code {exe.returncode}'
        time.sleep(0.5)
    assert window(), 'no window'
    time.sleep(3)
    assert window() and exe.poll() is None, 'did not stay open'
    print('EXE OK')
finally:
    subprocess.run(['taskkill', '/f', '/t', '/pid', str(exe.pid)], capture_output=True)
    fake.kill()
