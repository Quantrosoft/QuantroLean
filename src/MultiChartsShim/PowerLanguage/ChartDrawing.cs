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
using System.Drawing;
using System.Windows.Forms;

// Drawing on the chart and the chart's tool bar: a backtest has neither, so a drawer is kept and never called and the tool
// bar never opens. The quote board (StatusLine) holds real-time quotes only and reads 0 here.
namespace PowerLanguage
{
   /// <summary>When a custom drawer is called while the chart is painted.</summary>
   public enum EDrawPhases { BeforeBGShapes, BeforeSeries, BeforeFGShapes, Final }

   /// <summary>A study that paints on the chart itself.</summary>
   public interface IChartCustomDrawer
   {
      void Draw(DrawContext context, EDrawPhases phase);
   }

   public interface IChartCustomDrawEnvironment
   {
      IInstrument Bars { get; }
      double ChartBarCloseDistance { get; }
      PointF ChartPoint2Point(ChartPoint point);
      ChartPoint Point2ChartPoint(PointF point);
      float BarIndex2PointX(int barIndex);
   }

   /// <summary>What a custom drawer paints with.</summary>
   public struct DrawContext
   {
      public Graphics graphics { get; set; }
      public RectangleF FullRect { get; set; }
      public RectangleF DrawRect { get; set; }
      public RectangleF DirtyRect { get; set; }
      public Font StatusLineFont { get; set; }
      public IChartCustomDrawEnvironment Environment { get; set; }
   }

   public interface IChartCustomDrawRegistrator
   {
      void Register(IChartCustomDrawer drawer);
      void Unregister(IChartCustomDrawer drawer);
      void ReDraw();
   }

   public interface IChartToolBar
   {
      void AccessToolBar(Action<ToolStrip> action);
      void AccessToolBarAsync(Action<ToolStrip> action);
   }

   /// <summary>The quote board of an instrument: real-time quotes, 0 without them.</summary>
   public interface IStatusLine
   {
      double Ask { get; }
      double Bid { get; }
      double Last { get; }
      double Open { get; }
      double High { get; }
      double Low { get; }
      double Close { get; }
      double PrevClose { get; }
      double LastVolume { get; }
      DateTime Time { get; }
   }

   internal sealed class McNoChart : IChartCustomDrawRegistrator, IChartToolBar, IStatusLine
   {
      public static readonly McNoChart One = new McNoChart();
      public void Register(IChartCustomDrawer drawer) { }
      public void Unregister(IChartCustomDrawer drawer) { }
      public void ReDraw() { }
      public void AccessToolBar(Action<ToolStrip> action) { }
      public void AccessToolBarAsync(Action<ToolStrip> action) { }
      public double Ask => 0;
      public double Bid => 0;
      public double Last => 0;
      public double Open => 0;
      public double High => 0;
      public double Low => 0;
      public double Close => 0;
      public double PrevClose => 0;
      public double LastVolume => 0;
      public DateTime Time => default;
   }
}
