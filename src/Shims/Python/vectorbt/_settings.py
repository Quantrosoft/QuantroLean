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
"""vbt.settings: the configuration a vectorbt script reads and changes (portfolio defaults, the index frequency,
the year length for annualized ratios, plotting). Only the keys QuantroLean's engine reads change its results."""
from __future__ import annotations

import copy

import numpy as np


class Config(dict):
    """a dict whose keys are also attributes (settings.portfolio.fees and settings.portfolio['fees'])"""

    def __getattr__(self, name):
        try:
            return self[name]
        except KeyError:
            raise AttributeError(name) from None

    def __setattr__(self, name, value):
        self[name] = value

    def copy(self):
        return copy.deepcopy(self)

    def reset(self):
        """back to the values QuantroLean starts with"""
        base = _defaults().get(self.get("_ql_key", ""), None)
        if base is not None:
            self.clear()
            self.update(base)


def _defaults() -> dict:
    return {
        "portfolio": Config(_ql_key="portfolio", call_seq="default", init_cash=100.0, size=np.inf, size_type="amount",
                            fees=0.0, fixed_fees=0.0, slippage=0.0, reject_prob=0.0, min_size=1e-8, max_size=np.inf,
                            size_granularity=np.nan, lock_cash=False, allow_partial=True, raise_reject=False,
                            val_price=np.inf, accumulate=False, sl_stop=np.nan, sl_trail=False, tp_stop=np.nan,
                            stop_entry_price="close", stop_exit_price="stoplimit", stop_conflict_mode="exit",
                            upon_stop_exit="close", upon_stop_update="override", use_stops=None, log=False,
                            upon_long_conflict="ignore", upon_short_conflict="ignore", upon_dir_conflict="ignore",
                            upon_opposite_entry="reversereduce", signal_direction="longonly", order_direction="both",
                            cash_sharing=False, freq=None, fillna_close=True, trades_type="exittrades", seed=None,
                            stats=Config(), plots=Config()),
        "array_wrapper": Config(_ql_key="array_wrapper", column_only_select=False, group_select=True, freq=None,
                                silence_warnings=False),
        "returns": Config(_ql_key="returns", year_freq="365 days",
                          defaults=Config(start_value=0.0, window=10, minp=None, ddof=1, risk_free=0.0,
                                          levy_alpha=2.0, required_return=0.0, cutoff=0.05)),
        "plotting": Config(_ql_key="plotting", use_widgets=True, show_kwargs=Config(), color_schema=Config(),
                           contrast_color_schema=Config(), themes=Config(), layout=Config(template="vbt_light")),
        "caching": Config(_ql_key="caching", enabled=True, whitelist=[], blacklist=[]),
        "numba": Config(_ql_key="numba", check_func_type=True, check_func_suffix=False),
        "data": Config(_ql_key="data", tz_localize="UTC", tz_convert="UTC", missing_index="nan",
                       missing_columns="raise"),
        "generic": Config(_ql_key="generic", stats=Config(), plots=Config()),
        "signals": Config(_ql_key="signals", stats=Config(), plots=Config()),
        "parallel": Config(_ql_key="parallel"),
        "stats_builder": Config(_ql_key="stats_builder", metrics="all", tags="all", silence_warnings=False),
        "plots_builder": Config(_ql_key="plots_builder"),
        "messaging": Config(_ql_key="messaging", telegram=Config(token=None), giphy=Config(api_key=None)),
        "datetime": Config(_ql_key="datetime", naive_tz="UTC", to_py_timezone=True),
        "config": Config(_ql_key="config"),
        "broadcasting": Config(_ql_key="broadcasting", align_index=False, align_columns=True, index_from="strict",
                               columns_from="stack", ignore_sr_names=True, drop_duplicates=True, keep_raw=False,
                               keep_flex=False, min_one_dim=True),
    }


class Settings(Config):
    """the root of vbt.settings"""

    def set_theme(self, theme, *args, **kwargs):
        self["plotting"]["layout"]["template"] = f"vbt_{theme}"

    def reset(self):
        self.clear()
        self.update(_defaults())

    def register_template(self, *args, **kwargs):
        return None

    def save(self, *args, **kwargs):
        return None

    def load(self, *args, **kwargs):
        return None


settings = Settings()
settings.reset()
