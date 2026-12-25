# MIT License
# Copyright (c) 2026 Quantrosoft Pte. Ltd.
#
# Permission is hereby granted, free of charge, to any person obtaining a copy
# of this software and associated documentation files (the "Software"), to deal
# in the Software without restriction, including without limitation the rights
# to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
# copies of the Software, and to permit persons to whom the Software is
# furnished to do so, subject to the following conditions:
#
# The above copyright notice and this permission notice shall be included in all
# copies or substantial portions of the Software.
#
# THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
# IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
# FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
# AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
# LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
# OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
# SOFTWARE.
"""[WINDOW-PROGRAMS] tkinter and customtkinter without a screen, for programs that trade from a window.

A widget keeps what the program puts into it - an entry's text, a variable's value, a list's choice - and gives it back, so the
settings its author wrote into the form are the ones it trades with. mainloop() does what a person at the window does once:
it ticks the boxes that allow trading, presses the button that connects or logs in, then the one that starts (their labels say
so, in several languages); then it runs what the program asked for with after(), at its time on the simulated clock, until the clock
ends or nothing is left to come. A question box is answered with yes, a file dialog with nothing.

An entry left empty answers with what the runner knows for the label in front of it (ASKED: a login, a market, lots). What a
text field or a message box shows is printed.

install(clock) puts the modules in place; `pressed` lists the labels that were pressed."""
from __future__ import annotations

import heapq
import importlib.machinery
import re
import sys
import types

from quantrolean_shims.quiet import Quiet

FIRST = re.compile(r"connect|log\s*in|sign\s*in|initiali[sz]e|conectar|verbinden|ba\u011flan|\u0627\u062a\u0635\u0627\u0644|k\u1ebft n\u1ed1i|\u043f\u043e\u0434\u043a\u043b\u044e\u0447|\u8fde\u63a5|\u9023\u63a5", re.I)
START = re.compile(r"\bstart|\brun\b|activate|enable|launch|auto\s*-?trad|begin|\bgo live|iniciar|comenzar|ligar|empezar|d\u00e9marrer|lancer|starten|avvia|ba\u015flat|mulai"
                   r"|\u0634\u0631\u0648\u0639|\u0641\u0639\u0627\u0644|b\u1eaft \u0111\u1ea7u|\u0437\u0430\u043f\u0443\u0441\u043a|\u0437\u0430\u043f\u0443\u0441\u0442|\u0441\u0442\u0430\u0440\u0442|\u5f00\u59cb|\u542f\u52a8|\u958b\u59cb", re.I)
NEVER = re.compile(r"stop|disconnect|deactivate|disable|back\s*-?test|\btest\b|report|optimi|train|config|setting|save|update|clear|close|delete|remove|detener|parar|\u062a\u0648\u0642\u0641|restart", re.I)
ALLOW = re.compile(r"auto\s*-?trad|enable trad|live trad|allow trad|activ|algo", re.I)
QUIET = ("pack grid place pack_forget grid_forget place_forget grid_remove grid_propagate pack_propagate columnconfigure rowconfigure grid_columnconfigure grid_rowconfigure "
         "title geometry resizable minsize maxsize iconbitmap iconphoto attributes wm_attributes protocol state withdraw deiconify iconify lift focus focus_set "
         "focus_force grab_set grab_release update update_idletasks bind bind_all unbind see yview xview yview_moveto tag_configure tag_config tag_add tag_remove "
         "tag_bind mark_set heading column add add_command add_cascade add_separator add_checkbutton add_tab select selection_set selection_clear tab "
         "set_default_color_theme set_appearance_mode set_widget_scaling start stop step create_text create_line create_rectangle create_oval coords itemconfig "
         "itemconfigure move transient overrideredirect option_add tk_setPalette theme_use map style bell clipboard_clear clipboard_append event_generate "
         "scan_mark scan_dragto image_create window_create wait_window wait_visibility eval_js post tk_popup center").split()

CLOCK: list = [None]
ASKED: list = [lambda name: None]
WIDGETS: list = []
LATER: list = []        # (moment, number, function, arguments)
STATE = {"number": 0, "pressed_until": 0}
pressed: list = []


class TclError(Exception):
    pass


class Variable:
    empty: object = ""

    def __init__(self, master=None, value=None, name=None):
        self._value, self._watch = self.empty if value is None else value, []

    def get(self):
        return self._value

    def set(self, value):
        self._value = value
        for f in list(self._watch):
            f("var", "", "write")

    def trace_add(self, mode, f):
        self._watch.append(f)
        return "trace"

    def trace(self, mode, f):
        return self.trace_add(mode, f)

    trace_variable = trace

    def trace_remove(self, *args):
        self._watch.clear()


class StringVar(Variable):
    def get(self):
        return str(self._value)


class IntVar(Variable):
    empty = 0

    def get(self):
        return int(float(self._value))


class DoubleVar(Variable):
    empty = 0.0

    def get(self):
        return float(self._value)


class BooleanVar(Variable):
    empty = False

    def get(self):
        return str(self._value).lower() in ("1", "true", "yes", "on")


class Widget:
    kind = "widget"

    def __init__(self, master=None, *args, **options):
        self.master, self._options, self._items, self._text = master, dict(options), {}, ""
        self.tk = Quiet("tk")
        WIDGETS.append(self)

    # ---- options
    def configure(self, cnf=None, **options):
        self._options.update(cnf if isinstance(cnf, dict) else {}, **options)       # a ttk.Style names a style first

    config = configure

    def cget(self, key):
        return self._options.get(key, "")

    def __getitem__(self, key):
        return self.cget(key)

    def __setitem__(self, key, value):
        self._options[key] = value

    # ---- content
    def _variable(self):
        return next((self._options[k] for k in ("textvariable", "variable") if isinstance(self._options.get(k), Variable)), None)

    def get(self, *args):
        v = self._variable()
        if v is not None:
            now = v.get()
            return self._asked() if now == "" and self.kind == "entry" else now
        if self.kind == "text":
            return self._text + ("\n" if not self._text.endswith("\n") else "")
        if self.kind in ("choice", "number") and not self._text:
            values = self._options.get("values") or ()
            return self._options.get("from_", 0) if self.kind == "number" and not values else str(values[0]) if self.kind == "choice" and self._options.get("_first") else ""
        if self.kind == "list":
            rows = list(self._items.values())
            return tuple(rows) if len(args) != 1 else rows[int(args[0])] if str(args[0]).isdigit() and int(args[0]) < len(rows) else ""
        if not self._text and self.kind == "entry":
            return self._asked()
        return self._text

    def _asked(self) -> str:
        """what the label in front of an empty entry asks for"""
        before = WIDGETS[:WIDGETS.index(self)] if self in WIDGETS else []
        name = str(self._options.get("placeholder_text") or "") or next((_label(w) for w in reversed(before[-6:]) if w.kind == "label"), "")
        known = ASKED[0](name) if name else None
        return "" if known is None else str(known)

    def set(self, *args):
        value = args[-1] if args else ""
        v = self._variable()
        if len(args) == 1 and v is not None:
            v.set(value)
        elif len(args) == 1:
            self._text = value

    def insert(self, *args, **options):
        if self.kind == "list" or "values" in options:
            STATE["number"] += 1
            key = str(options.get("iid") or f"I{STATE['number']:03d}")
            self._items[key] = options.get("values", args[-1] if args else "")
            return key
        text = str(args[1]) if len(args) > 1 else ""
        if self.kind == "text" and text.strip():
            print("[window]", text.strip()[:400])
        v = self._variable()
        old = str(v.get()) if v is not None else str(self._text)
        new = text + old if str(args[0]) in ("0", "0.0", "1.0") else old + text
        if v is not None:
            v.set(new)
        else:
            self._text = new[-200_000:]
        return None

    def delete(self, *args):
        for key in args:
            self._items.pop(key, None)
        if self.kind == "list" and args and str(args[-1]) in ("end", "END"):
            self._items.clear()
        elif self.kind != "list" and args and self.kind != "table":
            v = self._variable()
            if v is not None:
                v.set("")
            self._text = ""

    def current(self, index=None):
        values = list(self._options.get("values") or ())
        if index is None:
            now = self.get()
            return values.index(now) if now in values else -1
        if index < len(values):
            self.set(values[index])
        return None

    def get_children(self, *args):
        return tuple(self._items)

    def item(self, key, option=None, **options):
        if "values" in options:
            self._items[key] = options["values"]
        d = {"values": self._items.get(key, ()), "text": ""}
        return d.get(option) if option else d

    def exists(self, key):
        return key in self._items

    def size(self):
        return len(self._items)

    def index(self, *args):
        return 0

    def curselection(self):
        return ()

    def selection(self):
        return ()

    def winfo_children(self):
        return [w for w in WIDGETS if w.master is self]

    def winfo_exists(self):
        return self in WIDGETS

    def winfo_toplevel(self):
        w = self
        while isinstance(w.master, Widget):
            w = w.master
        return w

    def winfo_screenwidth(self):
        return 1920

    def winfo_screenheight(self):
        return 1080

    def winfo_width(self):
        return 1000

    def winfo_height(self):
        return 700

    def winfo_id(self):
        return 1

    # ---- what happens
    def select(self, *args):
        v = self._variable()
        if self.kind == "box" and v is not None:
            v.set(self._options.get("onvalue", 1))

    def invoke(self):
        f = self._options.get("command")
        return f() if callable(f) else None

    def after(self, ms, f=None, *args):
        if f is None:
            CLOCK[0].sleep(float(ms) / 1000)
            return None
        STATE["number"] += 1
        heapq.heappush(LATER, (CLOCK[0].now + max(0.0, float(0 if ms == "idle" else ms)) / 1000, STATE["number"], f, args))
        return f"after#{STATE['number']}"

    def after_idle(self, f, *args):
        return self.after(0, f, *args)

    def after_cancel(self, name):
        n = str(name).rpartition("#")[2]
        LATER[:] = [x for x in LATER if str(x[1]) != n]
        heapq.heapify(LATER)

    def destroy(self):
        for w in self.winfo_children():
            w.destroy()
        if self in WIDGETS:
            WIDGETS.remove(self)

    def quit(self):
        STATE["quit"] = True

    def mainloop(self, *args):
        STATE["shown"] = True
        press()
        clock = CLOCK[0]
        STATE["quit"] = False
        while clock.now < clock.end and not STATE["quit"]:
            if LATER and LATER[0][0] <= clock.now:
                _, _, f, a = heapq.heappop(LATER)
                f(*a)
                press()
            elif LATER:
                clock.sleep(LATER[0][0] - clock.now)
            elif clock.waiting or clock.running > 1:
                clock.sleep(1)
            else:
                return


def _quiet(name):
    def f(self, *args, **kwargs):
        return Quiet(name)
    f.__name__ = name
    return f


for _name in QUIET:
    if _name not in Widget.__dict__:
        setattr(Widget, _name, _quiet(_name))


def _label(w) -> str:
    v = w._options.get("textvariable")
    return str(v.get() if isinstance(v, Variable) else w._options.get("text") or "")


def press() -> None:
    """a person's part, once for every button that has come up"""
    new = WIDGETS[STATE["pressed_until"]:] if STATE["pressed_until"] <= len(WIDGETS) else []
    STATE["pressed_until"] = len(WIDGETS)
    for w in new:
        v = w._variable()
        if w.kind == "box" and ALLOW.search(_label(w)) and v is not None and not v.get():
            v.set(w._options.get("onvalue", 1))
            pressed.append(_label(w))
            w.invoke()
    for rx in (FIRST, START):
        for w in new:
            text = _label(w)
            if w.kind == "button" and w in WIDGETS and rx.search(text) and not NEVER.search(text) and text not in pressed and len(pressed) < 40:
                pressed.append(text)
                w.invoke()


def _class(name: str, kind: str, **more) -> type:
    return type(name, (Widget,), {"kind": kind, **more})


KINDS = {"Tk": "window", "Toplevel": "window", "Button": "button", "Checkbutton": "box", "Entry": "entry", "Spinbox": "number", "Scale": "number", "Combobox": "choice", "OptionMenu": "choice",
         "Text": "text", "ScrolledText": "text", "Listbox": "list", "Treeview": "table",
         "CTk": "window", "CTkToplevel": "window", "CTkButton": "button", "CTkCheckBox": "box", "CTkSwitch": "box", "CTkEntry": "entry", "CTkSlider": "number", "CTkComboBox": "choice",
         "CTkOptionMenu": "choice", "CTkSegmentedButton": "choice", "CTkTextbox": "text"}
FRAMES = ("Frame", "Label", "LabelFrame", "Labelframe", "Notebook", "PanedWindow", "Panedwindow", "Scrollbar", "Separator", "Progressbar", "Canvas", "Menu", "Menubutton", "Message", "Radiobutton",
          "Sizegrip", "Style", "PhotoImage", "BitmapImage", "Font", "CTkFrame", "CTkLabel", "CTkScrollableFrame", "CTkScrollbar", "CTkTabview", "CTkProgressBar", "CTkRadioButton",
          "CTkImage", "CTkFont", "CTkCanvas", "CTkInputDialog", "Widget", "Misc", "Wm", "Grid", "Pack", "Place", "BaseWidget")


def _tab(self, name="", **options):
    """a tab of a CTkTabview or a frame of a Notebook"""
    return self._items.setdefault(name, Widget(self)) if isinstance(name, str) else Quiet("tab")


CLASSES = {name: _class(name, kind) for name, kind in KINDS.items()}
CLASSES.update({name: _class(name, "label" if name in ("Label", "CTkLabel") else "frame") for name in FRAMES})
for _name in ("CTkTabview",):
    CLASSES[_name].add = CLASSES[_name].tab = _tab
for _name in ("CTkComboBox", "CTkOptionMenu", "CTkSegmentedButton"):       # they show their first value at once
    CLASSES[_name].get = lambda self: (lambda v, now: v.get() if v is not None and v.get() else now or str((list(self._options.get("values") or ()) or [""])[0]))(self._variable(), self._text)


def _module(name: str, **names) -> types.ModuleType:
    m = types.ModuleType(name)
    m.__path__ = []
    m.__spec__ = importlib.machinery.ModuleSpec(name, None, is_package=True)
    m.__dict__.update(CLASSES, TclError=TclError, Variable=Variable, StringVar=StringVar, IntVar=IntVar, DoubleVar=DoubleVar, BooleanVar=BooleanVar, TkVersion=8.6)
    m.__dict__.update(names)

    def missing(key):
        if key.startswith("__"):
            raise AttributeError(key)
        if key.isupper():
            return key.lower()          # END, LEFT, DISABLED ...
        return Quiet(f"{name}.{key}")

    m.__getattr__ = missing
    m.__all__ = [k for k in m.__dict__ if not k.startswith("_")] + ["END", "LEFT", "RIGHT", "TOP", "BOTTOM", "BOTH", "X", "Y", "N", "S", "E", "W", "NW", "NE", "SW", "SE", "NSEW", "EW", "NS", "CENTER",
                                                                   "WORD", "NONE", "NORMAL", "DISABLED", "ACTIVE", "HORIZONTAL", "VERTICAL", "RAISED", "SUNKEN", "FLAT", "GROOVE", "RIDGE",
                                                                   "SOLID", "INSERT", "YES", "NO", "BROWSE", "SINGLE", "MULTIPLE", "EXTENDED", "HIDDEN", "ALL", "ANCHOR"]
    return m


def install(clock=None) -> None:
    CLOCK[0] = clock
    if clock is not None and "tkinter" in sys.modules and getattr(sys.modules["tkinter"], "_ql_windows", False):
        return
    box = dict.fromkeys(("showinfo", "showwarning", "showerror"), lambda *a, **k: print("[window]", *(str(x)[:300] for x in a)) or "ok")
    box.update(dict.fromkeys(("askyesno", "askokcancel", "askretrycancel", "askyesnocancel"), lambda *a, **k: True), askquestion=lambda *a, **k: "yes")
    files = dict.fromkeys(("askopenfilename", "asksaveasfilename", "askdirectory"), lambda *a, **k: "")
    ask = dict.fromkeys(("askstring", "askinteger", "askfloat"), lambda *a, **k: k.get("initialvalue"))
    parts = {"ttk": {}, "messagebox": box, "scrolledtext": {}, "filedialog": files, "simpledialog": ask, "font": {}, "constants": {}}
    for root in ("tkinter", "customtkinter"):
        m = sys.modules[root] = _module(root, mainloop=lambda *a: next((w.mainloop() for w in list(WIDGETS) if w.kind == "window"), None))
        m._ql_windows = True
        for part, names in parts.items():
            if root == "tkinter" or part in ("filedialog",):
                sub = sys.modules[f"{root}.{part}"] = _module(f"{root}.{part}", **names)
                setattr(m, part, sub)
    sys.modules["customtkinter"].set_appearance_mode = sys.modules["customtkinter"].set_default_color_theme = lambda *a, **k: None
