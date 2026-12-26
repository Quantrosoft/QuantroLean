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
using System.Collections;
using System.Collections.Generic;
using System.Drawing;
using System.Globalization;
using QuantroLean.MultiChartsShim;

// QuantroLean's own implementation of the MultiCharts .NET (PowerLanguage .NET) strategy API, written from the API
// the strategies of the bot corpus use: a strategy's source compiles against it unchanged and runs on Lean through
// QuantroLean.MultiChartsHost. Behaviour that the API names but does not define (fills, defaults) is the engine's
// (QuantroLean.MultiChartsShim.McEngine), documented there.
namespace PowerLanguage
{
   // ---------------------------------------------------------------------------------------------- attributes

   [AttributeUsage(AttributeTargets.Property | AttributeTargets.Field)]
   public sealed class InputAttribute : Attribute
   {
      public InputAttribute() { }
      public InputAttribute(string name) { Name = name; }
      public string Name { get; }
   }

   public enum IOGMode { Default, Disabled, Enabled }

   [AttributeUsage(AttributeTargets.Class)]
   public sealed class IOGModeAttribute : Attribute
   {
      public IOGModeAttribute(IOGMode mode) { Mode = mode; }
      public IOGMode Mode { get; }
   }

   [AttributeUsage(AttributeTargets.Class)]
   public sealed class SameAsSymbolAttribute : Attribute
   {
      public SameAsSymbolAttribute() { }
      public SameAsSymbolAttribute(bool value) { }
   }

   [AttributeUsage(AttributeTargets.Class)]
   public sealed class MouseEventsAttribute : Attribute
   {
      public MouseEventsAttribute() { }
      public MouseEventsAttribute(bool value) { }
   }

   [AttributeUsage(AttributeTargets.Class)]
   public sealed class RecoverDrawingsAttribute : Attribute
   {
      public RecoverDrawingsAttribute() { }
      public RecoverDrawingsAttribute(bool value) { }
   }

   [AttributeUsage(AttributeTargets.Class)]
   public sealed class CalcAtOpenNextBarAttribute : Attribute
   {
      public CalcAtOpenNextBarAttribute() { Value = true; }
      public CalcAtOpenNextBarAttribute(bool value) { Value = value; }
      public bool Value { get; }
   }

   [AttributeUsage(AttributeTargets.Class)]
   public sealed class UpdateOnEveryTickAttribute : Attribute
   {
      public UpdateOnEveryTickAttribute() { }
      public UpdateOnEveryTickAttribute(bool value) { }
   }

   [AttributeUsage(AttributeTargets.Class)]
   public sealed class AllowSendOrdersAlwaysAttribute : Attribute
   {
      public AllowSendOrdersAlwaysAttribute() { }
      public AllowSendOrdersAlwaysAttribute(bool value) { }
   }

   // ---------------------------------------------------------------------------------------------- enums

   public enum EOrderAction { Buy, Sell, SellShort, BuyToCover }
   public enum EMarketPositionSide { Flat, Long, Short }
   public enum ESpecOrdersMode { PerContract, PerPosition }
   public enum EBarState { None, Open, Inside, Close }
   public enum EResolution { Tick, Minute, Hour, Day, Week, Month, Quarter, Year, Second, Volume, Range, Point, Kagi, Renko }
   public enum EApplicationCode { Unknown, Charting, Scanner, Portfolio, Optimization }
   public enum CalculationReason { Default, Timer, MouseLClick, MouseRClick, OrderFilled, MarketPositionChange, LeftMouseClick, RightMouseClick }
   public enum EOrderCategory { Market, Limit, Stop, StopLimit }
   public enum EPlotShapes { Line, Histogram, Point, Cross, BarHigh, BarLow, LeftTick, RightTick, Dot }
   public enum ETextStyleH { Left, Right, Center }
   public enum ETextStyleV { Above, Below, Center }
   public enum EBarStatus { Open, Inside, Close }
   public enum ETLStyle { ToolSolid, ToolDashed, ToolDotted, ToolDashed2, ToolDashed3 }
   /// <summary>Whose drawings a query returns; a backtest has no manual drawings, only the study's own.</summary>
   public enum EDrawingSource { AnyTechOrManual, AnyTech, CurrentTech, CurrentTechOrManual, Manual }

   // ---------------------------------------------------------------------------------------------- series

   public interface ISeries<T>
   {
      T this[int barsAgo] { get; }
      /// <summary>The current bar's value, as [0].</summary>
      T Value { get; }
   }

   public interface IVar<T>
   {
      T Value { get; set; }
   }

   /// <summary>A value per bar: it starts each bar with the value of the bar before (a variable keeps its value from
   /// bar to bar), [0] is the current bar's.</summary>
   public class VariableSeries<T> : ISeries<T>, IVar<T>
   {
      private readonly CStudyControl _owner;
      private readonly int _data;
      private readonly List<T> _values = new List<T>();
      private int _bar = -1;

      public VariableSeries(IStudy owner) : this(owner, default(T)) { }
      public VariableSeries(IStudy owner, T defaultValue) : this(owner, defaultValue, 0, false) { }
      public VariableSeries(IStudy owner, T defaultValue, int dataStream) : this(owner, defaultValue, dataStream, false) { }
      /// <summary>[SERIES-OF-DATA] dataStream above 1: a value per bar of that data series, so [1] is the value at its
      /// bar before, not at the chart's.</summary>
      public VariableSeries(IStudy owner, T defaultValue, int dataStream, bool updateOnEveryTick)
      {
         _owner = owner as CStudyControl;
         _data = dataStream;
         DefaultValue = defaultValue;
      }

      public T DefaultValue { get; set; }

      private void Sync()
      {
         var bar = _owner == null ? 0 : _data > 1 ? Math.Max(0, _owner.McDataIndex(_data)) : _owner.McBarIndex;
         if (_bar == bar)
            return;
         if (_bar > bar)   // a new run of the study (max bars back restart) never reuses a series
            throw new InvalidOperationException("[MCSHIM] a VariableSeries outlived its study's run. No fallback.");
         var carry = _values.Count == 0 ? DefaultValue : _values[_values.Count - 1];
         while (_values.Count < bar + 1)
            _values.Add(carry);
         _bar = bar;
      }

      public T Value
      {
         get { Sync(); return _values[_bar]; }
         set { Sync(); _values[_bar] = value; }
      }

      public T this[int barsAgo]
      {
         get
         {
            Sync();
            if (barsAgo < 0)
               throw new ArgumentOutOfRangeException(nameof(barsAgo), "[MCSHIM] a series has no future values.");
            _owner?.McCheckBarsBack(barsAgo);
            var i = _bar - barsAgo;
            return i < 0 ? DefaultValue : _values[i];
         }
      }

      public override string ToString() => Convert.ToString(Value, CultureInfo.InvariantCulture);
   }

   /// <summary>A variable of the study (no history).</summary>
   public class VariableObject<T> : IVar<T>
   {
      public VariableObject(IStudy owner) : this(owner, default(T)) { }
      public VariableObject(IStudy owner, T defaultValue) { DefaultValue = defaultValue; Value = defaultValue; }
      public VariableObject(IStudy owner, T defaultValue, int dataStream) : this(owner, defaultValue) { }
      public T DefaultValue { get; set; }
      public T Value { get; set; }
      public override string ToString() => Convert.ToString(Value, CultureInfo.InvariantCulture);
   }

   /// <summary>A series whose value per bar is a function's.</summary>
   public sealed class SeriesExpression<T> : ISeries<T>
   {
      private readonly Func<int, T> _get;
      public SeriesExpression(Func<int, T> get) { _get = get; }
      public T this[int barsAgo] => _get(barsAgo);
      public T Value => _get(0);
   }

   public interface IROList<T> : IEnumerable<T>
   {
      int Count { get; }
      T this[int index] { get; }
   }

   internal sealed class ROList<T> : IROList<T>
   {
      private readonly IList<T> _items;
      public ROList(IList<T> items) { _items = items; }
      public int Count => _items.Count;
      public T this[int index] => _items[index];
      public IEnumerator<T> GetEnumerator() => _items.GetEnumerator();
      IEnumerator IEnumerable.GetEnumerator() => _items.GetEnumerator();
   }

   // ---------------------------------------------------------------------------------------------- orders

   /// <summary>The size of an order: the strategy's default size, the size given at Send (UserSpecified) or a fixed
   /// number of contracts.</summary>
   public sealed class Contracts
   {
      internal enum Kind { Default, UserSpecified, Fixed }

      private Contracts(Kind kind, int lots) { McKind = kind; McLots = lots; }

      internal Kind McKind { get; }
      internal int McLots { get; }

      public static Contracts Default { get; } = new Contracts(Kind.Default, 0);
      public static Contracts UserSpecified { get; } = new Contracts(Kind.UserSpecified, 0);
      public static Contracts CreateUserSpecified(int lots) => new Contracts(Kind.Fixed, lots);
      public static Contracts CreateUserSpecified(double lots) => new Contracts(Kind.Fixed, (int)lots);

      public bool IsDefault => McKind == Kind.Default;
      public bool IsUserSpecified => McKind != Kind.Default;
      public int Value => McLots;
   }

   /// <summary>What an exit order closes: every entry (FromAll), the entries of one entry order (FromEntry) or the
   /// position as a whole (Total).</summary>
   public sealed class OrderExit
   {
      internal enum Kind { FromAll, FromEntry, Total }

      private OrderExit(Kind kind, IOrderObject entry) { McKind = kind; McEntry = entry; }

      internal Kind McKind { get; }
      internal IOrderObject McEntry { get; }

      public static OrderExit FromAll { get; } = new OrderExit(Kind.FromAll, null);
      public static OrderExit Total { get; } = new OrderExit(Kind.Total, null);
      public static OrderExit FromEntry(IOrderObject entry) => new OrderExit(Kind.FromEntry, entry);
   }

   public struct SOrderParameters
   {
      public SOrderParameters(EOrderAction action) : this(Contracts.Default, null, action, null) { }
      public SOrderParameters(Contracts lots, EOrderAction action) : this(lots, null, action, null) { }
      public SOrderParameters(Contracts lots, EOrderAction action, OrderExit exitInfo) : this(lots, null, action, exitInfo) { }
      public SOrderParameters(Contracts lots, string name, EOrderAction action) : this(lots, name, action, null) { }
      public SOrderParameters(Contracts lots, string name, EOrderAction action, OrderExit exitInfo)
      {
         Lots = lots ?? Contracts.Default;
         Name = name;
         Action = action;
         ExitInfo = exitInfo ?? OrderExit.FromAll;
      }

      public Contracts Lots { get; }
      public string Name { get; }
      public EOrderAction Action { get; }
      public OrderExit ExitInfo { get; }
   }

   public interface IOrderObject
   {
      int ID { get; }
      SOrderParameters Info { get; }
   }

   public interface IOrderMarket : IOrderObject
   {
      void Send();
      void Send(int numLots);
      void Send(string newName);
      void Send(string newName, int numLots);
   }

   public interface IOrderPriced : IOrderObject
   {
      void Send(double price);
      void Send(double price, int numLots);
      void Send(string newName, double price);
      void Send(string newName, double price, int numLots);
   }

   public interface IOrderStopLimit : IOrderObject
   {
      void Send(double stopPrice, double limitPrice);
      void Send(double stopPrice, double limitPrice, int numLots);
      void Send(string newName, double stopPrice, double limitPrice);
      void Send(string newName, double stopPrice, double limitPrice, int numLots);
   }

   public interface IOrderCreator
   {
      IOrderMarket MarketNextBar(SOrderParameters orderParams);
      IOrderMarket MarketThisBar(SOrderParameters orderParams);
      IOrderPriced Limit(SOrderParameters orderParams);
      IOrderPriced Stop(SOrderParameters orderParams);
      IOrderStopLimit StopLimit(SOrderParameters orderParams);
   }

   // ---------------------------------------------------------------------------------------------- instrument

   public interface IInstrumentSettings
   {
      string Name { get; }
      string Description { get; }
      string DataFeed { get; }
      string Exchange { get; }
      double MinMove { get; }
      double PriceScale { get; }
      double BigPointValue { get; }
      double PointValue { get; }
      Resolution Resolution { get; }
      MTPA_MCSymbolInfo2 ASymbolInfo2 { get; }
      string SessionName { get; }
      RequestTimeZone TimeZone { get; }
      ESymbolCategory Category { get; }
      BuildVolumeOn BVO { get; }
   }

   public struct Resolution
   {
      public Resolution(EResolution type, int size) { Type = type; Size = size; }
      public EResolution Type { get; set; }
      public int Size { get; set; }
      public ChartType ChartType { get; set; }
      /// <summary>None: no data series of a run is a cumulative delta chart.</summary>
      public DeltaType DeltaType => DeltaType.None;
      /// <summary>True for a resolution made with volume delta or footprint levels.</summary>
      public bool HaveDelta { get; private set; }
      public static Resolution CreateFootPrint(EResolution type, int size, CumulativeDeltaChartType delta, FootPrintChartType footPrint, bool percent) =>
         new Resolution(type, size) { HaveDelta = true };

      /// <summary>The time a bar covers; zero for a bar that no clock ends.</summary>
      public TimeSpan Duration()
      {
         switch (Type)
         {
            case EResolution.Second: return TimeSpan.FromSeconds(Size);
            case EResolution.Minute: return TimeSpan.FromMinutes(Size);
            case EResolution.Hour: return TimeSpan.FromHours(Size);
            case EResolution.Day: return TimeSpan.FromDays(Size);
            case EResolution.Week: return TimeSpan.FromDays(7 * Size);
            case EResolution.Month: return TimeSpan.FromDays(30 * Size);
            case EResolution.Quarter: return TimeSpan.FromDays(91 * Size);
            case EResolution.Year: return TimeSpan.FromDays(365 * Size);
            default: return TimeSpan.Zero;
         }
      }

      public static bool operator ==(Resolution a, Resolution b) => a.Type == b.Type && a.Size == b.Size && a.ChartType == b.ChartType;
      public static bool operator !=(Resolution a, Resolution b) => !(a == b);
      public override bool Equals(object other) => other is Resolution r && this == r;
      public override int GetHashCode() => ((int)Type * 397) ^ Size;
   }

   public interface IInstrument
   {
      ISeries<double> Open { get; }
      ISeries<double> High { get; }
      ISeries<double> Low { get; }
      ISeries<double> Close { get; }
      ISeries<DateTime> Time { get; }
      ISeries<double> Volume { get; }
      ISeries<double> Ticks { get; }
      ISeries<double> UpTicks { get; }
      ISeries<double> DownTicks { get; }
      ISeries<double> OpenInt { get; }
      double OpenValue { get; }
      double HighValue { get; }
      double LowValue { get; }
      double CloseValue { get; }
      DateTime TimeValue { get; }
      double VolumeValue { get; }
      double TicksValue { get; }
      int CurrentBar { get; }
      int CurrentBarAbsolute();
      EBarState Status { get; }
      bool LastBarOnChart { get; }
      bool LastBarInSession { get; }
      double Point { get; }
      IInstrumentSettings Info { get; }
      DateTime BarUpdateTime { get; }
      long TickIDValue { get; }
      IInstrumentData FullSymbolData { get; }
      IROList<SessionObject> Sessions { get; }
      InstrumentDataRequest Request { get; }
      IStatusLine StatusLine { get; }
      double OpenNextBar();
      DateTime TimeNextBar();
   }

   // ---------------------------------------------------------------------------------------------- positions

   public interface IOrder
   {
      string Name { get; }
      double Price { get; }
      DateTime Time { get; }
      int BarNumber { get; }
      int Contracts { get; }
      EOrderAction Action { get; }
      bool IsLong { get; }
   }

   public interface ITrade
   {
      IOrder EntryOrder { get; }
      IOrder ExitOrder { get; }
      double Profit { get; }
      bool IsOpen { get; }
      bool IsLong { get; }
      double Commission { get; }
      double CommissionValue { get; }
   }

   public interface IMarketPosition
   {
      int Value { get; }
      int OpenLots { get; }
      EMarketPositionSide Side { get; }
      double OpenProfit { get; }
      double Profit { get; }
      double MaxRunUp { get; }
      double MaxDrawDown { get; }
      IROList<ITrade> OpenTrades { get; }
      IROList<ITrade> ClosedTrades { get; }
   }

   public interface IStrategyPerformance
   {
      int MarketPosition { get; }
      double AvgEntryPrice { get; }
      int MarketPositionAtBroker { get; }
      double AvgEntryPriceAtBroker { get; }
      int MarketPositionAtBrokerForTheStrategy { get; }
      double AvgEntryPriceAtBrokerForTheStrategy { get; }
      double ClosedEquity { get; }
      double OpenEquity { get; }
      double NetProfit { get; }
      double GrossProfit { get; }
      double GrossLoss { get; }
      int TotalTrades { get; }
      int NumWinTrades { get; }
      int NumLossTrades { get; }
      double MaxDrawDown { get; }
      string[] Signals { get; }
   }

   // ---------------------------------------------------------------------------------------------- environment

   public interface IExecInfo
   {
      /// <summary>[MBB-SET] a strategy can assign it, as on the platform, but the assignment has no effect there: a
      /// signal's maximum bars back comes from its properties (here: auto-detected).</summary>
      int MaxBarsBack { get; set; }
      int BaseDataNumber { get; }
   }

   public interface IEnvironment
   {
      bool IsRealTimeCalc { get; }
      bool IsAutoTradingMode { get; }
      bool Optimizing { get; }
      bool OrderConfirmationRequired { get; }
      bool IOGEnabled { get; }
      EApplicationCode ApplicationCode { get; }
      CalculationReason CalcReason { get; }
      DateTime RightScreenTime { get; }
      DateTime LeftScreenTime { get; }
      double HighestScaleValue { get; }
      double LowestScaleValue { get; }
      IntPtr ChartWindowHWND { get; }
   }

   public interface IOutput
   {
      void Write(string format, params object[] args);
      void WriteLine(string format, params object[] args);
      void WriteLine();
      void Clear();
   }

   public interface IExecControl
   {
      void RecalcLastBarAfter(TimeSpan interval);
      void Recalculate();
   }

   // ---------------------------------------------------------------------------------------------- drawings

   public struct ChartPoint
   {
      public ChartPoint(DateTime time, double price) { Time = time; Price = price; BarNumber = 0; }
      public ChartPoint(int barNumber, DateTime time, double price) { Time = time; Price = price; BarNumber = barNumber; }
      public DateTime Time { get; set; }
      public double Price { get; set; }
      public int BarNumber { get; set; }
   }

   public interface IDrawObject
   {
      bool Delete();
      bool Exist { get; }
      int ID { get; }
      Color Color { get; set; }
   }

   public interface ITrendLineObject : IDrawObject
   {
      ChartPoint Begin { get; set; }
      ChartPoint End { get; set; }
      int Size { get; set; }
      ETLStyle Style { get; set; }
      bool ExtLeft { get; set; }
      bool ExtRight { get; set; }
      double PriceValue(DateTime time);
   }

   public interface ITextObject : IDrawObject
   {
      ChartPoint Location { get; set; }
      string Text { get; set; }
      ETextStyleH HStyle { get; set; }
      ETextStyleV VStyle { get; set; }
      Color BGColor { get; set; }
      int Size { get; set; }
   }

   public interface IArrowObject : IDrawObject
   {
      ChartPoint Location { get; set; }
      bool Direction { get; set; }
      string Text { get; set; }
      int Size { get; set; }
   }

   public interface IRectangleObject : IDrawObject
   {
      ChartPoint Begin { get; set; }
      ChartPoint End { get; set; }
   }

   public interface ITrendLineContainer
   {
      ITrendLineObject Create(ChartPoint begin, ChartPoint end);
      ITrendLineObject Create(ChartPoint begin, ChartPoint end, int dataStream);
      ITrendLineObject Create(ChartPoint begin, ChartPoint end, bool isRealTime);
      IEnumerable<ITrendLineObject> Active { get; }
      IEnumerable<ITrendLineObject> GetTrendLineObjects(EDrawingSource source);
   }

   public interface ITextContainer
   {
      ITextObject Create(ChartPoint location, string text);
      ITextObject Create(ChartPoint location, string text, int dataStream);
      ITextObject Create(ChartPoint location, string text, bool isRealTime);
      IEnumerable<ITextObject> Active { get; }
   }

   public interface IArrowContainer
   {
      IArrowObject Create(ChartPoint location, bool down);
      IArrowObject Create(ChartPoint location, bool down, int dataStream);
      IEnumerable<IArrowObject> Active { get; }
   }

   public interface IRectangleContainer
   {
      IRectangleObject Create(ChartPoint begin, ChartPoint end);
      IEnumerable<IRectangleObject> Active { get; }
   }

   /// <summary>Drawings have no effect on a backtest: they are kept as objects a strategy can read back.</summary>
   internal sealed class Drawing : ITrendLineObject, ITextObject, IArrowObject, IRectangleObject
   {
      private static int s_next;
      public Drawing() { ID = ++s_next; Exist = true; }
      public bool Delete() { var was = Exist; Exist = false; return was; }
      public bool Exist { get; private set; }
      public int ID { get; }
      public Color Color { get; set; }
      public ChartPoint Begin { get; set; }
      public ChartPoint End { get; set; }
      public int Size { get; set; }
      public ETLStyle Style { get; set; }
      public bool ExtLeft { get; set; }
      public bool ExtRight { get; set; }
      public ChartPoint Location { get; set; }
      public string Text { get; set; }
      public ETextStyleH HStyle { get; set; }
      public ETextStyleV VStyle { get; set; }
      public Color BGColor { get; set; }
      public bool Direction { get; set; }

      public double PriceValue(DateTime time)
      {
         var span = (End.Time - Begin.Time).TotalSeconds;
         if (span == 0)
            return Begin.Price;
         return Begin.Price + (End.Price - Begin.Price) * (time - Begin.Time).TotalSeconds / span;
      }
   }

   internal sealed class Drawings : ITrendLineContainer, ITextContainer, IArrowContainer, IRectangleContainer
   {
      private readonly List<Drawing> _all = new List<Drawing>();

      private Drawing Add(Drawing d) { _all.Add(d); return d; }

      public ITrendLineObject Create(ChartPoint begin, ChartPoint end) => Add(new Drawing { Begin = begin, End = end });
      public ITrendLineObject Create(ChartPoint begin, ChartPoint end, int dataStream) => Create(begin, end);
      public ITrendLineObject Create(ChartPoint begin, ChartPoint end, bool isRealTime) => Create(begin, end);
      public ITextObject Create(ChartPoint location, string text) => Add(new Drawing { Location = location, Text = text });
      public ITextObject Create(ChartPoint location, string text, int dataStream) => Create(location, text);
      public ITextObject Create(ChartPoint location, string text, bool isRealTime) => Create(location, text);
      public IArrowObject Create(ChartPoint location, bool down) => Add(new Drawing { Location = location, Direction = down });
      public IArrowObject Create(ChartPoint location, bool down, int dataStream) => Create(location, down);
      IRectangleObject IRectangleContainer.Create(ChartPoint begin, ChartPoint end) => Add(new Drawing { Begin = begin, End = end });

      IEnumerable<ITrendLineObject> ITrendLineContainer.Active => _all.FindAll(d => d.Exist);
      public IEnumerable<ITrendLineObject> GetTrendLineObjects(EDrawingSource source) =>
         source == EDrawingSource.Manual ? new List<ITrendLineObject>() : _all.FindAll(d => d.Exist).ConvertAll(d => (ITrendLineObject)d);
      IEnumerable<ITextObject> ITextContainer.Active => _all.FindAll(d => d.Exist);
      IEnumerable<IArrowObject> IArrowContainer.Active => _all.FindAll(d => d.Exist);
      IEnumerable<IRectangleObject> IRectangleContainer.Active => _all.FindAll(d => d.Exist);
   }

   // ---------------------------------------------------------------------------------------------- plots

   public sealed class PlotAttributes
   {
      public PlotAttributes(string name) { Name = name; }
      public PlotAttributes(string name, EPlotShapes shape, Color color) { Name = name; }
      public PlotAttributes(string name, EPlotShapes shape, Color fgColor, Color bgColor, int width, int style, bool showLastPriceMarker)
      { Name = name; }
      public PlotAttributes(int number) { Name = "Plot" + number; }
      public string Name { get; }
   }

   public interface IPlotObject
   {
      void Set(double value);
      void Set(int barsAgo, double value);
      void Set(double value, Color color);
      void Set(int barsAgo, double value, Color color);
      void Reset();
      ISeries<double> Values { get; }
      string Name { get; }
   }

   internal sealed class PlotObject : IPlotObject
   {
      private readonly Dictionary<int, double> _values = new Dictionary<int, double>();
      private readonly CStudyControl _owner;
      public PlotObject(CStudyControl owner, string name) { _owner = owner; Name = name; Values = new SeriesExpression<double>(Get); }
      public string Name { get; }
      public ISeries<double> Values { get; }
      private double Get(int ago) => _values.TryGetValue(_owner.McBarIndex - ago, out var v) ? v : 0;
      public void Set(double value) => _values[_owner.McBarIndex] = value;
      public void Set(int barsAgo, double value) => _values[_owner.McBarIndex - barsAgo] = value;
      public void Set(double value, Color color) => Set(value);
      public void Set(int barsAgo, double value, Color color) => Set(barsAgo, value);
      public void Reset() => _values.Remove(_owner.McBarIndex);
   }
}
