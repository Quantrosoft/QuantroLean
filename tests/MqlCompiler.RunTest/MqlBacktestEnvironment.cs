/* MIT License
Copyright (c) 2025 Quantrosoft Pte. Ltd.

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
*/

using System;
using System.Collections.Generic;
using System.Globalization;
using QuantroLean.Mql.Runtime;
using static QuantroLean.Mql.Runtime.MqlEnums;

namespace QuantroLean.Mql.RunTest
{
    /// <summary>
    /// A bar-driven backtest environment with a broker emulator, so a compiled EA produces a real, deterministic trade
    /// list on historical bars - the basis for the differential test against MetaTrader 5 (the same EA on the same
    /// bars must give the same trades).
    ///
    /// Fidelity model: MT5 "Open prices only". Per bar i the driver calls <see cref="SetBarOpen"/> (quote = the bar's
    /// open), then the EA's OnTick once, then <see cref="PlayBarExtremes"/> which walks the bar's O->H->L->C path (in
    /// bar-direction order) and fills any stop-loss / take-profit the path crosses at the level. A position opened in
    /// OnTick (at the open) is therefore exposed to the same bar's high/low, as in MT5. Market orders only (CTrade
    /// Buy/Sell); pending orders are not emulated yet. Hedging account (MT5 default): several positions may be open at
    /// once; each is closed on its own. Profit = (exit - entry) * dirSign * volume * contractSize, in the account
    /// currency (assumes the profit currency equals the account currency, true for e.g. EURUSD on a USD account); the
    /// spread is applied through bid/ask (buy enters at ask / exits at bid, sell the reverse). Open positions at the
    /// end of the run stay open; the final equity includes their floating P/L, matching MT5 (which does not auto-close).
    ///
    /// Indicators: the moving-average handle is computed for real from the bars (SMA/EMA/SMMA/LWMA on the applied
    /// price), so a moving-average EA trades realistically; the other indicator handles still return the current price
    /// (a known v1 limitation, to be grown as the differential test needs them).
    /// </summary>
    internal sealed class MqlBacktestEnvironment : IMqlEnvironment
    {
        // ---- instrument / account spec -------------------------------------------------------------------------------
        private readonly string _symbol;
        private readonly int _period;          // timeframe in minutes (PERIOD_M1 == 1)
        private readonly double _point;        // one point in price (5-digit forex: 0.00001)
        private readonly int _digits;
        private readonly double _spreadPrice;  // fixed spread in price (spreadPoints * point), used when the bars carry no spread
        private readonly int[] _effSpreadPts;  // per-bar effective spread in points: the bar's own, or the last non-zero before it
        private readonly bool _useBarSpread;   // true when at least one bar carries a spread (then _effSpreadPts drives Ask)
        private readonly double _contractSize; // units per 1.0 lot (forex 100000)
        private readonly double _startBalance;

        // ---- bars ----------------------------------------------------------------------------------------------------
        private readonly MqlRates[] _bars;     // ascending by time
        private readonly long[] _tickTimes;    // MT5's per-bar open-tick time (null => use the bar open time)
        private int _i;                        // index of the current (forming) bar; completed bars are < _i

        // MT5's open-tick time for bar i: the bars file's tickutc column when present, else the bar open time.
        private long TickTime(int i) => _tickTimes != null ? _tickTimes[i] : _bars[i].time;

        // ---- account / broker ----------------------------------------------------------------------------------------
        private double _balance;
        private readonly List<Pos> _positions = new();
        private readonly List<Deal> _deals = new();
        private long _nextTicket = 1;
        private int _selPosIndex = -1;         // PositionSelect / PositionGetTicket cursor
        private int _histFrom, _histTo;        // HistorySelect window (indices into _deals)

        public List<string> Log { get; } = new();
        public IReadOnlyList<Deal> Deals => _deals;
        public IReadOnlyList<Pos> OpenPositions => _positions;
        public double Balance => _balance;
        public int BarCount => _bars.Length;

        public sealed class Pos
        {
            public long Ticket, Magic, Identifier;
            public int Type;                   // POSITION_TYPE_BUY / _SELL
            public double Volume, OpenPrice, Sl, Tp;
            public long OpenTime;
            public string Comment = "";
            public int OpenDealIndex;          // index of the entry deal in _deals
        }

        /// <summary>One MT5 deal: the entry (DEAL_ENTRY_IN) or the exit (DEAL_ENTRY_OUT) of a position.</summary>
        public sealed class Deal
        {
            public long Ticket, Magic, PositionId;
            public int Type;                   // DEAL_TYPE_BUY / _SELL
            public int Entry;                  // DEAL_ENTRY_IN / _OUT
            public double Volume, Price, Profit;
            public long Time;
            public string Symbol = "", Comment = "";
        }

        public MqlBacktestEnvironment(string symbol, int period, MqlRates[] bars,
            int digits = 5, int spreadPoints = 10, double contractSize = 100000.0, double startBalance = 10000.0,
            long[] tickTimes = null)
        {
            _symbol = symbol;
            _period = period;
            _bars = bars ?? throw new ArgumentNullException(nameof(bars));
            // MT5 "Open prices only" stamps a bar's open tick at the bar open time, except on a few low-liquidity minutes
            // where it synthesises the tick at bar open + 30 s (measured: 95 of 31658 EURUSD M1 bars in January 2024).
            // That sub-minute POSITION_TIME shifts the CopyRates(open_time, TimeCurrent()) window of a bar-count hold
            // timer by one bar, so the candlestick EAs' time exits can land one M1 off. _tickTimes carries MT5's exact
            // per-bar tick time when the bars file has a tickutc column (fed from MT5's own tick dump); without it every
            // bar falls back to its open time, which is MT5's rule for the overwhelming majority of bars.
            if (tickTimes != null && tickTimes.Length != _bars.Length)
                throw new ArgumentException($"tickTimes length {tickTimes.Length} != bars {_bars.Length}");
            _tickTimes = tickTimes;
            _digits = digits;
            _point = Math.Pow(10, -digits);
            _spreadPrice = spreadPoints * _point;
            _contractSize = contractSize;
            _startBalance = startBalance;
            _balance = startBalance;

            // MT5 fills a buy at the Ask = bar open + the bar's spread; a bar with spread 0 uses the last non-zero
            // spread before it (measured on the GBE EURUSD reference, "MT4/MT5 (Server2)"). When no bar carries a
            // spread (synthetic bars without the column) the fixed spreadPoints is used instead.
            _effSpreadPts = new int[_bars.Length];
            int carry = spreadPoints;
            bool any = false;
            for (int i = 0; i < _bars.Length; i++)
            {
                if (_bars[i].spread > 0) { carry = _bars[i].spread; any = true; }
                _effSpreadPts[i] = carry;
            }
            _useBarSpread = any;
        }

        // ---- backtest stepping (called by the driver) ---------------------------------------------------------------

        /// <summary>Open bar i: quote = its open. Called before the EA's OnTick for this bar.</summary>
        public void SetBarOpen(int i)
        {
            _i = i;
        }

        /// <summary>
        /// Walk the current bar's O->H->L->C path and fill any SL/TP it crosses (at the level), closing the position.
        /// Order of the extremes follows the bar direction (a down bar sees its low before its high). Called after the
        /// EA's OnTick for this bar.
        /// </summary>
        public void PlayBarExtremes(int i)
        {
            var b = _bars[i];
            bool downFirst = b.close < b.open;   // bear bar: O->L->H->C; bull/flat: O->H->L->C
            long t = TickTime(i);
            if (downFirst)
            {
                ApplyStops(b.low, t);
                ApplyStops(b.high, t);
            }
            else
            {
                ApplyStops(b.high, t);
                ApplyStops(b.low, t);
            }
            ApplyStops(b.close, t);
        }

        // A single price touch: close every open position whose SL or TP the price reaches.
        private void ApplyStops(double price, long time)
        {
            // MT5 fills no SL/TP while the market is closed (the 00:00-00:05 window): it processes no fills until the
            // session opens, then closes by the EA's own logic at the reopening price. A session-open bar can carry a
            // large spread spike (measured 250 points on the Monday open), so an ungated ask touch would trip a short's
            // SL at a level MT5 never fills - the position must wait for 00:05 (measured by "MT4/MT5 (Server2)",
            // Free Robots batch: two short SL closes at 00:02 that MT5 instead closes by time at 00:05).
            if (MarketClosed(time)) return;
            for (int k = _positions.Count - 1; k >= 0; k--)
            {
                var p = _positions[k];
                double hit = double.NaN;
                if (p.Type == POSITION_TYPE_BUY)
                {
                    // buy exits at bid; SL below, TP above
                    double bid = price;
                    if (p.Sl > 0 && bid <= p.Sl) hit = p.Sl;
                    else if (p.Tp > 0 && bid >= p.Tp) hit = p.Tp;
                }
                else
                {
                    // sell exits at ask; SL above, TP below
                    double ask = NormalizeAsk(price);
                    if (p.Sl > 0 && ask >= p.Sl) hit = p.Sl;
                    else if (p.Tp > 0 && ask <= p.Tp) hit = p.Tp;
                }
                if (!double.IsNaN(hit)) CloseAt(k, hit, time);
            }
        }

        /// <summary>At the end of the test MT5 closes every open position at the last bar's Close (comment "end of
        /// test"). The driver calls this after the in-range loop with that price and 23:59:59 of the last bar.</summary>
        public void CloseAllAtEnd(double price, long time)
        {
            // MT5 closes the open position at the last bar's close: a long exits at that close (Bid), a short at the
            // close plus the bar's spread (Ask) - the same side rule as a market close. `price` is the last bar's close
            // and `_i` is still that bar, so SpreadPrice is its effective spread.
            for (int k = _positions.Count - 1; k >= 0; k--)
            {
                double exit = _positions[k].Type == POSITION_TYPE_BUY ? price : NormalizeAsk(price);
                CloseAt(k, exit, time, "end of test");
            }
        }

        /// <summary>The trade session starts at 00:05 server time (measured: EURUSD on GBE, trade 00:05-24:00). An
        /// order in the 00:00-00:05 window is refused "[Market closed]", as in MT5.</summary>
        private bool MarketClosed(long serverTime)
        {
            long tod = ((serverTime % 86400) + 86400) % 86400;
            return tod < 5 * 60;
        }

        // ---- prices --------------------------------------------------------------------------------------------------
        private double SpreadPrice => _useBarSpread ? _effSpreadPts[_i] * _point : _spreadPrice;
        private double CurBid => _bars[_i].open;
        private double CurAsk => NormalizeAsk(_bars[_i].open);
        // MT5's Ask quote is the bid plus the spread, NORMALIZED to the price grid (NormalizeDouble(bid+spread*point,
        // digits)): bid+spread*point in raw binary is up to 1 ulp off the nearest `digits`-digit double, which flips a
        // strict compare against a level computed from the position's open price (measured by "MT4/MT5 (Server2)",
        // case 5: a short exit Ask was 1 ulp high and closed one bar late). The bid stays the raw feed double.
        private double NormalizeAsk(double bid) => Math.Round(bid + SpreadPrice, _digits, MidpointRounding.AwayFromZero);

        private double Field(MqlRates b, int priceType) => priceType switch
        {
            PRICE_CLOSE => b.close,
            PRICE_OPEN => b.open,
            PRICE_HIGH => b.high,
            PRICE_LOW => b.low,
            PRICE_MEDIAN => (b.high + b.low) / 2.0,
            PRICE_TYPICAL => (b.high + b.low + b.close) / 3.0,
            PRICE_WEIGHTED => (b.high + b.low + 2.0 * b.close) / 4.0,
            _ => b.close,
        };

        // ---- IMqlEnvironment: identity, time, logging ----------------------------------------------------------------
        public string Symbol => _symbol;
        public int Period => _period;
        public long TimeCurrent() => TickTime(_i);
        public void Print(string message) => Log.Add(message);
        public void Comment(string message) { }

        // ---- symbol --------------------------------------------------------------------------------------------------
        public double SymbolInfoDouble(string symbol, int property) => property switch
        {
            SYMBOL_BID => CurBid,
            SYMBOL_ASK => CurAsk,
            SYMBOL_LAST => CurBid,
            SYMBOL_POINT => _point,
            SYMBOL_TRADE_TICK_SIZE => _point,
            SYMBOL_TRADE_TICK_VALUE => _point * _contractSize, // value of one point for 1.0 lot (quote==account ccy)
            SYMBOL_VOLUME_MIN => 0.01,
            SYMBOL_VOLUME_MAX => 100.0,
            SYMBOL_VOLUME_STEP => 0.01,
            _ => 0.0,
        };

        public long SymbolInfoInteger(string symbol, int property) => property switch
        {
            SYMBOL_DIGITS => _digits,
            SYMBOL_SPREAD => _useBarSpread ? _effSpreadPts[_i] : (long)Math.Round(_spreadPrice / _point),
            _ => 0,
        };

        public bool SymbolInfoString(string symbol, int propId, ref string value) { value = symbol; return true; }
        public double OrderCalcMargin(int orderType, string symbol, double volume, double price) => volume * _contractSize * price / 100.0;

        // ---- bars ----------------------------------------------------------------------------------------------------
        // A completed bar at shift s (s>=1) is _bars[_i - s] in full; shift 0 is the forming bar (only its open is
        // known, so high=low=close=open), as in MT5 open-prices mode during OnTick.
        private MqlRates BarAtShift(int shift)
        {
            int idx = _i - shift;
            if (idx < 0) return default;
            var b = _bars[idx];
            // The forming bar (shift 0) has only its open so far, and in MT5 "open prices only" OnTick fires on its
            // first tick, so its high/low/close equal the open and its tick volume is 1 (EAs gate "new bar" on that).
            if (shift == 0) { b.high = b.open; b.low = b.open; b.close = b.open; b.tick_volume = 1; b.real_volume = 0; }
            return b;
        }

        public int Bars(string symbol, int period) => _i + 1;
        public int BarsCalculated(int handle) => _i + 1;

        public int CopyRates(string symbol, int period, int start, int count, ref MqlRates[] destination)
        {
            if (count <= 0) return 0;
            if (destination == null || destination.Length != count) destination = new MqlRates[count];
            // MT5: start=0 is the current bar; the destination is filled oldest-first (index count-1 == start).
            int copied = 0;
            for (int k = 0; k < count; k++)
            {
                int shift = start + (count - 1 - k);
                if (_i - shift < 0) { destination[k] = default; continue; }
                destination[k] = BarAtShift(shift);
                copied++;
            }
            return copied == 0 ? 0 : count;
        }

        public int CopyRates(string symbol, int period, long startTime, long stopTime, ref MqlRates[] destination)
        {
            var list = new List<MqlRates>();
            for (int idx = 0; idx <= _i; idx++)
                if (_bars[idx].time >= startTime && _bars[idx].time <= stopTime) list.Add(_bars[idx]);
            destination = list.ToArray();
            return destination.Length;
        }

        public double SeriesDouble(string symbol, int period, int field, int shift)
        {
            var b = BarAtShift(shift);
            return field switch
            {
                0 => b.open,    // iOpen
                1 => b.high,    // iHigh
                2 => b.low,     // iLow
                3 => b.close,   // iClose
                4 => b.tick_volume, // iVolume
                _ => b.close,
            };
        }

        public long SeriesTime(string symbol, int period, int shift) => BarAtShift(shift).time;

        public bool SeriesInfoInteger(string symbol, int period, int propId, ref long value)
        {
            value = propId switch
            {
                SERIES_BARS_COUNT => _i + 1,
                SERIES_FIRSTDATE => _bars.Length > 0 ? _bars[0].time : 0,
                SERIES_SERVER_FIRSTDATE => _bars.Length > 0 ? _bars[0].time : 0,
                SERIES_TERMINAL_FIRSTDATE => _bars.Length > 0 ? _bars[0].time : 0,
                SERIES_LASTBAR_DATE => _bars[_i].time,
                SERIES_SYNCHRONIZED => 1,
                _ => 0,
            };
            return true;
        }

        public int PeriodSeconds(int period) => (period <= 1 ? 1 : period) * 60;
        public int GetLastError() => 0;

        // ---- indicators: a real moving-average handle; others return the current price (v1) --------------------------
        private sealed class MaSpec { public int MaPeriod, MaShift, Method, AppliedPrice; public double[] BaseSeries; }
        private sealed class RsiSpec { public int Period, AppliedPrice; public double[] Series, AvgG, AvgL; }
        private sealed class MacdSpec { public int Fast, Slow, Signal, AppliedPrice; public double[] Main, Sig, Ef, Es; }
        private sealed class StochSpec { public int K, D, Slowing, PriceField; public double[] Main, Sig, Lo, Hi; }
        private sealed class BandsSpec { public int Period, AppliedPrice; public double Dev; public double[] Base, Upper, Lower; }
        private sealed class CciSpec { public int Period, AppliedPrice; public double[] Cci, Sp; }
        private sealed class AtrSpec { public int Period; public double[] Atr, Tr; }
        private sealed class MfiSpec { public int Period, VolumeType; public double[] Mfi; }
        private readonly Dictionary<int, MaSpec> _maHandles = new();
        private readonly Dictionary<int, RsiSpec> _rsiHandles = new();
        private readonly Dictionary<int, MacdSpec> _macdHandles = new();
        private readonly Dictionary<int, StochSpec> _stochHandles = new();
        private readonly Dictionary<int, BandsSpec> _bandsHandles = new();
        private readonly Dictionary<int, CciSpec> _cciHandles = new();
        private readonly Dictionary<int, AtrSpec> _atrHandles = new();
        private readonly Dictionary<int, MfiSpec> _mfiHandles = new();
        private readonly Dictionary<int, double[]> _appliedCache = new();
        private int _nextHandle = 1;

        public int MovingAverageHandle(string symbol, int period, int maPeriod, int maShift, int method, int appliedPrice)
        {
            int h = _nextHandle++;
            _maHandles[h] = new MaSpec { MaPeriod = Math.Max(1, maPeriod), MaShift = maShift, Method = method, AppliedPrice = appliedPrice };
            return h;
        }
        public int MacdHandle(string s, int p, int f, int sl, int sig, int ap)
        {
            int h = _nextHandle++;
            _macdHandles[h] = new MacdSpec { Fast = Math.Max(1, f), Slow = Math.Max(1, sl), Signal = Math.Max(1, sig), AppliedPrice = ap };
            return h;
        }
        public int RsiHandle(string s, int p, int mp, int ap)
        {
            int h = _nextHandle++;
            _rsiHandles[h] = new RsiSpec { Period = Math.Max(1, mp), AppliedPrice = ap };
            return h;
        }
        public int CciHandle(string s, int p, int mp, int ap)
        {
            int h = _nextHandle++;
            _cciHandles[h] = new CciSpec { Period = Math.Max(1, mp), AppliedPrice = ap };
            return h;
        }
        public int AtrHandle(string s, int p, int mp)
        {
            int h = _nextHandle++;
            _atrHandles[h] = new AtrSpec { Period = Math.Max(1, mp) };
            return h;
        }
        public int MfiHandle(string s, int p, int mp, int vt)
        {
            int h = _nextHandle++;
            _mfiHandles[h] = new MfiSpec { Period = Math.Max(1, mp), VolumeType = vt };
            return h;
        }
        public int StochasticHandle(string s, int p, int k, int d, int sw, int m, int pf)
        {
            int h = _nextHandle++;
            _stochHandles[h] = new StochSpec { K = Math.Max(1, k), D = Math.Max(1, d), Slowing = Math.Max(1, sw), PriceField = pf };
            return h;
        }
        public int BandsHandle(string s, int p, int mp, int bshift, double dev, int ap)
        {
            int h = _nextHandle++;
            _bandsHandles[h] = new BandsSpec { Period = Math.Max(1, mp), Dev = dev, AppliedPrice = ap };
            return h;
        }

        public int CopyBuffer(int handle, int bufferNum, int start, int count, ref double[] destination)
        {
            if (count <= 0) return 0;
            // Honour the destination array's as-series flag (ArraySetAsSeries): with it, element [0] is the newest
            // value (shift = start); without it, [0] is the oldest - exactly MT5's CopyBuffer. Carry the flag across a
            // resize, as MT5 resizes the array in place and keeps its flag.
            bool asSeries = MqlProgram.IsSeries(destination);
            if (destination == null || destination.Length != count) { destination = new double[count]; MqlProgram.SetSeries(destination, asSeries); }
            for (int k = 0; k < count; k++)
            {
                int shift = asSeries ? start + k : start + (count - 1 - k);
                destination[k] = IndicatorValue(handle, bufferNum, shift);
            }
            return count;
        }

        private double IndicatorValue(int handle, int bufferNum, int shift)
        {
            if (_maHandles.TryGetValue(handle, out var ma)) return MovingAverage(ma, shift);
            if (_rsiHandles.TryGetValue(handle, out var rsi)) return RsiAt(rsi, shift);
            if (_macdHandles.TryGetValue(handle, out var macd)) return MacdAt(macd, bufferNum, shift);
            if (_stochHandles.TryGetValue(handle, out var st)) return StochAt(st, bufferNum, shift);
            if (_bandsHandles.TryGetValue(handle, out var bd)) return BandsAt(bd, bufferNum, shift);
            if (_cciHandles.TryGetValue(handle, out var cci2)) return CciAt(cci2, shift);
            if (_atrHandles.TryGetValue(handle, out var atr)) return AtrAt(atr, shift);
            if (_mfiHandles.TryGetValue(handle, out var mfi)) return MfiAt(mfi, shift);
            return SeriesDouble(_symbol, _period, 3, Math.Max(0, shift)); // unknown handle: current close (flat)
        }

        // Moving average of the applied price over [shift+maShift .. shift+maShift+maPeriod-1] completed bars.
        private double MovingAverage(MaSpec ma, int shift)
        {
            int baseShift = shift + ma.MaShift;
            int n = ma.MaPeriod;
            if (_i - (baseShift + n - 1) < 0) return 0.0;
            // SMA: MetaTrader's iMA does not re-sum the window each bar. It carries the average forward from the first
            // bar of the loaded history (SimpleMAOnBuffer): seed bar (period-1) with the plain average, then every later
            // bar is prev + (newClose - droppedClose)/period. That recurrence, not a fresh window sum, decides the last
            // floating-point bit, which flips an EA's strict < / > comparison of the price against the MA at an exact
            // tie (price == MA to full precision). We cache that exact series once so a bar's MA matches MT5 bit for bit.
            if (ma.Method == 0)
            {
                if (ma.BaseSeries == null)
                {
                    var p = AppliedSeries(ma.AppliedPrice);
                    var bs = new double[p.Length];
                    double first = 0.0;
                    for (int k = 0; k < n && k < p.Length; k++) first += p[k];
                    if (n - 1 < p.Length) bs[n - 1] = first / n;
                    for (int k = n; k < p.Length; k++) bs[k] = bs[k - 1] + (p[k] - p[k - n]) / n;
                    ma.BaseSeries = bs;
                }
                int b = _i - baseShift;   // base SMA at bar (_i - shift - maShift)
                // Forming bar (b == _i, i.e. shift 0 and MaShift 0): MT5 computes series 0 on a bar whose close is
                // still its open (measured by "MT4/MT5 (Server2)", 28902/31658 ticks differ from the final buffer).
                // Recur one step from the previous final value with the forming close = open.
                if (b == _i && b >= n)
                {
                    var p = AppliedSeries(ma.AppliedPrice);
                    return ma.BaseSeries[b - 1] + (_bars[_i].open - p[b - n]) / n;
                }
                return b >= 0 && b < ma.BaseSeries.Length ? ma.BaseSeries[b] : 0.0;
            }
            switch (ma.Method)
            {
                case 1: // EMA - MetaTrader's from-first-bar recurrence (ExponentialMAOnBuffer), cached over the series.
                {
                    if (ma.BaseSeries == null) ma.BaseSeries = EmaSeries(AppliedSeries(ma.AppliedPrice), n);
                    int b = _i - baseShift;
                    if (b == _i && b >= 1)   // forming bar: close = open
                    {
                        double kf = 2.0 / (n + 1);
                        return _bars[_i].open * kf + ma.BaseSeries[b - 1] * (1 - kf);
                    }
                    return b >= 0 && b < ma.BaseSeries.Length ? ma.BaseSeries[b] : 0.0;
                }
                case 2: // SMMA (Wilder)
                {
                    double smma = 0;
                    for (int s = baseShift + n - 1; s >= baseShift + n - 1 - (n - 1); s--) smma += Field(BarAtShift(s), ma.AppliedPrice);
                    smma /= n;
                    for (int s = baseShift + n - 2; s >= baseShift; s--)
                        smma = (smma * (n - 1) + Field(BarAtShift(s), ma.AppliedPrice)) / n;
                    return smma;
                }
                case 3: // LWMA
                {
                    double sum = 0, wsum = 0; int w = n;
                    for (int s = baseShift; s <= baseShift + n - 1; s++) { sum += Field(BarAtShift(s), ma.AppliedPrice) * w; wsum += w; w--; }
                    return wsum > 0 ? sum / wsum : 0;
                }
                default: // SMA
                {
                    double sum = 0;
                    for (int s = baseShift; s <= baseShift + n - 1; s++) sum += Field(BarAtShift(s), ma.AppliedPrice);
                    return sum / n;
                }
            }
        }

        // The applied price (close/open/high/low/...) of every bar, cached by applied-price id, so an indicator series
        // is built once from the same figures MetaTrader uses.
        private double[] AppliedSeries(int appliedPrice)
        {
            if (_appliedCache.TryGetValue(appliedPrice, out var s)) return s;
            var arr = new double[_bars.Length];
            for (int i = 0; i < _bars.Length; i++) arr[i] = Field(_bars[i], appliedPrice);
            _appliedCache[appliedPrice] = arr;
            return arr;
        }

        // MetaTrader's ExponentialMAOnBuffer: ema[0] = src[0], then ema[i] = src[i]*k + ema[i-1]*(1-k), k = 2/(period+1),
        // carried forward from the first bar (not a fresh window), as for the SMA.
        private static double[] EmaSeries(double[] src, int period)
        {
            int n = src.Length; var e = new double[n];
            if (n == 0) return e;
            double k = 2.0 / (period + 1);
            e[0] = src[0];
            for (int i = 1; i < n; i++) e[i] = src[i] * k + e[i - 1] * (1 - k);
            return e;
        }

        // RSI with Wilder smoothing (MetaTrader iRSI): seed average gain/loss with the plain mean of the first `period`
        // one-bar changes, then avg = (avg*(period-1) + change)/period. Cached over the series. The forming bar (shift
        // 0) is recomputed with close = open (MT5 series-0 behaviour, section "MACD Sample" reference).
        private double RsiAt(RsiSpec r, int shift)
        {
            if (r.Series == null)
            {
                var p = AppliedSeries(r.AppliedPrice); int n = p.Length, per = r.Period;
                var rsi = new double[n]; var ag = new double[n]; var al = new double[n];
                if (n > per)
                {
                    double avgG = 0, avgL = 0;
                    for (int i = 1; i <= per; i++) { double d = p[i] - p[i - 1]; if (d > 0) avgG += d; else avgL += -d; }
                    avgG /= per; avgL /= per;
                    ag[per] = avgG; al[per] = avgL;
                    rsi[per] = avgL == 0 ? 100.0 : 100.0 - 100.0 / (1.0 + avgG / avgL);
                    for (int i = per + 1; i < n; i++)
                    {
                        double d = p[i] - p[i - 1], g = d > 0 ? d : 0, l = d < 0 ? -d : 0;
                        avgG = (avgG * (per - 1) + g) / per; avgL = (avgL * (per - 1) + l) / per;
                        ag[i] = avgG; al[i] = avgL;
                        rsi[i] = avgL == 0 ? 100.0 : 100.0 - 100.0 / (1.0 + avgG / avgL);
                    }
                }
                r.Series = rsi; r.AvgG = ag; r.AvgL = al;
            }
            int b = _i - shift;
            if (b == _i && b > r.Period)   // forming bar: change measured against the forming close = open
            {
                var p = AppliedSeries(r.AppliedPrice);
                double d = _bars[_i].open - p[b - 1], g = d > 0 ? d : 0, l = d < 0 ? -d : 0;
                double aG = (r.AvgG[b - 1] * (r.Period - 1) + g) / r.Period;
                double aL = (r.AvgL[b - 1] * (r.Period - 1) + l) / r.Period;
                return aL == 0 ? 100.0 : 100.0 - 100.0 / (1.0 + aG / aL);
            }
            return b >= 0 && b < r.Series.Length ? r.Series[b] : 0.0;
        }

        // MACD (MetaTrader iMACD): main = EMA(fast) - EMA(slow) of the applied price; the signal line is a SIMPLE MA of
        // the main line over `Signal` bars (MetaTrader's built-in MACD smooths the signal with an SMA, not an EMA).
        // buffer 0 = MAIN, buffer 1 = SIGNAL. The forming bar (shift 0) is recomputed with close = open: MT5's series 0
        // runs on a bar whose close still equals its open ("MT4/MT5 (Server2)" measured 28902/31658 ticks differ from
        // the final buffer; series 1 == the previous bar's final buffer, bit-equal).
        private double MacdAt(MacdSpec m, int bufferNum, int shift)
        {
            if (m.Main == null)
            {
                var p = AppliedSeries(m.AppliedPrice);
                var ef = EmaSeries(p, m.Fast); var es = EmaSeries(p, m.Slow);
                int n = p.Length; var main = new double[n];
                for (int i = 0; i < n; i++) main[i] = ef[i] - es[i];
                // MetaTrader's built-in MACD smooths the signal with SimpleMAOnBuffer(begin = SlowEMA-1): the SMA of the
                // main line starts at bar Slow-1, so the seed sum is main[begin .. begin+per-1], not main[0 .. per-1].
                // Starting the carried-forward recurrence there (not at 0) decides the last FP bit of every signal value.
                var sig = new double[n]; int per = m.Signal; int begin = m.Slow - 1; int startSig = per + begin;
                if (n >= startSig && per > 0)
                {
                    double first = 0; for (int k = begin; k < startSig; k++) first += main[k];
                    sig[startSig - 1] = first / per;
                    for (int k = startSig; k < n; k++) sig[k] = sig[k - 1] + (main[k] - main[k - per]) / per;
                }
                m.Main = main; m.Sig = sig; m.Ef = ef; m.Es = es;
            }
            int b = _i - shift;
            if (b == _i && b >= 1)   // forming bar: EMAs recur one step with close = open
            {
                double kf = 2.0 / (m.Fast + 1), ks = 2.0 / (m.Slow + 1), o = _bars[_i].open;
                double mainForming = (o * kf + m.Ef[b - 1] * (1 - kf)) - (o * ks + m.Es[b - 1] * (1 - ks));
                if (bufferNum != 1) return mainForming;
                int per = m.Signal;
                if (per > 0 && b >= per) return m.Sig[b - 1] + (mainForming - m.Main[b - per]) / per;
                return bufferNum == 1 ? m.Sig[b] : mainForming;
            }
            var buf = bufferNum == 1 ? m.Sig : m.Main;
            return b >= 0 && b < buf.Length ? buf[b] : 0.0;
        }

        // Stochastic oscillator (MetaTrader iStochastic), MetaQuotes' own Indicators\Examples\Stochastic.mq5 order, which
        // decides the last floating-point bit (bit-equal to MT5 on 403012/403012 bars, measured by "MT4/MT5 (Server2)").
        // Per bar j: lowest low (lo) and highest high (hi) over K bars (STO_LOWHIGH; STO_CLOSECLOSE uses the close for
        // both). main = over the last `Slowing` bars, newest first, sumlow += close-lo, sumhigh += hi-lo; main =
        // sumlow/sumhigh*100, and 100 when sumhigh is 0. signal = the RECURSIVE simple average of MovingAverages.mqh
        // SimpleMAOnBuffer over D: first = mean of the first D main, then sig[i] = sig[i-1] + (main[i]-main[i-D])/D (a
        // fresh D-value mean matches only ~1600 values - the recursion carries its rounding bar to bar). First main at
        // bar (K-1)+(Slowing-1), first signal + (D-1). buffer 0 = MAIN, 1 = SIGNAL. The forming bar (shift 0) is the
        // indicator on a bar whose close is still its open (MT5 series 0; series 1 == the previous bar's final buffer).
        private double StochAt(StochSpec st, int bufferNum, int shift)
        {
            if (st.Main == null)
            {
                int n = _bars.Length, K = st.K, sw = st.Slowing, D = st.D;
                var lo = new double[n]; var hi = new double[n]; var main = new double[n]; var sig = new double[n];
                bool cc = st.PriceField == STO_CLOSECLOSE;
                for (int j = K - 1; j < n; j++)
                {
                    double mn = double.MaxValue, mx = double.MinValue;
                    for (int i = j - K + 1; i <= j; i++)
                    {
                        double l = cc ? _bars[i].close : _bars[i].low;
                        double h2 = cc ? _bars[i].close : _bars[i].high;
                        if (l < mn) mn = l;
                        if (h2 > mx) mx = h2;
                    }
                    lo[j] = mn; hi[j] = mx;
                }
                int firstMain = (K - 1) + (sw - 1);
                for (int j = firstMain; j < n; j++)
                {
                    double sumlow = 0, sumhigh = 0;
                    for (int s = 0; s < sw; s++) { int g = j - s; sumlow += _bars[g].close - lo[g]; sumhigh += hi[g] - lo[g]; }
                    main[j] = sumhigh == 0.0 ? 100.0 : sumlow / sumhigh * 100.0;
                }
                int firstSig = firstMain + (D - 1);
                if (n > firstSig && D > 0)
                {
                    double first = 0; for (int k = firstMain; k < firstMain + D; k++) first += main[k];
                    sig[firstSig] = first / D;
                    for (int k = firstSig + 1; k < n; k++) sig[k] = sig[k - 1] + (main[k] - main[k - D]) / D;
                }
                st.Lo = lo; st.Hi = hi; st.Main = main; st.Sig = sig;
            }
            int b = _i - shift;
            int fMain = (st.K - 1) + (st.Slowing - 1);
            if (b == _i && b >= fMain)   // forming bar: bar b has high = low = close = open (MT5 open-prices series 0)
            {
                bool cc = st.PriceField == STO_CLOSECLOSE;
                double o = _bars[_i].open;
                double mn = o, mx = o;
                for (int i = b - st.K + 1; i < b; i++)   // bars b-1..b-K+1 keep their final high/low; bar b is the open
                {
                    double l = cc ? _bars[i].close : _bars[i].low;
                    double h2 = cc ? _bars[i].close : _bars[i].high;
                    if (l < mn) mn = l;
                    if (h2 > mx) mx = h2;
                }
                double sumlow = o - mn, sumhigh = mx - mn;
                for (int s = 1; s < st.Slowing; s++) { int g = b - s; sumlow += _bars[g].close - st.Lo[g]; sumhigh += st.Hi[g] - st.Lo[g]; }
                double mainForming = sumhigh == 0.0 ? 100.0 : sumlow / sumhigh * 100.0;
                if (bufferNum != 1) return mainForming;
                int D = st.D;
                if (D > 0 && b - D >= 0 && b - 1 >= 0) return st.Sig[b - 1] + (mainForming - st.Main[b - D]) / D;
                return st.Sig[b];
            }
            var buf = bufferNum == 1 ? st.Sig : st.Main;
            return b >= 0 && b < buf.Length ? buf[b] : 0.0;
        }

        // Bollinger Bands (MetaTrader iBands), the built-in indicator (NOT Indicators\Examples\BB.mq5, which matches only
        // ~1600 values); bit-equal to MT5 on 402993/402993 bars, measured by "MT4/MT5 (Server2)". base = the recursive
        // simple average of MovingAverages.mqh (seed = the first `period` prices summed NEWEST first / period, then
        // base[i] = base[i-1] + (p[i]-p[i-period])/period). std at bar i: s = 0, then over the window oldest first
        // d = p[j]-base[i], s = fma(d,d,s); std = sqrt(s/period) - the running-sum FMA and that order decide the last FP
        // bit (without FMA 26 bars drift 1 ulp; newest-first or sqrt(s*(1/period)) lose more). upper/lower = base +/-
        // dev*std, valid from bar period-1. buffer 0 = BASE, 1 = UPPER, 2 = LOWER. The forming bar (shift 0) uses the
        // bar's close = open (MT5 open-prices series 0; series 1 == the previous bar's final buffer).
        private double BandsAt(BandsSpec bd, int bufferNum, int shift)
        {
            if (bd.Base == null)
            {
                var p = AppliedSeries(bd.AppliedPrice); int n = p.Length, per = bd.Period;
                var bs = new double[n]; var up = new double[n]; var lo = new double[n];
                if (n >= per && per > 0)
                {
                    double first = 0; for (int k = per - 1; k >= 0; k--) first += p[k];   // seed: newest first
                    bs[per - 1] = first / per;
                    for (int k = per; k < n; k++) bs[k] = bs[k - 1] + (p[k] - p[k - per]) / per;
                    for (int i = per - 1; i < n; i++)
                    {
                        double s = 0;
                        for (int j = i - per + 1; j <= i; j++) { double d = p[j] - bs[i]; s = Math.FusedMultiplyAdd(d, d, s); }
                        double std = Math.Sqrt(s / per);
                        up[i] = bs[i] + bd.Dev * std; lo[i] = bs[i] - bd.Dev * std;
                    }
                }
                bd.Base = bs; bd.Upper = up; bd.Lower = lo;
            }
            int b = _i - shift, pern = bd.Period;
            if (b == _i && b >= pern)   // forming bar: p[b] = open (MT5 open-prices series 0)
            {
                var p = AppliedSeries(bd.AppliedPrice);
                double o = _bars[_i].open;
                double baseF = bd.Base[b - 1] + (o - p[b - pern]) / pern;
                if (bufferNum == 0) return baseF;
                double s = 0;
                for (int j = b - pern + 1; j <= b; j++) { double d = (j == b ? o : p[j]) - baseF; s = Math.FusedMultiplyAdd(d, d, s); }
                double std = Math.Sqrt(s / pern);
                return bufferNum == 1 ? baseF + bd.Dev * std : baseF - bd.Dev * std;
            }
            var buf = bufferNum == 1 ? bd.Upper : bufferNum == 2 ? bd.Lower : bd.Base;
            return b >= 0 && b < buf.Length ? buf[b] : 0.0;
        }

        // CCI (MetaTrader iCCI), the built-in indicator (NOT Indicators\Examples\CCI.mq5); bit-equal to MT5 on
        // 402999/402999 bars, measured by "MT4/MT5 (Server2)". tp = the applied price (PRICE_TYPICAL = (h+l+c)/3);
        // sp = its recursive simple average (seed = the first `period` tp summed newest first / period, then
        // sp[i] = sp[i-1] + (tp[i]-tp[i-period])/period, as for Bands); s = sum over the window of |tp[j]-sp[i]|;
        // d = s*0.015/period evaluated LEFT TO RIGHT, i.e. (s*0.015)/period (the example's s*(0.015/period) differs);
        // cci = (tp[i]-sp[i])/d, first value at bar period-1. The forming bar (shift 0) uses tp = open (H=L=C=open).
        private double CciAt(CciSpec c, int shift)
        {
            if (c.Cci == null)
            {
                var tp = AppliedSeries(c.AppliedPrice); int n = tp.Length, per = c.Period;
                var sp = new double[n]; var cci = new double[n];
                if (n >= per && per > 0)
                {
                    double first = 0; for (int k = per - 1; k >= 0; k--) first += tp[k];   // seed: newest first
                    sp[per - 1] = first / per;
                    for (int k = per; k < n; k++) sp[k] = sp[k - 1] + (tp[k] - tp[k - per]) / per;
                    for (int i = per - 1; i < n; i++)
                    {
                        double s = 0;
                        for (int j = i - per + 1; j <= i; j++) s += Math.Abs(tp[j] - sp[i]);
                        double d = s * 0.015 / per;
                        cci[i] = d == 0.0 ? 0.0 : (tp[i] - sp[i]) / d;
                    }
                }
                c.Cci = cci; c.Sp = sp;
            }
            int b = _i - shift, per2 = c.Period;
            if (b == _i && b >= per2)   // forming bar: tp = open
            {
                var tp = AppliedSeries(c.AppliedPrice);
                double o = _bars[_i].open;
                double spF = c.Sp[b - 1] + (o - tp[b - per2]) / per2;
                double s = 0;
                for (int j = b - per2 + 1; j <= b; j++) s += Math.Abs((j == b ? o : tp[j]) - spF);
                double d = s * 0.015 / per2;
                return d == 0.0 ? 0.0 : (o - spF) / d;
            }
            return b >= 0 && b < c.Cci.Length ? c.Cci[b] : 0.0;
        }

        // ATR (MetaTrader iATR), the built-in indicator (NOT Indicators\Examples\ATR.mq5, whose first value is at index
        // `period`); bit-equal to MT5 on 402999/402999 bars, measured by "MT4/MT5 (Server2)". True range
        // tr[i] = max(high[i],close[i-1]) - min(low[i],close[i-1]), tr[0] = high[0]-low[0]; atr seeded at bar period-1
        // with (tr[0]+..+tr[period-1])/period, then atr[i] = atr[i-1] + (tr[i]-tr[i-period])/period. The forming bar
        // (shift 0) has high = low = close = open, so tr = |open - close[i-1]|.
        private double AtrAt(AtrSpec a, int shift)
        {
            if (a.Atr == null)
            {
                int n = _bars.Length, per = a.Period;
                var tr = new double[n]; var atr = new double[n];
                if (n > 0)
                {
                    tr[0] = _bars[0].high - _bars[0].low;
                    for (int i = 1; i < n; i++)
                    {
                        double pc = _bars[i - 1].close;
                        tr[i] = Math.Max(_bars[i].high, pc) - Math.Min(_bars[i].low, pc);
                    }
                    if (n >= per && per > 0)
                    {
                        double sum = 0; for (int k = 0; k < per; k++) sum += tr[k];
                        atr[per - 1] = sum / per;
                        for (int i = per; i < n; i++) atr[i] = atr[i - 1] + (tr[i] - tr[i - per]) / per;
                    }
                }
                a.Atr = atr; a.Tr = tr;
            }
            int b = _i - shift, pern = a.Period;
            if (b == _i && b >= pern)   // forming bar: high = low = close = open, so tr = |open - prev close|
            {
                double trF = Math.Abs(_bars[_i].open - _bars[b - 1].close);
                return a.Atr[b - 1] + (trF - a.Tr[b - pern]) / pern;
            }
            return b >= 0 && b < a.Atr.Length ? a.Atr[b] : 0.0;
        }

        // MFI (MetaTrader iMFI), the built-in indicator (NOT Indicators\Examples\MFI.mq5, which sums the flows newest
        // first with multiply+add). tp[k] = (high[k]+low[k]+close[k])/3; for each bar i >= period a FRESH sum over
        // k = i-period+1 .. i, OLDEST first: if tp[k] > tp[k-1] pos = fma(volume[k], tp[k], pos); if tp[k] < tp[k-1]
        // neg = fma(volume[k], tp[k], neg) (equal: no flow) - a fused multiply-add, as the std of iBands; then
        // mfi = neg != 0 ? 100 - 100/(1 + pos/neg) : 100. First value at index `period` (the flow needs tp[k-1]).
        // Volume is the bar tick volume (VOLUME_TICK). Bit-equal to MT5 on 402998/402998 (MFI 14) and 402975/402975
        // (MFI 37), measured by "MT4/MT5 (Server2)". The forming bar (shift 0) has tp = open (H=L=C=open) and tick
        // volume 1.
        private double MfiAt(MfiSpec m, int shift)
        {
            int per = m.Period;
            double Tp(int k) => (_bars[k].high + _bars[k].low + _bars[k].close) / 3.0;
            if (m.Mfi == null)
            {
                int n = _bars.Length;
                var mfi = new double[n];
                if (n > per && per > 0)
                {
                    for (int i = per; i < n; i++)
                    {
                        double pos = 0, neg = 0;
                        for (int k = i - per + 1; k <= i; k++)
                        {
                            double tpk = Tp(k), tpp = Tp(k - 1);
                            if (tpk > tpp) pos = Math.FusedMultiplyAdd(_bars[k].tick_volume, tpk, pos);
                            else if (tpk < tpp) neg = Math.FusedMultiplyAdd(_bars[k].tick_volume, tpk, neg);
                        }
                        mfi[i] = neg != 0.0 ? 100.0 - 100.0 / (1.0 + pos / neg) : 100.0;
                    }
                }
                m.Mfi = mfi;
            }
            int b = _i - shift;
            if (b == _i && b >= per)   // forming bar: tp = open, tick volume 1
            {
                double oTp = _bars[_i].open;
                double pos = 0, neg = 0;
                for (int k = b - per + 1; k <= b; k++)
                {
                    double tpk = k == b ? oTp : Tp(k);
                    double tpp = Tp(k - 1);                 // k-1 < b always (k <= b), so the previous tp is final
                    double vol = k == b ? 1.0 : (double)_bars[k].tick_volume;
                    if (tpk > tpp) pos = Math.FusedMultiplyAdd(vol, tpk, pos);
                    else if (tpk < tpp) neg = Math.FusedMultiplyAdd(vol, tpk, neg);
                }
                return neg != 0.0 ? 100.0 - 100.0 / (1.0 + pos / neg) : 100.0;
            }
            return b >= 0 && b < m.Mfi.Length ? m.Mfi[b] : 0.0;
        }

        // ---- account / terminal --------------------------------------------------------------------------------------
        private double Floating()
        {
            double f = 0;
            foreach (var p in _positions)
            {
                double cur = p.Type == POSITION_TYPE_BUY ? CurBid : CurAsk;
                int dir = p.Type == POSITION_TYPE_BUY ? 1 : -1;
                f += (cur - p.OpenPrice) * dir * p.Volume * _contractSize;
            }
            return f;
        }

        public double AccountInfoDouble(int property) => property switch
        {
            ACCOUNT_BALANCE => _balance,
            ACCOUNT_EQUITY => _balance + Floating(),
            ACCOUNT_MARGIN_FREE => _balance + Floating(),
            ACCOUNT_PROFIT => Floating(),
            _ => 0.0,
        };

        public long AccountInfoInteger(int property) => property switch
        {
            ACCOUNT_MARGIN_MODE => ACCOUNT_MARGIN_MODE_RETAIL_HEDGING,
            ACCOUNT_LEVERAGE => 100,
            _ => 0,
        };

        public long TerminalInfoInteger(int property) => property switch { TERMINAL_TRADE_ALLOWED => 1, _ => 0 };
        public string TerminalInfoString(int property) => "";
        public long MqlInfoInteger(int propId) => 0;
        public string MqlInfoString(int propId) => "";

        // ---- trade history (deals) -----------------------------------------------------------------------------------
        public bool HistorySelect(long from, long to)
        {
            _histFrom = 0; _histTo = _deals.Count;
            return true;
        }
        public int HistoryDealsTotal() => _deals.Count;
        public long HistoryDealGetTicket(int index) => (index >= 0 && index < _deals.Count) ? _deals[index].Ticket : 0;
        private Deal DealByTicket(long ticket) => _deals.Find(d => d.Ticket == ticket);
        public string HistoryDealGetString(long ticket, int property)
        {
            var d = DealByTicket(ticket); if (d == null) return "";
            return property == DEAL_SYMBOL ? d.Symbol : property == DEAL_COMMENT ? d.Comment : "";
        }
        public long HistoryDealGetInteger(long ticket, int property)
        {
            var d = DealByTicket(ticket); if (d == null) return 0;
            return property switch
            {
                DEAL_TICKET => d.Ticket,
                DEAL_TIME => d.Time,
                DEAL_TYPE => d.Type,
                DEAL_ENTRY => d.Entry,
                DEAL_MAGIC => d.Magic,
                _ => 0,
            };
        }
        public double HistoryDealGetDouble(long ticket, int property)
        {
            var d = DealByTicket(ticket); if (d == null) return 0;
            return property switch { DEAL_VOLUME => d.Volume, DEAL_PRICE => d.Price, DEAL_PROFIT => d.Profit, _ => 0.0 };
        }

        // ---- positions -----------------------------------------------------------------------------------------------
        public int PositionsTotal() => _positions.Count;
        public bool PositionSelect(string symbol)
        {
            _selPosIndex = _positions.FindIndex(p => p.Type >= 0 && symbol == _symbol);
            return _selPosIndex >= 0;
        }
        public string PositionGetSymbol(int index) { _selPosIndex = index; return (index >= 0 && index < _positions.Count) ? _symbol : ""; }
        public long PositionGetTicket(int index) { _selPosIndex = index; return (index >= 0 && index < _positions.Count) ? _positions[index].Ticket : 0; }
        private Pos Sel => (_selPosIndex >= 0 && _selPosIndex < _positions.Count) ? _positions[_selPosIndex] : null;
        public long PositionGetInteger(int property)
        {
            var p = Sel; if (p == null) return 0;
            return property switch
            {
                POSITION_TICKET => p.Ticket,
                POSITION_TYPE => p.Type,
                POSITION_MAGIC => p.Magic,
                POSITION_IDENTIFIER => p.Identifier,
                POSITION_TIME => p.OpenTime,
                _ => 0,
            };
        }
        public double PositionGetDouble(int property)
        {
            var p = Sel; if (p == null) return 0;
            double cur = p.Type == POSITION_TYPE_BUY ? CurBid : CurAsk;
            int dir = p.Type == POSITION_TYPE_BUY ? 1 : -1;
            return property switch
            {
                POSITION_VOLUME => p.Volume,
                POSITION_PRICE_OPEN => p.OpenPrice,
                POSITION_SL => p.Sl,
                POSITION_TP => p.Tp,
                POSITION_PRICE_CURRENT => cur,
                POSITION_PROFIT => (cur - p.OpenPrice) * dir * p.Volume * _contractSize,
                _ => 0.0,
            };
        }
        public string PositionGetString(int property)
        {
            var p = Sel; if (p == null) return "";
            return property == POSITION_SYMBOL ? _symbol : property == POSITION_COMMENT ? p.Comment : "";
        }

        // ---- trade operations ----------------------------------------------------------------------------------------
        public bool PositionOpen(string symbol, int orderType, double volume, double price,
            double sl, double tp, long magic, string comment)
        {
            if (orderType != ORDER_TYPE_BUY && orderType != ORDER_TYPE_SELL) return false; // market only (v1)
            if (MarketClosed(TickTime(_i))) { Log.Add("[Market closed] open refused"); return false; }
            int posType = orderType == ORDER_TYPE_BUY ? POSITION_TYPE_BUY : POSITION_TYPE_SELL;
            double fill = orderType == ORDER_TYPE_BUY ? CurAsk : CurBid;
            if (price > 0) fill = orderType == ORDER_TYPE_BUY ? Math.Max(price, 0) : price; // respect an explicit price, else market
            fill = orderType == ORDER_TYPE_BUY ? CurAsk : CurBid; // CTrade passes the market price; always fill at market (v1)
            long ticket = _nextTicket++;
            var entry = new Deal
            {
                Ticket = ticket, PositionId = ticket, Magic = magic, Symbol = symbol,
                Type = orderType == ORDER_TYPE_BUY ? DEAL_TYPE_BUY : DEAL_TYPE_SELL, Entry = DEAL_ENTRY_IN,
                Volume = volume, Price = fill, Profit = 0, Time = TickTime(_i), Comment = comment ?? "",
            };
            _deals.Add(entry);
            _positions.Add(new Pos
            {
                Ticket = ticket, Identifier = ticket, Magic = magic, Type = posType, Volume = volume,
                OpenPrice = fill, Sl = sl, Tp = tp, OpenTime = TickTime(_i), Comment = comment ?? "",
                OpenDealIndex = _deals.Count - 1,
            });
            Log.Add($"OPEN #{ticket} {(posType == POSITION_TYPE_BUY ? "BUY" : "SELL")} {volume} {symbol} @ {fill.ToString("F" + _digits, CultureInfo.InvariantCulture)}");
            return true;
        }

        // Close the position at index k at the given price (for SL/TP) - records the exit deal and realizes profit.
        private void CloseAt(int k, double price, long time, string commentOverride = null)
        {
            var p = _positions[k];
            int dir = p.Type == POSITION_TYPE_BUY ? 1 : -1;
            // MT5 posts each deal's profit rounded to the account currency's 2 decimals (cents), and the balance is the
            // sum of those rounded figures. Leaving it unrounded let a -0.0003 count as a loss (or a +0.0003 break the
            // run) in an EA that scans deal history by profit sign, which shifted the EA's own position sizing.
            double profit = Math.Round((price - p.OpenPrice) * dir * p.Volume * _contractSize, 2, MidpointRounding.AwayFromZero);
            _balance += profit;
            _deals.Add(new Deal
            {
                Ticket = _nextTicket++, PositionId = p.Ticket, Magic = p.Magic, Symbol = _symbol,
                Type = p.Type == POSITION_TYPE_BUY ? DEAL_TYPE_SELL : DEAL_TYPE_BUY, Entry = DEAL_ENTRY_OUT,
                Volume = p.Volume, Price = price, Profit = profit, Time = time, Comment = commentOverride ?? p.Comment,
            });
            Log.Add($"CLOSE #{p.Ticket} @ {price.ToString("F" + _digits, CultureInfo.InvariantCulture)} profit {profit.ToString("F2", CultureInfo.InvariantCulture)}");
            _positions.RemoveAt(k);
        }

        private bool CloseMarket(int k)
        {
            var p = _positions[k];
            double price = p.Type == POSITION_TYPE_BUY ? CurBid : CurAsk;
            CloseAt(k, price, TickTime(_i));
            return true;
        }

        public bool PositionClose(string symbol, long deviation, long magic)
        {
            if (MarketClosed(TickTime(_i))) { Log.Add("[Market closed] close refused"); return false; }
            bool any = false;
            for (int k = _positions.Count - 1; k >= 0; k--)
                if (symbol == _symbol && (magic == 0 || _positions[k].Magic == magic)) { CloseMarket(k); any = true; }
            return any;
        }

        public bool PositionCloseByTicket(long ticket, long deviation)
        {
            if (MarketClosed(TickTime(_i))) { Log.Add("[Market closed] close refused"); return false; }
            int k = _positions.FindIndex(p => p.Ticket == ticket);
            if (k < 0) return false;
            return CloseMarket(k);
        }

        public bool PositionModify(string symbol, double sl, double tp, long magic)
        {
            bool any = false;
            foreach (var p in _positions)
                if (symbol == _symbol && (magic == 0 || p.Magic == magic)) { p.Sl = sl; p.Tp = tp; any = true; }
            return any;
        }

        public bool PositionModifyByTicket(long ticket, double sl, double tp)
        {
            var p = _positions.Find(x => x.Ticket == ticket);
            if (p == null) return false;
            p.Sl = sl; p.Tp = tp; return true;
        }
    }
}
