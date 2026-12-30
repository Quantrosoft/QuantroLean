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

using System.ComponentModel;
using NinjaTrader.NinjaScript;

namespace NinjaTrader.NinjaScript
{
   public abstract class IndicatorBase : NinjaScriptBase
   {
      public NinjaTrader.NinjaScript.Indicators.PlotCollection Plots { get; }
         = new NinjaTrader.NinjaScript.Indicators.PlotCollection();

      /// <summary>NT8: every call appends a plot and thereby also determines
      /// `Values.Length` (the shim picks that up in
      /// `ShimRuntime.RegisterHostedIndicator`).</summary>
      protected void AddPlot(System.Windows.Media.Brush brush, string name)
         => Plots.Add(new NinjaTrader.NinjaScript.Indicators.Plot
            { Name = name ?? "", Brush = brush });

      protected void AddPlot(NinjaTrader.Gui.Stroke stroke, PlotStyle plotStyle, string name)
         => Plots.Add(new NinjaTrader.NinjaScript.Indicators.Plot
            { Name = name ?? "", Brush = stroke?.Brush, PlotStyle = plotStyle,
              Width = stroke != null ? (int)stroke.Width : 1 });
   }

   public abstract class StrategyBase : NinjaScriptBase
   {
      /// <summary>The number of bars of the series in progress.</summary>
      public int Count => BarsArray != null && BarsInProgress >= 0 && BarsInProgress < BarsArray.Length ? BarsArray[BarsInProgress].Count : 0;

      /// <summary>The executions the strategy has been told of in this run.</summary>
      public System.Collections.ObjectModel.Collection<NinjaTrader.Cbi.Execution> Executions { get; } = new System.Collections.ObjectModel.Collection<NinjaTrader.Cbi.Execution>();

      public long Id { get; internal set; } = 1;

      /// <summary>Whether the platform's optimizer may draw its graph for the strategy (reflection: get and set; its AI Generate
      /// writes it into every strategy). There is no optimizer here.</summary>
      public bool SupportsOptimizationGraph { get; set; }

      /// <summary>The days of history a chart would load for the strategy; a run has the period it is given.</summary>
      public int DaysToLoad { get; set; } = 5;

      /// <summary>The platform's trace of a strategy's orders (TraceOrders) goes here; this one writes none.</summary>
      protected virtual void OnOrderTrace(System.DateTime timestamp, string message) { }

      // Account is on StrategyBase (not Strategy) so a strategy subclass can call
      // `base.Account` — the C# `base` keyword steps ONE level up the
      // inheritance chain (Strategy → StrategyRenderBase → StrategyBase).
      public NinjaTrader.Cbi.Account Account { get; protected set; } = new NinjaTrader.Cbi.Account();

      /// <summary>The platform's StrategyBase.Category (reflection: get and set). A corpus run is one backtest:
      /// Backtest. Not measured: the value the platform reports on a market replay.</summary>
      public Category Category { get; set; } = Category.Backtest;

      /// <summary>[CHART-INDICATORS] The indicators the strategy added with AddChartIndicator, in order (the
      /// platform's StrategyBase.ChartIndicators, IndicatorBase[]). Nothing is drawn in a backtest.</summary>
      public IndicatorBase[] ChartIndicators => _chartIndicators.ToArray();

      // [STRATEGY-PLOTS] NT8 strategies add plots like indicators; each plot is a Values series of the strategy,
      // one slot per primary bar ([STRATEGY-SERIES-SYNC]). Nothing is drawn in a backtest.
      public NinjaTrader.NinjaScript.Indicators.PlotCollection Plots { get; }
         = new NinjaTrader.NinjaScript.Indicators.PlotCollection();

      protected void AddPlot(System.Windows.Media.Brush brush, string name)
      {
         Plots.Add(new NinjaTrader.NinjaScript.Indicators.Plot { Name = name ?? "", Brush = brush });
         PlotSeries();
      }

      protected void AddPlot(NinjaTrader.Gui.Stroke stroke, PlotStyle plotStyle, string name)
      {
         Plots.Add(new NinjaTrader.NinjaScript.Indicators.Plot
            { Name = name ?? "", Brush = stroke?.Brush, PlotStyle = plotStyle, Width = stroke != null ? (int)stroke.Width : 1 });
         PlotSeries();
      }

      private void PlotSeries()
      {
         var values = new NinjaTrader.NinjaScript.Series<double>[Plots.Count];
         for (int i = 0; i < values.Length; i++)
            values[i] = Values != null && i < Values.Length && Values[i] != null
               ? Values[i]
               : new NinjaTrader.NinjaScript.Series<double>(this);
         Values = values;
      }

      /// <summary>NT8: the first plot's series.</summary>
      public NinjaTrader.NinjaScript.Series<double> Value =>
         Values != null && Values.Length > 0 ? Values[0] : null;

      /// <summary>NT8: bars before a plot is drawn - chart only.</summary>
      public int BarsRequiredToPlot { get; set; }

      // Order/execution/position lifecycle hooks live on StrategyBase so
      // the partial `Strategy` class (extended by strategy sources)
      // can `override` them — a partial cannot override its own virtual.

      protected virtual void OnExecutionUpdate(
         NinjaTrader.Cbi.Execution execution, string executionId, double price,
         int quantity, NinjaTrader.Cbi.MarketPosition marketPosition,
         string orderId, System.DateTime time) { }

      protected virtual void OnOrderUpdate(
         NinjaTrader.Cbi.Order order, double limitPrice, double stopPrice,
         int quantity, int filled, double averageFillPrice,
         NinjaTrader.Cbi.OrderState orderState, System.DateTime time,
         NinjaTrader.Cbi.ErrorCode error, string nativeError) { }

      protected virtual void OnPositionUpdate(
         NinjaTrader.Cbi.Position position, double averagePrice, int quantity,
         NinjaTrader.Cbi.MarketPosition marketPosition) { }

      /// <summary>The platform's signature (reflection on StrategyBase). Not raised here: when the platform raises it
      /// during a backtest or a market replay, and with which values, is not measured.</summary>
      protected virtual void OnAccountItemUpdate(
         NinjaTrader.Cbi.Account account, NinjaTrader.Cbi.AccountItem accountItem, double value) { }

      /// <summary>The platform's StrategyBase.Template (reflection: a string, read through an ATM strategy's
      /// template name). Nothing sets it here.</summary>
      public string Template { get; set; }

      /// <summary>[CLOSE-STRATEGY] The platform's StrategyBase.CloseStrategy(string), measured on market replays
      /// (CloseStrategyProbe): inside the call the strategy's working orders are cancelled (the strategy sees each
      /// cancellation), then State becomes Terminated and the call returns with the position unchanged; OnBarUpdate
      /// and the other events never run again. A strategy that is flat gets no order; with a position the platform
      /// then submits ONE market order named after the signal name for the whole position (Long 3 -> 'CS' Sell 3),
      /// which the strategy does not hear of. Here that order fills at the next tick. Not measured: unmanaged orders,
      /// and a market entry submitted before the call (it fills and is closed with the position).</summary>
      public void CloseStrategy(string signalName) => _runtime?.CloseStrategy(this, signalName);

      public void RaiseExecutionUpdate(
         NinjaTrader.Cbi.Execution execution, string executionId, double price,
         int quantity, NinjaTrader.Cbi.MarketPosition marketPosition,
         string orderId, System.DateTime time)
      {
         if (State == State.Terminated) return;   // [CLOSE-STRATEGY] no events after the strategy ended
         // [ACCOUNT-VALUES] the account holds the execution already; its position follows after the event
         var book = Account != null ? QuantroLean.NinjaShim.Hosting.ShimAccountValues.For(Account) : null;
         if (book != null)
         {
            if (execution?.IsEntry == true) book.EntryExecution();
            book.ExecutionSeen(Account, execution);
         }
         Executions.Add(execution);
         OnExecutionUpdate(execution, executionId, price, quantity, marketPosition, orderId, time);
         QuantroLean.NinjaShim.Hosting.ShimUiThread.Drain();   // [SCRIPT-DISPATCHER]
         if (book != null && this is Strategies.Strategy strategy)
            book.SyncPosition(Account, strategy.Position, execution?.Instrument);
      }

      public void RaiseOrderUpdate(
         NinjaTrader.Cbi.Order order, double limitPrice, double stopPrice,
         int quantity, int filled, double averageFillPrice,
         NinjaTrader.Cbi.OrderState orderState, System.DateTime time,
         NinjaTrader.Cbi.ErrorCode error, string nativeError)
      {
         if (State == State.Terminated) return;   // [CLOSE-STRATEGY]
         if (Account != null)   // [ACCOUNT-VALUES] the account keeps every order of the strategy
            QuantroLean.NinjaShim.Hosting.ShimAccountValues.For(Account).OrderSeen(Account, order);
         OnOrderUpdate(order, limitPrice, stopPrice, quantity, filled, averageFillPrice, orderState, time, error,
                       nativeError);
         QuantroLean.NinjaShim.Hosting.ShimUiThread.Drain();
      }

      public void RaisePositionUpdate(
         NinjaTrader.Cbi.Position position, double averagePrice, int quantity,
         NinjaTrader.Cbi.MarketPosition marketPosition)
      {
         if (State == State.Terminated) return;   // [CLOSE-STRATEGY]
         OnPositionUpdate(position, averagePrice, quantity, marketPosition);
         QuantroLean.NinjaShim.Hosting.ShimUiThread.Drain();
      }
   }

   /// <summary>The platform's ATM strategy type (reflection: NinjaTrader.NinjaScript.AtmStrategy : StrategyBase), as
   /// scripts name it (ChartTrader.AtmStrategy, a template combo box). No ATM strategy runs here ([NO-ATM]).</summary>
   public class AtmStrategy : StrategyBase { }

   public abstract class MarketAnalyzerColumnBase : NinjaScriptBase { }
   public abstract class SuperDomColumnBase       : NinjaScriptBase { }

   // ---- TypeConverters used by NT8 designer-time serialization ------------
   public class IndicatorBaseConverter : TypeConverter { }
   public class StrategyBaseConverter  : TypeConverter { }
   public class NinjaScriptConverter   : TypeConverter { }
}

namespace NinjaTrader.Gui.NinjaScript
{
   using NinjaTrader.NinjaScript.DrawingTools;

   /// <summary>The platform's IDrawObjects (reflection on its metadata): the drawing tools of a chart, by tag.
   /// [NO-DRAW-OBJECTS] A backtest has no chart and Draw keeps nothing, so the collection is empty: Count 0, a tag
   /// gives null.</summary>
   public interface IDrawObjects : System.Collections.Generic.IEnumerable<IDrawingTool>
   {
      int Count { get; }
      IDrawingTool this[string tag] { get; }
      System.Collections.Generic.List<IDrawingTool> ToList();
   }

   internal sealed class NoDrawObjects : IDrawObjects
   {
      internal static readonly NoDrawObjects Instance = new NoDrawObjects();
      public int Count => 0;
      public IDrawingTool this[string tag] => null;
      public System.Collections.Generic.List<IDrawingTool> ToList() =>
         new System.Collections.Generic.List<IDrawingTool>();
      public System.Collections.Generic.IEnumerator<IDrawingTool> GetEnumerator() =>
         System.Linq.Enumerable.Empty<IDrawingTool>().GetEnumerator();
      System.Collections.IEnumerator System.Collections.IEnumerable.GetEnumerator() => GetEnumerator();
   }

   public abstract class IndicatorRenderBase : NinjaTrader.NinjaScript.IndicatorBase
   {
      /// <summary>The platform's IsInHitTest (reflection: a bool, get and set, on StrategyRenderBase and
      /// IndicatorRenderBase): true while the chart asks the script where the mouse is. No chart here: false.</summary>
      public bool IsInHitTest { get; set; }
      /// <summary>[NO-DRAW-OBJECTS] empty.</summary>
      public IDrawObjects DrawObjects => NoDrawObjects.Instance;
      public virtual void OnRenderTargetChanged() { }
      protected virtual void OnRender(NinjaTrader.Gui.Chart.ChartControl chartControl,
                                      NinjaTrader.Gui.Chart.ChartScale chartScale) { }

      public NinjaTrader.Gui.Chart.ChartBars   ChartBars   { get; set; }
      public NinjaTrader.Gui.Chart.ChartPanel  ChartPanel  { get; set; }
      public SharpDX.Direct2D1.RenderTarget    RenderTarget { get; set; }

      // chart scaling and selection; a backtest has no chart
      public double MinValue { get; set; }
      public double MaxValue { get; set; }
      public bool IsSelected { get; set; }
      public virtual void OnCalculateMinMax() { }
      protected virtual System.Windows.Point[] OnGetSelectionPoints(NinjaTrader.Gui.Chart.ChartControl chartControl,
                                                                    NinjaTrader.Gui.Chart.ChartScale chartScale) =>
         System.Array.Empty<System.Windows.Point>();
   }

   public abstract class StrategyRenderBase : NinjaTrader.NinjaScript.StrategyBase
   {
      /// <summary>The platform's StrategyRenderBase.IsEnabled (reflection: an auto property, get and set). Measured
      /// on market replays: False in every state, before and after CloseStrategy. What setting it does on
      /// the platform is not measured; here it changes nothing.</summary>
      public bool IsEnabled { get; set; }
      /// <summary>The platform's IsInHitTest (reflection: a bool, get and set, on StrategyRenderBase and
      /// IndicatorRenderBase): true while the chart asks the script where the mouse is. No chart here: false.</summary>
      public bool IsInHitTest { get; set; }
      /// <summary>[NO-DRAW-OBJECTS] empty.</summary>
      public IDrawObjects DrawObjects => NoDrawObjects.Instance;
      public virtual void OnRenderTargetChanged() { }
      protected virtual void OnRender(NinjaTrader.Gui.Chart.ChartControl chartControl,
                                      NinjaTrader.Gui.Chart.ChartScale chartScale) { }

      public NinjaTrader.Gui.Chart.ChartBars   ChartBars   { get; set; }
      public NinjaTrader.Gui.Chart.ChartPanel  ChartPanel  { get; set; }
      public SharpDX.Direct2D1.RenderTarget    RenderTarget { get; set; }

      // chart scaling and selection; a backtest has no chart
      public double MinValue { get; set; }
      public double MaxValue { get; set; }
      public bool IsSelected { get; set; }
      public virtual void OnCalculateMinMax() { }
      protected virtual System.Windows.Point[] OnGetSelectionPoints(NinjaTrader.Gui.Chart.ChartControl chartControl,
                                                                    NinjaTrader.Gui.Chart.ChartScale chartScale) =>
         System.Array.Empty<System.Windows.Point>();
   }

   public abstract class MarketAnalyzerColumnRenderBase : NinjaTrader.NinjaScript.MarketAnalyzerColumnBase { }
   public abstract class SuperDomColumnRenderBase       : NinjaTrader.NinjaScript.SuperDomColumnBase       { }
}
