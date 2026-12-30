/*
MIT License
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

namespace QuantroLean.ProBuilderShim
{
   /// <summary>One minute of a market, bid and ask.</summary>
   public struct PrtQuote
   {
      public double BidO, BidH, BidL, BidC, AskO, AskH, AskL, AskC, Volume;
   }

   /// <summary>How a run is set up.</summary>
   public sealed class PrtConfig
   {
      public const int Day = 86400, Week = 7 * Day;
      public int Interval = Day;                                  // seconds; Day and Week follow the trading day
      /// <summary>A market that trades around the clock: its day ends at 17:00 New York time. Otherwise a day is the calendar
      /// day of the chart's time zone.</summary>
      public bool AroundTheClock = true;
      public TimeSpan SessionStart = TimeSpan.Zero, SessionEnd = TimeSpan.FromDays(1);
      public DateTime TradeFrom;                                  // the chart's time zone
      public double TickSize = 0.01, PointSize = 1;
      /// <summary>[CONTRACT] Units of the market one contract stands for: PointValue is this times PointSize.</summary>
      public double ContractUnits = 1;
      /// <summary>[NO-CASH] A position grows as far as this account carries it at this leverage; it stays the same for the whole
      /// run.</summary>
      public double Equity = 100000, Leverage = 20;
      /// <summary>What a unit of the market's quote currency is worth in the account's.</summary>
      public Func<double> AccountPerQuote = () => 1;
      /// <summary>Values of variables the program leaves to its user.</summary>
      public Dictionary<string, double> Variables = new Dictionary<string, double>(StringComparer.OrdinalIgnoreCase);
      /// <summary>The indicators a program calls by name; null: it is not there.</summary>
      public Func<string, PrtProgram> Indicator = name => null;
   }

   public interface IPrtHost
   {
      void Trade(double signedUnits, double price, string tag);
   }

   /// <summary>Runs a trading program: at the close of every bar the program is evaluated once, its orders wait for the next
   /// bar and only for that one. SET STOP and SET TARGET stay with the position. Within a bar the minutes tell what came
   /// first; within a minute the quotes go from the open to the nearer extreme, to the other one and to the close
   /// [MINUTE-PATH]. Buys pay the ask, sales get the bid.</summary>
   public sealed class PrtEngine : IPrtWorld
   {
      private sealed class Bar
      {
         public DateTime Start, End;                               // the chart's time zone; End is the time the platform shows
         public DateTime At, NewYork;                              // its first minute, there and in New York
         public double O, H, L, C, V;
      }

      private sealed class Waiting
      {
         public string Verb, Type, Tag;
         public double Quantity, Price;                            // NaN: the whole position (exits)
         public bool Cash, Up;
      }

      private readonly PrtProgram _program;
      private readonly PrtConfig _cfg;
      private readonly IPrtHost _host;
      private readonly Interpreter _run;
      private readonly bool _cumulate;
      private readonly int _preload;
      private readonly double _flatBefore, _flatAfter;
      private readonly HashSet<string> _notes = new HashSet<string>();
      public IEnumerable<string> Notes => _notes;

      // bars
      private readonly List<Bar> _bars = new List<Bar>();          // those the program has seen, the running one last
      private readonly List<Bar> _history = new List<Bar>();       // before the start of trading [PRELOAD]
      private readonly List<Bar> _days = new List<Bar>();
      private Bar _bar;
      private DateTime _barKey;
      private PrtQuote _last;
      private bool _started, _ended;
      private int _intraday;                                       // number of the bar in its day
      private readonly Frame[] _frames;                            // [TIME-FRAMES] the first is the chart's own and stays empty

      private sealed class Frame
      {
         public int Seconds, Intraday;
         public bool Ends;                                         // with the chart's bar that just closed
         public readonly List<Bar> Bars = new List<Bar>();         // the running one last
      }
      private double _volume;

      // the position
      private double _units, _average, _peak;                      // signed units; the peak is the best quote since the entry
      private double _profit;
      private bool _longTriggered, _shortTriggered;
      private readonly List<(int Bar, double Price)> _fills = new List<(int, double)>();
      private readonly List<double> _closedPerformance = new List<double>();
      private double _openValue, _openProfit;                      // of the running position, for its performance

      private readonly List<Waiting> _orders = new List<Waiting>();
      private Rule _stop, _target;
      private int _runs;                                           // runs of the program

      private sealed class Rule
      {
         public Protect Source;
         public double Value, Trail;
         public int Run;
      }

      public int BarsSeen => _bars.Count;
      public int Trades { get; private set; }
      public int Orders { get; private set; }
      public int BothInMinute { get; private set; }
      /// <summary>[NO-VOLUME] The program reads a volume the market's data do not have.</summary>
      public bool VolumeMissing => _volume == 0 && (_program.Slots.Values.Any(s => s.Platform && s.Name == "volume") || _program.Sites.OfType<Func>().Any(f => f.Name == "obv"));

      /// <summary>After every run of the program: the bar's start and close.</summary>
      public event Action<DateTime, double> BarDone;
      /// <summary>What a variable of the program holds.</summary>
      public double ValueOf(string variable) => _program.Slots.TryGetValue(variable.ToLowerInvariant(), out var s) ? s.Now : double.NaN;

      public PrtEngine(PrtProgram program, PrtConfig config, IPrtHost host)
      {
         _program = program;
         _cfg = config;
         _host = host;
         _cumulate = Setting("cumulateorders", 1) != 0;
         _preload = (int)Setting("preloadbars", 1000);
         _flatBefore = Setting("flatbefore", 0);
         _flatAfter = Setting("flatafter", 240000);
         _frames = program.Frames.Select(f => new Frame { Seconds = f.Seconds }).ToArray();
         foreach (var f in _frames.Skip(1))
            if (f.Seconds < _cfg.Interval || f.Seconds < PrtConfig.Day && f.Seconds % _cfg.Interval != 0)
               throw new PrtException("unsupported", $"TIMEFRAME of {f.Seconds / 60} minutes on a chart of {_cfg.Interval / 60}");
         foreach (var name in program.Settings.Keys)
         {
            if (name == "minorder" || name == "maxorder") throw new PrtException("unsupported", $"DEFPARAM {name}");
            // a misspelt setting of a program that runs on the platform
            if (!s_settings.Contains(name)) Note($"[UNKNOWN-SETTING] DEFPARAM {name} is no setting of the platform: it does nothing");
         }
         _run = new Interpreter(program, this, true);
         foreach (var v in config.Variables) _run.Give(v.Key, v.Value);
         var open = program.Unset.Where(n => !config.Variables.ContainsKey(n)).ToList();
         if (open.Count > 0) throw new PrtException("config_required", "variables the program leaves to its user: " + string.Join(", ", open));
      }

      // CalculateOnLastBars and the like only speed a chart up; NoCashUpdate is how every run here is sized
      private static readonly HashSet<string> s_settings = new HashSet<string>
      {
         "cumulateorders", "preloadbars", "flatbefore", "flatafter", "nocashupdate", "calculateonlastbars", "drawonlastbaronly",
      };

      private double Setting(string name, double without)
      {
         if (!_program.Settings.TryGetValue(name, out var node)) return without;
         return node switch
         {
            Num n => n.Value,
            Word { Name: "true" } => 1,
            Word { Name: "false" } => 0,
            _ => throw new PrtException("unsupported", $"DEFPARAM {name} with a value that is no constant"),
         };
      }

      // ---- the surroundings a program reads ----------------------------------------------------------------------------

      private static double Hms(DateTime t) => t.Hour * 10000 + t.Minute * 100 + t.Second;
      private static double Ymd(DateTime t) => t.Year * 10000 + t.Month * 100 + t.Day;

      /// <summary>The value of one point of a contract.</summary>
      private double PointValue => _cfg.PointSize * _cfg.ContractUnits;

      bool IPrtWorld.Closes(int frame) => _frames[frame].Ends;

      double IPrtWorld.Word(string name, int frame)
      {
         var bars = frame == 0 ? _bars : _frames[frame].Bars;
         var b = bars[bars.Count - 1];
         switch (name)
         {
            case "open": return b.O;
            case "high": return b.H;
            case "low": return b.L;
            case "close":
            case "customclose": return b.C;
            case "volume": return b.V;
            case "typicalprice": return (b.H + b.L + b.C) / 3;
            case "medianprice": return (b.H + b.L) / 2;
            case "weightedclose": return (b.H + b.L + 2 * b.C) / 4;
            case "totalprice": return (b.O + b.H + b.L + b.C) / 4;
            case "range": return b.H - b.L;
            case "barindex": return bars.Count - 1;
            case "intradaybarindex": return frame == 0 ? _intraday : _frames[frame].Intraday;
            case "gettimeframe": return frame == 0 ? _cfg.Interval : _frames[frame].Seconds;
            case "time": return Hms(b.End);
            case "opentime": return Hms(b.Start);
            case "date": return Ymd(b.End);
            case "opendate": return Ymd(b.Start);
            case "year": return b.End.Year;
            case "month": return b.End.Month;
            case "day": return b.End.Day;
            case "dayofweek": return (int)b.End.DayOfWeek;
            case "opendayofweek": return (int)b.Start.DayOfWeek;
            case "hour": return b.End.Hour;
            case "minute": return b.End.Minute;
            case "openhour": return b.Start.Hour;
            case "openminute": return b.Start.Minute;
            case "openday": return b.Start.Day;
            case "openmonth": return b.Start.Month;
            case "openyear": return b.Start.Year;
            case "undefined": return double.NaN;
            // [CURRENT] in a test the present is the end of the bar that just closed
            case "currenttime": return Hms(b.End);
            case "currentyear": return b.End.Year;
            case "currentmonth": return b.End.Month;
            case "currentday": return b.End.Day;
            case "currentdayofweek": return (int)b.End.DayOfWeek;
            case "currenthour": return b.End.Hour;
            case "currentminute": return b.End.Minute;
            case "pointsize":
            case "pipsize": return _cfg.PointSize;
            case "pointvalue":
            case "pipvalue": return PointValue;
            case "ticksize": return _cfg.TickSize;
            case "true": return 1;
            case "false": return 0;
            case "onmarket": return _units != 0 ? 1 : 0;
            case "longonmarket": return _units > 0 ? 1 : 0;
            case "shortonmarket": return _units < 0 ? 1 : 0;
            case "countofposition": return _units / _cfg.ContractUnits;
            case "countoflongshares": return Math.Max(0, _units) / _cfg.ContractUnits;
            case "countofshortshares": return Math.Max(0, -_units) / _cfg.ContractUnits;
            case "longtriggered": return _longTriggered ? 1 : 0;
            case "shorttriggered": return _shortTriggered ? 1 : 0;
            case "positionprice": return _units == 0 ? 0 : _average;
            case "strategyprofit": return _profit;
            default: throw new InvalidOperationException(name);
         }
      }

      double IPrtWorld.Of(string name, int n, int frame)
      {
         var bars = frame == 0 ? _bars : _frames[frame].Bars;
         Bar Day() => _days[Math.Max(0, _days.Count - 1 - Math.Max(0, n))];
         Bar Back() => bars[Math.Max(0, bars.Count - 1 - n)];
         switch (name)
         {
            case "highback": return Back().H;
            case "lowback": return Back().L;
            case "dopen": return Day().O;
            case "dhigh": return Day().H;
            case "dlow": return Day().L;
            case "dclose": return Day().C;
            case "tradeprice": return n >= 1 && n <= _fills.Count ? _fills[_fills.Count - n].Price : 0;
            case "tradeindex": return n >= 1 && n <= _fills.Count ? _fills[_fills.Count - n].Bar : 0;
            case "positionperf":
               if (n <= 0) return _units == 0 ? 0 : (_openProfit + (_bars[_bars.Count - 1].C - _average) * _units) / _openValue;
               return n <= _closedPerformance.Count ? _closedPerformance[_closedPerformance.Count - n] : 0;
            default: throw new InvalidOperationException(name);
         }
      }

      PrtProgram IPrtWorld.Indicator(string name) => _cfg.Indicator(name) ?? throw new PrtException("missing_module", $"the indicator \"{name}\" is not there");

      public void Note(string text) => _notes.Add(text);

      // ---- bars --------------------------------------------------------------------------------------------------------

      /// <summary>The bar a minute belongs to. `newYork` is the same minute in New York, where the day of a market around the
      /// clock ends at 17:00.</summary>
      private (DateTime Start, DateTime End) BarOf(DateTime minute, DateTime newYork, int interval)
      {
         if (interval >= PrtConfig.Day)
         {
            var day = _cfg.AroundTheClock ? newYork.AddHours(7).Date : minute.Date;
            // a week begins with Monday's day; the weekend of a market that never closes is the end of the week
            if (interval == PrtConfig.Week) day = day.AddDays(-(((int)day.DayOfWeek + 6) % 7));
            return (day, day);
         }
         var from = minute.Date.AddSeconds(Math.Floor(minute.TimeOfDay.TotalSeconds / interval) * interval);
         return (from, from.AddSeconds(interval));
      }

      /// <summary>One minute of the market, in the chart's time zone and in New York.</summary>
      public void Minute(DateTime start, DateTime newYork, in PrtQuote q)
      {
         if (_ended || start.TimeOfDay < _cfg.SessionStart || start.TimeOfDay >= _cfg.SessionEnd) return;
         var bar = BarOf(start, newYork, _cfg.Interval);
         if (_bar != null && bar.Start != _barKey) CloseBar(start, newYork);
         if (_bar == null)
         {
            _barKey = bar.Start;
            _bar = new Bar { Start = bar.Start, End = bar.End, At = start, NewYork = newYork, O = q.BidO, H = q.BidH, L = q.BidL };
            if (_ended) return;
            if (_started) AtOpen(q);
         }
         _bar.H = Math.Max(_bar.H, q.BidH);
         _bar.L = Math.Min(_bar.L, q.BidL);
         _bar.C = q.BidC;
         _bar.V += q.Volume;
         _volume += q.Volume;
         if (_started) Walk(q, start);
         _last = q;
      }

      /// <summary>The bar is over because a minute of the next one has come.</summary>
      private void CloseBar(DateTime next, DateTime nextNewYork)
      {
         var bar = _bar;
         _bar = null;
         if (!_started && bar.Start < _cfg.TradeFrom) { _history.Add(bar); return; }
         if (!_started)
         {
            // [PRELOAD] the program runs over the bars before the start without its orders
            _history.Add(bar);
            for (var i = Math.Max(0, _history.Count - 1 - _preload); i < _history.Count - 1; i++) Evaluate(_history[i], _history[i + 1].At, _history[i + 1].NewYork);
            _history.Clear();
            _started = true;
         }
         Evaluate(bar, next, nextNewYork);
      }

      /// <summary>[TIME-FRAMES] The bars of the program's other time frames, made of the chart's.</summary>
      private void Follow(Bar bar, DateTime next, DateTime nextNewYork)
      {
         foreach (var f in _frames.Skip(1))
         {
            var (start, end) = BarOf(bar.At, bar.NewYork, f.Seconds);
            var last = f.Bars.Count > 0 ? f.Bars[f.Bars.Count - 1] : null;
            if (last == null || last.Start != start)
            {
               f.Intraday = last != null && last.Start.Date == start.Date ? f.Intraday + 1 : 0;
               f.Bars.Add(new Bar { Start = start, End = end, O = bar.O, H = bar.H, L = bar.L, C = bar.C, V = bar.V });
            }
            else (last.H, last.L, last.C, last.V) = (Math.Max(last.H, bar.H), Math.Min(last.L, bar.L), bar.C, last.V + bar.V);
            f.Ends = BarOf(next, nextNewYork, f.Seconds).Start != start;
         }
      }

      private void Evaluate(Bar bar, DateTime next, DateTime nextNewYork)
      {
         var day = bar.Start.Date;
         if (_days.Count == 0 || _days[_days.Count - 1].Start.Date != day)
         {
            _days.Add(new Bar { Start = bar.Start, O = bar.O, H = bar.H, L = bar.L, C = bar.C });
            _intraday = 0;
         }
         else
         {
            var d = _days[_days.Count - 1];
            (d.H, d.L, d.C) = (Math.Max(d.H, bar.H), Math.Min(d.L, bar.L), bar.C);
            _intraday++;
         }
         _bars.Add(bar);
         Follow(bar, next, nextNewYork);
         _orders.Clear();
         _runs++;
         _run.Bar();
         _longTriggered = _shortTriggered = false;
         BarDone?.Invoke(bar.Start, bar.C);
      }

      // ---- orders ------------------------------------------------------------------------------------------------------

      void IPrtWorld.Submit(Order order, double quantity, double price)
      {
         if (!_started) return;
         var entry = order.Verb == "buy" || order.Verb == "sellshort";
         // an exit without its position does nothing
         if (!entry && (order.Verb == "sell" ? _units <= 0 : _units >= 0)) return;
         if (double.IsNaN(price) || double.IsInfinity(price) || order.Quantity != null && (double.IsNaN(quantity) || double.IsInfinity(quantity)))
         {
            Note($"[NO-PRICE] line {order.Line}: an order without a price or size is not placed");
            return;
         }
         if (order.Quantity != null && quantity <= 0)
         {
            Note($"[NO-SIZE] line {order.Line}: an order of size zero is not placed");
            return;
         }
         Orders++;
         var buys = order.Verb == "buy" || order.Verb == "exitshort";
         _orders.Add(new Waiting
         {
            Verb = order.Verb, Type = order.Type, Price = price, Cash = order.Unit == "cash",
            Quantity = order.Quantity != null ? quantity : entry ? 1 : double.NaN,
            Up = order.Type == "stop" ? buys : !buys,               // the quote has to rise to it
            Tag = order.Verb switch { "buy" => "Buy", "sell" => "Sell", "sellshort" => "SellShort", _ => "ExitShort" } + (order.Type == "market" ? "" : " " + order.Type),
         });
      }

      void IPrtWorld.Protect(Protect rule, double value, double trail)
      {
         if (!_started) return;
         // zero takes the order away
         var set = new Rule { Source = rule, Value = value, Trail = trail, Run = _runs };
         var none = (rule.Mode == null || rule.Mode != "breakeven" && !(value > 0) || rule.Mode == "breakeven" && value == 0) && !(trail > 0);
         if (rule.Stop) _stop = none ? null : set;
         else _target = none ? null : set;
      }

      void IPrtWorld.Quit()
      {
         if (!_started) return;
         _orders.Clear();
         _ended = true;
         Note("[QUIT] the program ended itself");
         if (_units != 0) Fill(-_units, _units > 0 ? _last.BidC : _last.AskC, "Quit");
      }

      private bool Flat(DateTime t)
      {
         var now = Hms(t);
         return now < _flatBefore || now >= _flatAfter;
      }

      private void AtOpen(in PrtQuote q)
      {
         if ((_flatBefore > 0 || _flatAfter < 240000) && _cfg.Interval < PrtConfig.Day && Flat(_bar.Start)) return;   // Walk closes what is open
         foreach (var o in _orders.ToArray())
            if (o.Type == "market") { _orders.Remove(o); Execute(o, o.Verb == "buy" || o.Verb == "exitshort" ? q.AskO : q.BidO); }
      }

      /// <summary>The price a rule closes the position at, NaN without one.</summary>
      private double Level(Rule rule, bool stop)
      {
         if (rule == null || _units == 0) return double.NaN;
         var side = Math.Sign(_units);
         var s = rule.Source;
         double Distance(string mode, double v) => !(v > 0) ? double.NaN : mode[0] == '%' ? _average * v / 100 : mode[0] == '$' ? v / Math.Abs(_units)
            : mode[0] == 'p' && mode != "profit" ? v * _cfg.PointSize : v;
         double level = double.NaN;
         if (s.Mode == "price") level = rule.Value;
         else if (s.Mode == "breakeven") level = _average;
         else if (s.Mode != null)
         {
            // LOSS lies on the losing side, PROFIT on the winning one, whichever of the two orders it is
            var lose = s.Mode.EndsWith("loss", StringComparison.Ordinal);
            level = _average + (lose ? -side : side) * Distance(s.Mode, rule.Value);
         }
         if (stop && s.Trail != null)
         {
            var trail = _peak - side * Distance(s.Trail, rule.Trail);
            if (double.IsNaN(level) || (trail - level) * side > 0) level = trail;
         }
         return level;
      }

      /// <summary>Follows one minute from its open to its close and trades what its quotes reach.</summary>
      private void Walk(in PrtQuote q, DateTime start)
      {
         if (_units == 0 && _orders.Count == 0) return;
         if ((_flatBefore > 0 || _flatAfter < 240000) && _cfg.Interval < PrtConfig.Day && Flat(start))
         {
            _orders.Clear();
            if (_units != 0) Fill(-_units, _units > 0 ? q.BidO : q.AskO, "Flat time");
            return;
         }
         var lowFirst = q.BidO - q.BidL <= q.BidH - q.BidO;
         var bid = lowFirst ? new[] { q.BidO, q.BidL, q.BidH, q.BidC } : new[] { q.BidO, q.BidH, q.BidL, q.BidC };
         var ask = lowFirst ? new[] { q.AskO, q.AskL, q.AskH, q.AskC } : new[] { q.AskO, q.AskH, q.AskL, q.AskC };
         var before = Trades;
         Step(bid[0], bid[0], ask[0], ask[0]);
         for (var i = 1; i < 4; i++) Step(bid[i - 1], bid[i], ask[i - 1], ask[i]);
         if (Trades - before > 1) BothInMinute++;
      }

      /// <summary>One straight move of the quotes: what they reach first trades first, at its price; what the first quote of a
      /// minute is already beyond trades at that quote.</summary>
      private void Step(double bid0, double bid1, double ask0, double ask1)
      {
         // how far along the move a quote reaches a level: 0 at once, more than 1 not at all
         static double Way(double from, double to, double level, bool up)
         {
            if (double.IsNaN(level)) return 2;
            if (up ? from >= level : from <= level) return 0;
            if (up ? to < level : to > level) return 2;
            return (level - from) / (to - from);
         }
         var at = 0.0;
         for (var rounds = 0; rounds < 1000; rounds++)
         {
            double b = bid0 + (bid1 - bid0) * at, a = ask0 + (ask1 - ask0) * at;
            Peak(b, a);
            var way = 2.0;
            Waiting hit = null;
            string rule = null;
            var level = double.NaN;
            var up = false;
            if (_units != 0)
            {
               var isLong = _units > 0;
               double from = isLong ? b : a, to = isLong ? bid1 : ask1;
               void Try(Rule r, bool stop)
               {
                  var l = Level(r, stop);
                  var w = Way(from, to, l, stop != isLong);
                  if (w < way) (way, rule, level, up) = (w, stop ? r.Source.Trail != null ? "Trailing stop" : "Stop" : "Target", l, stop != isLong);
               }
               Try(_stop, true);
               Try(_target, false);
            }
            foreach (var o in _orders)
            {
               var buys = o.Verb == "buy" || o.Verb == "exitshort";
               if (o.Verb == "sell" && _units <= 0 || o.Verb == "exitshort" && _units >= 0) continue;
               var w = Way(buys ? a : b, buys ? ask1 : bid1, o.Price, o.Up);
               if (w < way) (way, hit, rule, level, up) = (w, o, null, o.Price, o.Up);
            }
            if (way > 1) break;
            var side = hit != null ? hit.Verb == "buy" || hit.Verb == "exitshort" : _units < 0;
            // reached at once: the quote; on the way: the level itself
            var price = way == 0 ? side ? a : b : level;
            at += (1 - at) * way;
            if (hit != null) { _orders.Remove(hit); Execute(hit, price); }
            else Fill(-_units, price, rule);
         }
         Peak(bid1, ask1);
      }

      private void Peak(double bid, double ask)
      {
         if (_units > 0) _peak = Math.Max(_peak, bid);
         else if (_units < 0) _peak = Math.Min(_peak, ask);
      }

      private void Execute(Waiting o, double price)
      {
         if (o.Verb == "sell" || o.Verb == "exitshort")
         {
            var open = o.Verb == "sell" ? _units : -_units;
            if (open <= 0) return;
            var units = double.IsNaN(o.Quantity) ? open : Math.Min(open, Units(o, price));
            if (units > 0) Fill(o.Verb == "sell" ? -units : units, price, o.Tag);
            return;
         }
         var side = o.Verb == "buy" ? 1 : -1;
         if (_units * side > 0 && !_cumulate) return;
         var size = Units(o, price);
         if (!(size > 0)) { Note("[NO-SIZE] an amount of money that buys nothing is not traded"); return; }
         var held = _units * side > 0 ? Math.Abs(_units) : 0;
         if ((held + size) * price * _cfg.AccountPerQuote() > _cfg.Equity * _cfg.Leverage)
         {
            Note(string.Format(CultureInfo.InvariantCulture, "[NO-CASH] entries beyond {0:0} times the account of {1:0} are not traded", _cfg.Leverage, _cfg.Equity));
            return;
         }
         // [TURN] the other side's position closes as a whole, then the new one opens
         if (_units * side < 0) Fill(-_units, price, o.Tag + " (turn)");
         Fill(side * size, price, o.Tag);
      }

      private double Units(Waiting o, double price) => Math.Round(o.Cash ? o.Quantity / price : o.Quantity * _cfg.ContractUnits, 4);

      private void Fill(double units, double price, string tag)
      {
         _host.Trade(units, price, tag);
         _fills.Add((_bars.Count, price));                          // the bar that runs, or the one that just closed on QUIT
         if (_units == 0 || Math.Sign(units) == Math.Sign(_units))
         {
            if (_units == 0)
            {
               // [RULES] a new position has the stop and target of the run that ordered it, not those of the position before
               if (_stop != null && _stop.Run != _runs) _stop = null;
               if (_target != null && _target.Run != _runs) _target = null;
               _openValue = _openProfit = 0;
            }
            _average = (_average * Math.Abs(_units) + price * Math.Abs(units)) / (Math.Abs(_units) + Math.Abs(units));
            _units += units;
            _openValue += Math.Abs(units) * price;
            _peak = _average;
            if (units > 0) _longTriggered = true; else _shortTriggered = true;
            return;
         }
         var gain = (price - _average) * -units;
         _profit += gain;
         _openProfit += gain;
         _units += units;
         if (Math.Abs(_units) > 1e-9) return;
         _units = _average = 0;
         _closedPerformance.Add(_openValue == 0 ? 0 : _openProfit / _openValue);
         Trades++;
      }

      /// <summary>The end of the data: the open position leaves at the last quote.</summary>
      public void Finish()
      {
         if (_units != 0) Fill(-_units, _units > 0 ? _last.BidC : _last.AskC, "End of the test");
      }
   }
}
