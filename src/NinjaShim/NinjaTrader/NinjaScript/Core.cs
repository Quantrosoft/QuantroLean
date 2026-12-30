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
using NinjaTrader.Data;
using ConnectionStatusEventArgs = NinjaTrader.Cbi.ConnectionStatusEventArgs;

namespace NinjaTrader.NinjaScript
{
   public enum State
   {
      SetDefaults,
      Configure,
      Active,
      DataLoaded,
      Historical,
      Transition,
      Realtime,
      Terminated,
      Finalized,
   }

   /// <summary>The platform's entry handling (reflection: in NinjaTrader.NinjaScript, as Calculate).</summary>
   public enum EntryHandling { AllEntries, UniqueEntries }

   /// <summary>The platform's kind of strategy run (reflection: names and values).</summary>
   public enum Category
   {
      Atm = 0, Backtest = 1, NinjaScript = 2, Optimize = 3, WalkForward = 4, WalkForwardAnchored = 5, MultiObjective = 6,
   }

   public enum Calculate
   {
      OnEachTick,
      OnPriceChange,
      OnBarClose,
   }

   /// <summary>NT8: the output window tab Print writes to; a backtest has one log.</summary>
   public enum PrintTo
   {
      OutputTab1,
      OutputTab2,
   }

   public abstract partial class NinjaScriptBase : NinjaScript
   {
      // Wired by ShimRuntime when the strategy is hosted.
      internal QuantroLean.NinjaShim.ShimRuntime _runtime;

      // ---- Lifecycle -------------------------------------------------------
      public State State { get; internal set; } = State.SetDefaults;

      protected virtual void OnStateChange() { }
      protected virtual void OnBarUpdate() { }
      protected virtual void OnMarketData(MarketDataEventArgs marketDataUpdate) { }
      protected virtual void OnConnectionStatusUpdate(ConnectionStatusEventArgs connectionStatusUpdate) { }
      protected virtual void OnFundamentalData(FundamentalDataEventArgs fundamentalDataUpdate) { }
      protected virtual void OnMarketDepth(MarketDepthEventArgs marketDepthUpdate) { }

      // ---- Universal config (set during SetDefaults / Configure) ----------
      public string Name { get; set; }
      public string Description { get; set; }
      public string InstrumentOrInstrumentList { get; set; }
      public Calculate Calculate { get; set; } = Calculate.OnBarClose;
      public int Displacement { get; set; }
      public int BarsRequiredToTrade { get; set; } = 20;

      public TimeZoneInfo PlatformTimeZoneInfo { get; set; } = TimeZoneInfo.Utc;
      public bool IsOverlay { get; set; }
      /// <summary>The chart panel of the script (the platform's NinjaScriptBase.Panel, reflection). No chart here.</summary>
      public int Panel { get; set; }
      public bool IsChartOnly { get; set; }
      public bool IsAutoScale { get; set; } = true;
      // chart price-marker text; nothing is drawn in a backtest
      public virtual string FormatPriceMarker(double price) =>
         price.ToString(System.Globalization.CultureInfo.InvariantCulture);
      public bool DisplayInDataBox { get; set; } = true;
      public bool DrawOnPricePanel { get; set; }
      public bool IsSuspendedWhileInactive { get; set; }
      public bool IsInstantiatedOnEachOptimizationIteration { get; set; } = true;
      public bool BarsRequired { get; set; }
      // Note: `MaximumBarsLookBack` (enum) lives on the partial in
      // NinjaScriptExtensions.cs — declaring an int here would shadow it.

      public Bars Bars { get; internal set; }
      public Bars[] BarsArray { get; internal set; } = Array.Empty<Bars>();
      public int BarsInProgress { get; internal set; }
      /// <summary>[CURRENT-BAR-BEFORE-FIRST] -1 until the first bar: measured on market replays, historical and
      /// real-time, CurrentBar read -1 in DataLoaded and in OnStateChange with Historical.</summary>
      public int CurrentBar { get; internal set; } = -1;

      /// <summary>[COUNT-IF] How many of the last <paramref name="period"/> bars (this one included) meet the
      /// condition: it is evaluated once per bar with every series read shifted back to that bar (SeriesReadShift).
      /// Before the series holds that many bars, only the bars it holds count.</summary>
      public int CountIf(System.Func<bool> condition, int period)
      {
         int bars = System.Math.Min(period, CurrentBar + 1);
         int saved = SeriesReadShift.Current;
         int count = 0;
         try
         {
            for (int ago = 0; ago < bars; ago++)
            {
               SeriesReadShift.Current = saved + ago;
               if (condition()) count++;
            }
         }
         finally { SeriesReadShift.Current = saved; }
         return count;
      }
      public int[] CurrentBars { get; internal set; } = Array.Empty<int>();
      public BarsPeriod[] BarsPeriods
      {
         get
         {
            var a = new BarsPeriod[BarsArray.Length];
            for (int i = 0; i < a.Length; i++) a[i] = BarsArray[i]?.BarsPeriod;
            return a;
         }
      }

      public DateTime From => BarsArray.Length > 0 ? BarsArray[0].FromDate : DateTime.MinValue;
      public DateTime To   => BarsArray.Length > 0 ? BarsArray[0].ToDate   : DateTime.MaxValue;
      public bool IsFirstTickOfBar { get; internal set; }

      public NinjaTrader.NinjaScript.Series<double>[] Values { get; internal set; }
         = new NinjaTrader.NinjaScript.Series<double>[32];

      /// <summary>NT8 convention: the validity test goes against the first
      /// value series. `Indicator` overrides it in order to update first
      /// (shim peculiarity: indicators run lazily).</summary>
      public virtual bool IsValidDataPoint(int barsAgo)
         => Values != null && Values.Length > 0 && Values[0] != null
            && Values[0].IsValidDataPoint(barsAgo);

      /// <summary>The same test at an absolute bar index (the platform's NinjaScriptBase.IsValidDataPointAt; the
      /// stock ZigZag calls it in OnRender to have itself computed up to the last bar).</summary>
      public virtual bool IsValidDataPointAt(int barIndex)
         => Values != null && Values.Length > 0 && Values[0] != null
            && Values[0].IsValidDataPointAt(barIndex);

      public ISeriesCollection<double>   Closes  => new ISeriesCollection<double>(BarsArray, b => b.Close);
      public ISeriesCollection<double>   Opens   => new ISeriesCollection<double>(BarsArray, b => b.Open);
      public ISeriesCollection<double>   Highs   => new ISeriesCollection<double>(BarsArray, b => b.High);
      public ISeriesCollection<double>   Lows    => new ISeriesCollection<double>(BarsArray, b => b.Low);
      public ISeriesCollection<double>   Volumes => new ISeriesCollection<double>(BarsArray, b => b.Volume);
      public ISeriesCollection<DateTime> Times   => new ISeriesCollection<DateTime>(BarsArray, StrategyTimes);

      private ISeries<DateTime> StrategyTimes(Bars b)
         => b == null ? null
          : (_runtime != null && _runtime.Nt8LocalBarTimes) ? new LocalWallTimeSeries(b.Time)
          : b.Time;

      protected virtual int Bip => BarsInProgress >= 0 && BarsInProgress < BarsArray.Length
                                   ? BarsInProgress : 0;
      public ISeries<double>   Close => BarsArray.Length > 0 ? BarsArray[Bip].Close : null;
      public ISeries<double>   Open  => BarsArray.Length > 0 ? BarsArray[Bip].Open  : null;
      public ISeries<double>   High  => BarsArray.Length > 0 ? BarsArray[Bip].High  : null;
      public ISeries<double>   Low   => BarsArray.Length > 0 ? BarsArray[Bip].Low   : null;
      public VolumeSeries      Volume => BarsArray.Length > 0 ? BarsArray[Bip].Volume : null;
      public ISeries<DateTime> Time  => BarsArray.Length > 0 ? StrategyTimes(BarsArray[Bip]) : null;

      /// <summary>The platform's instruments of the script's series (reflection: Instrument[] on NinjaScriptBase), one per
      /// entry of BarsArray.</summary>
      public NinjaTrader.Cbi.Instrument[] Instruments
      {
         get
         {
            var a = new NinjaTrader.Cbi.Instrument[BarsArray.Length];
            for (int i = 0; i < a.Length; i++) a[i] = BarsArray[i]?.Instrument;
            return a;
         }
      }

      public NinjaTrader.Cbi.Instrument Instrument =>
         BarsArray.Length > 0
            ? BarsArray[0].Instrument
            : _runtime?.DefaultInstrument;

      // ---- Output ---------------------------------------------------------
      /// <summary>[PRINT-PLAIN] The platform has this one overload (read from its metadata). With a second one
      /// (string format, params object[] args) every Print of a string went through string.Format: a text with a
      /// brace threw and the strategy was disabled (corpus file 2c1c12da498e, 0 trades).</summary>
      public void Print(object value) => _runtime?.Print(this, value?.ToString() ?? "");
      public new void Log(string message, NinjaTrader.Cbi.LogLevel logLevel = NinjaTrader.Cbi.LogLevel.Information) =>
         _runtime?.Log(this, message, logLevel);
      public void ClearOutputWindow() { /* no-op */ }
      /// <summary>The platform's signature (reflection: to, subject, text). A backtest here sends no mail.</summary>
      public void SendMail(string to, string subject, string text) { }
      /// <summary>The platform's four overloads (reflection: service name, message, optional screenshot path,
      /// optional arguments). A backtest here posts nothing to a share service.</summary>
      public void Share(string serviceName, string message) { }
      public void Share(string serviceName, string message, object[] args) { }
      public void Share(string serviceName, string message, string screenshotPath) { }
      public void Share(string serviceName, string message, string screenshotPath, object[] args) { }
      public PrintTo PrintTo { get; set; } = PrintTo.OutputTab1;
      /// <summary>NT8: has the chart call OnRender again; nothing is drawn in a backtest.</summary>
      public void ForceRefresh() { }
      /// <summary>NT8: WPF elements a script adds to its chart; held, never shown (a backtest has no chart).</summary>
      public System.Collections.ObjectModel.Collection<System.Windows.UIElement> UserControlCollection { get; }
         = new System.Collections.ObjectModel.Collection<System.Windows.UIElement>();

      // ---- Data subscriptions (called during State.Configure) -------------
      public void AddDataSeries(BarsPeriodType periodType, int period) =>
         _runtime?.AddDataSeries(null, periodType, period, MarketDataType.Last);

      public void AddDataSeries(string instrumentName, BarsPeriodType periodType, int period) =>
         _runtime?.AddDataSeries(instrumentName, periodType, period, MarketDataType.Last);

      public void AddDataSeries(string instrumentName, BarsPeriodType periodType, int period,
                                MarketDataType marketDataType) =>
         _runtime?.AddDataSeries(instrumentName, periodType, period, marketDataType);

      public void AddDataSeries(string instrumentName, BarsPeriod barsPeriod, int barsToLoad, string tradingHoursName, bool? isResetOnNewTradingDay)
      {
         _runtime?.CheckTradingHours(tradingHoursName);
         AddDataSeries(instrumentName, barsPeriod);
      }
      public void AddDataSeries(string instrumentName, BarsPeriod barsPeriod, string tradingHoursName) =>
         AddDataSeries(instrumentName, barsPeriod, 0, tradingHoursName, null);
      public void AddDataSeries(string instrumentName, BarsPeriod barsPeriod, string tradingHoursName, bool? isResetOnNewTradingDay) =>
         AddDataSeries(instrumentName, barsPeriod, 0, tradingHoursName, isResetOnNewTradingDay);

      public void AddRenko(string instrumentName, int brickSize, MarketDataType marketDataType) =>
         _runtime?.AddDataSeries(instrumentName, BarsPeriodType.Renko, brickSize, marketDataType);

      public void AddHeikenAshi(string instrumentName, BarsPeriodType baseBarsPeriodType,
                                int baseBarsPeriodTypeValue, MarketDataType marketDataType) =>
         _runtime?.AddDataSeries(instrumentName, BarsPeriodType.HeikenAshi, baseBarsPeriodTypeValue, marketDataType);

      /// <summary>The platform's overload with an instrument alone (reflection; its stock Correlation and McClellanOscillator call
      /// it): that instrument in the bars of the chart.</summary>
      public void AddDataSeries(string instrumentName) =>
         AddDataSeries(instrumentName, BarsArray.Length > 0 && BarsArray[0]?.BarsPeriod != null ? BarsArray[0].BarsPeriod
            : throw new System.InvalidOperationException("[SHIM] AddDataSeries(instrument): the chart's bars are not known yet."));

      public void AddDataSeries(BarsPeriod barsPeriod) =>
         AddDataSeries(null, barsPeriod);

      /// <summary>[PLATFORM-MEMBERS] The platform's overload with an instrument name and a BarsPeriod (read from the
      /// assembly's metadata). Those with a trading hours template take the run's own only: a series on another
      /// template has other session bounds, which the shim does not serve.</summary>
      public void AddDataSeries(string instrumentName, BarsPeriod barsPeriod)
      {
         if (barsPeriod.BarsPeriodType == BarsPeriodType.Volumetric)   // [ORDER-FLOW]
            _runtime?.AddVolumetric(instrumentName, barsPeriod.BaseBarsPeriodType, Math.Max(1, barsPeriod.BaseBarsPeriodValue),
                                    VolumetricDeltaType.BidAsk, 1, 0, null);
         else
            _runtime?.AddDataSeries(instrumentName, barsPeriod.BarsPeriodType, barsPeriod.Value, barsPeriod.MarketDataType);
      }

      /// <summary>[SCRIPT-LINES] Every script has its lines (strategies too, as on the platform); each
      /// AddLine appends one with its value, so `Lines[0].Value` reads what the script gave. Nothing is drawn.</summary>
      public Indicators.LineCollection Lines { get; }
         = new Indicators.LineCollection();

      protected void AddLine(System.Windows.Media.Brush brush, double value, string name)
         => Lines.Add(new Indicators.Line { Brush = brush, Value = value, Name = name ?? "" });
      protected void AddLine(NinjaTrader.Gui.Stroke stroke, double value, string name)
         => Lines.Add(new Indicators.Line(stroke) { Stroke = stroke, Value = value, Name = name ?? "" });

      // ---- Misc -----------------------------------------------------------
      public DateTime Now => _runtime?.Now ?? DateTime.MinValue;
      public bool IsConnected => _runtime?.IsConnected ?? false;
      public bool IsInStrategyAnalyzer => _runtime?.IsBacktest ?? true;

      public virtual ISeries<double> Input { get => Close; set { /* base no-op */ } }

      public ISeries<double> Typical => _typical ??= new NinjaTrader.NinjaScript.Indicators.DerivedSeries(this,
         i => (High[i] + Low[i] + Close[i]) / 3.0);
      private ISeries<double> _typical;

      public ISeries<double> Median => _median ??= new NinjaTrader.NinjaScript.Indicators.DerivedSeries(this,
         i => (High[i] + Low[i]) / 2.0);
      private ISeries<double> _median;

      public ISeries<double> Weighted => _weighted ??= new NinjaTrader.NinjaScript.Indicators.DerivedSeries(this,
         i => (High[i] + Low[i] + 2.0 * Close[i]) / 4.0);
      private ISeries<double> _weighted;

      public ISeries<double>[] Inputs => _inputs ??= new[] { Input };
      private ISeries<double>[] _inputs;

      public virtual string DisplayName => GetType().Name;

      protected NinjaTrader.NinjaScript.Indicators.Indicator indicator
      {
         get
         {
            if (_indicatorFactory == null)
            {
               _indicatorFactory = new NinjaTrader.NinjaScript.Indicators.Indicator();
               _indicatorFactory._runtime  = this._runtime;
            }
            // Refresh each access — BarsArray/CurrentBars may have grown via
            // AddDataSeries since the factory was first created.
            _indicatorFactory.Bars        = this.Bars;
            _indicatorFactory.BarsArray   = this.BarsArray;
            _indicatorFactory.CurrentBars = this.CurrentBars;
            return _indicatorFactory;
         }
      }
      private NinjaTrader.NinjaScript.Indicators.Indicator _indicatorFactory;

      protected T CacheIndicator<T>(T newInstance, ISeries<double> input, ref T[] cache)
         where T : NinjaTrader.NinjaScript.Indicators.Indicator
      {
         if (cache == null) cache = new T[1] { newInstance };
         else
         {
            var grown = new T[cache.Length + 1];
            System.Array.Copy(cache, grown, cache.Length);
            grown[cache.Length] = newInstance;
            cache = grown;
         }
         newInstance.Input = input;
         _runtime?.RegisterHostedIndicator(newInstance, input, this);
         return newInstance;
      }

      internal void DispatchStateChange(State newState)
      {
         State = newState;
         try { OnStateChange(); }
         catch (Exception ex) { _runtime?.LogShimError(this, "OnStateChange", ex); }
         QuantroLean.NinjaShim.Hosting.ShimUiThread.Drain();   // [SCRIPT-DISPATCHER]
      }

      /// <summary>Whether the script hears of the bar being processed; a script layer that holds OnBarUpdate back until
      /// enough bars are there overrides it.</summary>
      internal virtual bool BarUpdateDue => true;

      internal void DispatchBarUpdate()
      {
         if (State == State.Terminated) return;   // [CLOSE-STRATEGY] a strategy that closed itself gets no more bars
         if (!BarUpdateDue) return;
         _runtime?.NotifyBarUpdateCalled(this);
         if (this is StrategyBase strategy && strategy.Account != null)   // [ACCOUNT-VALUES]
            QuantroLean.NinjaShim.Hosting.ShimAccountValues.For(strategy.Account).BarUpdate();
         try { OnBarUpdate(); }
         catch (Exception ex) { _runtime?.LogShimError(this, "OnBarUpdate", ex); }
         QuantroLean.NinjaShim.Hosting.ShimUiThread.Drain();
      }

      internal void DispatchMarketData(MarketDataEventArgs ev)
      {
         if (State == State.Terminated) return;   // [CLOSE-STRATEGY]
         try { OnMarketData(ev); }
         catch (Exception ex) { _runtime?.LogShimError(this, "OnMarketData", ex); }
         QuantroLean.NinjaShim.Hosting.ShimUiThread.Drain();
      }

      /// <summary>[SCRIPT-DISPATCHER] The dispatcher of the user-interface thread, as on the platform: CheckAccess() is
      /// false on the script's thread, Invoke runs the action before it returns, InvokeAsync / BeginInvoke run their
      /// actions on that thread, done before the next event (QuantroLean.NinjaShim.Hosting.ShimUiThread). An exception
      /// in such an action is logged for this script.</summary>
      public System.Windows.Threading.Dispatcher Dispatcher
      {
         get
         {
            var runtime = _runtime;
            QuantroLean.NinjaShim.Hosting.ShimUiThread.ErrorSink = ex => runtime?.LogShimError(this, "Dispatcher action", ex);
            return QuantroLean.NinjaShim.Hosting.ShimUiThread.Dispatcher;
         }
      }
   }

   // ---- Series / time-series base interfaces ------------------------------
   public interface ISeries<T>
   {
      T this[int barsAgo] { get; }
      int Count { get; }
      bool IsValidDataPoint(int barsAgo);
      /// <summary>The platform's form with an absolute bar index (a member of its ISeries&lt;T&gt;, by reflection);
      /// a series without its own keeps the bars-ago test of that slot.</summary>
      bool IsValidDataPointAt(int barIndex) => barIndex >= 0 && barIndex < Count && IsValidDataPoint(Count - 1 - barIndex);
      /// <summary>The value at an absolute bar index (a member of the platform's ISeries&lt;T&gt;, by reflection).</summary>
      T GetValueAt(int barIndex) => this[Count - 1 - barIndex];
   }

   // Indexable wrapper for the per-bars-stream series accessors (Closes,
   // Opens, etc.). `Closes[1]` returns the secondary stream's close series.
   public class ISeriesCollection<T>
   {
      private readonly Bars[] _bars;
      private readonly System.Func<Bars, ISeries<T>> _selector;
      internal ISeriesCollection(Bars[] bars, System.Func<Bars, ISeries<T>> selector)
      { _bars = bars; _selector = selector; }

      public ISeries<T> this[int barsArrayIdx] =>
         (barsArrayIdx >= 0 && barsArrayIdx < _bars.Length) ? _selector(_bars[barsArrayIdx]) : null;

      /// <summary>[PLATFORM-MEMBERS] The number of series: on the platform Closes, Opens, ... are arrays
      /// (PriceSeries[], read from the assembly's metadata), and scripts read their Length.</summary>
      public int Length => _bars.Length;
   }

   /// <summary>The platform's window helper (reflection: a static FindFirst(DependencyObject parent, string
   /// automationId) in NinjaTrader.NinjaScript.Extensions, called as an extension of a window). A backtest here has no
   /// window, so nothing is found.</summary>
   public static class Extensions
   {
      public static System.Windows.DependencyObject FindFirst(this System.Windows.DependencyObject parent,
                                                              string automationId) => null;
   }

   public sealed class LocalWallTimeSeries : ISeries<DateTime>
   {
      private readonly ISeries<DateTime> _utc;
      public LocalWallTimeSeries(ISeries<DateTime> utc) { _utc = utc; }

      public static DateTime ToLocalWall(DateTime utc)
         => utc == default
            ? utc
            : DateTime.SpecifyKind(
                 TimeZoneInfo.ConvertTimeFromUtc(DateTime.SpecifyKind(utc, DateTimeKind.Utc), TimeZoneInfo.Local),
                 DateTimeKind.Unspecified);

      public DateTime this[int barsAgo] => ToLocalWall(_utc[barsAgo]);
      public int Count => _utc.Count;
      public bool IsValidDataPoint(int barsAgo) => _utc.IsValidDataPoint(barsAgo);
   }

   // (No extension methods needed — Bars.Close etc. are already typed
   //  Series<double> which implements ISeries<double> directly.)

   // ---- Plot stubs (drawing — no-op in Lean) ------------------------------
   // Note: `Stroke` lives in NinjaTrader.Gui (GraphicsStubs.cs) — having a
   // duplicate here in NinjaTrader.NinjaScript would create CS0104 ambiguity
   // with linked indicator source that does `using NinjaTrader.Gui;`.

   /// <summary>The platform's members with the platform's numbers.</summary>
   public enum PlotStyle
   {
      Bar, Block, Cross, Dot, Hash, HLine, Line, Square, TriangleDown, TriangleLeft, TriangleRight, TriangleUp, PriceBox
   }

   public enum SerieDataType { OHLC, BidAsk }
   public enum SubplotPriority { Low, Medium, High }

   public enum InputPriceType { Default, Bid, Ask, Last }

   public class FundamentalDataEventArgs : EventArgs
   {
      public NinjaTrader.Cbi.Instrument Instrument { get; set; }
   }
}
