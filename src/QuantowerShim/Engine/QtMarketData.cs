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
using TradingPlatform.BusinessLayer;

namespace QuantroLean.QuantowerShim
{
   /// <summary>What the host knows of an instrument.</summary>
   public sealed class QtSymbolSpec
   {
      public string Root { get; set; }
      public string Name { get; set; }
      public string Description { get; set; }
      public string Exchange { get; set; }
      public SymbolType Type { get; set; }
      public double TickSize { get; set; }
      /// <summary>Account money per tick and lot.</summary>
      public double TickCost { get; set; }
      public double LotSize { get; set; } = 1;
      public double LotStep { get; set; } = 1;
      public double MinLot { get; set; } = 1;
      public double MaxLot { get; set; } = 1000000;
      public DateTime Expiry { get; set; }
      /// <summary>The trading day starts at this time of day in this zone (futures 18:00, forex 17:00 New York; shares 00:00).</summary>
      public TimeZoneInfo DayZone { get; set; }
      public TimeSpan DayStart { get; set; }
   }

   internal static class QtMath
   {
      public static double Round8(double value) => Math.Round(value, 8);
      public static double Or(double value, double other) => double.IsNaN(value) ? other : value;
      public static double RoundToStep(double value, double step)
      {
         if (double.IsNaN(value) || step <= 0) return value;
         return (double)(Math.Round((decimal)value / (decimal)step, MidpointRounding.AwayFromZero) * (decimal)step);
      }
      public static int Decimals(double step)
      {
         var text = ((decimal)step).ToString("0.############", CultureInfo.InvariantCulture);
         var point = text.IndexOf('.');
         return point < 0 ? 0 : text.Length - point - 1;
      }
   }

   internal static class QtTime
   {
      /// <summary>A time handed in by a strategy: local times are converted, times without a zone are UTC (the platform's
      /// API works in UTC).</summary>
      public static DateTime ToUtc(DateTime time) =>
         time == default ? time : time.Kind == DateTimeKind.Local ? time.ToUniversalTime() : DateTime.SpecifyKind(time, DateTimeKind.Utc);

      /// <summary>[BAR-GRID] The bar a moment belongs to: seconds, minutes and hours on the grid of UTC, days and longer
      /// on the instrument's trading day (weeks from the day that starts on or after Sunday).</summary>
      public static (long Start, long End) Bar(Symbol symbol, Period period, long ticks)
      {
         if (period.BasePeriod < BasePeriod.Day)
         {
            var length = period.Ticks;
            var start = ticks - ticks % length;
            return (start, start + length);
         }
         var spec = symbol.Spec;
         var day = DayOf(spec, ticks);
         DateTime first, next;
         switch (period.BasePeriod)
         {
            case BasePeriod.Day:
               first = day.AddDays(-((day.Ticks / TimeSpan.TicksPerDay) % period.PeriodMultiplier));
               next = first.AddDays(period.PeriodMultiplier);
               break;
            case BasePeriod.Week:
               first = day.AddDays(-(((int)day.DayOfWeek + 6) % 7));
               next = first.AddDays(7 * period.PeriodMultiplier);
               break;
            case BasePeriod.Month:
               first = new DateTime(day.Year, day.Month, 1);
               next = first.AddMonths(period.PeriodMultiplier);
               break;
            default:
               first = new DateTime(day.Year, 1, 1);
               next = first.AddYears(period.PeriodMultiplier);
               break;
         }
         return (DayStart(spec, first), DayStart(spec, next));
      }

      /// <summary>The trading day of a moment: the date the day ends on.</summary>
      private static DateTime DayOf(QtSymbolSpec spec, long ticks)
      {
         var local = TimeZoneInfo.ConvertTimeFromUtc(new DateTime(ticks, DateTimeKind.Utc), spec.DayZone);
         return spec.DayStart > TimeSpan.Zero && local.TimeOfDay >= spec.DayStart ? local.Date.AddDays(1) : local.Date;
      }

      private static long DayStart(QtSymbolSpec spec, DateTime day)
      {
         var local = spec.DayStart > TimeSpan.Zero ? day.AddDays(-1) + spec.DayStart : day;
         return TimeZoneInfo.ConvertTimeToUtc(DateTime.SpecifyKind(local, DateTimeKind.Unspecified), spec.DayZone).Ticks;
      }
   }

   /// <summary>One minute of trades.</summary>
   internal struct QtMinute
   {
      public long Ticks;
      public double Open, High, Low, Close, Volume, BuyVolume, SellVolume, MaxTrade;
      public int Count, BuyCount, SellCount;
   }

   /// <summary>The market data of one symbol: every minute since the start of the data, the last trades one by one, and
   /// the series the strategy holds.</summary>
   internal sealed class QtFeed
   {
      private struct Trade
      {
         public long Ticks;
         public double Price, Size;
         public AggressorFlag Aggressor;
         public TickDirection Direction;
      }

      private readonly Symbol _symbol;
      private QtMinute[] _minutes = new QtMinute[1024];
      private int _minuteCount;
      private Trade[] _trades = new Trade[4096];
      private int _tradeCount;
      private long _dropped;
      private readonly List<HistoricalData> _series = new List<HistoricalData>();
      private HistoricalData[] _now = Array.Empty<HistoricalData>();
      private long _dayEnd;
      private AggressorFlag _side = AggressorFlag.Buy;
      private TickDirection _direction = TickDirection.Undefined;

      public QtFeed(Symbol symbol) { _symbol = symbol; }

      public double LastPrice { get; private set; } = double.NaN;
      public long LastTicks { get; private set; }
      public long TradesSeen { get; private set; }
      /// <summary>The time of the last quote or trade: the price is that old.</summary>
      public long PriceTicks { get; set; }
      public int SeriesCount => _series.Count;
      /// <summary>History requests that reach further back than the data of the run, and the furthest start asked for.</summary>
      public int ShortHistory { get; private set; }
      public int CutTickHistory { get; private set; }
      public DateTime FirstWanted { get; private set; } = DateTime.MaxValue;
      public DateTime FirstTime => _minuteCount > 0 ? new DateTime(_minutes[0].Ticks, DateTimeKind.Utc) : default;

      /// <summary>Stores a trade and brings the symbol and every live series up to date. True when a new trading day
      /// began.</summary>
      public bool Take(long ticks, double price, double size, out AggressorFlag aggressor, out TickDirection direction)
      {
         // the side: at the ask a buyer, at the bid a seller; without a spread the side the price moved to
         if (!double.IsNaN(LastPrice) && price != LastPrice)
         {
            _direction = price > LastPrice ? TickDirection.Up : TickDirection.Down;
            _side = price > LastPrice ? AggressorFlag.Buy : AggressorFlag.Sell;
         }
         if (_symbol.Ask > _symbol.Bid)
         {
            if (price >= _symbol.Ask) _side = AggressorFlag.Buy;
            else if (price <= _symbol.Bid) _side = AggressorFlag.Sell;
         }
         aggressor = _side;
         direction = _direction;

         var minuteStart = ticks - ticks % TimeSpan.TicksPerMinute;
         if (_minuteCount == 0 || _minutes[_minuteCount - 1].Ticks != minuteStart)
         {
            if (_minuteCount == _minutes.Length) Array.Resize(ref _minutes, _minutes.Length * 2);
            _minutes[_minuteCount++] = new QtMinute { Ticks = minuteStart, Open = price, High = price, Low = price };
         }
         ref var minute = ref _minutes[_minuteCount - 1];
         if (price > minute.High) minute.High = price;
         if (price < minute.Low) minute.Low = price;
         minute.Close = price;
         minute.Volume += size;
         minute.Count++;
         if (aggressor == AggressorFlag.Buy) { minute.BuyVolume += size; minute.BuyCount++; }
         else { minute.SellVolume += size; minute.SellCount++; }
         if (size > minute.MaxTrade) minute.MaxTrade = size;

         var most = QtEngine.Active.TradesKept;
         if (_tradeCount == _trades.Length)
         {
            if (_trades.Length < most)
               Array.Resize(ref _trades, Math.Min(_trades.Length * 2, most));
            else
            {
               var drop = _tradeCount / 4;
               Array.Copy(_trades, drop, _trades, 0, _tradeCount - drop);
               _tradeCount -= drop;
               _dropped += drop;
            }
         }
         _trades[_tradeCount++] = new Trade { Ticks = ticks, Price = price, Size = size, Aggressor = aggressor, Direction = direction };

         var newDay = ticks >= _dayEnd;
         if (newDay)
         {
            _dayEnd = QtTime.Bar(_symbol, Period.DAY1, ticks).End;
            _symbol.PrevClose = LastPrice;
            _symbol.Open = _symbol.High = _symbol.Low = price;
            _symbol.Volume = 0;
            _symbol.Ticks = _symbol.Trades = 0;
         }
         if (price > _symbol.High) _symbol.High = price;
         if (price < _symbol.Low) _symbol.Low = price;
         _symbol.Volume += size;
         _symbol.Ticks++;
         _symbol.Trades++;
         _symbol.Last = price;
         _symbol.LastSize = size;
         _symbol.LastDateTime = new DateTime(ticks, DateTimeKind.Utc);
         LastPrice = price;
         LastTicks = ticks;
         TradesSeen++;

         // a series a handler asks for from now on holds this trade already: only the ones of before take it
         _now = _series.Count == 0 ? Array.Empty<HistoricalData>() : _series.ToArray();
         foreach (var series in _now)
         {
            series.Take(ticks, price, size, aggressor, direction);
            series.UpdateIndicators();
         }
         return newDay && TradesSeen > 1;
      }

      public void Publish()
      {
         foreach (var series in _now)
            series.Publish();
      }

      public HistoricalData CreateHistory(HistoryRequestParameters parameters)
      {
         if (parameters.Aggregation == null)
            parameters = new HistoryRequestParameters(parameters) { Aggregation = new HistoryAggregationTime(parameters.Period, parameters.HistoryType) };
         var data = new HistoricalData(_symbol, parameters);
         var from = data.FromTime.Ticks;
         var to = data.ToTime == default ? long.MaxValue : data.ToTime.Ticks;
         if (data.FromTime < FirstTime)
         {
            ShortHistory++;
            if (data.FromTime < FirstWanted) FirstWanted = data.FromTime;
         }
         if (data.IsTimeSeries && data.Period.Ticks % TimeSpan.TicksPerMinute == 0)
         {
            for (var i = FirstMinute(from); i < _minuteCount && _minutes[i].Ticks < to; i++)
               data.TakeMinute(_minutes[i]);
         }
         else
         {
            if (_dropped > 0 && (_tradeCount == 0 || from < _trades[0].Ticks)) CutTickHistory++;
            for (var i = FirstTrade(from); i < _tradeCount && _trades[i].Ticks < to; i++)
               data.Take(_trades[i].Ticks, _trades[i].Price, _trades[i].Size, _trades[i].Aggressor, _trades[i].Direction);
         }
         if (data.Live)
            _series.Add(data);
         return data;
      }

      public void Remove(HistoricalData data) => _series.Remove(data);

      /// <summary>[DAILY-START] the series of a strategy instance that is gone.</summary>
      public void DropSeries()
      {
         _series.Clear();
         _now = Array.Empty<HistoricalData>();
      }

      /// <summary>[VOLUME-ANALYSIS] The past of a series: trade by trade with the price levels where the trades are still
      /// held, otherwise the totals of its minutes.</summary>
      public void FillVolumeAnalysis(HistoricalData data)
      {
         if (data.Count == 0) return;
         var from = data.At(0).TicksLeft;
         if (_dropped == 0 || (_tradeCount > 0 && _trades[0].Ticks <= from))
         {
            for (var i = FirstTrade(from); i < _tradeCount; i++)
               data.AddTrade(_trades[i].Ticks, _trades[i].Price, _trades[i].Size, _trades[i].Aggressor);
            return;
         }
         for (var i = FirstMinute(from); i < _minuteCount; i++)
            data.AddMinute(_minutes[i]);
      }

      private int FirstMinute(long ticks)
      {
         int lo = 0, hi = _minuteCount;
         while (lo < hi)
         {
            var mid = (lo + hi) / 2;
            if (_minutes[mid].Ticks < ticks) lo = mid + 1;
            else hi = mid;
         }
         return lo;
      }

      private int FirstTrade(long ticks)
      {
         int lo = 0, hi = _tradeCount;
         while (lo < hi)
         {
            var mid = (lo + hi) / 2;
            if (_trades[mid].Ticks < ticks) lo = mid + 1;
            else hi = mid;
         }
         return lo;
      }
   }
}
