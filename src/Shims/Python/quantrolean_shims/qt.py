# MIT License
#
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
"""[WINDOW-PROGRAMS] The same as windows.py for programs drawn with Qt (PyQt5, PyQt6, PySide2, PySide6), without a screen.

Widgets keep what the program puts into them and give it back; signals call what was connected to them; a QTimer fires and
a QThread runs on the simulated clock. exec() does what a person at the window does once (windows.press: connect, then
start) and then runs what is due. Everything that only draws answers with nothing."""
from __future__ import annotations

import importlib.machinery
import sys
import threading
import types

from quantrolean_shims import windows
from quantrolean_shims.quiet import Quiet

ROOTS = ("PyQt5", "PyQt6", "PySide2", "PySide6")
YES, NO, OK, CANCEL = 16384, 65536, 1024, 4194304


class Bound:
    """a signal of one object"""

    def __init__(self):
        self._calls = []

    def connect(self, f, *kind):
        self._calls.append(f)
        return f

    def disconnect(self, f=None):
        self._calls = [g for g in self._calls if f is not None and g != f]

    def emit(self, *args):
        for f in list(self._calls):
            if isinstance(f, Bound):
                f.emit(*args)
                continue
            code = getattr(f, "__code__", None)
            if code is not None and not code.co_flags & 4:      # Qt hands a function no more than it takes
                most = code.co_argcount - (1 if isinstance(f, types.MethodType) else 0)
                f(*args[:most])
            else:
                f(*args) if not isinstance(f, types.BuiltinMethodType) else f()

    __call__ = emit

    def __getitem__(self, kind):
        return self


class Signal:
    """pyqtSignal(...) in a class: one Bound for each object"""

    def __init__(self, *types_, **options):
        self._name = f"_ql_signal_{id(self)}"

    def __set_name__(self, owner, name):
        self._name = f"_ql_signal_{name}"

    def __get__(self, it, owner=None):
        return self if it is None else it.__dict__.setdefault(self._name, Bound())


def slot(*args, **options):
    return lambda f: f


class Meta(type):
    """QLineEdit.Password, QDateTime.currentDateTime()"""

    def __getattr__(cls, name):
        if name.startswith("_"):
            raise AttributeError(name)
        return Quiet(name)


class Object(windows.Widget, metaclass=Meta):
    kind = "object"
    destroyed = Signal()

    def __init__(self, *args, **options):
        master = next((a for a in args if isinstance(a, windows.Widget)), options.pop("parent", None))
        super().__init__(master)
        text = next((a for a in args if isinstance(a, str)), None)
        if text is not None:
            self._options["text"] = text
        for name, value in options.items():     # PySide: QPushButton(text="Start", clicked=self.start)
            mine = getattr(type(self), name, None)
            if isinstance(mine, Signal):
                getattr(self, name).connect(value)
            else:
                self._options[name] = value

    def __getattr__(self, name):
        if name.startswith("__") or name.startswith("_ql"):
            raise AttributeError(name)
        return Quiet(name)

    # ---- text
    def text(self):
        return str(self._options.get("text", ""))

    def setText(self, text):
        self._options["text"] = str(text)

    setTitle = setWindowTitle = setText

    def parent(self):
        return self.master

    def setParent(self, master):
        self.master = master

    def setObjectName(self, name):
        self._options["object"] = name

    def objectName(self):
        return self._options.get("object", "")

    def show(self):
        pass

    showMaximized = showFullScreen = showNormal = raise_ = activateWindow = hide = repaint = show

    def close(self):
        return True

    def isVisible(self):
        return True

    def isEnabled(self):
        return self._options.get("enabled", True)

    def setEnabled(self, on):
        self._options["enabled"] = bool(on)

    def setDisabled(self, off):
        self._options["enabled"] = not off

    def width(self):
        return 1000

    def height(self):
        return 700

    def count(self):
        return len(self._items)

    def deleteLater(self):
        self.destroy()

    def addRow(self, name=None, widget=None):
        """a form's label belongs to the field beside it"""
        if isinstance(name, Object):
            name = name.text()
        if isinstance(widget, Object) and isinstance(name, str):
            widget._options.setdefault("placeholder_text", name)


class Button(Object):
    kind = "button"
    clicked, pressed, released, toggled, triggered = Signal(), Signal(), Signal(), Signal(), Signal()

    def invoke(self):
        for s in (self.pressed, self.clicked, self.released, self.triggered):
            s.emit(False)

    click = trigger = animateClick = invoke

    def setChecked(self, on):
        self._options["on"] = bool(on)
        self.toggled.emit(bool(on))

    def isChecked(self):
        return self._options.get("on", False)


class Box(Object):
    kind = "box"
    stateChanged, toggled, clicked = Signal(), Signal(), Signal()

    def __init__(self, *args, **options):
        super().__init__(*args, **options)
        self._options["variable"] = windows.BooleanVar()

    def isChecked(self):
        return self._options["variable"].get()

    def checkState(self):
        return 2 if self.isChecked() else 0

    def setChecked(self, on):
        before = self.isChecked()
        self._options["variable"].set(bool(on))
        if before != bool(on):
            self.invoke()

    def setCheckState(self, state):
        self.setChecked(state != 0)

    def invoke(self):
        on = self.isChecked()
        self.stateChanged.emit(2 if on else 0)
        self.toggled.emit(on)
        self.clicked.emit(on)


class Line(Object):
    kind = "entry"
    textChanged, textEdited, returnPressed, editingFinished = Signal(), Signal(), Signal(), Signal()

    def __init__(self, *args, **options):
        super().__init__(*args, **options)
        self._text = self._options.pop("text", "")

    def text(self):
        return self._text or self._asked()

    def setText(self, text):
        self._text = str(text)
        self.textChanged.emit(self._text)

    def setPlaceholderText(self, text):
        self._options["placeholder_text"] = text

    def clear(self):
        self._text = ""


class Text(Object):
    kind = "text"
    textChanged = Signal()

    def append(self, text):
        if str(text).strip():
            print("[window]", str(text).strip()[:400])
        self._text = (self._text + str(text) + "\n")[-200_000:]

    appendPlainText = insertPlainText = appendHtml = insertHtml = append

    def setText(self, text):
        self._text = ""
        self.append(text)

    setPlainText = setHtml = setMarkdown = setText

    def toPlainText(self):
        return self._text

    toHtml = text = toPlainText

    def clear(self):
        self._text = ""


class Choice(Object):
    kind = "choice"
    currentIndexChanged, currentTextChanged, activated = Signal(), Signal(), Signal()

    def __init__(self, *args, **options):
        super().__init__(*args, **options)
        self._rows, self._at = [], -1

    def addItem(self, *args):
        words = [a for a in args if isinstance(a, str)]
        self._rows.append((words[0] if words else str(args[0]), args[-1] if len(args) > 1 else None))
        if self._at < 0:
            self._at = 0

    def addItems(self, names):
        for n in names:
            self.addItem(str(n))

    def insertItem(self, at, name, data=None):
        self._rows.insert(at, (name, data))
        self._at = max(self._at, 0)

    def clear(self):
        self._rows, self._at = [], -1

    def count(self):
        return len(self._rows)

    def currentText(self):
        return self._rows[self._at][0] if 0 <= self._at < len(self._rows) else ""

    def currentData(self, *role):
        return self._rows[self._at][1] if 0 <= self._at < len(self._rows) else None

    def currentIndex(self):
        return self._at

    def itemText(self, i):
        return self._rows[i][0] if 0 <= i < len(self._rows) else ""

    def itemData(self, i, *role):
        return self._rows[i][1] if 0 <= i < len(self._rows) else None

    def findText(self, name, *how):
        return next((i for i, (n, _) in enumerate(self._rows) if n == name), -1)

    def findData(self, data, *how):
        return next((i for i, (_, d) in enumerate(self._rows) if d == data), -1)

    def setCurrentIndex(self, i):
        if i != self._at and i < len(self._rows):
            self._at = i
            self.currentIndexChanged.emit(i)
            self.currentTextChanged.emit(self.currentText())

    def setCurrentText(self, name):
        i = self.findText(name)
        if i >= 0:
            self.setCurrentIndex(i)
        elif self._options.get("editable"):
            self.addItem(name)
            self.setCurrentIndex(len(self._rows) - 1)

    setEditText = setCurrentText

    def setEditable(self, on):
        self._options["editable"] = on


class Number(Object):
    kind = "number"
    valueChanged, editingFinished, sliderMoved, sliderReleased = Signal(), Signal(), Signal(), Signal()
    one = int

    def __init__(self, *args, **options):
        super().__init__(*args, **options)
        self._low, self._high, self._now = 0, 99 if self.one is int else 99.99, 0

    def value(self):
        return self.one(min(max(self._now, self._low), self._high))

    def setValue(self, value):
        before = self.value()
        self._now = value
        if self.value() != before:
            self.valueChanged.emit(self.value())

    def setRange(self, low, high):
        self._low, self._high = low, high

    def setMinimum(self, low):
        self._low, self._high = low, max(low, self._high)

    def setMaximum(self, high):
        self._high, self._low = high, min(high, self._low)

    def minimum(self):
        return self._low

    def maximum(self):
        return self._high

    def text(self):
        return str(self.value())

    def setDecimals(self, n):
        self._options["decimals"] = n


class Table(Object):
    kind = "table"
    cellClicked, itemSelectionChanged, itemClicked, itemDoubleClicked, itemChanged = Signal(), Signal(), Signal(), Signal(), Signal()

    def __init__(self, *args, **options):
        super().__init__(*args, **options)
        sizes = [a for a in args if isinstance(a, int)]
        self._size, self._cells = (sizes + [0, 0])[:2], {}

    def rowCount(self):
        return self._size[0]

    def columnCount(self):
        return self._size[1]

    def setRowCount(self, n):
        self._size[0] = n
        self._cells = {k: v for k, v in self._cells.items() if k[0] < n}

    def setColumnCount(self, n):
        self._size[1] = n

    def insertRow(self, at):
        self._cells = {(r + (r >= at), c): v for (r, c), v in self._cells.items()}
        self._size[0] += 1

    def removeRow(self, at):
        self._cells = {(r - (r > at), c): v for (r, c), v in self._cells.items() if r != at}
        self._size[0] = max(self._size[0] - 1, 0)

    def setItem(self, r, c, item):
        self._cells[r, c] = item

    setCellWidget = setItem

    def item(self, r, c=0):
        return self._cells.get((r, c))

    cellWidget = item

    def clearContents(self):
        self._cells = {}

    def clear(self):
        self._cells = {}

    def addItem(self, item):        # a QListWidget
        self._cells[self._size[0], 0] = item if isinstance(item, Object) else Object(str(item))
        self._size[0] += 1

    def addItems(self, items):
        for i in items:
            self.addItem(i)

    def count(self):
        return self._size[0]

    def selectedItems(self):
        return []

    def currentRow(self):
        return -1

    def currentItem(self):
        return None


class Window(Object):
    kind = "window"
    accepted, rejected, finished = Signal(), Signal(), Signal()

    def exec(self, *args):
        windows.press()
        return 1

    exec_ = exec

    def accept(self):
        self.accepted.emit()

    def reject(self):
        self.rejected.emit()

    def result(self):
        return 1

    Accepted, Rejected = 1, 0
    DialogCode = types.SimpleNamespace(Accepted=1, Rejected=0)


class Application(Object):
    here: list = []
    aboutToQuit = Signal()

    def __init__(self, *args, **options):
        super().__init__()
        Application.here[:] = [self]

    @staticmethod
    def instance():
        return Application.here[0] if Application.here else None

    @staticmethod
    def processEvents(*args):
        pass

    @staticmethod
    def quit(*args):
        windows.STATE["quit"] = True

    exit = quit

    @staticmethod
    def exec(*args):
        windows.Widget().mainloop()
        return 0

    exec_ = exec


class Timer(Object):
    timeout = Signal()

    def __init__(self, *args, **options):
        super().__init__(*args, **options)
        self._every, self._once, self._mine = 0, False, None

    def setInterval(self, ms):
        self._every = ms

    def interval(self):
        return self._every

    def setSingleShot(self, on):
        self._once = bool(on)

    def start(self, ms=None):
        self.stop()
        self._every = self._every if ms is None else ms
        self._mine = self.after(self._every, self._due)

    def _due(self):
        self._mine = None if self._once else self.after(max(self._every, 1), self._due)
        self.timeout.emit()

    def stop(self):
        if self._mine:
            self.after_cancel(self._mine)
        self._mine = None

    def isActive(self):
        return self._mine is not None

    @staticmethod
    def singleShot(ms, *args):
        f = args[-1]
        windows.Widget().after(ms, f.emit if isinstance(f, Bound) else f)


class Thread(Object):
    started, finished = Signal(), Signal()

    def run(self):
        pass        # its own event loop: what was moved there is called through `started`

    def start(self, *priority):
        if self.isRunning():
            return

        def go():
            self.started.emit()
            self.run()
            self.finished.emit()
        self.__dict__["_ql_thread"] = threading.Thread(target=go, daemon=True)
        self.__dict__["_ql_stop"] = False
        self._ql_thread.start()

    def isRunning(self):
        t = self.__dict__.get("_ql_thread")
        return t is not None and t.is_alive()

    def isFinished(self):
        return "_ql_thread" in self.__dict__ and not self.isRunning()

    def wait(self, ms=None):
        if self.isRunning() and threading.current_thread() is not self._ql_thread:
            self._ql_thread.join(None if ms is None or not isinstance(ms, (int, float)) else ms / 1000)
        return not self.isRunning()

    def requestInterruption(self):
        self.__dict__["_ql_stop"] = True

    def isInterruptionRequested(self):
        return self.__dict__.get("_ql_stop", False)

    @staticmethod
    def sleep(seconds):
        windows.CLOCK[0].sleep(seconds)

    @staticmethod
    def msleep(ms):
        windows.CLOCK[0].sleep(ms / 1000)

    @staticmethod
    def currentThread():
        return Quiet("thread")


class Pool(Object):
    @staticmethod
    def globalInstance():
        return Pool()

    def start(self, work, *priority):
        threading.Thread(target=work.run if hasattr(work, "run") else work, daemon=True).start()

    def maxThreadCount(self):
        return 4

    def activeThreadCount(self):
        return 0

    def waitForDone(self, *ms):
        return True


class Message(Window):
    Yes, No, Ok, Cancel = YES, NO, OK, CANCEL
    StandardButton = types.SimpleNamespace(Yes=YES, No=NO, Ok=OK, Cancel=CANCEL, Close=2097152, Save=2048, Discard=8388608, Apply=33554432, YesToAll=32768)
    Icon = ButtonRole = Quiet("icon")
    Information = Warning = Critical = Question = Quiet("icon")

    def exec(self, *args):
        print("[window]", self.text()[:300])
        return YES if self._options.get("buttons", 0) & YES else OK

    exec_ = exec

    def setStandardButtons(self, buttons):
        self._options["buttons"] = buttons if isinstance(buttons, int) else 0

    @staticmethod
    def question(*args, **options):
        return YES

    @staticmethod
    def _tell(*args, **options):
        print("[window]", *(str(a)[:300] for a in args if isinstance(a, str)))
        return OK

    information = warning = critical = about = _tell


class Ask(Window):
    @staticmethod
    def getText(parent=None, title="", label="", *args, **options):
        known = windows.ASKED[0](str(label)) or windows.ASKED[0](str(title))
        return (str(known), True) if known is not None else (str(options.get("text", "")), True)

    @staticmethod
    def getInt(parent=None, title="", label="", value=0, *args, **options):
        return value, True

    getDouble = getInt

    @staticmethod
    def getItem(parent=None, title="", label="", items=(), current=0, *args, **options):
        return (items[current] if items else ""), True


class Files(Window):
    getOpenFileName = getSaveFileName = staticmethod(lambda *a, **k: ("", ""))
    getOpenFileNames = staticmethod(lambda *a, **k: ([], ""))
    getExistingDirectory = staticmethod(lambda *a, **k: "")


class Settings(Object):
    kept: dict = {}

    def value(self, key, default=None, type=None):      # noqa: A002 - Qt's own name for it
        v = Settings.kept.get(key, default)
        return type(v) if type is not None and v is not None else v

    def setValue(self, key, value):
        Settings.kept[key] = value

    def contains(self, key):
        return key in Settings.kept

    def allKeys(self):
        return list(Settings.kept)


KNOWN = {"QObject": Object, "QWidget": Window, "QMainWindow": Window, "QDialog": Window, "QApplication": Application, "QCoreApplication": Application, "QGuiApplication": Application,
         "QPushButton": Button, "QToolButton": Button, "QAction": Button, "QCommandLinkButton": Button, "QCheckBox": Box, "QRadioButton": Box, "QLineEdit": Line,
         "QTextEdit": Text, "QPlainTextEdit": Text, "QTextBrowser": Text, "QComboBox": Choice, "QSpinBox": Number, "QSlider": Number, "QDial": Number,
         "QDoubleSpinBox": Meta("Real", (Number,), {"one": float}), "QTableWidget": Table, "QListWidget": Table, "QTimer": Timer, "QThread": Thread, "QThreadPool": Pool,
         "QMessageBox": Message, "QInputDialog": Ask, "QFileDialog": Files, "QSettings": Settings, "QLabel": Meta("Label", (Object,), {"kind": "label"}),
         "pyqtSignal": Signal, "Signal": Signal, "pyqtSlot": slot, "Slot": slot, "pyqtProperty": property, "Property": property, "pyqtBoundSignal": Bound, "SignalInstance": Bound}
MADE: dict = {}


def _name(module: str, name: str):
    if name.startswith("__"):
        raise AttributeError(name)
    if name in KNOWN:
        return KNOWN[name]
    if name.startswith("Q") and name[1:2].isupper():        # QFrame, QVBoxLayout, QFont ...
        return MADE.setdefault(name, Meta(name, (Object,), {}))
    return Quiet(name)      # Qt.AlignCenter


def install() -> None:
    for root in ROOTS:
        for part in ("", ".QtWidgets", ".QtCore", ".QtGui", ".QtNetwork", ".QtCharts", ".QtChart", ".QtSvg", ".QtSvgWidgets", ".QtWebEngineWidgets", ".QtWebEngineCore", ".QtWebChannel",
                     ".QtMultimedia", ".QtPrintSupport", ".QtSql", ".QtTest", ".uic", ".QtUiTools", ".QtOpenGL", ".QtOpenGLWidgets"):
            m = types.ModuleType(root + part)
            m.__path__, m.__all__ = [], sorted(KNOWN) + ["Qt"] + ["QFrame", "QGroupBox", "QVBoxLayout", "QHBoxLayout", "QGridLayout", "QFormLayout", "QTabWidget", "QSplitter", "QScrollArea",
                                                                  "QStatusBar", "QMenuBar", "QMenu", "QToolBar", "QHeaderView", "QTableWidgetItem", "QListWidgetItem", "QProgressBar", "QStackedWidget",
                                                                  "QSizePolicy", "QSpacerItem", "QFont", "QColor", "QIcon", "QPixmap", "QPalette", "QBrush", "QPen", "QPainter", "QRunnable", "QDate",
                                                                  "QTime", "QDateTime", "QSize", "QPoint", "QRect", "QUrl", "QEvent", "QMutex", "QEventLoop", "QSystemTrayIcon", "QCompleter"]
            m.__spec__ = importlib.machinery.ModuleSpec(m.__name__, None, is_package=True)
            m.__getattr__ = lambda name, module=m.__name__: _name(module, name)
            sys.modules[m.__name__] = m
            if part:
                setattr(sys.modules[root], part[1:], m)
