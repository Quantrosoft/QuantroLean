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
// Ninja7Shim - the types NinjaTrader 7 scripts name beside their base class: bars and sessions, order fields, plots,
// drawing objects, attributes (see Script.cs).
using System;
using System.Collections.Generic;
using System.Drawing;
using System.Globalization;
using NinjaTrader.Cbi;
using NinjaTrader.Data;
using NinjaTrader.NinjaScript;

namespace NinjaTrader
{
   /// <summary>The grid category of a script's property; a grid shows it, nothing else reads it.</summary>
   [AttributeUsage(AttributeTargets.All)]
   public sealed class GridCategoryAttribute : System.ComponentModel.CategoryAttribute
   {
      public GridCategoryAttribute(string category) : base(category) { }
   }

   /// <summary>Members of NinjaTrader 7 that NinjaTrader 8 renamed, on the shim's types.</summary>
   public static class Nt7Members
   {
      public static void Set<T>(this Series<T> series, T value) => series[0] = value;
      public static bool ContainsValue<T>(this ISeries<T> series, int barsAgo) => series.IsValidDataPoint(barsAgo);
      /// <summary>The value at a bar (the bar's index, not bars ago), the type's default where the series has none: scripts
      /// of the corpus loop to Count included.</summary>
      public static T Get<T>(this ISeries<T> series, int barIndex)
         => series is Series<T> own ? own.GetValueAt(barIndex)
          : barIndex >= 0 && barIndex < series.Count ? series[series.Count - 1 - barIndex] : default;

      /// <summary>Whether a series has a value at a bar (the bar's index, not bars ago).</summary>
      public static bool IsValidPlot<T>(this ISeries<T> series, int barIndex)
         => barIndex >= 0 && barIndex < series.Count && series.IsValidDataPointAt(barIndex);

      /// <summary>The platform's commission table for a broker; it is empty until a user fills it.</summary>
      public static double GetCommission(this MasterInstrument instrument, double quantity, Provider provider) => 0;

      public static double Round2TickSize(this MasterInstrument instrument, double price) => instrument.RoundToTickSize(price);

      /// <summary>The unrealized profit of the position at a price.</summary>
      public static double GetProfitLoss(this Position position, double price, PerformanceUnit unit)
         => position.GetUnrealizedProfitLoss(unit, price);

      /// <summary>The market data of an event's instrument: its last trade, bid and ask.</summary>
      extension(MarketDataEventArgs e)
      {
         public MarketData MarketData => new MarketData(e);
      }
      /// <summary>The order book of an event: empty, a backtest of the corpus has no depth data.</summary>
      extension(MarketDepthEventArgs e)
      {
         public MarketDepth MarketDepth => MarketDepth.Empty;
         public string MarketMaker => "";
      }

      extension(SystemPerformance performance)
      {
         public TradeCollection RealtimeTrades => performance.RealTimeTrades;
      }
      extension(NinjaTrader.NinjaScript.Indicators.Plot plot)
      {
         public Pen Pen { get => NinjaTrader.Gui.Chart.PlotPens.Of(plot); set => NinjaTrader.Gui.Chart.PlotPens.Give(plot, value); }
      }
      extension(NinjaTrader.NinjaScript.Indicators.Line line)
      {
         public Pen Pen { get => NinjaTrader.Gui.Chart.PlotPens.Of(line); set => NinjaTrader.Gui.Chart.PlotPens.Give(line, value); }
      }
   }
}

namespace NinjaTrader.Cbi
{
   public partial class Order
   {
      private static long _tokens;
      /// <summary>NinjaTrader 7's key of an order that stays the same over its life.</summary>
      public string Token { get; } = "T" + System.Threading.Interlocked.Increment(ref _tokens).ToString(CultureInfo.InvariantCulture);
      public double AvgFillPrice => AverageFillPrice;
      public bool OverFill => false;
      public bool LiveUntilCancelled => IsLiveUntilCancelled;
      public ErrorCode Error { get; internal set; } = ErrorCode.NoError;
      public string NativeError { get; internal set; } = "";
   }

   public partial class Execution
   {
      public string Token => ExecutionId;
   }

   public partial class Position
   {
      public Position() { }
      public Position(Account account, Instrument instrument, MarketPosition marketPosition, int quantity, Currency currency, double avgPrice)
      {
         Account = account;
         Instrument = instrument;
         MarketPosition = marketPosition;
         Quantity = quantity;
         Currency = currency;
         AveragePrice = avgPrice;
      }
      public double AvgPrice { get => AveragePrice; set => AveragePrice = value; }
      public Currency Currency { get; set; } = Currency.UsDollar;
   }

   public static class Globals
   {
      public static readonly DateTime MinDate = new DateTime(1800, 1, 1);
      public static readonly DateTime MaxDate = new DateTime(2099, 12, 1);
      public static System.Collections.ObjectModel.Collection<Account> Accounts => Account.All;
   }
}

namespace NinjaTrader.Data
{
   public partial class BarsPeriod
   {
      public BarsPeriod() { }
      public BarsPeriod(BarsPeriodType id, int value, MarketDataType marketDataType)
      {
         BarsPeriodType = id;
         Value = value;
         MarketDataType = marketDataType;
      }
      public BarsPeriodType Id { get => BarsPeriodType; set => BarsPeriodType = value; }
      public BarsPeriodType BasePeriodType { get => BaseBarsPeriodType; set => BaseBarsPeriodType = value; }
      public int BasePeriodValue { get => BaseBarsPeriodValue; set => BaseBarsPeriodValue = value; }
   }

   public sealed class MarketData
   {
      internal MarketData(MarketDataEventArgs e)
      {
         Ask = Of(MarketDataType.Ask, e.Ask, e);
         Bid = Of(MarketDataType.Bid, e.Bid, e);
         Last = Of(MarketDataType.Last, e.Last, e);
      }
      private static MarketDataEventArgs Of(MarketDataType type, double price, MarketDataEventArgs e)
         => type == e.MarketDataType ? e : new MarketDataEventArgs
         {
            MarketDataType = type, Price = price, Ask = e.Ask, Bid = e.Bid, Last = e.Last, Time = e.Time, Instrument = e.Instrument,
         };
      public MarketDataEventArgs Ask { get; }
      public MarketDataEventArgs Bid { get; }
      public MarketDataEventArgs Last { get; }
   }

   public sealed class MarketDepth
   {
      internal static readonly MarketDepth Empty = new MarketDepth();
      public List<MarketDepthEventArgs> Ask { get; } = new List<MarketDepthEventArgs>();
      public List<MarketDepthEventArgs> Bid { get; } = new List<MarketDepthEventArgs>();
   }

   /// <summary>[NT7-DAY-BAR] One trading day of a bar series, up to the bar being processed.</summary>
   public sealed class DayBar
   {
      public double Open { get; internal set; }
      public double High { get; internal set; }
      public double Low { get; internal set; }
      public double Close { get; internal set; }
      public double Volume { get; internal set; }
      public DateTime Time { get; internal set; }

      internal void Take(Bars bars, int index)
      {
         double high = bars.GetHigh(index), low = bars.GetLow(index);
         if (Volume == 0 && Time == default) { Open = bars.GetOpen(index); High = high; Low = low; }
         if (high > High) High = high;
         if (low < Low) Low = low;
         Close = bars.GetClose(index);
         Volume += bars.Volume.GetValueAt(index);
         Time = bars.GetTime(index);
      }
      internal DayBar Copy() => (DayBar)MemberwiseClone();
   }

   /// <summary>The sessions of a bar series as NinjaTrader 7 scripts ask for them.</summary>
   public sealed class BarsSession
   {
      private readonly SessionIterator _sessions;
      private readonly Bars _bars;
      internal BarsSession(Bars bars) { _bars = bars; _sessions = new SessionIterator { Bars = bars }; }

      /// <summary>Begin and end of the session <paramref name="time"/> lies in.</summary>
      public void GetNextBeginEnd(DateTime time, out DateTime sessionBegin, out DateTime sessionEnd)
      {
         _sessions.GetNextSession(time, true);
         sessionBegin = NextBegin = _sessions.ActualSessionBegin;
         sessionEnd = NextEnd = _sessions.ActualSessionEnd;
      }
      /// <summary>Begin and end of the session of a bar; a bar stamped at the session's end belongs to it.</summary>
      public void GetNextBeginEnd(Bars bars, int barsAgo, out DateTime sessionBegin, out DateTime sessionEnd)
         => GetNextBeginEnd(bars.GetTime(bars.Time.HeadIndex - barsAgo).AddTicks(-1), out sessionBegin, out sessionEnd);

      public DateTime NextBegin { get; private set; }
      public DateTime NextEnd { get; private set; }
      public string TemplateName => _bars.TradingHours?.Name;
      public TimeZoneInfo TimeZoneInfo => _bars.TradingHours?.SessionEndTimeZone;
   }

   public partial class Bars
   {
      public bool FirstBarOfSession => IsFirstBarOfSession;
      public int BarsSinceSession => BarsSinceNewTradingDay;
      public bool SessionBreak => IsResetOnNewTradingDay;
      public BarsPeriod Period => BarsPeriod;
      /// <summary>The market of the bar being processed: a backtest knows its close.</summary>
      public double CurrentAsk => GetClose(Time.HeadIndex);
      public double CurrentBid => GetClose(Time.HeadIndex);
      public double CurrentPrice => GetClose(Time.HeadIndex);
      public NinjaTrader.Gui.Chart.BarsData BarsData { get; } = new NinjaTrader.Gui.Chart.BarsData();
      private BarsSession _nt7Session;
      public BarsSession Session => _nt7Session ??= new BarsSession(this);

      public DateTime GetTradingDayFromLocal(DateTime time)
         => new SessionIterator { Bars = this }.GetTradingDay(time);

      // the trading days of the series: the index of their first bar and the session end; finished days keep their bar
      private readonly List<(int First, DateTime End)> _dayStarts = new List<(int, DateTime)>();
      private readonly Dictionary<int, DayBar> _dayBars = new Dictionary<int, DayBar>();
      private int _daysSeen;
      private int _openDay = -1, _openDayTo = -1;
      private DayBar _openDayBar;

      /// <summary>[NT7-DAY-BAR] The bar of the trading day <paramref name="tradingDaysBack"/> days before the one of
      /// the bar being processed (0 = that day so far); null when the series does not reach back that far.</summary>
      public DayBar GetDayBar(int tradingDaysBack)
      {
         int head = Time.Count == 0 ? -1 : Time.HeadIndex;
         if (head < 0) return null;
         for (; _daysSeen <= head; _daysSeen++)
         {
            var end = SessionEndOfBar(_daysSeen);
            if (_dayStarts.Count == 0 || _dayStarts[_dayStarts.Count - 1].End != end) _dayStarts.Add((_daysSeen, end));
         }
         int today = _dayStarts.Count - 1;
         while (_dayStarts[today].First > head) today--;
         int day = today - tradingDaysBack;
         if (tradingDaysBack < 0 || day < 0) return null;
         if (day < today)
         {
            if (!_dayBars.TryGetValue(day, out var done))
            {
               done = new DayBar();
               for (int i = _dayStarts[day].First; i < _dayStarts[day + 1].First; i++) done.Take(this, i);
               _dayBars[day] = done;
            }
            return done;
         }
         if (_openDay != day || _openDayTo >= head)
         {
            _openDay = day;
            _openDayBar = new DayBar();
            _openDayTo = _dayStarts[day].First - 1;
         }
         while (_openDayTo < head - 1) _openDayBar.Take(this, ++_openDayTo);   // the last bar may still change
         var now = _openDayBar.Copy();
         now.Take(this, head);
         return now;
      }
   }
}

namespace NinjaTrader.Gui
{
   public static class Globals
   {
      /// <summary>The number format of a tick size: as many decimals as it has.</summary>
      public static string GetTickFormatString(double tickSize)
      {
         int digits = 0;
         for (decimal tick = (decimal)tickSize; digits < 10 && tick != decimal.Truncate(tick); tick *= 10) digits++;
         return "F" + digits.ToString(CultureInfo.InvariantCulture);
      }
   }
}

namespace NinjaTrader.Gui.Chart
{
   /// <summary>NinjaTrader 7's plot: a pen or colour, a style and a name.</summary>
   public class Plot : NinjaTrader.NinjaScript.Indicators.Plot
   {
      public Plot(Color color, string name) : this(new Pen(color), PlotStyle.Line, name) { }
      public Plot(Color color, PlotStyle plotStyle, string name) : this(new Pen(color), plotStyle, name) { }
      public Plot(Pen pen, string name) : this(pen, PlotStyle.Line, name) { }
      public Plot(Pen pen, PlotStyle plotStyle, string name)
      {
         Name = name;
         PlotStyle = plotStyle;
         PlotPens.Give(this, pen);
      }
   }

   /// <summary>NinjaTrader 7's line: a pen or colour, its value and a name.</summary>
   public class Line : NinjaTrader.NinjaScript.Indicators.Line
   {
      public Line(Color color, double value, string name) : this(new Pen(color), value, name) { }
      public Line(Pen pen, double value, string name)
      {
         Name = name;
         Value = value;
         PlotPens.Give(this, pen);
      }
   }

   /// <summary>How a chart paints its bars: a script reads the widths and colours where it paints, nothing is drawn.</summary>
   public sealed class ChartStyle
   {
      public int BarWidth { get; set; } = 1;
      public int BarWidthUI { get; set; } = 1;
      public int GetBarPaintWidth(int barWidth) => 1 + 2 * barWidth;
      public Color UpColor { get; set; } = Color.LimeGreen;
      public Color DownColor { get; set; } = Color.Red;
      public Pen Pen { get; set; } = new Pen(Color.Black);
      public Pen Pen2 { get; set; } = new Pen(Color.Black);
   }

   public sealed class BarsData
   {
      public ChartStyle ChartStyle { get; } = new ChartStyle();
   }

   public partial class ChartControl
   {
      public ChartStyle ChartStyle { get; } = new ChartStyle();
      public bool ShowBarsRequired { get; set; }
      public int BarWidth { get; set; } = 1;
      public bool EquidistantBars { get; set; } = true;
      public DateTime LastBarTimePainted { get; set; }
      public int GetXByBarIdx(NinjaTrader.Data.Bars bars, int barIndex) => 0;
      public int GetYByValue(object script, double value) => 0;
      public static double MaxMinusMin(double max, double min) => max - min;
      public Font Font { get; set; } = new Font("Arial", 8);
      public Color AxisColor { get; set; } = Color.Black;
      public int FirstBarPainted { get; set; }
      public int LastBarPainted { get; set; }
      public int BarsPainted { get; set; }
      public int BarSpace { get; set; } = 1;
      public int BarMarginRight { get; set; }
      public int FixedPanelMinRight { get; set; }
      public int FixedPanelMaxRight { get; set; }
   }

   /// <summary>The pens a script gave its plots and lines.</summary>
   internal static class PlotPens
   {
      private static readonly System.Runtime.CompilerServices.ConditionalWeakTable<object, Pen> s_pens =
         new System.Runtime.CompilerServices.ConditionalWeakTable<object, Pen>();
      internal static Pen Of(object plot) => s_pens.GetValue(plot, _ => new Pen(Color.Black));
      internal static void Give(object plot, Pen pen) => s_pens.AddOrUpdate(plot, pen);
   }

   /// <summary>What a Draw method of NinjaTrader 7 returns (ILine, IText, IDot ...): the tag, the prices and the text
   /// of the call; a script reads and moves it, nothing is drawn.</summary>
   public sealed class DrawObject
   {
      internal DrawObject(string type, string tag, object[] args)
      {
         DrawType = type;
         Tag = tag;
         int prices = 0, bars = 0;
         foreach (var arg in args)
            switch (arg)
            {
               case double price:
                  if (prices++ == 0) StartY = Y = price; else if (prices == 2) EndY = price;
                  break;
               case int ago:
                  if (bars++ == 0) StartBarsAgo = BarsAgo = ago; else if (bars == 2) EndBarsAgo = ago;
                  break;
               case string text:
                  Text = text;
                  break;
               case Color color:
                  AreaColor = TextColor = color;
                  break;
            }
      }
      public string DrawType { get; }
      public string Tag { get; }
      public double Y { get; set; }
      public double StartY { get; set; }
      public double EndY { get; set; }
      public int BarsAgo { get; set; }
      public int StartBarsAgo { get; set; }
      public int EndBarsAgo { get; set; }
      public DateTime Time { get; set; }
      public DateTime StartTime { get; set; }
      public DateTime EndTime { get; set; }
      public string Text { get; set; } = "";
      public Pen Pen { get; set; } = new Pen(Color.Black);
      public Color AreaColor { get; set; }
      public Color TextColor { get; set; }
      public int AreaOpacity { get; set; }
      public bool Locked { get; set; }
      public bool UserDrawn => false;
   }

   /// <summary>The drawing objects of a chart by tag; a backtest has no chart, so none is found.</summary>
   public sealed class DrawObjectCollection : List<DrawObject>
   {
      public DrawObject this[string tag] => null;
   }
}

namespace NinjaTrader.Gui.Design
{
   /// <summary>Attributes of NinjaTrader 7's property grid and strategy wizard.</summary>
   [AttributeUsage(AttributeTargets.All, AllowMultiple = true)]
   public sealed class WizardConditionAttribute : Attribute { public WizardConditionAttribute(string type) { } }

   [AttributeUsage(AttributeTargets.All)]
   public sealed class DisplayNameAttribute : System.ComponentModel.DisplayNameAttribute
   {
      public DisplayNameAttribute(string name) : base(name) { }
   }

   [AttributeUsage(AttributeTargets.All)]
   public sealed class VisualizationOnlyAttribute : Attribute { }

   public static class SerializableColor
   {
      public static string ToString(Color color) => ColorTranslator.ToHtml(color);
      public static Color FromString(string text) => ColorTranslator.FromHtml(text);
   }

   public static class SerializableFont
   {
      private static readonly FontConverter s_converter = new FontConverter();
      public static string ToString(Font font) => s_converter.ConvertToInvariantString(font);
      public static Font FromString(string text) => (Font)s_converter.ConvertFromInvariantString(text);
   }
}

// a logging library's namespace that scripts import without using it
namespace log4net.Util
{
   internal static class Unused { }
}
