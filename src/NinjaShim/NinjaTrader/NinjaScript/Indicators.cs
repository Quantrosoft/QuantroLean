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
using NinjaTrader.Data;

namespace NinjaTrader.NinjaScript.Indicators
{
   public partial class Indicator : NinjaTrader.Gui.NinjaScript.IndicatorRenderBase, IAnchorableSeries
   {
      public new Series<double> Value => Values[0];

      private ISeries<double> _input;
      public override ISeries<double> Input { get => _input ?? Close; set => _input = value; }

      // Used by auto-gen trailer cache lookups: returns true when this cached
      // indicator instance was created with the same input series.
      public bool EqualsInput(ISeries<double> input) => object.ReferenceEquals(Input, input);

      public double this[int barsAgo] { get { EnsureUpdated(); ThrowIfErrorTerminated(barsAgo); return Value != null ? Value[barsAgo] : 0; } }

      /// <summary>[INDICATOR-ERROR-TERMINATES] the bar whose OnBarUpdate threw, -1 while none did. Measured on a market
      /// replay (real time): an indicator a strategy made in DataLoaded threw on its bar 30; the platform logged "Error on
      /// calling 'OnBarUpdate' method on bar 30", the indicator never computed again (CurrentBar -1, State Finalized), the
      /// strategy was not disabled and ran to the last bar; its read of the indicator on that bar 30 gave 0, every read
      /// from bar 31 on threw ArgumentOutOfRangeException "'barsAgo' needed to be between 0 and -1 but was 0". Before, the
      /// shim logged the error and computed the indicator on the next bar again.</summary>
      internal int _errorBar = -1;

      /// <summary>[INDICATOR-ERROR-TERMINATES] a read of an indicator stopped by an error: allowed on the bar of the
      /// error (the slot that bar left), throws from the next bar of its host series on.</summary>
      internal void ThrowIfErrorTerminated(int barsAgo)
      {
         if (_errorBar < 0) return;
         int now = (CurrentBars != null && _hostIdx >= 0 && _hostIdx < CurrentBars.Length) ? CurrentBars[_hostIdx] : _errorBar;
         if (now > _errorBar)
            throw new System.ArgumentOutOfRangeException(nameof(barsAgo), barsAgo,
               $"[SHIM][INDICATOR-ERROR-TERMINATES] '{Name}' stopped after an error on its bar {_errorBar}: " +
               $"'barsAgo' needed to be between 0 and -1 but was {barsAgo}");
      }

      private void StopOnError(string hook)
      {
         if (_runtime == null || !_runtime.TerminateOnError || _errorBar >= 0) return;
         _errorBar = _lastDrivenBar;
         _runtime.WriteLine?.Invoke($"[SHIM][INDICATOR-ERROR-TERMINATES] {Name}: error in {hook} on its bar {_errorBar}, "
                                    + "the indicator computes no more; reading it from the next bar throws");
         CurrentBar = -1;
         State = State.Finalized;
      }

      // NT8 indicators do `Update()` to force a recomputation on the current bar.
      public void Update() => EnsureUpdated();
      /// <summary>The platform's form that brings one series of the indicator up to a bar (scripts call it with the tick
      /// series before they read a cumulative delta); here every series is up to date with the update.</summary>
      public void Update(int idx, int bip) => EnsureUpdated();

      public override bool IsValidDataPoint(int barsAgo) { EnsureUpdated(); return base.IsValidDataPoint(barsAgo); }
      public override bool IsValidDataPointAt(int barIndex) { EnsureUpdated(); return base.IsValidDataPointAt(barIndex); }

      /// <summary>[BARS-REQUIRED-TO-PLOT] 20 unless the script assigns it, measured on a replay of the platform: the stock
      /// SMA and EMA (which do not assign it) read 20 in DataLoaded, Historical, Realtime and on their first bars, made by
      /// a strategy or added with AddChartIndicator. Scripts guard with `CurrentBar &lt; BarsRequiredToPlot`.</summary>
      public int BarsRequiredToPlot { get; set; } = 20;

      // `Lines` lives on the script base class ([SCRIPT-LINES], Core.cs), filled by AddLine.
      // `Plots` lives on IndicatorBase — ONE collection for both views
      // (see BaseClasses.cs). A second one here would be
      // exactly the duplication that made NT8's export run into nothing.

      protected override int Bip => _hostIdx >= 0 && _hostIdx < BarsArray.Length ? _hostIdx : 0;

      // ---- Lazy per-bar hosting (set by ShimRuntime.RegisterHostedIndicator) ----
      internal int _hostIdx;

      /// <summary>Index of the bar series this hosted indicator runs on (0 = primary), as resolved by
      /// ShimRuntime.RegisterHostedIndicator from its Input; -1 when it could not be resolved. Lets code outside
      /// the shim key the per-series events of ShimRuntime (SeriesTickConsolidated, SeriesBarClosed,
      /// SeriesTickDispatched) to the indicator's own series.</summary>
      public int HostSeriesIndex => _hostIdx;

      internal int _lastDrivenBar = -1;
      private bool _driving;

      // [CATCHUP-ANCHOR-INDICATOR] An indicator that is the input of another one which catches up (created during
      // the run, e.g. EMA(E1) inside an indicator's OnBarUpdate) is read at the bar the other one computes, as on
      // the platform: barsAgo counts from the bar being processed. Before, only price series took the anchor, so
      // the consumer read the input's current value for every past bar (the corpus TillsonT3 differed in its first
      // 95 bars). The input is brought up to date once, then its series are anchored; it does not compute while
      // anchored. An anchor past its last computed bar is not set (the read stays at its head).
      private int _anchoredAt = -1;
      int IAnchorableSeries.AnchorIndex => _anchoredAt;
      void IAnchorableSeries.SetAnchor(int absIndex)
      {
         if (_anchoredAt < 0) EnsureUpdated();
         if (Values == null || Values.Length == 0 || Values[0] == null || absIndex < 0 || absIndex > Values[0].Count - 1)
         {
            ((IAnchorableSeries)this).ClearAnchor();
            return;
         }
         _anchoredAt = absIndex;
         for (int i = 0; i < Values.Length; i++) Values[i]?.SetAnchor(absIndex);
         for (int i = 0; i < _ownedSeries.Count; i++) (_ownedSeries[i] as IAnchorableSeries)?.SetAnchor(absIndex);
      }
      void IAnchorableSeries.ClearAnchor()
      {
         if (_anchoredAt < 0) return;
         _anchoredAt = -1;
         for (int i = 0; i < Values.Length; i++) Values[i]?.ClearAnchor();
         for (int i = 0; i < _ownedSeries.Count; i++) (_ownedSeries[i] as IAnchorableSeries)?.ClearAnchor();
      }
      internal readonly System.Collections.Generic.List<IAdvanceableSeries> _ownedSeries
         = new System.Collections.Generic.List<IAdvanceableSeries>();

      // Advance this indicator to CurrentBars[_hostIdx] (its host series' bar
      // count), running OnBarUpdate once per new bar. Triggered lazily on value
      // access — mirrors NT8's on-demand indicator update. Each bar appends a
      // fresh (invalid) slot to every Values plot; OnBarUpdate overwrites
      // Values[i][0] for the plots it computes, marking them valid.
      // ---- Indicator probe -------------------------------------------------
      // OFF by default. Switched on via the environment variable
      //     NINJASHIM_TRACE_INDI=<TypeName>[,<TypeName>...]
      // it writes, for the first bars of each indicator, WHAT it sees and what
      // it makes of it. Reason: an indicator that computes without an exception but never
      // delivers a signal cannot be told apart (empty input or wrong maths) without
      // its numbers.
      private static readonly string[] _traceIndi =
         (System.Environment.GetEnvironmentVariable("NINJASHIM_TRACE_INDI") ?? "")
            .Split(new[] { ',' }, System.StringSplitOptions.RemoveEmptyEntries);
      private int _traced;

      private void TraceBar()
      {
         if (_traceIndi.Length == 0 || _traced >= 40) return;
         string me = GetType().Name;
         bool hit = false;
         foreach (var t in _traceIndi) if (me == t.Trim()) { hit = true; break; }
         if (!hit) return;
         _traced++;
         double i0 = 0, iP = 0, v0 = 0, v1 = 0, p1 = 0;
         int icnt = 0, p1cnt = -1;
         try { icnt = Input != null ? Input.Count : -1; } catch { icnt = -2; }
         try { i0 = Input[0]; } catch { i0 = double.NaN; }
         try { iP = Input[System.Math.Min(2, System.Math.Max(icnt - 1, 0))]; } catch { iP = double.NaN; }
         try { v0 = Value[0]; } catch { v0 = double.NaN; }
         try { v1 = CurrentBar > 0 ? Value[1] : double.NaN; } catch { v1 = double.NaN; }
         try { p1cnt = Values != null && Values.Length > 1 && Values[1] != null ? Values[1].Count : -1; } catch { p1cnt = -2; }
         try { p1 = Values != null && Values.Length > 1 ? Values[1][0] : double.NaN; } catch { p1 = double.NaN; }
         // Print the [FORMING-BLIND] decision values too: without them the probe
         // does not show whether the drive ran clamped and anchored.
         var _tbHost = (BarsArray != null && _hostIdx >= 0 && _hostIdx < BarsArray.Length)
                       ? BarsArray[_hostIdx] : null;
         _runtime?.WriteLine?.Invoke(
            $"[SHIM][SONDE][{me}] bar={CurrentBar} hostIdx={_hostIdx} " +
            $"inCount={icnt} in[0]={i0:F2} in[back]={iP:F2} val[0]={v0:F2} val[1]={v1:F2} " +
            $"plot1[0]={p1:F2} plot1.Count={p1cnt} calc={Calculate} " +
            $"hostBars={(_tbHost == null ? "null" : "ok")} forming={_tbHost?.FormingSlotMirrored.ToString() ?? "?"}");
      }

      internal void EnsureUpdated()
      {
         // [COUNT-IF] an indicator catching up inside a CountIf condition computes on its own bars, unshifted
         int shift = SeriesReadShift.Current;
         if (shift == 0) { EnsureUpdatedCore(); return; }
         SeriesReadShift.Current = 0;
         try { EnsureUpdatedCore(); }
         finally { SeriesReadShift.Current = shift; }
      }

      /// <summary>[INPUT-NOT-READY] The bars this indicator's input can give now. Count of an indicator is the bar count
      /// of its host series ([INDICATOR-COUNT]), also when it cannot compute yet because its own input is a series
      /// another indicator fills in its OnBarUpdate and that one has not run on this bar. The per-bar pass over all
      /// hosted indicators (DriveHostedIndicators, in the order they were made) reaches such children before their
      /// parent: in Parent { TEMA(ownSeries, n) } the first EMA waited (no value in ownSeries), the second one - input:
      /// the first EMA, Count 1 - ran, read a value that was not there and was stopped for the rest of the run
      /// ([INDICATOR-ERROR-TERMINATES]). On the platform a hosted indicator runs when it is read ([PLOT-READ-UPDATES]),
      /// here the parent's read brings the children up to date after it wrote its series.</summary>
      private int InputBars()
      {
         var input = Input;
         if (input == null) return int.MaxValue;
         if (input is Series<double> own && own._ownerIndicator != null) return own.OwnCount;
         int count = input.Count;
         if (input is Indicator source && source._runtime != null && !source._driving)
         {
            int computed = source.Value != null ? source.Value.OwnCount : 0;
            count = System.Math.Max(computed, System.Math.Min(count, source.InputBars()));
         }
         return count;
      }

      private void EnsureUpdatedCore()
      {
         if (_runtime == null || _driving || _anchoredAt >= 0 || _errorBar >= 0) return;   // [INDICATOR-ERROR-TERMINATES]
         int target = (CurrentBars != null && _hostIdx >= 0 && _hostIdx < CurrentBars.Length)
                        ? CurrentBars[_hostIdx] : CurrentBar;
         if (_runtime.DriveIndicatorInputFirst && Input is Indicator inputIndicator)
            inputIndicator.EnsureUpdated();
         int inputBars = InputBars();
         if (inputBars - 1 < target) target = inputBars - 1;
         // [NESTED-CATCHUP] an input another indicator's catch-up holds at a past bar (this one is read from inside
         // that catch-up): compute up to that bar only, as the reader is at that bar; after the drive the input gets
         // that anchor back instead of losing it (before, the reader then read the input's last bar for the rest of
         // its bar).
         var inputAnchorable = Input as IAnchorableSeries;
         int inputAnchor = inputAnchorable?.AnchorIndex ?? -1;
         if (inputAnchor >= 0 && inputAnchor < target)
            target = inputAnchor;
         var hostBars = (BarsArray != null && _hostIdx >= 0 && _hostIdx < BarsArray.Length)
                        ? BarsArray[_hostIdx] : null;
         bool followStrategy = _runtime != null && _runtime.FormingViewForAllHosted;
         if (followStrategy && Calculate != NinjaTrader.NinjaScript.Calculate.OnEachTick)
            Calculate = NinjaTrader.NinjaScript.Calculate.OnEachTick;
         bool formingBlind = hostBars != null && hostBars.FormingSlotMirrored
                             && Calculate != NinjaTrader.NinjaScript.Calculate.OnEachTick
                             && !followStrategy;
         if (formingBlind && target > hostBars.Count - 2)
            target = hostBars.Count - 2;
         // [CATCHUP-HOST-ANCHOR] the host bars' Open/High/Low/Close/Volume/Time are held at the bar being computed
         // during every drive, not only the input: a catch-up over past bars read High[0] / Low[0] (and Typical /
         // Median / Weighted, which are made of them) of the last bar. Check (LateHostCheck: one indicator made in
         // DataLoaded, the same one first on bar 300): High - Low equal on 15 of 301 bars, SMA(Typical, 14) on 0 of
         // 301 and then on 0 of 97163 later bars (its running sum kept the wrong values), CCI(14) on 1 of 301 and 0
         // later, ATR(5) on 0 of 301. An outer catch-up holding the host bars at a past bar limits the target to that
         // bar, as for the input above; after the drive the host bars get their anchor back.
         int hostAnchor = hostBars != null ? ((IAnchorableSeries)hostBars.Close).AnchorIndex : -1;
         if (hostAnchor >= 0 && hostAnchor < target)
            target = hostAnchor;
         bool needDrive = _lastDrivenBar < target;
         if (_formingSlot && (needDrive || !formingBlind))
         {
            for (int i = 0; i < Values.Length; i++) Values[i]?.RemoveFormingSlot();
            for (int i = 0; i < _ownedSeries.Count; i++) _ownedSeries[i].RemoveFormingSlot();
            _formingSlot = false;
         }
         if (!needDrive)
         {
            if (formingBlind && !_formingSlot && _lastDrivenBar == hostBars.Count - 2)
            {
               for (int i = 0; i < Values.Length; i++) Values[i]?.AppendFormingSlot();
               for (int i = 0; i < _ownedSeries.Count; i++) _ownedSeries[i].AppendFormingSlot();
               _formingSlot = true;
            }
            if (followStrategy && hostBars != null && hostBars.FormingSlotMirrored
                && _lastDrivenBar == hostBars.Count - 1 && _lastDrivenBar >= 0)
            {
               _driving = true;
               var anchorableRedrive = Input as IAnchorableSeries;
               try
               {
                  BarsInProgress = 0;
                  CurrentBar     = _lastDrivenBar;
                  anchorableRedrive?.SetAnchor(_lastDrivenBar);
                  IsFirstTickOfBar = false;   // [HOSTED-CALCULATE-VISIBLE] a later tick of the same bar
                  try { OnBarUpdate(); }
                  catch (System.Exception ex)
                  {
                     _runtime?.LogShimError(this, "Indicator.OnBarUpdate(forming re-drive)", ex);
                     StopOnError("OnBarUpdate");   // [INDICATOR-ERROR-TERMINATES]
                  }
               }
               finally
               {
                  if (inputAnchor >= 0) anchorableRedrive?.SetAnchor(inputAnchor);   // [NESTED-CATCHUP]
                  else anchorableRedrive?.ClearAnchor();
                  _driving = false;
               }
            }
            return;
         }
         _driving = true;
         try
         {
            var anchorable = Input as IAnchorableSeries;
            try
            {
               while (_lastDrivenBar < target)
               {
                  _lastDrivenBar++;
                  for (int i = 0; i < Values.Length; i++) Values[i]?.AppendDefault();
                  for (int i = 0; i < _ownedSeries.Count; i++) _ownedSeries[i].AppendDefault();
                  // NT8 view of the indicator: ITS series is index 0 (the binding
                  // to the series sits in `Bip`, see above). `_hostIdx` used to
                  // stand here — with that, `BarsInProgress != 0` was true for
                  // every indicator on a secondary series, and the usual NT8
                  // guard condition never let it compute.
                  BarsInProgress = 0;
                  CurrentBar     = _lastDrivenBar;
                  anchorable?.SetAnchor(_lastDrivenBar);
                  hostBars?.SetSeriesAnchors(_lastDrivenBar);   // [FORMING-BLIND], [CATCHUP-HOST-ANCHOR]
                  IsFirstTickOfBar = true;    // [HOSTED-CALCULATE-VISIBLE] first drive of this bar
                  try { OnBarUpdate(); }
                  catch (System.Exception ex)
                  {
                     _runtime?.LogShimError(this, "Indicator.OnBarUpdate", ex);
                     StopOnError("OnBarUpdate");   // [INDICATOR-ERROR-TERMINATES]
                     if (_errorBar >= 0) break;
                  }
                  TraceBar();
               }
            }
            finally
            {
               if (inputAnchor >= 0) anchorable?.SetAnchor(inputAnchor);   // [NESTED-CATCHUP]
               else anchorable?.ClearAnchor();
               if (hostAnchor >= 0) hostBars.SetSeriesAnchors(hostAnchor);   // [CATCHUP-HOST-ANCHOR]
               else hostBars?.ClearSeriesAnchors();                         // [FORMING-BLIND]
            }
            // [INDICATOR-FORMING-SLOT] current up to the last finished bar and
            // a forming bar is mirrored: give it its slot (see above).
            if (formingBlind && !_formingSlot && _lastDrivenBar == hostBars.Count - 2)
            {
               for (int i = 0; i < Values.Length; i++) Values[i]?.AppendFormingSlot();
               for (int i = 0; i < _ownedSeries.Count; i++) _ownedSeries[i].AppendFormingSlot();
               _formingSlot = true;
            }
         }
         finally { _driving = false; }
      }
      private bool _formingSlot;
   }

   /// <summary>On the platform a line is a Stroke (brush, dash style, width) with a value and a name.</summary>
   public class Line : NinjaTrader.Gui.Stroke
   {
      public Line() { }
      public Line(NinjaTrader.Gui.Stroke stroke) : base(stroke) { }
      public double Value { get; set; }
      public string Name { get; set; }
      public NinjaTrader.Gui.Stroke Stroke { get; set; }
   }

   public class Plot
   {
      public double Value { get; set; }
      public System.Windows.Media.Brush Brush { get; set; }
      public string Name { get; set; }
      public NinjaTrader.NinjaScript.PlotStyle PlotStyle { get; set; } = NinjaTrader.NinjaScript.PlotStyle.Line;
      public int Width { get; set; } = 1;
      public SharpDX.Direct2D1.Brush BrushDX { get; set; }
      public SharpDX.Direct2D1.StrokeStyle StrokeStyle { get; set; }
      /// <summary>The platform's plot value range (Double); nothing is drawn here. The platform's defaults were not
      /// measured, so none is claimed here.</summary>
      public double Min { get; set; }
      public double Max { get; set; }
      /// <summary>On the platform Plot derives from Stroke, which declares these two; nothing is drawn here.</summary>
      public NinjaTrader.Gui.DashStyleHelper DashStyleHelper { get; set; }
      public bool IsOpacityVisible { get; set; }
   }

   /// <summary>The lines AddLine added, in order; an index past them gives an empty line (value 0) instead of
   /// throwing.</summary>
   public class LineCollection : System.Collections.Generic.List<Line>
   {
      public LineCollection() { }
      public int Length => Count;
      public new Line this[int index]
      {
         get { EnsureSize(index + 1); return ((System.Collections.Generic.List<Line>)this)[index]; }
         set { EnsureSize(index + 1); ((System.Collections.Generic.List<Line>)this)[index] = value; }
      }
      private void EnsureSize(int n) { while (Count < n) Add(new Line()); }
   }
   public class PlotCollection : System.Collections.Generic.List<Plot>
   {
      public PlotCollection() { }
      public int Length => Count;
      public new Plot this[int index]
      {
         get { EnsureSize(index + 1); return ((System.Collections.Generic.List<Plot>)this)[index]; }
         set { EnsureSize(index + 1); ((System.Collections.Generic.List<Plot>)this)[index] = value; }
      }
      private void EnsureSize(int n) { while (Count < n) Add(new Plot()); }
   }

   public class PriceSeries : ISeries<double>
   {
      private readonly System.Func<int, double> _f;
      private readonly System.Func<int> _count;
      private readonly System.Func<int, bool> _valid;
      protected PriceSeries(System.Func<int, double> f, System.Func<int> count,
                            System.Func<int, bool> valid)
      { _f = f; _count = count; _valid = valid; }
      public int Count => _count();
      public double this[int barsAgo] => _f(barsAgo);
      // absolute: the barsAgo _f reads is shifted again inside a CountIf condition ([COUNT-IF])
      public double GetValueAt(int barIndex) => _f(Count - 1 - barIndex - SeriesReadShift.Current);
      public bool IsValidDataPoint(int barsAgo) => _valid(barsAgo);
   }

   public sealed class DerivedSeries : PriceSeries
   {
      // Inherits from PriceSeries so that `Input is PriceSeries` (@Swing.cs:96)
      // hits for Typical/Median/Weighted — they ARE price series of the
      // instrument. No own buffer: it is computed from High/Low/Close on each
      // access, so that no second truth arises beside the base series.
      public DerivedSeries(NinjaScriptBase o, System.Func<int, double> f)
         : base(f, () => o.Close.Count, i => o.Close.IsValidDataPoint(i)) { }
   }

   public class Resource { }

   namespace Custom
   {
      public static partial class Resource
      {

         public const string NinjaScriptIndicatorDescriptionDoubleStochastics = "Double Stochastics";
         public const string NinjaScriptIndicatorNameDoubleStochastics        = "Double Stochastics";
         public const string StochasticsK = "%K";
         public const string StochasticsD = "%D";
         public const string StochasticsPeriod = "Period";
         public const string NinjaScriptIndicatorUpper = "Upper";
         public const string NinjaScriptIndicatorLower = "Lower";
         public const string NinjaScriptIndicatorMiddle = "Middle";
         public const string NinjaScriptIndicatorDescriptionRegressionChannel = "Regression Channel";
         public const string NinjaScriptIndicatorNameRegressionChannel = "Regression Channel";
         public const string NinjaScriptIndicatorOverbought = "Overbought";
         public const string NinjaScriptIndicatorOversold   = "Oversold";
         public const string NinjaScriptIndicatorDescriptionChoppinessIndex = "Choppiness Index";
         public const string NinjaScriptIndicatorNameChoppinessIndex        = "Choppiness Index";
         public const string NinjaScriptIndicatorStrong                     = "Strong";
         public const string NinjaScriptIndicatorChoppy                     = "Choppy";

         public const string NinjaScriptIndicatorDescriptionATR = "Average True Range";
         public const string NinjaScriptIndicatorNameATR        = "ATR";
         public const string NinjaScriptIndicatorDescriptionMAX = "Maximum";
         public const string NinjaScriptIndicatorNameMAX        = "MAX";
         public const string NinjaScriptIndicatorDescriptionMIN = "Minimum";
         public const string NinjaScriptIndicatorNameMIN        = "MIN";
         public const string NinjaScriptIndicatorDescriptionDonchianChannel = "Donchian Channel";
         public const string NinjaScriptIndicatorNameDonchianChannel        = "Donchian Channel";
         public const string DonchianChannelMean                            = "Mean";
         public const string NinjaScriptIndicatorDescriptionLinReg = "Linear Regression";
         public const string NinjaScriptIndicatorNameLinReg        = "LinReg";
         public const string NinjaScriptIndicatorDescriptionDM  = "Directional Movement";
         public const string NinjaScriptIndicatorNameDM         = "DM";
         public const string NinjaScriptIndicatorDescriptionVolumeUpDown = "Volume Up Down";
         public const string NinjaScriptIndicatorNameVolumeUpDown        = "Volume Up Down";
         public const string NinjaScriptIndicatorDescriptionADX = "Average Directional Index";
         public const string NinjaScriptIndicatorNameADX        = "ADX";
         public const string NinjaScriptIndicatorDescriptionSMA = "Simple Moving Average";
         public const string NinjaScriptIndicatorNameSMA        = "SMA";
         public const string NinjaScriptIndicatorDescriptionEMA = "Exponential Moving Average";
         public const string NinjaScriptIndicatorNameEMA        = "EMA";
         public const string NinjaScriptIndicatorDescriptionWMA = "Weighted Moving Average";
         public const string NinjaScriptIndicatorNameWMA        = "WMA";
         public const string NinjaScriptIndicatorDescriptionHMA = "Hull Moving Average";
         public const string NinjaScriptIndicatorNameHMA        = "HMA";
         public const string NinjaScriptIndicatorDescriptionTEMA = "Triple Exponential Moving Average";
         public const string NinjaScriptIndicatorNameTEMA        = "TEMA";
         public const string NinjaScriptIndicatorDescriptionDEMA = "Double Exponential Moving Average";
         public const string NinjaScriptIndicatorNameDEMA        = "DEMA";
         public const string NinjaScriptIndicatorDescriptionRSI = "Relative Strength Index";
         public const string NinjaScriptIndicatorNameRSI        = "RSI";
         public const string NinjaScriptIndicatorDescriptionMACD = "MACD";
         public const string NinjaScriptIndicatorNameMACD        = "MACD";
         public const string NinjaScriptIndicatorDescriptionBollinger = "Bollinger Bands";
         public const string NinjaScriptIndicatorNameBollinger        = "Bollinger";
         public const string NinjaScriptIndicatorDescriptionCCI = "Commodity Channel Index";
         public const string NinjaScriptIndicatorNameCCI        = "CCI";
         public const string NinjaScriptIndicatorDescriptionMFI = "Money Flow Index";
         public const string NinjaScriptIndicatorNameMFI        = "MFI";
         public const string NinjaScriptIndicatorDescriptionOBV = "On Balance Volume";
         public const string NinjaScriptIndicatorNameOBV        = "OBV";
         public const string NinjaScriptIndicatorDescriptionStdDev = "Standard Deviation";
         public const string NinjaScriptIndicatorNameStdDev        = "StdDev";
         public const string NinjaScriptIndicatorDescriptionStochastics = "Stochastics";
         public const string NinjaScriptIndicatorNameStochastics        = "Stochastics";
         public const string NinjaScriptIndicatorDescriptionStochasticsFast = "Stochastics Fast";
         public const string NinjaScriptIndicatorNameStochasticsFast        = "Stochastics Fast";
         public const string NinjaScriptIndicatorDescriptionSwing = "Swing";
         public const string NinjaScriptIndicatorNameSwing        = "Swing";
         public const string NinjaScriptIndicatorDescriptionSUM = "Sum";
         public const string NinjaScriptIndicatorNameSUM        = "SUM";
         public const string NinjaScriptIndicatorDescriptionRange = "Range";
         public const string NinjaScriptIndicatorNameRange        = "Range";
         public const string NinjaScriptIndicatorDescriptionMomentum = "Momentum";
         public const string NinjaScriptIndicatorNameMomentum        = "Momentum";
         public const string NinjaScriptIndicatorDescriptionTSI = "True Strength Index";
         public const string NinjaScriptIndicatorNameTSI        = "TSI";
         public const string NinjaScriptIndicatorDescriptionVOL = "Volume";
         public const string NinjaScriptIndicatorNameVOL        = "VOL";

         // Plot/line labels that @DM.cs and @VolumeUpDown.cs pull in on top of
         // Name+Description. These too are pure attribute strings — they label,
         // they do not compute.
         public const string DMPlusDI  = "+DI";
         public const string DMMinusDI = "-DI";
         public const string VolumeUp   = "Volume up";
         public const string VolumeDown = "Volume down";
         public const string NinjaScriptIndicatorStrongTrend     = "Strong Trend";
         public const string NinjaScriptIndicatorVeryStrongTrend = "Very Strong Trend";
         public const string NinjaScriptIndicatorZeroLine        = "Zero Line";
         public const string NinjaScriptOnPriceChangeError       = "OnPriceChange error";

         // Plot/level/error-text labels of the remaining linked originals
         // (@Bollinger, @CCI, @MACD, @Range, @Swing, @VOL).
         // These too are pure attribute or message strings.
         public const string BollingerUpperBand  = "Upper band";
         public const string BollingerMiddleBand = "Middle band";
         public const string BollingerLowerBand  = "Lower band";
         public const string CCILevel1       = "Level 1";
         public const string CCILevel2       = "Level 2";
         public const string CCILevelMinus1  = "Level -1";
         public const string CCILevelMinus2  = "Level -2";
         public const string NinjaScriptIndicatorAvg  = "Avg";
         public const string NinjaScriptIndicatorDiff = "Diff";
         public const string RangeValue = "Range";
         public const string VOLVolume  = "Volume";
         public const string SwingHigh = "Swing high";
         public const string SwingLow  = "Swing low";
         public const string SwingSwingHighBarBarsAgoGreaterEqual = "SwingHighBar: barsAgo muss >= 0 sein";
         public const string SwingSwingHighBarBarsAgoOutOfRange   = "SwingHighBar: barsAgo liegt ausserhalb des gueltigen Bereichs";
         public const string SwingSwingHighBarInstanceGreaterEqual= "SwingHighBar: instance muss >= 1 sein";
         public const string SwingSwingLowBarBarsAgoGreaterEqual  = "SwingLowBar: barsAgo muss >= 0 sein";
         public const string SwingSwingLowBarBarsAgoOutOfRange    = "SwingLowBar: barsAgo liegt ausserhalb des gueltigen Bereichs";
         public const string SwingSwingLowBarInstanceGreaterEqual = "SwingLowBar: instance muss >= 1 sein";
      }
   }

   public class DataSeries : Series<double> { }
}

// NT8 declares Series<T> in NinjaTrader.NinjaScript (NinjaTrader.Core.xml: T:NinjaTrader.NinjaScript.Series`1), beside
// ISeries<T>; a script needs no `using NinjaTrader.NinjaScript.Indicators;` to declare one.
namespace NinjaTrader.NinjaScript
{
   using NinjaTrader.NinjaScript.Indicators;

   internal interface IAdvanceableSeries
   {
      void AppendDefault();
      void AppendFormingSlot();
      void RemoveFormingSlot();
   }

   internal interface IAnchorableSeries { void SetAnchor(int absIndex); void ClearAnchor(); int AnchorIndex { get; } }

   /// <summary>[COUNT-IF] The bars a series read looks further back while CountIf evaluates its condition for an
   /// earlier bar: every Series read adds it to its barsAgo, so `Close[0]` in the condition is that bar's close.
   /// 0 outside CountIf; an indicator catching up meanwhile reads unshifted (Indicator.EnsureUpdated).</summary>
   internal static class SeriesReadShift
   {
      [System.ThreadStatic] internal static int Current;
   }

   /// <summary>The type the platform gives a strategy's Volume.</summary>
   public class VolumeSeries : Series<double> { }

   public class Series<T> : ISeries<T>, IAdvanceableSeries, IAnchorableSeries
   {
      private readonly System.Collections.Generic.List<T> _buf;
      private readonly System.Collections.Generic.List<bool> _valid;
      // [CATCHUP-ANCHOR] -1 = no anchor (read head = end of series). Set only
      // by EnsureUpdated while catching up a hosted indicator.
      private int _anchor = -1;
      public void SetAnchor(int absIndex) { _anchor = absIndex; }
      public void ClearAnchor() { _anchor = -1; }
      int IAnchorableSeries.AnchorIndex => _anchor;
      private int Head => _anchor >= 0 ? _anchor : _buf.Count - 1;
      /// <summary>The absolute index barsAgo 0 reads ([CATCHUP-ANCHOR] aware).</summary>
      internal int HeadIndex { get { Sync(); return Head; } }
      public Series() { _buf = new System.Collections.Generic.List<T>(); _valid = new System.Collections.Generic.List<bool>(); }
      public void Reset()
      {
         Sync();
         if (_valid.Count > 0) _valid[_valid.Count - 1] = false;
      }
      public void AppendFormingSlot()
      {
         _buf.Add(_buf.Count > 0 ? _buf[_buf.Count - 1] : default);
         _valid.Add(false);
      }
      public void RemoveFormingSlot()
      {
         if (_buf.Count == 0) return;
         _buf.RemoveAt(_buf.Count - 1);
         _valid.RemoveAt(_valid.Count - 1);
      }

      /// <summary>NT8's `Series.Reset(barsAgo)` — same semantics, only not on the
      /// current bar but on a past one. `barsAgo = 0` is identical to the
      /// parameterless form.</summary>
      public void Reset(int barsAgo)
      {
         Sync();
         int idx = _valid.Count - 1 - barsAgo;
         if (idx >= 0 && idx < _valid.Count) _valid[idx] = false;
      }

      public Series(NinjaScriptBase owner) : this()
      {
         if (owner is Indicator ind) { ind._ownedSeries.Add(this); _ownerIndicator = ind; }
         else _syncOwner = owner;
      }

      // [STRATEGY-SERIES-SYNC] NT8: a Series holds as many values as its owner has bars, its Count "in sync
      // with the CurrentBars array" (NinjaTrader.Core.xml, Series`1 and Series`1.Count). An indicator's series
      // advance with the indicator (EnsureUpdated); a series of a strategy (or any other owner) is grown here,
      // before each access, to the owner's primary bar count: one new slot per bar, invalid until written.
      private readonly NinjaScriptBase _syncOwner;

      /// <summary>[INPUT-NOT-READY] the indicator that made this series for itself and fills it, null for any other</summary>
      internal readonly Indicators.Indicator _ownerIndicator;

      /// <summary>[INPUT-NOT-READY] the slots there are now, without bringing the owner up to date</summary>
      internal int OwnCount => _buf.Count;

      /// <summary>[PLOT-READ-UPDATES] The indicator whose plot this series is (set when the indicator is hosted). The
      /// platform runs a hosted indicator only when it is read, then catches up every call it missed (HostedDupProbe on
      /// a market replay), and reading a plot is such a read: an indicator made in DataLoaded and read only through
      /// `dm.DiPlus[0]` had the current value on every bar, and DM(15), Bollinger(2, 21) and MACD(12, 26, 9) first
      /// called on bar 30 had all 31 values at once, [1] and [29] included (LazyIndicatorProbe). Before, only the
      /// indicator's own indexer caught it up: such a plot read right after the first call threw "Lookback outside the
      /// series: [0] with 0 values present" (12 corpus files), and a plot of an indicator hosted after the reader showed
      /// the previous bar. Series an indicator keeps that are not plots are not hooked (not measured).</summary>
      internal Indicators.Indicator _plotOwner;

      private void Sync()
      {
         if (_anchor >= 0) return;
         if (_plotOwner != null) { _plotOwner.EnsureUpdated(); return; }   // [PLOT-READ-UPDATES]
         int target;
         if (_syncBars != null) target = _syncBars.Count;   // [SERIES-OF-BARS]
         else if (_syncOwner != null)
         {
            var bars = _syncOwner.CurrentBars;
            target = (bars != null && bars.Length > 0 ? bars[0] : _syncOwner.CurrentBar) + 1;
         }
         else return;
         while (_buf.Count < target) { _buf.Add(default); _valid.Add(false); }
      }

      public Series(NinjaScriptBase owner, MaximumBarsLookBack maxBarsLookBack) : this(owner) { }

      /// <summary>[SERIES-OF-BARS] The platform's Series`1(Bars bars, MaximumBarsLookBack maximumBarsLookBack = 1)
      /// (metadata: the second parameter optional, default 1 = Infinite in the order of the enum's fields), so
      /// `new Series&lt;double&gt;(BarsArray[1])` compiles: a series kept in step with that bar series, one slot per
      /// bar of it, invalid until written (3 corpus files). How the platform keeps it in step is not measured.</summary>
      public Series(NinjaTrader.Data.Bars bars, MaximumBarsLookBack maximumBarsLookBack = MaximumBarsLookBack.Infinite)
         : this()
      {
         _syncBars = bars ?? throw new System.ArgumentNullException(nameof(bars),
            "[SERIES-OF-BARS] a series of bars needs the bars (BarsArray[i] is null before State.DataLoaded).");
      }

      private readonly NinjaTrader.Data.Bars _syncBars;

      public T GetValueAt(int barIndex)
      {
         Sync();
         return (barIndex >= 0 && barIndex < _buf.Count) ? _buf[barIndex] : default;
      }

      /// <summary>NT8: whether the slot at absolute bar index <paramref name="barIndex"/> was written.</summary>
      public bool IsValidDataPointAt(int barIndex)
      {
         Sync();
         return barIndex >= 0 && barIndex < _buf.Count && _valid[barIndex];
      }

      public T this[int barsAgo]
      {
         get
         {
            Sync();
            _plotOwner?.ThrowIfErrorTerminated(barsAgo);   // [INDICATOR-ERROR-TERMINATES]
            // [CATCHUP-ANCHOR] read head = anchor (catch-up phase) or end of series; [COUNT-IF] read shift.
            barsAgo += SeriesReadShift.Current;
            int idx = Head - barsAgo;
            if (idx < 0 || idx >= _buf.Count)
            {
               var outside = new System.ArgumentOutOfRangeException(nameof(barsAgo), barsAgo,
                  $"Lookback outside the series: [{barsAgo}] with {_buf.Count} " +
                  $"values present (read head {Head}).");
               outside.Data["LookbackSeries"] = this;   // [READ-BEFORE-FIRST-BAR] which series it was (ShimRuntime.LogShimError)
               throw outside;
            }
            return _buf[idx];
         }
         set
         {
            // NT8 indicators write `Value[0] = computed` to publish the
            // current-bar output → marks that slot valid.
            Sync();
            int idx = _buf.Count - 1 - barsAgo;
            if (idx >= 0 && idx < _buf.Count) { _buf[idx] = value; _valid[idx] = true; }
            else if (barsAgo == 0)            { _buf.Add(value);   _valid.Add(true); }
            // barsAgo > Count or < 0: silently drop (NT8 also no-ops past extent)
         }
      }

      public int Count { get { Sync(); return _buf.Count; } }
      // Valid only if the slot was explicitly WRITTEN (NT8 semantics) — slots
      // auto-advanced via AppendDefault read back invalid, so an indicator's
      // IsValidDataPoint warmup gate stays false until it actually computes.
      public bool IsValidDataPoint(int barsAgo)
      {
         Sync();
         int idx = Head - barsAgo - SeriesReadShift.Current;   // [CATCHUP-ANCHOR], [COUNT-IF] like the indexer
         return idx >= 0 && idx < _buf.Count && _valid[idx];
      }

      // Internal mutators — ShimRuntime / Bars / indicator hosting write here.
      // (Public so BarStream in QuantroLean.NinjaShim can append without reflection.)
      public void Append(T value) { _buf.Add(value); _valid.Add(true); }    // real value (Bars OHLC)
      public void RemoveLast()
      {
         if (_buf.Count == 0)
            throw new System.InvalidOperationException(
               "[SERIES] RemoveLast on an empty series. No fallback.");
         _buf.RemoveAt(_buf.Count - 1);
         _valid.RemoveAt(_valid.Count - 1);
      }
      public void AppendDefault()  { _buf.Add(default); _valid.Add(false); } // per-bar advance, invalid until written
      internal void Set(int barsAgo, T value)
      {
         Sync();
         int idx = _buf.Count - 1 - barsAgo;
         if (idx >= 0 && idx < _buf.Count) { _buf[idx] = value; _valid[idx] = true; }
      }
      internal void Clear() { _buf.Clear(); _valid.Clear(); }
   }
}
