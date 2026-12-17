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
        private int _i;                        // index of the current (forming) bar; completed bars are < _i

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
            int digits = 5, int spreadPoints = 10, double contractSize = 100000.0, double startBalance = 10000.0)
        {
            _symbol = symbol;
            _period = period;
            _bars = bars ?? throw new ArgumentNullException(nameof(bars));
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
            if (downFirst)
            {
                ApplyStops(b.low, b.time);
                ApplyStops(b.high, b.time);
            }
            else
            {
                ApplyStops(b.high, b.time);
                ApplyStops(b.low, b.time);
            }
            ApplyStops(b.close, b.time);
        }

        // A single price touch: close every open position whose SL or TP the price reaches.
        private void ApplyStops(double price, long time)
        {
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
                    double ask = price + SpreadPrice;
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
            for (int k = _positions.Count - 1; k >= 0; k--) CloseAt(k, price, time, "end of test");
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
        private double CurAsk => _bars[_i].open + SpreadPrice;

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
        public long TimeCurrent() => _bars[_i].time;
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
        private sealed class MaSpec { public int MaPeriod, MaShift, Method, AppliedPrice; public double[] BaseSma; }
        private readonly Dictionary<int, MaSpec> _maHandles = new();
        private int _nextHandle = 1;

        public int MovingAverageHandle(string symbol, int period, int maPeriod, int maShift, int method, int appliedPrice)
        {
            int h = _nextHandle++;
            _maHandles[h] = new MaSpec { MaPeriod = Math.Max(1, maPeriod), MaShift = maShift, Method = method, AppliedPrice = appliedPrice };
            return h;
        }
        public int MacdHandle(string s, int p, int f, int sl, int sig, int ap) => _nextHandle++;
        public int RsiHandle(string s, int p, int mp, int ap) => _nextHandle++;
        public int CciHandle(string s, int p, int mp, int ap) => _nextHandle++;
        public int MfiHandle(string s, int p, int mp, int vt) => _nextHandle++;
        public int StochasticHandle(string s, int p, int k, int d, int sw, int m, int pf) => _nextHandle++;

        public int CopyBuffer(int handle, int bufferNum, int start, int count, ref double[] destination)
        {
            if (count <= 0) return 0;
            if (destination == null || destination.Length != count) destination = new double[count];
            for (int k = 0; k < count; k++)
            {
                int shift = start + (count - 1 - k);   // oldest-first, like CopyRates
                destination[k] = _maHandles.TryGetValue(handle, out var ma) ? MovingAverage(ma, shift) : SeriesDouble(_symbol, _period, 3, Math.Max(0, shift));
            }
            return count;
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
                if (ma.BaseSma == null)
                {
                    var bs = new double[_bars.Length];
                    double first = 0.0;
                    for (int k = 0; k < n && k < _bars.Length; k++) first += Field(_bars[k], ma.AppliedPrice);
                    if (n - 1 < _bars.Length) bs[n - 1] = first / n;
                    for (int k = n; k < _bars.Length; k++)
                        bs[k] = bs[k - 1] + (Field(_bars[k], ma.AppliedPrice) - Field(_bars[k - n], ma.AppliedPrice)) / n;
                    ma.BaseSma = bs;
                }
                int b = _i - baseShift;   // base SMA at bar (_i - shift - maShift)
                return b >= 0 && b < ma.BaseSma.Length ? ma.BaseSma[b] : 0.0;
            }
            switch (ma.Method)
            {
                case 1: // EMA
                {
                    double k = 2.0 / (n + 1);
                    double ema = Field(BarAtShift(baseShift + n - 1), ma.AppliedPrice);
                    for (int s = baseShift + n - 2; s >= baseShift; s--)
                        ema = Field(BarAtShift(s), ma.AppliedPrice) * k + ema * (1 - k);
                    return ema;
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
            if (MarketClosed(_bars[_i].time)) { Log.Add("[Market closed] open refused"); return false; }
            int posType = orderType == ORDER_TYPE_BUY ? POSITION_TYPE_BUY : POSITION_TYPE_SELL;
            double fill = orderType == ORDER_TYPE_BUY ? CurAsk : CurBid;
            if (price > 0) fill = orderType == ORDER_TYPE_BUY ? Math.Max(price, 0) : price; // respect an explicit price, else market
            fill = orderType == ORDER_TYPE_BUY ? CurAsk : CurBid; // CTrade passes the market price; always fill at market (v1)
            long ticket = _nextTicket++;
            var entry = new Deal
            {
                Ticket = ticket, PositionId = ticket, Magic = magic, Symbol = symbol,
                Type = orderType == ORDER_TYPE_BUY ? DEAL_TYPE_BUY : DEAL_TYPE_SELL, Entry = DEAL_ENTRY_IN,
                Volume = volume, Price = fill, Profit = 0, Time = _bars[_i].time, Comment = comment ?? "",
            };
            _deals.Add(entry);
            _positions.Add(new Pos
            {
                Ticket = ticket, Identifier = ticket, Magic = magic, Type = posType, Volume = volume,
                OpenPrice = fill, Sl = sl, Tp = tp, OpenTime = _bars[_i].time, Comment = comment ?? "",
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
            CloseAt(k, price, _bars[_i].time);
            return true;
        }

        public bool PositionClose(string symbol, long deviation, long magic)
        {
            if (MarketClosed(_bars[_i].time)) { Log.Add("[Market closed] close refused"); return false; }
            bool any = false;
            for (int k = _positions.Count - 1; k >= 0; k--)
                if (symbol == _symbol && (magic == 0 || _positions[k].Magic == magic)) { CloseMarket(k); any = true; }
            return any;
        }

        public bool PositionCloseByTicket(long ticket, long deviation)
        {
            if (MarketClosed(_bars[_i].time)) { Log.Add("[Market closed] close refused"); return false; }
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
