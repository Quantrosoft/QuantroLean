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
// Ninja7Shim - what a NinjaTrader 7 script finds on its base class and NinjaTrader 8 does not have under that name.
// The NinjaTrader 7 layer lies on top of the NinjaShim (one assembly): the strategy and indicator classes of
// NinjaTrader 7 derive from the shim's, so orders, bars, sessions and stock indicators are the shim's own; these files
// are compiled in for NinjaTrader 7 scripts only (NinjaCorpus compile --platform nt7). The rules marked [NT7-...] come
// from NinjaTrader 7's help guide (support/helpGuides/nt7).
using System;
using System.Collections.Generic;
using System.Drawing;
using NinjaTrader.Cbi;
using NinjaTrader.Data;
using NinjaTrader.Gui.Chart;

namespace NinjaTrader.NinjaScript
{
   public abstract partial class NinjaScriptBase
   {
      /// <summary>The vendor's license check of NinjaTrader 7 (no callback): no license server here, a no-op.</summary>
      public void VendorLicense(string vendorName, string product, string vendorUrl, string vendorMail) { }

      // ---- Lifecycle ----------------------------------------------------------------------------------------------
      /// <summary>[NT7-INITIALIZE] NinjaTrader 7 calls Initialize() once at the start and OnStartUp() once after it,
      /// right before the first OnBarUpdate; OnTermination() at the end. Here: Configure, Historical, Terminated.</summary>
      protected virtual void Initialize() { }
      protected virtual void OnStartUp() { }
      protected virtual void OnTermination() { }
      public virtual void Dispose() { }

      protected bool InInitialize { get; private set; }

      /// <summary>What the layer does right after Initialize (the strategy's and the indicator's differ).</summary>
      internal virtual void AfterInitialize() { }
      /// <summary>What the layer does right before OnStartUp, with the bars in place.</summary>
      internal virtual void BeforeStartUp() { }

      internal void Nt7StateChange()
      {
         switch (State)
         {
            case State.SetDefaults:
               if (string.IsNullOrEmpty(Name)) Name = GetType().Name;
               break;
            case State.Configure:
               InInitialize = true;
               try { Initialize(); }
               finally { InInitialize = false; }
               AfterInitialize();
               break;
            case State.Historical:
               BeforeStartUp();
               OnStartUp();
               break;
            case State.Terminated:
               OnTermination();
               break;
         }
      }

      // ---- Settings -----------------------------------------------------------------------------------------------
      /// <summary>true (the default): OnBarUpdate on the close of a bar; false: on every tick.</summary>
      public bool CalculateOnBarClose
      {
         get => Calculate == Calculate.OnBarClose;
         set => Calculate = value ? Calculate.OnBarClose : Calculate.OnEachTick;
      }
      public bool Enabled { get; set; } = true;
      public bool CalculateOnBarCloseConfigurable { get; set; } = true;
      public bool AllowRemovalOfDrawObjects { get; set; }
      public bool MultiThreadSupport { get; set; }
      public bool ExcludeTradeHistoryInBacktest { get; set; }
      public long GetCurrentAskVolume(int barsInProgressIndex) => GetCurrentAskVolume();
      public long GetCurrentBidVolume(int barsInProgressIndex) => GetCurrentBidVolume();

      /// <summary>true on historical bars. The replay runs the days before its start as history.</summary>
      public bool Historical => State == State.Historical;
      public bool FirstTickOfBar => IsFirstTickOfBar;
      public bool ForceMaximumBarsLookBack256 { get; set; }
      public bool Overlay { get => IsOverlay; set => IsOverlay = value; }
      public bool AutoScale { get => IsAutoScale; set => IsAutoScale = value; }
      public bool PlotsConfigurable { get; set; } = true;
      public bool LinesConfigurable { get; set; } = true;
      public bool PriceTypeSupported { get; set; }
      public bool ChartOnly { get => IsChartOnly; set => IsChartOnly = value; }
      public bool DisplayInDataBoxOnly { get; set; }
      public bool HorizontalGridLines { get; set; } = true;
      public bool VerticalGridLines { get; set; } = true;
      public PriceType PriceType { get; set; } = PriceType.Close;
      public string[] InstrumentNames
      {
         get
         {
            var names = new string[BarsArray.Length];
            for (int i = 0; i < names.Length; i++) names[i] = BarsArray[i]?.Instrument?.FullName;
            return names;
         }
      }

      // script-wide values of a user's own (NinjaTrader 7: Variable0 to Variable9)
      public double Variable0 { get; set; }
      public double Variable1 { get; set; }
      public double Variable2 { get; set; }
      public double Variable3 { get; set; }
      public double Variable4 { get; set; }
      public double Variable5 { get; set; }
      public double Variable6 { get; set; }
      public double Variable7 { get; set; }
      public double Variable8 { get; set; }
      public double Variable9 { get; set; }

      // ---- Bar series ---------------------------------------------------------------------------------------------
      protected void Add(BarsPeriodType periodType, int value) => AddDataSeries(periodType, value);
      protected void Add(string instrumentName, BarsPeriodType periodType, int value)
         => AddDataSeries(instrumentName, periodType, value);
      protected void Add(string instrumentName, BarsPeriodType periodType, int value, MarketDataType marketDataType)
         => AddDataSeries(instrumentName, periodType, value, marketDataType);
      protected void Add(BarsPeriod period) => AddDataSeries(period);
      protected void Add(string instrumentName, BarsPeriod period) => AddDataSeries(instrumentName, period);

      public ISeries<double>[] Typicals => PerSeries(b => (b.High, b.Low, b.Close), (h, l, c) => (h + l + c) / 3.0, ref _typicals);
      public ISeries<double>[] Medians => PerSeries(b => (b.High, b.Low, b.Close), (h, l, c) => (h + l) / 2.0, ref _medians);
      public ISeries<double>[] Weighteds => PerSeries(b => (b.High, b.Low, b.Close), (h, l, c) => (h + l + 2.0 * c) / 4.0, ref _weighteds);
      private ISeries<double>[] _typicals, _medians, _weighteds;

      private ISeries<double>[] PerSeries(Func<Bars, (Series<double>, Series<double>, Series<double>)> of,
         Func<double, double, double, double> value, ref ISeries<double>[] cache)
      {
         if (cache != null && cache.Length == BarsArray.Length) return cache;
         cache = new ISeries<double>[BarsArray.Length];
         for (int i = 0; i < cache.Length; i++)
         {
            var (h, l, c) = of(BarsArray[i]);
            cache[i] = new ComputedSeries(ago => value(h[ago], l[ago], c[ago]), c);
         }
         return cache;
      }

      private sealed class ComputedSeries : Indicators.PriceSeries
      {
         internal ComputedSeries(Func<int, double> value, ISeries<double> like)
            : base(value, () => like.Count, like.IsValidDataPoint) { }
      }

      // ---- Output -------------------------------------------------------------------------------------------------
      protected void PrintWithTimeStamp(string message) => Print(Now + " " + message);
      protected void SendMail(string from, string to, string subject, string text) { }
      /// <summary>The platform's alert window; a backtest has none.</summary>
      protected void Alert(string id, Priority priority, string message, string soundLocation, int rearmSeconds,
         Color backColor, Color foreColor) { }
      protected void ResetAlerts() { }
      protected void ResetAlert(string id) { }

      // ---- Colours of the bars ([NT7-COLORS] kept per bar as the script sets them; nothing is drawn) ----------------
      private BarColors _backColors, _backColorsAll, _barColors, _outlineColors;
      private BarColors[] _plotColors;
      public BarColors BackColorSeries => _backColors ??= new BarColors(this);
      public BarColors BackColorAllSeries => _backColorsAll ??= new BarColors(this);
      public BarColors BarColorSeries => _barColors ??= new BarColors(this);
      public BarColors CandleOutlineColorSeries => _outlineColors ??= new BarColors(this);
      public Color BackColor { get => BackColorSeries[0]; set => BackColorSeries[0] = value; }
      public Color BackColorAll { get => BackColorAllSeries[0]; set => BackColorAllSeries[0] = value; }
      public Color BarColor { get => BarColorSeries[0]; set => BarColorSeries[0] = value; }
      public Color CandleOutlineColor { get => CandleOutlineColorSeries[0]; set => CandleOutlineColorSeries[0] = value; }
      public BarColors[] PlotColors
      {
         get
         {
            int n = Math.Max(1, Values?.Length ?? 0);
            if (_plotColors == null || _plotColors.Length < n)
            {
               var grown = new BarColors[n];
               for (int i = 0; i < n; i++)
                  grown[i] = _plotColors != null && i < _plotColors.Length ? _plotColors[i] : new BarColors(this);
               _plotColors = grown;
            }
            return _plotColors;
         }
      }

      // ---- Drawing: the object with its tag and place comes back, nothing is drawn ----------------------------------
      public DrawObject DrawAndrewsPitchfork(string tag, params object[] args) => new DrawObject("AndrewsPitchfork", tag, args);
      public DrawObject DrawArc(string tag, params object[] args) => new DrawObject("Arc", tag, args);
      public DrawObject DrawArrowDown(string tag, params object[] args) => new DrawObject("ArrowDown", tag, args);
      public DrawObject DrawArrowLine(string tag, params object[] args) => new DrawObject("ArrowLine", tag, args);
      public DrawObject DrawArrowUp(string tag, params object[] args) => new DrawObject("ArrowUp", tag, args);
      public DrawObject DrawDiamond(string tag, params object[] args) => new DrawObject("Diamond", tag, args);
      public DrawObject DrawDot(string tag, params object[] args) => new DrawObject("Dot", tag, args);
      public DrawObject DrawEllipse(string tag, params object[] args) => new DrawObject("Ellipse", tag, args);
      public DrawObject DrawExtendedLine(string tag, params object[] args) => new DrawObject("ExtendedLine", tag, args);
      public DrawObject DrawFibonacciCircle(string tag, params object[] args) => new DrawObject("FibonacciCircle", tag, args);
      public DrawObject DrawFibonacciExtensions(string tag, params object[] args) => new DrawObject("FibonacciExtensions", tag, args);
      public DrawObject DrawFibonacciRetracements(string tag, params object[] args) => new DrawObject("FibonacciRetracements", tag, args);
      public DrawObject DrawFibonacciTimeExtensions(string tag, params object[] args) => new DrawObject("FibonacciTimeExtensions", tag, args);
      public DrawObject DrawGannFan(string tag, params object[] args) => new DrawObject("GannFan", tag, args);
      public DrawObject DrawHorizontalLine(string tag, params object[] args) => new DrawObject("HorizontalLine", tag, args);
      public DrawObject DrawLine(string tag, params object[] args) => new DrawObject("Line", tag, args);
      public DrawObject DrawRay(string tag, params object[] args) => new DrawObject("Ray", tag, args);
      public DrawObject DrawRectangle(string tag, params object[] args) => new DrawObject("Rectangle", tag, args);
      public DrawObject DrawRegion(string tag, params object[] args) => new DrawObject("Region", tag, args);
      public DrawObject DrawRegressionChannel(string tag, params object[] args) => new DrawObject("RegressionChannel", tag, args);
      public DrawObject DrawRiskReward(string tag, params object[] args) => new DrawObject("RiskReward", tag, args);
      public DrawObject DrawRuler(string tag, params object[] args) => new DrawObject("Ruler", tag, args);
      public DrawObject DrawSquare(string tag, params object[] args) => new DrawObject("Square", tag, args);
      public DrawObject DrawText(string tag, params object[] args) => new DrawObject("Text", tag, args);
      public DrawObject DrawTextFixed(string tag, params object[] args) => new DrawObject("TextFixed", tag, args);
      public DrawObject DrawTrendChannel(string tag, params object[] args) => new DrawObject("TrendChannel", tag, args);
      public DrawObject DrawTriangle(string tag, params object[] args) => new DrawObject("Triangle", tag, args);
      public DrawObject DrawTriangleDown(string tag, params object[] args) => new DrawObject("TriangleDown", tag, args);
      public DrawObject DrawTriangleUp(string tag, params object[] args) => new DrawObject("TriangleUp", tag, args);
      public DrawObject DrawVerticalLine(string tag, params object[] args) => new DrawObject("VerticalLine", tag, args);
   }

   /// <summary>[NT7-COLORS] One colour per bar, Color.Empty where the script set none.</summary>
   public sealed class BarColors
   {
      private readonly NinjaScriptBase _owner;
      private readonly Dictionary<int, Color> _set = new Dictionary<int, Color>();
      internal BarColors(NinjaScriptBase owner) { _owner = owner; }
      public Color this[int barsAgo]
      {
         get => _set.TryGetValue(_owner.CurrentBar - barsAgo, out var c) ? c : Color.Empty;
         set => _set[_owner.CurrentBar - barsAgo] = value;
      }
      public void Set(Color color) => this[0] = color;
      public void Set(int barsAgo, Color color) => this[barsAgo] = color;
      public void Reset() => _set.Remove(_owner.CurrentBar);
   }
}
