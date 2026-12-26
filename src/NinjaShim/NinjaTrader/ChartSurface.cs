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
using System.Windows.Media;

namespace NinjaTrader.NinjaScript
{
   public class BrushSeries
   {
      public Brush this[int barsAgo] { get => null; set { } }
   }

   public partial class NinjaScriptBase
   {
      public NinjaTrader.Gui.Chart.ChartControl ChartControl => null;

      // the platform's background colouring (reflection: BackBrushes and BackBrushesAll are BrushSeries, BackBrushAll a
      // Brush, on NinjaScriptBase); a backtest draws nothing
      private BrushSeries _backBrushes;
      public BrushSeries BackBrushes { get => _backBrushes ?? (_backBrushes = new BrushSeries()); set => _backBrushes = value; }
      private BrushSeries _backBrushesAll;
      public BrushSeries BackBrushesAll { get => _backBrushesAll ?? (_backBrushesAll = new BrushSeries()); set => _backBrushesAll = value; }
      public System.Windows.Media.Brush BackBrushAll { get; set; }

      private BrushSeries[] _plotBrushes;
      public BrushSeries[] PlotBrushes
      {
         get
         {
            if (_plotBrushes == null)
            {
               _plotBrushes = new BrushSeries[16];
               for (int i = 0; i < _plotBrushes.Length; i++) _plotBrushes[i] = new BrushSeries();
            }
            return _plotBrushes;
         }
      }

      private static int _atmSeq;
      public string GetAtmStrategyUniqueId()
         => DateTime.UtcNow.Ticks.ToString("x") + "-" + (++_atmSeq);

      public bool IsAdoptAccountPositionAware { get; set; }
      public long GetCurrentBidVolume() => 0;
      public long GetCurrentAskVolume() => 0;
   }
}

// (ChartControl.Dispatcher is declared in GraphicsStubs.cs.)
