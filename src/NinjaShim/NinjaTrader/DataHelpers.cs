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

// Shim — additional NinjaTrader.Data helpers used by NT8 source code.
// SessionIterator, CommonTimeZones, and TradingHours.

using System;

namespace NinjaTrader.Data
{
   public partial class SessionIterator
   {
      public Bars Bars { get; set; }

      // [SESSION-SCRIPT-TIMES] The session window is kept in UTC; a script passes and reads times as it reads its
      // bar times (PC wall time, Kind Unspecified, when the series has local bar times; the platform works in the
      // zone of its general options, which the shim sets to that zone). Before, a script's bar time went in as if
      // it were UTC and the session end came back in UTC with Kind Utc: the stock Pivots indicator, which converts
      // the session end from the general options' zone to the exchange zone, threw on every new session.
      private DateTime _beginUtc, _endUtc;
      private bool ScriptTimes => Bars != null && Bars.LocalWallTimes && !Bars.UtcFeed;
      private DateTime FromScriptTime(DateTime time) => ScriptTimes ? Bars.StrategyTimeToUtc(time) : time;
      private DateTime ToScriptTime(DateTime utc)
         => ScriptTimes ? NinjaTrader.NinjaScript.LocalWallTimeSeries.ToLocalWall(utc) : utc;

      /// <summary>[SESSION-ITERATOR-FRESH] What a new iterator holds before its first GetNextSession, as measured on a
      /// market replay (SessionInstrumentProbe: `new SessionIterator(Bars)` in DataLoaded and on bar 0): begin and end
      /// both 1800-01-01 00:00:00, Kind Unspecified; `end.AddSeconds(-30)` is 1799-12-31 23:59:30 and throws nothing.
      /// Before, the shim held DateTime.MinValue, and a strategy that subtracts its exit seconds from the session end
      /// threw (2 corpus files).</summary>
      internal static readonly DateTime NoSession = new DateTime(1800, 1, 1, 0, 0, 0, DateTimeKind.Unspecified);

      public DateTime ActualSessionBegin
      {
         get => _endUtc == default ? NoSession : ToScriptTime(_beginUtc);
         set => _beginUtc = value == NoSession ? default : FromScriptTime(value);
      }
      public DateTime ActualSessionEnd
      {
         get => _endUtc == default ? NoSession : ToScriptTime(_endUtc);
         set => _endUtc = value == NoSession ? default : FromScriptTime(value);
      }
      public DateTime ActualTradingDayExchange { get; set; }

      public SessionIterator() { }
      public SessionIterator(Bars bars) { Bars = bars; GetNextSession(DateTime.MinValue, false); }

      // [NO-UTC-DEFAULT] was `Bars?.TradingHours ?? _fallback` with a static `new TradingHours()`
      // (zone UTC, minute 0) - a series without hours now stops at its first session boundary.
      private readonly TradingHours _hours;
      /// <summary>The sessions of other hours than the series' own, read with the series' bar times.</summary>
      internal SessionIterator(Bars bars, TradingHours hours) { Bars = bars; _hours = hours; }

      private TradingHours Th => _hours ?? Bars?.TradingHours ?? throw new InvalidOperationException(
         "[SHIM] SessionIterator: no Bars / Bars.TradingHours - the session boundary needs the exchange's local "
       + "zone and session end (ShimRuntime.NewSessionTradingHours). No fallback to UTC.");

      // The exchange's local zone of the series; the session end is LOCAL time, its UTC instant moves with
      // the zone's daylight-saving changes (BoundaryUtcFor converts per day).
      private TimeZoneInfo Zone => Th.SessionEndTimeZone ?? throw new InvalidOperationException(
         "[SHIM] SessionIterator: Bars.TradingHours has no SessionEndTimeZone (the exchange's local zone, e.g. "
       + "\"Eastern Standard Time\" for CME) - the series was not attached by ShimRuntime. No fallback to UTC.");

      /// <summary>true as soon as <paramref name="time"/> lies past the end of
      /// the currently held session. The caller acknowledges that with
      /// GetNextSession — exactly the order the NT8 bar types run.</summary>
      public bool IsNewSession(DateTime time, bool includesEndTime)
         => _endUtc == default || (includesEndTime && Bars?.TradingHours?.SessionBeginMinuteOfDay != null
            ? FromScriptTime(time) > _endUtc       // [SESSION-BARS] a bar stamped at the end closes the session
            : FromScriptTime(time) >= _endUtc);

      /// <summary>[IN-SESSION] Does the time lie in a session of the series' trading hours? With
      /// <paramref name="includesEndTimeStamp"/> it is the stamp of a finished bar: the session's end counts, its begin
      /// does not. Hours that only know the session's end run without a pause. The held window stays as it is.</summary>
      public bool IsInSession(DateTime timeLocal, bool includesEndTimeStamp, bool isIntraDay)
      {
         if (!isIntraDay) throw new NotSupportedException(
            "[SHIM] SessionIterator.IsInSession for daily bars is not modelled. No fallback.");
         if (!Th.SessionBeginMinuteOfDay.HasValue) return true;
         var utc = FromScriptTime(timeLocal);
         var (begin, end) = SessionOfUtc(includesEndTimeStamp ? utc.AddTicks(-1) : utc);
         return includesEndTimeStamp ? utc > begin && utc <= end : utc >= begin && utc < end;
      }

      /// <summary>Sets the window to the session that contains <paramref name="time"/>:
      /// [last boundary <= time, next boundary > time). Returns bool as the platform's method does (its signature,
      /// read by reflection): true when a session was set, false for DateTime.MinValue (no session before the first
      /// data point). Not measured: when the platform answers false.</summary>
      public bool GetNextSession(DateTime time, bool includesEndTime)
      {
         if (time == DateTime.MinValue)
         {
            // Before the first data point there is no session — the first tick
            // then triggers exactly one change via IsNewSession(ActualSessionEnd
            // == default), as with NT8's first bar of a run.
            _beginUtc = _endUtc = default;
            return false;
         }
         var utc = FromScriptTime(time);
         if (Th.SessionBeginMinuteOfDay.HasValue)   // [SESSION-BARS]
         {
            // the time stamp of a bar that closes the session belongs to that session when the caller says that the
            // time includes it, as the platform's own minute bars ask with a finished bar
            (_beginUtc, _endUtc) = SessionOfUtc(includesEndTime ? utc.AddTicks(-1) : utc);
            ActualTradingDayExchange = TradingDateOfEnd(_endUtc);
            return true;
         }
         _endUtc   = NextBoundaryUtc(utc);
         _beginUtc = PrevBoundaryUtc(utc);
         ActualTradingDayExchange = _endUtc.Date;
         return true;
      }

      public void CalculateTradingDay(DateTime time, bool includesEndTime)
      {
         ActualTradingDayExchange = NextBoundaryUtc(FromScriptTime(time)).Date;
      }

      /// <summary>NT8: the trading day of the session that contains <paramref name="time"/> - the exchange-local
      /// date of that session's end. <paramref name="time"/> is a bar time as the strategy reads it: PC wall time
      /// when the series has local bar times (<see cref="Bars.LocalWallTimes"/>), else UTC.</summary>
      public DateTime GetTradingDay(DateTime time)
      {
         var end = NextBoundaryUtc(FromScriptTime(time));
         return TimeZoneInfo.ConvertTimeFromUtc(DateTime.SpecifyKind(end, DateTimeKind.Utc), Zone).Date;
      }

      /// <summary>The UTC end of the session a bar belongs to. A bar is stamped with its close time, so a bar
      /// stamped exactly at a boundary is the last bar of the session that ends there.</summary>
      internal DateTime SessionEndOfBarUtc(DateTime barTimeUtc) => NextBoundaryUtc(barTimeUtc.AddTicks(-1));

      /// <summary>The end of the session a time belongs to, also of hours that name no begin.</summary>
      internal DateTime SessionEndUtc(DateTime timeUtc) => NextBoundaryUtc(timeUtc);

      /// <summary>[SESSION-BARS] Begin and end (UTC) of the session a tick belongs to; a tick between two sessions
      /// belongs to the next one. Needs the trading hours' session begin.</summary>
      internal (DateTime begin, DateTime end) SessionOfUtc(DateTime timeUtc)
      {
         var th = Th;
         int first = th.SessionBeginMinuteOfDay ?? throw new InvalidOperationException(
            "[SHIM] SessionIterator: the trading hours have no session begin [SESSION-BARS].");
         var end = NextBoundaryUtc(timeUtc);
         // a session that begins at or after the minute it ends at (18:00 to 17:00) began the day before
         var day = TradingDateOfEnd(end).AddDays(first < th.SessionEndMinuteOfDay ? 0 : -1);
         return (LocalMinuteToUtc(day, first), end);
      }

      private DateTime TradingDateOfEnd(DateTime endUtc)
         => TimeZoneInfo.ConvertTimeFromUtc(DateTime.SpecifyKind(endUtc, DateTimeKind.Utc), Zone).Date;

      // ---- Boundary calculation ----------------------------------------------
      // The session boundary is a point in time LOCAL to the exchange zone (e.g.
      // 17:00 New York). Convert UTC -> local -> form the boundary -> back to UTC,
      // so that the switch to daylight saving time carries the boundary along
      // instead of shifting it.
      private DateTime BoundaryUtcFor(DateTime localDate) => LocalMinuteToUtc(localDate, Th.SessionEndMinuteOfDay);

      private DateTime LocalMinuteToUtc(DateTime localDate, int minuteOfDay)
      {
         var tz = Zone;
         var local = localDate.Date.AddMinutes(minuteOfDay);
         // During the changeover gap the local time does not exist; then take
         // the next valid minute instead of throwing (the day still has a
         // boundary).
         while (tz.IsInvalidTime(local)) local = local.AddMinutes(1);
         return TimeZoneInfo.ConvertTimeToUtc(DateTime.SpecifyKind(local, DateTimeKind.Unspecified), tz);
      }

      private DateTime NextBoundaryUtc(DateTime timeUtc)
      {
         var tz = Zone;
         var local = TimeZoneInfo.ConvertTimeFromUtc(DateTime.SpecifyKind(timeUtc, DateTimeKind.Utc), tz);
         var b = BoundaryUtcFor(local);
         return b > timeUtc ? b : BoundaryUtcFor(local.AddDays(1));
      }

      private DateTime PrevBoundaryUtc(DateTime timeUtc)
      {
         var tz = Zone;
         var local = TimeZoneInfo.ConvertTimeFromUtc(DateTime.SpecifyKind(timeUtc, DateTimeKind.Utc), tz);
         var b = BoundaryUtcFor(local);
         return b <= timeUtc ? b : BoundaryUtcFor(local.AddDays(-1));
      }
   }

   public partial class TradingHours
   {
      public string Name { get; set; } = "Default";
      private static TradingHours Named(string name, string zone, int begin, int end) => new TradingHours
      {
         Name = name, SessionEndTimeZone = TimeZoneInfo.FindSystemTimeZoneById(zone),
         SessionBeginMinuteOfDay = begin / 100 * 60 + begin % 100, SessionEndMinuteOfDay = end / 100 * 60 + end % 100,
      };

      // the daily session of the platform's templates of these names (their zone, begin and end; no holidays)
      private static readonly TradingHours[] Templates =
      {
         Named("Default 24 x 7", "Eastern Standard Time", 0, 0), Named("Default 24 x 5", "Eastern Standard Time", 0, 0),
         Named("CME US Index Futures ETH", "Central Standard Time", 1700, 1600), Named("CME US Index Futures RTH", "Central Standard Time", 830, 1600),
         Named("CBOE US Index Futures RTH", "Central Standard Time", 830, 1515), Named("CME FX Futures ETH", "Central Standard Time", 1700, 1600),
         Named("Nymex Metals - Energy ETH", "Eastern Standard Time", 1800, 1700), Named("US Equities ETH", "Eastern Standard Time", 800, 2000),
         Named("US Equities RTH", "Eastern Standard Time", 930, 1600),
      };

      /// <summary>[NAMED-HOURS] The hours of a template by name (the platform's static method).</summary>
      public static TradingHours Get(string name) => System.Linq.Enumerable.FirstOrDefault(Templates, t => t.Name == name)
         ?? throw new NotSupportedException($"[SHIM] TradingHours.Get(\"{name}\"): this template is not in the shim. No fallback.");
      public static TradingHours String2TradingHours(string name) => Get(name);

      /// <summary>The platform's mark for "the hours of the data series", passed to indicators.</summary>
      public static TradingHours UseDataSeriesSettingsInstance { get; } = new TradingHours { Name = "<Use data series settings>" };
      // [NO-UTC-DEFAULT] No default zone any more (it was UTC): every series ShimRuntime attaches gets it
      // (NewSessionTradingHours); one without it stops at its first session boundary (SessionIterator.Zone).
      public TimeZoneInfo SessionEndTimeZone   { get; set; }
      /// <summary>NT8: the zone of the trading hours - here the exchange zone the session end is given in.</summary>
      public TimeZoneInfo TimeZoneInfo => SessionEndTimeZone;
      public string TimeZone => SessionEndTimeZone?.Id ?? "";
      public int          SessionEndMinuteOfDay { get; set; }
      /// <summary>[SESSION-BARS] The minute of day (exchange time) the session begins at, set with the switch only:
      /// the bars of a time series then run from it and ActualSessionBegin is it. Null: ActualSessionBegin is the end
      /// of the session before.</summary>
      public int?         SessionBeginMinuteOfDay { get; set; }
   }

   // [NO-UTC-DEFAULT] The three named zones were all TimeZoneInfo.Utc and an unknown name fell back to UTC.
   // Now the real Windows zones (with their daylight-saving rules), and an unknown name stops.
   public static class CommonTimeZones
   {
      public static TimeZoneInfo EasternStandardTime { get; } = TimeZoneInfo.FindSystemTimeZoneById("Eastern Standard Time");
      public static TimeZoneInfo CentralStandardTime { get; } = TimeZoneInfo.FindSystemTimeZoneById("Central Standard Time");
      public static TimeZoneInfo CentralEuropeanStandardTime { get; } = TimeZoneInfo.FindSystemTimeZoneById("Central European Standard Time");
      public static TimeZoneInfo UtcTime { get; } = TimeZoneInfo.Utc;

      public static TimeZoneInfo GetTimeZoneInfo(string name)
      {
         try { return TimeZoneInfo.FindSystemTimeZoneById(name); }
         catch (Exception ex)
         {
            throw new InvalidOperationException(
               $"[SHIM] CommonTimeZones.GetTimeZoneInfo: '{name}' is no Windows time-zone id. No fallback to UTC.", ex);
         }
      }
   }
}
