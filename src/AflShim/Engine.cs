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
using System.Linq;

namespace QuantroLean.AflShim
{
   /// <summary>One minute of a market, bid and ask.</summary>
   public struct AflQuote
   {
      public double BidO, BidH, BidL, BidC, AskO, AskH, AskL, AskC, Volume;
   }

   /// <summary>How a run is set up.</summary>
   public sealed class AflConfig
   {
      public string Symbol;
      public int Interval = 86400;                                // seconds
      /// <summary>A market that trades around the clock: its day ends at 17:00 New York time. Otherwise the day is the
      /// calendar day of the regular session.</summary>
      public bool AroundTheClock;
      public TimeSpan SessionStart = TimeSpan.Zero, SessionEnd = TimeSpan.FromDays(1);
      /// <summary>[EARLY-CLOSE] The time a session ends on a day, where the market's calendar knows it.</summary>
      public Func<DateTime, DateTime?> Closes = day => null;
      public DateTime TradeFrom;                                  // the bars' time zone
      public double TickSize = 0.01;
      public double MarginDeposit = 1000;
      /// <summary>What percent sizes refer to; it stays the same for the whole run [CONSTANT-SIZE].</summary>
      public double Equity = 100000;
      /// <summary>The bars a formula sees at most.</summary>
      public int MaxBars = 4000;
      public Dictionary<string, string> Parameters = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
      /// <summary>Symbols of the formula under the name of the feed that stands for them.</summary>
      public Dictionary<string, string> ForeignNames = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
   }

   public interface IAflHost
   {
      void Trade(double signedUnits, double price, string tag);
   }

   /// <summary>The four signals with their prices, the size and the settings after one pass of the formula.</summary>
   internal sealed class AflSignals
   {
      public const int Buy = 0, Sell = 1, Short = 2, Cover = 3;
      public readonly double[][] Signal = new double[4][];
      public readonly double[][] Price = new double[4][];
      public double[] Size;
      public AflSettings Set;
      private static readonly string[] s_names = { "buy", "sell", "short", "cover" };

      public static AflSignals Of(Interp x)
      {
         var r = new AflSignals { Set = x.Settings };
         for (var k = 0; k < 4; k++)
         {
            r.Signal[k] = x.Array(x.Get(s_names[k]));
            r.Price[k] = x.Array(x.Get(s_names[k] + "price"));
         }
         r.Size = x.Array(x.Program.Globals.ContainsKey("positionsize") || !x.Settings.SizeSet ? x.Get("positionsize") : x.Settings.Size);
         return r;
      }

      public int Delay(int k) => k == Buy ? Set.BuyDelay : k == Sell ? Set.SellDelay : k == Short ? Set.ShortDelay : Set.CoverDelay;

      /// <summary>The signal that trades on bar t, or 0.</summary>
      public double On(int k, int t)
      {
         var i = t - Delay(k);
         return i >= 0 && Maths.On(Signal[k][i]) ? Signal[k][i] : 0;
      }
   }

   /// <summary>[UNITS] The size of a trade from the platform's PositionSize.</summary>
   internal static class Sizing
   {
      public static double Units(double size, double price, double equity, bool futures, double margin)
      {
         if (double.IsNaN(size)) size = -100;
         if (size < -2000) return -2000 - size;
         if (size < -100) return 0;                                 // a part of a position that does not exist
         var money = size >= 0 ? size : equity * -size / 100;
         return futures ? money / margin : money / price;
      }
   }

   /// <summary>[LIVE-EVALUATION] Trades a formula as it would trade live: whenever a bar closes the formula runs over the
   /// bars so far and its newest element decides. Where trade prices or delays refer to a bar's open the formula also runs
   /// on the first quote of the bar; what it says there without the rest of the bar is traded at the open. A signal that
   /// asks for the open of a bar but needs that bar's later prices is not tradable: it trades at the next open and is
   /// counted [LOOK-AHEAD]. Buys pay the ask, sales get the bid.</summary>
   public sealed class AflEngine : IAflWorld
   {
      private sealed class Series
      {
         public readonly List<double> O = new List<double>(), H = new List<double>(), L = new List<double>(), C = new List<double>(), V = new List<double>();
         public double BarO, BarH, BarL, BarC, BarV;
         public bool HasBar;

         public void Quote(in AflQuote q)
         {
            if (!HasBar) { BarO = q.BidO; BarH = q.BidH; BarL = q.BidL; BarV = 0; HasBar = true; }
            else { BarH = Math.Max(BarH, q.BidH); BarL = Math.Min(BarL, q.BidL); }
            BarC = q.BidC;
            BarV += q.Volume;
         }

         public void Close()
         {
            var last = C.Count > 0 ? C[C.Count - 1] : double.NaN;
            O.Add(HasBar ? BarO : last);
            H.Add(HasBar ? BarH : last);
            L.Add(HasBar ? BarL : last);
            C.Add(HasBar ? BarC : last);
            V.Add(HasBar ? BarV : 0);
            HasBar = false;
         }
      }

      private readonly AflProgram _program;
      private readonly AflConfig _cfg;
      private readonly IAflHost _host;
      private readonly Interp _interp;
      private readonly bool _pricesAssigned, _marginRead;
      private readonly Series _main = new Series();
      private readonly Dictionary<string, Series> _others = new Dictionary<string, Series>(StringComparer.OrdinalIgnoreCase);
      private readonly List<DateTime> _start = new List<DateTime>();
      private DateTime _barStart, _barEnd, _lastEnd;
      private bool _barOpen;
      private AflQuote _last;
      private double _barFirstOpen;
      private int _barsBefore;                                      // finished bars when the current one opened
      private readonly HashSet<string> _notes = new HashSet<string>();
      public IEnumerable<string> Notes => _notes;

      // the position
      private int _side, _entryBar;
      private double _units, _entry, _peak, _peakTrade;
      private readonly double[] _amount = new double[4];
      private AflStop[] _stops = new AflStop[4];
      private bool _stopsAtOnce, _nextBarStop;
      private int _noEntryBefore, _holdMinBars;

      // orders for the next open
      private readonly List<int> _late = new List<int>();
      private AflSignals _known;                                    // of the last pass
      private AflSignals _openA, _openB;                            // of the passes on the current bar's open
      private int _exitBar = -1, _exitSide;
      private bool _exitAtClose;

      public int BarsSeen => _main.C.Count;
      public int Trades { get; private set; }
      public int LookAhead { get; private set; }
      public int BestPrice { get; private set; }
      public int SameBar { get; private set; }
      public int LateClose { get; private set; }
      private double _volume;
      /// <summary>[NO-VOLUME] The formula reads a volume the market's data do not have.</summary>
      public bool VolumeMissing => _volume == 0 && _program.Read.Contains("volume");
      public int Passes { get; private set; }

      public AflEngine(AflProgram program, AflConfig config, IAflHost host)
      {
         _program = program;
         _cfg = config;
         _host = host;
         _interp = new Interp(program);
         _pricesAssigned = new[] { "buyprice", "sellprice", "shortprice", "coverprice" }.Any(program.Assigned.Contains);
         _marginRead = program.Read.Contains("margindeposit");
         foreach (var feed in config.ForeignNames.Values.Distinct()) _others[feed] = new Series();
      }

      // ---- the surroundings a formula reads ----------------------------------------------------------------------------

      string IAflWorld.Symbol => _cfg.Symbol;
      int IAflWorld.Interval => _cfg.Interval;
      double IAflWorld.TickSize => _cfg.TickSize;
      double IAflWorld.MarginDeposit => _cfg.MarginDeposit;
      private int _testStart, _from, _seen;
      private DateTime _nextStart;
      private bool _forming;
      private double[] _padding;
      int IAflWorld.TestStart => _testStart;
      DateTime IAflWorld.NextStart => _nextStart;
      string IAflWorld.Parameter(string name) => _cfg.Parameters.TryGetValue(name, out var v) ? v : null;
      void IAflWorld.Note(string text) => _notes.Add(text);

      AflBars IAflWorld.Foreign(string symbol)
      {
         if (!_cfg.ForeignNames.TryGetValue(symbol, out var feed)) return null;
         return Window(_others[feed], _seen, null, default);
      }

      // ---- bars --------------------------------------------------------------------------------------------------------

      private (DateTime Start, DateTime End)? BarOf(DateTime minute)
      {
         if (minute.TimeOfDay < _cfg.SessionStart || minute.TimeOfDay >= _cfg.SessionEnd) return null;
         if (_cfg.Interval >= 86400)
         {
            var day = _cfg.AroundTheClock ? minute.AddHours(7).Date : minute.Date;
            var end = _cfg.SessionEnd < TimeSpan.FromDays(1) ? day + _cfg.SessionEnd : _cfg.AroundTheClock ? day.AddHours(17) : day.AddDays(1);
            if (_cfg.Closes(day) is DateTime early && early < end && early > day) end = early;
            return (day, end);
         }
         var from = minute.Date.AddSeconds(Math.Floor(minute.TimeOfDay.TotalSeconds / _cfg.Interval) * _cfg.Interval);
         return (from, from.AddSeconds(_cfg.Interval));
      }

      private DateTime After(DateTime barStart)
      {
         if (_cfg.Interval < 86400)
         {
            var next = barStart.AddSeconds(_cfg.Interval);
            if (next.TimeOfDay >= _cfg.SessionStart && next.TimeOfDay < _cfg.SessionEnd && next.Date == barStart.Date) return next;
            if (_cfg.SessionEnd >= TimeSpan.FromDays(1)) return next;
            barStart = barStart.Date;
         }
         var day = barStart.Date.AddDays(1);
         while (day.DayOfWeek == DayOfWeek.Saturday || day.DayOfWeek == DayOfWeek.Sunday) day = day.AddDays(1);
         return day;
      }

      /// <summary>One minute of the market; `others` holds the same minute of the symbols the formula reads besides.</summary>
      public void Minute(DateTime start, DateTime end, in AflQuote q, IReadOnlyDictionary<string, AflQuote> others)
      {
         var bar = BarOf(start);
         if (bar == null) return;
         if (_barOpen && bar.Value.Start != _barStart)
         {
            // [DAILY-BREAK] a market's trading hours are known beforehand: a day whose quotes end up to ten minutes before
            // its end closed at its last quote. [LATE-CLOSE] Otherwise what the close decides trades at this first quote after it.
            if (_cfg.Interval < 86400 || _barEnd - _lastEnd > TimeSpan.FromMinutes(10))
            {
               LateClose++;
               _last = new AflQuote { BidO = q.BidO, BidH = q.BidO, BidL = q.BidO, BidC = q.BidO, AskO = q.AskO, AskH = q.AskO, AskL = q.AskO, AskC = q.AskO };
            }
            CloseBar();
         }
         var first = !_barOpen;
         if (first)
         {
            (_barStart, _barEnd) = bar.Value;
            _barOpen = true;
            _barFirstOpen = q.BidO;
            _barsBefore = _start.Count;
            _openA = _openB = null;
         }
         foreach (var o in others)
            if (_others.TryGetValue(o.Key, out var series)) series.Quote(o.Value);
         if (first) AtOpen(q);
         if (_side != 0) IntrabarStops(q);
         _main.Quote(q);
         _volume += q.Volume;
         _last = q;
         _lastEnd = end;
         if (end >= _barEnd) CloseBar();
      }

      private void CloseBar()
      {
         _barOpen = false;
         _start.Add(_barStart);
         _main.Close();
         foreach (var series in _others.Values) series.Close();
         if (_barStart >= _cfg.TradeFrom) AtClose();
      }

      private bool Trading => _barStart >= _cfg.TradeFrom;

      // ---- passes of the formula ---------------------------------------------------------------------------------------

      /// <summary>The first `count` bars from the window's start on. With `open` one more bar follows, built from these
      /// prices; another symbol's bar is then its own open.</summary>
      private AflBars Window(Series s, int count, double[] open, DateTime openStart)
      {
         var forming = s == _main ? open != null : _forming;
         var n = count - _from;
         double[] Copy(List<double> a)
         {
            var v = new double[n + (forming ? 1 : 0)];
            a.CopyTo(_from, v, 0, n);
            return v;
         }
         var r = new AflBars { O = Copy(s.O), H = Copy(s.H), L = Copy(s.L), C = Copy(s.C), V = Copy(s.V) };
         if (forming)
         {
            if (open == null)
            {
               var o = s.C.Count > count ? s.O[count] : s.HasBar ? s.BarO : n > 0 ? r.C[n - 1] : double.NaN;
               open = new[] { o, o, o, o, 0 };
            }
            (r.O[n], r.H[n], r.L[n], r.C[n], r.V[n]) = (open[0], open[1], open[2], open[3], open[4]);
         }
         r.Oi = Zeros(r.C.Length);
         r.Start = new DateTime[r.C.Length];
         _start.CopyTo(_from, r.Start, 0, n);
         if (forming) r.Start[n] = openStart == default ? _barStart : openStart;
         return r;
      }

      private double[] Zeros(int n) => _padding != null && _padding.Length == n ? _padding : _padding = new double[n];

      /// <summary>One pass over the bars so far. `open`: the current bar's prices as far as they are taken to be known.</summary>
      private AflSignals Pass(double[] open)
      {
         // [WINDOW] the oldest bars go in blocks: the formula's memory of its own trades does not move with every bar
         var n = open != null ? _barsBefore : _start.Count;
         var block = Math.Max(1, _cfg.MaxBars / 4);
         _from = n <= _cfg.MaxBars ? 0 : ((n - _cfg.MaxBars - 1) / block + 1) * block;
         _forming = open != null;
         _seen = n;
         _nextStart = After(_forming ? _barStart : _start[n - 1]);
         var at = _start.BinarySearch(_cfg.TradeFrom);
         _testStart = Math.Max(0, (at < 0 ? ~at : at) - _from);
         _interp.Run(Window(_main, n, open, _barStart), this);
         Passes++;
         return AflSignals.Of(_interp);
      }

      private AflSignals OpenPass(bool second)
      {
         var o = _barFirstOpen;
         // the second pass sees another rest of the bar: what both agree on does not depend on it
         if (second) return _openB ??= Pass(new[] { o, o * 1.004, o * 0.996, o * 1.002, _barsBefore > 0 ? _main.V[_barsBefore - 1] : 0 });
         return _openA ??= Pass(new[] { o, o, o, o, 0 });
      }

      private static bool Near(double a, double b) => Math.Abs(a - b) <= 1e-9 * Math.Max(Math.Abs(a), Math.Abs(b));

      /// <summary>Is the price of signal k set by the bar's open alone?</summary>
      private bool PriceAtOpen(int k)
      {
         if (!_pricesAssigned) return false;                        // the preset price is the close
         double a = Last(OpenPass(false).Price[k]), b = Last(OpenPass(true).Price[k]);
         return !double.IsNaN(a) && Near(a, b);
      }

      private static double Last(double[] a) => a[a.Length - 1];

      // ---- trading -----------------------------------------------------------------------------------------------------

      private static bool IsBuy(int k) => k == AflSignals.Buy || k == AflSignals.Cover;

      private int BarNumber => _barOpen ? _start.Count : _start.Count - 1;

      private void Leave(double price, string tag, bool stop)
      {
         _host.Trade(-_side * _units, price, tag);
         Trades++;
         _exitBar = BarNumber;
         _exitSide = _side;
         _exitAtClose = !_barOpen;
         if (stop)
            foreach (var s in _stops) if (s != null && s.ReEntryDelay > 0) _noEntryBefore = Math.Max(_noEntryBefore, BarNumber + s.ReEntryDelay);
         _side = 0;
         _units = 0;
         _nextBarStop = false;
      }

      private double Units(AflSignals s, int t, double price)
      {
         // [ROUND-LOT] RoundLotSize is not applied: it is the lot of a stock exchange, and 100 units of an index are no size
         // a percentage of the equity ever reaches
         return Math.Round(Sizing.Units(s.Size[t], price, _cfg.Equity, s.Set.Futures || _marginRead, _cfg.MarginDeposit), 4);
      }

      private void Enter(int side, AflSignals s, int t, double price, bool more)
      {
         if (BarNumber < _noEntryBefore) return;
         var units = Units(s, t, price);
         if (!(units > 0) || double.IsInfinity(units))
         {
            _notes.Add("[NO-SIZE] a signal with size zero does not trade");
            return;
         }
         // [SCALE-CASH] a position grows as far as the account carries it: its cost against the constant equity
         var each = s.Set.Futures || _marginRead ? _cfg.MarginDeposit : price * s.Set.Option("AccountMargin", 100) / 100;
         if (more && (_units + units) * each > _cfg.Equity * 1.0001) return;
         _host.Trade(side * units, price, more ? side > 0 ? "Scale in long" : "Scale in short" : side > 0 ? "Buy" : "Short");
         if (more)
         {
            _entry = (_entry * _units + price * units) / (_units + units);
            _units += units;
            return;
         }
         _side = side;
         _units = units;
         _entry = _peak = _peakTrade = price;
         _entryBar = BarNumber;
         _nextBarStop = false;
         _stops = s.Set.Stops;
         _stopsAtOnce = s.Set.StopsAtOnce;
         _holdMinBars = s.Set.HoldMinBars;
         // [STOP-AMOUNT] sampled at the entry: on the open the last finished bar is the newest known one
         if (s != _known) t = Math.Max(0, t - 1);
         for (var i = 0; i < 4; i++)
            if (_stops[i] != null) _amount[i] = _stops[i].Amount[t];
      }

      private void ScaleOut(AflSignals s, int t, double price)
      {
         var units = Math.Min(Units(s, t, price), _units);
         if (!(units > 0)) return;
         if (units >= _units) { Leave(price, "Scale out", false); return; }
         _host.Trade(-_side * units, price, "Scale out");
         _units = Math.Round(_units - units, 4);
      }

      /// <summary>The price a stop acts at, or NaN.</summary>
      private double Level(int type, double peak)
      {
         var s = _stops[type];
         var a = _amount[type];
         if (s == null || double.IsNaN(a)) return double.NaN;
         if (type == 2)
         {
            if (s.Mode == 1) return peak * (1 - _side * a / 100);
            if (s.Mode == 2) return peak - _side * a;
            return (peak - _entry) * _side <= 0 ? double.NaN : peak - (peak - _entry) * a / 100;      // a part of the open profit
         }
         var way = s.Mode == 1 ? _entry * a / 100 : a;
         return type == 0 ? _entry - _side * way : _entry + _side * way;
      }

      private bool Active(int type)
      {
         var s = _stops[type];
         if (s == null) return false;
         var since = BarNumber - _entryBar;
         return since >= s.ValidFrom && (s.ValidTo < 0 || since <= s.ValidTo) && since >= _holdMinBars && (since > 0 || _stopsAtOnce);
      }

      private static readonly string[] s_stopNames = { "Stop loss", "Profit target", "Trailing stop", "N-bar stop" };

      /// <summary>Stops that work inside a bar at their own level, minute by minute; a minute that opens beyond the level
      /// fills at its open.</summary>
      private void IntrabarStops(in AflQuote q)
      {
         double open = _side > 0 ? q.BidO : q.AskO, high = _side > 0 ? q.BidH : q.AskH, low = _side > 0 ? q.BidL : q.AskL;
         for (var type = 0; type < 3; type++)
         {
            if (!Active(type) || _stops[type].ExitAtStop != 1) continue;
            var level = Level(type, _peak);
            if (double.IsNaN(level)) continue;
            var against = type != 1;                               // loss and trailing stops wait on the losing side
            var hit = against == _side > 0 ? low <= level : high >= level;
            if (!hit) continue;
            var worse = against == _side > 0 ? Math.Min(level, open) : Math.Max(level, open);
            Leave(worse, s_stopNames[type], true);
            return;
         }
         _peak = _side > 0 ? Math.Max(_peak, high) : Math.Min(_peak, low);
      }

      /// <summary>The stops that look at one trade price only (ExitAtStop 0).</summary>
      private int StopAtPrice(double price)
      {
         for (var type = 0; type < 3; type++)
         {
            if (!Active(type) || _stops[type].ExitAtStop != 0) continue;
            var level = Level(type, _peakTrade);
            if (double.IsNaN(level)) continue;
            if (type != 1 ? (price - level) * _side <= 0 : (price - level) * _side >= 0) return type;
         }
         return -1;
      }

      private bool BarsUp() => _stops[3] != null && Active(3) && BarNumber - _entryBar >= _amount[3];

      private void AtOpen(in AflQuote q)
      {
         if (!Trading || _start.Count == 0) return;
         foreach (var k in _late)
         {
            // [NEXT-OPEN] orders of the last bar's signals
            if (k == AflSignals.Sell && _side > 0 || k == AflSignals.Cover && _side < 0)
               Leave(_side > 0 ? q.BidO : q.AskO, k == AflSignals.Sell ? "Sell" : "Cover", false);
            else if ((k == AflSignals.Buy || k == AflSignals.Short) && _known != null)
            {
               var side = k == AflSignals.Buy ? 1 : -1;
               if (_side == -side) Leave(_side > 0 ? q.BidO : q.AskO, "Reverse", false);
               if (_side == 0) Enter(side, _known, _known.Size.Length - 1, side > 0 ? q.AskO : q.BidO, false);
            }
         }
         _late.Clear();
         if (!_pricesAssigned) return;                              // every price is the close

         var a = OpenPass(false);
         var t = a.Size.Length - 1;
         double exit = _side > 0 ? q.BidO : q.AskO;
         if (_side != 0)
         {
            var k = _side > 0 ? AflSignals.Sell : AflSignals.Cover;
            var turn = _side > 0 ? AflSignals.Short : AflSignals.Buy;
            if ((_nextBarStop || BarsUp() || StopAtPrice(exit) >= 0) && PriceAtOpen(k))
            {
               var type = _nextBarStop ? 0 : StopAtPrice(exit);
               Leave(exit, type < 0 ? s_stopNames[3] : s_stopNames[type], true);
            }
            else if (BarNumber - _entryBar >= a.Set.HoldMinBars && Known(k, t)) Leave(exit, _side > 0 ? "Sell" : "Cover", false);
            else if (a.Set.ReverseExits && Known(turn, t) && a.On(turn, t) != AflSettings.ScaleOut) Leave(exit, "Reverse", false);
            else if (_side > 0 ? a.On(AflSignals.Buy, t) >= AflSettings.ScaleIn && Known(AflSignals.Buy, t)
                               : a.On(AflSignals.Short, t) >= AflSettings.ScaleIn && Known(AflSignals.Short, t))
               Scale(a, t, _side > 0 ? AflSignals.Buy : AflSignals.Short, q.AskO, q.BidO);
         }
         if (_side == 0)
            foreach (var k in new[] { AflSignals.Buy, AflSignals.Short })
            {
               if (!Known(k, t) || a.On(k, t) == AflSettings.ScaleOut) continue;
               var side = k == AflSignals.Buy ? 1 : -1;
               if (_exitBar == BarNumber && _exitSide == side) continue;
               Enter(side, a, t, side > 0 ? q.AskO : q.BidO, false);
               break;
            }
      }

      /// <summary>A signal for this bar that stands at its open, whatever the bar brings.</summary>
      private bool Known(int k, int t) =>
         OpenPass(false).On(k, t) != 0 && OpenPass(true).On(k, t) == OpenPass(false).On(k, t) && PriceAtOpen(k);

      private void Scale(AflSignals s, int t, int k, double ask, double bid)
      {
         if (s.On(k, t) == AflSettings.ScaleIn) Enter(_side, s, t, _side > 0 ? ask : bid, true);
         else ScaleOut(s, t, _side > 0 ? bid : ask);
      }

      private void AtClose()
      {
         var s = _known = Pass(null);
         var t = s.Size.Length - 1;
         var bars = _interp.Bars;
         double high = bars.H[t], low = bars.L[t], close = bars.C[t], spread = Math.Max(0, _last.AskC - _last.BidC);

         // how signal k trades now: at a price, not at all (NaN), or at the next open (put on the list)
         double At(int k)
         {
            var p = s.Price[k][t];
            if (double.IsNaN(p)) { _notes.Add("[NEXT-OPEN] the price of a trade is the next bar's: it trades at the next open"); _late.Add(k); return double.NaN; }
            if (Near(p, close)) return IsBuy(k) ? _last.AskC : _last.BidC;
            if (PriceAtOpen(k))
            {
               // a delayed signal was there at the open: it traded then or its time is over
               if (s.Delay(k) == 0) { LookAhead++; _late.Add(k); }
               return double.NaN;
            }
            if (IsBuy(k) ? p <= low : p >= high) BestPrice++;
            p = Math.Clamp(p, low, high);
            return IsBuy(k) ? p + spread : p;
         }

         if (_side != 0)
         {
            var k = _side > 0 ? AflSignals.Sell : AflSignals.Cover;
            var turn = _side > 0 ? AflSignals.Short : AflSignals.Buy;
            var trade = s.Price[k][t];
            if (double.IsNaN(trade)) trade = close;
            var type = _nextBarStop ? 0 : StopAtPrice(trade);
            _peakTrade = _side > 0 ? Math.Max(_peakTrade, trade) : Math.Min(_peakTrade, trade);
            if (_nextBarStop || type >= 0 || BarsUp())
            {
               var p = At(k);
               if (!double.IsNaN(p)) Leave(p, type < 0 ? s_stopNames[3] : s_stopNames[type], true);
            }
            else if (s.On(k, t) != 0 && BarNumber - _entryBar >= s.Set.HoldMinBars && (BarNumber > _entryBar || s.Set.SameBarExit))
            {
               var p = At(k);
               if (!double.IsNaN(p)) Leave(p, _side > 0 ? "Sell" : "Cover", false);
            }
            else if (s.Set.ReverseExits && s.On(turn, t) != 0 && s.On(turn, t) != AflSettings.ScaleOut)
            {
               var p = At(turn);
               if (!double.IsNaN(p)) Leave(p, "Reverse", false);
            }
            else
            {
               var own = _side > 0 ? AflSignals.Buy : AflSignals.Short;
               if (s.On(own, t) >= AflSettings.ScaleIn && BarNumber > _entryBar)
               {
                  var p = s.On(own, t) == AflSettings.ScaleOut ? close : At(own);
                  if (!double.IsNaN(p)) Scale(s, t, own, p, s.On(own, t) == AflSettings.ScaleOut ? close : p);
               }
            }
         }
         // [NEXT-BAR-STOP] stops that see the bar's range and leave on the next bar
         if (_side != 0 && !_nextBarStop)
            for (var type = 0; type < 3; type++)
            {
               if (!Active(type) || _stops[type].ExitAtStop != 2) continue;
               _peak = _side > 0 ? Math.Max(_peak, high) : Math.Min(_peak, low);
               var level = Level(type, _peak);
               if (!double.IsNaN(level) && (type != 1 ? _side > 0 ? low <= level : high >= level : _side > 0 ? high >= level : low <= level)) _nextBarStop = true;
            }
         if (_side != 0)
            for (var i = 0; i < 4; i++)
            {
               // [VOLATILE-STOP] an amount that moves with the bars
               var stop = s.Set.Stops[i];
               if (stop == null || _stops[i] == null) continue;
               _stops[i] = stop;
               if (stop.Volatile) _amount[i] = stop.Amount[t];
            }
         // [TURN-AT-OPEN] a position that leaves at the next open makes room for the entry of the other side there
         var leaving = _side != 0 && _late.Contains(_side > 0 ? AflSignals.Sell : AflSignals.Cover);
         if (_side == 0 || leaving)
            foreach (var k in new[] { AflSignals.Buy, AflSignals.Short })
            {
               if (s.On(k, t) == 0 || s.On(k, t) == AflSettings.ScaleOut || _late.Contains(k)) continue;
               var side = k == AflSignals.Buy ? 1 : -1;
               if (leaving && side == _side) continue;
               // left at this close: not back in the same direction at the same close
               if (_exitBar == BarNumber && _exitAtClose && _exitSide == side) continue;
               var leave = side > 0 ? AflSignals.Sell : AflSignals.Cover;
               var both = s.On(leave, t) != 0 && s.Set.SameBarExit && s.Set.HoldMinBars == 0;
               if (both && Near(s.Price[k][t], s.Price[leave][t])) { SameBar++; continue; }       // in and out at one price
               var p = At(k);
               if (!double.IsNaN(p))
               {
                  if (_side != 0)
                  {
                     // the entry trades now, the exit was for the next open: the turn takes the entry's price
                     _late.Remove(_side > 0 ? AflSignals.Sell : AflSignals.Cover);
                     Leave(p, "Reverse", false);
                  }
                  Enter(side, s, t, p, false);
                  if (both && _side != 0)
                  {
                     var out_ = At(leave);
                     if (!double.IsNaN(out_)) Leave(out_, side > 0 ? "Sell" : "Cover", false);
                  }
               }
               break;
            }
      }

      /// <summary>The end of the data: the open position leaves at the last quote. Then the formula runs once over all bars
      /// at a time, as the platform's own backtest does; its figures tell what looking ahead would have been worth.</summary>
      public (int Trades, double Net)? Finish()
      {
         if (_barOpen) CloseBar();
         if (_side != 0) Leave(_side > 0 ? _last.BidC : _last.AskC, "End of the test", false);
         if (_start.Count == 0 || _known == null) return null;
         var keep = _cfg.MaxBars;
         _cfg.MaxBars = int.MaxValue;
         var s = Pass(null);
         _cfg.MaxBars = keep;
         var r = BarBacktest.Run(_interp.Bars, s, _testStart, _cfg.Equity, _marginRead, _cfg.MarginDeposit, false);
         return (r.Trades, r.Equity[r.Equity.Length - 1] - _cfg.Equity);
      }
   }

   /// <summary>The platform's backtest over finished arrays, bar by bar and with every signal and price of a bar known: what
   /// Equity() returns and what a formula that looks ahead lives on.</summary>
   internal static class BarBacktest
   {
      internal sealed class Outcome
      {
         public double[] Equity;
         public int Trades;
         public readonly double[][] Signal = new double[4][];       // without the redundant ones, exits with their code
      }

      public static double[] OfFormula(Interp x, int flags)
      {
         var s = AflSignals.Of(x);
         var futures = x.Program.Read.Contains("margindeposit");
         var r = Run(x.Bars, s, 0, s.Set.Option("InitialEquity", 100000), futures, x.World.MarginDeposit, flags > 0);
         if (flags > 0)
         {
            x.Put("buy", r.Signal[0]);
            x.Put("sell", r.Signal[1]);
            x.Put("short", r.Signal[2]);
            x.Put("cover", r.Signal[3]);
         }
         return r.Equity;
      }

      public static Outcome Run(AflBars b, AflSignals s, int from, double cash, bool margin, double deposit, bool signals)
      {
         var n = b.Count;
         var r = new Outcome { Equity = new double[n] };
         if (signals) for (var k = 0; k < 4; k++) r.Signal[k] = new double[n];
         int side = 0, entryBar = 0;
         double units = 0, entry = 0, peak = 0, booked = cash;
         var amount = new double[4];
         var nextBar = false;

         void Mark(int k, int t, double code)
         {
            var i = t - s.Delay(k);                                 // back to the bar of the signal
            if (signals && i >= 0) r.Signal[k][i] = code;
         }
         double PriceOf(int k, int t) => double.IsNaN(s.Price[k][t]) ? double.NaN : Math.Clamp(s.Price[k][t], b.L[t], b.H[t]);
         void Leave(double price)
         {
            booked += side * units * (price - entry);
            side = 0;
            r.Trades++;
            nextBar = false;
         }
         // the first stop that acts on bar t: its code and price
         (int Code, double Price) Stop(int t)
         {
            var k = side > 0 ? 1 : 3;
            var since = t - entryBar;
            if (nextBar) return (2, PriceOf(k, t));
            var stops = s.Set.Stops;
            bool On(int type) => stops[type] != null && since >= stops[type].ValidFrom && (stops[type].ValidTo < 0 || since <= stops[type].ValidTo)
                                 && !double.IsNaN(amount[type]) && since >= s.Set.HoldMinBars;
            var barsUp = On(3) && since >= amount[3];
            if (barsUp && stops[3].ExitAtStop == 1) return (5, PriceOf(k, t));
            for (var type = 0; type < 3; type++)
            {
               if (!On(type)) continue;
               var st = stops[type];
               if (st.Volatile) amount[type] = st.Amount[t];
               double level;
               if (type == 2)
                  level = st.Mode == 1 ? peak * (1 - side * amount[2] / 100) : st.Mode == 2 ? peak - side * amount[2]
                     : (peak - entry) * side <= 0 ? double.NaN : peak - (peak - entry) * amount[2] / 100;
               else
                  level = entry + (type == 1 ? side : -side) * (st.Mode == 1 ? entry * amount[type] / 100 : amount[type]);
               if (double.IsNaN(level)) continue;
               var below = type != 1 == side > 0;                    // hit from above
               if (st.ExitAtStop == 0)
               {
                  var p = PriceOf(k, t);
                  if (below ? p <= level : p >= level) return (type + 2, p);
               }
               else if (below ? b.L[t] <= level : b.H[t] >= level)
               {
                  if (st.ExitAtStop == 1) return (type + 2, below ? Math.Min(level, b.O[t]) : Math.Max(level, b.O[t]));
                  nextBar = true;
                  return (0, 0);
               }
            }
            return barsUp ? (5, PriceOf(k, t)) : (0, 0);
         }

         for (var t = 0; t < n; t++)
         {
            var left = 0;
            if (side != 0)
            {
               int own = side > 0 ? 1 : 3, turn = side > 0 ? 2 : 0;
               var (code, price) = Stop(t);
               if (code != 0 && !double.IsNaN(price)) { Mark(own, t, code); left = side; Leave(price); }
               else if (s.On(own, t) != 0 && t - entryBar >= s.Set.HoldMinBars && !double.IsNaN(PriceOf(own, t)))
               {
                  Mark(own, t, 1);
                  left = side;
                  Leave(PriceOf(own, t));
               }
               else if (s.Set.ReverseExits && s.On(turn, t) != 0 && !double.IsNaN(PriceOf(turn, t))) { left = side; Leave(PriceOf(turn, t)); }
               else peak = side > 0 ? Math.Max(peak, b.H[t]) : Math.Min(peak, b.L[t]);
            }
            if (side == 0 && t >= from)
               foreach (var k in new[] { 0, 2 })
               {
                  var way = k == 0 ? 1 : -1;
                  if (s.On(k, t) == 0 || s.On(k, t) == AflSettings.ScaleOut || left == way) continue;
                  var p = PriceOf(k, t);
                  var leave = k + 1;
                  if (double.IsNaN(p) || p <= 0) continue;
                  var both = s.On(leave, t) != 0 && s.Set.SameBarExit && s.Set.HoldMinBars == 0;
                  if (both && p == PriceOf(leave, t)) continue;
                  units = Sizing.Units(s.Size[t], p, cash, s.Set.Futures || margin, deposit);
                  if (!(units > 0)) continue;
                  side = way;
                  entry = peak = p;
                  entryBar = t;
                  Mark(k, t, 1);
                  for (var i = 0; i < 4; i++) if (s.Set.Stops[i] != null) amount[i] = s.Set.Stops[i].Amount[t];
                  if (both && !double.IsNaN(PriceOf(leave, t))) { Mark(leave, t, 1); Leave(PriceOf(leave, t)); }
                  else if (s.Set.StopsAtOnce)
                  {
                     var (code, price) = Stop(t);
                     if (code > 0 && code != 5 && !double.IsNaN(price)) { Mark(leave, t, code); Leave(price); }
                  }
                  break;
               }
            r.Equity[t] = booked + (side == 0 || double.IsNaN(b.C[t]) ? 0 : side * units * (b.C[t] - entry));
         }
         if (side != 0) { r.Trades++; }
         return r;
      }
   }
}
