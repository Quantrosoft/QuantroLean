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
"""`technical.consensus.Consensus`: a vote of many indicators. Each evaluate_* call adds the indicator's columns to
the object's own copy of the frame plus a buy_<name> / sell_<name> column that holds the vote's weight where the
indicator's rule fires (NaN elsewhere); score() turns the votes into 0..100 per side."""
from __future__ import annotations

import pandas as pd

import talib
import talib.abstract as ta
from technical._ops import rolling
from technical.qtpylib import crossed_above


class Consensus:
    def __init__(self, dataframe: pd.DataFrame):
        self.dataframe = dataframe.copy()
        self.buy_weights = 0
        self.sell_weights = 0

    # ------------------------------------------------------------ bookkeeping
    def _weights(self, impact_buy, impact_sell):
        self.buy_weights = self.buy_weights + impact_buy
        self.sell_weights = self.sell_weights + impact_sell

    def _vote(self, buy_mask, sell_mask, name, impact_buy, impact_sell, scale=True):
        df = self.dataframe
        df.loc[buy_mask, f"buy_{name}"] = 1 * impact_buy if scale else impact_buy
        df.loc[sell_mask, f"sell_{name}"] = 1 * impact_sell if scale else impact_sell

    def score(self, prefix="consensus", smooth=None):
        """per side: sum of the votes / total weight x 100, optionally a rolling mean over `smooth` bars; plus the
        agreement (sum of votes) and disagreement (number of vote columns minus the sum)"""
        df = self.dataframe
        votes = df.filter(regex="^(buy|sell)_.*").fillna(0)
        buys, sells = votes.filter(regex="^(buy)_.*"), votes.filter(regex="^(sell)_.*")
        df.loc[:, f"{prefix}_score_sell"] = sells.sum(axis=1) / self.sell_weights * 100
        df.loc[:, f"{prefix}_score_buy"] = buys.sum(axis=1) / self.buy_weights * 100
        if smooth is not None:
            df[f"{prefix}_score_buy"] = rolling(df[f"{prefix}_score_buy"], smooth, "mean")
            df[f"{prefix}_score_sell"] = rolling(df[f"{prefix}_score_sell"], smooth, "mean")
        return {
            "sell": df[f"{prefix}_score_sell"],
            "buy": df[f"{prefix}_score_buy"],
            "buy_agreement": buys.sum(axis=1),
            "sell_agreement": sells.sum(axis=1),
            "buy_disagreement": buys.count(axis=1) - buys.sum(axis=1),
            "sell_disagreement": sells.count(axis=1) - sells.sum(axis=1),
        }

    # ------------------------------------------------------------ oscillators
    def evaluate_rsi(self, period=14, prefix="rsi", impact_buy=1, impact_sell=1):
        self._weights(impact_buy, impact_sell)
        df, name = self.dataframe, f"{prefix}_{period}"
        df[name] = ta.RSI(df, timeperiod=period)
        self._vote(df[name] < 30, df[name] > 70, name, impact_buy, impact_sell)

    def evaluate_stoch(self, prefix="stoch", impact_buy=1, impact_sell=1):
        """fast stochastic 5 / 3 (SMA)"""
        self._weights(impact_buy, impact_sell)
        df, name = self.dataframe, f"{prefix}"
        fast = ta.STOCHF(df, 5, 3, 0)
        df[f"{name}_fastd"] = fast["fastd"]
        df[f"{name}_fastk"] = fast["fastk"]
        self._vote(df[f"{name}_fastk"] < 20, df[f"{name}_fastk"] > 80, name, impact_buy, impact_sell)

    def evaluate_stoch_rsi(self, period=14, smoothd=3, smoothk=3, prefix="stoch_rsi", impact_buy=1, impact_sell=1):
        """stochastic of the RSI over `period` bars, %K = its `smoothk` mean x 100"""
        self._weights(impact_buy, impact_sell)
        df, name = self.dataframe, f"{prefix}_{period}"
        rsi_col = f"rsi_{period}"
        df[rsi_col] = ta.RSI(df, timeperiod=period)
        lo, hi = rolling(df[rsi_col], period, "min"), rolling(df[rsi_col], period, "max")
        position = (df[rsi_col] - lo) / (hi - lo)
        df[f"{name}_fastk"] = rolling(position, smoothk, "mean") * 100
        df[f"{name}_fastd"] = rolling(df[f"{name}_fastk"], smoothd, "mean")
        self._vote(df[f"{name}_fastk"] < 20, df[f"{name}_fastk"] > 80, name, impact_buy, impact_sell)

    def _macd_columns(self):
        df = self.dataframe
        macd = ta.MACD(df)
        df["macd"], df["macdsignal"], df["macdhist"] = macd["macd"], macd["macdsignal"], macd["macdhist"]
        return df

    def evaluate_macd_cross_over(self, prefix="macd_crossover", impact_buy=2, impact_sell=2):
        self._weights(impact_buy, impact_sell)
        df = self._macd_columns()
        self._vote(crossed_above(df["macd"], df["macdsignal"]), crossed_above(df["macdsignal"], df["macd"]),
                   prefix, impact_buy, impact_sell)
        return df

    def evaluate_macd(self, prefix="macd", impact_buy=1, impact_sell=1):
        self._weights(impact_buy, impact_sell)
        df = self._macd_columns()
        buy = (df["macd"] > df["macdsignal"]) & (df["macd"] > 0)
        sell = (df["macd"] < df["macdsignal"]) & (df["macd"] < 0)
        self._vote(buy, sell, prefix, impact_buy, impact_sell, scale=False)
        return df

    def evaluate_laguerre(self, prefix="lag", impact_buy=1, impact_sell=1):
        from technical.indicators import laguerre
        self._weights(impact_buy, impact_sell)
        df, name = self.dataframe, f"{prefix}"
        df[name] = laguerre(df)
        self._vote(df[name] < 0.1, df[name] > 0.9, name, impact_buy, impact_sell)

    def evaluate_osc(self, period=12, prefix="osc", impact_buy=1, impact_sell=1):
        from technical.indicators import osc
        self._weights(impact_buy, impact_sell)
        df, name = self.dataframe, f"{prefix}_{period}"
        df[name] = osc(df, period)
        self._vote(df[name] < 0.3, df[name] > 0.8, name, impact_buy, impact_sell)

    def evaluate_cmf(self, period=12, prefix="cmf", impact_buy=1, impact_sell=1):
        from technical.indicators import cmf
        self._weights(impact_buy, impact_sell)
        df, name = self.dataframe, f"{prefix}_{period}"
        df[name] = cmf(df, period)
        self._vote(df[name] > 0.5, df[name] < -0.5, name, impact_buy, impact_sell)

    def evaluate_cci(self, period=20, prefix="cci", impact_buy=1, impact_sell=1, sell_signal=100, buy_signal=-100):
        self._weights(impact_buy, impact_sell)
        df, name = self.dataframe, f"{prefix}_{period}"
        df[name] = ta.CCI(df, timeperiod=period)
        self._vote(df[name] < buy_signal, df[name] > sell_signal, name, impact_buy, impact_sell)

    def evaluate_cmo(self, period=20, prefix="cmo", impact_buy=1, impact_sell=1):
        self._weights(impact_buy, impact_sell)
        df, name = self.dataframe, f"{prefix}_{period}"
        df[name] = ta.CMO(df, timeperiod=period)
        self._vote(df[name] < -50, df[name] > 50, name, impact_buy, impact_sell)

    def evaluate_ultimate_oscilator(self, prefix="uo", impact_buy=1, impact_sell=1):
        self._weights(impact_buy, impact_sell)
        df, name = self.dataframe, f"{prefix}"
        df[name] = ta.ULTOSC(df)
        self._vote(df[name] < 30, df[name] > 70, name, impact_buy, impact_sell)

    def evaluate_williams(self, prefix="williams", impact_buy=1, impact_sell=1):
        from technical.indicators import williams_percent
        self._weights(impact_buy, impact_sell)
        df, name = self.dataframe, f"{prefix}"
        df[name] = williams_percent(df)
        self._vote(df[name] < -80, df[name] > -20, name, impact_buy, impact_sell)

    def evaluate_momentum(self, period=20, prefix="momentum", impact_buy=1, impact_sell=1):
        """votes buy when the `period`-bar price change is above 100, sell below 100 (the library's thresholds)"""
        self._weights(impact_buy, impact_sell)
        df, name = self.dataframe, f"{prefix}_{period}"
        df[name] = ta.MOM(df, timeperiod=period)
        self._vote(df[name] > 100, df[name] < 100, name, impact_buy, impact_sell)

    def evaluate_adx(self, period=14, prefix="adx", trend_line=25, use_di=True, impact_buy=1, impact_sell=1):
        self._weights(impact_buy, impact_sell)
        df, name = self.dataframe, f"{prefix}_{period}"
        df[name] = ta.ADX(df, timeperiod=period)
        trending = df[name] > trend_line
        if use_di:
            df[f"{name}_plus_di"] = ta.PLUS_DI(df, timeperiod=period)
            df[f"{name}_minus_di"] = ta.MINUS_DI(df, timeperiod=period)
            self._vote(trending & (df[f"{name}_plus_di"] > df[f"{name}_minus_di"]),
                       trending & (df[f"{name}_plus_di"] < df[f"{name}_minus_di"]), name, impact_buy, impact_sell)
        else:
            self._vote(trending, trending, name, impact_buy, impact_sell)

    def evaluate_ao(self, prefix="ao", impact_buy=1, impact_sell=1):
        from technical.qtpylib import awesome_oscillator
        self._weights(impact_buy, impact_sell)
        df, name = self.dataframe, f"{prefix}"
        df[name] = awesome_oscillator(df)
        self._vote(df[name] > (df[name].shift(1) + 0.05), df[name] < (df[name].shift(1) - 0.05), name,
                   impact_buy, impact_sell)

    def evaluate_bbp(self, period=13, prefix="bbp", impact_buy=1, impact_sell=1):
        """bulls / bears power around an EMA of the close"""
        self._weights(impact_buy, impact_sell)
        df, name = self.dataframe, f"{prefix}_{period}"
        df[f"{name}_ema"] = ta.EMA(df, timeperiod=period)
        df[f"{name}_bulls"] = df["high"] - df[f"{name}_ema"]
        df[f"{name}_bears"] = df["low"] - df[f"{name}_ema"]
        ema_up = df[f"{name}_ema"] > df[f"{name}_ema"].shift(1)
        ema_down = df[f"{name}_ema"] < df[f"{name}_ema"].shift(1)
        self._vote(ema_up & (df[f"{name}_bulls"] > df[f"{name}_bulls"].shift(1)),
                   ema_down & (df[f"{name}_bears"] > df[f"{name}_bears"].shift(1)), name, impact_buy, impact_sell)

    # ------------------------------------------------------------ moving averages
    def _vs_price(self, name, field, buy_below, impact_buy, impact_sell):
        """buy where the average is below the price (buy_below) or above it, sell on the other side"""
        df = self.dataframe
        below, above = df[name] < df[field], df[name] > df[field]
        self._vote(below if buy_below else above, above if buy_below else below, name, impact_buy, impact_sell)

    def evaluate_hull(self, period=9, field="close", prefix="hull", impact_buy=1, impact_sell=1):
        self._weights(impact_buy, impact_sell)
        df, name = self.dataframe, f"{prefix}_{field}_{period}"
        df[name] = talib.HMA(df[field], timeperiod=period)
        self._vs_price(name, field, False, impact_buy, impact_sell)

    def evaluate_vwma(self, period=9, prefix="vwma", impact_buy=1, impact_sell=1):
        from technical.indicators import vwma
        self._weights(impact_buy, impact_sell)
        df, name = self.dataframe, f"{prefix}_{period}"
        df[name] = vwma(df, period)
        self._vs_price(name, "close", False, impact_buy, impact_sell)

    # the library hands `field` to TA-Lib's abstract API as an unknown keyword, which it ignores: the average is
    # always over the close, the comparison is against `field`
    def evaluate_tema(self, period, field="close", prefix="tema", impact_buy=1, impact_sell=1):
        self._weights(impact_buy, impact_sell)
        df, name = self.dataframe, f"{prefix}_{field}_{period}"
        df[name] = ta.TEMA(df, timeperiod=period)
        self._vs_price(name, field, True, impact_buy, impact_sell)

    def evaluate_ema(self, period, field="close", prefix="ema", impact_buy=1, impact_sell=1):
        self._weights(impact_buy, impact_sell)
        df, name = self.dataframe, f"{prefix}_{field}_{period}"
        df[name] = ta.EMA(df, timeperiod=period)
        self._vs_price(name, field, True, impact_buy, impact_sell)

    def evaluate_sma(self, period, field="close", prefix="sma", impact_buy=1, impact_sell=1):
        self._weights(impact_buy, impact_sell)
        df, name = self.dataframe, f"{prefix}_{field}_{period}"
        df[name] = ta.SMA(df, timeperiod=period)
        self._vs_price(name, field, True, impact_buy, impact_sell)

    def evaluate_ichimoku(self, prefix="ichimoku", impact_buy=1, impact_sell=1):
        """buy while both leading spans are above the open, sell while both are below"""
        from technical.indicators import ichimoku
        self._weights(impact_buy, impact_sell)
        df, name = self.dataframe, f"{prefix}"
        cloud = ichimoku(df)
        for key in ("tenkan_sen", "kijun_sen", "senkou_span_a", "senkou_span_b", "chikou_span"):
            df[f"{name}_{key}"] = cloud[key]
        a, b, o = df[f"{name}_senkou_span_a"], df[f"{name}_senkou_span_b"], df["open"]
        self._vote((a > o) & (b > o), (a < o) & (b < o), name, impact_buy, impact_sell, scale=False)

    # ------------------------------------------------------------ nesting
    def evaluate_consensus(self, consensus, prefix, smooth=0, buy_score=80, sell_score=80, impact_buy=1,
                           impact_sell=1, average=False):
        """folds another Consensus in: its score columns <prefix>__buy / __sell, and a vote where its buy score is
        above buy_score / its sell score at least sell_score - weighted with impact (average) or with the other
        consensus' total weights times impact"""
        if average:
            self._weights(impact_buy, impact_sell)
        else:
            self._weights(consensus.buy_weights, consensus.sell_weights)
        df, name = self.dataframe, f"{prefix}_"
        result = consensus.score(smooth=smooth) if smooth > 0 else consensus.score()
        df[f"{name}_buy"] = result["buy"]
        df[f"{name}_sell"] = result["sell"]
        buy, sell = df[f"{name}_buy"] > buy_score, df[f"{name}_sell"] >= sell_score
        if average:
            self._vote(buy, sell, name, impact_buy, impact_sell)
        else:
            self._vote(buy, sell, name, consensus.buy_weights * impact_buy, consensus.sell_weights * impact_sell,
                       scale=False)
