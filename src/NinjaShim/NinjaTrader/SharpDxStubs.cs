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

namespace SharpDX
{
   public struct Color4
   {
      public float R, G, B, A;
      public Color4(float r, float g, float b, float a) { R = r; G = g; B = b; A = a; }
      public Color4(float rgba) { R = G = B = A = rgba; }
   }

   public struct Color
   {
      public byte R, G, B, A;
      public Color(byte r, byte g, byte b, byte a) { R = r; G = g; B = b; A = a; }
      public Color(int r, int g, int b, int a) { R = (byte)r; G = (byte)g; B = (byte)b; A = (byte)a; }
      // the library's named colors, values read from its own assembly (Transparent and Zero are 0, 0, 0, 0)
      public static readonly Color AliceBlue = new Color(240, 248, 255, 255);
      public static readonly Color AntiqueWhite = new Color(250, 235, 215, 255);
      public static readonly Color Aqua = new Color(0, 255, 255, 255);
      public static readonly Color Aquamarine = new Color(127, 255, 212, 255);
      public static readonly Color Azure = new Color(240, 255, 255, 255);
      public static readonly Color Beige = new Color(245, 245, 220, 255);
      public static readonly Color Bisque = new Color(255, 228, 196, 255);
      public static readonly Color Black = new Color(0, 0, 0, 255);
      public static readonly Color BlanchedAlmond = new Color(255, 235, 205, 255);
      public static readonly Color Blue = new Color(0, 0, 255, 255);
      public static readonly Color BlueViolet = new Color(138, 43, 226, 255);
      public static readonly Color Brown = new Color(165, 42, 42, 255);
      public static readonly Color BurlyWood = new Color(222, 184, 135, 255);
      public static readonly Color CadetBlue = new Color(95, 158, 160, 255);
      public static readonly Color Chartreuse = new Color(127, 255, 0, 255);
      public static readonly Color Chocolate = new Color(210, 105, 30, 255);
      public static readonly Color Coral = new Color(255, 127, 80, 255);
      public static readonly Color CornflowerBlue = new Color(100, 149, 237, 255);
      public static readonly Color Cornsilk = new Color(255, 248, 220, 255);
      public static readonly Color Crimson = new Color(220, 20, 60, 255);
      public static readonly Color Cyan = new Color(0, 255, 255, 255);
      public static readonly Color DarkBlue = new Color(0, 0, 139, 255);
      public static readonly Color DarkCyan = new Color(0, 139, 139, 255);
      public static readonly Color DarkGoldenrod = new Color(184, 134, 11, 255);
      public static readonly Color DarkGray = new Color(169, 169, 169, 255);
      public static readonly Color DarkGreen = new Color(0, 100, 0, 255);
      public static readonly Color DarkKhaki = new Color(189, 183, 107, 255);
      public static readonly Color DarkMagenta = new Color(139, 0, 139, 255);
      public static readonly Color DarkOliveGreen = new Color(85, 107, 47, 255);
      public static readonly Color DarkOrange = new Color(255, 140, 0, 255);
      public static readonly Color DarkOrchid = new Color(153, 50, 204, 255);
      public static readonly Color DarkRed = new Color(139, 0, 0, 255);
      public static readonly Color DarkSalmon = new Color(233, 150, 122, 255);
      public static readonly Color DarkSeaGreen = new Color(143, 188, 139, 255);
      public static readonly Color DarkSlateBlue = new Color(72, 61, 139, 255);
      public static readonly Color DarkSlateGray = new Color(47, 79, 79, 255);
      public static readonly Color DarkTurquoise = new Color(0, 206, 209, 255);
      public static readonly Color DarkViolet = new Color(148, 0, 211, 255);
      public static readonly Color DeepPink = new Color(255, 20, 147, 255);
      public static readonly Color DeepSkyBlue = new Color(0, 191, 255, 255);
      public static readonly Color DimGray = new Color(105, 105, 105, 255);
      public static readonly Color DodgerBlue = new Color(30, 144, 255, 255);
      public static readonly Color Firebrick = new Color(178, 34, 34, 255);
      public static readonly Color FloralWhite = new Color(255, 250, 240, 255);
      public static readonly Color ForestGreen = new Color(34, 139, 34, 255);
      public static readonly Color Fuchsia = new Color(255, 0, 255, 255);
      public static readonly Color Gainsboro = new Color(220, 220, 220, 255);
      public static readonly Color GhostWhite = new Color(248, 248, 255, 255);
      public static readonly Color Gold = new Color(255, 215, 0, 255);
      public static readonly Color Goldenrod = new Color(218, 165, 32, 255);
      public static readonly Color Gray = new Color(128, 128, 128, 255);
      public static readonly Color Green = new Color(0, 128, 0, 255);
      public static readonly Color GreenYellow = new Color(173, 255, 47, 255);
      public static readonly Color Honeydew = new Color(240, 255, 240, 255);
      public static readonly Color HotPink = new Color(255, 105, 180, 255);
      public static readonly Color IndianRed = new Color(205, 92, 92, 255);
      public static readonly Color Indigo = new Color(75, 0, 130, 255);
      public static readonly Color Ivory = new Color(255, 255, 240, 255);
      public static readonly Color Khaki = new Color(240, 230, 140, 255);
      public static readonly Color Lavender = new Color(230, 230, 250, 255);
      public static readonly Color LavenderBlush = new Color(255, 240, 245, 255);
      public static readonly Color LawnGreen = new Color(124, 252, 0, 255);
      public static readonly Color LemonChiffon = new Color(255, 250, 205, 255);
      public static readonly Color LightBlue = new Color(173, 216, 230, 255);
      public static readonly Color LightCoral = new Color(240, 128, 128, 255);
      public static readonly Color LightCyan = new Color(224, 255, 255, 255);
      public static readonly Color LightGoldenrodYellow = new Color(250, 250, 210, 255);
      public static readonly Color LightGray = new Color(211, 211, 211, 255);
      public static readonly Color LightGreen = new Color(144, 238, 144, 255);
      public static readonly Color LightPink = new Color(255, 182, 193, 255);
      public static readonly Color LightSalmon = new Color(255, 160, 122, 255);
      public static readonly Color LightSeaGreen = new Color(32, 178, 170, 255);
      public static readonly Color LightSkyBlue = new Color(135, 206, 250, 255);
      public static readonly Color LightSlateGray = new Color(119, 136, 153, 255);
      public static readonly Color LightSteelBlue = new Color(176, 196, 222, 255);
      public static readonly Color LightYellow = new Color(255, 255, 224, 255);
      public static readonly Color Lime = new Color(0, 255, 0, 255);
      public static readonly Color LimeGreen = new Color(50, 205, 50, 255);
      public static readonly Color Linen = new Color(250, 240, 230, 255);
      public static readonly Color Magenta = new Color(255, 0, 255, 255);
      public static readonly Color Maroon = new Color(128, 0, 0, 255);
      public static readonly Color MediumAquamarine = new Color(102, 205, 170, 255);
      public static readonly Color MediumBlue = new Color(0, 0, 205, 255);
      public static readonly Color MediumOrchid = new Color(186, 85, 211, 255);
      public static readonly Color MediumPurple = new Color(147, 112, 219, 255);
      public static readonly Color MediumSeaGreen = new Color(60, 179, 113, 255);
      public static readonly Color MediumSlateBlue = new Color(123, 104, 238, 255);
      public static readonly Color MediumSpringGreen = new Color(0, 250, 154, 255);
      public static readonly Color MediumTurquoise = new Color(72, 209, 204, 255);
      public static readonly Color MediumVioletRed = new Color(199, 21, 133, 255);
      public static readonly Color MidnightBlue = new Color(25, 25, 112, 255);
      public static readonly Color MintCream = new Color(245, 255, 250, 255);
      public static readonly Color MistyRose = new Color(255, 228, 225, 255);
      public static readonly Color Moccasin = new Color(255, 228, 181, 255);
      public static readonly Color NavajoWhite = new Color(255, 222, 173, 255);
      public static readonly Color Navy = new Color(0, 0, 128, 255);
      public static readonly Color OldLace = new Color(253, 245, 230, 255);
      public static readonly Color Olive = new Color(128, 128, 0, 255);
      public static readonly Color OliveDrab = new Color(107, 142, 35, 255);
      public static readonly Color Orange = new Color(255, 165, 0, 255);
      public static readonly Color OrangeRed = new Color(255, 69, 0, 255);
      public static readonly Color Orchid = new Color(218, 112, 214, 255);
      public static readonly Color PaleGoldenrod = new Color(238, 232, 170, 255);
      public static readonly Color PaleGreen = new Color(152, 251, 152, 255);
      public static readonly Color PaleTurquoise = new Color(175, 238, 238, 255);
      public static readonly Color PaleVioletRed = new Color(219, 112, 147, 255);
      public static readonly Color PapayaWhip = new Color(255, 239, 213, 255);
      public static readonly Color PeachPuff = new Color(255, 218, 185, 255);
      public static readonly Color Peru = new Color(205, 133, 63, 255);
      public static readonly Color Pink = new Color(255, 192, 203, 255);
      public static readonly Color Plum = new Color(221, 160, 221, 255);
      public static readonly Color PowderBlue = new Color(176, 224, 230, 255);
      public static readonly Color Purple = new Color(128, 0, 128, 255);
      public static readonly Color Red = new Color(255, 0, 0, 255);
      public static readonly Color RosyBrown = new Color(188, 143, 143, 255);
      public static readonly Color RoyalBlue = new Color(65, 105, 225, 255);
      public static readonly Color SaddleBrown = new Color(139, 69, 19, 255);
      public static readonly Color Salmon = new Color(250, 128, 114, 255);
      public static readonly Color SandyBrown = new Color(244, 164, 96, 255);
      public static readonly Color SeaGreen = new Color(46, 139, 87, 255);
      public static readonly Color SeaShell = new Color(255, 245, 238, 255);
      public static readonly Color Sienna = new Color(160, 82, 45, 255);
      public static readonly Color Silver = new Color(192, 192, 192, 255);
      public static readonly Color SkyBlue = new Color(135, 206, 235, 255);
      public static readonly Color SlateBlue = new Color(106, 90, 205, 255);
      public static readonly Color SlateGray = new Color(112, 128, 144, 255);
      public static readonly Color Snow = new Color(255, 250, 250, 255);
      public static readonly Color SpringGreen = new Color(0, 255, 127, 255);
      public static readonly Color SteelBlue = new Color(70, 130, 180, 255);
      public static readonly Color Tan = new Color(210, 180, 140, 255);
      public static readonly Color Teal = new Color(0, 128, 128, 255);
      public static readonly Color Thistle = new Color(216, 191, 216, 255);
      public static readonly Color Tomato = new Color(255, 99, 71, 255);
      public static readonly Color Transparent = new Color(0, 0, 0, 0);
      public static readonly Color Turquoise = new Color(64, 224, 208, 255);
      public static readonly Color Violet = new Color(238, 130, 238, 255);
      public static readonly Color Wheat = new Color(245, 222, 179, 255);
      public static readonly Color White = new Color(255, 255, 255, 255);
      public static readonly Color WhiteSmoke = new Color(245, 245, 245, 255);
      public static readonly Color Yellow = new Color(255, 255, 0, 255);
      public static readonly Color YellowGreen = new Color(154, 205, 50, 255);
      public static readonly Color Zero = new Color(0, 0, 0, 0);
      public static implicit operator Color4(Color c)
         => new Color4(c.R / 255f, c.G / 255f, c.B / 255f, c.A / 255f);
   }

   public struct Vector2
   {
      public float X, Y;
      public Vector2(float x, float y) { X = x; Y = y; }
   }

   public struct RectangleF
   {
      public float X, Y, Width, Height;
      public RectangleF(float x, float y, float width, float height)
      { X = x; Y = y; Width = width; Height = height; }
      // the edges of SharpDX's RectangleF (properties in its metadata): left/top = the position, right/bottom = the
      // position plus the size
      public float Left => X;
      public float Top => Y;
      public float Right => X + Width;
      public float Bottom => Y + Height;
      public Vector2 TopLeft => new Vector2(X, Y);
      public Vector2 TopRight => new Vector2(X + Width, Y);
      public Vector2 BottomLeft => new Vector2(X, Y + Height);
      public Vector2 BottomRight => new Vector2(X + Width, Y + Height);
      public Vector2 Center => new Vector2(X + Width / 2, Y + Height / 2);
   }
}

namespace SharpDX.Direct2D1
{
   public partial class RenderTarget { }
   public partial class SolidColorBrush : Brush
   {
      public SolidColorBrush() { }
      public SolidColorBrush(RenderTarget rt, SharpDX.Color4 color) { }
   }
   public partial class Brush { }
   public partial class StrokeStyle { }
   public enum AntialiasMode { Aliased, PerPrimitive }
   public enum CapStyle { Flat, Square, Round, Triangle }
   public enum DashStyle { Solid, Dash, Dot, DashDot, DashDotDot, Custom }
}

namespace SharpDX.DirectWrite
{
   public partial class TextFormat
   {
      public TextFormat() { }
      // the library's constructors with weight, style and stretch; nothing renders here, the values are kept
      public TextFormat(Factory f, string family, FontWeight weight, FontStyle style, float size)
         : this(f, family, weight, style, FontStretch.Normal, size) { }
      public TextFormat(Factory f, string family, FontWeight weight, FontStyle style, FontStretch stretch, float size)
      {
         FontFamilyName = family; FontWeight = weight; FontStyle = style; FontStretch = stretch; FontSize = size;
      }
      public string FontFamilyName { get; private set; }
      public FontWeight FontWeight { get; private set; } = FontWeight.Normal;
      public FontStyle FontStyle { get; private set; }
      public FontStretch FontStretch { get; private set; } = FontStretch.Normal;
      public float FontSize { get; private set; }
      public WordWrapping WordWrapping { get; set; }
   }
   public partial class Factory { }
   public enum WordWrapping { Wrap, NoWrap, EmergencyBreak, WholeWord, Character }
   // DirectWrite's font weights (DWRITE_FONT_WEIGHT), synonyms included
   public enum FontWeight
   {
      Thin = 100, ExtraLight = 200, UltraLight = 200, Light = 300, SemiLight = 350, Normal = 400, Regular = 400,
      Medium = 500, DemiBold = 600, SemiBold = 600, Bold = 700, ExtraBold = 800, UltraBold = 800, Black = 900,
      Heavy = 900, ExtraBlack = 950, UltraBlack = 950,
   }
   public enum FontStyle { Normal, Oblique, Italic }
   public enum FontStretch { Undefined, UltraCondensed, ExtraCondensed, Condensed, SemiCondensed, Normal, SemiExpanded, Expanded, ExtraExpanded, UltraExpanded }
   public enum ParagraphAlignment { Near, Far, Center }
   public enum TextAlignment { Leading, Trailing, Center, Justified }
}

namespace NinjaTrader.Core.FloatingPoint
{
   /// <summary>The platform's class, spelled as the platform spells it: decompiled code calls it by its name.</summary>
   public static class MathExtentions
   {
      public const double Epsilon = 1e-9;
      public static int ApproxCompare(this double a, double b)
      {
         if (a - b > Epsilon) return 1;
         if (b - a > Epsilon) return -1;
         return 0;
      }
      public static int ApproxCompare(this float a, float b) => ApproxCompare((double)a, (double)b);
   }
}
