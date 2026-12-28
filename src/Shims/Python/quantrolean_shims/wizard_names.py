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
"""kuanke.wizard and jqlib.optimizer: what the strategies that JoinQuant's wizard writes call (filters by averages and patterns, stops, sizes),
and weights of a portfolio by a target; after the public documentation and the calls in the strategies.

[LAST-BARS] a filter looks at the sessions before today. "jincha" is a cross from below to above on the last of them, "sicha" the other way round,
"duotou" the fast line above the slow one, "kongtou" below it.
[STOPS] a stop looks at the price now against the mean price of a position, of the whole account against its first money; what cannot be sold
today (bought today, or at its lowest price allowed) is written into the strategy's own list, which it sells from the next morning."""
from __future__ import annotations

import numpy as np
import pandas as pd
import talib

from quantrolean_shims import joinquant_names as jq


def rows(code, count, field="close") -> np.ndarray:
    return jq.attribute_history(code, int(count), "1d", (field,), df=False)[field].astype(float)


def held() -> list:
    return [p.code.text for p in list(jq.RUN[0].board.positions.values()) if p.total > 0]


# ---------------------------------------------------------------- two lines
def lines(kind, code, periods) -> tuple:
    p = [int(x) for x in periods]
    n = 3 * max(p, default=26) + 60
    c = rows(code, n)
    if kind in ("MA", "EMA"):
        f = talib.SMA if kind == "MA" else talib.EMA
        return f(c, p[0]), f(c, p[1])
    if kind == "MA_VOLUME":
        v = rows(code, n, "volume")
        return talib.SMA(v, p[0]), talib.SMA(v, p[1])
    if kind.startswith("MACD"):
        a, b, m = (p + [12, 26, 9][len(p):])[:3]
        dif, dea, _ = talib.MACD(c, a, b, m)
        return dif, dea
    h, w = rows(code, n, "high"), rows(code, n, "low")
    if kind.startswith("KDJ"):
        a, b, m = (p + [9, 3, 3][len(p):])[:3]
        top, floor = pd.Series(h).rolling(a, 1).max(), pd.Series(w).rolling(a, 1).min()
        k = ((pd.Series(c) - floor) / (top - floor).replace(0, np.nan) * 100).fillna(50).ewm(alpha=1 / b, adjust=False).mean()
        return k.to_numpy(), k.ewm(alpha=1 / m, adjust=False).mean().to_numpy()
    if kind == "ATR":
        return talib.ATR(h, w, c, p[0] if p else 14), None
    if kind == "RSI":
        return talib.RSI(c, p[0] if p else 14), None
    raise jq.unknown(f"{kind}_judge")


HOW = {"duotou": lambda f, s: f[-1] > s[-1], "kongtou": lambda f, s: f[-1] < s[-1],
       "jincha": lambda f, s: f[-1] > s[-1] and f[-2] <= s[-2], "sicha": lambda f, s: f[-1] < s[-1] and f[-2] >= s[-2]}


def two_lines(kind, how):
    def judge(security, *periods, **named):
        f, s = lines(kind, security, periods or tuple(named.values()))
        return bool(HOW[how](f, s))
    judge.__name__ = f"{kind}_judge_{how}"
    return judge


def one_line(kind, up):
    """<line>_judge_dayu / xiaoyu(security, periods ..., value)"""
    def judge(security, *args):
        f, s = lines(kind, security, args[:-1])
        x = {"MACD_DIF": f, "KDJ_K": f, "MACD_DEA": s, "KDJ_D": s}.get(kind, f if s is None else 3 * f - 2 * s if kind == "KDJ_J" else 2 * (f - s))[-1]
        return bool(x > args[-1] if up else x < args[-1])
    judge.__name__ = f"{kind}_judge_{'dayu' if up else 'xiaoyu'}"
    return judge


def pattern(name):
    def judge(security, *args):
        o, h, w, c = (rows(security, 60, f) for f in ("open", "high", "low", "close"))
        return bool(getattr(talib, name)(o, h, w, c)[-1])
    judge.__name__ = name + "_judge"
    return judge


# ---------------------------------------------------------------- prices and ages
def situation(up, mean=False):
    def judge(security, field, value, *args):
        x = rows(security, max(int(value), 1) if mean else 1, field)
        limit = x.mean() if mean else value
        return bool(x[-1] > limit if up else x[-1] < limit)
    return judge


def n_day_chg(up):
    def judge(security, days, value, *args):
        x = rows(security, int(days) + 1)
        return bool(x[-1] / x[0] - 1 > value if up else x[-1] / x[0] - 1 < value)
    return judge


def ipo_days(context, security) -> int:
    b = jq.RUN[0].board
    return (b.dates[b.s] - jq.info_of(security).start_date).days


# ---------------------------------------------------------------- stops, sizes, orders
def _sell(code, left):
    jq.order_target_value(code, 0)
    if code in held() and isinstance(left, list):
        left.append(code)


def _stop_all(left):
    for c in held():
        _sell(c, left)
    jq.RUN[0].g.daily_risk_management = False


def security_stop(sign):
    """[STOPS]"""
    def stop(context, share, left=None, *args):
        b = jq.RUN[0].board
        for c in held():
            p = b.held(b.find(c))
            if p.cost and sign * (b.price(b.find(c)) / p.cost - 1) >= share:
                _sell(c, left)
    return stop


def portfolio_stop(sign):
    def stop(context, share, left=None, *args):
        b = jq.RUN[0].board
        if held() and sign * (b.total / b.first_cash - 1) >= share:
            _stop_all(left)
    return stop


def index_stoploss_diefu(context, days, percent, left=None, index="000300.XSHG", *args):
    x = rows(index, int(days) + 1)
    if held() and (x[-1] / x[0] - 1) * 100 <= -percent:
        _stop_all(left)


def index_stoploss_sicha(context, days, left=None, index="000300.XSHG", *args):
    x = rows(index, int(days) + 1)
    if held() and x[-1] < x[1:].mean() and x[-2] >= x[:-1].mean():
        _stop_all(left)


def max_hold_days(context, days, left=None, *args):
    b = jq.RUN[0].board
    for c in held():
        if b.s - b.at(b.held(b.find(c)).began.date()) >= int(days):
            _sell(c, left)


def sell_by_amount_or_percent_or_none(context, stock, amount=None, percent=None, left=None):
    if amount is None and percent is None:
        return _sell(stock, left)
    b = jq.RUN[0].board
    p = b.held(b.find(stock))
    if p:
        jq.order(stock, -min(int(amount) if amount is not None else int(p.total * float(percent) // 100 * 100), int(p.total)))


def order_style(context, buy_lists, max_hold_stocknum, order_style_str="by_cap_mean", order_style_value=100):
    """money for each share to buy"""
    b, some = jq.RUN[0].board, list(buy_lists)
    if order_style_str == "by_amount":
        return {c: b.price(b.find(c)) * order_style_value for c in some}
    if order_style_str in ("by_value", "by_cap"):
        return dict.fromkeys(some, float(order_style_value))
    if order_style_str in ("by_percent", "by_cap_percent"):
        return dict.fromkeys(some, b.total * float(order_style_value) / 100)
    weights = np.array([b.market_value(b.find(c)) for c in some], float) if order_style_str == "by_market_cap_percent" else np.ones(len(some))
    share = b.available if order_style_str == "by_market_cap_percent" else b.available / max(int(max_hold_stocknum) - len(held()), 1) * len(some)
    return dict(zip(some, share * weights / max(weights.sum(), 1e-9)))


def judge_security_max_proportion(context, stock, value, proportion=1):
    b = jq.RUN[0].board
    p = b.held(b.find(stock))
    return max(min(value, b.total * proportion - (p.total * b.price(b.find(stock)) if p else 0.0)), 0.0)


def max_buy_value_or_amount(stock, value, max_value=None, max_amount=None):
    b = jq.RUN[0].board
    n = (value if max_value is None else min(value, max_value)) / b.price(b.find(stock))
    return int((n if max_amount is None else min(n, max_amount)) // 100 * 100)


def get_sort_dataframe(security_list, figure, rule):
    """the places of the shares in the order of a figure, times its weight"""
    way, weight = rule
    q = jq.get_fundamentals(jq.query(jq.figure("valuation", "code"), figure).filter(jq.figure("valuation", "code").in_(list(security_list))))
    x = q.set_index("code").iloc[:, 0]
    return (x.rank(ascending=way in ("desc", True)) * weight).to_frame(getattr(figure, "name", "figure"))


# ---------------------------------------------------------------- jqlib.optimizer
class Rule:
    def __init__(self, *args, **kwargs):
        for k, v in {**self.first, **dict(zip(self.first, args)), **kwargs}.items():
            setattr(self, k, v)


def rule(name, **first):
    return type(name, (Rule,), {"first": first})


Bound = rule("Bound", low=0.0, high=1.0)
WeightConstraint, WeightEqualConstraint = rule("WeightConstraint", low=0.0, high=1.0), rule("WeightEqualConstraint", limit=1.0)
AnnualProfitConstraint, AnnualStdConstraint = rule("AnnualProfitConstraint", limit=0.1, count=250), rule("AnnualStdConstraint", limit=0.1, count=250)
MinVariance, MaxProfit = rule("MinVariance", count=250), rule("MaxProfit", count=250)
MaxSharpeRatio, RiskParity = rule("MaxSharpeRatio", rf=0.0, weight_sum_equal=1.0, count=250), rule("RiskParity", count=250, risk_budget=None)


def portfolio_optimizer(date, securities, target, constraints=(), bounds=(), default_port_weight_range=(0.0, 1.0), ftol=1e-9, return_none_if_fail=True, **kwargs):
    """weights of securities, by scipy's SLSQP"""
    from scipy.optimize import minimize
    codes = list(securities)
    if not codes:
        return None
    rules = list(constraints) if isinstance(constraints, (list, tuple)) else [constraints]
    span = list(bounds) if isinstance(bounds, (list, tuple)) else [bounds]
    days = int(max([getattr(r, "count", 0) for r in [target, *rules]] + [2]))
    whole = pd.DataFrame({c: pd.Series(rows(c, days + 1)[::-1]) for c in codes})[::-1]     # a young share's days before its first are empty
    r = whole.pct_change(fill_method=None).iloc[1:].fillna(0.0).to_numpy()

    def of(count):
        x = r[-int(count):]
        return x.mean(axis=0) * 250, np.atleast_2d(np.cov(x, rowvar=False)) * 250
    mean, cov = of(getattr(target, "count", 250))
    kind = type(target).__name__

    def aim(w):
        if kind == "MaxProfit":
            return -w @ mean
        if kind == "MaxSharpeRatio":
            return -(w @ mean - target.rf) / np.sqrt(max(w @ cov @ w, 1e-12))
        if kind == "RiskParity":
            part = w * (cov @ w)
            budget = np.ones(len(w)) / len(w) if target.risk_budget is None else np.asarray(target.risk_budget, float)
            return float(((part / max(part.sum(), 1e-12) - budget) ** 2).sum()) * 100
        return w @ cov @ w * 100
    must = []
    for c in rules:
        name = type(c).__name__
        if name == "WeightConstraint":
            must += [{"type": "ineq", "fun": lambda w, c=c: w.sum() - c.low}, {"type": "ineq", "fun": lambda w, c=c: c.high - w.sum()}]
        elif name == "WeightEqualConstraint":
            must.append({"type": "eq", "fun": lambda w, c=c: w.sum() - c.limit})
        elif name == "AnnualProfitConstraint":
            must.append({"type": "ineq", "fun": lambda w, c=c, m=of(c.count)[0]: w @ m - c.limit})
        elif name == "AnnualStdConstraint":
            must.append({"type": "ineq", "fun": lambda w, c=c, v=of(c.count)[1]: c.limit - np.sqrt(max(w @ v @ w, 0.0))})
    if kind in ("MaxSharpeRatio", "RiskParity") and not must:
        must.append({"type": "eq", "fun": lambda w: w.sum() - getattr(target, "weight_sum_equal", 1.0)})
    low, high = (float(span[0].low), float(span[0].high)) if span else tuple(map(float, default_port_weight_range))
    got = minimize(aim, np.full(len(codes), min(1.0 / len(codes), high)), method="SLSQP", bounds=[(low, high)] * len(codes), constraints=must, options={"ftol": ftol, "maxiter": 300})
    return pd.Series(got.x, index=codes) if got.success or not return_none_if_fail else None


OPTIMIZER = {n: v for n, v in list(globals().items()) if n in "Bound WeightConstraint WeightEqualConstraint AnnualProfitConstraint AnnualStdConstraint MinVariance MaxProfit MaxSharpeRatio RiskParity portfolio_optimizer".split()}
NAMES = {n: v for n, v in list(globals().items()) if n in (
    "index_stoploss_diefu index_stoploss_sicha max_hold_days sell_by_amount_or_percent_or_none order_style judge_security_max_proportion max_buy_value_or_amount get_sort_dataframe").split()}
NAMES.update({f"{k}_judge_{h}": two_lines(k, h) for k in ("MA", "EMA", "MA_VOLUME", "MACD", "KDJ") for h in HOW})
NAMES.update({f"{k}_judge_{w}": one_line(k, w == "dayu") for k in ("MACD_DIF", "MACD_DEA", "MACD_MACD", "KDJ_K", "KDJ_D", "KDJ_J", "ATR", "RSI") for w in ("dayu", "xiaoyu")})
NAMES.update({n + "_judge": pattern(n) for n in talib.get_function_groups()["Pattern Recognition"]})
NAMES.update(situation_filter_dayu=situation(True), situation_filter_xiaoyu=situation(False), situation_filter_dayu_ma=situation(True, True), situation_filter_xiaoyu_ma=situation(False, True),
             n_day_chg_dayu=n_day_chg(True), n_day_chg_xiaoyu=n_day_chg(False), ipo_days_dayu=lambda context, security, n: ipo_days(context, security) > n,
             ipo_days_xiaoyu=lambda context, security, n: ipo_days(context, security) < n, ipo_days_qujian=lambda context, security, span: span[0] <= ipo_days(context, security) <= span[1],
             security_stoploss=security_stop(-1), security_stopprofit=security_stop(1), portfolio_stoploss=portfolio_stop(-1), portfolio_stopprofit=portfolio_stop(1),
             portfolio_max_stoploss=portfolio_stop(-1), **{n: jq.no_figures(n) for n in ("money_flow_dayu", "money_flow_xiaoyu", "BBands_lowerband_judge_dayu")})
