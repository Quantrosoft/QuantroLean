/* MIT License
Copyright (c) 2026 Quantrosoft Pte. Ltd.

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
using System.Linq;
using System.Text;

namespace QuantroLean.SierraShim
{
   /// <summary>One minute of the market: bid and ask, and the volume traded in it.</summary>
   public struct SierraQuote
   {
      public double BidO, BidH, BidL, BidC, AskO, AskH, AskL, AskC, Volume, BidVolume, AskVolume;
   }

   public sealed class SierraConfig
   {
      public string Symbol;
      public int Minutes = 5;                                        // of a bar; 1440 = one bar per trading day
      public double TickSize = 0.25, Contract = 1;                   // Contract: what a move of 1.0 is worth for one contract
      public string Zone = "America/New_York";                       // [CHART-ZONE] of the chart: every time a study sees
      public TimeSpan SessionStart = new TimeSpan(18, 0, 0), SessionEnd = new TimeSpan(17, 0, 0);   // in the chart's zone; the end is not part of it
      public DateTime TradeFrom;                                     // in the chart's zone
      public double OrderQuantity = 1;                               // of the platform's trade window
      public double WindowTarget, WindowStop;                        // [TRADE-WINDOW] its attached orders, in ticks; 0 = none
      public bool MinuteEnds;                                        // [MINUTE-ENDS] calls at a minute's open and close only
      public readonly SortedDictionary<int, string> Inputs = new SortedDictionary<int, string>();   // the user's settings, by index
      public readonly List<int> Buttons = new List<int>();           // [BUTTONS] tools of the platform's bar the user switches on at the start
      public readonly Dictionary<int, string> Studies = new Dictionary<int, string>();              // [OTHER-STUDY] what stands for a study id
   }

   /// <summary>One study on one chart. The chart's bars grow with the minutes of the market; the study is called for the whole
   /// history once and then with every price: the open of a minute, its two extremes and its close.
   /// [MINUTE-ENDS] A call that stands exactly on the high or low of a minute flatters every rule that trades against the move (it
   /// sells at the high; with every tick it would have sold on the way there) and hurts every rule that follows it. With
   /// MinuteEnds the study is called with the open and the close, while resting orders still see the extremes.</summary>
   public sealed partial class SierraEngine : IStudyHost
   {
      private static readonly string[] s_zones =
      {
         "America/New_York", "Pacific/Honolulu", "America/Anchorage", "America/Los_Angeles", "America/Phoenix", "America/Denver", "America/Chicago", "America/New_York",
         "America/Halifax", "Etc/UTC", "Europe/London", "Europe/Brussels",
      };

      private readonly SierraConfig _config;
      private readonly Machine _machine;
      private readonly Study _study;
      private readonly Broker _broker;
      private readonly HashSet<string> _notes;
      private readonly Dictionary<string, Native> _functions = new Dictionary<string, Native>();
      private readonly Rec _orderType, _positionType, _tradeOrderType, _fillType, _tradeType, _statisticsType;
      private readonly List<Seg> _arrays = new List<Seg>();          // everything that has one element per bar
      private readonly Seg[] _base = new Seg[24];
      private readonly Seg _begin = new Seg(16), _end = new Seg(16);
      private readonly List<int> _days = new List<int>();            // trading day of each bar
      private readonly Dictionary<(int, int), OtherStudy> _others = new Dictionary<(int, int), OtherStudy>();
      private readonly int _data, _extra, _decimals, _open, _close;
      private readonly bool _auto;
      private int _bars, _from, _day;
      private bool _full, _started;
      private DateTime _barStart, _minuteStart, _minuteLast;
      private double _barVolume, _barBid, _barAsk, _dayHigh, _dayLow, _dayVolume, _dayClose, _lastSeen;

      public readonly List<string> Said = new List<string>();        // the first lines the study wrote to the platform's log
      public long Calls { get; private set; }
      public int BarsSeen => _bars;
      public int Fills => _broker.Fills.Count;
      public int Trades => _broker.Trades.Count;
      public IEnumerable<string> Notes => _notes;
      public DateTime Now { get; private set; }
      public string Title { get; }
      public bool AutoLoop => _auto;
      public List<StudyInput> Inputs => _study.Inputs();

      /// <param name="trade">Books a fill: signed units (contracts times Contract), price, what it was.</param>
      public SierraEngine(Unit unit, string study, SierraConfig config, Action<double, double, string> trade)
      {
         _config = config;
         _machine = new Machine(unit) { Host = this };
         _notes = _machine.Notes;
         Now = config.TradeFrom;
         _broker = new Broker(config.TickSize, config.Contract, trade);
         (_orderType, _positionType, _tradeOrderType) = (unit.Record("s_SCNewOrder").Rec, unit.Record("s_SCPositionData").Rec, unit.Record("s_SCTradeOrder").Rec);
         (_fillType, _tradeType, _statisticsType) = (unit.Record("s_SCOrderFillData").Rec, unit.Record("s_ACSTrade").Rec, unit.Record("s_TradeStatistics").Rec);
         (_open, _close) = ((int)config.SessionStart.TotalSeconds, (int)config.SessionEnd.TotalSeconds);
         for (var tick = config.TickSize; _decimals < 6 && Math.Abs(tick - Math.Round(tick)) > 1e-9; tick *= 10) _decimals++;
         Table();

         _study = new Study(_machine, study);
         var subgraph = unit.Record("SCSubgraph").Rec;
         (_data, _extra) = (subgraph.At("Data"), subgraph.At("Arrays"));
         var color = subgraph.At("DataColor");
         for (var i = 0; i < _base.Length; i++) _base[i] = Array();
         foreach (var name in new[] { "BaseDataIn", "BaseData" })
            for (var i = 0; i < _base.Length; i++) Hang(_study.At(name) + i, _base[i]);
         var names = new[] { "Open", "High", "Low", "Close", "Volume", "NumberOfTrades", "OHLCAvg", "HLCAvg", "HLAvg", "BidVolume", "AskVolume" };
         for (var i = 0; i < names.Length; i++) Hang(_study.At(names[i]), _base[i]);
         Hang(_study.At("OpenInterest"), _base[5]);
         _arrays.Add(_begin);
         _arrays.Add(_end);
         _begin.Length = _end.Length = 0;
         Hang(_study.At("BaseDateTimeIn"), _begin);
         Hang(_study.At("DateTimeOut"), _begin);
         Hang(_study.At("BaseDataEndDateTime"), _end);
         for (var g = 0; g < 60; g++)
         {
            var at = _study.At("Subgraph") + g * subgraph.Size;
            Hang(at + _data, Array());
            Hang(at + color, Array());
            for (var i = 0; i < 12; i++) Hang(at + _extra + i, Array());
         }

         Platform();
         _study.Defaults();
         _auto = On("AutoLoop");
         Title = _study.Text("GraphName");
         foreach (var (i, value) in config.Inputs) _study.Input(i, value);
         _study.Int("ArraySize", 0);
      }

      /// <summary>The values of a subgraph, one per bar.</summary>
      public double[] Values(int subgraph)
      {
         var s = (Seg)_study.Memory.Ref(_study.At("Subgraph") + subgraph * _machine.Unit.Record("SCSubgraph").Size + _data);
         return Enumerable.Range(0, _bars).Select(i => Formulas.Get(s, i)).ToArray();
      }

      private Seg Array()
      {
         var s = new Seg(1) { Length = 0 };
         _arrays.Add(s);
         return s;
      }

      private void Hang(int slot, Seg array) => _study.Memory.SetRef(slot, array);

      /// <summary>What the platform says about itself, the symbol and the chart, and the settings a study starts from.</summary>
      private void Platform()
      {
         foreach (var (field, value) in new (string, long)[]
                  {
                     ("ChartNumber", 1), ("StudyGraphInstanceID", 1), ("ValueFormat", 2), ("BaseGraphValueFormat", _decimals), ("AllowOnlyOneTradePerBar", 1),
                     ("AllowOppositeEntryWithOpposingPositionOrOrders", 1), ("GlobalTradeSimulationIsOn", 1), ("IsAutoTradingEnabled", 1),
                     ("IsAutoTradingOptionEnabledForChart", 1), ("ChartTradeModeEnabled", 1), ("ServerConnectionState", 3), ("SecondsPerBar", _config.Minutes * 60),
                     ("StartTime1", _open), ("EndTime1", (_close + 86399) % 86400), ("StartTimeOfDay", _open), ("StartTime2", _open), ("EndTime2", (_close + 86399) % 86400),
                     ("NumberOfArrays", 24),
                  }) _study.Int(field, value);
         _study.Number("MaximumPositionAllowed", Unlimited);
         _study.Number("TradeWindowOrderQuantity", _config.OrderQuantity);
         _study.Number("TickSize", _config.TickSize);
         _study.Number("CurrencyValuePerTick", _config.TickSize * _config.Contract);
         foreach (var name in new[] { "Symbol", "TradeAndCurrentQuoteSymbol" }) _study.Text(name, _config.Symbol);
         _study.Text("SelectedTradeAccount", "Sim1");
         Clock();
      }

      private void Clock()
      {
         var now = Natives.Micros(Now);
         foreach (var field in new[] { "CurrentSystemDateTime", "CurrentSystemDateTimeMS", "LatestDateTimeForLastBar", "CurrentDateTimeForReplay" }) _study.Int(field, now);
      }

      // ---- the market -------------------------------------------------------------------------------------------------

      private int DayOf(DateTime t)
      {
         // a session over midnight belongs to the day it ends on
         var seconds = (int)t.TimeOfDay.TotalSeconds;
         return Natives.Days(t) + (_open > 0 && _open >= _close && seconds >= _open ? 1 : 0);
      }

      private bool InSession(DateTime t)
      {
         var s = (int)t.TimeOfDay.TotalSeconds;
         return _open < _close ? s >= _open && s < _close : _open == _close || s >= _open || s < _close;
      }

      private DateTime Beginning(int day)
      {
         var start = Natives.Time(0).AddDays(day).AddSeconds(_open);
         return _open >= _close && _open != 0 ? start.AddDays(-1) : start;
      }

      private static double Middle(double bid, double ask) => (bid + ask) / 2;
      private double Grid(double price) => Math.Round(_broker.Grid(price), 8);

      /// <summary>One minute, its start and end in the chart's time zone.</summary>
      public void Minute(DateTime start, DateTime end, in SierraQuote q)
      {
         if (!InSession(start)) return;
         var live = start >= _config.TradeFrom;
         if (live && !_started)
         {
            _started = true;
            if (_bars > 0) Calculate(0, true);
            foreach (var button in _bars > 0 ? _config.Buttons : new List<int>())
            {
               foreach (var (field, value) in new[] { ("MenuEventID", button), ("MouseEventType", 1), ("PointerEventType", 1) }) _study.Int(field, value);
               Calculate(_bars - 1, false);
               foreach (var field in new[] { "MenuEventID", "MouseEventType", "PointerEventType" }) _study.Int(field, 0);
            }
         }
         var day = DayOf(start);
         if (day != _day)
         {
            _day = day;
            _broker.NewDay(day);
            if (_dayClose != 0) _study.Number("PreviousClose", _dayClose);
            (_dayHigh, _dayLow, _dayVolume) = (0, double.MaxValue, 0);
         }
         var from = Math.Max(0, _bars - 1);
         var begin = Beginning(day);
         var bar = begin.AddMinutes(Math.Floor((start - begin).TotalMinutes / _config.Minutes) * _config.Minutes);
         var added = bar != _barStart || _bars == 0;
         if (added) Add(bar, day);
         else from = _bars - 1;

         double o = Middle(q.BidO, q.AskO), h = Middle(q.BidH, q.AskH), l = Middle(q.BidL, q.AskL), c = Middle(q.BidC, q.AskC);
         // the low comes first when the close is nearer to the high
         var lowFirst = h - c < c - l;
         var length = end - start;
         (_minuteStart, _minuteLast) = (start, end.AddSeconds(-1));
         Price(start, o, q.BidO, q.AskO, q, true, live, from);
         Price(start + length / 3, lowFirst ? l : h, lowFirst ? q.BidL : q.BidH, lowFirst ? q.AskL : q.AskH, q, false, live, _bars - 1);
         Price(start + 2 * length / 3, lowFirst ? h : l, lowFirst ? q.BidH : q.BidL, lowFirst ? q.AskH : q.AskL, q, false, live, _bars - 1);
         Price(_minuteLast, c, q.BidC, q.AskC, q, false, live, _bars - 1);
         _dayClose = Grid(c);
      }

      private void Add(DateTime bar, int day)
      {
         _barStart = bar;
         _bars++;
         foreach (var a in _arrays) a.Length = _bars;
         _days.Add(day);
         Put(_begin, Natives.Micros(bar));
         (_barVolume, _barBid, _barAsk) = (0, 0, 0);
         _lastSeen = double.NaN;
      }

      private void Put(Seg s, long value)
      {
         if (_bars > s.V.Length) s.Reserve();
         s.V[_bars - 1] = value;
      }

      private void Put(int column, double value) => Put(_base[column], BitConverter.DoubleToInt64Bits(value));

      private void Price(DateTime time, double raw, double bid, double ask, in SierraQuote q, bool gap, bool live, int from)
      {
         Now = time;
         var price = Grid(raw);
         var t = _bars - 1;
         var first = double.IsNaN(_lastSeen);
         if (first) { Put(0, price); Put(1, price); Put(2, price); }
         else
         {
            if (price > _base[1].Double(t)) Put(1, price);
            if (price < _base[2].Double(t)) Put(2, price);
         }
         Put(3, price);
         _barVolume += q.Volume / 4;
         _barBid += q.BidVolume / 4;
         _barAsk += q.AskVolume / 4;
         double o = _base[0].Double(t), h = _base[1].Double(t), l = _base[2].Double(t);
         Put(4, Math.Round(_barVolume));
         Put(5, Math.Round(_barVolume));
         Put(6, (o + h + l + price) / 4);
         Put(7, (h + l + price) / 3);
         Put(8, (h + l) / 2);
         Put(9, Math.Round(_barBid));
         Put(10, Math.Round(_barAsk));
         Put(_end, Natives.Micros(time));
         foreach (var other in _others.Values) other.Compute(this, t);
         (_dayHigh, _dayLow, _dayVolume) = (Math.Max(_dayHigh, price), Math.Min(_dayLow, price), _dayVolume + q.Volume / 4);
         if (!live) { _lastSeen = price; return; }

         _broker.Now = Natives.Micros(time);
         _broker.Move(raw, bid, ask, gap);
         if (price == _lastSeen) return;                             // a study is called when a price of the last bar changes
         if (_config.MinuteEnds && Now > _minuteStart && Now < _minuteLast) return;   // [MINUTE-ENDS]
         _lastSeen = price;
         _study.Number("LastTradePrice", price);
         _study.Number("Bid", Grid(Math.Min(bid, raw)));
         _study.Number("Ask", Grid(Math.Max(ask, raw)));
         _study.Number("DailyHigh", _dayHigh);
         _study.Number("DailyLow", _dayLow);
         _study.Number("DailyVolume", _dayVolume);
         Calculate(from, false);
      }

      private void Calculate(int from, bool full)
      {
         (_full, _from) = (full, from);
         foreach (var (field, value) in new (string, long)[]
                  {
                     ("ArraySize", _bars), ("OutArraySize", _bars), ("UpdateStartIndex", from), ("IsFullRecalculation", full ? 1 : 0),
                     ("IndexOfLastVisibleBar", _bars - 1), ("IndexOfFirstVisibleBar", Math.Max(0, _bars - 100)),
                  }) _study.Int(field, value);
         Clock();
         for (var i = from; i < _bars; i++)
         {
            _study.Int("Index", i);
            _study.Int("CurrentIndex", i);
            _study.Call();
            Calls++;
            if (!_auto) break;
         }
         _full = false;
      }

      // ---- the functions of the header --------------------------------------------------------------------------------

      public Native Find(string name) => _functions.TryGetValue(name, out var f) ? f : throw new SierraException("unsupported", name);

      private static Seg A(V array) => (Seg)array.P.Safe.Ref((int)array.L);
      private Seg[] Extra(V subgraph) => Enumerable.Range(0, 5).Select(i => (Seg)subgraph.P.Safe.Ref((int)subgraph.L + _extra + i)).ToArray();
      private Seg Main(V subgraph) => (Seg)subgraph.P.Safe.Ref((int)subgraph.L + _data);
      private static Seg Column(V data, int i) => (Seg)data.P.Safe.Ref((int)data.L + i);

      private void Table()
      {
         var t = _functions;
         t["qs_ma"] = (m, c, a) => { Formulas.Average(A(a[0]), A(a[1]), (int)a[2].L, (int)a[3].L, (int)a[4].L); return 0; };
         t["qs_stddev"] = (m, c, a) => { Formulas.Deviation(A(a[0]), A(a[1]), (int)a[2].L, (int)a[3].L); return 0; };
         t["qs_extreme"] = (m, c, a) => Formulas.Extreme(A(a[0]), (int)a[1].L, (int)a[2].L, a[3].L != 0);
         t["qs_sum"] = (m, c, a) => Formulas.Sum(A(a[0]), (int)a[1].L, (int)a[2].L);
         t["qs_cross"] = (m, c, a) => Formulas.Cross(A(a[0]), A(a[1]), (int)a[2].L);
         t["qs_rsi"] = (m, c, a) => { Formulas.Strength(A(a[0]), Main(a[1]), Extra(a[1]), (int)a[2].L, (int)a[3].L, (int)a[4].L); return 0; };
         t["qs_adx"] = (m, c, a) =>
         {
            Formulas.Directional(Column(a[0], 1), Column(a[0], 2), Column(a[0], 3), Main(a[1]), Extra(a[1]), (int)a[2].L, (int)a[3].L, (int)a[4].L);
            return 0;
         };
         t["qs_sar"] = (m, c, a) => { Formulas.Parabolic(Column(a[0], 1), Column(a[0], 2), Main(a[1]), Extra(a[1]), (int)a[2].L, a[3].D, a[4].D, a[5].D); return 0; };

         t["qs_order"] = (m, c, a) => Submit((int)a[0].L, a[1].P, (int)a[2].L);
         t["qs_flatten"] = (m, c, a) => Flatten(a[0].L != 0);
         t["qs_cancel"] = (m, c, a) => CancelOne((int)a[0].L);
         t["qs_cancel_all"] = (m, c, a) => { if (_full) return Error; _broker.CancelAll(); return 1; };
         t["qs_modify"] = (m, c, a) => Modify(a[0].P);
         t["qs_position"] = (m, c, a) => PositionOf(a[0].P, (int)a[1].L);
         t["qs_order_by_id"] = (m, c, a) => OrderOf(_broker.Find((int)a[0].L), a[1].P);
         t["qs_order_by_index"] = (m, c, a) => OrderOf(a[0].L >= 0 && a[0].L < _broker.Listed.Count ? _broker.Listed[(int)a[0].L] : null, a[1].P);
         t["qs_fills"] = (m, c, a) => _broker.Fills.Count;
         t["qs_fill"] = (m, c, a) => FillOf((int)a[0].L, a[1].P);
         t["qs_trades"] = (m, c, a) => _broker.Trades.Count;
         t["qs_trade"] = (m, c, a) => TradeOf((int)a[0].L, a[1].P);
         t["qs_statistics"] = (m, c, a) => Statistics((int)a[0].L, a[1].P);
         t["qs_attached"] = (m, c, a) =>
         {
            var o = _broker.Find((int)a[0].L);
            a[1].P.Safe.V[a[1].L] = o?.Children?.FirstOrDefault(x => x.IsTarget)?.Id ?? 0;
            a[2].P.Safe.V[a[2].L] = o?.Children?.FirstOrDefault(x => !x.IsTarget)?.Id ?? 0;
            return o == null ? 0 : 1;
         };
         t["qs_error_text"] = (m, c, a) => new Ptr(Machine.Chars("order skipped, code " + a[0].L.ToString(CultureInfo.InvariantCulture)), 0);

         t["qs_study_array"] = (m, c, a) => { var s = Other((int)a[0].L, (int)a[1].L, (int)a[2].L); a[3].P.Safe.SetRef((int)a[3].L, s); return s == null ? 0 : 1; };
         t["qs_chart_base"] = (m, c, a) => { OwnChart(a[0].L); for (var i = 0; i < 24; i++) a[1].P.Safe.SetRef((int)a[1].L + i, _base[i]); return 0; };
         t["qs_chart_times"] = (m, c, a) => { OwnChart(a[0].L); a[1].P.Safe.SetRef((int)a[1].L, _begin); return 0; };
         t["qs_containing"] = (m, c, a) => { OwnChart(a[0].L); return Math.Max(0, Upto(a[1].L)); };
         t["qs_nearest"] = (m, c, a) =>
         {
            OwnChart(a[0].L);
            var i = Upto(a[1].L);
            return i < 0 ? 0 : i + 1 < _bars && _begin.V[i + 1] - a[1].L < a[1].L - _begin.V[i] ? i + 1 : i;
         };
         t["qs_first_of_date"] = (m, c, a) => { OwnChart(a[0].L); var i = _days.BinarySearch((int)a[1].L); return FirstOf(i < 0 ? ~i : i); };
         t["qs_trading_date"] = (m, c, a) => DayOf(Natives.Time(a[0].L));
         t["qs_period_start"] = (m, c, a) => Natives.Micros(PeriodStart(Natives.Time(a[0].L), (int)a[1].L, Math.Max(1, (int)a[2].L), (int)a[3].L));
         t["qs_in_session"] = (m, c, a) => a[1].L != 2 && InSession(Natives.Time(a[0].L));
         t["qs_ohlc"] = (m, c, a) => Range(a);
         t["qs_log"] = (m, c, a) => { Say(Machine.Text(a[0].P)); return 0; };
         t["qs_format_value"] = (m, c, a) => { Machine.String(a[0].P, a[1].D.ToString("F" + Math.Clamp(a[2].L, 0, 9), CultureInfo.InvariantCulture)); return 0; };
         t["qs_format_time"] = (m, c, a) => { Machine.String(a[0].P, TimeText(Natives.Time(a[1].L), (int)a[2].L)); return 0; };
         t["qs_convert"] = (m, c, a) =>
         {
            var id = (int)Math.Clamp(a[1].L, 0, s_zones.Length - 1);
            var (chart, zone) = (TimeZoneInfo.FindSystemTimeZoneById(_config.Zone), TimeZoneInfo.FindSystemTimeZoneById(id == 0 ? _config.Zone : s_zones[id]));
            var time = Natives.Time(a[0].L);
            var (from, to) = a[2].L != 0 ? (chart, zone) : (zone, chart);
            if (from.IsInvalidTime(time)) time = time.AddHours(1);
            return Natives.Micros(TimeZoneInfo.ConvertTime(time, from, to));
         };
         t["qs_vap_size"] = (m, c, a) => { _notes.Add("[NO-FOOTPRINT] the study reads the volume at each price, the data have none"); return 0; };
         t["qs_vap"] = (m, c, a) => 0;
      }

      private void OwnChart(long chart)
      {
         if (chart > 1) _notes.Add("[OTHER-CHART] the study reads chart " + chart + ": its own chart stands for it");
      }

      private void Say(string text)
      {
         if (Said.Count < 25 && !Said.Contains(text)) Said.Add(text);
      }

      /// <summary>The last bar that begins at or before the time, -1 before the first.</summary>
      private int Upto(long time)
      {
         int low = 0, high = _bars;
         while (low < high)
         {
            var middle = (low + high) / 2;
            if (_begin.V[middle] <= time) low = middle + 1; else high = middle;
         }
         return low - 1;
      }

      private int FirstOf(int i)
      {
         while (i > 0 && i < _bars && _days[i - 1] == _days[i]) i--;
         return Math.Min(i, _bars - 1);
      }

      private DateTime PeriodStart(DateTime t, int unit, int length, int offset)
      {
         var day = DayOf(t);
         if (unit == 0)
         {
            var begin = Beginning(day);
            return begin.AddMinutes((Math.Floor((t - begin).TotalMinutes / length) + offset) * length);
         }
         var date = Natives.Time(0).AddDays(day);
         var first = unit switch
         {
            1 => date.AddDays(offset * length - (length > 1 ? day % length : 0)),
            2 => date.AddDays(-(((int)date.DayOfWeek + 6) % 7) + 7 * offset * length),
            3 => new DateTime(date.Year, date.Month, 1).AddMonths(offset * length),
            4 => new DateTime(date.Year, 1, 1).AddYears(offset * length),
            _ => new DateTime(date.Year, (date.Month - 1) / 3 * 3 + 1, 1).AddMonths(3 * offset * length),
         };
         return Beginning(Natives.Days(first));
      }

      private V Range(V[] a)
      {
         var first = Upto(a[0].L - 1) + 1;
         double o = 0, h = 0, l = 0, c = 0, next = 0;
         var i = first;
         for (; i < _bars && _begin.V[i] < a[1].L; i++)
         {
            if (i == first) (o, h, l) = (_base[0].Double(i), _base[1].Double(i), _base[2].Double(i));
            h = Math.Max(h, _base[1].Double(i));
            l = Math.Min(l, _base[2].Double(i));
            c = _base[3].Double(i);
         }
         if (i == first) return 0;
         if (i < _bars) next = _base[0].Double(i);
         var values = new[] { o, h, l, c, next };
         for (var k = 0; k < 5; k++) a[k + 2].P.Safe.Double((int)a[k + 2].L, values[k]);
         return 1;
      }

      private static string TimeText(DateTime t, int flags)
      {
         var b = new StringBuilder();
         if ((flags & 7) != 0) b.Append(t.ToString((flags & 2048) != 0 ? "yyyyMMdd" : "yyyy-MM-dd", CultureInfo.InvariantCulture));
         if ((flags & 56) == 0) return b.ToString();
         if (b.Length > 0) b.Append("  ");
         b.Append(t.ToString((flags & 32) != 0 ? "HH:mm:ss" : "HH:mm", CultureInfo.InvariantCulture));
         if ((flags & 4096) != 0) b.Append(t.ToString(".ffffff", CultureInfo.InvariantCulture));
         else if ((flags & 1024) != 0) b.Append(t.ToString(".fff", CultureInfo.InvariantCulture));
         return b.ToString();
      }

      // ---- [OTHER-STUDY] studies the user would have put on the chart ----------------------------------------------------

      /// <summary>A study of the chart by its settings: "sma:20", "ema:9:HLC", "vwap", "atr:14", "rsi:14", "stddev:20", "upper:20:2".</summary>
      private sealed class OtherStudy
      {
         public readonly Seg Data;
         private readonly Seg[] _more = Enumerable.Range(0, 5).Select(_ => new Seg(1) { Length = 0 }).ToArray();
         private readonly string _kind;
         private readonly int _length, _column;
         private readonly double _factor;

         public OtherStudy(string text)
         {
            var parts = text.Split(':');
            _kind = parts[0].ToLowerInvariant();
            if (_kind is not ("sma" or "ema" or "wma" or "atr" or "rsi" or "stddev" or "vwap" or "upper" or "lower")) throw new ArgumentException($"[SHOST] study '{text}'");
            _length = parts.Length > 1 ? int.Parse(parts[1], CultureInfo.InvariantCulture) : 20;
            _column = 3;
            if (parts.Length > 2 && _kind is "upper" or "lower") _factor = double.Parse(parts[2], CultureInfo.InvariantCulture);
            else if (parts.Length > 2) _column = parts[2] switch { "OHLC" => 6, "HLC" => 7, "HL" => 8, "V" => 4, _ => 3 };
            Data = new Seg(1) { Length = 0 };
         }

         public void Compute(SierraEngine e, int t)
         {
            Data.Length = e._bars;
            foreach (var s in _more) s.Length = e._bars;
            var x = e._base[_column];
            switch (_kind)
            {
               case "sma": Formulas.Average(x, Data, 2, t, _length); return;
               case "ema": Formulas.Average(x, Data, 0, t, _length); return;
               case "wma": Formulas.Average(x, Data, 3, t, _length); return;
               case "stddev": Formulas.Deviation(x, Data, t, _length); return;
               case "rsi": Formulas.Strength(x, Data, _more, t, 4, _length); return;
               case "atr":
               {
                  double h = Formulas.Get(e._base[1], t), l = Formulas.Get(e._base[2], t), c = t == 0 ? h : Formulas.Get(e._base[3], t - 1);
                  Formulas.Set(_more[0], t, t == 0 ? h - l : Math.Max(h, c) - Math.Min(l, c));
                  Formulas.Average(_more[0], Data, 2, t, _length);
                  return;
               }
               case "vwap":
               {
                  var same = t > 0 && e._days[t - 1] == e._days[t];
                  var v = Math.Max(1e-9, Formulas.Get(e._base[4], t));
                  Formulas.Set(_more[0], t, (same ? Formulas.Get(_more[0], t - 1) : 0) + v * Formulas.Get(e._base[7], t));
                  Formulas.Set(_more[1], t, (same ? Formulas.Get(_more[1], t - 1) : 0) + v);
                  Formulas.Set(Data, t, Formulas.Get(_more[0], t) / Formulas.Get(_more[1], t));
                  return;
               }
               default:
                  Formulas.Average(x, _more[0], 2, t, _length);
                  Formulas.Deviation(x, _more[1], t, _length);
                  Formulas.Set(Data, t, Formulas.Get(_more[0], t) + (_kind == "upper" ? 1 : -1) * _factor * Formulas.Get(_more[1], t));
                  return;
            }
         }
      }

      private Seg Other(int chart, int study, int subgraph)
      {
         OwnChart(chart);
         if (study == 0) return subgraph is >= 0 and < 24 ? _base[subgraph] : null;
         var key = _config.Studies.ContainsKey(study * 100 + subgraph + 1) ? study * 100 + subgraph + 1 : study * 100;
         if (!_config.Studies.TryGetValue(key, out var text))
         {
            _notes.Add($"[OTHER-STUDY] the study reads study {study}, subgraph {subgraph} of the chart, which the user would have put there: empty");
            return null;
         }
         _notes.Add($"[OTHER-STUDY] {text} stands for study {study}, subgraph {subgraph} of the chart");
         if (_others.TryGetValue((study, key), out var other)) return other.Data;
         _others[(study, key)] = other = new OtherStudy(text);
         for (var t = 0; t < _bars; t++) other.Compute(this, t);
         return other.Data;
      }
   }
}
