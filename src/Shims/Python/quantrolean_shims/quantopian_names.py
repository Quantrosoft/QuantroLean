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
"""[QUANTOPIAN] The parts of quantopian.com an algorithm imports or finds on its page, for run_zipline.py on QuantroLean's engine.

- quantopian.algorithm, quantopian.pipeline and its parts are zipline's.
- [SHARE-UNIVERSE] An algorithm that picks from the whole market gets every share the corpus holds (funds.txt in the bar folder
  names the funds among them), daily bars. Q500US, Q1500US, Q3000US, QTradableStocksUS and IsPrimaryShare pass every one of them;
  set_universe and update_universe do nothing.
- [COMPANY-FIGURES] The corpus has prices and volumes, no balance sheets. Market capitalisation is estimated as 140 times the
  mean dollar volume of the last 63 sessions (0.7 % of a company change hands a day), shares outstanding as that by the
  close; the flags of a share say common stock, first listing, no receipt, NYSE, USA, one sector. Any other figure stops the run
  with its name.
- order_optimal_portfolio follows opt.TargetWeights; MaximizeAlpha buys the shares of the highest and sells those of the
  lowest alpha, each decile with half of the capital. Constraints are left out.
- [ASSET-NUMBERS] SIDS: numbers with the ticker their authors wrote beside them."""
from __future__ import annotations

import sys

import numpy as np

from quantrolean_shims.quiet import Quiet

SHARES = []          # sids of the run's shares
TURNOVER_DAYS, CAP_OF_TURNOVER = 63, 140.0
SIDS = {
    24: "AAPL", 133: "A", 2174: "DIA", 5061: "MSFT", 8554: "SPY", 12915: "MDY", 14516: "EWA", 14517: "EWC", 14519: "EWH",
    14520: "EWJ", 14522: "EWL", 19654: "XLB", 19655: "XLE", 19656: "XLF", 19657: "XLI", 19658: "XLK", 19659: "XLP",
    19660: "XLU", 19661: "XLV", 19662: "XLY", 19920: "QQQ", 21508: "IJR", 21513: "IVV", 21519: "IWM", 21652: "IYR",
    22445: "IBB", 22739: "VTI", 22887: "EDV", 22972: "EFA", 23870: "IEF", 23881: "LQD", 23911: "SHY", 23921: "TLT",
    24705: "EEM", 25485: "AGG", 25905: "VGT", 26432: "FEZ", 26669: "VNQ", 26807: "GLD", 27102: "VWO", 28073: "XBI",
    32270: "SSO", 32406: "GSG", 33655: "HYG", 38054: "VXX", 38292: "TMV", 38294: "TMF", 38533: "UPRO", 39214: "TQQQ",
    39479: "IBB", 40107: "VOO", 41969: "UVXY", 49472: "XLRE",
}
FLAGS = {"is_primary_share": True, "is_depositary_receipt": False, "limited_partnership": np.nan, "morningstar_sector_code": 311.0,
         "morningstar_industry_group_code": 31167.0, "morningstar_industry_code": 31167137.0, "morningstar_economy_sphere_code": 3.0,
         "sector_code": 311.0}
TEXTS = {"security_type": "ST00000001", "exchange_id": "NYS", "primary_exchange_id": "NYS", "country_id": "USA", "currency_id": "USD",
         "limited_partnership_text": "", "issueType": "cs", "legal_name": None, "standard_name": None, "short_name": None, "symbol": None}


def used(name):
    from quantrolean_shims import old_zipline
    old_zipline.used(name)


def company_column(name):
    """a column of the company figures the corpus can answer, else the reason it cannot"""
    from zipline.pipeline.term import BoundColumn

    class Figures:
        pass

    Figures.__name__ = "Fundamentals"

    class Figure(BoundColumn):
        def window_of(self, engine, day, assets, length):
            if name in FLAGS:
                return np.full((length, len(assets)), FLAGS[name])
            if name in TEXTS:
                row = [a.symbol if TEXTS[name] is None else TEXTS[name] for a in assets]
                return np.array([row] * length, dtype=object)
            n = TURNOVER_DAYS
            c = engine.raw_window("close", day, assets, length + n - 1)
            v = engine.raw_window("volume", day, assets, length + n - 1)
            with np.errstate(all="ignore"):
                dollars = np.nan_to_num(c * v)
                run = np.vstack([np.zeros((1, len(assets))), np.cumsum(dollars, axis=0)])
                cap = (run[n:] - run[:-n]) / n * CAP_OF_TURNOVER
                return cap if name == "market_cap" else cap / c[n - 1:]

        def values(self, engine, day, assets):
            return self.window_of(engine, day, assets, 1)[-1]

    if name not in FLAGS and name not in TEXTS and name not in ("market_cap", "shares_outstanding"):
        raise NotImplementedError(f"company figure {name}: the corpus holds prices and volumes only")
    used("Fundamentals." + name)
    flag = isinstance(FLAGS.get(name), bool)
    return Figure(Figures, name, bool if flag else object if name in TEXTS else np.float64, False if flag else None if name in TEXTS else np.nan)


class Group:
    """morningstar.valuation, Fundamentals ...: its figures by name"""

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        got = company_column(name)
        setattr(self, name, got)
        return got


def every_share(*args, **kwargs):
    from zipline.pipeline.filters import StaticSids
    used("share universe")
    return StaticSids(list(SHARES))


def no_share(*args, **kwargs):
    """IsAnnouncedAcqTarget: the corpus knows no takeover"""
    from zipline.pipeline.filters import StaticSids
    used("IsAnnouncedAcqTarget")
    return StaticSids([])


def market_cap(*args, **kwargs):
    return company_column("market_cap").latest


def sector():
    """Sector: every share in one"""
    from zipline.pipeline import CustomClassifier

    class Sector(CustomClassifier):
        inputs = ()
        window_length = 1
        dtype = np.dtype("int64")
        missing_value = -1
        BASIC_MATERIALS, CONSUMER_CYCLICAL, FINANCIAL_SERVICES, REAL_ESTATE = 101, 102, 103, 104
        CONSUMER_DEFENSIVE, HEALTHCARE, UTILITIES = 205, 206, 207
        COMMUNICATION_SERVICES, ENERGY, INDUSTRIALS, TECHNOLOGY = 308, 309, 310, 311

        def compute(self, today, assets, out, *data):
            used("Sector")
            out[:] = 311
    return Sector


class SecurityLists:
    """security_lists: Quantopian's list of leveraged funds, empty here"""

    class _Empty(list):
        def current_securities(self, dt=None):
            return []

    leveraged_etf_list = _Empty()

    @property
    def restrict_leveraged_etfs(self):
        from zipline.finance.asset_restrictions import NoRestrictions
        return NoRestrictions()


class Weights:
    """opt.TargetWeights, opt.TargetPortfolioWeights"""

    def __init__(self, weights):
        self.weights = dict(weights.dropna().items()) if hasattr(weights, "dropna") else dict(weights)


class MaximizeAlpha:
    def __init__(self, alphas):
        s = alphas.dropna().sort_values()
        n = max(1, len(s) // 10)
        self.weights = {} if len(s) < 2 else {**{a: -0.5 / n for a in s.index[:n]}, **{a: 0.5 / n for a in s.index[-n:]}}


def order_optimal_portfolio(objective=None, constraints=None, universe=None, **kwargs):
    if not hasattr(objective, "weights"):
        raise NotImplementedError(f"order_optimal_portfolio: {type(objective).__name__} needs an optimiser")
    from quantrolean_shims import old_zipline
    used("order_optimal_portfolio")
    a, w = old_zipline.algo(), objective.weights
    held = {x for x, p in a.portfolio.positions.items() if p.amount}
    for x in held - set(w):
        a.order_target_percent(x, 0.0)
    for x, v in w.items():
        if v == v:
            a.order_target_percent(x, float(v))


def page_names():
    """what a Quantopian page has without an import, beside zipline's api"""
    import zipline.finance.commission as commission
    import zipline.finance.execution as execution
    import zipline.finance.slippage as slippage
    out = {n: getattr(execution, n) for n in ("LimitOrder", "MarketOrder", "StopOrder", "StopLimitOrder") if hasattr(execution, n)}
    nothing = lambda *a, **k: None      # noqa: E731
    out.update(commission=commission, slippage=slippage, set_universe=nothing, update_universe=nothing, universe=Quiet("universe"),
               security_lists=SecurityLists(),
               order_optimal_portfolio=order_optimal_portfolio)
    return out


def install(module, public, missing, api_names):
    """the modules quantopian.*; module, public, missing: old_zipline's makers"""
    import zipline.api as api
    import zipline.pipeline as pipeline
    import zipline.pipeline.classifiers as classifiers
    import zipline.pipeline.data as data
    import zipline.pipeline.factors as factors
    import zipline.pipeline.filters as filters
    from zipline.pipeline.term import _LatestFilter
    _LatestFilter.eq = lambda self, value: self if value else ~self      # is_primary_share.latest.eq(1): a classifier there
    q = "quantopian.pipeline"
    module("quantopian")
    module("quantopian.algorithm", **public(api, **api_names))
    module("quantopian.context")
    module(q, **public(pipeline, CustomFactor=factors.CustomFactor, CustomFilter=filters.CustomFilter))
    group = Group()
    figures = {n: group for n in ("valuation", "valuation_ratios", "share_class_reference", "company_reference", "asset_classification",
                                  "balance_sheet", "income_statement", "cash_flow_statement", "operation_ratios", "earnings_report",
                                  "earnings_ratios", "general_profile")}
    module(q + ".data", **public(data, Fundamentals=group))
    module(q + ".data.builtin", **public(data))
    for n in ("morningstar", "fundamentals"):
        m = module(f"{q}.data.{n}", Fundamentals=group, **figures)
        sys.modules[q + ".data"].__dict__.setdefault(n, m)
    shares = {n: every_share for n in ("Q500US", "Q1500US", "Q3000US", "QTradableStocksUS", "make_us_equity_universe",
                                       "default_us_equity_universe_mask", "IsPrimaryShare")}
    module(q + ".filters", **public(filters, **shares))
    module(q + ".experimental", **shares)
    module(q + ".factors", **public(factors))
    one = sector()
    module(q + ".classifiers", **public(classifiers, Sector=one))
    for n in ("morningstar", "fundamentals"):
        module(f"{q}.filters.{n}", **shares)
        module(f"{q}.factors.{n}", MarketCap=market_cap)
        module(f"{q}.classifiers.{n}", Sector=one, SuperSector=one, IndustryGroup=one)
    module(q + ".filters.eventvestor", IsAnnouncedAcqTarget=no_share)
    missing(module("quantopian.optimize", TargetWeights=Weights, TargetPortfolioWeights=Weights, MaximizeAlpha=MaximizeAlpha))
    missing(module("quantopian.optimize.experimental"))
