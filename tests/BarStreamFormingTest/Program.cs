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
using System.Linq;
using NinjaTrader.Data;
using NinjaTrader.Gui.Tools;
using NinjaTrader.NinjaScript;
using NinjaTrader.NinjaScript.BarsTypes;
using NinjaTrader.NinjaScript.Indicators;
using NinjaTrader.NinjaScript.Strategies;
using QuantroLean.NinjaShim;

// Unit test for the forming bar on a time-based series (ShimRuntime [TIME-SECONDARY-FORMING]).
// A time BarStream with EmulateFormingBar opens the next bar's forming slot BEFORE the bar-close
// callback, so at the callback the newest absolute index (Count-1) is that forming bar and the bar
// that JUST closed is at ClosedCount-1 (ClosedCount excludes the open forming slot). Without
// EmulateFormingBar there is no forming slot and ClosedCount == Count. This is the invariant the
// secondary bar-close callback relies on (closedCount = stream.ClosedCount - 1).
internal static class Program
{
    private static int _fail;

    private static void Check(string name, bool ok)
    {
        Console.WriteLine((ok ? "PASS " : "FAIL ") + name);
        if (!ok) _fail++;
    }

    private static readonly TimeZoneInfo NewYork = TimeZoneInfo.FindSystemTimeZoneById("Eastern Standard Time");

    // New York wall time of a January 2024 day in UTC
    private static DateTime Ny(int day, int hour, int minute, int second = 0)
        => TimeZoneInfo.ConvertTimeToUtc(new DateTime(2024, 1, day, hour, minute, second, DateTimeKind.Unspecified), NewYork);

    private static Bars Series(BarsPeriodType type, int value, int? begin, int end) => new Bars
    {
        BarsPeriod = new BarsPeriod { BarsPeriodType = type, Value = value },
        TradingHours = new TradingHours { SessionEndTimeZone = NewYork, SessionBeginMinuteOfDay = begin, SessionEndMinuteOfDay = end },
    };

    private static void Feed(BarStream stream, params DateTime[] ticks)
    {
        double price = 100;
        foreach (var ts in ticks) { stream.OnTick(ts, price, price, price, 1, () => { }); price += 1; }
    }

    // [SESSION-BARS] the time series cut their bars as the platform's bars types do: from the session begin, the last bar
    // ending with the session, a day being one session. Without the switch a bar is a slice of the UTC clock.
    private static void SessionBarCases()
    {
        const int rth = 9 * 60 + 30, end1610 = 16 * 60 + 10;

        var bars = Series(BarsPeriodType.Minute, 15, rth, end1610);
        Feed(new BarStream(bars, TimeSpan.FromMinutes(15)) { SessionBars = true },
             Ny(9, 9, 31), Ny(9, 9, 45), Ny(9, 16, 5), Ny(10, 9, 30, 5));
        Check("session: 15-minute bars close at 09:45, 10:00 and with the session at 16:10", bars.Count == 3
              && bars.Time.GetValueAt(0) == Ny(9, 9, 45) && bars.Time.GetValueAt(1) == Ny(9, 10, 0)
              && bars.Time.GetValueAt(2) == Ny(9, 16, 10));
        Check("session: the bar cut at the end is the last one of its session", bars.IsLastBarOfSession);

        bars = Series(BarsPeriodType.Minute, 15, null, end1610);
        Feed(new BarStream(bars, TimeSpan.FromMinutes(15)), Ny(9, 9, 31), Ny(9, 9, 45), Ny(9, 16, 5), Ny(10, 9, 30, 5));
        Check("clock: without the switch the last bar closes at 16:15 and is not the last of its session",
              bars.Time.GetValueAt(2) == Ny(9, 16, 15) && !bars.IsLastBarOfSession);

        bars = Series(BarsPeriodType.Minute, 60, rth, 16 * 60);
        Feed(new BarStream(bars, TimeSpan.FromMinutes(60)) { SessionBars = true },
             Ny(9, 9, 31), Ny(9, 10, 15), Ny(9, 10, 30), Ny(9, 15, 45), Ny(10, 9, 30));
        Check("session: 60-minute bars run from 09:30, the last one 30 minutes", bars.Count == 3
              && bars.Time.GetValueAt(0) == Ny(9, 10, 30) && bars.Time.GetValueAt(1) == Ny(9, 11, 30)
              && bars.Time.GetValueAt(2) == Ny(9, 16, 0));

        bars = Series(BarsPeriodType.Minute, 390, rth, 16 * 60);
        Feed(new BarStream(bars, TimeSpan.FromMinutes(390)) { SessionBars = true },
             Ny(9, 9, 30), Ny(9, 12, 0), Ny(9, 15, 59), Ny(10, 9, 30), Ny(11, 9, 30));
        Check("session: a 390-minute bar is the whole session", bars.Count == 2
              && bars.Time.GetValueAt(0) == Ny(9, 16, 0) && bars.Time.GetValueAt(1) == Ny(10, 16, 0)
              && bars.GetOpen(0) == 100 && bars.GetClose(0) == 102);

        bars = Series(BarsPeriodType.Day, 1, 18 * 60, 17 * 60);
        Feed(new BarStream(bars, TimeSpan.FromDays(1)) { SessionBars = true },
             Ny(8, 18, 0), Ny(8, 23, 30), Ny(9, 16, 59), Ny(9, 18, 0), Ny(10, 18, 0));
        Check("session: a day bar runs from 18:00 to 17:00 New York time", bars.Count == 2
              && bars.Time.GetValueAt(0) == Ny(9, 17, 0) && bars.Time.GetValueAt(1) == Ny(10, 17, 0)
              && bars.GetOpen(0) == 100 && bars.GetClose(0) == 102 && bars.GetOpen(1) == 103);

        bars = Series(BarsPeriodType.Day, 2, 18 * 60, 17 * 60);
        Feed(new BarStream(bars, TimeSpan.FromDays(2)) { SessionBars = true },
             Ny(8, 18, 0), Ny(9, 18, 0), Ny(10, 18, 0), Ny(11, 18, 0), Ny(12, 9, 0));
        Check("session: a bar of two days closes with its second session", bars.Count == 1
              && bars.Time.GetValueAt(0) == Ny(10, 17, 0) && bars.GetClose(0) == 101);

        var sessions = new SessionIterator { Bars = Series(BarsPeriodType.Minute, 1, 18 * 60, 17 * 60) };
        sessions.GetNextSession(Ny(9, 17, 0), true);
        Check("session: a bar stamped at the end belongs to the session it closes",
              sessions.ActualSessionBegin == Ny(8, 18, 0) && sessions.ActualSessionEnd == Ny(9, 17, 0));
        sessions.GetNextSession(Ny(9, 17, 30), false);
        Check("session: a time in the daily pause gives the next session",
              sessions.ActualSessionBegin == Ny(9, 18, 0) && sessions.ActualSessionEnd == Ny(10, 17, 0));
    }

    // Notes what a strategy reads at each OnBarUpdate: bar index, first tick of the bar, first bar of the session, close.
    private sealed class Reads : Strategy
    {
        internal readonly List<(int Bar, bool Tick, bool Day, double Px)> Calls = new();
        protected override void OnBarUpdate() => Calls.Add((CurrentBar, IsFirstTickOfBar, Bars.IsFirstBarOfSession, Close[0]));
    }

    private static List<(int Bar, bool Tick, bool Day, double Px)> Run(Calculate calculate, bool replayOrder,
                                                                      params (DateTime At, double Px)[] ticks)
    {
        var run = new ShimRuntime { SessionEndTimeZone = NewYork, SessionEndMinuteOfDay = 17 * 60, WriteLine = _ => { } };
        void Switch(string name) => typeof(ShimRuntime).GetProperty(name).SetValue(run, true);   // the host's switches
        Switch("EmulateFormingBar");
        Switch("HostedIndicatorsFollowStrategyCalculate");
        if (replayOrder) Switch("Nt8TickReplayOrder");
        var reads = new Reads();
        run.Host(reads);
        run.DriveLifecycle(reads, State.SetDefaults);
        reads.Calculate = calculate;
        reads.BarsRequiredToTrade = 0;
        run.AttachPrimaryBars(Series(BarsPeriodType.Minute, 5, 18 * 60, 17 * 60), TimeSpan.FromMinutes(5));
        run.DriveLifecycle(reads, State.Configure);
        run.LimitFormingBarToOnEachTick();
        foreach (var s in new[] { State.DataLoaded, State.Historical, State.Transition, State.Realtime })
            run.DriveLifecycle(reads, s);
        foreach (var (at, px) in ticks)
            run.PumpTick(new ShimTick { Ts = at, Price = px, Bid = px, Ask = px, Volume = 1 });
        return reads.Calls;
    }

    // [FIRST-BAR-FLAG] and [ON-PRICE-CHANGE]: which bar a strategy that runs on ticks takes for its session's first
    // one, and at which ticks it runs.
    private static void TickCalculationCases()
    {
        (DateTime, double)[] ticks =
        {
            (Ny(9, 16, 51), 100), (Ny(9, 16, 52), 100), (Ny(9, 16, 56), 101), (Ny(9, 16, 57), 102),
            (Ny(9, 18, 1), 102), (Ny(9, 18, 2), 102), (Ny(9, 18, 3), 103), (Ny(9, 18, 6), 103), (Ny(9, 18, 7), 104),
        };
        foreach (var order in new[] { false, true })
        {
            string w = order ? " (tick replay order)" : "";
            var each = Run(Calculate.OnEachTick, order, ticks);
            Check("each tick: one call per tick" + w, each.Count == ticks.Length);
            Check("each tick: the bar of 18:00 is the first of its session on every tick, the bars beside it on none" + w,
                  each.Where(c => c.Bar == 2).Select(c => c.Day).SequenceEqual(new[] { true, true, true })
                  && each.Where(c => c.Bar == 1 || c.Bar == 3).All(c => !c.Day));
            Check("each tick: one tick carries both flags in the session's first bar" + w,
                  each.Count(c => c.Tick && c.Day && c.Bar == 2) == 1);
            var price = Run(Calculate.OnPriceChange, order, ticks);
            Check("price change: no call at the price of the tick before, one at each bar's first tick" + w,
                  price.Select(c => (c.Bar, c.Px)).SequenceEqual(
                      new[] { (0, 100.0), (1, 101.0), (1, 102.0), (2, 102.0), (2, 103.0), (3, 103.0), (3, 104.0) }));
            Check("price change: the bar of 18:00 is the first of its session, the bars beside it are not" + w,
                  price.Where(c => c.Bar == 2).All(c => c.Day) && price.Where(c => c.Bar == 1 || c.Bar == 3).All(c => !c.Day));
        }
        Check("the first bar of the series is the first one of a session",
              Run(Calculate.OnEachTick, true, ticks).Where(c => c.Bar == 0).All(c => c.Day));
        var close = Run(Calculate.OnBarClose, false, ticks);
        Check("bar close: three closed bars, the one of 18:00 is the first of its session",
              close.Select(c => (c.Bar, c.Day)).SequenceEqual(new[] { (0, true), (1, false), (2, true) }));
    }

    // [ORDER-FLOW-VWAP] Notes each closed bar with the two VWAPs of the strategy: on the series' own hours and on named ones.
    private sealed class Vwaps : Strategy
    {
        internal readonly List<(DateTime Utc, double Typical, double Volume, double[] Own, double Named, double Absolute)> Bars5 = new();
        private NinjaTrader.NinjaScript.Indicators.OrderFlowVWAP _own, _named;
        protected override void OnStateChange()
        {
            if (State != State.DataLoaded) return;
            _own = OrderFlowVWAP(NinjaTrader.NinjaScript.Indicators.VWAPResolution.Standard, Bars.TradingHours,
                                 NinjaTrader.NinjaScript.Indicators.VWAPStandardDeviations.Two, 1, 2, 0);
            _named = OrderFlowVWAP(Close, NinjaTrader.NinjaScript.Indicators.VWAPResolution.Standard, TradingHours.Get("US Equities RTH"),
                                   NinjaTrader.NinjaScript.Indicators.VWAPStandardDeviations.None, 1, 2, 3);
        }
        protected override void OnBarUpdate()
        {
            ISeries<double> close = Close;
            Bars5.Add((Time[0], (High[0] + Low[0] + Close[0]) / 3, Volume[0],
                       new[] { _own.VWAP[0], _own.StdDev1Upper[0], _own.StdDev1Lower[0], _own.StdDev2Upper[0], _own.StdDev2Lower[0] },
                       _named.VWAP[0], close.GetValueAt(CurrentBar)));
        }
    }

    // [ORDER-FLOW] Notes the deltas of each closed bar, and at the end the volumes by price of its volumetric series.
    private sealed class Flow : Strategy
    {
        internal readonly List<(double[] Session, double[] Bar, double UpDown, double Big)> Seen = new();
        internal readonly bool Second;
        internal VolumetricBarsType Volumetric;
        private NinjaTrader.NinjaScript.Indicators.OrderFlowCumulativeDelta _session, _bar, _ticks, _big;
        internal Flow(bool second) { Second = second; }
        protected override void OnStateChange()
        {
            if (State == State.Configure && Second)
                AddVolumetric(null, BarsPeriodType.Minute, 5, VolumetricDeltaType.BidAsk, 2);
            if (State != State.DataLoaded) return;
            _session = OrderFlowCumulativeDelta(CumulativeDeltaType.BidAsk, CumulativeDeltaPeriod.Session, 0);
            _bar = OrderFlowCumulativeDelta(BarsArray[0], CumulativeDeltaType.BidAsk, CumulativeDeltaPeriod.Bar, 0);
            _ticks = OrderFlowCumulativeDelta(CumulativeDeltaType.UpDownTick, CumulativeDeltaPeriod.Bar, 0);
            _big = OrderFlowCumulativeDelta(CumulativeDeltaType.BidAsk, CumulativeDeltaPeriod.Bar, 5);
        }
        protected override void OnBarUpdate()
        {
            if (Second) Volumetric = BarsArray[1].BarsType as VolumetricBarsType;
            if (BarsInProgress != 0 || State == State.Historical && IsFirstTickOfBar && Calculate != Calculate.OnBarClose) return;
            _session.Update(BarsArray[0].Count - 1, 0);
            Seen.Add((new[] { _session.DeltaOpen[0], _session.DeltaHigh[0], _session.DeltaLow[0], _session.DeltaClose[0] },
                      new[] { _bar.DeltaOpen[0], _bar.DeltaHigh[0], _bar.DeltaLow[0], _bar.DeltaClose[0] }, _ticks.DeltaClose[0], _big.DeltaClose[0]));
        }
    }

    private static void OrderFlowCases()
    {
        // bid 100, ask 100.25: bars of five minutes; the last one stands in the next session
        var trades = new (DateTime At, double Px, int Lots)[]
        {
            (Ny(9, 10, 1), 100.25, 3), (Ny(9, 10, 2), 100.25, 4), (Ny(9, 10, 3), 100.00, 9), (Ny(9, 10, 4), 100.125, 50),
            (Ny(9, 10, 6), 100.00, 2), (Ny(9, 10, 7), 100.50, 6), (Ny(9, 10, 8), 99.50, 1),
            (Ny(9, 18, 1), 100.25, 5), (Ny(9, 18, 6), 100.25, 1),
        };
        foreach (var second in new[] { false, true })
        {
            var run = new ShimRuntime { SessionEndTimeZone = NewYork, SessionEndMinuteOfDay = 17 * 60, WriteLine = _ => { } };
            var bot = new Flow(second);
            run.Host(bot);
            run.DriveLifecycle(bot, State.SetDefaults);
            bot.BarsRequiredToTrade = 0;
            var bars = Series(BarsPeriodType.Minute, 5, 18 * 60, 17 * 60);
            bars.Instrument = new NinjaTrader.Cbi.Instrument { MasterInstrument = new NinjaTrader.Cbi.MasterInstrument { TickSize = 0.25 } };
            run.AttachPrimaryBars(bars, TimeSpan.FromMinutes(5));
            foreach (var s in new[] { State.Configure, State.DataLoaded, State.Historical, State.Transition, State.Realtime })
                run.DriveLifecycle(bot, s);
            foreach (var (at, px, lots) in trades)
                run.PumpTick(new ShimTick { Ts = at, Price = px, Bid = 100, Ask = 100.25, Volume = lots });
            var with = second ? " beside a volumetric series" : "";
            bool Same(double[] a, params double[] b) => a.SequenceEqual(b);
            Check("cumulative delta: three closed bars" + with, bot.Seen.Count == 3);
            if (bot.Seen.Count != 3) return;
            Check("cumulative delta of the bar: bought at the ask, sold at the bid, neither between" + with,
                  Same(bot.Seen[0].Bar, 0, 7, -2, -2) && Same(bot.Seen[1].Bar, 0, 4, -2, 3) && Same(bot.Seen[2].Bar, 0, 5, 0, 5));
            Check("cumulative delta of the session: goes on over the bars, new at 18:00" + with,
                  Same(bot.Seen[0].Session, 0, 7, -2, -2) && Same(bot.Seen[1].Session, -2, 2, -4, 1) && Same(bot.Seen[2].Session, 0, 5, 0, 5));
            Check("cumulative delta by up and down ticks: a trade at the price before goes with it" + with,
                  bot.Seen[0].UpDown == -9 + 50 && bot.Seen[1].UpDown == -2 + 6 - 1 && bot.Seen[2].UpDown == 5);
            Check("cumulative delta: smaller trades than the size filter do not count" + with, bot.Seen[0].Big == -9 && bot.Seen[1].Big == 6);
            if (!second) continue;
            Check("volumetric series: its bars type and period", bot.Volumetric != null && bot.BarsArray[1].BarsPeriod.BarsPeriodType == BarsPeriodType.Volumetric
                  && bot.BarsArray[1].BarsPeriod.BaseBarsPeriodValue == 5 && bot.BarsArray[1].Count == 3);
            var v = bot.Volumetric.Volumes;
            Check("volumetric bar: volumes by price, two ticks to a level", v[0].GetAskVolumeForPrice(100.25) == 7 && v[0].GetAskVolumeForPrice(100) == 7
                  && v[0].GetBidVolumeForPrice(100) == 9 && v[0].GetBidVolumeForPrice(99.5) == 0 && v[0].GetDeltaForPrice(100.25) == -2 && v[0].TotalVolume == 16
                  && v[1].GetAskVolumeForPrice(100.5) == 6 && v[1].GetBidVolumeForPrice(99.5) == 1 && v[1].GetTotalVolumeForPrice(100) == 2);
            Check("volumetric bar: delta, its extremes and the session's sum", v[0].BarDelta == -2 && v[0].MaxSeenDelta == 7 && v[0].MinSeenDelta == -2
                  && v[1].BarDelta == 3 && v[1].CumulativeDelta == 1 && v[2].CumulativeDelta == 5 && v[0].GetDeltaPercent() == -12.5);
            long most = v[1].GetMaximumVolume(null, out double at1), sold = v[1].GetMaximumVolume(false, out double at2);
            Check("volumetric bar: the level of the largest volume", most == 6 && at1 == 100.5 && sold == 2 && at2 == 100
                  && v[1].GetMaximumPositiveDelta() == 6 && v[1].GetMaximumNegativeDelta() == -2 && v[1].High == 100.5 && v[1].Low == 99.5);
        }
        var grid = new NinjaTrader.Cbi.MasterInstrument { TickSize = 0.1 };
        Check("the tick at or below a price", grid.RoundDownToTickSize(100.19) == 100.1 && grid.RoundDownToTickSize(0.3) == 0.3 && grid.RoundDownToTickSize(100.1 + 0.2) == 100.3);
        Check("a week from Monday to Sunday", new DateTime(2026, 12, 23, 9, 30, 0).StartOfWeek(DayOfWeek.Monday) == new DateTime(2026, 12, 21)
              && new DateTime(2026, 12, 23, 9, 30, 0).EndOfWeek(DayOfWeek.Sunday) == new DateTime(2026, 12, 27)
              && new DateTime(2026, 12, 27).StartOfWeek(DayOfWeek.Monday) == new DateTime(2026, 12, 21));
    }

    private static void MoreSurfaceCases()
    {
        // two sessions, 18:00 to 17:00 New York, with bars before, in and after the regular hours of the stock market
        var ticks = new List<(DateTime At, double Px)>();
        double px = 100;
        foreach (var day in new[] { 8, 9 })
            foreach (var (hour, minute) in new[] { (18, 1), (18, 3), (18, 7), (21, 12), (33, 28), (33, 31), (33, 36), (35, 2), (39, 58), (40, 6), (40, 40) })
                ticks.Add((Ny(day, 0, 0).AddHours(hour).AddMinutes(minute), px += (hour + minute) % 5 - 1.6));
        ticks.Add((Ny(10, 18, 30), px));
        var run = new ShimRuntime { SessionEndTimeZone = NewYork, SessionEndMinuteOfDay = 17 * 60, WriteLine = _ => { } };
        var bot = new Vwaps();
        run.Host(bot);
        run.DriveLifecycle(bot, State.SetDefaults);
        bot.BarsRequiredToTrade = 0;
        run.AttachPrimaryBars(Series(BarsPeriodType.Minute, 5, 18 * 60, 17 * 60), TimeSpan.FromMinutes(5));
        foreach (var s in new[] { State.Configure, State.DataLoaded, State.Historical, State.Transition, State.Realtime })
            run.DriveLifecycle(bot, s);
        foreach (var (at, p) in ticks)
            run.PumpTick(new ShimTick { Ts = at, Price = p, Bid = p, Ask = p, Volume = 1 + (int)(p % 3) });
        // the same sums by hand: a session is the New York date six hours on, the regular one 09:30 to 16:00
        bool own = bot.Bars5.Count > 12, named = own, bands = own;
        double v = 0, pv = 0, ppv = 0, rv = 0, rpv = 0, last = double.NaN;
        DateTime session = default, regular = default;
        foreach (var b in bot.Bars5)
        {
            var local = TimeZoneInfo.ConvertTimeFromUtc(DateTime.SpecifyKind(b.Utc, DateTimeKind.Utc), NewYork);
            if (local.AddHours(6).AddTicks(-1).Date != session) (session, v, pv, ppv) = (local.AddHours(6).AddTicks(-1).Date, 0, 0, 0);
            (v, pv, ppv) = (v + b.Volume, pv + b.Volume * b.Typical, ppv + b.Volume * b.Typical * b.Typical);
            double mean = pv / v, sd = Math.Sqrt(Math.Max(0, ppv / v - mean * mean));
            own &= Math.Abs(b.Own[0] - mean) < 1e-9;
            bands &= new[] { mean + sd, mean - sd, mean + 2 * sd, mean - 2 * sd }.Zip(b.Own.Skip(1), (a, c) => Math.Abs(a - c) < 1e-6).All(ok => ok);
            if (local.TimeOfDay > new TimeSpan(9, 30, 0) && local.TimeOfDay <= new TimeSpan(16, 0, 0))
            {
                if (local.Date != regular) (regular, rv, rpv) = (local.Date, 0, 0);
                (rv, rpv) = (rv + b.Volume, rpv + b.Volume * b.Typical);
                last = rpv / rv;
                named &= Math.Abs(b.Named - last) < 1e-9;
            }
            else if (!double.IsNaN(last))
                named &= Math.Abs(b.Named - last) < 1e-9;
        }
        Check($"session VWAP: every one of {bot.Bars5.Count} bars as computed by hand, new at 18:00", own);
        Check("session VWAP: the bands are the volume-weighted deviations", bands);
        Check("session VWAP on US Equities RTH: only its bars count, the others repeat the last value", named);
        Check("a series at an absolute bar index", bot.Bars5.Count > 0 && bot.Bars5.Select((b, i) => b.Absolute == bot.Close.GetValueAt(i)).All(ok => ok));

        var sessions = new SessionIterator { Bars = Series(BarsPeriodType.Minute, 1, 18 * 60, 17 * 60) };
        Check("in session: a time in the pause is not, the first moment of the session is",
              !sessions.IsInSession(Ny(9, 17, 30), false, true) && sessions.IsInSession(Ny(9, 18, 0), false, true)
              && !sessions.IsInSession(Ny(9, 17, 0), false, true));
        Check("in session: the stamp of the last bar is, the stamp of the session's begin is not",
              sessions.IsInSession(Ny(9, 17, 0), true, true) && !sessions.IsInSession(Ny(9, 18, 0), true, true)
              && sessions.IsInSession(Ny(9, 18, 1), true, true));
        bool refused = false;
        try { TradingHours.Get("No such hours"); } catch (NotSupportedException) { refused = true; }
        Check("named hours: an unknown template stops", refused);

        var master = new NinjaTrader.Cbi.MasterInstrument { TickSize = 0.25 };
        Check("FormatPrice rounds to the tick size unless told otherwise",
              master.FormatPrice(100.13) == "100.25" && master.FormatPrice(100.13, false) == "100.13");
        Check("names of the order types", new NinjaTrader.Cbi.Order { OrderType = NinjaTrader.Cbi.OrderType.StopMarket }.OrderTypeString == "Stop Market"
              && new NinjaTrader.Cbi.Order { OrderType = NinjaTrader.Cbi.OrderType.StopLimit }.OrderTypeString == "Stop Limit"
              && new NinjaTrader.Cbi.Order { OrderType = NinjaTrader.Cbi.OrderType.Market }.OrderTypeString == "Market");
        Check("plot styles carry the platform's numbers", (int)PlotStyle.Bar == 0 && (int)PlotStyle.Line == 6 && (int)PlotStyle.PriceBox == 12);
        Check("without a market replay the data connection is not connected",
              new NinjaTrader.Cbi.Instrument().GetMarketDataConnection().PriceStatus == NinjaTrader.Cbi.ConnectionStatus.Disconnected);
        var json = new System.Web.Script.Serialization.JavaScriptSerializer();
        var back = (Dictionary<string, object>)json.DeserializeObject(json.Serialize(new { side = "long", lots = 2, levels = new[] { 1.5, 2 } }));
        Check("the .NET Framework's JSON class writes and reads",
              (string)back["side"] == "long" && (int)back["lots"] == 2 && ((object[])back["levels"]).Length == 2);
    }

    private static int Main()
    {
        var t0 = new DateTime(2013, 10, 7, 14, 0, 30, DateTimeKind.Utc);   // minute 0
        var t1 = new DateTime(2013, 10, 7, 14, 1, 15, DateTimeKind.Utc);   // minute 1 -> closes the minute-0 bar

        // --- Case 1: EmulateFormingBar = true (the time secondary carries the forming bar) ---
        {
            var bars = new Bars();
            var bs = new BarStream(bars, TimeSpan.FromMinutes(1)) { EmulateFormingBar = true };
            bs.OnTick(t0, 100, 100, 100, 1, () => { });       // open the minute-0 bar (+ its forming slot)

            int count = -1, closed = -1;
            double closedBarClose = double.NaN, newestSlotClose = double.NaN;
            bs.OnTick(t1, 101, 101, 101, 1, () =>
            {
                count = bs.Count;                              // includes the open forming slot
                closed = bs.ClosedCount;                       // excludes it
                closedBarClose  = bars.GetClose(closed - 1);   // the FIX reads this index -> the just-closed bar
                newestSlotClose = bars.GetClose(count - 1);    // the OLD code read this index -> the forming bar
            });

            // the minute-0 tick was 100, the minute-1 (forming) tick 101, so the closes identify the bars.
            Check("forming: ClosedCount == Count - 1 (a forming slot is open)", closed == count - 1);
            Check("forming: ClosedCount-1 is the just-closed bar (close 100)", closedBarClose == 100);
            Check("forming: Count-1 is the still-forming bar (close 101, the old/wrong index)", newestSlotClose == 101);
            Check("forming: the two indices differ", (closed - 1) != (count - 1));
        }

        // --- Case 2: EmulateFormingBar = false (no forming slot) ---
        {
            var bars = new Bars();
            var bs = new BarStream(bars, TimeSpan.FromMinutes(1)) { EmulateFormingBar = false };
            bs.OnTick(t0, 100, 100, 100, 1, () => { });

            int count = -1, closed = -1;
            double closedBarClose = double.NaN;
            bs.OnTick(t1, 101, 101, 101, 1, () =>
            {
                count = bs.Count;
                closed = bs.ClosedCount;
                closedBarClose = bars.GetClose(closed - 1);
            });

            Check("no-forming: ClosedCount == Count (no forming slot)", closed == count);
            Check("no-forming: the just-closed bar's close is 100", closedBarClose == 100);
        }

        SessionBarCases();
        TickCalculationCases();
        MoreSurfaceCases();
        OrderFlowCases();

        Console.WriteLine(_fail == 0 ? "SUMMARY: all forming-bar checks passed" : "SUMMARY: " + _fail + " check(s) FAILED");
        return _fail == 0 ? 0 : 1;
    }
}
