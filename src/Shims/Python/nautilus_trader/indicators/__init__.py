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
"""nautilus_trader.indicators: QuantroLean's own indicators with the names, modules and behaviour of nautilus_trader
1.231.0 (measured black-box, spec29; see [INDICATORS] in base.py and the notes of each module)."""
from .averages import (AdaptiveMovingAverage, DoubleExponentialMovingAverage, ExponentialMovingAverage,
                       HullMovingAverage, MovingAverage, MovingAverageFactory, MovingAverageType,
                       SimpleMovingAverage, VariableIndexDynamicAverage, WeightedMovingAverage, WilderMovingAverage)
from .base import Indicator
from .fuzzy_candlesticks import FuzzyCandle, FuzzyCandlesticks
from .fuzzy_enums import CandleBodySize, CandleDirection, CandleSize, CandleWickSize
from .momentum import (ChandeMomentumOscillator, CommodityChannelIndex, EfficiencyRatio, PsychologicalLine,
                       RateOfChange, RelativeStrengthIndex, RelativeVolatilityIndex, Stochastics, StochasticsDMethod)
from .spread_analyzer import SpreadAnalyzer
from .trend import (ArcherMovingAveragesTrends, AroonOscillator, Bias, DirectionalMovement, IchimokuCloud,
                    LinearRegression, MovingAverageConvergenceDivergence, Swings)
from .volatility import (AverageTrueRange, BollingerBands, DonchianChannel, KeltnerChannel, KeltnerPosition,
                         VerticalHorizontalFilter, VolatilityRatio)
from .volume import KlingerVolumeOscillator, OnBalanceVolume, Pressure, VolumeWeightedAveragePrice

__all__ = ["AdaptiveMovingAverage", "ArcherMovingAveragesTrends", "AroonOscillator", "AverageTrueRange", "Bias",
           "BollingerBands", "CandleBodySize", "CandleDirection", "CandleSize", "CandleWickSize",
           "ChandeMomentumOscillator", "CommodityChannelIndex", "DirectionalMovement", "DonchianChannel",
           "DoubleExponentialMovingAverage", "EfficiencyRatio", "ExponentialMovingAverage", "FuzzyCandle",
           "FuzzyCandlesticks", "HullMovingAverage", "IchimokuCloud", "Indicator", "KeltnerChannel",
           "KeltnerPosition", "KlingerVolumeOscillator", "LinearRegression", "MovingAverage",
           "MovingAverageConvergenceDivergence", "MovingAverageFactory", "MovingAverageType", "OnBalanceVolume",
           "Pressure", "PsychologicalLine", "RateOfChange", "RelativeStrengthIndex", "RelativeVolatilityIndex",
           "SimpleMovingAverage", "SpreadAnalyzer", "Stochastics", "StochasticsDMethod", "Swings",
           "VariableIndexDynamicAverage", "VerticalHorizontalFilter", "VolatilityRatio", "VolumeWeightedAveragePrice",
           "WeightedMovingAverage", "WilderMovingAverage"]
