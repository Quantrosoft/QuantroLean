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
"""The names of QSTrader that strategies use, on an engine of our own, in the package's two forms:

- events: a strategy gets one bar event after the other (calculate_signals), puts SignalEvents into the queue, a position sizer and a
  risk manager make orders of them; put together by Backtest or TradingSession. Prices and money are whole numbers there
  (PriceParser: ten millionths of a unit).
- weights: an alpha model answers a time with a weight for each asset, BacktestTradingSession rebalances to them once, every day,
  every week or at the end of a month.

[NEXT-OPEN] An order is made of a bar's close and filled at the open of that market's next bar that begins later. The package's older form books it
at the close the signal was made of.
[ALL-BARS] The dates of a script do not cut the prices: it gets every bar there is; the time between start_dt and burn_in_dt stays.
[KNOWN-ONLY] A data handler answers with nothing later than the time the session has reached.
SOURCE[0](name, seconds) gives the bars, RUNS holds what ran."""
from __future__ import annotations

import datetime as dt_
import math
import queue
import sys
import types
from collections import deque

import numpy as np
import pandas as pd

DAY = 86400
SOURCE = [None]
RUNS: list = []
MAX_RUNS = [4]
STOP_AT = [lambda: False]
MULTIPLIER = 10_000_000


class Stopped(Exception):
    """the run's time or its number of runs is used up"""


class Rows:
    """one market: epochs, times, prices, volumes and the divisor that made them prices of a share"""

    def __init__(self, name, seconds):
        self.epochs, self.times, self.o, self.h, self.l, self.c, self.v, self.scale = SOURCE[0](name, seconds)
        self.at = {e: i for i, e in enumerate(self.epochs)}


class Book:
    """what one run did: fills, the equity at every time and the worst inside it"""

    def __init__(self, cash: float, kind: str):
        if len(RUNS) >= MAX_RUNS[0]:
            raise Stopped("enough runs of one file")
        self.first_cash, self.kind, self.fills, self.scale, self.stamps, self.values, self.worst, self.timeframe = float(cash), kind, [], {}, [], [], [], "1d"
        self.finished, self.strategy = False, ""
        RUNS.append(self)

    def mark(self, epoch, value, worst):
        if self.stamps and self.stamps[-1] == epoch:
            self.values[-1], self.worst[-1] = value, min(self.worst[-1], worst)
        else:
            self.stamps.append(epoch)
            self.values.append(value)
            self.worst.append(worst)


# --- events ------------------------------------------------------------------------------------------------------------------------

class PriceParser:
    PRICE_MULTIPLIER = MULTIPLIER

    @staticmethod
    def parse(price):
        return int(round(float(price) * MULTIPLIER))

    string_to_int = float_to_int = parse

    @staticmethod
    def display(price, places=2):
        return round(price / MULTIPLIER, places)


class _Types(dict):
    def __getattr__(self, name):
        try:
            return self[name]
        except KeyError:
            raise AttributeError(name) from None


class _Type:
    def __init__(self, name, value):
        self.name, self.value = name, value

    def __repr__(self):
        return f"EventType.{self.name}"


EventType = _Types({n: _Type(n, i + 1) for i, n in enumerate(("TICK", "BAR", "SIGNAL", "ORDER", "FILL", "SENTIMENT"))})


class Event:
    type = None

    @property
    def typename(self):
        return self.type.name


class TickEvent(Event):
    type = EventType.TICK

    def __init__(self, ticker, time, bid, ask):
        self.ticker, self.time, self.bid, self.ask = ticker, time, bid, ask


class BarEvent(Event):
    type = EventType.BAR

    def __init__(self, ticker, time, period, open_price, high_price, low_price, close_price, volume, adj_close_price=None):
        self.ticker, self.time, self.period = ticker, time, period
        self.open_price, self.high_price, self.low_price, self.close_price, self.volume = open_price, high_price, low_price, close_price, volume
        self.adj_close_price = adj_close_price
        self.period_readable = {60: "1min", 300: "5min", 900: "15min", 1800: "30min", 3600: "1hr", DAY: "1D"}.get(period, f"{period}sec")


class SignalEvent(Event):
    type = EventType.SIGNAL

    def __init__(self, ticker, action, suggested_quantity=None):
        self.ticker, self.action, self.suggested_quantity = ticker, action, suggested_quantity


class OrderEvent(Event):
    type = EventType.ORDER

    def __init__(self, ticker, action, quantity):
        self.ticker, self.action, self.quantity = ticker, action, quantity

    def print_order(self):
        print(f"Order: Ticker={self.ticker}, Action={self.action}, Quantity={self.quantity}")


class FillEvent(Event):
    type = EventType.FILL

    def __init__(self, timestamp, ticker, action, quantity, exchange, price, commission):
        self.timestamp, self.ticker, self.action, self.quantity = timestamp, ticker, action, quantity
        self.exchange, self.price, self.commission = exchange, price, commission


class SentimentEvent(Event):
    type = EventType.SENTIMENT

    def __init__(self, timestamp, ticker, sentiment):
        self.timestamp, self.ticker, self.sentiment = timestamp, ticker, sentiment


class SuggestedOrder:
    def __init__(self, ticker, action, quantity=0):
        self.ticker, self.action, self.quantity = ticker, action, quantity


class Position:
    """a position in whole numbers of money; `quantity` and `net` carry the sign"""

    def __init__(self, action, ticker, init_quantity, init_price, init_commission=0, bid=None, ask=None):
        self.action, self.ticker, self.init_price, self.init_commission = action, ticker, init_price, init_commission
        self.quantity = self.net = self.buys = self.sells = 0
        self.total_bot = self.total_sld = self.total_commission = self.realised_pnl = 0
        self.avg_price = self.avg_bot = self.avg_sld = self.market_value = self.unrealised_pnl = self.cost_basis = 0
        self.price = init_price
        self.transact_shares(action, init_quantity, init_price, init_commission)

    def transact_shares(self, action, quantity, price, commission=0):
        self.total_commission += commission
        if action == "BOT":
            self.avg_bot = (self.avg_bot * self.buys + price * quantity) / (self.buys + quantity) if quantity else self.avg_bot
            self.buys += quantity
            self.total_bot = self.buys * self.avg_bot
        else:
            self.avg_sld = (self.avg_sld * self.sells + price * quantity) / (self.sells + quantity) if quantity else self.avg_sld
            self.sells += quantity
            self.total_sld = self.sells * self.avg_sld
        self.net = self.quantity = self.buys - self.sells
        self.net_total = self.total_sld - self.total_bot
        self.net_incl_comm = self.net_total - self.total_commission
        self.avg_price = self.avg_bot if self.net > 0 else self.avg_sld
        self.cost_basis = self.net * self.avg_price
        self.update_market_value(price, price)

    def update_market_value(self, bid, ask):
        self.price = (bid + ask) / 2
        self.market_value = self.net * self.price
        self.unrealised_pnl = self.market_value - self.cost_basis
        self.realised_pnl = self.market_value + self.net_incl_comm - self.unrealised_pnl


class Portfolio:
    def __init__(self, price_handler, cash):
        self.price_handler, self.init_cash, self.cur_cash, self.equity = price_handler, cash, cash, cash
        self.positions, self.closed_positions, self.realised_pnl, self.unrealised_pnl = {}, [], 0, 0

    def _update_portfolio(self):
        for t, p in self.positions.items():
            x = self.price_handler.last(t)
            p.update_market_value(x, x)
        self.unrealised_pnl = sum(p.unrealised_pnl for p in self.positions.values())
        self.equity = self.cur_cash + sum(p.market_value for p in self.positions.values())

    def transact_position(self, action, ticker, quantity, price, commission=0):
        self.cur_cash -= (quantity if action == "BOT" else -quantity) * price + commission
        if ticker in self.positions:
            p = self.positions[ticker]
            p.transact_shares(action, quantity, price, commission)
            if p.quantity == 0:
                self.realised_pnl += p.net_incl_comm
                self.closed_positions.append(self.positions.pop(ticker))
        else:
            self.positions[ticker] = Position(action, ticker, quantity, price, commission)
        self._update_portfolio()


class AbstractPositionSizer:
    def size_order(self, portfolio, initial_order):
        return initial_order


class NaivePositionSizer(AbstractPositionSizer):
    """the strategy's quantity, the default where it names none"""

    def __init__(self, default_quantity=100):
        self.default_quantity = default_quantity

    def size_order(self, portfolio, initial_order):
        if not initial_order.quantity:
            initial_order.quantity = self.default_quantity
        return initial_order


class FixedPositionSizer(AbstractPositionSizer):
    def __init__(self, default_quantity=100):
        self.default_quantity = default_quantity

    def size_order(self, portfolio, initial_order):
        initial_order.quantity = self.default_quantity
        return initial_order


class LiquidateRebalancePositionSizer(AbstractPositionSizer):
    """EXIT sells what is there, any other signal buys the ticker's share of the equity"""

    def __init__(self, ticker_weights):
        self.ticker_weights = ticker_weights

    def size_order(self, portfolio, initial_order):
        t = initial_order.ticker
        if initial_order.action == "EXIT":
            have = portfolio.positions[t].quantity if t in portfolio.positions else 0
            initial_order.action, initial_order.quantity = ("SLD" if have > 0 else "BOT"), abs(have)
        else:
            initial_order.quantity = int(self.ticker_weights[t] * portfolio.equity / portfolio.price_handler.last(t))
        return initial_order


class AbstractRiskManager:
    def refine_orders(self, portfolio, sized_order):
        return [OrderEvent(sized_order.ticker, sized_order.action, sized_order.quantity)]


class ExampleRiskManager(AbstractRiskManager):
    pass


class PortfolioHandler:
    def __init__(self, initial_cash, events_queue, price_handler, position_sizer, risk_manager):
        self.initial_cash, self.events_queue, self.price_handler, self.position_sizer, self.risk_manager = initial_cash, events_queue, price_handler, position_sizer, risk_manager
        self.portfolio = Portfolio(price_handler, initial_cash)

    def on_signal(self, signal_event):
        first = SuggestedOrder(signal_event.ticker, signal_event.action, signal_event.suggested_quantity or 0)
        sized = self.position_sizer.size_order(self.portfolio, first)
        for order in self.risk_manager.refine_orders(self.portfolio, sized) or ():
            self.events_queue.put(order)

    def on_fill(self, fill_event):
        self.portfolio.transact_position(fill_event.action, fill_event.ticker, fill_event.quantity, fill_event.price, fill_event.commission)

    def update_portfolio_value(self):
        self.portfolio._update_portfolio()


class AbstractPriceHandler:
    pass


class BarPriceHandler(AbstractPriceHandler):
    """hands out the bars of all its tickers in the order of time, one event per call"""
    period = DAY

    def __init__(self, csv_dir=None, events_queue=None, init_tickers=None, start_date=None, end_date=None, calc_adj_returns=False, **kwargs):
        if events_queue is None or isinstance(events_queue, (str, dt_.date)):       # a relative of the usual handler with an order of its own
            events_queue = next((x for x in (csv_dir, init_tickers, start_date, end_date, *kwargs.values()) if isinstance(x, queue.Queue)), queue.Queue())
        self.csv_dir, self.events_queue, self.start_date, self.end_date = csv_dir, events_queue, start_date, end_date
        self.continue_backtest, self.tickers, self.rows, self.calc_adj_returns, self.adj_close_returns = True, {}, {}, calc_adj_returns, []
        self.waiting, self.now, self._order, self._i, self.filled = [], None, None, 0, []
        for t in init_tickers if isinstance(init_tickers, (list, tuple, set)) else [init_tickers] if isinstance(init_tickers, str) else ():
            self.subscribe_ticker(t)

    def istick(self):
        return False

    def isbar(self):
        return True

    def subscribe_ticker(self, ticker):
        if ticker not in self.tickers:
            r = self.rows[ticker] = Rows(ticker, self.period)
            first = PriceParser.parse(r.c[0])
            self.tickers[ticker] = {"close": first, "adj_close": first, "timestamp": r.times[0]}

    def unsubscribe_ticker(self, ticker):
        self.tickers.pop(ticker, None)
        self.rows.pop(ticker, None)

    def last(self, ticker):
        return self.tickers[ticker]["adj_close"]

    def get_last_close(self, ticker):
        return self.tickers[ticker]["adj_close"] if ticker in self.tickers else None

    def get_last_timestamp(self, ticker):
        return self.tickers[ticker]["timestamp"] if ticker in self.tickers else None

    def get_best_bid_ask(self, ticker):
        x = self.get_last_close(ticker)
        return x, x

    def stream_next(self):
        if self._order is None:
            self._order = sorted((e, n, t, i) for n, (t, r) in enumerate(self.rows.items()) for i, e in enumerate(r.epochs))
        if self._i >= len(self._order):
            self.continue_backtest = False
            return
        epoch, _, t, i = self._order[self._i]
        self._i += 1
        self.now = epoch
        if t not in self.tickers:
            return
        r, time = self.rows[t], self.rows[t].times[i]
        o, h, lo, c = (PriceParser.parse(x[i]) for x in (r.o, r.h, r.l, r.c))
        due = [w for w in self.waiting if w[0].ticker == t and w[1] < epoch]        # [NEXT-OPEN]
        if due:
            self.waiting = [w for w in self.waiting if w not in due]
            for order, _ in due:
                self.filled.append((t, epoch, order.quantity if order.action == "BOT" else -order.quantity, o / MULTIPLIER))
                self.events_queue.put(FillEvent(time, t, order.action, order.quantity, "ARCA", o, 0))
        if self.calc_adj_returns:
            self.adj_close_returns.append(c / self.tickers[t]["adj_close"] - 1.0)
        self.tickers[t] = {"close": c, "adj_close": c, "timestamp": time, "high": h, "low": lo}
        self.events_queue.put(BarEvent(t, time, self.period, o, h, lo, c, r.v[i], c))


class MinutePriceHandler(BarPriceHandler):
    period = 60


class ExampleCompliance:
    def __init__(self, config=None, *args, **kwargs):
        self.config = config

    def record_trade(self, fill):
        pass


class IBSimulatedExecutionHandler:
    def __init__(self, events_queue, price_handler, compliance=None, **kwargs):
        self.events_queue, self.price_handler, self.compliance = events_queue, price_handler, compliance

    def execute_order(self, event):
        if event.type is EventType.ORDER and event.quantity:
            action, n = event.action, event.quantity
            if n < 0:       # a size with a sign of its own
                action, n = ("SLD" if action == "BOT" else "BOT"), -n
            self.price_handler.waiting.append((OrderEvent(event.ticker, action, n), self.price_handler.now))


class AbstractStrategy:
    def calculate_signals(self, event):
        raise NotImplementedError("Should implement calculate_signals()")


class Strategies(AbstractStrategy):
    def __init__(self, *strategies):
        self._lst_strategies = strategies

    def calculate_signals(self, event):
        for s in self._lst_strategies:
            s.calculate_signals(event)


class DisplayStrategy(AbstractStrategy):
    def __init__(self, n=100, n_window=5):
        pass

    def calculate_signals(self, event):
        pass


class MonthlyLiquidateRebalanceStrategy(AbstractStrategy):
    """on a month's last day every ticker is sold and bought again at its weight"""

    def __init__(self, tickers, events_queue):
        self.tickers, self.events_queue, self.tickers_invested = tickers, events_queue, dict.fromkeys(tickers, False)

    def calculate_signals(self, event):
        if event.type in (EventType.BAR, EventType.TICK) and (event.time + dt_.timedelta(days=1)).month != event.time.month:
            if self.tickers_invested[event.ticker]:
                self.events_queue.put(SignalEvent(event.ticker, "EXIT"))
            self.events_queue.put(SignalEvent(event.ticker, "BOT"))
            self.tickers_invested[event.ticker] = True


class Statistics:
    """no drawing, no file: the numbers of the run"""

    def __init__(self, config=None, portfolio_handler=None, title=None, benchmark=None, periods=252, strategy_equity=None, benchmark_equity=None, **kwargs):
        self.config, self.portfolio_handler, self.title, self.benchmark, self.periods, self.equity = config, portfolio_handler, title, benchmark, periods, {}
        self.strategy_equity = strategy_equity

    def update(self, timestamp, portfolio_handler):
        self.equity[timestamp] = portfolio_handler.portfolio.equity / MULTIPLIER

    def get_results(self, *args, **kwargs):
        s = pd.Series(self.equity, dtype=float) if self.strategy_equity is None else pd.Series(self.strategy_equity["Equity"], dtype=float)
        r = s.pct_change().fillna(0.0)
        high = s.cummax()
        dd = (high - s) / high
        sd = float(r.std()) if len(r) > 1 else 0.0
        out = {"equity": s, "returns": r, "cum_returns": (1 + r).cumprod(), "drawdowns": dd, "sharpe": float(r.mean()) / sd * math.sqrt(self.periods) if sd else 0.0,
               "max_drawdown": float((high - s).max()) if len(s) else 0.0, "max_drawdown_pct": float(dd.max()) if len(s) else 0.0, "max_drawdown_duration": 0, "equity_returns": r * 100}
        if self.portfolio_handler is not None:
            out["positions"] = [{"realised_pnl": p.realised_pnl} for p in self.portfolio_handler.portfolio.closed_positions]
        return out

    def plot_results(self, *args, **kwargs):
        pass

    save = to_file = plot_results

    def get_filename(self, filename=""):
        return filename


class Backtest:
    """the loop over the queue"""

    def __init__(self, price_handler, strategy, portfolio_handler, execution_handler, position_sizer=None, risk_manager=None, statistics=None, equity=None, end_date=None,
                 sentiment_handler=None, **kwargs):
        self.price_handler, self.strategy, self.portfolio_handler, self.execution_handler = price_handler, strategy, portfolio_handler, execution_handler
        self.position_sizer, self.risk_manager, self.statistics, self.equity = position_sizer, risk_manager, statistics or Statistics(None, portfolio_handler), equity
        self.sentiment_handler, self.events_queue, self.cur_time = sentiment_handler, price_handler.events_queue, None

    def _run_backtest(self):
        h, pf, book = self.price_handler, self.portfolio_handler.portfolio, Book(self.portfolio_handler.initial_cash / MULTIPLIER, "events")
        lst = getattr(self.strategy, "_lst_strategies", (self.strategy,))
        book.strategy = type(lst[0]).__name__ if lst else ""
        book.fills, book.timeframe = h.filled, "1d" if h.period == DAY else "1m"
        n = 0
        while h.continue_backtest:
            try:
                event = self.events_queue.get(False)
            except queue.Empty:
                n += 1
                if n % 1024 == 0 and STOP_AT[0]():
                    raise Stopped("time limit") from None
                h.stream_next()
                continue
            if event is None:
                continue
            kind = event.type
            if kind is EventType.BAR or kind is EventType.TICK:
                self.cur_time = event.time
                self.portfolio_handler.update_portfolio_value()
                self.strategy.calculate_signals(event)
                self.statistics.update(event.time, self.portfolio_handler)
                low = pf.equity + sum(p.net * ((h.tickers[t]["low"] if p.net > 0 else h.tickers[t]["high"]) - h.tickers[t]["close"]) for t, p in pf.positions.items() if "low" in h.tickers[t])
                book.mark(h.now, pf.equity / MULTIPLIER, low / MULTIPLIER)
            elif kind is EventType.SIGNAL:
                self.portfolio_handler.on_signal(event)
            elif kind is EventType.ORDER:
                self.execution_handler.execute_order(event)
            elif kind is EventType.FILL:
                self.portfolio_handler.on_fill(event)
            elif kind is EventType.SENTIMENT:
                self.strategy.calculate_signals(event)
            else:
                raise NotImplementedError(f"Unsupported event.type '{kind}'")
        book.scale = {t: r.scale for t, r in h.rows.items()}
        book.finished = True

    def simulate_trading(self, testing=False):
        try:
            self._run_backtest()
        finally:
            if RUNS:
                RUNS[-1].scale = {t: r.scale for t, r in self.price_handler.rows.items()}
        return self.statistics.get_results()

    start_trading = simulate_trading


class TradingSession(Backtest):
    """Backtest with the usual parts where none is given"""

    def __init__(self, config=None, strategy=None, tickers=None, equity=100000.0, start_date=None, end_date=None, events_queue=None, session_type="backtest", end_session_time=None, price_handler=None,
                 portfolio_handler=None, compliance=None, position_sizer=None, execution_handler=None, risk_manager=None, statistics=None, sentiment_handler=None, title=None, benchmark=None, **kwargs):
        cash = PriceParser.parse(equity)
        q = events_queue if events_queue is not None else queue.Queue()
        price_handler = price_handler or BarPriceHandler(None, q, tickers, start_date=start_date, end_date=end_date)
        position_sizer, risk_manager = position_sizer or FixedPositionSizer(), risk_manager or ExampleRiskManager()
        portfolio_handler = portfolio_handler or PortfolioHandler(cash, q, price_handler, position_sizer, risk_manager)
        execution_handler = execution_handler or IBSimulatedExecutionHandler(q, price_handler, compliance)
        super().__init__(price_handler, strategy, portfolio_handler, execution_handler, position_sizer, risk_manager, statistics or Statistics(config, portfolio_handler, title, benchmark), cash,
                         sentiment_handler=sentiment_handler)
        self.config, self.tickers, self.start_date, self.end_date, self.title, self.benchmark, self.session_type = config, tickers, start_date, end_date, title, benchmark, session_type


def _no_sentiment(*args, **kwargs):
    raise RuntimeError("no sentiment scores here")


class _Config(types.SimpleNamespace):
    def get(self, name, default=None):
        return getattr(self, name, default)


def _config(*args, **kwargs):
    return _Config(CSV_DATA_DIR="data", OUTPUT_DIR="out")


# --- weights -----------------------------------------------------------------------------------------------------------------------

class Asset:
    pass


class Equity(Asset):
    def __init__(self, name=None, symbol=None, tax_exempt=True):
        self.cash_like, self.name, self.symbol, self.tax_exempt = False, name, symbol, tax_exempt


class Cash(Asset):
    def __init__(self, currency="USD"):
        self.cash_like, self.currency = True, currency


class Universe:
    def get_assets(self, dt):
        raise NotImplementedError("Should implement get_assets()")


class StaticUniverse(Universe):
    def __init__(self, asset_list):
        self.asset_list = asset_list

    def get_assets(self, dt):
        return self.asset_list


class DynamicUniverse(Universe):
    def __init__(self, asset_dates):
        self.asset_dates = asset_dates

    def get_assets(self, dt):
        return [a for a, d in self.asset_dates.items() if d is not None and (dt is None or pd.Timestamp(dt) >= pd.Timestamp(d))]


class CSVDailyBarDataSource:
    def __init__(self, csv_dir=None, asset_type=None, adjust_prices=True, csv_symbols=None):
        self.csv_dir, self.asset_type, self.adjust_prices, self.csv_symbols = csv_dir, asset_type, adjust_prices, csv_symbols


def _name(asset) -> str:
    return str(asset).split(":", 1)[-1]


class BacktestDataHandler:
    """prices of the time the session has reached, or earlier [KNOWN-ONLY]"""

    def __init__(self, universe=None, data_sources=None):
        self.universe, self.data_sources, self.rows, self.now = universe, data_sources, {}, None

    def of(self, asset) -> Rows:
        if asset not in self.rows:
            r = self.rows[asset] = Rows(_name(asset), DAY)
            r.closes = pd.Series(r.c, index=pd.DatetimeIndex(r.times).tz_localize("UTC").normalize())
        return self.rows[asset]

    def _until(self, dt):
        t = pd.Timestamp(dt)
        t = t.tz_localize("UTC") if t.tz is None else t.tz_convert("UTC")
        t = t if self.now is None else min(t, self.now)
        return t.normalize() if t.hour >= 21 else t.normalize() - pd.Timedelta(days=1)

    def get_asset_latest_mid_price(self, dt, asset_symbol):
        s = self.of(asset_symbol).closes
        i = s.index.searchsorted(self._until(dt), "right")
        return float(s.iloc[i - 1]) if i else float("nan")

    get_asset_latest_bid_price = get_asset_latest_ask_price = get_asset_latest_mid_price

    def get_asset_latest_bid_ask_price(self, dt, asset_symbol):
        x = self.get_asset_latest_mid_price(dt, asset_symbol)
        return x, x

    def get_assets_historical_range_close_price(self, start_dt, end_dt, asset_symbols, adjusted=False):
        d = pd.DataFrame({a: self.of(a).closes for a in asset_symbols})
        return d[(d.index >= pd.Timestamp(start_dt).normalize()) & (d.index <= self._until(end_dt))]


class AlphaModel:
    def __call__(self, dt):
        raise NotImplementedError("Should implement __call__()")


class FixedSignalsAlphaModel(AlphaModel):
    def __init__(self, signal_weights, universe=None, data_handler=None):
        self.signal_weights, self.universe, self.data_handler = signal_weights, universe, data_handler

    def __call__(self, dt):
        return self.signal_weights


class SingleSignalAlphaModel(AlphaModel):
    def __init__(self, universe, signal=1.0, data_handler=None):
        self.universe, self.signal, self.data_handler = universe, signal, data_handler

    def __call__(self, dt):
        return dict.fromkeys(self.universe.get_assets(dt), self.signal)


class AssetPriceBuffers:
    """the last prices of each asset, one row for each lookback, under the key asset_lookback"""

    def __init__(self, assets, lookbacks=(12,)):
        self.assets, self.lookbacks, self.prices = list(assets), list(lookbacks), {}
        for a in self.assets:
            self.add_asset(a)

    def add_asset(self, asset):
        for n in self.lookbacks:
            self.prices.setdefault(f"{asset}_{n}", deque(maxlen=n))

    def append(self, asset, price):
        if asset not in self.assets:
            self.assets.append(asset)
        self.add_asset(asset)
        if price == price and price > 0:
            for n in self.lookbacks:
                self.prices[f"{asset}_{n}"].append(price)


class Signal:
    def __init__(self, start_dt, universe, lookbacks):
        self.start_dt, self.universe, self.lookbacks = start_dt, universe, lookbacks
        self.assets = list(universe.get_assets(start_dt))
        self.buffers = AssetPriceBuffers(self.assets, lookbacks=lookbacks)

    @staticmethod
    def _asset_lookback_key(asset, lookback):
        return f"{asset}_{lookback}"

    def append(self, asset, price):
        self.buffers.append(asset, price)

    def update_assets(self, dt):
        self.assets += [a for a in self.universe.get_assets(dt) if a not in self.assets]

    def __call__(self, asset, lookback):
        raise NotImplementedError("Should implement __call__()")


class MomentumSignal(Signal):
    """the return over `lookback` days"""

    def __init__(self, start_dt, universe, lookbacks):
        super().__init__(start_dt, universe, [n + 1 for n in lookbacks])

    def __call__(self, asset, lookback):
        x = self.buffers.prices.get(self._asset_lookback_key(asset, lookback + 1), ())
        return x[-1] / x[0] - 1.0 if len(x) > 1 else 0.0


class SMASignal(Signal):
    def __call__(self, asset, lookback):
        x = self.buffers.prices.get(self._asset_lookback_key(asset, lookback), ())
        return float(np.mean(x)) if len(x) else float("nan")


class VolatilitySignal(Signal):
    """the yearly deviation of the daily returns"""

    def __init__(self, start_dt, universe, lookbacks):
        super().__init__(start_dt, universe, [n + 1 for n in lookbacks])

    def __call__(self, asset, lookback):
        x = np.asarray(self.buffers.prices.get(self._asset_lookback_key(asset, lookback + 1), ()), float)
        return float(np.std(np.diff(x) / x[:-1])) * math.sqrt(252) if len(x) > 1 else 0.0


class SignalsCollection:
    def __init__(self, signals, data_handler):
        self.signals, self.data_handler, self.warmup = signals, data_handler, 0

    def __getitem__(self, signal):
        return self.signals[signal]

    def update(self, dt):
        for s in self.signals.values():
            s.update_assets(dt)
        for s in self.signals.values():
            for a in s.assets:
                s.append(a, self.data_handler.get_asset_latest_mid_price(dt, a))
        self.warmup += 1


class FeeModel:
    pass


class ZeroFeeModel(FeeModel):
    pass


class PercentFeeModel(FeeModel):
    """kept, not charged: every platform here is measured before costs"""

    def __init__(self, commission_pct=0.0, tax_pct=0.0):
        self.commission_pct, self.tax_pct = commission_pct, tax_pct


class FixedWeightPortfolioOptimiser:
    def __init__(self, data_handler=None):
        self.data_handler = data_handler

    def __call__(self, dt, initial_weights):
        return initial_weights


class EqualWeightPortfolioOptimiser:
    def __init__(self, scale=1.0, data_handler=None):
        self.scale = scale

    def __call__(self, dt, initial_weights):
        return dict.fromkeys(initial_weights, self.scale / len(initial_weights)) if initial_weights else {}


class RiskModel:
    def __call__(self, dt, weights):
        return weights


class BacktestTradingSession:
    DAYS = ("MON", "TUE", "WED", "THU", "FRI")

    def __init__(self, start_dt=None, end_dt=None, universe=None, alpha_model=None, risk_model=None, signals=None, initial_cash=1e6, rebalance="weekly", account_name="", portfolio_id="000001", portfolio_name="",
                 long_only=False, fee_model=None, burn_in_dt=None, data_handler=None, **kwargs):
        self.start_dt, self.end_dt, self.universe, self.alpha_model, self.risk_model, self.signals = start_dt, end_dt, universe, alpha_model, risk_model, signals
        self.initial_cash, self.rebalance, self.long_only, self.burn_in_dt = initial_cash, rebalance, long_only, burn_in_dt
        self.data_handler = data_handler if data_handler is not None else BacktestDataHandler(universe)
        self.rebalance_weekday = str(kwargs.get("rebalance_weekday", "WED")).upper()[:3]
        self.buffer = float(kwargs.get("cash_buffer_percentage", 0.05))
        self.leverage = float(kwargs.get("gross_leverage", 1.0))
        self.own_days = kwargs.get("rebalance_calendar")
        self.equity_curve, self.target_allocations = [], []

    def _markets(self) -> list:
        u = self.universe
        return list(u.asset_dates) if hasattr(u, "asset_dates") else list(u.get_assets(None))

    def _dates(self, days: list) -> set:
        """the days whose close makes new weights"""
        if self.own_days is not None:
            return {pd.Timestamp(d).normalize().tz_localize(None) for d in self.own_days}
        if self.rebalance == "buy_and_hold":
            return set(days[:1])
        if self.rebalance == "daily":
            return set(days)
        if self.rebalance == "end_of_month":
            return {a for a, b in zip(days, days[1:]) if a.month != b.month}
        if self.rebalance == "weekly":
            return {d for d in days if d.weekday() == self.DAYS.index(self.rebalance_weekday)}
        raise ValueError(f"Unknown rebalance frequency '{self.rebalance}' provided.")

    def _targets(self, weights: dict, equity: float, day) -> dict:
        """units of each asset"""
        w = {a: float(x) for a, x in weights.items() if x == x}
        if self.long_only and any(x < 0 for x in w.values()):
            raise ValueError("a negative weight in a long-only session")
        total = sum(abs(x) for x in w.values())
        share = (1.0 - self.buffer) if self.long_only else self.leverage
        out = {}
        for a, x in w.items():
            price = self.data_handler.get_asset_latest_mid_price(day, a)
            if price == price and price > 0:
                out[a] = int(share * equity * x / total / price) if total else 0
        return out

    def run(self, results=False):
        data, assets = self.data_handler, self._markets()
        book = Book(self.initial_cash, "weights")
        book.strategy = type(self.alpha_model).__name__
        rows = {a: data.of(a) for a in assets}
        book.scale = {_name(a): r.scale for a, r in rows.items()}
        days = [d for d in sorted({d for r in rows.values() for d in r.epochs}) if pd.Timestamp(d, unit="s").weekday() < 5]
        stamps = [pd.Timestamp(d, unit="s").normalize() for d in days]
        wait = (pd.Timestamp(self.burn_in_dt) - pd.Timestamp(self.start_dt)) if self.burn_in_dt is not None and self.start_dt is not None else pd.Timedelta(0)
        rebalance = self._dates([s for s in stamps if s >= stamps[0] + wait]) if stamps else set()
        cash, have, waiting = float(self.initial_cash), dict.fromkeys(rows, 0), {}
        try:
            for epoch, stamp in zip(days, stamps):
                if STOP_AT[0]():
                    raise Stopped("time limit")
                for a in [a for a in waiting if epoch in rows[a].at]:       # [NEXT-OPEN]
                    n, px = waiting.pop(a) - have.get(a, 0), rows[a].o[rows[a].at[epoch]]
                    if n:
                        have[a] = have.get(a, 0) + n
                        cash -= n * px
                        book.fills.append((_name(a), epoch, n, px))
                data.now = now = (stamp + pd.Timedelta(hours=21)).tz_localize("UTC")
                equity, worst = cash, cash
                for a, n in have.items():
                    if n:
                        i = rows[a].at.get(epoch)
                        c = rows[a].c[i] if i is not None else data.get_asset_latest_mid_price(now, a)
                        equity += n * c
                        worst += n * (c if i is None else rows[a].l[i] if n > 0 else rows[a].h[i])
                book.mark(epoch, equity, worst)
                self.equity_curve.append((now, equity))
                if self.signals is not None:
                    self.signals.update(now)
                if stamp in rebalance:
                    weights = {a: x for a, x in dict(self.alpha_model(now) or {}).items() if x is not None}
                    if self.risk_model is not None:
                        weights = self.risk_model(now, weights)
                    weights = {**{a: 0.0 for a, n in have.items() if n}, **weights}
                    for a in weights:
                        if a not in rows:
                            rows[a] = data.of(a)
                            book.scale[_name(a)] = rows[a].scale
                    self.target_allocations.append({"Date": now, **weights})
                    waiting.update(self._targets(weights, equity, now))
            book.finished = True
        finally:
            data.now = None
        return self.get_equity_curve() if results else None

    def get_equity_curve(self):
        return pd.DataFrame(self.equity_curve, columns=["Date", "Equity"]).set_index("Date")

    def get_target_allocations(self):
        return pd.DataFrame(self.target_allocations).set_index("Date") if self.target_allocations else pd.DataFrame()


# --- the package -------------------------------------------------------------------------------------------------------------------

def modules() -> dict:
    out = {}

    def part(path, **names):
        name = "qstrader" + ("." + path if path else "")
        m = out.setdefault(name, types.ModuleType(name))
        m.__path__ = []
        m.__dict__.update(names)
        above, _, last = name.rpartition(".")
        if above:
            if above not in out:
                part(above.partition(".")[2])
            setattr(out[above], last, m)

    part("", __version__="0.3.0")
    part("settings", from_file=_config, DEFAULT_CONFIG_FILENAME="qstrader.yml", TEST=_config(), PRINT_EVENTS=False, SUPPORTED={"CURRENCIES": ["USD"], "FEE_MODEL": {}}, print_events=False)
    part("compat", queue=queue, PY2=False, PY3=True, iteritems=lambda d: iter(d.items()))
    part("event", **{c.__name__: c for c in (Event, TickEvent, BarEvent, SignalEvent, OrderEvent, FillEvent, SentimentEvent)}, EventType=EventType)
    part("price_parser", PriceParser=PriceParser)
    part("portfolio", Portfolio=Portfolio)
    part("position", Position=Position)
    part("portfolio_handler", PortfolioHandler=PortfolioHandler)
    part("order.suggested", SuggestedOrder=SuggestedOrder)
    for p, c in (("base", AbstractPositionSizer), ("naive", NaivePositionSizer), ("fixed", FixedPositionSizer), ("rebalance", LiquidateRebalancePositionSizer)):
        part("position_sizer." + p, **{c.__name__: c})
    part("risk_manager.base", AbstractRiskManager=AbstractRiskManager)
    part("risk_manager.example", ExampleRiskManager=ExampleRiskManager)
    part("compliance.base", AbstractCompliance=ExampleCompliance)
    part("compliance.example", ExampleCompliance=ExampleCompliance)
    part("execution_handler.base", AbstractExecutionHandler=object)
    part("execution_handler.ib_simulated", IBSimulatedExecutionHandler=IBSimulatedExecutionHandler)
    part("price_handler.base", AbstractPriceHandler=AbstractPriceHandler, AbstractBarPriceHandler=AbstractPriceHandler, AbstractTickPriceHandler=AbstractPriceHandler)
    part("price_handler.yahoo_daily_csv_bar", YahooDailyCsvBarPriceHandler=BarPriceHandler)
    part("price_handler.quandl_data", QuandlPriceHandler=BarPriceHandler)
    part("price_handler.iq_feed_intraday_csv_bar", IQFeedIntradayCsvBarPriceHandler=MinutePriceHandler)
    part("sentiment_handler.sentdex_sentiment_handler", SentdexSentimentHandler=_no_sentiment)
    part("strategy", Strategies=Strategies, DisplayStrategy=DisplayStrategy, AbstractStrategy=AbstractStrategy)
    part("strategy.base", AbstractStrategy=AbstractStrategy, Strategies=Strategies)
    part("strategy.monthly_liquidate_rebalance_strategy", MonthlyLiquidateRebalanceStrategy=MonthlyLiquidateRebalanceStrategy)
    part("trading_session", TradingSession=TradingSession)
    part("trading_session.backtest", Backtest=Backtest)
    part("statistics.base", AbstractStatistics=Statistics)
    part("statistics.tearsheet", TearsheetStatistics=Statistics)
    part("statistics.simple", SimpleStatistics=Statistics)
    part("statistics.json_statistics", JSONStatistics=Statistics)
    part("asset.asset", Asset=Asset)
    part("asset.equity", Equity=Equity)
    part("asset.cash", Cash=Cash)
    part("asset.universe.universe", Universe=Universe)
    part("asset.universe.static", StaticUniverse=StaticUniverse)
    part("asset.universe.dynamic", DynamicUniverse=DynamicUniverse)
    part("alpha_model.alpha_model", AlphaModel=AlphaModel)
    part("alpha_model.fixed_signals", FixedSignalsAlphaModel=FixedSignalsAlphaModel)
    part("alpha_model.single_signal", SingleSignalAlphaModel=SingleSignalAlphaModel)
    part("signals.signal", Signal=Signal)
    part("signals.buffer", AssetPriceBuffers=AssetPriceBuffers)
    part("signals.momentum", MomentumSignal=MomentumSignal)
    part("signals.sma", SMASignal=SMASignal)
    part("signals.vol", VolatilitySignal=VolatilitySignal)
    part("signals.signals_collection", SignalsCollection=SignalsCollection)
    part("broker.fee_model.fee_model", FeeModel=FeeModel)
    part("broker.fee_model.zero_fee_model", ZeroFeeModel=ZeroFeeModel)
    part("broker.fee_model.percent_fee_model", PercentFeeModel=PercentFeeModel)
    part("portcon.optimiser.fixed_weight", FixedWeightPortfolioOptimiser=FixedWeightPortfolioOptimiser)
    part("portcon.optimiser.equal_weight", EqualWeightPortfolioOptimiser=EqualWeightPortfolioOptimiser)
    part("risk_model.risk_model", RiskModel=RiskModel)
    part("data.backtest_data_handler", BacktestDataHandler=BacktestDataHandler)
    part("data.daily_bar_csv", CSVDailyBarDataSource=CSVDailyBarDataSource)
    part("trading.backtest", BacktestTradingSession=BacktestTradingSession)
    for m in out.values():
        m.__file__ = "qstrader"
    return out


def install():
    sys.modules.update(modules())
