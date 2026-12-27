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
using System.Collections.Generic;
using System.Windows.Media;

namespace NinjaTrader.Gui
{
   public class Stroke
   {
      public System.Windows.Media.Brush Brush { get; set; }
      public DashStyleHelper DashStyle { get; set; }
      /// <summary>The platform's name of the dash style property.</summary>
      public DashStyleHelper DashStyleHelper { get => DashStyle; set => DashStyle = value; }
      // Width float and Opacity int, the constructors' width float and opacity int: the platform's types
      // (reflection on Stroke); render code passes Width where a float is expected (DrawLine's stroke width).
      public float Width { get; set; } = 1;
      public int Opacity { get; set; } = 100;
      public bool IsColorDisabled { get; set; }
      /// <summary>The platform's property (Boolean, declared on Stroke); nothing is drawn here.</summary>
      public bool IsOpacityVisible { get; set; }
      public Stroke() { }
      public Stroke(System.Windows.Media.Brush brush) { Brush = brush; }
      public Stroke(System.Windows.Media.Brush brush, float width) { Brush = brush; Width = width; }
      public Stroke(System.Windows.Media.Brush brush, DashStyleHelper dashStyle, float width) { Brush = brush; DashStyle = dashStyle; Width = width; }
      public Stroke(System.Windows.Media.Brush brush, DashStyleHelper dashStyle, float width, int opacity) { Brush = brush; DashStyle = dashStyle; Width = width; Opacity = opacity; }
      public Stroke(Stroke stroke)
      {
         if (stroke == null) return;
         Brush = stroke.Brush; DashStyle = stroke.DashStyle; Width = stroke.Width; Opacity = stroke.Opacity;
         IsColorDisabled = stroke.IsColorDisabled; IsOpacityVisible = stroke.IsOpacityVisible;
      }
      public SharpDX.Direct2D1.Brush BrushDX { get; set; }
      public SharpDX.Direct2D1.StrokeStyle StrokeStyle { get; set; }
      public void RenderTarget(SharpDX.Direct2D1.RenderTarget rt) { }
      public Stroke Clone() => new Stroke(Brush, DashStyle, Width, Opacity);
      // NT8 uses `myStroke.RenderTarget = rt;` as a property setter to refresh
      // GPU-side resources. Stub as a property to satisfy compile-time usage.
      public SharpDX.Direct2D1.RenderTarget RenderTargetProp { get; set; }

      // NT8 sources pass `Stroke` where the method expects `Brush` — provide
      // an implicit conversion that pulls the inner Brush. Lossy (drops
      // DashStyle/Width) but only matters for graphics which is no-op here.
      public static implicit operator System.Windows.Media.Brush(Stroke s) => s?.Brush;
   }

   public enum DashStyleHelper { Solid, Dash, Dot, DashDot, DashDotDot }

   public static class ColorBrushes
   {
      public static System.Windows.Media.Brush ConvertARGBToBrush(int argb)
         => System.Windows.Media.Brushes.Black;
      public static System.Windows.Media.Color ConvertHexToColor(string hex)
         => System.Windows.Media.Colors.Black;
      public static System.Windows.Media.Brush ToSolidColorBrush(this System.Windows.Media.Brush brush)
         => brush;
   }

   public static class BrushExtensions
   {
      /// <summary>NT8: whether the brush draws nothing (no brush, or a solid colour with alpha 0).</summary>
      public static bool IsTransparent(this System.Windows.Media.Brush brush)
         => brush == null || (brush is System.Windows.Media.SolidColorBrush s && s.Color.A == 0) || brush.Opacity == 0;
   }

   /// <summary>[PLATFORM-HELPERS] The platform's brush conversion for render code. Nothing renders here: the result
   /// only carries the colour (and opacity) of a solid WPF brush, so that render code runs without a chart.</summary>
   public static class DxExtensions
   {
      public static SharpDX.Direct2D1.Brush ToDxBrush(this System.Windows.Media.Brush brush,
                                                      SharpDX.Direct2D1.RenderTarget renderTarget)
         => ToDxBrush(brush, renderTarget, (float)(brush?.Opacity ?? 1.0));

      public static SharpDX.Direct2D1.Brush ToDxBrush(this System.Windows.Media.Brush brush,
                                                      SharpDX.Direct2D1.RenderTarget renderTarget, float opacity)
      {
         var dx = new SharpDX.Direct2D1.SolidColorBrush { Opacity = opacity };
         if (brush is System.Windows.Media.SolidColorBrush solid)
         {
            var c = solid.Color;
            dx.Color = new SharpDX.Color4(c.R / 255f, c.G / 255f, c.B / 255f, c.A / 255f);
         }
         return dx;
      }

      /// <summary>The platform's point conversion for Direct2D calls (nothing is drawn here).</summary>
      public static SharpDX.Vector2 ToVector2(this System.Windows.Point point)
         => new SharpDX.Vector2((float)point.X, (float)point.Y);
   }
}

namespace NinjaTrader.Gui.Chart
{
   public partial class ChartControl
   {
      public NinjaTrader.Gui.Chart.ChartProperties Properties { get; set; } = new ChartProperties();
      public System.Collections.ObjectModel.ObservableCollection<NinjaTrader.Gui.Chart.ChartBars> BarsArray { get; set; }
         = new System.Collections.ObjectModel.ObservableCollection<NinjaTrader.Gui.Chart.ChartBars>();
      public List<NinjaTrader.Gui.Chart.ChartBars> ChartBarsArray { get; } = new List<ChartBars>();

      public int GetXByBarIndex(NinjaTrader.Gui.Chart.ChartBars bars, int barIndex) => 0;
      public int GetXByTime(DateTime time) => 0;   // Int32 as on the platform
      public double GetSlotIndexByTime(DateTime time) => 0;
      public DateTime GetTimeByX(double x) => DateTime.MinValue;
      public int GetSlotIndexByX(double x) => 0;
      public int GetBarPaintWidth(NinjaTrader.Gui.Chart.ChartBars bars) => 1;
#if !NT7      // an int there, in its own layer
      public double BarWidth { get; set; } = 1;
#endif
      public List<NinjaTrader.Gui.Chart.ChartPanel> ChartPanels { get; } = new List<ChartPanel>();

      public DateTime FirstTimePainted { get; set; }
      public DateTime LastTimePainted  { get; set; }
      public int      LastSlotPainted  { get; set; }
      /// <summary>How the chart spaces its bars (nothing is drawn here; the stock ZigZag reads it in OnRender).</summary>
      public BarSpacingType BarSpacingType { get; set; } = BarSpacingType.EquidistantSingle;
   }

   /// <summary>The platform's bar spacing modes (names as in its assembly).</summary>
   public enum BarSpacingType { EquidistantFirstSeries, EquidistantMulti, EquidistantSingle, TimeBased }

   public partial class ChartScale
   {
      public double Width { get; set; }
      public double Height { get; set; }
      public double MinValue { get; set; }
      public double MaxValue { get; set; }
      /// <summary>The platform's panel index of the scale (Int32); no chart exists here.</summary>
      public int PanelIndex { get; set; }
      public double GetValueAt(double y) => 0;

      // GetYByValue already in Gui.cs; don't redeclare here.
   }

   public partial class ChartBars
   {
      public NinjaTrader.Data.Bars Bars { get; set; }
      public int FromIndex { get; set; }
      public int ToIndex   { get; set; }
      public int Count { get; set; }
      /// <summary>The platform's index of the panel the bars are drawn in (Int32); no chart exists here.</summary>
      public int Panel { get; set; }
      public DateTime GetTimeByBarIdx(int idx) => DateTime.MinValue;
      /// <summary>The platform's signature (chart control, bar index); no chart exists here.</summary>
      public DateTime GetTimeByBarIdx(ChartControl chartControl, int barIndex) => DateTime.MinValue;
      public int GetBarIdxByTime(DateTime time) => 0;
      public int GetBarIdxByTime(ChartControl chartControl, DateTime time) => 0;
   }

   public partial class ChartPanel
   {
      // the platform's panel bounds are whole pixels (Int32)
      public int X { get; set; }
      public int Y { get; set; }
      public int W { get; set; }
      public int H { get; set; }
      public int PanelIndex { get; set; }
      public double Width => W;
      public double Height => H;
      /// <summary>NT8: the lowest / highest value the panel shows; no chart is drawn here.</summary>
      public double MinValue { get; set; }
      public double MaxValue { get; set; }
   }

   public class ChartProperties
   {
      public System.Windows.Media.Brush ChartBackground { get; set; }
      public System.Windows.Media.Brush ChartText { get; set; }
      public NinjaTrader.Gui.Stroke AxisPen { get; set; } = new NinjaTrader.Gui.Stroke();
      public Tools.SimpleFont LabelFont { get; set; } = new Tools.SimpleFont("Arial", 12);
      /// <summary>The platform's bar distance in pixels (Single); no chart exists here.</summary>
      public float BarDistance { get; set; }
   }
}

namespace NinjaTrader.Core
{
   // Round out NT8 Core.Globals — already partly in Core.cs, additions here.
   public static partial class Globals
   {
      public static double ToCryptocurrencyVolume(long volume)
         => throw new NotSupportedException(
              "[SHIM] Globals.ToCryptocurrencyVolume is not implemented. "
            + "NT8's original exists only in binary form in NinjaTrader.Core.dll and "
            + "cannot be derived; a guessed body would silently compute wrong numbers. "
            + "It is called only for InstrumentType == CryptoCurrency "
            + "(@VolumeUpDown.cs:45/51) - for futures/CFDs that must never happen. "
            + $"Volume was {volume}.");

      public static System.Globalization.CultureInfo MarketDataCulture { get; set; } = System.Globalization.CultureInfo.InvariantCulture;
      public static int  AssemblyRegister_Get(string name) => 0;
      public static bool IsInOptimizer { get; set; }
      public static bool IsConvertedToDecimal { get; set; } = true;
      public static string DefaultDataDirectory { get; set; } = "";
      // NT8 graphics indicators use a shared DirectWriteFactory singleton
      // for TextFormat construction.
      public static SharpDX.DirectWrite.Factory DirectWriteFactory { get; } = new SharpDX.DirectWrite.Factory();
      public static SharpDX.Direct2D1.Factory  D2DFactory          { get; } = new SharpDX.Direct2D1.Factory();
   }
}

// ---- SharpDX completions ------------------------------------------------
namespace SharpDX.Direct2D1
{
   public partial class RenderTarget
   {
      public SharpDX.Vector2 Size { get; set; }
      public float DotsPerInch { get; set; } = 96f;
      public AntialiasMode AntialiasMode { get; set; }
      public void DrawLine(SharpDX.Vector2 from, SharpDX.Vector2 to, Brush brush, float strokeWidth) { }
      public void DrawLine(SharpDX.Vector2 from, SharpDX.Vector2 to, Brush brush, float strokeWidth, StrokeStyle ss) { }
      public void DrawRectangle(SharpDX.RectangleF r, Brush brush, float strokeWidth = 1, StrokeStyle style = null) { }
      public void FillRectangle(SharpDX.RectangleF r, Brush brush) { }
      public void DrawEllipse(object e, Brush brush, float strokeWidth = 1, StrokeStyle style = null) { }
      public void FillEllipse(object e, Brush brush) { }
      public void DrawText(string text, DirectWrite.TextFormat fmt, SharpDX.RectangleF rect, Brush brush) { }
      public void DrawTextLayout(SharpDX.Vector2 origin, DirectWrite.TextLayout layout, Brush brush) { }
      public void DrawTextLayout(SharpDX.Vector2 origin, DirectWrite.TextLayout layout, Brush brush, DrawTextOptions opts) { }

      // Geometry helpers for hatched fills and arcs.
      public void DrawRoundedRectangle(object rect, Brush brush, float w) { }
      public void FillRoundedRectangle(object rect, Brush brush) { }
      public void DrawArc(object arc, Brush brush, float w) { }
      public void FillGeometry(object geom, Brush brush) { }
      public void DrawGeometry(Geometry geometry, Brush brush, float strokeWidth) { }
      public void DrawGeometry(Geometry geometry, Brush brush, float strokeWidth, StrokeStyle strokeStyle) { }
   }

   // Path geometries as the stock ZigZag and IchimokuCloud build them in OnRender; nothing is drawn here.
   public class Geometry : System.IDisposable
   {
      public void Dispose() { }
   }

   public class PathGeometry : Geometry
   {
      public PathGeometry(Factory factory) { }
      public GeometrySink Open() => new GeometrySink();
   }

   public class GeometrySink : System.IDisposable
   {
      public void BeginFigure(SharpDX.Vector2 startPoint, FigureBegin figureBegin) { }
      public void AddLine(SharpDX.Vector2 point) { }
      public void AddLines(SharpDX.Vector2[] points) { }
      public void EndFigure(FigureEnd figureEnd) { }
      public void Close() { }
      public void Dispose() { }
   }

   public enum FigureBegin { Filled, Hollow }
   public enum FigureEnd { Open, Closed }

   public enum DrawTextOptions { None, Clip, NoSnap }

   public partial class SolidColorBrush
   {
      // Opacity inherited from Brush base.
      public SharpDX.Color4 Color { get; set; }
   }

   public partial class Brush
   {
      public float Opacity { get; set; } = 1f;
      public void Dispose() { }
   }

   public partial class StrokeStyle
   {
      public StrokeStyle() { }
      public StrokeStyle(SharpDX.Direct2D1.Factory f, StrokeStyleProperties props) { }
      public void Dispose() { }
   }

   public class Factory
   {
      public void Dispose() { }
   }

   public struct StrokeStyleProperties
   {
      public DashStyle DashStyle;
      public CapStyle DashCap;
      public CapStyle StartCap;
      public CapStyle EndCap;
   }
}

namespace SharpDX.DirectWrite
{
   public partial class TextFormat
   {
      public TextFormat(Factory f, string family, float size) { FontFamilyName = family; FontSize = size; }
      public TextAlignment TextAlignment { get; set; }
      public ParagraphAlignment ParagraphAlignment { get; set; }
      public void Dispose() { }
   }

   public class TextLayout : System.IDisposable
   {
      public TextLayout() { }
      public TextLayout(Factory f, string text, TextFormat fmt, float maxWidth, float maxHeight) { }
      public TextMetrics Metrics { get; set; }
      public void Dispose() { }
      public float MaxWidth  { get; set; }
      public float MaxHeight { get; set; }
   }

   public struct TextMetrics
   {
      public float Width;
      public float Height;
      public float WidthIncludingTrailingWhitespace;
   }
}
