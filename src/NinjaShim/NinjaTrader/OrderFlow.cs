/*
MIT License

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

// [ORDER-FLOW] The cumulative delta indicator and the volumetric bars, which the platform keeps in a compiled assembly. Names,
// types and parameters are those of its assemblies (reflection); the numbers are written from their public description, not
// measured against the platform:
//  - BidAsk: a trade at the ask or above it was bought, one at the bid or below it was sold, one between them is neither and does not count.
//  - UpDownTick: a trade above the one before was bought, one below it sold, one at the same price goes with the one before.
//  - The session's sum starts anew with the first trade of a session.
// They are fed with every trade tick a series is built from, so they are as fine as those ticks: a run on a few ticks a
// minute gives a coarse delta, a run on all trades the real one. A series does this work only when a script asks for it.

using System;
using System.Collections.Generic;
using System.ComponentModel;
using System.Xml.Serialization;
using NinjaTrader.Data;
using NinjaTrader.NinjaScript.BarsTypes;
using NinjaTrader.NinjaScript.Indicators;

namespace NinjaTrader.Data
{
   public enum VolumetricDeltaType { BidAsk, UpDownTick }

   /// <summary>One reader of the trades behind a series, bar by bar; <see cref="Index"/> is the bar in progress.</summary>
   internal abstract class FlowTrack
   {
      private readonly bool _upDown;
      private readonly int _filter;
      private double _last;
      private int _side;
      private SessionIterator _sessions;
      private DateTime _sessionEnd;

      protected FlowTrack(bool upDown, int filter, int index) { _upDown = upDown; _filter = filter; Index = index; }

      public int Index { get; private set; }
      public bool Is(bool upDown, int filter) => _upDown == upDown && _filter == filter;

      public void Trade(Bars bars, DateTime ts, double price, double bid, double ask, long volume)
      {
         _side = !_upDown ? (ask <= bid ? 0 : price >= ask ? 1 : price <= bid ? -1 : 0)
                 : _last <= 0 ? 0 : price > _last ? 1 : price < _last ? -1 : _side;
         _last = price;
         if (ts >= _sessionEnd)
         {
            _sessions ??= new SessionIterator { Bars = bars };
            _sessionEnd = _sessions.SessionEndUtc(ts);
            NewSession();
         }
         if (volume >= _filter) Take(price, volume, _side);
      }

      /// <summary>The bar in progress becomes bar <paramref name="index"/>; a bars type can also take its last bar back.</summary>
      public void MoveTo(int index)
      {
         while (Index < index) { Close(); Index++; }
         while (Index > index && Index > 0) { Index--; Reopen(); }
      }

      protected abstract void NewSession();
      protected abstract void Take(double price, long volume, int side);
      protected abstract void Close();
      protected abstract void Reopen();
   }

   /// <summary>The delta of one bar: the session's sum before it, and the highest, lowest and last sum inside it from 0 on.</summary>
   internal struct BarDelta { public long Before, High, Low, Close; }

   internal sealed class DeltaTrack : FlowTrack
   {
      private readonly List<BarDelta> _done = new List<BarDelta>();
      private readonly int _first;   // the bar the track began with: it knows nothing about those before
      private BarDelta _now;

      public DeltaTrack(bool upDown, int filter, int index) : base(upDown, filter, index) => _first = index;

      public BarDelta this[int bar] => bar == Index ? _now : bar >= _first && bar < Index ? _done[bar - _first] : default;

      protected override void NewSession() => _now.Before = -_now.Close;   // of a bar that runs across: its part of the new session
      protected override void Take(double price, long volume, int side)
      {
         _now.Close += side * volume;
         _now.High = Math.Max(_now.High, _now.Close);
         _now.Low = Math.Min(_now.Low, _now.Close);
      }
      protected override void Close()
      {
         _done.Add(_now);
         _now = new BarDelta { Before = _now.Before + _now.Close };
      }
      protected override void Reopen()
      {
         if (_done.Count == 0) return;
         var last = _done[_done.Count - 1];
         _done.RemoveAt(_done.Count - 1);
         _now = new BarDelta
         {
            Before = last.Before, Close = last.Close + _now.Close,
            High = Math.Max(last.High, last.Close + _now.High), Low = Math.Min(last.Low, last.Close + _now.Low),
         };
      }
   }

   public partial class Bars
   {
      private List<FlowTrack> _flow;   // null: no script asked for the trades

      internal void FlowTrade(DateTime ts, double price, double bid, double ask, long volume)
      {
         if (_flow == null || price <= 0 || volume <= 0) return;
         foreach (var track in _flow) track.Trade(this, ts, price, bid, ask, volume);
      }
      internal void FlowMoveTo(int index)
      {
         if (_flow == null) return;
         foreach (var track in _flow) track.MoveTo(index);
      }
      internal void FlowClose()
      {
         if (_flow == null) return;
         foreach (var track in _flow) track.MoveTo(track.Index + 1);
      }

      private int ClosedBars => Count - (FormingSlotMirrored ? 1 : 0);

      internal DeltaTrack DeltaOf(bool upDown, int filter)
      {
         _flow ??= new List<FlowTrack>();
         foreach (var track in _flow)
            if (track is DeltaTrack known && known.Is(upDown, filter)) return known;
         var delta = new DeltaTrack(upDown, filter, ClosedBars);
         _flow.Add(delta);
         return delta;
      }

      /// <summary>The bars of the series also keep their volume by price, as the platform's Volumetric bars over a base period do.</summary>
      public void MakeVolumetric(VolumetricDeltaType deltaType, int ticksPerLevel, int sizeFilter)
      {
         if (Count > 0) throw new InvalidOperationException("[SHIM] a series becomes volumetric before its first bar.");
         var type = new VolumetricBarsType(this, deltaType, ticksPerLevel, sizeFilter) { BarsPeriod = BarsPeriod };
         BarsType = type;
         (_flow ??= new List<FlowTrack>()).Add(type.Track);
         BarsPeriod = new BarsPeriod
         {
            BarsPeriodType = BarsPeriodType.Volumetric, Value = BarsPeriod.Value, Value2 = ticksPerLevel,
            BaseBarsPeriodType = BarsPeriod.BarsPeriodType, BaseBarsPeriodValue = BarsPeriod.Value,
         };
      }
   }
}

namespace NinjaTrader.NinjaScript.BarsTypes
{
   /// <summary>The volume of one bar by price level, bought and sold.</summary>
   public class VolumetricData
   {
      private readonly double _level;   // height of a price level
      private long[] _ask = Array.Empty<long>(), _bid = Array.Empty<long>();
      private long _low;                // number of the lowest level held
      private double _highest = double.MinValue, _lowest = double.MaxValue;

      internal VolumetricData(double level, long before) { _level = level; Before = before; }
      internal long Before { get; set; }   // the session's delta before this bar

      internal void Add(double price, long volume, int side)
      {
         if (price > _highest) { _highest = price; DeltaSh = 0; }
         if (price < _lowest) { _lowest = price; DeltaSl = 0; }
         if (side == 0) return;
         long at = LevelOf(price);
         if (_ask.Length == 0) { _low = at; _ask = new long[1]; _bid = new long[1]; }
         else if (at < _low || at >= _low + _ask.Length)
         {
            long low = Math.Min(at, _low), high = Math.Max(at, _low + _ask.Length - 1);
            var ask = new long[high - low + 1];
            var bid = new long[high - low + 1];
            Array.Copy(_ask, 0, ask, _low - low, _ask.Length);
            Array.Copy(_bid, 0, bid, _low - low, _bid.Length);
            (_ask, _bid, _low) = (ask, bid, low);
         }
         (side > 0 ? _ask : _bid)[at - _low] += volume;
         if (side > 0) TotalBuyingVolume += volume; else TotalSellingVolume += volume;
         Trades++;
         DeltaSh += side * volume;
         DeltaSl += side * volume;
         MaxSeenDelta = Math.Max(MaxSeenDelta, BarDelta);
         MinSeenDelta = Math.Min(MinSeenDelta, BarDelta);
      }

      internal void AddAll(VolumetricData later)
      {
         long start = BarDelta;
         for (int i = 0; i < later._ask.Length; i++)
         {
            double price = (later._low + i) * _level;
            if (later._ask[i] > 0) Add(price, later._ask[i], 1);
            if (later._bid[i] > 0) Add(price, later._bid[i], -1);
         }
         (MaxSeenDelta, MinSeenDelta) = (Math.Max(MaxSeenDelta, start + later.MaxSeenDelta), Math.Min(MinSeenDelta, start + later.MinSeenDelta));
      }

      private long LevelOf(double price) => (long)Math.Floor(price / _level + 1e-6);
      private long At(long[] side, double price)
      {
         long i = LevelOf(price) - _low;
         return i >= 0 && i < side.Length ? side[i] : 0;
      }

      public long BarDelta => TotalBuyingVolume - TotalSellingVolume;
      /// <summary>The session's delta up to this bar.</summary>
      public long CumulativeDelta => Before + BarDelta;
      /// <summary>The delta since the bar last made its high / low.</summary>
      public long DeltaSh { get; private set; }
      public long DeltaSl { get; private set; }
      public double High => _highest == double.MinValue ? 0 : _highest;
      public double Low => _lowest == double.MaxValue ? 0 : _lowest;
      public long MaxSeenDelta { get; private set; }
      public long MinSeenDelta { get; private set; }
      public long Trades { get; private set; }
      public long TotalBuyingVolume { get; private set; }
      public long TotalSellingVolume { get; private set; }
      public long TotalVolume => TotalBuyingVolume + TotalSellingVolume;

      public long GetAskVolumeForPrice(double price) => At(_ask, price);
      public long GetBidVolumeForPrice(double price) => At(_bid, price);
      public long GetTotalVolumeForPrice(double price) => At(_ask, price) + At(_bid, price);
      public long GetDeltaForPrice(double price) => At(_ask, price) - At(_bid, price);
      /// <summary>The bar's delta in percent of its volume.</summary>
      public double GetDeltaPercent() => TotalVolume > 0 ? 100.0 * BarDelta / TotalVolume : 0;

      /// <summary>The largest volume of a price level and that level: bought (true), sold (false) or both (null).</summary>
      public long GetMaximumVolume(bool? askVolume, out double price)
      {
         long most = 0;
         price = 0;
         for (int i = 0; i < _ask.Length; i++)
         {
            long v = (askVolume != false ? _ask[i] : 0) + (askVolume != true ? _bid[i] : 0);
            if (v > most) (most, price) = (v, Math.Round((_low + i) * _level, 10));
         }
         return most;
      }

      public long GetMaximumPositiveDelta()
      {
         long most = 0;
         for (int i = 0; i < _ask.Length; i++) most = Math.Max(most, _ask[i] - _bid[i]);
         return most;
      }

      public long GetMaximumNegativeDelta()
      {
         long most = 0;
         for (int i = 0; i < _ask.Length; i++) most = Math.Min(most, _ask[i] - _bid[i]);
         return most;
      }
   }

   /// <summary>The bars type of a volumetric series: Volumes[i] is bar i (absolute index). The bars themselves come from the
   /// series' base period.</summary>
   public class VolumetricBarsType : NinjaTrader.Data.BarsType
   {
      internal VolumetricBarsType(NinjaTrader.Data.Bars bars, NinjaTrader.Data.VolumetricDeltaType deltaType, int ticksPerLevel, int sizeFilter)
      {
         double tick = bars.Instrument?.MasterInstrument?.TickSize ?? 0;
         if (tick <= 0 || ticksPerLevel <= 0)
            throw new ArgumentException($"[SHIM] volumetric bars need a tick size and at least one tick per level (given {tick}, {ticksPerLevel}).");
         Name = "Volumetric";
         Track = new Levels(tick * ticksPerLevel, deltaType == NinjaTrader.Data.VolumetricDeltaType.UpDownTick, sizeFilter);
      }

      internal Levels Track { get; }
      public VolumetricData[] Volumes => Track.Bars;

      internal sealed class Levels : NinjaTrader.Data.FlowTrack
      {
         private readonly double _level;
         public Levels(double level, bool upDown, int filter) : base(upDown, filter, 0)
         {
            _level = level;
            Bars[0] = new VolumetricData(level, 0);
         }

         public VolumetricData[] Bars { get; private set; } = new VolumetricData[1024];
         protected override void NewSession() => Bars[Index].Before = -Bars[Index].BarDelta;
         protected override void Take(double price, long volume, int side) => Bars[Index].Add(price, volume, side);
         protected override void Close()
         {
            if (Index + 1 >= Bars.Length)
            {
               var grown = new VolumetricData[Bars.Length * 2];
               Array.Copy(Bars, grown, Bars.Length);
               Bars = grown;
            }
            Bars[Index + 1] = new VolumetricData(_level, Bars[Index].CumulativeDelta);
         }
         protected override void Reopen()
         {
            Bars[Index].AddAll(Bars[Index + 1]);
            Bars[Index + 1] = null;
         }
      }
   }
}

namespace NinjaTrader.NinjaScript.Indicators
{
   public enum CumulativeDeltaPeriod { Session, Bar }
   public enum CumulativeDeltaType { BidAsk, UpDownTick }

   /// <summary>The delta as a bar of its own: from the sum before the bar (Session) or from 0 (Bar).</summary>
   public class OrderFlowCumulativeDelta : Indicator
   {
      private DeltaTrack _track;

      public CumulativeDeltaType DeltaType { get; set; }
      public CumulativeDeltaPeriod Period { get; set; }
      public int SizeFilter { get; set; }

      protected override void OnStateChange()
      {
         if (State != State.SetDefaults)
            return;
         Name = "OrderFlowCumulativeDelta";
         foreach (var plot in new[] { "DeltaClose", "DeltaOpen", "DeltaHigh", "DeltaLow" })
            AddPlot(System.Windows.Media.Brushes.Gray, plot);
      }

      /// <summary>From here on the series counts for this indicator: when the script creates it, not at its first bar.</summary>
      internal void Follow(Bars bars) => _track ??= bars?.DeltaOf(DeltaType == CumulativeDeltaType.UpDownTick, SizeFilter);

      protected override void OnBarUpdate()
      {
         Follow(Bars);
         var bar = _track[CurrentBar];
         long before = Period == CumulativeDeltaPeriod.Session ? bar.Before : 0;
         DeltaOpen[0] = before;
         DeltaHigh[0] = before + bar.High;
         DeltaLow[0] = before + bar.Low;
         DeltaClose[0] = before + bar.Close;
      }

      [Browsable(false)] [XmlIgnore] public Series<double> DeltaClose => Values[0];
      [Browsable(false)] [XmlIgnore] public Series<double> DeltaOpen => Values[1];
      [Browsable(false)] [XmlIgnore] public Series<double> DeltaHigh => Values[2];
      [Browsable(false)] [XmlIgnore] public Series<double> DeltaLow => Values[3];
   }

   public partial class Indicator
   {
      private OrderFlowCumulativeDelta[] cacheOrderFlowCumulativeDelta;

      public OrderFlowCumulativeDelta OrderFlowCumulativeDelta(CumulativeDeltaType deltaType, CumulativeDeltaPeriod period, int sizeFilter)
         => OrderFlowCumulativeDelta(Input, deltaType, period, sizeFilter);

      public OrderFlowCumulativeDelta OrderFlowCumulativeDelta(ISeries<double> input, CumulativeDeltaType deltaType,
         CumulativeDeltaPeriod period, int sizeFilter)
      {
         if (cacheOrderFlowCumulativeDelta != null)
            foreach (var c in cacheOrderFlowCumulativeDelta)
               if (c != null && c.DeltaType == deltaType && c.Period == period && c.SizeFilter == sizeFilter && c.EqualsInput(input))
                  return c;
         var made = CacheIndicator<OrderFlowCumulativeDelta>(
            new OrderFlowCumulativeDelta { DeltaType = deltaType, Period = period, SizeFilter = sizeFilter }, input, ref cacheOrderFlowCumulativeDelta);
         made.Follow(made.Bars);
         return made;
      }
   }
}

namespace NinjaTrader.NinjaScript.Strategies
{
   public partial class Strategy
   {
      public Indicators.OrderFlowCumulativeDelta OrderFlowCumulativeDelta(Indicators.CumulativeDeltaType deltaType,
         Indicators.CumulativeDeltaPeriod period, int sizeFilter) => indicator.OrderFlowCumulativeDelta(Input, deltaType, period, sizeFilter);

      public Indicators.OrderFlowCumulativeDelta OrderFlowCumulativeDelta(ISeries<double> input, Indicators.CumulativeDeltaType deltaType,
         Indicators.CumulativeDeltaPeriod period, int sizeFilter) => indicator.OrderFlowCumulativeDelta(input, deltaType, period, sizeFilter);
   }
}

namespace NinjaTrader.NinjaScript
{
   public partial class NinjaScriptBase
   {
      /// <summary>A series whose bars keep their volume by price; it comes to BarsArray like one of AddDataSeries.</summary>
      protected void AddVolumetric(string instrumentName, NinjaTrader.Data.BarsPeriodType baseBarsPeriodType, int baseBarsPeriodTypeValue,
         NinjaTrader.Data.VolumetricDeltaType deltaType, int ticksPerLevel)
         => _runtime?.AddVolumetric(instrumentName, baseBarsPeriodType, baseBarsPeriodTypeValue, deltaType, ticksPerLevel, 0, null);
      protected void AddVolumetric(string instrumentName, NinjaTrader.Data.BarsPeriodType baseBarsPeriodType, int baseBarsPeriodTypeValue,
         NinjaTrader.Data.VolumetricDeltaType deltaType, int ticksPerLevel, bool? isResetOnNewTradingDay)
         => _runtime?.AddVolumetric(instrumentName, baseBarsPeriodType, baseBarsPeriodTypeValue, deltaType, ticksPerLevel, 0, null);
      protected void AddVolumetric(string instrumentName, NinjaTrader.Data.BarsPeriodType baseBarsPeriodType, int baseBarsPeriodTypeValue,
         NinjaTrader.Data.VolumetricDeltaType deltaType, int ticksPerLevel, string tradingHoursName, bool? isResetOnNewTradingDay)
         => _runtime?.AddVolumetric(instrumentName, baseBarsPeriodType, baseBarsPeriodTypeValue, deltaType, ticksPerLevel, 0, tradingHoursName);
      protected void AddVolumetric(string instrumentName, NinjaTrader.Data.BarsPeriodType baseBarsPeriodType, int baseBarsPeriodTypeValue,
         NinjaTrader.Data.VolumetricDeltaType deltaType, int ticksPerLevel, int sizeFilter, string tradingHoursName, bool? isResetOnNewTradingDay)
         => _runtime?.AddVolumetric(instrumentName, baseBarsPeriodType, baseBarsPeriodTypeValue, deltaType, ticksPerLevel, sizeFilter, tradingHoursName);
   }
}
