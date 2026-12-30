"""Test stand-in: lays out memory the way the game's engine does. argv: tag array ids (0/1)"""
import ctypes, json, os, struct, sys, time
tag = 0x33539000 if sys.argv[1:] == ['1'] else 0
S = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'signatures.json')))
k = ctypes.WinDLL('kernel32')
k.VirtualAlloc.restype = ctypes.c_void_p
k.VirtualAlloc.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_uint, ctypes.c_uint]
def alloc(n):
    for hint in range(0x20000000, 0x60000000, 0x1000000):
        p = k.VirtualAlloc(hint, n, 0x3000, 4)
        if p: return p
put = lambda a, b: ctypes.memmove(a, b, len(b))
g, tab, heap = alloc(4096), alloc(65536), alloc(65536)
def var(n, v): put(g + n * 4, struct.pack('<i', v))
def array(i, off, shape, data):
    put(heap + off, struct.pack('<5i', *shape)); put(tab + i * 4, struct.pack('<I', heap + off)); put(heap + off + 28, data)
    return i | tag
for n, v in S['const'].items(): var(int(n), v)
rows = bytearray(156 * 24)
for p in range(1, 156):
    for c in range(1, 15): rows[p * 24 + c] = 20 + (p * 7 + c * 5) % 60          # made-up ratings
    for c, x in zip(S['columns'], S['rows'].get(str(p), [0] * 6)): rows[p * 24 + c] = x
shape = (3, 0, 23, 0, 155)
var(324, array(60, 0x100, shape, bytes(rows)))                 # the game's spare copy comes first
var(292, array(50, 0x2000, shape, bytes(rows)))
teams = [[0] * 41 for _ in range(17)]
teams[0][13:20] = [25, 20, 24, 147, 9, 1, 2]; teams[5][13:20] = [31, 32, 33, 58, 59, 60, 61]
var(319, array(51, 0x4000, (5, 0, 40, 0, 16), struct.pack('<697h', *sum(teams, []))))
b1 = array(70, 0x5000, (5, 0, 2, 0, 48), bytes(294)); b2 = array(71, 0x5400, (5, 0, 2, 0, 48), bytes(294))
def team(way, control, row, score, book):
    t = [0] * 24
    t[2], t[11], t[12], t[14], t[23] = way, control, row, score, book
    return t
var(333, array(52, 0x5800, (6, 1, 24, 1, 2), struct.pack('<48i', *team(1, 1, 0, 7, b1), *team(-1, 2, 5, 14, b2))))
# 1st and 20 on your own 20, first quarter, choosing a play
for n, v in {307: 0, 308: 5, 2: 3, 317: 4, 318: 6, 330: 900, 411: 1, 381: 3100, 384: 5100, 385: 2000, 383: 1, 386: 0,
             473: 0, 472: 1, 414: 1, 415: 2}.items(): var(n, v)
print('ready', flush=True)
time.sleep(300)
