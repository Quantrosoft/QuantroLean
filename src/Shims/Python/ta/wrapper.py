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
"""`add_*_ta` of the `ta` shim: every indicator of a group as a column of the DataFrame, with the library's column
names, parameters and order (`vectorized=True` leaves out the ones the library computes in loops)."""
from __future__ import annotations

import pandas as pd

from ta.momentum import (AwesomeOscillatorIndicator, KAMAIndicator, PercentagePriceOscillator,
                         PercentageVolumeOscillator, ROCIndicator, RSIIndicator, StochasticOscillator,
                         StochRSIIndicator, TSIIndicator, UltimateOscillator, WilliamsRIndicator)
from ta.others import CumulativeReturnIndicator, DailyLogReturnIndicator, DailyReturnIndicator
from ta.trend import (MACD, ADXIndicator, AroonIndicator, CCIIndicator, DPOIndicator, EMAIndicator,
                      IchimokuIndicator, KSTIndicator, MassIndex, PSARIndicator, SMAIndicator, STCIndicator,
                      TRIXIndicator, VortexIndicator)
from ta.volatility import AverageTrueRange, BollingerBands, DonchianChannel, KeltnerChannel, UlcerIndex
from ta.volume import (AccDistIndexIndicator, ChaikinMoneyFlowIndicator, EaseOfMovementIndicator,
                       ForceIndexIndicator, MFIIndicator, NegativeVolumeIndexIndicator, OnBalanceVolumeIndicator,
                       VolumePriceTrendIndicator, VolumeWeightedAveragePrice)


def add_volume_ta(df: pd.DataFrame, high: str, low: str, close: str, volume: str, fillna: bool = False,
                  colprefix: str = "", vectorized: bool = False) -> pd.DataFrame:
    h, lo, c, v, p = df[high], df[low], df[close], df[volume], colprefix
    df[f"{p}volume_adi"] = AccDistIndexIndicator(high=h, low=lo, close=c, volume=v, fillna=fillna).acc_dist_index()
    df[f"{p}volume_obv"] = OnBalanceVolumeIndicator(close=c, volume=v, fillna=fillna).on_balance_volume()
    df[f"{p}volume_cmf"] = ChaikinMoneyFlowIndicator(high=h, low=lo, close=c, volume=v,
                                                     fillna=fillna).chaikin_money_flow()
    df[f"{p}volume_fi"] = ForceIndexIndicator(close=c, volume=v, window=13, fillna=fillna).force_index()
    eom = EaseOfMovementIndicator(high=h, low=lo, volume=v, window=14, fillna=fillna)
    df[f"{p}volume_em"] = eom.ease_of_movement()
    df[f"{p}volume_sma_em"] = eom.sma_ease_of_movement()
    df[f"{p}volume_vpt"] = VolumePriceTrendIndicator(close=c, volume=v, fillna=fillna).volume_price_trend()
    df[f"{p}volume_vwap"] = VolumeWeightedAveragePrice(high=h, low=lo, close=c, volume=v, window=14,
                                                       fillna=fillna).volume_weighted_average_price()
    if not vectorized:
        df[f"{p}volume_mfi"] = MFIIndicator(high=h, low=lo, close=c, volume=v, window=14,
                                            fillna=fillna).money_flow_index()
        df[f"{p}volume_nvi"] = NegativeVolumeIndexIndicator(close=c, volume=v, fillna=fillna).negative_volume_index()
    return df


def add_volatility_ta(df: pd.DataFrame, high: str, low: str, close: str, fillna: bool = False,
                      colprefix: str = "", vectorized: bool = False) -> pd.DataFrame:
    h, lo, c, p = df[high], df[low], df[close], colprefix
    bb = BollingerBands(close=c, window=20, window_dev=2, fillna=fillna)
    df[f"{p}volatility_bbm"] = bb.bollinger_mavg()
    df[f"{p}volatility_bbh"] = bb.bollinger_hband()
    df[f"{p}volatility_bbl"] = bb.bollinger_lband()
    df[f"{p}volatility_bbw"] = bb.bollinger_wband()
    df[f"{p}volatility_bbp"] = bb.bollinger_pband()
    df[f"{p}volatility_bbhi"] = bb.bollinger_hband_indicator()
    df[f"{p}volatility_bbli"] = bb.bollinger_lband_indicator()
    kc = KeltnerChannel(close=c, high=h, low=lo, window=10, fillna=fillna)
    df[f"{p}volatility_kcc"] = kc.keltner_channel_mband()
    df[f"{p}volatility_kch"] = kc.keltner_channel_hband()
    df[f"{p}volatility_kcl"] = kc.keltner_channel_lband()
    df[f"{p}volatility_kcw"] = kc.keltner_channel_wband()
    df[f"{p}volatility_kcp"] = kc.keltner_channel_pband()
    df[f"{p}volatility_kchi"] = kc.keltner_channel_hband_indicator()
    df[f"{p}volatility_kcli"] = kc.keltner_channel_lband_indicator()
    dc = DonchianChannel(high=h, low=lo, close=c, window=20, offset=0, fillna=fillna)
    df[f"{p}volatility_dcl"] = dc.donchian_channel_lband()
    df[f"{p}volatility_dch"] = dc.donchian_channel_hband()
    df[f"{p}volatility_dcm"] = dc.donchian_channel_mband()
    df[f"{p}volatility_dcw"] = dc.donchian_channel_wband()
    df[f"{p}volatility_dcp"] = dc.donchian_channel_pband()
    if not vectorized:
        df[f"{p}volatility_atr"] = AverageTrueRange(close=c, high=h, low=lo, window=10,
                                                    fillna=fillna).average_true_range()
        df[f"{p}volatility_ui"] = UlcerIndex(close=c, window=14, fillna=fillna).ulcer_index()
    return df


def add_trend_ta(df: pd.DataFrame, high: str, low: str, close: str, fillna: bool = False, colprefix: str = "",
                 vectorized: bool = False) -> pd.DataFrame:
    h, lo, c, p = df[high], df[low], df[close], colprefix
    m = MACD(close=c, window_slow=26, window_fast=12, window_sign=9, fillna=fillna)
    df[f"{p}trend_macd"] = m.macd()
    df[f"{p}trend_macd_signal"] = m.macd_signal()
    df[f"{p}trend_macd_diff"] = m.macd_diff()
    df[f"{p}trend_sma_fast"] = SMAIndicator(close=c, window=12, fillna=fillna).sma_indicator()
    df[f"{p}trend_sma_slow"] = SMAIndicator(close=c, window=26, fillna=fillna).sma_indicator()
    df[f"{p}trend_ema_fast"] = EMAIndicator(close=c, window=12, fillna=fillna).ema_indicator()
    df[f"{p}trend_ema_slow"] = EMAIndicator(close=c, window=26, fillna=fillna).ema_indicator()
    vortex = VortexIndicator(high=h, low=lo, close=c, window=14, fillna=fillna)
    df[f"{p}trend_vortex_ind_pos"] = vortex.vortex_indicator_pos()
    df[f"{p}trend_vortex_ind_neg"] = vortex.vortex_indicator_neg()
    df[f"{p}trend_vortex_ind_diff"] = vortex.vortex_indicator_diff()
    df[f"{p}trend_trix"] = TRIXIndicator(close=c, window=15, fillna=fillna).trix()
    df[f"{p}trend_mass_index"] = MassIndex(high=h, low=lo, window_fast=9, window_slow=25,
                                           fillna=fillna).mass_index()
    df[f"{p}trend_dpo"] = DPOIndicator(close=c, window=20, fillna=fillna).dpo()
    k = KSTIndicator(close=c, roc1=10, roc2=15, roc3=20, roc4=30, window1=10, window2=10, window3=10, window4=15,
                     nsig=9, fillna=fillna)
    df[f"{p}trend_kst"] = k.kst()
    df[f"{p}trend_kst_sig"] = k.kst_sig()
    df[f"{p}trend_kst_diff"] = k.kst_diff()
    ichi = IchimokuIndicator(high=h, low=lo, window1=9, window2=26, window3=52, visual=False, fillna=fillna)
    df[f"{p}trend_ichimoku_conv"] = ichi.ichimoku_conversion_line()
    df[f"{p}trend_ichimoku_base"] = ichi.ichimoku_base_line()
    df[f"{p}trend_ichimoku_a"] = ichi.ichimoku_a()
    df[f"{p}trend_ichimoku_b"] = ichi.ichimoku_b()
    df[f"{p}trend_stc"] = STCIndicator(close=c, window_slow=50, window_fast=23, cycle=10, smooth1=3, smooth2=3,
                                       fillna=fillna).stc()
    if not vectorized:
        a = ADXIndicator(high=h, low=lo, close=c, window=14, fillna=fillna)
        df[f"{p}trend_adx"] = a.adx()
        df[f"{p}trend_adx_pos"] = a.adx_pos()
        df[f"{p}trend_adx_neg"] = a.adx_neg()
        df[f"{p}trend_cci"] = CCIIndicator(high=h, low=lo, close=c, window=20, constant=0.015, fillna=fillna).cci()
        visual = IchimokuIndicator(high=h, low=lo, window1=9, window2=26, window3=52, visual=True, fillna=fillna)
        df[f"{p}trend_visual_ichimoku_a"] = visual.ichimoku_a()
        df[f"{p}trend_visual_ichimoku_b"] = visual.ichimoku_b()
        aroon = AroonIndicator(high=h, low=lo, window=25, fillna=fillna)
        df[f"{p}trend_aroon_up"] = aroon.aroon_up()
        df[f"{p}trend_aroon_down"] = aroon.aroon_down()
        df[f"{p}trend_aroon_ind"] = aroon.aroon_indicator()
        sar = PSARIndicator(high=h, low=lo, close=c, step=0.02, max_step=0.2, fillna=fillna)
        df[f"{p}trend_psar_up"] = sar.psar_up()
        df[f"{p}trend_psar_down"] = sar.psar_down()
        df[f"{p}trend_psar_up_indicator"] = sar.psar_up_indicator()
        df[f"{p}trend_psar_down_indicator"] = sar.psar_down_indicator()
    return df


def add_momentum_ta(df: pd.DataFrame, high: str, low: str, close: str, volume: str, fillna: bool = False,
                    colprefix: str = "", vectorized: bool = False) -> pd.DataFrame:
    h, lo, c, v, p = df[high], df[low], df[close], df[volume], colprefix
    df[f"{p}momentum_rsi"] = RSIIndicator(close=c, window=14, fillna=fillna).rsi()
    srsi = StochRSIIndicator(close=c, window=14, smooth1=3, smooth2=3, fillna=fillna)
    df[f"{p}momentum_stoch_rsi"] = srsi.stochrsi()
    df[f"{p}momentum_stoch_rsi_k"] = srsi.stochrsi_k()
    df[f"{p}momentum_stoch_rsi_d"] = srsi.stochrsi_d()
    df[f"{p}momentum_tsi"] = TSIIndicator(close=c, window_slow=25, window_fast=13, fillna=fillna).tsi()
    df[f"{p}momentum_uo"] = UltimateOscillator(high=h, low=lo, close=c, window1=7, window2=14, window3=28,
                                               weight1=4.0, weight2=2.0, weight3=1.0,
                                               fillna=fillna).ultimate_oscillator()
    so = StochasticOscillator(high=h, low=lo, close=c, window=14, smooth_window=3, fillna=fillna)
    df[f"{p}momentum_stoch"] = so.stoch()
    df[f"{p}momentum_stoch_signal"] = so.stoch_signal()
    df[f"{p}momentum_wr"] = WilliamsRIndicator(high=h, low=lo, close=c, lbp=14, fillna=fillna).williams_r()
    df[f"{p}momentum_ao"] = AwesomeOscillatorIndicator(high=h, low=lo, window1=5, window2=34,
                                                       fillna=fillna).awesome_oscillator()
    df[f"{p}momentum_roc"] = ROCIndicator(close=c, window=12, fillna=fillna).roc()
    pp = PercentagePriceOscillator(close=c, window_slow=26, window_fast=12, window_sign=9, fillna=fillna)
    df[f"{p}momentum_ppo"] = pp.ppo()
    df[f"{p}momentum_ppo_signal"] = pp.ppo_signal()
    df[f"{p}momentum_ppo_hist"] = pp.ppo_hist()
    pv = PercentageVolumeOscillator(volume=v, window_slow=26, window_fast=12, window_sign=9, fillna=fillna)
    df[f"{p}momentum_pvo"] = pv.pvo()
    df[f"{p}momentum_pvo_signal"] = pv.pvo_signal()
    df[f"{p}momentum_pvo_hist"] = pv.pvo_hist()
    if not vectorized:
        df[f"{p}momentum_kama"] = KAMAIndicator(close=c, window=10, pow1=2, pow2=30, fillna=fillna).kama()
    return df


def add_others_ta(df: pd.DataFrame, close: str, fillna: bool = False, colprefix: str = "") -> pd.DataFrame:
    c, p = df[close], colprefix
    df[f"{p}others_dr"] = DailyReturnIndicator(close=c, fillna=fillna).daily_return()
    df[f"{p}others_dlr"] = DailyLogReturnIndicator(close=c, fillna=fillna).daily_log_return()
    df[f"{p}others_cr"] = CumulativeReturnIndicator(close=c, fillna=fillna).cumulative_return()
    return df


def add_all_ta_features(df: pd.DataFrame, open: str, high: str, low: str, close: str, volume: str,  # noqa: A002
                        fillna: bool = False, colprefix: str = "", vectorized: bool = False) -> pd.DataFrame:
    df = add_volume_ta(df=df, high=high, low=low, close=close, volume=volume, fillna=fillna, colprefix=colprefix,
                       vectorized=vectorized)
    df = add_volatility_ta(df=df, high=high, low=low, close=close, fillna=fillna, colprefix=colprefix,
                           vectorized=vectorized)
    df = add_trend_ta(df=df, high=high, low=low, close=close, fillna=fillna, colprefix=colprefix,
                      vectorized=vectorized)
    df = add_momentum_ta(df=df, high=high, low=low, close=close, volume=volume, fillna=fillna, colprefix=colprefix,
                         vectorized=vectorized)
    return add_others_ta(df=df, close=close, fillna=fillna, colprefix=colprefix)
