"""Windows XP look for the trainer, drawn with plain tkinter. Nothing here touches the game."""
import ctypes, math
import tkinter as tk
from tkinter import ttk

FONT, SMALL, BOLD = ('Tahoma', -12), ('Tahoma', -11), ('Tahoma', -12, 'bold')
TITLE_FONT = ('Trebuchet MS', -14, 'bold')
FRAME, NAVY, LINK = '#0A3BD6', '#0A246A', '#215DC6'
PANE, BOX = ('#7BA2E7', '#6375D6'), '#D6DFF7'
TITLE_H, EDGE = 30, 4
TITLE_STOPS = ((0, '#0997FF'), (.08, '#0053EE'), (.4, '#0050EE'), (.88, '#0066FF'), (.94, '#0066FF'), (1, '#003DD7'))
TASK_STOPS = ((0, '#3168D5'), (.08, '#4993E6'), (.2, '#245DD7'), (.85, '#2663E0'), (1, '#1941A5'))
# kind: (gradient, border, text colour, glow when the mouse is over it)
BUTTONS = {
    'plain': (((0, '#FFFFFF'), (.8, '#ECEBE5'), (1, '#D6D0C5')), '#003C74', '#000000', '#F8B330'),
    'green': (((0, '#A9E89A'), (.15, '#5CC44E'), (.55, '#37A42C'), (1, '#2A8420')), '#1C5E14', '#FFFFFF', '#E4FFB0'),
    'blue': (((0, '#A9C9FF'), (.15, '#5A90F2'), (.55, '#2F66DE'), (1, '#1F4BB8')), '#0F2F86', '#FFFFFF', '#CFE4FF'),
    'red': (((0, '#F3A08C'), (.2, '#E5633F'), (.7, '#D8431C'), (1, '#B5300F')), '#FFFFFF', '#FFFFFF', '#FFD9C8'),
    'title': (((0, '#8FB4FF'), (.2, '#3F78F0'), (.7, '#2A5FE0'), (1, '#1C49BE')), '#FFFFFF', '#FFFFFF', '#CFE4FF'),
}


def rgb(c):
    return tuple(int(c[i:i + 2], 16) for i in (1, 3, 5))


def mix(a, b, t):
    return '#%02X%02X%02X' % tuple(round(x + (y - x) * t) for x, y in zip(rgb(a), rgb(b)))


def shade(stops, t):
    """Colour at position t (0-1) of a gradient."""
    for (p, a), (q, b) in zip(stops, stops[1:]):
        if t <= q:
            return mix(a, b, (t - p) / (q - p))
    return stops[-1][1]


def gradient(c, x0, y0, x1, y1, stops):
    for y in range(y0, y1):
        c.create_line(x0, y, x1, y, fill=shade(stops, (y - y0) / max(1, y1 - y0 - 1)))


def bigger(font, f):
    """A (family, size, style...) font, f times the size."""
    return (font[0], -max(1, int(-int(font[1]) * f)), *font[2:])


def layout(c):
    """How every item on a canvas is drawn at normal size: {item: (type, coords, line width, font, wrap width)}."""
    out = {}
    for i in c.find_all():
        kind = c.type(i)
        text = kind == 'text'
        out[i] = (kind, c.coords(i), 0 if kind in ('text', 'image', 'window') else float(c.itemcget(i, 'width')),
                  c.tk.splitlist(c.itemcget(i, 'font')) if text else None, int(c.itemcget(i, 'width')) if text else 0)
    return out


def fit(c, f, items=None):
    """Redraw the canvas f times as big as in items (default: as it is now)."""
    if f == 1 and items is None:
        return
    for i, (kind, at, width, font, wrap) in (items or layout(c)).items():
        if kind == 'line' and len(at) == 4 and width == 1 and (at[0] == at[2]) != (at[1] == at[3]) and f != 1:
            # one row or column of pixels, often part of a gradient: leave no gaps
            across = 0 if at[0] == at[2] else 1
            at = [(v + .5 * (n % 2 == across)) * f for n, v in enumerate(at)]
            width = math.ceil(f) + 1 if f > 1 else 1
        else:
            at, width = [v * f for v in at], max(1, round(width * f))
        c.coords(i, *at)
        if kind == 'text':
            c.itemconfigure(i, font=bigger(font, f), width=round(wrap * f))
        elif kind not in ('image', 'window'):
            c.itemconfigure(i, width=width)


class CanvasText:
    """Text drawn on a canvas that reads and writes like a Label: t['text']."""
    def __init__(self, canvas, x, y, text='', **kw):
        self.c, self.value = canvas, text
        self.item = canvas.create_text(x, y, text=text, **kw)

    def __getitem__(self, key):
        return self.value

    def __setitem__(self, key, value):
        if value != self.value:
            self.value = value
            self.c.itemconfigure(self.item, text=value)


class Zoomed(tk.Canvas):
    """A control that draws itself in show(), at normal size, and can be made bigger or smaller."""
    f = 1

    def zoom(self, f):
        if f != self.f:
            self.normal = getattr(self, 'normal', None) or (int(self['width']), int(self['height']))
            self.f = f
            self.configure(width=round(self.normal[0] * f), height=round(self.normal[1] * f))
            self.show()


class Button(Zoomed):
    def __init__(self, master, text, command, w, h=21, kind='plain', behind=BOX, font=FONT, focus=True):
        super().__init__(master, width=w, height=h, bg=behind, highlightthickness=0, bd=0, takefocus=focus)
        self.args, self.command = (text, w, h, kind, font), command
        self.over = self.down = False
        for event, over, down in (('<Enter>', True, None), ('<Leave>', False, None), ('<ButtonPress-1>', None, True)):
            self.bind(event, lambda e, o=over, d=down: self.show(o, d))
        self.bind('<ButtonRelease-1>', self.release)
        for key in ('<space>', '<Return>'):
            self.bind(key, lambda e: self.invoke())
        for event in ('<FocusIn>', '<FocusOut>'):
            self.bind(event, lambda e: self.show())
        self.show()

    def show(self, over=None, down=None):
        self.over = self.over if over is None else over
        self.down = self.down if down is None else down
        text, w, h, kind, font = self.args
        stops, border, fg, glow = BUTTONS[kind]
        pressed = self.down and self.over
        if pressed:
            stops = tuple((p, mix(c, '#000000', .14)) for p, c in stops)
        self.delete('all')
        for y in range(1, h - 1):
            x = 1 if 1 < y < h - 2 else 2
            self.create_line(x, y, w - x, y, fill=shade(stops, y / h))
        if self.over and not pressed:
            self.create_rectangle(1, 1, w - 2, h - 2, outline=glow)
            self.create_rectangle(2, 2, w - 3, h - 3, outline=glow)
        self.create_line(2, 0, w - 3, 0, w - 1, 2, w - 1, h - 3, w - 3, h - 1, 2, h - 1, 0, h - 3, 0, 2, 2, 0, fill=border)
        x, y = w // 2 + pressed, h // 2 + pressed
        if text in ('+', '-', 'x', '_'):       # crisp symbols instead of letters
            r = 4 if h > 18 else 3
            lines = {'+': ((x - r, y, x + r + 1, y), (x, y - r, x, y + r + 1)), '-': ((x - r, y, x + r + 1, y),),
                     'x': ((x - r, y - r, x + r + 1, y + r + 1), (x - r, y + r, x + r + 1, y - r - 1)),
                     '_': ((x - r - 1, y + r, x + 3, y + r),)}[text]
            for line in lines:
                self.create_line(*line, fill=fg, width=2)
        else:
            if kind == 'green':
                self.create_text(x + 1, y + 1, text=text, font=font, fill='#1C5E14')
            self.create_text(x, y, text=text, font=font, fill=fg)
        if self.focus_get_safe() is self:
            self.create_rectangle(3, 3, w - 4, h - 4, outline=fg, dash=(1, 1))
        fit(self, self.f)

    def focus_get_safe(self):
        try:
            return self.focus_get()
        except KeyError:                       # focus is in a combobox list
            return None

    def release(self, e):
        go = self.down and 0 <= e.x < self.winfo_width() and 0 <= e.y < self.winfo_height()
        self.show(down=False)
        if go:
            self.invoke()

    def invoke(self):
        self.command()


class Check(Zoomed):
    """XP check box tied to a BooleanVar."""
    def __init__(self, master, text, var, w, behind=BOX):
        super().__init__(master, width=w, height=20, bg=behind, highlightthickness=0, bd=0, takefocus=True)
        self.text, self.var, self.over = text, var, False
        var.trace_add('write', lambda *a: self.show())
        self.bind('<Button-1>', lambda e: self.flip())
        self.bind('<space>', lambda e: self.flip())
        self.bind('<Enter>', lambda e: self.show(True))
        self.bind('<Leave>', lambda e: self.show(False))
        for event in ('<FocusIn>', '<FocusOut>'):
            self.bind(event, lambda e: self.show())
        self.show()

    def flip(self):
        self.var.set(not self.var.get())

    def show(self, over=None):
        self.over = self.over if over is None else over
        self.delete('all')
        for y in range(4, 16):
            self.create_line(2, y, 14, y, fill=mix('#DCDCD7', '#FFFFFF', (y - 4) / 11))
        if self.over:
            self.create_rectangle(3, 5, 12, 14, outline='#F8B330', width=2)
        self.create_rectangle(1, 3, 13, 15, outline='#1C5180')
        if self.var.get():
            for d in range(3):
                self.create_line(4, 8 + d, 6, 10 + d, 11, 5 + d, fill='#21A121')
        focused = self.focus_displayof() is self if self.winfo_ismapped() else False
        self.create_text(20, 10, text=self.text, anchor='w', font=FONT, fill=LINK if self.over or focused else NAVY)
        fit(self, self.f)


class Meter(Zoomed):
    """XP progress bar showing a text variable from 0 to top as green blocks."""
    top = 100

    def __init__(self, master, var, w=86):
        super().__init__(master, width=w, height=15, bg='#FFFFFF', highlightthickness=0, bd=0)
        self.var, self.w = var, w
        var.trace_add('write', lambda *a: self.show())
        self.show()

    def show(self):
        self.delete('all')
        self.create_rectangle(0, 0, self.w - 1, 14, outline='#686868')
        text = self.var.get().strip()
        v = min(self.top, int(text)) if text.isascii() and text.isdigit() else 0
        end = 3 + round((self.w - 6) * v / self.top)
        stops = ((0, '#C4F3C4'), (.45, '#2BD32B'), (.6, '#2BD32B'), (1, '#B4EFB4'))
        for y in range(3, 12):
            self.create_line(3, y, end, y, fill=shade(stops, (y - 3) / 8))
        for x in range(9, end, 8):             # gaps between the blocks
            self.create_rectangle(x, 3, min(x + 2, end), 12, fill='#FFFFFF', outline='')
        fit(self, self.f)


class Arrows(Zoomed):
    """The up and down arrows of a Number."""
    def show(self):
        self.delete('all')
        for y, s in ((0, -1), (9, 1)):
            self.create_rectangle(1, y, 14, y + 7, fill='#C2D3FB', outline='#9EB6EE')
            m = y + 4
            at = (5, m - s, 8, m + 2 * s, 11, m - s) if s > 0 else (5, m + 1, 8, m - 2, 11, m + 1)
            self.create_line(*at, fill='#4D6185', width=1)
        fit(self, self.f)


class Number(tk.Frame):
    """Text box with XP up/down arrows, 0 to top."""
    top = 100

    def __init__(self, master, var):
        super().__init__(master, bg='#7F9DB9')
        self.var = var
        e = tk.Entry(self, textvariable=var, width=4, font=FONT, bd=0, justify='right', bg='#FFFFFF', fg='#000000')
        e.pack(side='left', padx=(1, 0), pady=1, ipady=1, fill='y')
        c = Arrows(self, width=15, height=17, bg='#FFFFFF', highlightthickness=0, bd=0)
        c.pack(side='left', padx=(0, 1), pady=1)
        c.show()
        self.entry, self.arrows = e, c
        for event in ('<Button-1>', '<Double-Button-1>'):
            c.bind(event, lambda ev: self.step(1 if ev.y < 9 * c.f else -1))
        e.bind('<Up>', lambda ev: self.step(1))
        e.bind('<Down>', lambda ev: self.step(-1))
        e.bind('<FocusIn>', lambda ev: e.select_range(0, 'end'))

    def zoom(self, f):
        self.entry.configure(font=bigger(FONT, f))
        self.arrows.zoom(f)

    def step(self, change):
        try:
            self.var.set(str(max(0, min(self.top, int(self.var.get()) + change))))
        except ValueError:
            pass


class Window:
    """An XP window: blue title bar, rounded top corners, one canvas (self.c) to draw on.
    Draw everything at normal size. Dragging an edge or a corner scales the whole window."""
    SMALLEST, BIGGEST, GRIP = .75, 3, 16

    def __init__(self, win, title, w, h, stats_icon=False):
        self.win, self.w, self.h = win, w, h
        win.title(title)
        win.withdraw()
        win.overrideredirect(True)
        win.attributes('-topmost', True)
        self.c = c = tk.Canvas(win, width=w, height=h, bg=FRAME, highlightthickness=0, bd=0)
        c.place(x=0, y=0)                      # stays put while you resize
        gradient(c, 0, 0, w, TITLE_H, TITLE_STOPS)
        football(c, 17, 15, 8)
        c.create_text(32, 16, text=title, anchor='w', font=TITLE_FONT, fill='#0F1089')
        c.create_text(31, 15, text=title, anchor='w', font=TITLE_FONT, fill='#FFFFFF')
        c.bind('<ButtonPress-1>', self.grab)
        c.bind('<B1-Motion>', self.drag)
        c.bind('<ButtonRelease-1>', self.let_go)
        c.bind('<Motion>', self.point)
        self.held = self.sizing = self.items = self.waiting = self.photo = None
        self.f, self.widgets, self.pictures = 1, [], []
        self.resized = lambda: None            # called when you finish resizing
        self.place(Button(c, 'x', win.destroy, 21, 21, 'red', '#0058F0', focus=False), w - 26, 5)

    def place(self, widget, x, y, **kw):
        self.widgets.append((widget, self.c.create_window(x, y, window=widget, anchor='nw', **kw)))
        return widget

    def picture(self, x, y, pixels):
        """Show the result of field()."""
        image = picture(pixels, 1)
        self.pictures.append([self.c.create_image(x, y, image=image, anchor='nw'), pixels, image])

    def edge(self, e):
        """Which edges the mouse is on: '' or one or two of 'n', 's', 'w' and 'e'."""
        w, h, near, grip = self.c.winfo_width(), self.c.winfo_height(), max(EDGE, EDGE * self.f), self.GRIP * self.f
        if e.x >= w - grip and e.y >= h - grip:
            return 'se'
        up, down, left, right = e.y < near, e.y >= h - near, e.x < near, e.x >= w - near
        if up or down:                         # near the end of an edge counts as the corner
            left, right = e.x < grip, e.x >= w - grip
        elif left or right:
            up, down = e.y < grip, e.y >= h - grip
        return 'n' * up + 's' * down + 'w' * left + 'e' * right

    def point(self, e):
        look = {'se': 'size_nw_se', 'nw': 'size_nw_se', 'sw': 'size_ne_sw', 'ne': 'size_ne_sw',
                'n': 'size_ns', 's': 'size_ns', 'w': 'size_we', 'e': 'size_we'}.get(self.edge(e), '')
        if str(self.c['cursor']) != look:
            self.c.configure(cursor=look)

    def grab(self, e):
        side, win = self.edge(e), self.win
        self.sizing = side and (side, e.x_root, e.y_root, win.winfo_x(), win.winfo_y(), win.winfo_width(), win.winfo_height())
        self.held = (e.x, e.y) if not side and e.y < TITLE_H * self.f else None

    def drag(self, e):
        if self.held:
            self.win.geometry(f'+{e.x_root - self.held[0]}+{e.y_root - self.held[1]}')
        elif self.sizing:
            side, x0, y0, x, y, w, h = self.sizing
            wide = (w + (e.x_root - x0) * (-1 if 'w' in side else 1)) / self.w
            high = (h + (e.y_root - y0) * (-1 if 'n' in side else 1)) / self.h
            f = max(wide, high) if len(side) == 2 else high if side in 'ns' else wide
            first, self.waiting = not self.waiting, (f, x + w if 'w' in side else None, y + h if 'n' in side else None)
            if first:                          # several moves may arrive before the next redraw
                self.win.after(10, self.catch_up)

    def catch_up(self):
        """While you drag, stretch a picture of the window. Redrawing it each time would be too slow."""
        if self.waiting and self.sizing:
            self.photo = self.photo or Photo(self.win, self.hwnd())
            f, *corner = self.waiting
            self.waiting, self.last = None, (f, *corner)
            self.move(self.limit(f), *corner)
            self.photo.draw()

    def let_go(self, e):
        if self.sizing:
            self.catch_up()
            self.sizing = None
            if self.photo:
                self.resize(*self.last)
                self.photo.close()
                self.photo = None
                self.resized()
        self.held = None

    def limit(self, f):
        win = self.win
        return max(self.SMALLEST, min(self.BIGGEST, win.winfo_screenwidth() / self.w, win.winfo_screenheight() / self.h, f))

    def move(self, f, right=None, bottom=None):
        """Give the window the size for f. right, bottom: keep that edge there instead of the left or top one."""
        win, w, h = self.win, round(self.w * f), round(self.h * f)
        win.geometry(f'{w}x{h}+{win.winfo_x() if right is None else right - w}+{win.winfo_y() if bottom is None else bottom - h}')
        win.update_idletasks()                 # first, or cutting the corners cancels the move
        self.round_corners(f)

    def resize(self, f, right=None, bottom=None):
        """Scale the window and redraw everything sharp."""
        win, c, f = self.win, self.c, self.limit(f)
        if win.winfo_ismapped():
            self.move(f, right, bottom)
        if f == self.f:
            return
        self.items = self.items or layout(c)
        self.f = f
        w, h = round(self.w * f), round(self.h * f)
        c.configure(width=w, height=h)
        fit(c, f, self.items)
        for widget, item in self.widgets:
            if hasattr(widget, 'zoom'):
                widget.zoom(f)
            else:
                zoom_combobox(widget, f)
                c.itemconfigure(item, width=round(widget.normal * f))
        for p in self.pictures:
            image = picture(p[1], f)
            c.itemconfigure(p[0], image=image)
            p[2] = image
        win.update_idletasks()

    def hwnd(self):
        return int(self.win.wm_frame(), 16)

    def minimize(self):
        ctypes.windll.user32.ShowWindow(ctypes.c_void_p(self.hwnd()), 6)

    def show(self, x, y, taskbar=False):
        """Put the window on screen. taskbar=True gives it a taskbar button."""
        win = self.win
        win.geometry(f'{round(self.w * self.f)}x{round(self.h * self.f)}+{x}+{y}')
        win.update_idletasks()
        u, h = ctypes.windll.user32, ctypes.c_void_p(self.hwnd())
        if taskbar:
            u.SetWindowLongW(h, -20, (u.GetWindowLongW(h, -20) | 0x40000) & ~0x80)
        self.round_corners(self.f)
        win.deiconify()
        win.lift()

    def round_corners(self, f):
        g, w, h, r = ctypes.windll.gdi32, round(self.w * f), round(self.h * f), round(14 * f)
        g.CreateRoundRectRgn.restype = ctypes.c_void_p
        region = g.CreateRoundRectRgn(0, 0, w + 1, h + r + 6, r, r)
        ctypes.windll.user32.SetWindowRgn(ctypes.c_void_p(self.hwnd()), ctypes.c_void_p(region), True)

    def pane(self, y0, y1):
        """Lavender-blue side-pane background between the window edges."""
        gradient(self.c, EDGE, y0, self.w - EDGE, y1, ((0, PANE[0]), (1, PANE[1])))

    def group(self, x, y, w, h, title):
        """XP task-pane box. Content starts 25 pixels below y."""
        c = self.c
        for i in range(w):
            inset = {0: 2, 1: 1, w - 2: 1, w - 1: 2}.get(i, 0)
            c.create_line(x + i, y + inset, x + i, y + 25, fill=mix('#FFFFFF', '#C6D3F7', i / w))
        c.create_rectangle(x, y + 25, x + w - 1, y + h - 1, fill=BOX, outline='#FFFFFF')
        c.create_text(x + 10, y + 13, text=title, anchor='w', font=BOLD, fill=LINK)

    def taskbar(self, y, h):
        gradient(self.c, 0, y, self.w, y + h, TASK_STOPS)
        for i in range(3):                     # the corner you can drag
            for j in range(3 - i):
                gx, gy = self.w - 5 - 4 * i, y + h - 5 - 4 * j
                self.c.create_rectangle(gx + 1, gy + 1, gx + 2, gy + 2, fill='#123A94', outline='')
                self.c.create_rectangle(gx, gy, gx + 1, gy + 1, fill='#CFE0FF', outline='#CFE0FF')


class Photo:
    """A picture of a window, laid over it and stretched to fit."""
    def __init__(self, win, hwnd):
        self.u, self.g = u, g = ctypes.WinDLL('user32'), ctypes.WinDLL('gdi32')
        P, I = ctypes.c_void_p, ctypes.c_int
        for f, back, *args in ((u.GetDC, P, P), (u.ReleaseDC, I, P, P), (u.PrintWindow, I, P, P, I), (g.CreateCompatibleDC, P, P),
                               (g.CreateCompatibleBitmap, P, P, I, I), (g.SelectObject, P, P, P), (g.DeleteObject, I, P), (g.DeleteDC, I, P),
                               (g.SetStretchBltMode, I, P, I), (g.SetBrushOrgEx, I, P, I, I, P),
                               (g.StretchBlt, I, P, I, I, I, I, P, I, I, I, I, ctypes.c_uint)):
            f.restype, f.argtypes = back, args
        self.w, self.h = win.winfo_width(), win.winfo_height()
        screen = u.GetDC(None)
        self.dc, self.bitmap = g.CreateCompatibleDC(screen), g.CreateCompatibleBitmap(screen, self.w, self.h)
        u.ReleaseDC(None, screen)
        self.old = g.SelectObject(self.dc, self.bitmap)
        u.PrintWindow(hwnd, self.dc, 2)        # 2: with everything inside it
        self.cover = tk.Frame(win, bg='', bd=0)       # no background of its own, so it does not flicker
        self.cover.place(x=0, y=0, relwidth=1, relheight=1)
        self.cover.bind('<Expose>', lambda e: self.draw())
        win.update_idletasks()

    def draw(self):
        g, at = self.g, self.cover.winfo_id()
        dc = self.u.GetDC(at)
        g.SetStretchBltMode(dc, 4)             # smooth
        g.SetBrushOrgEx(dc, 0, 0, None)
        g.StretchBlt(dc, 0, 0, self.cover.winfo_width(), self.cover.winfo_height(), self.dc, 0, 0, self.w, self.h, 0xCC0020)
        self.u.ReleaseDC(at, dc)

    def close(self):
        self.cover.destroy()
        self.g.SelectObject(self.dc, self.old)
        self.g.DeleteObject(self.bitmap)
        self.g.DeleteDC(self.dc)


def football(c, x, y, r):
    c.create_polygon(x - r - 2, y, x - r // 2, y - r * .7, x + r // 2, y - r * .7, x + r + 2, y, x + r // 2, y + r * .7,
                     x - r // 2, y + r * .7, smooth=True, fill='#8A4B22', outline='#4E2A12')
    c.create_line(x - 4, y, x + 5, y, fill='#FFFFFF')
    for dx in (-3, 0, 3):
        c.create_line(x + dx, y - 2, x + dx, y + 3, fill='#FFFFFF')


def icon(size=32):
    """Football picture for the taskbar button."""
    img, r = tk.PhotoImage(width=size, height=size), size / 2 - 1
    for y in range(size):
        for x in range(size):
            dx, dy = x - size / 2 + .5, y - size / 2 + .5
            edge = r * .62 * (1 - (dx / r) ** 2)
            if abs(dx) <= r and abs(dy) <= edge:
                lace = (abs(dy) < 1 and abs(dx) < 7) or (abs(dy) < 3 and int(dx + 20) % 4 == 0 and abs(dx) < 7)
                img.put('#FFFFFF' if lace else '#4E2A12' if abs(dy) > edge - 1.2 else '#8A4B22', (x, y))
    return img


def field(w, h):
    """Blue sky, clouds and green hills, in the spirit of the XP wallpaper. Returns rows of pixels."""
    puffs = [(.10, .22, 42, 9), (.16, .15, 30, 10), (.22, .24, 34, 7), (.52, .10, 40, 7), (.58, .15, 48, 6),
             (.86, .20, 44, 9), (.92, .13, 30, 10), (.80, .26, 30, 6)]
    rows = []
    far = [h * (.66 - .10 * math.sin(x / w * 3.6 + 2.6)) for x in range(w)]
    near = [h * (.80 - .16 * math.sin(x / w * 3.1 + .1)) for x in range(w)]
    for y in range(h):
        sky, row = mix('#2E7BE8', '#B9DCFF', min(1, y / (h * .7))), []
        for x in range(w):
            cloud = sum(math.exp(-((x - px * w) / rx) ** 2 * 2 - ((y - py * h) / ry) ** 2 * 2) for px, py, rx, ry in puffs) if y < h / 2 else 0
            c = mix(sky, '#FFFFFF', min(1, cloud) * .92)
            for line, top, low in ((far, '#8FD14A', '#5BAA2C'), (near, '#6CC431', '#2F8A1B')):
                a = min(1, max(0, y - line[x]))
                if a:
                    c = mix(c, mix(top, low, min(1, (y - line[x]) / (h * .4))), a)
            row.append(bytes(rgb(c)))
        rows.append(row)
    return rows


def picture(rows, f):
    """Rows of pixels as an image, f times as big."""
    w, h = round(len(rows[0]) * f), round(len(rows) * f)
    across = [min(len(rows[0]) - 1, int(x / f)) for x in range(w)]
    made = [b''.join([row[x] for x in across]) for row in rows]
    return tk.PhotoImage(data=b'P6 %d %d 255\n' % (w, h) + b''.join(made[min(len(rows) - 1, int(y / f))] for y in range(h)))


def style_combobox(root):
    s = ttk.Style(root)
    s.theme_use('clam')
    s.configure('XP.TCombobox', arrowcolor='#4D6185', background='#C2D3FB', bordercolor='#7F9DB9', lightcolor='#FFFFFF',
                darkcolor='#FFFFFF', foreground='#000000', arrowsize=13, padding=2)
    s.map('XP.TCombobox', fieldbackground=[('readonly', '#FFFFFF')], background=[('active', '#DCE6FF')],
          selectbackground=[('readonly', '#316AC5')], selectforeground=[('readonly', '#FFFFFF')])
    for k, v in (('background', '#FFFFFF'), ('foreground', '#000000'), ('selectBackground', '#316AC5'), ('selectForeground', '#FFFFFF'), ('font', '{Tahoma} -12')):
        root.option_add('*TCombobox*Listbox.' + k, v)


def zoom_combobox(box, f):
    if not hasattr(box, 'normal'):
        box.update_idletasks()
        box.normal = box.winfo_reqwidth()
    font = bigger(FONT, f)
    box.configure(font=font)
    ttk.Style(box).configure('XP.TCombobox', arrowsize=round(13 * f))
    box.tk.call(box.tk.call('ttk::combobox::PopdownWindow', box) + '.f.l', 'configure', '-font', font)
