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
using System.Xml.Serialization;
using NinjaTrader.Cbi;
using NinjaTrader.Data;
using NinjaTrader.NinjaScript;
using NinjaTrader.NinjaScript.Indicators;

namespace NinjaTrader.NinjaScript
{
   public partial class NinjaScriptBase
   {
      // With Nt8SecondGrid the book is the one at the end of the dispatched second's batch (GridBid/GridAsk) only while
      // ShimRuntime.Nt8SecondGridStrategyBookAtBatchEnd is true (the default); false = the dispatched event's book.
      public double GetCurrentBid()            => _runtime == null ? (Close?[0] ?? 0)
         : (_runtime.IsBacktest && !_runtime.PlaybackMode)
            ? (_runtime.LastPrice > 0 ? _runtime.LastPrice : (Close?[0] ?? 0))
            : (_runtime.Nt8SecondGrid && _runtime.Nt8SecondGridStrategyBookAtBatchEnd && _runtime.GridBid > 0) ? _runtime.GridBid
            : (_runtime.LastBid > 0 ? _runtime.LastBid : (Close?[0] ?? 0));
      public double GetCurrentAsk()            => _runtime == null ? (Close?[0] ?? 0)
         : (_runtime.IsBacktest && !_runtime.PlaybackMode)
            ? (_runtime.LastPrice > 0 ? _runtime.LastPrice : (Close?[0] ?? 0))
            : (_runtime.Nt8SecondGrid && _runtime.Nt8SecondGridStrategyBookAtBatchEnd && _runtime.GridAsk > 0) ? _runtime.GridAsk
            : (_runtime.LastAsk > 0 ? _runtime.LastAsk : (Close?[0] ?? 0));
      public double GetCurrentBid(int barsSeriesIndex)     => GetCurrentBid();
      public double GetCurrentAsk(int barsSeriesIndex)     => GetCurrentAsk();

      // ---- Tick / instrument convenience ----
      public double TickSize => Instrument?.MasterInstrument?.TickSize ?? 0.01;
      public bool   IsTickReplay { get; set; }

      public void AddChartIndicator(NinjaTrader.NinjaScript.Indicators.Indicator indicator)
      {
         if (indicator == null) return;
         if (!_chartIndicators.Contains(indicator))
            _chartIndicators.Add(indicator);
         indicator.Bars = Bars;
         indicator.BarsArray = BarsArray;
         // Some indicator stubs expose their own _runtime back-reference
         // (StandardIndicators.cs path). Wire it so per-tick callbacks work.
         var rt = _runtime;
         if (rt != null)
         {
            var f = indicator.GetType().GetField("_runtime",
               System.Reflection.BindingFlags.Instance |
               System.Reflection.BindingFlags.NonPublic);
            f?.SetValue(indicator, rt);
         }
      }
      // [CHART-INDICATORS] the indicators AddChartIndicator was given, in order (StrategyBase.ChartIndicators)
      internal readonly System.Collections.Generic.List<IndicatorBase> _chartIndicators
         = new System.Collections.Generic.List<IndicatorBase>();

      public void RemoveDrawObject(string tag) { /* no-op */ }
      public void RemoveDrawObject(object drawingTool) { /* no-op */ }

      public void VendorLicense(int vendorId) { /* no-op */ }
      /// <summary>The platform's vendor license check by name (reflection: vendor, product, url, email, Func&lt;bool&gt;).
      /// No license server here: a no-op, as the vendor id form.</summary>
      public void VendorLicense(string vendorName, string product, string vendorUrl, string vendorMail, Func<bool> doVerify) { }

      // ---- Connection (NT8 broker-connectivity helper, no-op in Lean) ----
      // NT8 source uses `Connection.PlaybackConnection.Status == ConnectionStatus.Connected`
      // — so Connection is an OBJECT with sub-properties, not the enum itself.
      public NinjaTrader.Data.ConnectionInfo Connection { get; set; } = new NinjaTrader.Data.ConnectionInfo();

      // ---- Common indicator-display defaults referenced by NT8 source ----
      public bool PaintPriceMarkers       { get; set; }
      public bool DrawHorizontalGridLines { get; set; } = true;
      public bool DrawVerticalGridLines   { get; set; } = true;
      public bool ArePlotsConfigurable    { get; set; } = true;
      public NinjaTrader.Gui.Chart.ScaleJustification ScaleJustification { get; set; } = NinjaTrader.Gui.Chart.ScaleJustification.Right;
      public MaximumBarsLookBack MaximumBarsLookBack { get; set; } = MaximumBarsLookBack.TwoHundredFiftySix;

      /// <summary>The primary series' period. The platform's property has a public setter (reflection): a script
      /// may set it (in State.SetDefaults, for example); the value is kept and read back while the script has no bars.
      /// The run's primary series is the one the host gives, as on the platform: measured on a market replay, a
      /// period set in State.SetDefaults (30 seconds) only went into the strategy's template, and the run given 1-minute
      /// bars had 1-minute bars and BarsPeriod in every state; the assignment was not applied again.</summary>
      public BarsPeriod BarsPeriod
      {
         get => Bars?.BarsPeriod ?? _barsPeriodSet ?? new BarsPeriod();
         set => _barsPeriodSet = value;
      }
      private BarsPeriod _barsPeriodSet;

      // ---- Alerts (no-op stubs) ----
      public void Alert(string id, Priority priority, string message, string soundLocation,
                        int rearmSeconds, System.Windows.Media.Brush backBrush, System.Windows.Media.Brush foregroundBrush) { }
   }

   public enum Priority { Low, Medium, High }
   public enum MaximumBarsLookBack { TwoHundredFiftySix, Infinite }
}

namespace NinjaTrader.Gui.Chart
{
   public enum ScaleJustification { Right, Left, Overlay }
}

namespace NinjaTrader.NinjaScript.Strategies
{
   public partial class Strategy
   {
      // ---- Managed approach: entries at a price -----------------------------------------------------------------
      // Without isLiveUntilCancelled an order lives for the bar it is submitted on: NT8 cancels it when the strategy
      // does not submit it again while processing the next bar (ShimRuntime.ExpireManagedOrders).
      // [ORDER-QUANTITY-MODE] the quantity comes from Strategy.EntryQuantity (an overload without one passes 0).
      public Order EnterLongLimit(double limitPrice)                                        => EnterLongLimit(0, false, 0, limitPrice, "");
      public Order EnterLongLimit(double limitPrice, string signalName)                     => EnterLongLimit(0, false, 0, limitPrice, signalName);
      public Order EnterLongLimit(int quantity, double limitPrice)                          => EnterLongLimit(0, false, quantity, limitPrice, "");
      public Order EnterLongLimit(int quantity, double limitPrice, string signalName)       => EnterLongLimit(0, false, quantity, limitPrice, signalName);
      public Order EnterLongLimit(int barsInProgressIndex, bool isLiveUntilCancelled,
                                  int quantity, double limitPrice, string signalName)      => _runtime?.EnterLongLimit(this, barsInProgressIndex, ShimEntryQuantity(quantity), limitPrice, signalName, isLiveUntilCancelled);
      public Order EnterShortLimit(double limitPrice)                                       => EnterShortLimit(0, false, 0, limitPrice, "");
      public Order EnterShortLimit(double limitPrice, string signalName)                    => EnterShortLimit(0, false, 0, limitPrice, signalName);
      public Order EnterShortLimit(int quantity, double limitPrice)                         => EnterShortLimit(0, false, quantity, limitPrice, "");
      public Order EnterShortLimit(int quantity, double limitPrice, string signalName)      => EnterShortLimit(0, false, quantity, limitPrice, signalName);
      public Order EnterShortLimit(int barsInProgressIndex, bool isLiveUntilCancelled,
                                   int quantity, double limitPrice, string signalName)     => _runtime?.EnterShortLimit(this, barsInProgressIndex, ShimEntryQuantity(quantity), limitPrice, signalName, isLiveUntilCancelled);

      public Order EnterLongStopMarket(double stopPrice)                                    => EnterLongStopMarket(0, false, 0, stopPrice, "");
      public Order EnterLongStopMarket(double stopPrice, string signalName)                 => EnterLongStopMarket(0, false, 0, stopPrice, signalName);
      public Order EnterLongStopMarket(int quantity, double stopPrice)                      => EnterLongStopMarket(0, false, quantity, stopPrice, "");
      public Order EnterLongStopMarket(int quantity, double stopPrice, string signalName)   => EnterLongStopMarket(0, false, quantity, stopPrice, signalName);
      public Order EnterLongStopMarket(int barsInProgressIndex, bool isLiveUntilCancelled,
                                       int quantity, double stopPrice, string signalName) => _runtime?.EnterLongStop(this, barsInProgressIndex, ShimEntryQuantity(quantity), stopPrice, signalName, isLiveUntilCancelled);
      public Order EnterShortStopMarket(double stopPrice)                                   => EnterShortStopMarket(0, false, 0, stopPrice, "");
      public Order EnterShortStopMarket(double stopPrice, string signalName)                => EnterShortStopMarket(0, false, 0, stopPrice, signalName);
      public Order EnterShortStopMarket(int quantity, double stopPrice)                     => EnterShortStopMarket(0, false, quantity, stopPrice, "");
      public Order EnterShortStopMarket(int quantity, double stopPrice, string signalName)  => EnterShortStopMarket(0, false, quantity, stopPrice, signalName);
      public Order EnterShortStopMarket(int barsInProgressIndex, bool isLiveUntilCancelled,
                                        int quantity, double stopPrice, string signalName) => _runtime?.EnterShortStop(this, barsInProgressIndex, ShimEntryQuantity(quantity), stopPrice, signalName, isLiveUntilCancelled);

      // [MIT-ORDERS] market-if-touched entries: a trade at or through the price (stopPrice, as the platform names it)
      // turns the order into a market order
      public Order EnterLongMIT(double stopPrice)                                           => EnterLongMIT(0, false, 0, stopPrice, "");
      public Order EnterLongMIT(double stopPrice, string signalName)                        => EnterLongMIT(0, false, 0, stopPrice, signalName);
      public Order EnterLongMIT(int quantity, double stopPrice)                             => EnterLongMIT(0, false, quantity, stopPrice, "");
      public Order EnterLongMIT(int quantity, double stopPrice, string signalName)          => EnterLongMIT(0, false, quantity, stopPrice, signalName);
      public Order EnterLongMIT(int barsInProgressIndex, bool isLiveUntilCancelled,
                                int quantity, double stopPrice, string signalName)         => _runtime?.EnterLongMit(this, barsInProgressIndex, ShimEntryQuantity(quantity), stopPrice, signalName, isLiveUntilCancelled);
      public Order EnterShortMIT(double stopPrice)                                          => EnterShortMIT(0, false, 0, stopPrice, "");
      public Order EnterShortMIT(double stopPrice, string signalName)                       => EnterShortMIT(0, false, 0, stopPrice, signalName);
      public Order EnterShortMIT(int quantity, double stopPrice)                            => EnterShortMIT(0, false, quantity, stopPrice, "");
      public Order EnterShortMIT(int quantity, double stopPrice, string signalName)         => EnterShortMIT(0, false, quantity, stopPrice, signalName);
      public Order EnterShortMIT(int barsInProgressIndex, bool isLiveUntilCancelled,
                                 int quantity, double stopPrice, string signalName)        => _runtime?.EnterShortMit(this, barsInProgressIndex, ShimEntryQuantity(quantity), stopPrice, signalName, isLiveUntilCancelled);

      // [STOP-LIMIT-ENTRY] a stop-limit entry is triggered like a stop entry and filled at its limit
      public Order EnterLongStopLimit(double limitPrice, double stopPrice)                  => EnterLongStopLimit(0, false, 0, limitPrice, stopPrice, "");
      public Order EnterLongStopLimit(double limitPrice, double stopPrice, string signalName) => EnterLongStopLimit(0, false, 0, limitPrice, stopPrice, signalName);
      public Order EnterLongStopLimit(int quantity, double limitPrice, double stopPrice)    => EnterLongStopLimit(0, false, quantity, limitPrice, stopPrice, "");
      public Order EnterLongStopLimit(int quantity, double limitPrice, double stopPrice, string signalName) => EnterLongStopLimit(0, false, quantity, limitPrice, stopPrice, signalName);
      public Order EnterLongStopLimit(int barsInProgressIndex, bool isLiveUntilCancelled, int quantity, double limitPrice,
                                      double stopPrice, string signalName)                 => _runtime?.EnterLongStopLimit(this, barsInProgressIndex, ShimEntryQuantity(quantity), limitPrice, stopPrice, signalName, isLiveUntilCancelled);
      public Order EnterShortStopLimit(double limitPrice, double stopPrice)                 => EnterShortStopLimit(0, false, 0, limitPrice, stopPrice, "");
      public Order EnterShortStopLimit(double limitPrice, double stopPrice, string signalName) => EnterShortStopLimit(0, false, 0, limitPrice, stopPrice, signalName);
      public Order EnterShortStopLimit(int quantity, double limitPrice, double stopPrice)   => EnterShortStopLimit(0, false, quantity, limitPrice, stopPrice, "");
      public Order EnterShortStopLimit(int quantity, double limitPrice, double stopPrice, string signalName) => EnterShortStopLimit(0, false, quantity, limitPrice, stopPrice, signalName);
      public Order EnterShortStopLimit(int barsInProgressIndex, bool isLiveUntilCancelled, int quantity, double limitPrice,
                                       double stopPrice, string signalName)                => _runtime?.EnterShortStopLimit(this, barsInProgressIndex, ShimEntryQuantity(quantity), limitPrice, stopPrice, signalName, isLiveUntilCancelled);

      // ---- Managed approach: exits at a price ------------------------------------------------------------------
      // They work on the open position of their direction (all entries, or the one named by fromEntrySignal); the
      // quantity is the whole entry (ShimRuntime.ExitAtPrice).
      public Order ExitLongLimit(double limitPrice)                                         => ExitLongLimit(0, false, (int)DefaultQuantity, limitPrice, "", "");
      public Order ExitLongLimit(int quantity, double limitPrice)                           => ExitLongLimit(0, false, quantity, limitPrice, "", "");
      public Order ExitLongLimit(double limitPrice, string fromEntrySignal)                 => ExitLongLimit(0, false, (int)DefaultQuantity, limitPrice, "", fromEntrySignal);
      public Order ExitLongLimit(double limitPrice, string signalName, string fromEntrySignal) => ExitLongLimit(0, false, (int)DefaultQuantity, limitPrice, signalName, fromEntrySignal);
      public Order ExitLongLimit(int quantity, double limitPrice, string signalName, string fromEntrySignal) => ExitLongLimit(0, false, quantity, limitPrice, signalName, fromEntrySignal);
      public Order ExitLongLimit(int barsInProgressIndex, bool isLiveUntilCancelled, int quantity, double limitPrice,
                                 string signalName, string fromEntrySignal)                => _runtime?.ExitAtPrice(this, true, false, limitPrice, signalName, fromEntrySignal, isLiveUntilCancelled);
      public Order ExitShortLimit(double limitPrice)                                        => ExitShortLimit(0, false, (int)DefaultQuantity, limitPrice, "", "");
      public Order ExitShortLimit(int quantity, double limitPrice)                          => ExitShortLimit(0, false, quantity, limitPrice, "", "");
      public Order ExitShortLimit(double limitPrice, string fromEntrySignal)                => ExitShortLimit(0, false, (int)DefaultQuantity, limitPrice, "", fromEntrySignal);
      public Order ExitShortLimit(double limitPrice, string signalName, string fromEntrySignal) => ExitShortLimit(0, false, (int)DefaultQuantity, limitPrice, signalName, fromEntrySignal);
      public Order ExitShortLimit(int quantity, double limitPrice, string signalName, string fromEntrySignal) => ExitShortLimit(0, false, quantity, limitPrice, signalName, fromEntrySignal);
      public Order ExitShortLimit(int barsInProgressIndex, bool isLiveUntilCancelled, int quantity, double limitPrice,
                                  string signalName, string fromEntrySignal)               => _runtime?.ExitAtPrice(this, false, false, limitPrice, signalName, fromEntrySignal, isLiveUntilCancelled);

      public Order ExitLongStopMarket(double stopPrice)                                     => ExitLongStopMarket(0, false, (int)DefaultQuantity, stopPrice, "", "");
      public Order ExitLongStopMarket(int quantity, double stopPrice)                       => ExitLongStopMarket(0, false, quantity, stopPrice, "", "");
      public Order ExitLongStopMarket(double stopPrice, string fromEntrySignal)             => ExitLongStopMarket(0, false, (int)DefaultQuantity, stopPrice, "", fromEntrySignal);
      public Order ExitLongStopMarket(double stopPrice, string signalName, string fromEntrySignal) => ExitLongStopMarket(0, false, (int)DefaultQuantity, stopPrice, signalName, fromEntrySignal);
      public Order ExitLongStopMarket(int quantity, double stopPrice, string signalName, string fromEntrySignal) => ExitLongStopMarket(0, false, quantity, stopPrice, signalName, fromEntrySignal);
      public Order ExitLongStopMarket(int barsInProgressIndex, bool isLiveUntilCancelled, int quantity, double stopPrice,
                                      string signalName, string fromEntrySignal)           => _runtime?.ExitAtPrice(this, true, true, stopPrice, signalName, fromEntrySignal, isLiveUntilCancelled);
      public Order ExitShortStopMarket(double stopPrice)                                    => ExitShortStopMarket(0, false, (int)DefaultQuantity, stopPrice, "", "");
      public Order ExitShortStopMarket(int quantity, double stopPrice)                      => ExitShortStopMarket(0, false, quantity, stopPrice, "", "");
      public Order ExitShortStopMarket(double stopPrice, string fromEntrySignal)            => ExitShortStopMarket(0, false, (int)DefaultQuantity, stopPrice, "", fromEntrySignal);
      public Order ExitShortStopMarket(double stopPrice, string signalName, string fromEntrySignal) => ExitShortStopMarket(0, false, (int)DefaultQuantity, stopPrice, signalName, fromEntrySignal);
      public Order ExitShortStopMarket(int quantity, double stopPrice, string signalName, string fromEntrySignal) => ExitShortStopMarket(0, false, quantity, stopPrice, signalName, fromEntrySignal);
      public Order ExitShortStopMarket(int barsInProgressIndex, bool isLiveUntilCancelled, int quantity, double stopPrice,
                                       string signalName, string fromEntrySignal)          => _runtime?.ExitAtPrice(this, false, true, stopPrice, signalName, fromEntrySignal, isLiveUntilCancelled);

      // a stop-limit exit is handled as its stop
      public Order ExitLongStopLimit(double limitPrice, double stopPrice)                   => ExitLongStopLimit(0, false, (int)DefaultQuantity, limitPrice, stopPrice, "", "");
      public Order ExitLongStopLimit(int quantity, double limitPrice, double stopPrice)     => ExitLongStopLimit(0, false, quantity, limitPrice, stopPrice, "", "");
      public Order ExitLongStopLimit(double limitPrice, double stopPrice, string fromEntrySignal) => ExitLongStopLimit(0, false, (int)DefaultQuantity, limitPrice, stopPrice, "", fromEntrySignal);
      public Order ExitLongStopLimit(double limitPrice, double stopPrice, string signalName, string fromEntrySignal) => ExitLongStopLimit(0, false, (int)DefaultQuantity, limitPrice, stopPrice, signalName, fromEntrySignal);
      public Order ExitLongStopLimit(int quantity, double limitPrice, double stopPrice, string signalName, string fromEntrySignal) => ExitLongStopLimit(0, false, quantity, limitPrice, stopPrice, signalName, fromEntrySignal);
      public Order ExitLongStopLimit(int barsInProgressIndex, bool isLiveUntilCancelled, int quantity, double limitPrice,
                                     double stopPrice, string signalName, string fromEntrySignal) => _runtime?.ExitAtPrice(this, true, true, stopPrice, signalName, fromEntrySignal, isLiveUntilCancelled);
      public Order ExitShortStopLimit(double limitPrice, double stopPrice)                  => ExitShortStopLimit(0, false, (int)DefaultQuantity, limitPrice, stopPrice, "", "");
      public Order ExitShortStopLimit(int quantity, double limitPrice, double stopPrice)    => ExitShortStopLimit(0, false, quantity, limitPrice, stopPrice, "", "");
      public Order ExitShortStopLimit(double limitPrice, double stopPrice, string fromEntrySignal) => ExitShortStopLimit(0, false, (int)DefaultQuantity, limitPrice, stopPrice, "", fromEntrySignal);
      public Order ExitShortStopLimit(double limitPrice, double stopPrice, string signalName, string fromEntrySignal) => ExitShortStopLimit(0, false, (int)DefaultQuantity, limitPrice, stopPrice, signalName, fromEntrySignal);
      public Order ExitShortStopLimit(int quantity, double limitPrice, double stopPrice, string signalName, string fromEntrySignal) => ExitShortStopLimit(0, false, quantity, limitPrice, stopPrice, signalName, fromEntrySignal);
      public Order ExitShortStopLimit(int barsInProgressIndex, bool isLiveUntilCancelled, int quantity, double limitPrice,
                                      double stopPrice, string signalName, string fromEntrySignal) => _runtime?.ExitAtPrice(this, false, true, stopPrice, signalName, fromEntrySignal, isLiveUntilCancelled);

      // ---- Executions ------------------------------------------------------------------------------------------
      public int BarsSinceEntryExecution() => _runtime?.BarsSinceExecution(true, "", 0) ?? -1;
      public int BarsSinceEntryExecution(string signalName) => _runtime?.BarsSinceExecution(true, signalName, 0) ?? -1;
      public int BarsSinceEntryExecution(int barsInProgressIndex, string signalName, int entryExecutionsAgo)
         => _runtime?.BarsSinceExecution(true, signalName, entryExecutionsAgo) ?? -1;
      public int BarsSinceExitExecution() => _runtime?.BarsSinceExecution(false, "", 0) ?? -1;
      public int BarsSinceExitExecution(string signalName) => _runtime?.BarsSinceExecution(false, signalName, 0) ?? -1;
      public int BarsSinceExitExecution(int barsInProgressIndex, string signalName, int exitExecutionsAgo)
         => _runtime?.BarsSinceExecution(false, signalName, exitExecutionsAgo) ?? -1;

      // Note: `Serialize` is NOT a method here — NT8 uses `Serialize` as a
      // static helper class (NinjaTrader.NinjaScript.Serialize.BrushToString,
      // .StringToBrush, etc.). Defined in NinjaScriptExtensions.cs as a static class.

      // ---- Performance metrics container (NT8 strategy backtest stats) ----
      public NinjaTrader.Cbi.SystemPerformance SystemPerformance { get; }
         = new NinjaTrader.Cbi.SystemPerformance();
   }
}

namespace NinjaTrader.NinjaScript
{
   // NT8 static helper: `Serialize.BrushToString(brush)` / `.StringToBrush(s)`,
   // used in `*Serializable` proxy properties on strategies/indicators to
   // round-trip WPF brushes through XML.
   public static class Serialize
   {
      public static string BrushToString(System.Windows.Media.Brush brush) => "";
      public static System.Windows.Media.Brush StringToBrush(string s)
         => System.Windows.Media.Brushes.Transparent;
      public static string StrokeToString(NinjaTrader.Gui.Stroke s) => "";
      public static NinjaTrader.Gui.Stroke StringToStroke(string s) => new NinjaTrader.Gui.Stroke();
   }
}

// The platform keeps its performance types in NinjaTrader.Cbi (reflection: Cbi.SystemPerformance, TradeCollection,
// Trade, TradesPerformance, TradesPerformanceValues); scripts name them so (Cbi.Trade lastTrade = ...).
namespace NinjaTrader.Cbi
{
   public class SystemPerformance
   {
      // Populated one level deep with real collections - see the rationale at
      // TradeCollection.WinningTrades.
      private static TradeCollection Mit() => new TradeCollection
      {
         WinningTrades = new TradeCollection(),
         LosingTrades  = new TradeCollection(),
      };

      public TradeCollection AllTrades      { get; set; } = Mit();
      public TradeCollection LongTrades     { get; set; } = Mit();
      public TradeCollection ShortTrades    { get; set; } = Mit();
      public TradeCollection RealTimeTrades { get; set; } = Mit();
   }

   public class TradeCollection : List<Trade>
   {
      public TradesPerformance TradesPerformance { get; set; } = new TradesPerformance();

      public int TradesCount { get; set; }

      public TradeCollection WinningTrades { get; set; } = null;
      public TradeCollection LosingTrades  { get; set; } = null;
   }

   public class Trade
   {
      public DateTime EntryTime  { get; set; }
      public DateTime ExitTime   { get; set; }
      public double   EntryPrice { get; set; }
      public double   ExitPrice  { get; set; }
      public double   ProfitPoints   { get; set; }
      public double   ProfitCurrency { get; set; }
      public int      Quantity { get; set; }

      /// <summary>[TRADE-EXECUTIONS] The entry and the exit execution of the trade, as on the platform (time, price,
      /// quantity, name, instrument, the data series index of the order).</summary>
      public Execution Entry { get; set; } = new Execution();
      public Execution Exit  { get; set; } = new Execution();
      public NinjaTrader.Cbi.Commission Commission { get; set; } = new NinjaTrader.Cbi.Commission();
      /// <summary>Exchange fees of the trade; the backtest charges none.</summary>
      public double Fee { get; set; }

      public double ProfitTicks { get; set; }
      public int    TradeNumber { get; set; }

      /// <summary>[TRADE-MAE-MFE] Maximum adverse / favourable excursion: the distance from the entry price to the
      /// worst / best trade price while the trade was open, in points, ticks and account currency (points x point
      /// value x quantity), never negative.</summary>
      public double MaePoints   { get; set; }
      public double MaeTicks    { get; set; }
      public double MaeCurrency { get; set; }
      public double MfePoints   { get; set; }
      public double MfeTicks    { get; set; }
      public double MfeCurrency { get; set; }
   }

   public class TradesPerformance
   {
      public TradesPerformanceValues Currency { get; set; } = new TradesPerformanceValues();
      public TradesPerformanceValues Points   { get; set; } = new TradesPerformanceValues();
      public TradesPerformanceValues Ticks    { get; set; } = new TradesPerformanceValues();
      public TradesPerformanceValues Percent  { get; set; } = new TradesPerformanceValues();
      public TradesPerformanceValues Pips     { get; set; } = new TradesPerformanceValues();

      public double GrossProfit { get; set; }
      public double GrossLoss   { get; set; }
      public double NetProfit   { get; set; }
      public int    TradesCount { get; set; }

      /// <summary>Gross profit over gross loss. Measured on the platform (PerfWinProbe, Market Replay NQ 08.-11.12.2026):
      /// 1 before the first trade, 99 while no trade lost (GrossLoss 0, never NaN or infinity). With losses the ratio
      /// GrossProfit / |GrossLoss| (OrdersProbe on the same replay: one winner of 315, losers of 125, 525 and 355, profit
      /// factor 0.3134 = 315 / 1005; the property itself was not printed with losses).</summary>
      public double ProfitFactor
         => GrossLoss == 0 ? (GrossProfit > 0 ? 99 : 1) : GrossProfit / Math.Abs(GrossLoss);
   }

   public class TradesPerformanceValues
   {
      public double CumProfit    { get; set; }
      public double Profit       { get; set; }
      public double Loss         { get; set; }
      public double MaxDrawDown  { get; set; }
      public double Drawdown     { get; set; }
      public double AverageProfit{ get; set; }
      public double StandardDev  { get; set; }
   }
}

namespace NinjaTrader.Cbi
{
   public partial class Order
   {
      private static long _nextId;
      /// <summary>A number unique in the run (a long on the platform), so that scripts may key on it.</summary>
      public long Id { get; } = System.Threading.Interlocked.Increment(ref _nextId);
      public bool IsLong   => OrderAction == OrderAction.Buy || OrderAction == OrderAction.BuyToCover;
      public bool IsShort  => OrderAction == OrderAction.Sell || OrderAction == OrderAction.SellShort;
      /// <summary>The platform's name of the order type (its text table).</summary>
      public string OrderTypeString => OrderType == OrderType.Stop || OrderType == OrderType.StopMarket ? "Stop Market"
         : OrderType == OrderType.StopLimit ? "Stop Limit" : OrderType.ToString();
      public bool IsMarket => OrderType   == OrderType.Market;
      public bool IsLimit  => OrderType   == OrderType.Limit;
      public bool IsStop   => OrderType   == OrderType.Stop;
      // the platform's members (signatures by reflection on its metadata)
      public bool IsStopMarket => OrderType == OrderType.StopMarket;
      public bool IsStopLimit => OrderType == OrderType.StopLimit;
      public bool IsMarketIfTouched => OrderType == OrderType.MIT;
      /// <summary>An order filled beyond its quantity; the backtest never overfills.</summary>
      public bool HasOverfill { get; set; }
      /// <summary>The values a script sets before it asks the account to change the order (Account.Change, not
      /// routed in the backtest - [NO-ACCOUNT-ORDERS]).</summary>
      public int QuantityChanged { get; set; }
      public double LimitPriceChanged { get; set; }
      public double StopPriceChanged { get; set; }
   }

   public partial class Execution
   {
      // NT8 sets these flags during OnExecutionUpdate (entry vs exit, strategy-
      // vs hand-placed). Stub-default to false.
      public bool IsEntry         { get; set; }
      public bool IsExit          { get; set; }
      public bool IsEntryStrategy { get; set; }
      public bool IsExitStrategy  { get; set; }
   }

   public partial class Instrument
   {
      public static Instrument HostDefault { get; set; }

      public static Instrument GetInstrument(string name)
      {
         var host = HostDefault;
         if (host?.MasterInstrument == null)
            throw new System.InvalidOperationException(
               "[SHIM-HOSTING] Instrument.GetInstrument('" + name + "') before a host "
               + "published ShimRuntime.DefaultInstrument. Returning a blank contract "
               + "here would silently hand out TickSize=0.01/PointValue=1. "
               + "Set DefaultInstrument first.");

         // The shim hosts exactly ONE contract (see Hosting/ShimInstrumentSpec.cs),
         // so every name resolves to it. The MasterInstrument is SHARED, not copied:
         // one source of truth for TickSize/PointValue.
         return new Instrument
         {
            FullName              = name,
            MasterInstrument_Name = host.MasterInstrument_Name,
            MasterInstrument      = host.MasterInstrument,
            Exchange              = host.Exchange,
         };
      }

      public static Instrument GetInstrument(string name, string tradingHoursName) =>
         GetInstrument(name);
      public static Instrument GetInstrument(string name, bool create) =>
         GetInstrument(name);
   }
}
