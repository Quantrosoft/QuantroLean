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
using System.Drawing;
using System.Linq;
using QuantroLean.QuantowerShim;

namespace TradingPlatform.BusinessLayer
{
   public class UpdateArgs : EventArgs
   {
      public UpdateArgs(UpdateReason reason) { Reason = reason; }
      public UpdateReason Reason { get; }
   }

   public class LineLevel
   {
      public double Level { get; set; }
      public string Text { get; set; }
      public Color Color { get; set; }
      public int Width { get; set; }
      public LineStyle Style { get; set; }
   }

   /// <summary>The values of one line of an indicator, one per bar; NaN where the indicator set none.</summary>
   public class LineSeries
   {
      private readonly List<double> _values = new List<double>();
      internal LineSeries(string name, Color color, int width, LineStyle style) { Name = name; Color = color; Width = width; Style = style; }
      public string Name { get; set; }
      public Color Color { get; set; }
      public int Width { get; set; }
      public LineStyle Style { get; set; }
      public bool Visible { get; set; } = true;
      public int Count => _values.Count;

      internal void Grow(int count) { while (_values.Count < count) _values.Add(double.NaN); }
      internal void Clear() => _values.Clear();

      public double GetValue(int offset = 0, SeekOriginHistory origin = SeekOriginHistory.End)
      {
         var index = origin == SeekOriginHistory.End ? _values.Count - 1 - offset : offset;
         return index >= 0 && index < _values.Count ? _values[index] : double.NaN;
      }

      public void SetValue(double value, int offset = 0)
      {
         var index = _values.Count - 1 - offset;
         if (index >= 0 && index < _values.Count)
            _values[index] = value;
      }

      public double this[int offset, SeekOriginHistory origin = SeekOriginHistory.End] => GetValue(offset, origin);
      public void SetMarker(int offset, Color color) { }
      public void SetMarker(int offset, object marker) { }
      public void RemoveMarker(int offset) { }
   }

   /// <summary>The base class of an indicator: attached to a series it calculates every bar of the past, then each update
   /// of the newest bar. During OnUpdate offset 0 is the bar being calculated.</summary>
   public abstract class Indicator : ExecutionEntity, IDisposable
   {
      public const IndicatorCalculationType DEFAULT_CALCULATION_TYPE = IndicatorCalculationType.AllAvailableData;

      private readonly List<LineSeries> _lines = new List<LineSeries>();
      private readonly List<LineLevel> _levels = new List<LineLevel>();
      private readonly List<Indicator> _children = new List<Indicator>();
      private readonly List<HistoricalDataCustom> _custom = new List<HistoricalDataCustom>();
      private int _index = -1;
      private bool _attaching;

      public virtual string ShortName { get; set; }
      public virtual string HelpLink { get; set; }
      public virtual string SourceCodeLink { get; set; }
      public string Folder { get; set; }
      public string Group { get; set; }
      public bool SeparateWindow { get; set; }
      public bool OnBackGround { get; set; }
      public int Digits { get; set; }
      public IndicatorUpdateType UpdateType { get; set; }
      public HistoricalData HistoricalData { get; private set; }
      public Symbol Symbol => HistoricalData?.Symbol;
      public LineSeries[] LinesSeries => _lines.ToArray();
      public LineLevel[] LinesLevels => _levels.ToArray();
      public Period CurrentPeriod => HistoricalData?.Period ?? Period.NONE;
      /// <summary>The bars calculated so far, the current one included.</summary>
      public int Count => _index + 1;

      public event EventHandler<UpdateArgs> Updated;

      protected virtual void OnInit() { }
      protected virtual void OnUpdate(UpdateArgs args) { }
      protected virtual void OnClear() { }

      public LineSeries AddLineSeries(string lineName = "", Color lineColor = default, int lineWidth = 1, LineStyle lineStyle = LineStyle.Solid)
      {
         var line = new LineSeries(lineName, lineColor, lineWidth, lineStyle);
         _lines.Add(line);
         return line;
      }

      public LineLevel AddLineLevel(double level, string text = "", Color color = default, int width = 1, LineStyle style = LineStyle.Solid)
      {
         var line = new LineLevel { Level = level, Text = text, Color = color, Width = width, Style = style };
         _levels.Add(line);
         return line;
      }

      /// <summary>Another indicator on the same series, calculated before this one.</summary>
      public void AddIndicator(Indicator indicator)
      {
         _children.Add(indicator);
         if (HistoricalData != null)
            indicator.Prepare(HistoricalData);
      }

      public double GetValue(int offset = 0, int lineIndex = 0, SeekOriginHistory origin = SeekOriginHistory.End) =>
         lineIndex >= 0 && lineIndex < _lines.Count ? _lines[lineIndex].GetValue(offset, origin) : double.NaN;

      protected void SetValue(double value) => SetValue(value, 0, 0);
      protected void SetValue(double value, int lineIndex) => SetValue(value, lineIndex, 0);
      protected void SetValue(double value, int lineIndex, int offset) => _lines[lineIndex].SetValue(value, offset);

      protected double GetPrice(PriceType priceType, int offset = 0)
      {
         var index = _index - offset;
         return HistoricalData != null && index >= 0 && index < HistoricalData.Count ? HistoricalData.At(index)[priceType] : double.NaN;
      }
      protected double Open(int offset = 0) => GetPrice(PriceType.Open, offset);
      protected double High(int offset = 0) => GetPrice(PriceType.High, offset);
      protected double Low(int offset = 0) => GetPrice(PriceType.Low, offset);
      protected double Close(int offset = 0) => GetPrice(PriceType.Close, offset);
      protected double Median(int offset = 0) => GetPrice(PriceType.Median, offset);
      protected double Typical(int offset = 0) => GetPrice(PriceType.Typical, offset);
      protected double Weighted(int offset = 0) => GetPrice(PriceType.Weighted, offset);
      protected double Volume(int offset = 0) => GetPrice(PriceType.Volume, offset);
      protected double Ticks(int offset = 0) => GetPrice(PriceType.Ticks, offset);
      protected DateTime Time(int offset = 0)
      {
         var index = _index - offset;
         return HistoricalData != null && index >= 0 && index < HistoricalData.Count ? HistoricalData.At(index).TimeLeft : default;
      }

      internal void Follow(HistoricalDataCustom data) => _custom.Add(data);

      private void Prepare(HistoricalData data)
      {
         HistoricalData = data;
         _index = -1;
         foreach (var line in _lines) line.Clear();
         _custom.Clear();
         OnClear();
         OnInit();
         foreach (var child in _children)
            if (child.HistoricalData != data)
               child.Prepare(data);
      }

      internal void Attach(HistoricalData data)
      {
         _attaching = true;
         Prepare(data);
         for (var i = 0; i < data.Count; i++)
            Step(i, UpdateReason.HistoricalBar);
         _attaching = false;
      }

      internal void Detach() => HistoricalData = null;

      /// <summary>Calculates the bar at `index` of the series: the indicators it uses first, then itself.</summary>
      internal void Step(int index, UpdateReason reason)
      {
         if (HistoricalData == null || index < _index)
            return;
         if (reason == UpdateReason.NewBar && UpdateType == IndicatorUpdateType.OnBarClose && index > _index + 1)
            index = _index + 1;
         _index = index;
         foreach (var line in _lines) line.Grow(index + 1);
         foreach (var custom in _custom) custom.Grow(index + 1);
         foreach (var child in _children) child.Step(index, reason);
         var args = new UpdateArgs(reason);
         OnUpdate(args);
         if (!_attaching)
            Updated?.Invoke(this, args);
      }

      public void Calculate(HistoricalData data) => Attach(data);
      public void Refresh() { if (HistoricalData != null) Attach(HistoricalData); }
      public void Clear() { foreach (var line in _lines) line.Clear(); _index = -1; OnClear(); }
      public void BeginCloud(int line1Index, int line2Index, Color color, int offset = 0) { }
      public void EndCloud(int line1Index, int line2Index, Color color, int offset = 0) { }
      public virtual void Dispose() { HistoricalData?.RemoveIndicator(this); }
   }

   /// <summary>What a chart calls on its indicators once their series has volume analysis. A strategy's series has no chart:
   /// VolumeAnalysisData_Loaded is not called.</summary>
   public interface IVolumeAnalysisIndicator
   {
      bool IsRequirePriceLevelsCalculation { get; }
      void VolumeAnalysisData_Loaded();
   }

   public class IndicatorInfo
   {
      internal readonly Func<Indicator> Make;
      internal IndicatorInfo(string name, Func<Indicator> make) { Name = name; Make = make; }
      public string Name { get; }
      public string Id => Name;
      public override string ToString() => Name;
   }

   public class IndicatorManager
   {
      public BuiltInIndicators BuiltIn { get; } = new BuiltInIndicators();
      /// <summary>[OWN-INDICATORS] The platform's own indicators the shim has, and the indicator classes compiled with the
      /// strategy (those of its repository). A name that is not in it (a third-party indicator the author had installed) is
      /// not found, as on a platform without it.</summary>
      public IndicatorInfo[] All => _all ??= s_platform.Concat(Compiled(QtEngine.Active.Strategy.GetType().Assembly)).ToArray();

      private IndicatorInfo[] _all;

      private static IEnumerable<IndicatorInfo> Compiled(System.Reflection.Assembly assembly)
      {
         foreach (var type in assembly.GetTypes())
         {
            if (type.IsAbstract || type.ContainsGenericParameters || !typeof(Indicator).IsAssignableFrom(type) || type.Namespace == typeof(Indicator).Namespace
                || type.GetConstructor(Type.EmptyTypes) == null) continue;
            string name;
            try { name = ((Indicator)Activator.CreateInstance(type)).Name; }
            catch (Exception e)
            {
               QtEngine.Active.Failed("Indicators.All", e);
               continue;
            }
            yield return new IndicatorInfo(string.IsNullOrEmpty(name) ? type.Name : name, () => (Indicator)Activator.CreateInstance(type));
         }
      }

      private static readonly IndicatorInfo[] s_platform =
      {
         new IndicatorInfo("Average Directional Index", () => new QtAdx()),
         new IndicatorInfo("Average True Range", () => new QtAtr()),
         new IndicatorInfo("Bollinger Bands", () => new QtBollinger()),
         new IndicatorInfo("Exponential Moving Average", () => new QtEma()),
         new IndicatorInfo("Kaufman Adaptive Moving Average", () => new QtKama()),
         new IndicatorInfo("Keltner Channel", () => new QtKeltner()),
         new IndicatorInfo("Linearly Weighted Moving Average", () => new QtLwma()),
         new IndicatorInfo("Moving Average Convergence/Divergence", () => new QtMacd()),
         new IndicatorInfo("Relative Strength Index", () => new QtRsi()),
         new IndicatorInfo("Simple Moving Average", () => new QtSma()),
         new IndicatorInfo("Smoothed Moving Average", () => new QtSmma()),
         new IndicatorInfo("Standard Deviation", () => new QtStdDev()),
         new IndicatorInfo("Volume Weighted Average Price", () => new QtVwap()),
         new IndicatorInfo("ZigZag", () => new QtZigZag()),
      };

      public Indicator CreateIndicator(IndicatorInfo info)
      {
         if (info == null)
         {
            QtEngine.Active.Output("[QTSHIM] CreateIndicator without an indicator (its name is not installed): null.");
            return null;
         }
         return info.Make();
      }
   }

   public class BuiltInIndicators
   {
      private const IndicatorCalculationType AllData = IndicatorCalculationType.AllAvailableData;

      public Indicator SMA(int maPeriod, PriceType priceType) => new QtSma { Length = maPeriod, Source = priceType };
      public Indicator EMA(int maPeriod, PriceType priceType, IndicatorCalculationType calculationType = AllData) =>
         new QtEma { Length = maPeriod, Source = priceType, CalculationType = calculationType };
      public Indicator SMMA(int maPeriod, PriceType priceType, IndicatorCalculationType calculationType = AllData) =>
         new QtSmma { Length = maPeriod, Source = priceType, CalculationType = calculationType };
      public Indicator LWMA(int maPeriod, PriceType priceType) => new QtLwma { Length = maPeriod, Source = priceType };
      public Indicator MA(int maPeriod, PriceType priceType, MaMode maMode, IndicatorCalculationType calculationType = AllData) => maMode switch
      {
         MaMode.SMA => SMA(maPeriod, priceType),
         MaMode.EMA => EMA(maPeriod, priceType, calculationType),
         MaMode.SMMA => SMMA(maPeriod, priceType, calculationType),
         MaMode.LWMA => LWMA(maPeriod, priceType),
         _ => throw new ArgumentOutOfRangeException(nameof(maMode)),
      };
      public Indicator ADX(int period, MaMode maMode = MaMode.SMA, IndicatorCalculationType calculationType = AllData) => new QtAdx { Length = period };
      public Indicator ATR(int period, MaMode maMode = MaMode.SMA, IndicatorCalculationType calculationType = AllData) =>
         new QtAtr { Length = period, Mode = maMode, CalculationType = calculationType };
      public Indicator BB(int period, double coefficient, PriceType priceType, MaMode maMode, IndicatorCalculationType calculationType = AllData) =>
         new QtBollinger { Length = period, Deviations = coefficient, Source = priceType, Mode = maMode, CalculationType = calculationType };
      public Indicator Keltner(int period, double offset, PriceType priceType, MaMode maMode, IndicatorCalculationType calculationType = AllData) =>
         new QtKeltner { Length = period, Offset = offset, Source = priceType, Mode = maMode, CalculationType = calculationType };
      public Indicator MACD(int fastPeriod, int slowPeriod, int signalPeriod, IndicatorCalculationType calculationType = AllData) =>
         new QtMacd { Fast = fastPeriod, Slow = slowPeriod, Signal = signalPeriod, CalculationType = calculationType };
      public Indicator RSI(int period, PriceType priceType, RSIMode rsiMode, MaMode maMode, int maperiod, IndicatorCalculationType calculationType = AllData) =>
         new QtRsi { Length = period, Source = priceType, Mode = rsiMode, AverageMode = maMode, AverageLength = maperiod, CalculationType = calculationType };
      public Indicator KAMA(int period, int fast, int slow, PriceType priceType) => new QtKama { Length = period, Fast = fast, Slow = slow, Source = priceType };
      public Indicator SD(int period, PriceType priceType, MaMode maMode, IndicatorCalculationType calculationType = AllData) =>
         new QtStdDev { Length = period, Source = priceType, Mode = maMode, CalculationType = calculationType };
      public Indicator ZZ(double deviation) => new QtZigZag { Deviation = deviation };
      public Indicator VWAP() => new QtVwap();
   }

   // ------------------------------------------------------------- the platform's indicators, written from their behaviour

   /// <summary>Mean of the last n prices; from the n-th bar on.</summary>
   internal sealed class QtSma : Indicator
   {
      [InputParameter("Period of Simple Moving Average", 0, 1, 9999, 1, 1)] public int Length = 20;
      [InputParameter("Sources prices for MA", 1)] public PriceType Source = PriceType.Close;
      public QtSma() { Name = "Simple Moving Average"; AddLineSeries("MA"); }
      protected override void OnUpdate(UpdateArgs args)
      {
         if (Count >= Length) SetValue(Mean(0));
      }
      private double Mean(int offset)
      {
         double sum = 0;
         for (var i = offset; i < offset + Length; i++) sum += GetPrice(Source, i);
         return sum / Length;
      }
   }

   /// <summary>Factor 2 / (n + 1). All data: the first value (bar n + 1) starts from the price before it. By period: from
   /// the mean n bars back, n steps.</summary>
   internal sealed class QtEma : Indicator
   {
      [InputParameter("Period of Exponential Moving Average", 10, 1, 9999, 1, 0)] public int Length = 9;
      [InputParameter("Sources prices for MA", 20)] public PriceType Source = PriceType.Close;
      [InputParameter("Calculation type", 30)] public IndicatorCalculationType CalculationType = DEFAULT_CALCULATION_TYPE;
      public QtEma() { Name = "Exponential Moving Average"; AddLineSeries("EMA"); }
      protected override void OnUpdate(UpdateArgs args)
      {
         var k = 2.0 / (Length + 1);
         if (CalculationType == IndicatorCalculationType.ByPeriod)
         {
            if (Count <= 2 * Length) return;
            double sum = 0;
            for (var i = Length; i < 2 * Length; i++) sum += GetPrice(Source, i);
            var value = sum / Length;
            for (var i = Length - 1; i >= 0; i--) value += k * (GetPrice(Source, i) - value);
            SetValue(value);
            return;
         }
         if (Count <= Math.Max(Length, 1)) return;
         var before = GetValue(1);
         if (double.IsNaN(before)) before = GetPrice(Source, 1);
         SetValue(before + k * (GetPrice(Source) - before));
      }
   }

   /// <summary>(previous * (n - 1) + price) / n, from a mean of n at bar 2n.</summary>
   internal sealed class QtSmma : Indicator
   {
      [InputParameter("Period of Smoothed Moving Average", 0, 1, 999, 1, 0)] public int Length = 7;
      [InputParameter("Sources prices for MA", 1)] public PriceType Source = PriceType.Close;
      [InputParameter("Calculation type", 10)] public IndicatorCalculationType CalculationType = DEFAULT_CALCULATION_TYPE;
      public QtSmma() { Name = "Smoothed Moving Average"; AddLineSeries("SMMA"); }
      protected override void OnUpdate(UpdateArgs args)
      {
         if (Count < 2 * Length) return;
         if (CalculationType == IndicatorCalculationType.ByPeriod)
         {
            if (Count <= 2 * Length) return;
            var value = Mean(Length);
            for (var i = Length - 1; i >= 0; i--) value = (value * (Length - 1) + GetPrice(Source, i)) / Length;
            SetValue(value);
            return;
         }
         var before = GetValue(1);
         SetValue(double.IsNaN(before) ? Mean(0) : (before * (Length - 1) + GetPrice(Source)) / Length);
      }
      private double Mean(int offset)
      {
         double sum = 0;
         for (var i = offset; i < offset + Length; i++) sum += GetPrice(Source, i);
         return sum / Length;
      }
   }

   /// <summary>Weights n, n - 1, ... 1 from the newest bar back; the price itself until there are more than n bars.</summary>
   internal sealed class QtLwma : Indicator
   {
      [InputParameter("Period of LWMA", 0, 1, 9999, 1, 0)] public int Length = 20;
      [InputParameter("Sources prices for LWMA", 1)] public PriceType Source = PriceType.Close;
      public QtLwma() { Name = "Linearly Weighted Moving Average"; AddLineSeries("LWMA"); }
      protected override void OnUpdate(UpdateArgs args)
      {
         if (Count <= Length) { SetValue(GetPrice(Source)); return; }
         double sum = 0, weights = 0;
         for (var i = 0; i < Length; i++)
         {
            sum += GetPrice(Source, i) * (Length - i);
            weights += Length - i;
         }
         SetValue(sum / weights);
      }
   }

   /// <summary>The chosen average of the true range; the first bar's true range is its own high - low.</summary>
   internal sealed class QtAtr : Indicator
   {
      [InputParameter("Period of Moving Average", 0, 1, 999, 1, 0)] public int Length = 13;
      [InputParameter("Type of Moving Average", 1)] public MaMode Mode = MaMode.SMA;
      [InputParameter("Calculation type", 5)] public IndicatorCalculationType CalculationType = DEFAULT_CALCULATION_TYPE;
      private HistoricalDataCustom _range;
      private Indicator _average;
      public QtAtr() { Name = "Average True Range"; AddLineSeries("ATR"); }
      protected override void OnInit()
      {
         _range = new HistoricalDataCustom(this);
         _average = Core.Indicators.BuiltIn.MA(Length, PriceType.Close, Mode, CalculationType);
         _range.AddIndicator(_average);
      }
      protected override void OnUpdate(UpdateArgs args)
      {
         var before = Count > 1 ? Close(1) : Close();
         _range[PriceType.Close] = Math.Max(High(), before) - Math.Min(Low(), before);
         if (Count >= Length) SetValue(_average.GetValue());
      }
   }

   /// <summary>Upper band, middle, lower band: the average and the population deviation around it.</summary>
   internal sealed class QtBollinger : Indicator
   {
      [InputParameter("Period of MA for envelopes", 0, 1, 999)] public int Length = 20;
      [InputParameter("Value of confidence interval", 1, 0.01, 100.0, 0.01, 2)] public double Deviations = 2;
      [InputParameter("Sources prices for MA", 2)] public PriceType Source = PriceType.Close;
      [InputParameter("Type of moving average", 3)] public MaMode Mode = MaMode.SMA;
      [InputParameter("Calculation type", 4)] public IndicatorCalculationType CalculationType = DEFAULT_CALCULATION_TYPE;
      private Indicator _average;
      public QtBollinger() { Name = "Bollinger Bands"; AddLineSeries("Upper Band"); AddLineSeries("Middle Band"); AddLineSeries("Lower Band"); }
      protected override void OnInit() => AddIndicator(_average = Core.Indicators.BuiltIn.MA(Length, Source, Mode, CalculationType));
      protected override void OnUpdate(UpdateArgs args)
      {
         if (Count < Length) return;
         var middle = _average.GetValue();
         double squares = 0;
         for (var i = 0; i < Length; i++)
         {
            var d = GetPrice(Source, i) - middle;
            squares += d * d;
         }
         var width = Deviations * Math.Sqrt(squares / Length);
         SetValue(middle + width, 0);
         SetValue(middle, 1);
         SetValue(middle - width, 2);
      }
   }

   internal sealed class QtStdDev : Indicator
   {
      [InputParameter("Period", 0, 1, 9999)] public int Length = 20;
      [InputParameter("Sources prices", 1)] public PriceType Source = PriceType.Close;
      [InputParameter("Type of moving average", 2)] public MaMode Mode = MaMode.SMA;
      [InputParameter("Calculation type", 3)] public IndicatorCalculationType CalculationType = DEFAULT_CALCULATION_TYPE;
      private Indicator _average;
      public QtStdDev() { Name = "Standard Deviation"; AddLineSeries("SD"); }
      protected override void OnInit() => AddIndicator(_average = Core.Indicators.BuiltIn.MA(Length, Source, Mode, CalculationType));
      protected override void OnUpdate(UpdateArgs args)
      {
         if (Count < Length) return;
         var middle = _average.GetValue();
         double squares = 0;
         for (var i = 0; i < Length; i++)
         {
            var d = GetPrice(Source, i) - middle;
            squares += d * d;
         }
         SetValue(Math.Sqrt(squares / Length));
      }
   }

   /// <summary>Average, average + k * ATR, average - k * ATR.</summary>
   internal sealed class QtKeltner : Indicator
   {
      [InputParameter("Period of MA for Keltner's Channel", 0, 1, 999)] public int Length = 20;
      [InputParameter("Coefficient of channel's width", 1, 0.01, 100)] public double Offset = 2;
      [InputParameter("Sources prices for MA", 2)] public PriceType Source = PriceType.Close;
      [InputParameter("Type of Moving Average", 3)] public MaMode Mode = MaMode.SMA;
      [InputParameter("Calculation type", 4)] public IndicatorCalculationType CalculationType = DEFAULT_CALCULATION_TYPE;
      private Indicator _average, _range;
      public QtKeltner() { Name = "Keltner Channel"; AddLineSeries("Middle Band"); AddLineSeries("Upper Band"); AddLineSeries("Lower Band"); }
      protected override void OnInit()
      {
         AddIndicator(_average = Core.Indicators.BuiltIn.MA(Length, Source, Mode, CalculationType));
         AddIndicator(_range = Core.Indicators.BuiltIn.ATR(Length, Mode, CalculationType));
      }
      protected override void OnUpdate(UpdateArgs args)
      {
         if (Count < Length) return;
         var middle = _average.GetValue();
         var width = Offset * _range.GetValue();
         SetValue(middle, 0);
         SetValue(middle + width, 1);
         SetValue(middle - width, 2);
      }
   }

   /// <summary>Line 0 the histogram, line 1 the difference of the two averages, line 2 its average.</summary>
   internal sealed class QtMacd : Indicator
   {
      [InputParameter("Period of fast EMA", 0, 1, 999, 1, 0)] public int Fast = 12;
      [InputParameter("Period of slow MA", 1, 1, 999, 1, 0)] public int Slow = 26;
      [InputParameter("Period of signal MA", 2, 1, 999, 1, 0)] public int Signal = 9;
      [InputParameter("MACD line MA type", 3)] public MaMode LineMode = MaMode.EMA;
      [InputParameter("Price type", 4)] public PriceType Source = PriceType.Close;
      [InputParameter("Calculation type", 5)] public IndicatorCalculationType CalculationType = DEFAULT_CALCULATION_TYPE;
      [InputParameter("Signal line MA type", 6)] public MaMode SignalMode = MaMode.SMA;
      private Indicator _fast, _slow, _signal;
      private HistoricalDataCustom _difference;
      public QtMacd() { Name = "Moving Average Convergence/Divergence"; AddLineSeries("OsMA"); AddLineSeries("MACD"); AddLineSeries("Signal"); }
      protected override void OnInit()
      {
         AddIndicator(_fast = Core.Indicators.BuiltIn.MA(Fast, Source, LineMode, CalculationType));
         AddIndicator(_slow = Core.Indicators.BuiltIn.MA(Slow, Source, LineMode, CalculationType));
         _difference = new HistoricalDataCustom(this);
         _difference.AddIndicator(_signal = Core.Indicators.BuiltIn.MA(Signal, PriceType.Close, SignalMode, CalculationType));
      }
      protected override void OnUpdate(UpdateArgs args)
      {
         var longest = Math.Max(Fast, Slow);
         if (Count < longest) return;
         var difference = _fast.GetValue() - _slow.GetValue();
         SetValue(difference, 1);
         _difference[PriceType.Close] = difference;
         if (Count < longest + Signal) return;
         var signal = _signal.GetValue();
         if (double.IsNaN(signal)) return;
         SetValue(signal, 2);
         SetValue(difference - signal, 0);
      }
   }

   /// <summary>Line 0 the RSI, line 1 its average. Simple: sums of the last n changes; Exponential and Wilder: smoothed
   /// with 2 / (n + 1) and 1 / n from the mean of the first n changes.</summary>
   internal sealed class QtRsi : Indicator
   {
      private const int Lookback = 500;
      [InputParameter("RSI period", 0, 1, 9999)] public int Length = 14;
      [InputParameter("Sources prices for the RSI line", 1)] public PriceType Source = PriceType.Close;
      [InputParameter("Mode for the RSI line", 2)] public RSIMode Mode = RSIMode.Exponential;
      [InputParameter("Type of Moving Average", 3)] public MaMode AverageMode = MaMode.SMA;
      [InputParameter("Calculation type", 4)] public IndicatorCalculationType CalculationType = DEFAULT_CALCULATION_TYPE;
      [InputParameter("Smoothing period", 5, 1, 9999)] public int AverageLength = 5;
      private HistoricalDataCustom _line;
      private Indicator _average;
      private double _up, _down, _upBefore, _downBefore;
      public QtRsi() { Name = "Relative Strength Index"; AddLineSeries("RSI Line"); AddLineSeries("MA Line"); }
      protected override void OnInit()
      {
         _line = new HistoricalDataCustom(this);
         _line.AddIndicator(_average = Core.Indicators.BuiltIn.MA(AverageLength, PriceType.Close, AverageMode, CalculationType));
      }
      protected override void OnClear() => _up = _down = _upBefore = _downBefore = 0;

      protected override void OnUpdate(UpdateArgs args)
      {
         if (args.Reason != UpdateReason.NewTick)
         {
            _upBefore = _up;
            _downBefore = _down;
         }
         if (Length <= 0 || Count <= Length) return;
         var alpha = Mode == RSIMode.Wilder ? 1.0 / Length : 2.0 / (Length + 1);
         if (Mode == RSIMode.Simple)
            Sums(0);
         else if (CalculationType == IndicatorCalculationType.ByPeriod && Count > Lookback + Length)
         {
            Sums(Lookback);
            _up /= Length;
            _down /= Length;
            for (var i = Lookback - 1; i >= 0; i--) (_up, _down) = Smooth(_up, _down, i, alpha);
         }
         else if (Count == Length + 1)
         {
            Sums(0);
            _up /= Length;
            _down /= Length;
         }
         else
            (_up, _down) = Smooth(_upBefore, _downBefore, 0, alpha);
         var value = _down == 0 ? (_up == 0 ? 50 : 100) : 100 - 100 / (1 + _up / _down);
         SetValue(value, 0);
         _line[PriceType.Close] = value;
         SetValue(_average.GetValue(), 1);
      }

      private void Sums(int offset)
      {
         _up = _down = 0;
         for (var i = offset; i < offset + Length; i++)
         {
            var change = GetPrice(Source, i) - GetPrice(Source, i + 1);
            if (double.IsNaN(change)) continue;
            if (change > 0) _up += change;
            else _down -= change;
         }
      }

      private (double Up, double Down) Smooth(double up, double down, int offset, double alpha)
      {
         var change = GetPrice(Source, offset) - GetPrice(Source, offset + 1);
         return (up + alpha * (Math.Max(change, 0) - up), down + alpha * (Math.Max(-change, 0) - down));
      }
   }

   /// <summary>Line 0 the ADX, 1 the +DI, 2 the -DI: true range and directional moves smoothed with an EMA of 2n - 1.</summary>
   internal sealed class QtAdx : Indicator
   {
      [InputParameter("Period", 0, 1, 999, 1, 0)] public int Length = 14;
      private HistoricalDataCustom _range, _plus, _minus;
      private Indicator _rangeAverage, _plusAverage, _minusAverage;
      public QtAdx() { Name = "Average Directional Index"; AddLineSeries("ADX"); AddLineSeries("+DI"); AddLineSeries("-DI"); }
      protected override void OnInit()
      {
         (_range, _rangeAverage) = Smoothed();
         (_plus, _plusAverage) = Smoothed();
         (_minus, _minusAverage) = Smoothed();
      }
      private (HistoricalDataCustom, Indicator) Smoothed()
      {
         var data = new HistoricalDataCustom(this);
         var average = Core.Indicators.BuiltIn.EMA(2 * Length - 1, PriceType.Close);
         data.AddIndicator(average);
         return (data, average);
      }
      protected override void OnUpdate(UpdateArgs args)
      {
         if (Count < 2) return;
         double up = High() - High(1), down = Low(1) - Low();
         _range[PriceType.Close] = Math.Max(High(), Close(1)) - Math.Min(Low(), Close(1));
         _plus[PriceType.Close] = up > down && up > 0 ? up : 0;
         _minus[PriceType.Close] = down > up && down > 0 ? down : 0;
         if (Count < Length + 1) return;
         var range = _rangeAverage.GetValue();
         var plus = range != 0 ? 100 * _plusAverage.GetValue() / range : 0;
         var minus = range != 0 ? 100 * _minusAverage.GetValue() / range : 0;
         var dx = plus + minus != 0 ? 100 * Math.Abs(plus - minus) / (plus + minus) : 0;
         SetValue(Count > (2 * Length - 1) * 2 ? (GetValue(1) * (Length - 1) + dx) / Length : dx, 0);
         SetValue(plus, 1);
         SetValue(minus, 2);
      }
   }

   /// <summary>An exponential average whose factor follows the efficiency ratio of the last n prices.</summary>
   internal sealed class QtKama : Indicator
   {
      [InputParameter("Period", 0, 1, 9999)] public int Length = 10;
      [InputParameter("Fast EMA", 1, 1, 500, 1, 0)] public int Fast = 2;
      [InputParameter("Slow EMA", 2, 1, 500, 1, 0)] public int Slow = 30;
      [InputParameter("Sources prices for MA", 5)] public PriceType Source = PriceType.Close;
      private const double Power = 2;
      private HistoricalDataCustom _value;
      public QtKama() { Name = "Kaufman Adaptive Moving Average"; AddLineSeries("KAMA'Line"); }
      protected override void OnInit() => _value = new HistoricalDataCustom(this);
      protected override void OnUpdate(UpdateArgs args)
      {
         var price = GetPrice(Source);
         _value[PriceType.Close] = price;
         if (Count <= Length) return;
         double noise = 0;
         for (var i = 0; i < Length; i++) noise += Math.Abs(GetPrice(Source, i) - GetPrice(Source, i + 1));
         var ratio = noise != 0 ? Math.Abs(price - GetPrice(Source, Length)) / noise : 0;
         double slow = 2.0 / (Slow + 1), fast = 2.0 / (Fast + 1);
         var factor = Math.Min(Math.Pow(ratio * (fast - slow) + slow, Power), 1);
         var before = _value[PriceType.Close, 1];
         var value = before + factor * (price - before);
         _value[PriceType.Close] = value;
         SetValue(value);
      }
   }

   /// <summary>Volume weighted mean price since the start of the trading day.</summary>
   internal sealed class QtVwap : Indicator
   {
      private double _sum, _volume, _sumBefore, _volumeBefore;
      private long _day = long.MinValue;
      public QtVwap() { Name = "Volume Weighted Average Price"; AddLineSeries("VWAP"); }
      protected override void OnClear() { _sum = _volume = _sumBefore = _volumeBefore = 0; _day = long.MinValue; }
      protected override void OnUpdate(UpdateArgs args)
      {
         if (args.Reason != UpdateReason.NewTick)
         {
            _sumBefore = _sum;
            _volumeBefore = _volume;
            var day = QtTime.Bar(Symbol, Period.DAY1, Time().Ticks).Start;
            if (day != _day)
            {
               _day = day;
               _sumBefore = _volumeBefore = 0;
            }
         }
         _sum = _sumBefore + Typical() * Volume();
         _volume = _volumeBefore + Volume();
         if (_volume > 0) SetValue(_sum / _volume);
      }
   }

   /// <summary>Turning points `Deviation` per cent apart, joined by straight lines: the values between the last two turns
   /// are drawn again with every update, as the platform does.</summary>
   internal sealed class QtZigZag : Indicator
   {
      [InputParameter("Percent Deviation", 0, 0.01, 100.0, 0.01, 2)] public double Deviation = 0.1;
      private int _length, _since, _direction;
      private double _turn;
      public QtZigZag() { Name = "ZigZag"; AddLineSeries("ZZ'Line"); }
      protected override void OnInit() { _length = _since = 0; _direction = 1; _turn = 0; }
      protected override void OnUpdate(UpdateArgs args)
      {
         if (args.Reason != UpdateReason.NewTick) { _length++; _since++; }
         double high = High(), low = Low();
         var extreme = _direction == 1 ? high : low;
         if (_direction == 1 ? extreme >= _turn : extreme <= _turn)
         {
            _turn = extreme;
            _since = 0;
            Draw(_length + 1);
            return;
         }
         var opposite = _direction == 1 ? low : high;
         if (_direction == 1 ? opposite > _turn * (1 - Deviation / 100) : opposite < _turn * (1 + Deviation / 100))
            return;
         _turn = opposite;
         _direction = -_direction;
         _length = _since;
         _since = 0;
         Draw(_length + 1);
      }
      private void Draw(int bars)
      {
         if (bars > Count - 1) return;
         var end = _direction == 1 ? High() : Low();
         var start = bars > 1 ? (_direction == 1 ? Low(bars - 1) : High(bars - 1)) : end;
         for (var i = 0; i < bars; i++) SetValue(end + (start - end) * i / Math.Max(bars - 1, 1), 0, i);
      }
   }
}
