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
using System.Globalization;
using System.Linq;
using System.Threading;
using QuantroLean.QuantowerShim;

namespace TradingPlatform.BusinessLayer
{
   /// <summary>A bar length: a base period and its multiplier.</summary>
   public readonly struct Period : IEquatable<Period>, IComparable<Period>
   {
      public Period(BasePeriod basePeriod, int periodMultiplier) { BasePeriod = basePeriod; PeriodMultiplier = periodMultiplier; }
      public BasePeriod BasePeriod { get; }
      public int PeriodMultiplier { get; }

      public static Period NONE => new Period(BasePeriod.None, 0);
      public static Period TICK1 => new Period(BasePeriod.Tick, 1);
      public static Period SECOND1 => new Period(BasePeriod.Second, 1);
      public static Period SECOND5 => new Period(BasePeriod.Second, 5);
      public static Period SECOND10 => new Period(BasePeriod.Second, 10);
      public static Period SECOND15 => new Period(BasePeriod.Second, 15);
      public static Period SECOND30 => new Period(BasePeriod.Second, 30);
      public static Period MIN1 => new Period(BasePeriod.Minute, 1);
      public static Period MIN2 => new Period(BasePeriod.Minute, 2);
      public static Period MIN3 => new Period(BasePeriod.Minute, 3);
      public static Period MIN4 => new Period(BasePeriod.Minute, 4);
      public static Period MIN5 => new Period(BasePeriod.Minute, 5);
      public static Period MIN10 => new Period(BasePeriod.Minute, 10);
      public static Period MIN15 => new Period(BasePeriod.Minute, 15);
      public static Period MIN30 => new Period(BasePeriod.Minute, 30);
      public static Period HOUR1 => new Period(BasePeriod.Hour, 1);
      public static Period HOUR2 => new Period(BasePeriod.Hour, 2);
      public static Period HOUR3 => new Period(BasePeriod.Hour, 3);
      public static Period HOUR4 => new Period(BasePeriod.Hour, 4);
      public static Period HOUR6 => new Period(BasePeriod.Hour, 6);
      public static Period HOUR8 => new Period(BasePeriod.Hour, 8);
      public static Period HOUR12 => new Period(BasePeriod.Hour, 12);
      public static Period DAY1 => new Period(BasePeriod.Day, 1);
      public static Period WEEK1 => new Period(BasePeriod.Week, 1);
      public static Period MONTH1 => new Period(BasePeriod.Month, 1);
      public static Period YEAR1 => new Period(BasePeriod.Year, 1);

      public long Ticks => TicksInBasePeriod(BasePeriod) * PeriodMultiplier;
      public TimeSpan Duration => new TimeSpan(Ticks);

      public static long TicksInBasePeriod(BasePeriod basePeriod) => basePeriod switch
      {
         BasePeriod.Second => TimeSpan.TicksPerSecond,
         BasePeriod.Minute => TimeSpan.TicksPerMinute,
         BasePeriod.Hour => TimeSpan.TicksPerHour,
         BasePeriod.Day => TimeSpan.TicksPerDay,
         BasePeriod.Week => 7 * TimeSpan.TicksPerDay,
         BasePeriod.Month => 30 * TimeSpan.TicksPerDay,
         BasePeriod.Year => 365 * TimeSpan.TicksPerDay,
         _ => 0,
      };

      public static string BasePeriodToShortString(BasePeriod basePeriod) => basePeriod switch
      {
         BasePeriod.Tick => "t", BasePeriod.Second => "s", BasePeriod.Minute => "m", BasePeriod.Hour => "h", BasePeriod.Day => "D",
         BasePeriod.Week => "W", BasePeriod.Month => "M", BasePeriod.Year => "Y", _ => "",
      };

      /// <summary>"5m", "5 Minute", "MIN5", "5 - Minute".</summary>
      public static bool TryParse(string value, out Period period)
      {
         period = NONE;
         if (string.IsNullOrWhiteSpace(value))
            return false;
         value = value.Trim();
         var named = typeof(Period).GetProperty(value.ToUpperInvariant());
         if (named != null && named.PropertyType == typeof(Period))
         {
            period = (Period)named.GetValue(null);
            return true;
         }
         var digits = new string(value.TakeWhile(char.IsDigit).ToArray());
         if (digits.Length == 0)
            return false;
         var unit = value.Substring(digits.Length).Trim(' ', '-');
         foreach (BasePeriod b in Enum.GetValues(typeof(BasePeriod)))
            if (b != BasePeriod.None && (unit == BasePeriodToShortString(b) || unit.StartsWith(b.ToString(), StringComparison.OrdinalIgnoreCase)
                                         || (b == BasePeriod.Minute && unit.Equals("min", StringComparison.OrdinalIgnoreCase))))
            {
               period = new Period(b, int.Parse(digits, CultureInfo.InvariantCulture));
               return true;
            }
         return false;
      }

      public bool Equals(Period other) => BasePeriod == other.BasePeriod && PeriodMultiplier == other.PeriodMultiplier;
      public override bool Equals(object obj) => obj is Period p && Equals(p);
      public override int GetHashCode() => ((int)BasePeriod << 16) ^ PeriodMultiplier;
      public int CompareTo(Period other) => Ticks.CompareTo(other.Ticks);
      public static bool operator ==(Period a, Period b) => a.Equals(b);
      public static bool operator !=(Period a, Period b) => !a.Equals(b);
      public override string ToString() => PeriodMultiplier.ToString(CultureInfo.InvariantCulture) + " - " + BasePeriod;
   }

   public abstract class HistoryAggregation
   {
      public abstract string Name { get; }
   }

   public class HistoryAggregationTime : HistoryAggregation
   {
      public HistoryAggregationTime(Period period, HistoryType historyType = HistoryType.Last) { Period = period; HistoryType = historyType; }
      public Period Period { get; set; }
      public HistoryType HistoryType { get; set; }
      public override string Name => "Time";
   }

   /// <summary>Bars of a number of trades; one trade per item with a count of 1.</summary>
   public class HistoryAggregationTick : HistoryAggregation
   {
      public HistoryAggregationTick(int ticksCount) { TicksCount = ticksCount; }
      public HistoryAggregationTick(HistoryType historyType) { TicksCount = 1; HistoryType = historyType; }
      public HistoryAggregationTick(int ticksCount, HistoryType historyType) { TicksCount = ticksCount; HistoryType = historyType; }
      public int TicksCount { get; set; }
      public HistoryType HistoryType { get; set; }
      public override string Name => "Tick";
   }

   /// <summary>Bars of a number of trades by the name of newer platform versions.</summary>
   public class HistoryAggregationTickBars : HistoryAggregationTick
   {
      public HistoryAggregationTickBars(int ticksCount, HistoryType historyType = HistoryType.Last) : base(ticksCount, historyType) { }
   }

   public class HistoryRequestParameters
   {
      public HistoryRequestParameters() { }
      public HistoryRequestParameters(HistoryRequestParameters original)
      {
         Symbol = original.Symbol; Aggregation = original.Aggregation; FromTime = original.FromTime; ToTime = original.ToTime;
         HistoryType = original.HistoryType; ForceReload = original.ForceReload; SessionsContainer = original.SessionsContainer;
         ExcludeOutOfSession = original.ExcludeOutOfSession; CancellationToken = original.CancellationToken; Period = original.Period;
      }
      public Symbol Symbol { get; set; }
      public string SymbolId { get; set; }
      public HistoryAggregation Aggregation { get; set; }
      public Period Period { get; set; }
      public HistoryType HistoryType { get; set; }
      public DateTime FromTime { get; set; }
      public DateTime ToTime { get; set; }
      public bool ForceReload { get; set; }
      public bool ExcludeOutOfSession { get; set; }
      public bool UsePrevCloseAsOpenPriceBar { get; set; }
      public bool IsResetOnSessionBoundaryEnabled { get; set; }
      public NewBarOnSessionBoundaryType NewBarOnSessionBoundaryType { get; set; }
      public HistoryRequestType HistoryRequestType { get; set; }
      public ISessionsContainer SessionsContainer { get; set; }
      public CancellationToken CancellationToken { get; set; }
      public IProgress<float> ProgressInfo { get; set; }
      public HistoryRequestParameters Copy => new HistoryRequestParameters(this);
   }

   public interface IHistoryItem
   {
      DateTime TimeLeft { get; }
      long TicksLeft { get; }
      long TicksRight { get; }
      double this[PriceType priceType] { get; }
      VolumeAnalysisData VolumeAnalysisData { get; }
   }

   public abstract class HistoryItem : IHistoryItem
   {
      public long TicksLeft { get; set; }
      public long TicksRight { get; set; }
      public DateTime TimeLeft => new DateTime(TicksLeft, DateTimeKind.Utc);
      public DateTime TimeRight => new DateTime(TicksRight, DateTimeKind.Utc);
      public VolumeAnalysisData VolumeAnalysisData { get; internal set; }
      public abstract double this[PriceType priceType] { get; set; }
   }

   public class HistoryItemBar : HistoryItem
   {
      public double Open { get; set; }
      public double High { get; set; }
      public double Low { get; set; }
      public double Close { get; set; }
      public double Volume { get; set; }
      public double QuoteAssetVolume { get; set; } = double.NaN;
      public double OpenInterest { get; set; } = double.NaN;
      public long Ticks { get; set; }
      public double Median => (High + Low) / 2;
      public double Typical => (High + Low + Close) / 3;
      public double Weighted => (High + Low + 2 * Close) / 4;

      public override double this[PriceType priceType]
      {
         get => priceType switch
         {
            PriceType.Open => Open,
            PriceType.High => High,
            PriceType.Low => Low,
            PriceType.Close => Close,
            PriceType.Last => Close,
            PriceType.Median => Median,
            PriceType.Typical => Typical,
            PriceType.Weighted => Weighted,
            PriceType.Volume => Volume,
            PriceType.Ticks => Ticks,
            PriceType.OpenInterest => OpenInterest,
            PriceType.QuoteAssetVolume => QuoteAssetVolume,
            _ => double.NaN,
         };
         set
         {
            switch (priceType)
            {
               case PriceType.Open: Open = value; break;
               case PriceType.High: High = value; break;
               case PriceType.Low: Low = value; break;
               case PriceType.Close: Close = value; break;
               case PriceType.Volume: Volume = value; break;
               case PriceType.Ticks: Ticks = (long)value; break;
               case PriceType.OpenInterest: OpenInterest = value; break;
               default: throw new ArgumentException($"[QTSHIM] a bar's {priceType} cannot be set.");
            }
         }
      }
   }

   public class HistoryItemLast : HistoryItem
   {
      public double Price { get; set; }
      public double Volume { get; set; }
      public AggressorFlag AggressorFlag { get; set; }
      public TickDirection TickDirection { get; set; }

      public override double this[PriceType priceType]
      {
         get => priceType switch
         {
            PriceType.Volume => Volume,
            PriceType.LastSize => Volume,
            PriceType.Ticks => 1,
            PriceType.Last or PriceType.Close or PriceType.Open or PriceType.High or PriceType.Low or PriceType.Median
               or PriceType.Typical or PriceType.Weighted => Price,
            _ => double.NaN,
         };
         set => throw new NotSupportedException("[QTSHIM] a trade's price cannot be set.");
      }
   }

   public class HistoryItemTick : HistoryItem
   {
      public double Bid { get; set; }
      public double BidSize { get; set; }
      public double Ask { get; set; }
      public double AskSize { get; set; }

      public override double this[PriceType priceType]
      {
         get => priceType switch
         {
            PriceType.Bid or PriceType.Close => Bid,
            PriceType.BidSize => BidSize,
            PriceType.Ask => Ask,
            PriceType.AskSize => AskSize,
            _ => double.NaN,
         };
         set => throw new NotSupportedException("[QTSHIM] a quote's price cannot be set.");
      }
   }

   public class HistoryEventArgs : EventArgs
   {
      public HistoryEventArgs(IHistoryItem historyItem) { HistoryItem = historyItem; }
      public IHistoryItem HistoryItem { get; }
   }

   public delegate void HistoryEventHandler(object sender, HistoryEventArgs e);

   /// <summary>A series of bars or trades of a symbol: loaded for a time range and, without an end, kept up to date by the
   /// run's ticks. Offset 0 is the newest item (the bar that is forming).</summary>
   public class HistoricalData : IEnumerable<IHistoryItem>, IDisposable
   {
      private readonly List<HistoryItem> _items = new List<HistoryItem>();
      private readonly List<Indicator> _indicators = new List<Indicator>();
      private readonly int _tickBars;
      private readonly bool _single;
      private readonly bool _live;
      private long _endTicks;
      private bool _disposed;
      private bool _newItem;
      private VolumeAnalysisProgress _volumeAnalysis;

      internal HistoricalData(Symbol symbol, HistoryRequestParameters parameters)
      {
         Symbol = symbol;
         Aggregation = parameters.Aggregation;
         FromTime = QtTime.ToUtc(parameters.FromTime);
         ToTime = QtTime.ToUtc(parameters.ToTime);
         HistoryType = (Aggregation as HistoryAggregationTime)?.HistoryType ?? (Aggregation as HistoryAggregationTick)?.HistoryType ?? HistoryType.Last;
         _live = parameters.ToTime == default;
         switch (Aggregation)
         {
            case HistoryAggregationTime { Period: { BasePeriod: BasePeriod.Tick } } time:
               _tickBars = time.Period.PeriodMultiplier;
               break;
            case HistoryAggregationTick tick:
               _tickBars = tick.TicksCount;
               break;
            case HistoryAggregationTime time when time.Period.Ticks > 0:
               Period = time.Period;
               break;
            default:
               throw new NotSupportedException($"[QTSHIM] history aggregation '{Aggregation?.Name ?? "none"}' is not supported (time and tick bars are).");
         }
         _single = _tickBars == 1;
      }

      /// <summary>A series an indicator fills itself (HistoricalDataCustom).</summary>
      private protected HistoricalData(Symbol symbol) { Symbol = symbol; }

      public Symbol Symbol { get; }
      public HistoryAggregation Aggregation { get; }
      public Period Period { get; } = Period.NONE;
      public HistoryType HistoryType { get; }
      public DateTime FromTime { get; }
      public DateTime ToTime { get; }
      public int Count => _items.Count;
      public Indicator[] AttachedIndicators => _indicators.ToArray();
      public BuiltInIndicators BuiltInIndicators => Core.Instance.Indicators.BuiltIn;
      public IVolumeAnalysisCalculationProgress VolumeAnalysisCalculationProgress => _volumeAnalysis;

      /// <summary>The item `offset` steps from the newest (End) or the oldest (Begin); null outside the series.</summary>
      public IHistoryItem this[int offset, SeekOriginHistory origin = SeekOriginHistory.End]
      {
         get
         {
            var index = origin == SeekOriginHistory.End ? _items.Count - 1 - offset : offset;
            return index >= 0 && index < _items.Count ? _items[index] : null;
         }
      }

      public event HistoryEventHandler NewHistoryItem;
      public event HistoryEventHandler HistoryItemUpdated;
      public event HistoryEventHandler HistoryItemVolumeAnalysisUpdated;

      internal HistoryItem At(int index) => _items[index];
      internal bool Live => _live && !_disposed;
      internal bool IsTimeSeries => Period.Ticks > 0;
      internal bool HasReader => NewHistoryItem != null || HistoryItemUpdated != null;

      private protected void Append(HistoryItem item) => _items.Add(item);

      /// <summary>One trade into the series. Returns nothing: Publish raises the events once every series of the symbol
      /// holds the trade.</summary>
      internal void Take(long ticks, double price, double size, AggressorFlag aggressor, TickDirection direction)
      {
         _newItem = false;
         if (_single)
         {
            _items.Add(new HistoryItemLast { TicksLeft = ticks, TicksRight = ticks, Price = price, Volume = size, AggressorFlag = aggressor, TickDirection = direction });
            _newItem = true;
         }
         else
         {
            var bar = _items.Count > 0 ? (HistoryItemBar)_items[_items.Count - 1] : null;
            if (bar == null || (_tickBars > 0 ? bar.Ticks >= _tickBars : ticks >= _endTicks))
            {
               long start = ticks, end = ticks;
               if (_tickBars == 0)
               {
                  (start, end) = QtTime.Bar(Symbol, Period, ticks);
                  _endTicks = end;
               }
               bar = new HistoryItemBar { TicksLeft = start, TicksRight = end - (_tickBars == 0 ? 1 : 0), Open = price, High = price, Low = price };
               _items.Add(bar);
               _newItem = true;
            }
            if (price > bar.High) bar.High = price;
            if (price < bar.Low) bar.Low = price;
            bar.Close = price;
            bar.Volume += size;
            bar.Ticks++;
            if (_tickBars > 0) bar.TicksRight = ticks;
         }
         if (_volumeAnalysis != null)
            Analysis(_items[_items.Count - 1]).Calculate(price, size, aggressor);
      }

      /// <summary>One minute of the past into a time series of whole minutes.</summary>
      internal void TakeMinute(in QtMinute minute)
      {
         var bar = _items.Count > 0 ? (HistoryItemBar)_items[_items.Count - 1] : null;
         if (bar == null || minute.Ticks >= _endTicks)
         {
            var (start, end) = QtTime.Bar(Symbol, Period, minute.Ticks);
            _endTicks = end;
            bar = new HistoryItemBar { TicksLeft = start, TicksRight = end - 1, Open = minute.Open, High = minute.High, Low = minute.Low };
            _items.Add(bar);
         }
         if (minute.High > bar.High) bar.High = minute.High;
         if (minute.Low < bar.Low) bar.Low = minute.Low;
         bar.Close = minute.Close;
         bar.Volume += minute.Volume;
         bar.Ticks += minute.Count;
         if (_volumeAnalysis != null)
            Analysis(bar).Total.Add(minute);
      }

      private static VolumeAnalysisData Analysis(HistoryItem item) =>
         item.VolumeAnalysisData ??= new VolumeAnalysisData { TimeLeft = item.TimeLeft };

      internal void UpdateIndicators()
      {
         for (var i = 0; i < _indicators.Count; i++)
            _indicators[i].Step(_items.Count - 1, _newItem ? UpdateReason.NewBar : UpdateReason.NewTick);
      }

      internal void Publish()
      {
         if (_disposed || _items.Count == 0)
            return;
         var args = new HistoryEventArgs(_items[_items.Count - 1]);
         if (_newItem)
            QtEngine.Active.Invoke("HistoricalData.NewHistoryItem", NewHistoryItem, h => h(this, args));
         else
            QtEngine.Active.Invoke("HistoricalData.HistoryItemUpdated", HistoryItemUpdated, h => h(this, args));
         if (_volumeAnalysis != null && HistoryItemVolumeAnalysisUpdated != null)
            QtEngine.Active.Invoke("HistoricalData.HistoryItemVolumeAnalysisUpdated", HistoryItemVolumeAnalysisUpdated, h => h(this, args));
      }

      public void AddIndicator(Indicator indicator)
      {
         if (indicator == null)
            throw new ArgumentNullException(nameof(indicator));
         indicator.Attach(this);
         _indicators.Add(indicator);
      }

      public Indicator AddIndicator(string indicatorName, params SettingItem[] settings)
      {
         var info = Core.Instance.Indicators.All.FirstOrDefault(i => i.Name == indicatorName);
         if (info == null)
            return null;
         var indicator = Core.Instance.Indicators.CreateIndicator(info);
         if (settings != null && settings.Length > 0)
            indicator.Settings = settings.ToList();
         AddIndicator(indicator);
         return indicator;
      }

      public void RemoveIndicator(Indicator indicator)
      {
         if (_indicators.Remove(indicator))
            indicator.Detach();
      }

      /// <summary>[VOLUME-ANALYSIS] Volume by aggressor per bar: the past from the minutes of the run (totals only), from
      /// now on trade by trade, with the price levels.</summary>
      public IVolumeAnalysisCalculationProgress CalculateVolumeProfile(VolumeAnalysisCalculationParameters parameters)
      {
         if (_volumeAnalysis != null)
            return _volumeAnalysis;
         _volumeAnalysis = new VolumeAnalysisProgress(this);
         Symbol.Feed.FillVolumeAnalysis(this);
         foreach (var item in _items)
            Analysis(item);
         QtEngine.Active.VolumeAnalysisUsed = true;
         QtEngine.Active.Post(_volumeAnalysis.Finish);
         return _volumeAnalysis;
      }

      /// <summary>The bar a moment of the past belongs to, or null.</summary>
      internal HistoryItem Find(long ticks)
      {
         int lo = 0, hi = _items.Count - 1;
         while (lo <= hi)
         {
            var mid = (lo + hi) / 2;
            if (_items[mid].TicksLeft > ticks) hi = mid - 1;
            else if (_items[mid].TicksRight < ticks) lo = mid + 1;
            else return _items[mid];
         }
         return null;
      }

      internal void AddMinute(in QtMinute minute)
      {
         if (Find(minute.Ticks) is { } item) Analysis(item).Total.Add(minute);
      }

      internal void AddTrade(long ticks, double price, double size, AggressorFlag aggressor)
      {
         if (Find(ticks) is { } item) Analysis(item).Calculate(price, size, aggressor);
      }

      public double GetIndexByTime(long time, SeekOriginHistory origin = SeekOriginHistory.End)
      {
         int lo = 0, hi = _items.Count - 1, found = -1;
         while (lo <= hi)
         {
            var mid = (lo + hi) / 2;
            if (_items[mid].TicksLeft <= time) { found = mid; lo = mid + 1; }
            else hi = mid - 1;
         }
         return found < 0 ? -1 : origin == SeekOriginHistory.Begin ? found : _items.Count - 1 - found;
      }

      public void Reload() { }

      public void Dispose()
      {
         if (_disposed)
            return;
         _disposed = true;
         Symbol?.Feed.Remove(this);
      }

      public IEnumerator<IHistoryItem> GetEnumerator() { for (var i = 0; i < _items.Count; i++) yield return _items[i]; }
      IEnumerator IEnumerable.GetEnumerator() => GetEnumerator();
   }

   /// <summary>A series an indicator computes itself and puts other indicators on: one item per bar of the indicator's
   /// own series.</summary>
   public class HistoricalDataCustom : HistoricalData
   {
      public HistoricalDataCustom(Indicator indicator) : base(indicator.Symbol) { indicator.Follow(this); }
      public HistoricalDataCustom() : base((Symbol)null) { }

      internal void Grow(int count)
      {
         while (Count < count)
            Append(new HistoryItemBar { Open = double.NaN, High = double.NaN, Low = double.NaN, Close = double.NaN, Volume = double.NaN });
      }

      private int _calculated;

      public double this[PriceType priceType, int offset = 0]
      {
         get => this[offset]?[priceType] ?? double.NaN;
         set
         {
            var index = Count - 1 - offset;
            if (index < 0)
               throw new ArgumentOutOfRangeException(nameof(offset));
            At(index)[priceType] = value;
            if (offset != 0)
               return;
            foreach (var indicator in AttachedIndicators)
               indicator.Step(index, index >= _calculated ? UpdateReason.HistoricalBar : UpdateReason.NewTick);
            _calculated = Count;
         }
      }

      public void SetValue(double open, double high, double low, double close, int offset = 0)
      {
         var item = At(Count - 1 - offset);
         item[PriceType.Open] = open;
         item[PriceType.High] = high;
         item[PriceType.Low] = low;
         this[PriceType.Close, offset] = close;
      }
   }

   public static class HistoricalDataExtensions
   {
      private static double Get(HistoricalData data, PriceType type, int offset, SeekOriginHistory origin) => data?[offset, origin]?[type] ?? double.NaN;
      public static double GetPrice(this HistoricalData historicalData, PriceType priceType, int offset = 0, SeekOriginHistory origin = SeekOriginHistory.End) => Get(historicalData, priceType, offset, origin);
      public static double Open(this HistoricalData historicalData, int offset = 0, SeekOriginHistory origin = SeekOriginHistory.End) => Get(historicalData, PriceType.Open, offset, origin);
      public static double High(this HistoricalData historicalData, int offset = 0, SeekOriginHistory origin = SeekOriginHistory.End) => Get(historicalData, PriceType.High, offset, origin);
      public static double Low(this HistoricalData historicalData, int offset = 0, SeekOriginHistory origin = SeekOriginHistory.End) => Get(historicalData, PriceType.Low, offset, origin);
      public static double Close(this HistoricalData historicalData, int offset = 0, SeekOriginHistory origin = SeekOriginHistory.End) => Get(historicalData, PriceType.Close, offset, origin);
      public static double Median(this HistoricalData historicalData, int offset = 0, SeekOriginHistory origin = SeekOriginHistory.End) => Get(historicalData, PriceType.Median, offset, origin);
      public static double Typical(this HistoricalData historicalData, int offset = 0, SeekOriginHistory origin = SeekOriginHistory.End) => Get(historicalData, PriceType.Typical, offset, origin);
      public static double Weighted(this HistoricalData historicalData, int offset = 0, SeekOriginHistory origin = SeekOriginHistory.End) => Get(historicalData, PriceType.Weighted, offset, origin);
      public static double Volume(this HistoricalData historicalData, int offset = 0, SeekOriginHistory origin = SeekOriginHistory.End) => Get(historicalData, PriceType.Volume, offset, origin);
      public static double Ticks(this HistoricalData historicalData, int offset = 0, SeekOriginHistory origin = SeekOriginHistory.End) => Get(historicalData, PriceType.Ticks, offset, origin);
      public static double Last(this HistoricalData historicalData, int offset = 0, SeekOriginHistory origin = SeekOriginHistory.End) => Get(historicalData, PriceType.Last, offset, origin);
      public static DateTime Time(this HistoricalData historicalData, int offset = 0, SeekOriginHistory origin = SeekOriginHistory.End) => historicalData?[offset, origin]?.TimeLeft ?? default;
   }

   // ------------------------------------------------------------------------------------------- volume analysis

   public class VolumeAnalysisItem
   {
      public int Trades { get; set; }
      public int BuyTrades { get; set; }
      public int SellTrades { get; set; }
      public double Volume { get; set; }
      public double BuyVolume { get; set; }
      public double SellVolume { get; set; }
      public double MaxOneTradeVolume { get; set; }
      public double MaxDelta { get; set; }
      public double MinDelta { get; set; }
      public double Delta => BuyVolume - SellVolume;
      public double CumulativeDelta => Delta;
      public double DeltaFinish => Delta;
      public double DeltaTrades => BuyTrades - SellTrades;
      public double BuyVolumePercent => Volume > 0 ? BuyVolume / Volume * 100 : 0;
      public double SellVolumePercent => Volume > 0 ? SellVolume / Volume * 100 : 0;
      public double DeltaPercent => Volume > 0 ? Delta / Volume * 100 : 0;
      public double AverageSize => Trades > 0 ? Volume / Trades : 0;
      public double AverageBuySize => BuyTrades > 0 ? BuyVolume / BuyTrades : 0;
      public double AverageSellSize => SellTrades > 0 ? SellVolume / SellTrades : 0;

      internal void Add(double size, AggressorFlag aggressor)
      {
         Trades++;
         Volume += size;
         if (aggressor == AggressorFlag.Buy) { BuyTrades++; BuyVolume += size; }
         else if (aggressor == AggressorFlag.Sell) { SellTrades++; SellVolume += size; }
         MaxOneTradeVolume = Math.Max(MaxOneTradeVolume, size);
         MaxDelta = Math.Max(MaxDelta, Delta);
         MinDelta = Math.Min(MinDelta, Delta);
      }

      internal void Add(in QtMinute minute)
      {
         Trades += minute.Count;
         BuyTrades += minute.BuyCount;
         SellTrades += minute.SellCount;
         Volume += minute.Volume;
         BuyVolume += minute.BuyVolume;
         SellVolume += minute.SellVolume;
         MaxOneTradeVolume = Math.Max(MaxOneTradeVolume, minute.MaxTrade);
         MaxDelta = Math.Max(MaxDelta, Delta);
         MinDelta = Math.Min(MinDelta, Delta);
      }

      public void Combine(VolumeAnalysisItem item)
      {
         Trades += item.Trades; BuyTrades += item.BuyTrades; SellTrades += item.SellTrades;
         Volume += item.Volume; BuyVolume += item.BuyVolume; SellVolume += item.SellVolume;
         MaxOneTradeVolume = Math.Max(MaxOneTradeVolume, item.MaxOneTradeVolume);
      }

      public double GetValue(VolumeAnalysisField field) => field switch
      {
         VolumeAnalysisField.Trades => Trades,
         VolumeAnalysisField.BuyTrades => BuyTrades,
         VolumeAnalysisField.SellTrades => SellTrades,
         VolumeAnalysisField.Volume => Volume,
         VolumeAnalysisField.BuyVolume => BuyVolume,
         VolumeAnalysisField.SellVolume => SellVolume,
         VolumeAnalysisField.Delta or VolumeAnalysisField.CumulativeDelta => Delta,
         VolumeAnalysisField.BuyVolumePercent => BuyVolumePercent,
         VolumeAnalysisField.SellVolumePercent => SellVolumePercent,
         VolumeAnalysisField.DeltaPercent => DeltaPercent,
         VolumeAnalysisField.AverageSize => AverageSize,
         VolumeAnalysisField.AverageBuySize => AverageBuySize,
         VolumeAnalysisField.AverageSellSize => AverageSellSize,
         VolumeAnalysisField.MaxOneTradeVolume => MaxOneTradeVolume,
         _ => double.NaN,
      };
   }

   public class VolumeAnalysisData
   {
      public DateTime TimeLeft { get; set; }
      public VolumeAnalysisItem Total { get; set; } = new VolumeAnalysisItem();
      public Dictionary<double, VolumeAnalysisItem> PriceLevels { get; set; } = new Dictionary<double, VolumeAnalysisItem>();

      public void Calculate(double price, double size, AggressorFlag aggressorFlag)
      {
         Total.Add(size, aggressorFlag);
         if (!PriceLevels.TryGetValue(price, out var level))
            PriceLevels[price] = level = new VolumeAnalysisItem();
         level.Add(size, aggressorFlag);
      }

      public void Combine(VolumeAnalysisData data)
      {
         Total.Combine(data.Total);
         foreach (var pair in data.PriceLevels)
         {
            if (!PriceLevels.TryGetValue(pair.Key, out var level))
               PriceLevels[pair.Key] = level = new VolumeAnalysisItem();
            level.Combine(pair.Value);
         }
      }
   }

   public class VolumeAnalysisCalculationParameters
   {
      public bool CalculatePriceLevels { get; set; } = true;
      public DeltaCalculationType DeltaCalculationType { get; set; }
      public double CustomTickSize { get; set; } = double.NaN;
   }

   public class VolumeAnalysisCalculationRequest
   {
      public Symbol Symbol { get; set; }
      public DateTime From { get; set; }
      public DateTime To { get; set; }
      public bool CalculatePriceLevels { get; set; } = true;
      public DeltaCalculationType DeltaCalculationType { get; set; }
   }

   public class VolumeAnalysisTaskEventArgs : EventArgs
   {
      public VolumeAnalysisTaskEventArgs(VolumeAnalysisCalculationState state, int progressPercent) { CalculationState = state; ProgressPercent = progressPercent; }
      public VolumeAnalysisCalculationState CalculationState { get; }
      public int ProgressPercent { get; }
   }

   public interface IVolumeAnalysisCalculationProgress : IDisposable
   {
      VolumeAnalysisCalculationState State { get; }
      int ProgressPercent { get; }
      HistoricalData HistoricalData { get; }
      event EventHandler<VolumeAnalysisTaskEventArgs> StateChanged;
      event EventHandler<VolumeAnalysisTaskEventArgs> ProgressChanged;
      void AbortLoading();
      void Wait();
   }

   internal sealed class VolumeAnalysisProgress : IVolumeAnalysisCalculationProgress
   {
      public VolumeAnalysisProgress(HistoricalData data) { HistoricalData = data; }
      public VolumeAnalysisCalculationState State { get; private set; } = VolumeAnalysisCalculationState.Processing;
      public int ProgressPercent { get; private set; }
      public HistoricalData HistoricalData { get; }
      public event EventHandler<VolumeAnalysisTaskEventArgs> StateChanged;
      public event EventHandler<VolumeAnalysisTaskEventArgs> ProgressChanged;
      public void AbortLoading() { }
      public void Dispose() { }
      public void Wait()
      {
         State = VolumeAnalysisCalculationState.Finished;
         ProgressPercent = 100;
      }

      internal void Finish()
      {
         Wait();
         var args = new VolumeAnalysisTaskEventArgs(State, ProgressPercent);
         QtEngine.Active.Invoke("VolumeAnalysis.ProgressChanged", ProgressChanged, h => h(this, args));
         QtEngine.Active.Invoke("VolumeAnalysis.StateChanged", StateChanged, h => h(this, args));
      }
   }

   public class VolumeAnalysisManager
   {
      public IVolumeAnalysisCalculationProgress CalculateProfile(HistoricalData historicalData) => CalculateProfile(historicalData, new VolumeAnalysisCalculationParameters());
      public IVolumeAnalysisCalculationProgress CalculateProfile(HistoricalData historicalData, VolumeAnalysisCalculationParameters calculationParameters) =>
         historicalData.CalculateVolumeProfile(calculationParameters);
   }
}
