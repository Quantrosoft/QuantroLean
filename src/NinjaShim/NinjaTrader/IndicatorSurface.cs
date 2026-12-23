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

namespace NinjaTrader.NinjaScript.Indicators
{
   public partial class Indicator : NinjaTrader.NinjaScript.ISeries<double>
   {
      /// <summary>[INDICATOR-COUNT] The platform's Count is the number of bars, also before the indicator has computed
      /// the current one: the stock Swing tests `barsAgo >= Count` before its Update() (@Swing.cs SwingHighBar), so
      /// the stock TrendLines, which calls it on a Swing it created, threw on its first bar while Count was the
      /// length of the still empty value series. Outside its own computation an indicator gives the bar count of its
      /// host series (its values follow on the next read); inside, the bars it has computed. While another indicator
      /// catches up over past bars, the host series ends at the bar being computed ([CATCHUP-HOST-ANCHOR]): before,
      /// Count was that of the last bar, and CrossBelow(ROC(7), x, 1) on the first bar of the catch-up read a bar
      /// before the first one.</summary>
      public int Count
      {
         get
         {
            int own = Value != null ? Value.Count : 0;
            if (_runtime == null || _driving) return own;
            int host = (CurrentBars != null && _hostIdx >= 0 && _hostIdx < CurrentBars.Length)
                          ? CurrentBars[_hostIdx] + 1 : own;
            var hostBars = BarsArray != null && _hostIdx >= 0 && _hostIdx < BarsArray.Length ? BarsArray[_hostIdx] : null;
            int anchor = hostBars != null ? ((IAnchorableSeries)hostBars.Close).AnchorIndex : -1;
            if (anchor >= 0 && anchor + 1 < host) host = anchor + 1;
            return System.Math.Max(own, host);
         }
      }
   }
}

namespace NinjaTrader.NinjaScript
{
   public partial class NinjaScriptBase
   {
      public System.Windows.Media.Brush BarBrush { get; set; }
   }
}
