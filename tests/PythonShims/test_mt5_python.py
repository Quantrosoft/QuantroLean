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
"""Programs that trade through the MetaTrader5 package: what the simulated terminal (terminal5.py) fills and shows at a
moment, against prices written down here, and how the runner starts, repeats and ends such programs on its clock."""
import calendar
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2] / "src" / "Shims" / "Python"
sys.path.insert(0, str(ROOT))
from quantrolean_shims import terminal5  # noqa: E402

utc = lambda s: calendar.timegm(time.strptime(s, "%Y-%m-%d %H:%M"))     # noqa: E731
T0 = utc("2026-01-05 07:00")        # a Monday, 09:00 on the terminal's clock


def check(name, got, want):
    same = abs(got - want) < 1e-6 if isinstance(want, float) else got == want
    if not same:
        raise SystemExit(f"FAIL {name}: {got!r}, expected {want!r}")


def write(folder, name, stamps, bid, spread):
    """bid: open high low close of every minute"""
    bid = np.asarray(bid, dtype=float)
    np.save(f"{folder}/{name}_t.npy", np.asarray(stamps, dtype=np.int64))
    np.save(f"{folder}/{name}_x.npy", np.hstack([bid, bid + spread]))
    np.save(f"{folder}/{name}_v.npy", np.full(len(bid), 10, dtype=np.int64))


def terminal(folder, rows, at=0):
    """a gold market of the given minutes and a terminal at the opening of minute `at`"""
    folder = tempfile.mkdtemp(dir=folder)
    write(folder, "XAUUSD", [T0 + 60 * i for i in range(len(rows))], rows, 0.2)
    term = terminal5.Terminal(folder)
    term.now = float(T0 + 7200 + 60 * at)
    return term, terminal5.module(term)


FLAT = [100, 100, 100, 100]
REQUEST = {"action": 1, "symbol": "XAUUSD", "volume": 0.1}


def fills(folder):
    # a stop loss is met at its price, at the opening when that lies beyond it
    term, mt5 = terminal(folder, [FLAT, [100, 101, 97, 99], FLAT])
    r = mt5.order_send({**REQUEST, "type": mt5.ORDER_TYPE_BUY, "sl": 98.0, "tp": 110.0})
    check("a purchase fills at the ask", (r.retcode, r.price), (mt5.TRADE_RETCODE_DONE, 100.2))
    term.advance(T0 + 7200 + 120)
    check("the stop loss", term.trades[0][4], 98.0)
    check("its loss: 0.1 lots of 100 ounces", round(term.trades[0][5], 6), -22.0)
    term, mt5 = terminal(folder, [FLAT, [97, 97.5, 96, 97], FLAT])
    mt5.order_send({**REQUEST, "type": mt5.ORDER_TYPE_BUY, "sl": 98.0})
    term.advance(T0 + 7200 + 120)
    check("a stop loss the market opened below", term.trades[0][4], 97.0)
    # both in one minute: the stop loss; the target of a sale is met by the ask
    term, mt5 = terminal(folder, [FLAT, [100, 103, 97, 100], FLAT])
    mt5.order_send({**REQUEST, "type": mt5.ORDER_TYPE_BUY, "sl": 98.0, "tp": 102.0})
    term.advance(T0 + 7200 + 120)
    check("both in one minute", term.trades[0][9], 4)
    term, mt5 = terminal(folder, [FLAT, [100, 100, 97.9, 98], [98, 98, 97.8, 98], FLAT])
    mt5.order_send({**REQUEST, "type": mt5.ORDER_TYPE_SELL, "tp": 98.0})
    term.advance(T0 + 7200 + 120)
    check("the bid alone does not reach the target of a sale", len(term.trades), 0)
    term.advance(T0 + 7200 + 180)
    check("the ask does", term.trades[0][4], 98.0)
    # a target the next minute opens beyond is met at the opening
    term, mt5 = terminal(folder, [FLAT, [105, 106, 104, 105], FLAT])
    mt5.order_send({**REQUEST, "type": mt5.ORDER_TYPE_BUY, "tp": 102.0})
    term.advance(T0 + 7200 + 120)
    check("a target the market opened above", term.trades[0][4], 105.0)
    # a purchase waiting above the market
    term, mt5 = terminal(folder, [FLAT, [100, 101.5, 100, 101], FLAT, FLAT])
    r = mt5.order_send({**REQUEST, "action": mt5.TRADE_ACTION_PENDING, "type": mt5.ORDER_TYPE_BUY_STOP, "price": 101.0, "sl": 99.0})
    check("it waits", (r.retcode, len(mt5.orders_get()), len(mt5.positions_get())), (mt5.TRADE_RETCODE_DONE, 1, 0))
    term.advance(T0 + 7200 + 120)
    check("it is filled at its price", mt5.positions_get()[0].price_open, 101.0)
    check("wrong side", mt5.order_send({**REQUEST, "action": 5, "type": mt5.ORDER_TYPE_BUY_STOP, "price": 99.0}).retcode, 10015)
    check("stops on the wrong side", mt5.order_send({**REQUEST, "type": 0, "sl": 105.0}).retcode, 10016)
    check("no such position", mt5.order_send({**REQUEST, "type": 1, "position": 5}).retcode, 10036)
    p = mt5.positions_get()[0]
    check("closed by its ticket", mt5.order_send({**REQUEST, "type": 1, "position": p.ticket}).price, 100.0)
    check("nothing left", (mt5.positions_total(), len(mt5.history_deals_get(0, term.now + 60))), (0, 2))


def drawdown(folder):
    term, mt5 = terminal(folder, [FLAT, [100, 100, 90, 100], FLAT])
    mt5.order_send({**REQUEST, "type": mt5.ORDER_TYPE_BUY})
    term.advance(T0 + 7200 + 120)
    check("the equity at the low of the minute", round(term.drawdown, 6), 102.0)


def large_volume(folder):
    term, mt5 = terminal(folder, [FLAT, FLAT, FLAT])
    check("a volume the account cannot carry", mt5.order_send({**REQUEST, "volume": 500.0, "type": 0}).retcode, mt5.TRADE_RETCODE_DONE)
    check("the account is a large one", term.first_balance, 10_000_000.0)
    term, mt5 = terminal(folder, [FLAT, FLAT, FLAT])
    mt5.order_send({**REQUEST, "type": 0})
    check("not once it has traded", mt5.order_send({**REQUEST, "volume": 500.0, "type": 0}).retcode, 10019)


def bars_of_the_moment(folder):
    rows = [[100 + i, 100.5 + i, 99.5 + i, 100.3 + i] for i in range(200)]
    term, mt5 = terminal(folder, rows, at=67)        # 10:07 on the terminal's clock, seven whole minutes of the hour
    r = mt5.copy_rates_from_pos("XAUUSD", mt5.TIMEFRAME_H1, 0, 5)
    check("the hours so far", len(r), 2)
    check("stamped with the terminal's hour", int(r["time"][-1]), utc("2026-01-05 10:00"))
    check("the present hour ends with the opening of its minute", [float(r[k][-1]) for k in ("open", "high", "low", "close")], [160.0, 167.0, 159.5, 167.0])
    check("the hour before is whole", [float(r[k][0]) for k in ("open", "high", "low", "close")], [100.0, 159.5, 99.5, 159.3])
    check("its ticks", int(r["tick_volume"][0]), 600)
    check("nothing after the moment", int(mt5.copy_rates_range("XAUUSD", mt5.TIMEFRAME_M1, 0, term.now + 86400)["time"][-1]), int(term.now))
    check("the tick", (mt5.symbol_info_tick("XAUUSD").bid, mt5.symbol_info_tick("XAUUSD").ask), (167.0, 167.2))
    check("a name with a broker's ending", mt5.symbol_info("XAUUSDm").digits, 2)
    # a day ends at 17:00 New York, in winter and in summer
    for day, open_at in (("2026-01-06", "2026-01-05 22:00"), ("2026-07-07", "2026-07-06 21:00")):
        check("the terminal's midnight", utc(open_at) + terminal5.ahead(utc(open_at)), utc(day + " 00:00"))


def run(folder, text, *more):
    out = tempfile.mkdtemp(dir=folder)
    page = Path(out) / "bot.py"
    page.write_text(text, encoding="utf-8", newline="")
    env = dict(os.environ, PYTHONPATH=str(ROOT))
    p = subprocess.run([sys.executable, "-X", "utf8", str(ROOT / "quantrolean_shims" / "run_mt5_python.py"), "--file", str(page), "--run-dir", out + "/run", "--quotes", folder,
                        "--start", "2026-01-05", "--end", "2026-01-07", "--trades", *more], env=env, capture_output=True, text=True, timeout=300, stdin=subprocess.DEVNULL, check=False)
    try:
        return json.loads(Path(out, "run", "result.json").read_text(encoding="utf-8"))
    except OSError:
        raise SystemExit(f"FAIL no result: {p.stderr[-800:]}") from None


HEAD = """import time
import MetaTrader5 as mt5
def buy():
    return mt5.order_send({"action": mt5.TRADE_ACTION_DEAL, "symbol": "XAUUSD", "volume": 0.1, "type": mt5.ORDER_TYPE_BUY, "price": mt5.symbol_info_tick("XAUUSD").ask})
"""
LOOP = HEAD + """
mt5.initialize()
seen = 0
while True:
    bar = mt5.copy_rates_from_pos("XAUUSD", mt5.TIMEFRAME_H1, 0, 2)[-1]["time"]
    if bar != seen:
        seen = bar
        for p in mt5.positions_get(symbol="XAUUSD"):
            mt5.Close("XAUUSD", ticket=p.ticket)
        buy()
    WAIT
"""
ONCE = HEAD + """
import os
mt5.initialize(login=int(os.getenv("MT5_LOGIN")))
mt5.copy_rates_from_pos("XAUUSD", mt5.TIMEFRAME_H4, 0, 2)
print(buy().retcode)
"""
CLASS = HEAD + """
class TradingBot:
    def __init__(self, symbol, lot):
        self.symbol, self.lot = symbol, lot
    def run(self):
        while mt5.copy_rates_from_pos(self.symbol, mt5.TIMEFRAME_H1, 0, 2) is not None:
            buy()
            time.sleep(3600)
"""
THREAD = HEAD + """
import threading
def work():
    while True:
        mt5.copy_rates_from_pos("XAUUSD", mt5.TIMEFRAME_H1, 0, 2)
        buy()
        time.sleep(6 * 3600)
threading.Thread(target=work, daemon=True).start()
"""
SWITCHED = HEAD + """
import argparse
import requests
DRY_RUN = True
CONFIG = {"live_trading": False}
p = argparse.ArgumentParser()
p.add_argument("--live", action="store_true")
p.add_argument("--once", action="store_true")
a = p.parse_args()
mt5.copy_rates_from_pos("XAUUSD", mt5.TIMEFRAME_H4, 0, 2)
sent = requests.post("https://api.telegram.org/bot0/sendMessage", json={"text": "up"}, timeout=5)
try:
    requests.get("https://example.com/news.json", timeout=5)
    news = True
except requests.RequestException:
    news = False
if a.live and not a.once and not DRY_RUN and CONFIG["live_trading"] and sent.json()["ok"] and not news:
    buy()
"""
WINDOW = HEAD + """
import threading
import tkinter as tk
from tkinter import messagebox, ttk
class App:
    def __init__(self, root):
        self.root, self.running = root, False
        tk.Label(root, text="Symbol").grid(row=0, column=0)
        self.symbol = tk.Entry(root)
        self.symbol.insert(0, "XAUUSD")
        tk.Label(root, text="Password:").pack()
        self.password = tk.Entry(root, show="*")
        self.frame = tk.StringVar(value="H1")
        ttk.Combobox(root, textvariable=self.frame, values=["M5", "H1"]).pack()
        self.auto = tk.BooleanVar(value=False)
        tk.Checkbutton(root, text="Enable auto trading", variable=self.auto).pack()
        self.log = tk.Text(root)
        tk.Button(root, text="Stop bot", command=self.stop).pack()
        tk.Button(root, text="Start bot", command=self.start).pack()
        self.beats = 0
        root.after(1000, self.beat)
    def beat(self):
        self.beats += 1
        self.root.after(3600 * 1000, self.beat)
    def stop(self):
        self.running = False
    def start(self):
        if messagebox.askyesno("Start", "Trade?") and self.password.get() and self.auto.get():
            self.running = True
            threading.Thread(target=self.work, daemon=True).start()
    def work(self):
        while self.running:
            mt5.copy_rates_from_pos(self.symbol.get(), getattr(mt5, "TIMEFRAME_" + self.frame.get()), 0, 2)
            if self.beats:
                buy()
                self.log.insert(tk.END, "bought")
            time.sleep(4 * 3600)
if __name__ == "__main__":
    root = tk.Tk()
    App(root)
    root.mainloop()
"""
WEB = HEAD + """
import asyncio
import threading
from contextlib import asynccontextmanager
from typing import Optional
import uvicorn
from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel
async def beat():
    while True:
        mt5.copy_rates_from_pos("XAUUSD", mt5.TIMEFRAME_H1, 0, 3)
        await asyncio.sleep(3600)
@asynccontextmanager
async def lifespan(app):
    task = asyncio.create_task(beat())
    yield
    task.cancel()
app = FastAPI(lifespan=lifespan)
class Start(BaseModel):
    symbol: str
    lots: float
    note: Optional[str] = None
def verify_token(authorization: str = Header(None)):
    if authorization != "Bearer mine":
        raise HTTPException(401)
@app.post("/api/bot/start", response_model=Start)
def start(s: Start, user=Depends(verify_token)):
    def loop():
        for _ in range(4):
            buy()
            time.sleep(7200)
    assert s.symbol == "XAUUSD" and s.lots == 0.1 and s.note is None
    threading.Thread(target=loop, daemon=True).start()
    return s
@app.post("/api/bot/stop")
@app.post("/api/backtest/run")
def other():
    raise RuntimeError("nobody asked for this")
if __name__ == "__main__":
    uvicorn.run("bot:app", host="0.0.0.0", port=8000)
"""
FLASK = HEAD + """
from flask import Flask, jsonify, request
app = Flask(__name__)
@app.route("/connect", methods=["POST"])
def connect():
    assert request.json["login"] == "12345678"
    return jsonify(ok=mt5.initialize())
@app.route("/start_bot")
def start_bot():
    buy()
    return "ok"
@app.route("/stop_bot")
def stop_bot():
    raise RuntimeError("nobody asked for this")
"""
QT = HEAD + """
import sys
from PyQt5.QtCore import Qt, QThread, QTimer, pyqtSignal
from PyQt5.QtWidgets import *
class Worker(QThread):
    bought = pyqtSignal(int, str)
    def __init__(self, symbol, lots):
        super().__init__()
        self.symbol, self.lots = symbol, lots
    def run(self):
        for n in range(3):
            mt5.copy_rates_from_pos(self.symbol, mt5.TIMEFRAME_H1, 0, 2)
            self.bought.emit(buy().retcode, str(self.lots))
            self.msleep(3_600_000)
class Main(QMainWindow):
    def __init__(self):
        super().__init__()
        form = QFormLayout()
        self.login = QLineEdit()
        form.addRow("Login:", self.login)
        self.symbol = QComboBox()
        self.symbol.addItems(["XAUUSD", "EURUSD"])
        self.lots = QDoubleSpinBox()
        self.lots.setRange(0.01, 5.0)
        self.lots.setValue(0.2)
        self.auto = QCheckBox("Enable auto trading")
        self.go, self.stop = QPushButton("Start Bot"), QPushButton("Stop Bot")
        self.go.clicked.connect(self.start)
        self.stop.clicked.connect(lambda: 1 / 0)
        self.table = QTableWidget(0, 2)
        self.label = QLabel("idle", alignment=Qt.AlignCenter)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(1000 * 1800)
        self.n = 0
    def tick(self):
        self.n += 1
    def start(self):
        if QMessageBox.question(self, "Start", "Sure?", QMessageBox.Yes | QMessageBox.No) == QMessageBox.Yes and self.auto.isChecked() and self.login.text():
            self.worker = Worker(self.symbol.currentText(), self.lots.value())
            self.worker.bought.connect(self.row)
            self.worker.finished.connect(self.done)
            self.worker.start()
    def row(self, code, lots):
        r = self.table.rowCount()
        self.table.insertRow(r)
        self.table.setItem(r, 1, QTableWidgetItem(lots))
    def done(self):
        if self.table.rowCount() == 3 and self.table.item(2, 1).text() == "0.2" and self.n == 5:
            buy()
        self.timer.stop()
app = QApplication(sys.argv)
w = Main()
w.show()
sys.exit(app.exec_())
"""
JOBS = HEAD + """
from datetime import datetime
import pytz
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.cron import CronTrigger
s, b, seen = BlockingScheduler(timezone=pytz.timezone("America/New_York")), BackgroundScheduler(), []
def job(name):
    seen.append(name + datetime.utcnow().strftime(" %H:%M"))
    if len(seen) == 7:
        assert seen == ["six 11:05", "ninety 11:30", "six 11:35", "ninety 13:00", "ninety 14:30", "open 14:30", "ninety 16:00"], seen
        buy()
        s.shutdown()
        b.shutdown()
b.add_job(job, "interval", minutes=90, args=["ninety"])
b.start()
s.add_job(job, CronTrigger(day_of_week="mon-fri", hour=9, minute=30), args=["open"])
s.add_job(job, "cron", hour="*/6", minute="5,35", args=["six"], id="six")
s.start()
"""
SETTINGS = HEAD + """
import json
import os
from pathlib import Path
from dotenv import load_dotenv
load_dotenv()
C = json.load(open("config/settings.json"))
D = json.loads((Path(__file__).resolve().parent.parent / "config" / "settings.json").read_text())
assert C == D
login = int(os.getenv("BROKER_LOGIN"))
for _ in range(3):
    mt5.copy_rates_from_pos(C["symbol"], mt5.TIMEFRAME_H1, 0, 2)
    if not C["risk"]["dry_run"] and os.environ["LOTS"] == "0.3" and login == 12345678:
        buy()
    time.sleep(3600)
while True:
    time.sleep(3600)
"""


def programs(folder):
    stamps = [utc("2026-01-04 23:00") + 60 * i for i in range(3 * 1440)]
    price = 100 + np.arange(len(stamps)) * 0.001
    write(folder, "XAUUSD", stamps, np.stack([price, price + 0.01, price - 0.01, price + 0.001], axis=1), 0.2)
    first = utc("2026-01-05 10:00")
    for name, wait in (("a sleep", "time.sleep(20)"), ("no sleep", "pass")):
        r = run(folder, LOOP.replace("WAIT", wait))
        got = r["results"][0]
        check(f"a loop with {name}: status", (r["status"], r["until"]), ("ok", "2026-01-07 00:00"))
        check(f"a loop with {name}: one purchase an hour", (got["orders"] >= 2 * 38, got["trades"], got["open_at_end"]), (True, 38, 1))      # 10:00 to 00:00, the last look
        check(f"a loop with {name}: the first trade in UTC", got["trade_list"][0][:2], [first - 7200.0, first - 3600.0])
        check(f"a loop with {name}: bought at the ask", got["trade_list"][0][3], round(float(price[stamps.index(first - 7200)]) + 0.2, 10))
    r = run(folder, ONCE)
    check("[RUN-AGAIN] a program that looks once", (r["again_every"], r["runs"], r["results"][0]["open_at_end"]), (14400, 10, 10))
    check("[ASKED-ENV]", r["environment"], ["MT5_LOGIN"])
    r = run(folder, CLASS)
    check("[MAIN-CALL] a class that only is there", (r["called"], r["results"][0]["open_at_end"]), ("TradingBot.run", 39))
    r = run(folder, THREAD)
    check("a thread that outlives its program", r["results"][0]["open_at_end"], 7)
    r = run(folder, SWITCHED)
    check("[LIVE-SWITCH] [MESSAGES]", (r["source_steps"], r["results"][0]["open_at_end"]), (["live-switch"], 10))
    data = Path(folder) / "data"
    blobs = {"config/settings.json": b'{"symbol": "XAUUSD",\n          "risk": {\n            "dry_run": true}}', ".env": b"BROKER_LOGIN=your_login\nLOTS=0.3\n"}
    for body in blobs.values():
        blob = hashlib.sha1(body).hexdigest()
        (data / "blobs" / blob[:2]).mkdir(parents=True, exist_ok=True)
        (data / "blobs" / blob[:2] / blob).write_bytes(body)
    (data / "bots").mkdir()
    (data / "bots" / (hashlib.sha256(SETTINGS.encode()).hexdigest() + ".json")).write_text(
        json.dumps({"path": "src/bot.py", "files": {p: hashlib.sha1(b).hexdigest() for p, b in blobs.items()}}))
    r = run(folder, SETTINGS, "--data", str(data))
    check("[SETTINGS-FILES]", (r.get("main_error"), r["settings"], r["results"][0]["open_at_end"], list(r["results"][0]["asked"])),
          (None, ["config/settings.json", ".env"], 3, ["XAUUSD H1"]))
    r = run(folder, WINDOW)
    check("[WINDOW-PROGRAMS]", (r["pressed"], r["results"][0]["open_at_end"], list(r["results"][0]["asked"])), (["Enable auto trading", "Start bot"], 9, ["XAUUSD H1"]))
    r = run(folder, QT)
    check("[WINDOW-PROGRAMS] Qt", (r["pressed"], r.get("main_error"), r["results"][0]["open_at_end"], list(r["results"][0]["asked"])), (["Enable auto trading", "Start Bot"], None, 4, ["XAUUSD H1"]))
    r = run(folder, WEB)
    check("[WEB-PROGRAMS] FastAPI", (r["requests"], r["results"][0]["open_at_end"], list(r["results"][0]["asked"])), ([["POST", "/api/bot/start", 200]], 4, ["XAUUSD H1"]))
    r = run(folder, FLASK)
    check("[WEB-PROGRAMS] Flask", (r["requests"], r["results"][0]["open_at_end"]), ([["POST", "/connect", 200], ["GET", "/start_bot", 200]], 1))
    r = run(folder, JOBS)
    check("[SCHEDULED-JOBS]", (r.get("main_error"), r["results"][0]["open_at_end"]), (None, 1))
    r = run(folder, HEAD)
    check("a file without a start", r["status"], "no_strategy")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        for test in (fills, drawdown, large_volume, bars_of_the_moment, programs):
            place = os.path.join(tmp, test.__name__)
            os.mkdir(place)
            test(place)
            print("ok", test.__name__, flush=True)
    print("PASS")
