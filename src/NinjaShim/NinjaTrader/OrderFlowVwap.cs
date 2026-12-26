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

// [ORDER-FLOW-VWAP] The session VWAP with its bands, which the platform keeps in a compiled assembly: names and parameters as strategies
// call it. Written from the definition of a VWAP, not measured against the platform: the typical price of each bar of the
// input's series weighted with its volume, from the first bar of the session on, and the volume-weighted standard
// deviation around it. Both resolutions read the bars; on the platform the tick resolution reads single trades. With other
// trading hours than the series' own a bar outside them does not count and repeats the last values.

using System;
using System.ComponentModel;
using System.Xml.Serialization;
using NinjaTrader.Data;

namespace NinjaTrader.NinjaScript.Indicators
{
   public enum VWAPResolution { Standard, Tick }
   public enum VWAPStandardDeviations { None, One, Two, Three }

   public class OrderFlowVWAP : Indicator
   {
      private int _bar = -1;
      private SessionIterator _sessions;                    // of other hours than the series' own
      private DateTime _sessionEnd = DateTime.MaxValue;
      private bool _inside = true;
      private double _volume, _weighted, _squares;          // of the session up to the current bar
      private double _volume0, _weighted0, _squares0;       // up to the bar before it

      public VWAPResolution Resolution { get; set; }
      public TradingHours TradingHoursInstance { get; set; }
      public VWAPStandardDeviations NumStandardDeviations { get; set; }
      public double SD1Multiplier { get; set; } = 1;
      public double SD2Multiplier { get; set; } = 2;
      public double SD3Multiplier { get; set; } = 3;

      protected override void OnStateChange()
      {
         if (State != State.SetDefaults)
            return;
         Name = "OrderFlowVWAP";
         IsOverlay = true;
         foreach (var plot in new[] { "VWAP", "StdDev1Upper", "StdDev1Lower", "StdDev2Upper", "StdDev2Lower", "StdDev3Upper", "StdDev3Lower" })
            AddPlot(System.Windows.Media.Brushes.Goldenrod, plot);
      }

      protected override void OnBarUpdate()
      {
         if (CurrentBar != _bar)
         {
            if (_bar < 0 && TradingHoursInstance != null && TradingHoursInstance != TradingHours.UseDataSeriesSettingsInstance
                && TradingHoursInstance != Bars.TradingHours)
               _sessions = new SessionIterator(Bars, TradingHoursInstance);
            _bar = CurrentBar;
            var fresh = Bars.IsFirstBarOfSession;
            _inside = _sessions == null || _sessions.IsInSession(Time[0], true, true);
            if (_sessions != null)
            {
               if (_inside) _sessions.GetNextSession(Time[0], true);
               fresh = _sessions.ActualSessionEnd != _sessionEnd;
               _sessionEnd = _sessions.ActualSessionEnd;
            }
            (_volume0, _weighted0, _squares0) = fresh ? (0, 0, 0) : (_volume, _weighted, _squares);
         }
         double price = (High[0] + Low[0] + Close[0]) / 3, volume = _inside ? Volume[0] : 0;
         (_volume, _weighted, _squares) = (_volume0 + volume, _weighted0 + volume * price, _squares0 + volume * price * price);
         double vwap = _volume > 0 ? _weighted / _volume : price;
         double deviation = _volume > 0 ? Math.Sqrt(Math.Max(0, _squares / _volume - vwap * vwap)) : 0;
         VWAP[0] = vwap;
         var factors = new[] { SD1Multiplier, SD2Multiplier, SD3Multiplier };
         for (int i = 0; i < (int)NumStandardDeviations; i++)
         {
            Values[1 + 2 * i][0] = vwap + factors[i] * deviation;
            Values[2 + 2 * i][0] = vwap - factors[i] * deviation;
         }
      }

      [Browsable(false)] [XmlIgnore] public Series<double> VWAP => Values[0];
      [Browsable(false)] [XmlIgnore] public Series<double> StdDev1Upper => Values[1];
      [Browsable(false)] [XmlIgnore] public Series<double> StdDev1Lower => Values[2];
      [Browsable(false)] [XmlIgnore] public Series<double> StdDev2Upper => Values[3];
      [Browsable(false)] [XmlIgnore] public Series<double> StdDev2Lower => Values[4];
      [Browsable(false)] [XmlIgnore] public Series<double> StdDev3Upper => Values[5];
      [Browsable(false)] [XmlIgnore] public Series<double> StdDev3Lower => Values[6];
   }

   public partial class Indicator
   {
      private OrderFlowVWAP[] cacheOrderFlowVWAP;

      public OrderFlowVWAP OrderFlowVWAP(VWAPResolution resolution, TradingHours tradingHoursInstance,
         VWAPStandardDeviations numStandardDeviations, double sD1Multiplier, double sD2Multiplier, double sD3Multiplier)
         => OrderFlowVWAP(Input, resolution, tradingHoursInstance, numStandardDeviations, sD1Multiplier, sD2Multiplier, sD3Multiplier);

      public OrderFlowVWAP OrderFlowVWAP(ISeries<double> input, VWAPResolution resolution, TradingHours tradingHoursInstance,
         VWAPStandardDeviations numStandardDeviations, double sD1Multiplier, double sD2Multiplier, double sD3Multiplier)
      {
         if (cacheOrderFlowVWAP != null)
            foreach (var c in cacheOrderFlowVWAP)
               if (c != null && c.Resolution == resolution && c.TradingHoursInstance == tradingHoursInstance
                   && c.NumStandardDeviations == numStandardDeviations && c.SD1Multiplier == sD1Multiplier
                   && c.SD2Multiplier == sD2Multiplier && c.SD3Multiplier == sD3Multiplier && c.EqualsInput(input))
                  return c;
         return CacheIndicator<OrderFlowVWAP>(new OrderFlowVWAP
         {
            Resolution = resolution, TradingHoursInstance = tradingHoursInstance, NumStandardDeviations = numStandardDeviations,
            SD1Multiplier = sD1Multiplier, SD2Multiplier = sD2Multiplier, SD3Multiplier = sD3Multiplier,
         }, input, ref cacheOrderFlowVWAP);
      }
   }
}

namespace NinjaTrader.NinjaScript.Strategies
{
   public partial class Strategy
   {
      public Indicators.OrderFlowVWAP OrderFlowVWAP(Indicators.VWAPResolution resolution, TradingHours tradingHoursInstance,
         Indicators.VWAPStandardDeviations numStandardDeviations, double sD1Multiplier, double sD2Multiplier, double sD3Multiplier)
         => indicator.OrderFlowVWAP(Input, resolution, tradingHoursInstance, numStandardDeviations, sD1Multiplier, sD2Multiplier, sD3Multiplier);

      public Indicators.OrderFlowVWAP OrderFlowVWAP(ISeries<double> input, Indicators.VWAPResolution resolution, TradingHours tradingHoursInstance,
         Indicators.VWAPStandardDeviations numStandardDeviations, double sD1Multiplier, double sD2Multiplier, double sD3Multiplier)
         => indicator.OrderFlowVWAP(input, resolution, tradingHoursInstance, numStandardDeviations, sD1Multiplier, sD2Multiplier, sD3Multiplier);
   }
}
