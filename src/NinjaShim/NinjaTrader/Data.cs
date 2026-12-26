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

// Shim — NinjaTrader.Data namespace.
// Bars (OHLCV time-series for one subscribed instrument/period), BarsPeriod,
// MarketDataEventArgs, MarketDepthEventArgs.
//
// Bars is the per-(instrument, period) container. NinjaScriptBase.BarsArray
// is a Bars[] indexed by AddDataSeries-order (BarsArray[0] = primary instrument).

using System;
using NinjaTrader.NinjaScript;
using NinjaTrader.NinjaScript.Indicators;
using ConnectOptions = NinjaTrader.Cbi.ConnectOptions;
using ConnectionStatus = NinjaTrader.Cbi.ConnectionStatus;

namespace NinjaTrader.Data
{
   public enum BarsPeriodType
   {
      Tick, Volume, Range, Second, Minute, Hour, Day, Week, Month, Year,
      HeikenAshi, Renko, LineBreak, PointAndFigure, Kagi, Custom,
      PriceOnVolume, Volumetric,
   }

   // The platform has the names Ask, Bid, Last, DailyHigh, DailyLow, DailyVolume, LastClose, Opening, OpenInterest,
   // Settlement, Unknown (reflection, values 0..10). The shim keeps Last first (the default of every series it builds)
   // and adds the four it lacked at the end, so their numbers are not the platform's.
   public enum MarketDataType { Last, Bid, Ask, DailyHigh, DailyLow, DailyVolume, Unknown, LastClose, Opening, OpenInterest,
                                Settlement }

   public partial class BarsPeriod
   {
      public BarsPeriodType BarsPeriodType { get; set; }
      public string BarsPeriodTypeName { get; set; }
      public int Value { get; set; }
      public int Value2 { get; set; }
      public string MarketDataTypeName { get; set; }
      public int BaseBarsPeriodValue { get; set; }
      public BarsPeriodType BaseBarsPeriodType { get; set; } = BarsPeriodType.Minute;
      public MarketDataType MarketDataType { get; set; } = MarketDataType.Last;
   }

   public partial class Bars : NinjaTrader.NinjaScript.ISeries<double>
   {
      double NinjaTrader.NinjaScript.ISeries<double>.this[int barsAgo] => Close[barsAgo];
      bool NinjaTrader.NinjaScript.ISeries<double>.IsValidDataPoint(int barsAgo)
         => Close.IsValidDataPoint(barsAgo);

      public NinjaTrader.Cbi.Instrument Instrument { get; set; }
      public BarsPeriod BarsPeriod { get; set; }
      /// <summary>true when the strategy reads this series' bar times as PC wall time (NinjaScriptAlgorithm
      /// local-bar-times), false = UTC. The Time series itself is stored in UTC either way.</summary>
      public bool LocalWallTimes { get; set; }
      /// <summary>[SESSION-SCRIPT-TIMES] true for the shadow series a hosted bars type builds on: it is fed the
      /// tick times in UTC, so its SessionIterator works in UTC whatever <see cref="LocalWallTimes"/> says.</summary>
      internal bool UtcFeed { get; set; }
      public int Count { get; internal set; }
      public int CurrentBar => Count - 1;

      public string ToChartString() => (Instrument?.FullName ?? "") + " (" + BarsPeriod + ")";

      // OHLCV + Time series. The runtime appends to these on each closed bar.
      public Series<double> Open   { get; } = new Series<double>();
      public Series<double> High   { get; } = new Series<double>();
      public Series<double> Low    { get; } = new Series<double>();
      public Series<double> Close  { get; } = new Series<double>();
      public VolumeSeries Volume { get; } = new VolumeSeries();
      public Series<DateTime> Time { get; } = new Series<DateTime>();

      internal bool FormingSlotMirrored;
      internal void SetSeriesAnchors(int absIndex)
      {
         Open.SetAnchor(absIndex); High.SetAnchor(absIndex);
         Low.SetAnchor(absIndex);  Close.SetAnchor(absIndex);
         Volume.SetAnchor(absIndex); Time.SetAnchor(absIndex);
      }
      internal void ClearSeriesAnchors()
      {
         Open.ClearAnchor(); High.ClearAnchor(); Low.ClearAnchor();
         Close.ClearAnchor(); Volume.ClearAnchor(); Time.ClearAnchor();
      }

      public double GetOpen(int barIndex)   => Open.GetValueAt(barIndex);
      public double GetHigh(int barIndex)   => High.GetValueAt(barIndex);
      public double GetLow(int barIndex)    => Low.GetValueAt(barIndex);
      public double GetClose(int barIndex)  => Close.GetValueAt(barIndex);
      public long   GetVolume(int barIndex) => (long)Volume.GetValueAt(barIndex);
      /// <summary>[BARS-GETTIME-SCRIPT-TIME] The bar time as the strategy reads it in Time (PC wall time, Kind
      /// Unspecified, when the series has local bar times), the zone GetBar takes. Measured on a market replay
      /// (GetTimeProbe): GetTime(CurrentBar) equals Time[0], GetTime(CurrentBar - 1) Time[1], GetTime(0) Time[CurrentBar],
      /// all Kind Unspecified, and GetBar(Time[0]) is CurrentBar, on bars 0-3, 100 and three session starts. Before,
      /// the shim gave the stored UTC time with Kind Utc, and a strategy converting it from the general options' zone
      /// threw (1 corpus file, `TimeZoneInfo.ConvertTime(Bars.GetTime(i), GeneralOptions.TimeZoneInfo, zone)`).</summary>
      public DateTime GetTime(int barIndex)
      {
         var utc = Time.GetValueAt(barIndex);
         return LocalWallTimes && !UtcFeed ? LocalWallTimeSeries.ToLocalWall(utc) : utc;
      }

      /// <summary>[BAR-OPEN-QUOTE] The ask / bid of the bar's opening tick (absolute bar index). Measured on a replay
      /// of the platform (644 one-minute bars): in every bar one of the two equals the bar's open and the other lies
      /// 2 or 3 ticks away. A bar without a quote (a bars type built from other bars) gives its open.</summary>
      public double GetAsk(int barIndex) => OpenAsks[barIndex];
      public double GetBid(int barIndex) => OpenBids[barIndex];
      internal readonly System.Collections.Generic.List<double> OpenAsks = new System.Collections.Generic.List<double>();
      internal readonly System.Collections.Generic.List<double> OpenBids = new System.Collections.Generic.List<double>();

      /// <summary>A bar time as the strategy reads it (PC wall time when <see cref="LocalWallTimes"/>) in UTC, the
      /// zone the Time series is stored in.</summary>
      internal DateTime StrategyTimeToUtc(DateTime time) =>
         LocalWallTimes && time != default
            ? TimeZoneInfo.ConvertTimeToUtc(DateTime.SpecifyKind(time, DateTimeKind.Unspecified), TimeZoneInfo.Local)
            : time;

      /// <summary>NT8: the absolute index of the first bar whose time stamp is at or after <paramref name="time"/>
      /// (a time as the strategy reads it); the last bar when every bar is earlier, -1 without bars.</summary>
      public int GetBar(DateTime time)
      {
         var utc = StrategyTimeToUtc(time);
         int lo = 0, hi = Time.Count - 1;
         if (hi < 0) return -1;
         if (Time.GetValueAt(hi) < utc) return hi;
         while (lo < hi)
         {
            var mid = (lo + hi) / 2;
            if (Time.GetValueAt(mid) < utc) lo = mid + 1; else hi = mid;
         }
         return lo;
      }

      /// <summary>NT8: how far the real-time bar has progressed; historical processing has no forming bar.</summary>
      public double PercentComplete => 0;

      public double   LastPrice   { get; set; }
      public DateTime LastBarTime { get; set; }
      public int      TickCount   { get; set; }
      // Trading hours of the series — source of the session boundaries for SessionIterator.
      // [NO-UTC-DEFAULT] The default object has NO zone (it had UTC, minute 0): ShimRuntime sets the real
      // hours on every series it attaches (NewSessionTradingHours); a series nobody attached stops at its
      // first session boundary instead of cutting at 00:00 UTC.
      public TradingHours TradingHours { get; set; } = new TradingHours();
      // Called BEFORE every RemoveLastBar with the absolute index of the bar to be
      // removed. The shim hooks in here to abort loudly if a bar type wants to
      // retract a bar that has already been mirrored as finished.
      public Action<int> OnBeforeRemoveLastBar { get; set; }

      public bool IsResetOnNewTradingDay { get; set; }
      public bool IsFirstBarOfSession { get; set; }

      // ---- Session position of a bar (NinjaTrader.Core.xml, Bars) --------------------------------------------
      // A bar belongs to the session whose end (TradingHours: exchange zone + session end) is the first boundary
      // at or after its close stamp (SessionIterator.SessionEndOfBarUtc).
      private SessionIterator _barSessions;
      private int _sinceIdx = -1, _sinceCount;
      private DateTime _sinceEnd;

      private DateTime SessionEndOfBar(int barIndex)
      {
         _barSessions ??= new SessionIterator { Bars = this };
         return _barSessions.SessionEndOfBarUtc(Time.GetValueAt(barIndex));
      }

      /// <summary>NT8: whether the bar at absolute index <paramref name="barIndex"/> is the first bar of a trading
      /// session; the first bar of the series is.</summary>
      public bool IsFirstBarOfSessionByIndex(int barIndex)
         => barIndex <= 0 || (barIndex < Time.Count && SessionEndOfBar(barIndex) != SessionEndOfBar(barIndex - 1));

      /// <summary>NT8: whether the bar being processed is the last bar of its trading session. Without the next bar
      /// at hand: true when the bar's close stamp reaches the session end - a time-based bar that closes the
      /// session; a bar type that does not close at the session end (ticks, ranges) is not flagged.</summary>
      public bool IsLastBarOfSession
      {
         get
         {
            if (Time.Count == 0) return false;
            var i = Time.HeadIndex;
            return Time.GetValueAt(i) == SessionEndOfBar(i);
         }
      }

      /// <summary>NT8: the bars elapsed since the start of the trading day up to the bar being processed (0 on the
      /// first bar of a trading day).</summary>
      public int BarsSinceNewTradingDay
      {
         get
         {
            if (Time.Count == 0) return 0;
            var i = Time.HeadIndex;
            if (i == _sinceIdx) return _sinceCount;
            var end = SessionEndOfBar(i);
            if (i == _sinceIdx + 1 && end == _sinceEnd)
               _sinceCount++;
            else
            {
               _sinceCount = 0;
               for (var k = i - 1; k >= 0 && SessionEndOfBar(k) == end; k--) _sinceCount++;
            }
            _sinceIdx = i;
            _sinceEnd = end;
            return _sinceCount;
         }
      }
      public bool IsTickReplay { get; set; }

      public DateTime FromDate { get; set; }
      public DateTime ToDate   { get; set; }
      public string SessionIterator_ToString() => "";

      public BarsType BarsType { get; set; } = new BarsType();

      /// <summary>The platform's Bars.BarsSeries: the request behind the series, read from this Bars object.</summary>
      public BarsSeries BarsSeries => new BarsSeries(this);
   }

   /// <summary>The platform's BarsSeries (reflection on its metadata): bars type, period, trading hours and date
   /// range of a series; every value is the one of the Bars object it belongs to.</summary>
   public class BarsSeries
   {
      private readonly Bars _bars;
      internal BarsSeries(Bars bars) { _bars = bars; }
      public BarsType BarsType => _bars.BarsType;
      public BarsPeriod BarsPeriod => _bars.BarsPeriod;
      public TradingHours TradingHours => _bars.TradingHours;
      public DateTime FromDate => _bars.FromDate;
      public DateTime ToDate => _bars.ToDate;
   }

   /// <summary>NT8: which price of a bar a tool reads (the values NinjaTrader's own @VolumeZones.cs and
   /// @RegressionChannel.cs switch over).</summary>
   public enum PriceType { Close, High, Low, Median, Open, Typical, Weighted }

   public class BarsType
   {
      public string Name { get; set; } = "Shim";
      public BarsPeriod BarsPeriod { get; set; } = new BarsPeriod();
      // bars shorter than a day (NT8: Day, Week, Month and Year bars are not intraday)
      public bool IsIntraday =>
         BarsPeriod == null || (BarsPeriod.BarsPeriodType != BarsPeriodType.Day && BarsPeriod.BarsPeriodType != BarsPeriodType.Week &&
                                BarsPeriod.BarsPeriodType != BarsPeriodType.Month && BarsPeriod.BarsPeriodType != BarsPeriodType.Year);
      public void SetState(NinjaTrader.NinjaScript.State state) { }
      public bool IsRemoveLastBarSupported { get; set; } = true;
   }

   public class MarketDataEventArgs : EventArgs
   {
      public MarketDataType MarketDataType { get; set; }
      public double Price { get; set; }
      public long Volume { get; set; }
      public DateTime Time { get; set; }
      public double Bid { get; set; }
      public double Ask { get; set; }
      public double Last { get; set; }
      public NinjaTrader.Cbi.Instrument Instrument { get; set; }
      public bool IsReset { get; set; }
   }

   public class MarketDepthEventArgs : EventArgs
   {
      public MarketDataType MarketDataType { get; set; }
      public double Price { get; set; }
      public long Volume { get; set; }
      public int Position { get; set; }
      public Operation Operation { get; set; }
      public DateTime Time { get; set; }
   }

   public enum Operation { Add, Remove, Update }


   public class ConnectionInfo
   {
      public PlaybackConnectionInfo PlaybackConnection { get; set; }   // null when not in playback mode
      public ConnectionStatus Status { get; set; } = ConnectionStatus.Connected;
      public ConnectionStatus PriceStatus { get; set; } = ConnectionStatus.Connected;
      public ConnectionStatus OrderStatus { get; set; } = ConnectionStatus.Connected;
   }

   public class PlaybackConnectionInfo
   {
      public ConnectionStatus Status { get; set; } = ConnectionStatus.Disconnected;
      public ConnectionStatus PriceStatus { get; set; } = ConnectionStatus.Disconnected;
      /// <summary>The connection's options [CONNECT-OPTIONS] (ConnectOptions).</summary>
      public ConnectOptions Options { get; set; } = new ConnectOptions();
      /// <summary>The connection's time (the platform's Connection.Now, reflection). For the market replay's
      /// connection the host gives the time of the event being processed, as the strategy reads its bar times.
      /// Not measured on the platform.</summary>
      public DateTime Now => NowSource?.Invoke() ?? DateTime.MinValue;
      /// <summary>Set by the host for the replay connection.</summary>
      public Func<DateTime> NowSource { get; set; }

      /// <summary>A market replay's connection: connected, with the playback options.</summary>
      public static PlaybackConnectionInfo Replay() => new PlaybackConnectionInfo
      {
         Status = ConnectionStatus.Connected, PriceStatus = ConnectionStatus.Connected,
         Options = ConnectOptions.ForPlayback(),
      };
   }
}
