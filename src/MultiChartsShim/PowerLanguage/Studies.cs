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
using QuantroLean.MultiChartsShim;

namespace PowerLanguage
{
   public interface IStudy
   {
      IInstrument Bars { get; }
   }

   public interface IStudyControl : IStudy { }

   public struct MouseClickArgs
   {
      public ChartPoint point;
      public int bar_number;
      public System.Windows.Forms.Keys keys;
      public System.Windows.Forms.MouseButtons buttons;
      public int data_number;
   }

   /// <summary>The base of studies and functions: the API a strategy reads (bars, position, environment) and its
   /// life cycle (Create, StartCalc, StopCalc, Destroy). CalcBar is the derived class's: void for a signal or indicator,
   /// the value for a function.</summary>
   public abstract class CStudyControl : IStudyControl
   {
      private readonly McEngine _engine;
      private readonly McInstrument _bars;
      private readonly Drawings _drawings = new Drawings();

      protected CStudyControl(object ctx)
      {
         if (ctx is McEngine engine)
            _engine = engine;
         else if (ctx is CStudyControl owner)
         {
            _engine = owner._engine;
            McOwner = owner;
            _engine?.RegisterFunction(this);
         }
         else
            throw new ArgumentException("[MCSHIM] a study is made by the engine, a function with its owner study.");
         _bars = new McInstrument(this);
         Output = new McOutput(this);
         ExpertCommentary = Output;
      }

      internal McEngine McEngine => _engine;
      internal CStudyControl McOwner { get; }
      internal int McBarIndex => _engine?.BarIndex ?? -1;
      internal void McCheckBarsBack(int barsAgo) => _engine?.CheckBarsBack(barsAgo);

      // ------------------------------------------------------------------------------------------ life cycle

      protected virtual void Create() { }
      protected virtual void StartCalc() { }
      protected virtual void StopCalc() { }
      protected virtual void Destroy() { }
      protected virtual void OnRecalcLastBarAfterEvent() { }
      protected virtual void OnMouseEvent(MouseClickArgs arg) { }
      protected virtual void OnBrokerStategyOrderFilled(bool is_buy, int quantity, double avg_fill_price) { }
      protected virtual void OnBrokerPositionChange() { }
      protected virtual void OnOrderRejected(IOrderObject order) { }

      internal void McCreate() => Create();
      internal void McStartCalc() => StartCalc();
      internal void McStopCalc() => StopCalc();
      internal virtual void McCalcBar() { }
      internal virtual void McEnsureCalculated() { }

      // ------------------------------------------------------------------------------------------ data

      public IInstrument Bars => _bars;
      public IInstrument BarsOfData(int dataStream)
      {
         McRequireDataStream(dataStream);
         return _bars;
      }

      /// <summary>Data stream 1 is the study's own bars; a further one stops the run with a named error.</summary>
      internal static void McRequireDataStream(int dataStream)
      {
         if (dataStream <= 1)
            return;
         throw new NotSupportedException(string.Format(CultureInfo.InvariantCulture,
            "[MCSHIM] data stream {0}: the chart's further data series are not part of the strategy's source; the run has data 1 only.",
            dataStream));
      }

      public IExecInfo ExecInfo => new McExecInfo(_engine);
      public IEnvironment Environment { get; } = new McEnvironment();
      public IOutput Output { get; }
      public IOutput ExpertCommentary { get; }
      public IExecControl ExecControl { get; } = new McExecControl();
      public ITrendLineContainer DrwTrendLine => _drawings;
      public ITextContainer DrwText => _drawings;
      public IArrowContainer DrwArrow => _drawings;
      public IRectangleContainer DrwRectangle => _drawings;
      public string Name => GetType().Name;
      public int MaxBarsBack => _engine.MaxBarsBack;

      // ------------------------------------------------------------------------------------------ strategy

      public IOrderCreator OrderCreator => new McOrderCreator(_engine);
      public IStrategyPerformance StrategyInfo => new McStrategyInfo(_engine);
      public IMarketPosition CurrentPosition => _engine.PositionAgo(0);
      /// <summary>The strategy's position in contracts: positive long, negative short, 0 flat (the corpus compares it
      /// with 0 and with its value of an earlier bar).</summary>
      public int PositionSide => _engine.MarketPosition;
      public IROList<IMarketPosition> Positions =>
         new ROList<IMarketPosition>(Enumerable.Range(0, _engine.Positions.Count + 1)
            .Select(i => (IMarketPosition)_engine.PositionAgo(i)).Where(p => p != null).ToList());

      /// <summary>How special order amounts count: per contract or for the whole position.</summary>
      public ESpecOrdersMode CurSpecOrdersMode
      {
         get => _engine.SpecMode;
         set => _engine.SpecMode = value;
      }

      protected void GenerateStopLoss(double amount) => _engine.Special.StopLoss = amount;
      protected void GenerateStopLossPt(double points) => _engine.Special.StopLossPt = points;
      protected void GenerateProfitTarget(double amount) => _engine.Special.ProfitTarget = amount;
      protected void GenerateProfitTargetPt(double points) => _engine.Special.ProfitTargetPt = points;
      protected void GenerateBreakEven(double amount) => _engine.Special.BreakEven = amount;
      protected void GenerateDollarTrailing(double amount) => _engine.Special.DollarTrailing = amount;
      protected void GeneratePercentTrailing(double amount, double percentage)
      {
         _engine.Special.PercentTrailingAmount = amount;
         _engine.Special.PercentTrailingPct = percentage;
      }
      protected void GeneratePercentTrailingPt(double points, double percentage)
      {
         _engine.Special.PercentTrailingPtAmount = points;
         _engine.Special.PercentTrailingPtPct = percentage;
      }
      protected void GenerateExitOnClose() => _engine.Special.ExitOnClose = true;
   }

   /// <summary>A strategy's signal.</summary>
   public abstract class SignalObject : CStudyControl
   {
      protected SignalObject(object ctx) : base(ctx) { }

      /// <summary>The value an optimization ranks this run by (kept, not used by a backtest).</summary>
      public double CustomFitnessValue { get; set; }
      /// <summary>The strategy's initial capital (the run's starting cash).</summary>
      public double InitialCapital => McEngine.Settings.InitialCapital;
      /// <summary>Closed profit of the strategy so far.</summary>
      public double NetProfit => StrategyInfo.NetProfit;

      /// <summary>[BROKER-SYNC] An order to the broker outside the strategy's orders, for auto trading in real time (the
      /// corpus calls it only when IsRealTimeCalc and IsAutoTradingMode, both false in a backtest). Reached in a
      /// backtest it stops the run with a named error.</summary>
      public void GenerateATMarketOrder(bool buy, bool entry, int lots) =>
         throw new NotSupportedException("[MCSHIM] GenerateATMarketOrder: an order to the broker in real-time auto trading; a backtest has no broker.");

      /// <summary>[BROKER-SYNC] Sets the strategy position to the broker's in real-time auto trading. Reached in a
      /// backtest it stops the run with a named error.</summary>
      public void ChangeMarketPosition(int mpDelta, double fillPrice, string name = "") =>
         throw new NotSupportedException("[MCSHIM] ChangeMarketPosition: the position synchronisation of real-time auto trading; a backtest has no broker.");

      protected virtual void CalcBar() { }
      internal override void McCalcBar() => CalcBar();
   }

   /// <summary>An indicator: its plots are kept, they do not trade.</summary>
   public abstract class IndicatorObject : CStudyControl
   {
      protected IndicatorObject(object ctx) : base(ctx) { }

      protected virtual void CalcBar() { }
      internal override void McCalcBar() => CalcBar();

      protected IPlotObject AddPlot() => new PlotObject(this, "Plot");
      protected IPlotObject AddPlot(PlotAttributes info) => new PlotObject(this, info?.Name ?? "Plot");
   }

   /// <summary>A function calculated on every bar the study is calculated (when it is not read on a bar, after the
   /// study's CalcBar), its values kept per bar.</summary>
   public abstract class FunctionSeries<T> : CStudyControl, ISeries<T>
   {
      private readonly List<T> _values = new List<T>();
      private readonly List<bool> _done = new List<bool>();
      private bool _calculating;

      protected FunctionSeries(CStudyControl ctx) : base(ctx) { }
      /// <summary>A function on data stream `dataStream` of its owner (the corpus' own functions are written
      /// `: base(master, ds)`); data stream 1 is the owner's bars.</summary>
      protected FunctionSeries(CStudyControl ctx, int dataStream) : base(ctx) { McRequireDataStream(dataStream); }

      protected abstract T CalcBar();

      private void EnsureBar()
      {
         var bar = McBarIndex;
         if (bar < 0)
            throw new InvalidOperationException("[MCSHIM] a function was read before the first bar.");
         McEngine.EnsureStarted(this);
         while (_values.Count <= bar)
         {
            _values.Add(default(T));
            _done.Add(false);
         }
         if (_done[bar] || _calculating)
            return;
         _calculating = true;
         try
         {
            _values[bar] = CalcBar();
            _done[bar] = true;
         }
         finally
         {
            _calculating = false;
         }
      }

      internal override void McEnsureCalculated() => EnsureBar();

      public T Value
      {
         get { EnsureBar(); return _values[McBarIndex]; }
      }

      public T this[int barsAgo]
      {
         get
         {
            EnsureBar();
            McCheckBarsBack(barsAgo);
            var i = McBarIndex - barsAgo;
            return i < 0 || i >= _values.Count ? default(T) : _values[i];
         }
      }

      public T Call()
      {
         EnsureBar();
         return _values[McBarIndex];
      }
   }

   /// <summary>A function calculated when it is read.</summary>
   public abstract class FunctionSimple<T> : CStudyControl
   {
      protected FunctionSimple(CStudyControl ctx) : base(ctx) { }
      /// <summary>A function on data stream `dataStream` of its owner; data stream 1 is the owner's bars.</summary>
      protected FunctionSimple(CStudyControl ctx, int dataStream) : base(ctx) { McRequireDataStream(dataStream); }

      protected abstract T CalcBar();

      public T Value => Call();
      public T this[int barsAgo] => barsAgo == 0 ? Call()
         : throw new NotSupportedException("[MCSHIM] a simple function has no history; read [0].");

      public T Call()
      {
         McEngine.EnsureStarted(this);
         return CalcBar();
      }
   }

   // ---------------------------------------------------------------------------------------------- implementations

   internal sealed class McOrderCreator : IOrderCreator
   {
      private readonly McEngine _engine;
      public McOrderCreator(McEngine engine) { _engine = engine; }
      public IOrderMarket MarketNextBar(SOrderParameters p) => _engine.CreateOrder(OrderKind.MarketNextBar, p);
      public IOrderMarket MarketThisBar(SOrderParameters p) => _engine.CreateOrder(OrderKind.MarketThisBar, p);
      public IOrderPriced Limit(SOrderParameters p) => _engine.CreateOrder(OrderKind.Limit, p);
      public IOrderPriced Stop(SOrderParameters p) => _engine.CreateOrder(OrderKind.Stop, p);
      public IOrderStopLimit StopLimit(SOrderParameters p) => _engine.CreateOrder(OrderKind.StopLimit, p);
   }

   internal sealed class McStrategyInfo : IStrategyPerformance
   {
      private readonly McEngine _e;
      public McStrategyInfo(McEngine engine) { _e = engine; }
      public int MarketPosition => _e.MarketPosition;
      public double AvgEntryPrice => _e.AvgEntryPrice;
      // [AT-BROKER] a backtest has no broker of its own: the broker holds the strategy's position
      public int MarketPositionAtBroker => _e.MarketPosition;
      public double AvgEntryPriceAtBroker => _e.AvgEntryPrice;
      public int MarketPositionAtBrokerForTheStrategy => _e.MarketPosition;
      public double AvgEntryPriceAtBrokerForTheStrategy => _e.AvgEntryPrice;
      public double ClosedEquity => _e.ClosedEquity;
      public double OpenEquity => _e.ClosedEquity + _e.OpenProfit;
      public double NetProfit => _e.ClosedEquity;
      public double GrossProfit => _e.GrossProfit;
      public double GrossLoss => _e.GrossLoss;
      public int TotalTrades => _e.TotalTrades;
      public int NumWinTrades => _e.WinTrades;
      public int NumLossTrades => _e.LossTrades;
      public double MaxDrawDown => _e.MaxDrawDown;
      public string[] Signals => new string[0];
   }

   internal sealed class McExecInfo : IExecInfo
   {
      private readonly McEngine _e;
      public McExecInfo(McEngine engine) { _e = engine; }
      public int MaxBarsBack { get => _e.MaxBarsBack; set { } }   // [MBB-SET] no effect for a signal
      public int BaseDataNumber => 1;
   }

   internal sealed class McEnvironment : IEnvironment
   {
      // a backtest: no real-time calculation, no automated trading, calculated on a chart
      public bool IsRealTimeCalc => false;
      public bool IsAutoTradingMode => false;
      public bool Optimizing => false;
      public bool OrderConfirmationRequired => false;
      public bool IOGEnabled => false;
      public EApplicationCode ApplicationCode => EApplicationCode.Charting;
      public CalculationReason CalcReason => CalculationReason.Default;
      public DateTime RightScreenTime => DateTime.MaxValue;
      public DateTime LeftScreenTime => DateTime.MinValue;
      public double HighestScaleValue => double.MaxValue;
      public double LowestScaleValue => double.MinValue;
      public IntPtr ChartWindowHWND => IntPtr.Zero;
   }

   internal sealed class McExecControl : IExecControl
   {
      // a timer recalculation needs real time: a backtest never fires it
      public void RecalcLastBarAfter(TimeSpan interval) { }
      public void Recalculate() { }
   }

   internal sealed class McOutput : IOutput
   {
      private readonly CStudyControl _owner;
      private readonly StringBuilder _line = new StringBuilder();
      public McOutput(CStudyControl owner) { _owner = owner; }

      private static string Format(string format, object[] args)
      {
         if (format == null)
            return "";
         return args == null || args.Length == 0 ? format : string.Format(CultureInfo.InvariantCulture, format, args);
      }

      public void Write(string format, params object[] args) => _line.Append(Format(format, args));

      public void WriteLine(string format, params object[] args)
      {
         _line.Append(Format(format, args));
         WriteLine();
      }

      public void WriteLine()
      {
         _owner.McEngine?.Print(_line.ToString());
         _line.Clear();
      }

      public void Clear() { }
   }

   internal sealed class McInstrumentSettings : IInstrumentSettings
   {
      private readonly McSettings _s;
      public McInstrumentSettings(McSettings settings) { _s = settings; }
      public string Name => _s.SymbolName;
      public string Description => _s.SymbolName;
      public string DataFeed => "QuantroLean";
      public string Exchange => "";
      public double MinMove => _s.MinMove;
      public double PriceScale => _s.PriceScale;
      public double BigPointValue => _s.BigPointValue;
      public double PointValue => _s.BigPointValue * _s.MinMove / _s.PriceScale;
      public Resolution Resolution => new Resolution(_s.ResolutionType, _s.ResolutionSize);
      public string ASymbolInfo2 => _s.SymbolName;
      public DateTime TimeZone => DateTime.MinValue;
   }

   /// <summary>The bars of data 1, as the study sees them at its current bar.</summary>
   internal sealed class McInstrument : IInstrument
   {
      private readonly CStudyControl _owner;

      public McInstrument(CStudyControl owner)
      {
         _owner = owner;
         Open = new SeriesExpression<double>(i => Bar(i).Open);
         High = new SeriesExpression<double>(i => Bar(i).High);
         Low = new SeriesExpression<double>(i => Bar(i).Low);
         Close = new SeriesExpression<double>(i => Bar(i).Close);
         Time = new SeriesExpression<DateTime>(i => Bar(i).Time);
         Volume = new SeriesExpression<double>(i => Bar(i).Volume);
         Ticks = new SeriesExpression<double>(i => Bar(i).Ticks);
         UpTicks = new SeriesExpression<double>(i => Bar(i).UpTicks);
         DownTicks = new SeriesExpression<double>(i => Bar(i).DownTicks);
         OpenInt = new SeriesExpression<double>(i => { Bar(i); return 0; });
      }

      private McEngine E => _owner.McEngine;

      private McBar Bar(int barsAgo)
      {
         if (barsAgo < 0)
            throw new ArgumentOutOfRangeException(nameof(barsAgo), "[MCSHIM] the bars have no future values.");
         var e = E;
         var index = e.BarIndex >= 0 ? e.BarIndex : e.StartCalcBar;   // [START-CALC-AT-FIRST-BAR]
         if (index < 0)
            throw new InvalidOperationException("[MCSHIM] the bars were read before the first bar.");
         e.CheckBarsBack(barsAgo);
         var i = index - barsAgo;
         if (i < 0)
            throw new InvalidOperationException(string.Format(CultureInfo.InvariantCulture,
               "[MCSHIM] bar {0} back does not exist (bar {1}).", barsAgo, index));
         return e.Bars[i];
      }

      public ISeries<double> Open { get; }
      public ISeries<double> High { get; }
      public ISeries<double> Low { get; }
      public ISeries<double> Close { get; }
      public ISeries<DateTime> Time { get; }
      public ISeries<double> Volume { get; }
      public ISeries<double> Ticks { get; }
      public ISeries<double> UpTicks { get; }
      public ISeries<double> DownTicks { get; }
      public ISeries<double> OpenInt { get; }
      public double OpenValue => Bar(0).Open;
      public double HighValue => Bar(0).High;
      public double LowValue => Bar(0).Low;
      public double CloseValue => Bar(0).Close;
      public DateTime TimeValue => Bar(0).Time;
      public double VolumeValue => Bar(0).Volume;
      public double TicksValue => Bar(0).Ticks;
      public int CurrentBar => E.BarIndex - E.MaxBarsBack + 1;
      public int CurrentBarAbsolute() => E.BarIndex;
      public EBarState Status => EBarState.Close;
      public bool LastBarOnChart => E.IsLastBar(E.BarIndex);
      public bool LastBarInSession => Bar(0).LastInSession;
      public double Point => E.Settings.MinMove / E.Settings.PriceScale;
      public IInstrumentSettings Info => new McInstrumentSettings(E.Settings);
      public DateTime BarUpdateTime => Bar(0).Time;
      public long TickIDValue => (long)Bar(0).Ticks;
      public int FullSymbolData => E.BarsProcessed;

      /// <summary>[CALC-AT-OPEN-NEXT-BAR] the open of the bar after the current one, known when the strategy is
      /// calculated at that open.</summary>
      public double OpenNextBar() => E.NextBarOpen();
      public DateTime TimeNextBar() => E.NextBarTime();
   }
}
