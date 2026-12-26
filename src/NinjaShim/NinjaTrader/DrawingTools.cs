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

// Shim — NinjaTrader.NinjaScript.DrawingTools namespace.
// `Draw.TextFixed`, `Draw.Line`, `Draw.HorizontalLine`, etc. All no-op stubs
// returning a dummy object so the strategy can reference them (e.g., remove
// or recolor) without crashing.

using System;
using System.Windows.Media;
using NinjaTrader.NinjaScript;

namespace NinjaTrader.NinjaScript.DrawingTools
{
   /// <summary>The platform's IDrawingTool, the members a strategy reads of a drawing (reflection on its
   /// metadata).</summary>
   public interface IDrawingTool
   {
      string Tag { get; set; }
      string Id { get; set; }
      bool IsLocked { get; set; }
      bool IsGlobalDrawingTool { get; set; }
      int PanelIndex { get; set; }
   }

   /// <summary>The platform's ChartAnchor, the values a strategy reads of a drawing's point (reflection on its
   /// metadata): price, time, bars ago and the bar it was drawn on.</summary>
   public class ChartAnchor
   {
      public double Price { get; set; }
      public DateTime Time { get; set; }
      public int BarsAgo { get; set; }
      public double SlotIndex { get; set; }
      public int DrawnOnBar { get; set; }
   }

   public class DrawingTool : NinjaTrader.NinjaScript.NinjaScript, IDrawingTool
   {
      public string Tag { get; set; }
      public string Id { get; set; }
      public bool IsLocked { get; set; }
      public bool IsGlobalDrawingTool { get; set; }
      public int PanelIndex { get; set; }
      public bool IsAutoScale { get; set; }
      public int ZOrder { get; set; }
      public bool IsSeparateZOrder { get; set; }

      // [DRAW-ANCHORS] the points of the drawing, filled from the Draw call (Draw.Place): a backtest has no user who
      // moves a drawing, so it stays where the script drew it. Lines and rectangles use start and end, single-point
      // tools (text, dots, arrows) the anchor.
      public ChartAnchor StartAnchor { get; set; } = new ChartAnchor();
      public ChartAnchor EndAnchor { get; set; } = new ChartAnchor();
      public ChartAnchor Anchor { get; set; } = new ChartAnchor();
   }

   public class Text : DrawingTool
   {
      public string DisplayText { get; set; }
      public Brush TextBrush { get; set; }
      // members of the platform's text tool (reflection on its metadata); nothing draws here
      public Gui.Tools.SimpleFont Font { get; set; } = new Gui.Tools.SimpleFont("Arial", 12);
      public Gui.Stroke OutlineStroke { get; set; } = new Gui.Stroke();
      public Brush AreaBrush { get; set; }
      public int AreaOpacity { get; set; }
      public int YPixelOffset { get; set; }
   }

   // the platform's chain: HorizontalLine, VerticalLine and Ray derive from Line, which carries the Stroke
   public class Line : DrawingTool
   {
      public Gui.Stroke Stroke { get; set; } = new Gui.Stroke();
   }
   public class HorizontalLine : Line { }
   public class VerticalLine : Line { }
   // the platform's chain: TextFixed : TextFixedBase : Text (reflection on its metadata)
   public class TextFixedBase : Text { }
   public class TextFixed : TextFixedBase { }
   // the platform's chain: Rectangle : ShapeBase : DrawingTool (reflection on its metadata); ShapeBase carries the
   // area and the outline - nothing draws here
   public abstract class ShapeBase : DrawingTool
   {
      public Brush AreaBrush { get; set; }
      public int AreaOpacity { get; set; }
      public Gui.Stroke OutlineStroke { get; set; } = new Gui.Stroke();
   }
   public class Rectangle : ShapeBase { }
   public class Dot : DrawingTool { }
   public class Square : DrawingTool { }
   public class Ray : Line { }
   public class Arrow : DrawingTool { }
   public class ArrowUp : DrawingTool { }
   public class ArrowDown : DrawingTool { }

   public enum TextPosition { TopLeft, TopRight, Center, BottomLeft, BottomRight }

   // partial: tools/NinjaCorpus adds the other Draw overloads of the local NinjaTrader installation as stubs
   public static partial class Draw
   {
      /// <summary>[DRAW-ANCHORS] Sets the anchors of a new drawing from its Draw call: start and end price, bars ago
      /// and time where the call has them (NaN, int.MinValue and default = not given; a time missing beside its
      /// bars ago is read from the owner's bars), and the bar it is drawn on.</summary>
      internal static T Place<T>(T tool, NinjaScriptBase owner, double startY, double endY, int startBarsAgo,
                                 int endBarsAgo, DateTime startTime, DateTime endTime) where T : DrawingTool
      {
         SetAnchor(tool.StartAnchor, owner, startY, startBarsAgo, startTime);
         SetAnchor(tool.EndAnchor, owner, endY, endBarsAgo, endTime);
         SetAnchor(tool.Anchor, owner, startY, startBarsAgo, startTime);
         return tool;
      }

      private static void SetAnchor(ChartAnchor anchor, NinjaScriptBase owner, double price, int barsAgo, DateTime time)
      {
         if (!double.IsNaN(price)) anchor.Price = price;
         if (barsAgo != int.MinValue) anchor.BarsAgo = barsAgo;
         if (time != default(DateTime)) anchor.Time = time;
         else if (barsAgo != int.MinValue && owner != null && barsAgo >= 0 && barsAgo <= owner.CurrentBar)
            anchor.Time = owner.Time[barsAgo];
         anchor.DrawnOnBar = owner?.CurrentBar ?? 0;
      }

      public static Text Text(NinjaScriptBase owner, string tag, string text, int barsAgo, double y, Brush brush)
         => Place(new Text { Tag = tag, DisplayText = text, TextBrush = brush },
                  owner, y, y, barsAgo, barsAgo, default(DateTime), default(DateTime));

      public static TextFixed TextFixed(NinjaScriptBase owner, string tag, string text, TextPosition position)
         => Place(new TextFixed { Tag = tag },
                  owner, double.NaN, double.NaN, int.MinValue, int.MinValue, default(DateTime), default(DateTime));

      public static TextFixed TextFixed(NinjaScriptBase owner, string tag, string text, TextPosition position,
                                        Brush textBrush, NinjaTrader.Gui.Tools.SimpleFont font,
                                        Brush outlineBrush, Brush areaBrush, int areaOpacity)
         => Place(new TextFixed { Tag = tag },
                  owner, double.NaN, double.NaN, int.MinValue, int.MinValue, default(DateTime), default(DateTime));

      public static Line Line(NinjaScriptBase owner, string tag, int startBarsAgo, double startY,
                              int endBarsAgo, double endY, Brush brush)
         => Place(new Line { Tag = tag },
                  owner, startY, endY, startBarsAgo, endBarsAgo, default(DateTime), default(DateTime));

      public static Line Line(NinjaScriptBase owner, string tag, bool isAutoScale,
                              int startBarsAgo, double startY, int endBarsAgo, double endY,
                              Brush brush, NinjaTrader.Gui.DashStyleHelper dashStyle, int width)
         => Place(new Line { Tag = tag, IsAutoScale = isAutoScale },
                  owner, startY, endY, startBarsAgo, endBarsAgo, default(DateTime), default(DateTime));

      public static HorizontalLine HorizontalLine(NinjaScriptBase owner, string tag, double y, Brush brush)
         => Place(new HorizontalLine { Tag = tag },
                  owner, y, y, int.MinValue, int.MinValue, default(DateTime), default(DateTime));

      public static HorizontalLine HorizontalLine(NinjaScriptBase owner, string tag,
         bool isAutoScale, double y, Brush brush, NinjaTrader.Gui.DashStyleHelper dashStyle, int width)
         => Place(new HorizontalLine { Tag = tag },
                  owner, y, y, int.MinValue, int.MinValue, default(DateTime), default(DateTime));

      public static VerticalLine VerticalLine(NinjaScriptBase owner, string tag, int barsAgo, Brush brush)
         => Place(new VerticalLine { Tag = tag },
                  owner, double.NaN, double.NaN, barsAgo, barsAgo, default(DateTime), default(DateTime));

      public static Rectangle Rectangle(NinjaScriptBase owner, string tag, int startBarsAgo, double startY,
                                        int endBarsAgo, double endY, Brush brush)
         => Place(new Rectangle { Tag = tag },
                  owner, startY, endY, startBarsAgo, endBarsAgo, default(DateTime), default(DateTime));

      public static Dot Dot(NinjaScriptBase owner, string tag, bool isAutoScale, int barsAgo, double y, Brush brush)
         => Place(new Dot { Tag = tag, IsAutoScale = isAutoScale },
                  owner, y, y, barsAgo, barsAgo, default(DateTime), default(DateTime));

      public static ArrowUp ArrowUp(NinjaScriptBase owner, string tag, bool isAutoScale, int barsAgo, double y, Brush brush)
         => Place(new ArrowUp { Tag = tag }, owner, y, y, barsAgo, barsAgo, default(DateTime), default(DateTime));

      public static ArrowDown ArrowDown(NinjaScriptBase owner, string tag, bool isAutoScale, int barsAgo, double y, Brush brush)
         => Place(new ArrowDown { Tag = tag }, owner, y, y, barsAgo, barsAgo, default(DateTime), default(DateTime));

      public static void Remove(NinjaScriptBase owner, string tag) { /* no-op */ }
      public static void RemoveDrawObjects(NinjaScriptBase owner) { /* no-op */ }

      // Region overlays (shaded backgrounds).
      public static Region Region(NinjaScriptBase owner, string tag, int startBarsAgo, double startY,
                                  int endBarsAgo, double endY, Brush outlineBrush, Brush areaBrush, int areaOpacity)
         => Place(new Region { Tag = tag },
                  owner, startY, endY, startBarsAgo, endBarsAgo, default(DateTime), default(DateTime));

      // Region overload bound to a series:
      // Draw.Region(this, tag, startBarsAgo, endBarsAgo, seriesAsTopBound, y2, areaBrush, outlineOpacity, areaOpacity)
      public static Region Region(NinjaScriptBase owner, string tag, int startBarsAgo, int endBarsAgo,
                                  NinjaTrader.NinjaScript.ISeries<double> series1,
                                  double y2, Brush areaBrush, int outlineOpacity, int areaOpacity)
         => Place(new Region { Tag = tag },
                  owner, double.NaN, double.NaN, startBarsAgo, endBarsAgo, default(DateTime), default(DateTime));

      public static Region Region(NinjaScriptBase owner, string tag, int startBarsAgo, int endBarsAgo,
                                  NinjaTrader.NinjaScript.ISeries<double> series1,
                                  NinjaTrader.NinjaScript.ISeries<double> series2,
                                  Brush outlineBrush, Brush areaBrush, int areaOpacity)
         => Place(new Region { Tag = tag },
                  owner, double.NaN, double.NaN, startBarsAgo, endBarsAgo, default(DateTime), default(DateTime));

      // Larger Text overload (font, alignment, padding, opacity, draw-on-pricepanel).
      public static Text Text(NinjaScriptBase owner, string tag, bool isAutoScale, string text,
                              int barsAgo, double y, int yPixelOffset,
                              Brush textBrush, NinjaTrader.Gui.Tools.SimpleFont font,
                              System.Windows.TextAlignment textAlignment,
                              Brush outlineBrush, Brush areaBrush, int areaOpacity)
         => Place(new Text { Tag = tag, DisplayText = text, TextBrush = textBrush },
                  owner, y, y, barsAgo, barsAgo, default(DateTime), default(DateTime));

      // Larger Rectangle overload (auto-scale, anchor times, fill colors).
      public static Rectangle Rectangle(NinjaScriptBase owner, string tag, bool isAutoScale,
                                        System.DateTime startTime, double startY,
                                        System.DateTime endTime,   double endY,
                                        Brush outlineBrush, Brush areaBrush, int areaOpacity, bool drawOnPricePanel)
         => Place(new Rectangle { Tag = tag }, owner, startY, endY, int.MinValue, int.MinValue, startTime, endTime);

      // Rectangle overload by bars-ago.
      public static Rectangle Rectangle(NinjaScriptBase owner, string tag, bool isAutoScale,
                                        int startBarsAgo, double startY,
                                        int endBarsAgo, double endY,
                                        Brush outlineBrush, Brush areaBrush, int areaOpacity, bool drawOnPricePanel)
         => Place(new Rectangle { Tag = tag },
                  owner, startY, endY, startBarsAgo, endBarsAgo, default(DateTime), default(DateTime));

      public static TriangleUp TriangleUp(NinjaScriptBase owner, string tag, bool isAutoScale,
                                          int barsAgo, double y, Brush brush)
         => Place(new TriangleUp { Tag = tag }, owner, y, y, barsAgo, barsAgo, default(DateTime), default(DateTime));
      public static TriangleUp TriangleUp(NinjaScriptBase owner, string tag, bool isAutoScale,
                                          int barsAgo, double y, Brush brush, bool drawOnPricePanel)
         => Place(new TriangleUp { Tag = tag }, owner, y, y, barsAgo, barsAgo, default(DateTime), default(DateTime));

      public static TriangleDown TriangleDown(NinjaScriptBase owner, string tag, bool isAutoScale,
                                              int barsAgo, double y, Brush brush)
         => Place(new TriangleDown { Tag = tag },
                  owner, y, y, barsAgo, barsAgo, default(DateTime), default(DateTime));
      public static TriangleDown TriangleDown(NinjaScriptBase owner, string tag, bool isAutoScale,
                                              int barsAgo, double y, Brush brush, bool drawOnPricePanel)
         => Place(new TriangleDown { Tag = tag },
                  owner, y, y, barsAgo, barsAgo, default(DateTime), default(DateTime));

      public static Diamond Diamond(NinjaScriptBase owner, string tag, bool isAutoScale,
                                    int barsAgo, double y, Brush brush)
         => Place(new Diamond { Tag = tag }, owner, y, y, barsAgo, barsAgo, default(DateTime), default(DateTime));
   }

   public class Region : DrawingTool { }
   public class TriangleUp   : DrawingTool { }
   public class TriangleDown : DrawingTool { }
   public class Diamond      : DrawingTool { }
}
