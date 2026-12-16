// MIT License. Copyright (c) Quantrosoft Pte. Ltd.
//
// Permission is hereby granted, free of charge, to any person obtaining a copy
// of this software and associated documentation files (the "Software"), to deal
// in the Software without restriction, including without limitation the rights
// to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
// copies of the Software, and to permit persons to whom the Software is
// furnished to do so, subject to the following conditions:
//
// The above copyright notice and this permission notice shall be included in all
// copies or substantial portions of the Software.
//
// THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
// IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
// FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
// AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
// LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
// OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
// SOFTWARE.

namespace QuantroLean.Mql.Runtime
{
    /// <summary>
    /// MetaTrader's predefined Web colors (the <c>clr*</c> names). A MetaTrader color is a 24-bit BGR integer
    /// (0x00BBGGRR); <c>clrNONE</c> is 0xFFFFFFFF (-1). Imported with <c>using static</c> into generated EAs so the
    /// color names resolve unqualified. The chart drawing that consumes a color is NOT-WIRED, so only the value's
    /// identity matters to a backtest (an EA comparing two color names still gets distinct values).
    /// </summary>
    public static class MqlColors
    {
        public const int clrNONE = -1;
        public const int clrBlack = 0x000000;
        public const int clrWhite = 0xFFFFFF;
        public const int clrRed = 0x0000FF;
        public const int clrGreen = 0x008000;
        public const int clrLime = 0x00FF00;
        public const int clrBlue = 0xFF0000;
        public const int clrYellow = 0x00FFFF;
        public const int clrAqua = 0xFFFF00;
        public const int clrCyan = 0xFFFF00;
        public const int clrMagenta = 0xFF00FF;
        public const int clrFuchsia = 0xFF00FF;
        public const int clrGray = 0x808080;
        public const int clrSilver = 0xC0C0C0;
        public const int clrMaroon = 0x000080;
        public const int clrNavy = 0x800000;
        public const int clrOlive = 0x008080;
        public const int clrTeal = 0x808000;
        public const int clrPurple = 0x800080;
        public const int clrOrange = 0x00A5FF;
        public const int clrDarkOrange = 0x008CFF;
        public const int clrOrangeRed = 0x0045FF;
        public const int clrGold = 0x00D7FF;
        public const int clrPink = 0xCBC0FF;
        public const int clrHotPink = 0xB469FF;
        public const int clrDeepPink = 0x9314FF;
        public const int clrCrimson = 0x3C14DC;
        public const int clrTomato = 0x4763FF;
        public const int clrSalmon = 0x7280FA;
        public const int clrCoral = 0x507FFF;
        public const int clrDarkRed = 0x00008B;
        public const int clrFireBrick = 0x2222B2;
        public const int clrIndianRed = 0x5C5CCD;
        public const int clrLightCoral = 0x8080F0;
        public const int clrLightCyan = 0xFFFFE0;
        public const int clrDarkGreen = 0x006400;
        public const int clrForestGreen = 0x228B22;
        public const int clrSeaGreen = 0x578B2E;
        public const int clrMediumSeaGreen = 0x71B33C;
        public const int clrLimeGreen = 0x32CD32;
        public const int clrLawnGreen = 0x00FC7C;
        public const int clrChartreuse = 0x00FF7F;
        public const int clrGreenYellow = 0x2FFFAD;
        public const int clrSpringGreen = 0x7FFF00;
        public const int clrMediumSpringGreen = 0x9AFA00;
        public const int clrPaleGreen = 0x98FB98;
        public const int clrLightGreen = 0x90EE90;
        public const int clrDarkOliveGreen = 0x2F6B55;
        public const int clrOliveDrab = 0x238E6B;
        public const int clrYellowGreen = 0x32CD9A;
        public const int clrDarkSeaGreen = 0x8FBC8F;
        public const int clrDarkBlue = 0x8B0000;
        public const int clrMediumBlue = 0xCD0000;
        public const int clrRoyalBlue = 0xE16941;
        public const int clrSteelBlue = 0xB48246;
        public const int clrDodgerBlue = 0xFF901E;
        public const int clrDeepSkyBlue = 0xFFBF00;
        public const int clrSkyBlue = 0xEBCE87;
        public const int clrLightSkyBlue = 0xFACE87;
        public const int clrCornflowerBlue = 0xED9564;
        public const int clrCadetBlue = 0xA09E5F;
        public const int clrPowderBlue = 0xE6E0B0;
        public const int clrLightBlue = 0xE6D8AD;
        public const int clrLightSteelBlue = 0xDEC4B0;
        public const int clrSlateBlue = 0xCD5A6A;
        public const int clrDarkSlateBlue = 0x8B3D48;
        public const int clrMidnightBlue = 0x701919;
        public const int clrMediumSlateBlue = 0xEE687B;
        public const int clrIndigo = 0x82004B;
        public const int clrDarkViolet = 0xD30094;
        public const int clrBlueViolet = 0xE22B8A;
        public const int clrMediumPurple = 0xDB7093;
        public const int clrDarkMagenta = 0x8B008B;
        public const int clrViolet = 0xEE82EE;
        public const int clrPlum = 0xDDA0DD;
        public const int clrOrchid = 0xD670DA;
        public const int clrMediumOrchid = 0xD355BA;
        public const int clrDarkOrchid = 0xCC3299;
        public const int clrThistle = 0xD8BFD8;
        public const int clrLavender = 0xFAE6E6;
        public const int clrKhaki = 0x8CE6F0;
        public const int clrDarkKhaki = 0x6BB7BD;
        public const int clrGoldenrod = 0x20A5DA;
        public const int clrDarkGoldenrod = 0x0B86B8;
        public const int clrGoldenRod = 0x20A5DA;
        public const int clrWheat = 0xB3DEF5;
        public const int clrTan = 0x8CB4D2;
        public const int clrSandyBrown = 0x60A4F4;
        public const int clrPeru = 0x3F85CD;
        public const int clrChocolate = 0x1E69D2;
        public const int clrSaddleBrown = 0x13458B;
        public const int clrSienna = 0x2D52A0;
        public const int clrBrown = 0x2A2AA5;
        public const int clrDarkGray = 0xA9A9A9;
        public const int clrDarkSlateGray = 0x4F4F2F;
        public const int clrSlateGray = 0x908070;
        public const int clrLightSlateGray = 0x998877;
        public const int clrLightGray = 0xD3D3D3;
        public const int clrGainsboro = 0xDCDCDC;
        public const int clrWhiteSmoke = 0xF5F5F5;
        public const int clrDimGray = 0x696969;
        public const int clrBeige = 0xDCF5F5;
        public const int clrIvory = 0xF0FFFF;
        public const int clrLightYellow = 0xE0FFFF;
        public const int clrLemonChiffon = 0xCDFAFF;
        public const int clrLightGoldenrod = 0xD2FAFA;
        public const int clrCornsilk = 0xDCF8FF;
        public const int clrMoccasin = 0xB5E4FF;
        public const int clrNavajoWhite = 0xADDEFF;
        public const int clrBisque = 0xC4E4FF;
        public const int clrPeachPuff = 0xB9DAFF;
        public const int clrLinen = 0xE6F0FA;
        public const int clrSeashell = 0xEEF5FF;
        public const int clrSnow = 0xFAFAFF;
        public const int clrAntiqueWhite = 0xD7EBFA;
        public const int clrPapayaWhip = 0xD5EFFF;
        public const int clrBlanchedAlmond = 0xCDEBFF;
        public const int clrAzure = 0xFFFFF0;
        public const int clrMintCream = 0xFAFFF5;
        public const int clrHoneydew = 0xF0FFF0;
        public const int clrAliceBlue = 0xFFF8F0;
        public const int clrLavenderBlush = 0xF5F0FF;
        public const int clrMistyRose = 0xE1E4FF;
        public const int clrTurquoise = 0xD0E040;
        public const int clrMediumTurquoise = 0xCCD148;
        public const int clrDarkTurquoise = 0xD1CE00;
        public const int clrLightSeaGreen = 0xAAB220;
        public const int clrAquamarine = 0xD4FF7F;
        public const int clrMediumAquamarine = 0xAACD66;
        public const int clrPaleTurquoise = 0xEEEEAF;
        public const int clrPaleVioletRed = 0x9370DB;

        // MQL4 names the same Web colors without the clr prefix (Red, Blue, ...); kept as aliases.
        public const int Black = clrBlack;
        public const int White = clrWhite;
        public const int Red = clrRed;
        public const int Green = clrGreen;
        public const int Lime = clrLime;
        public const int Blue = clrBlue;
        public const int Yellow = clrYellow;
        public const int Aqua = clrAqua;
        public const int Cyan = clrCyan;
        public const int Magenta = clrMagenta;
        public const int Fuchsia = clrFuchsia;
        public const int Gray = clrGray;
        public const int Silver = clrSilver;
        public const int Maroon = clrMaroon;
        public const int Navy = clrNavy;
        public const int Olive = clrOlive;
        public const int Teal = clrTeal;
        public const int Purple = clrPurple;
        public const int Orange = clrOrange;
        public const int DarkOrange = clrDarkOrange;
        public const int OrangeRed = clrOrangeRed;
        public const int Gold = clrGold;
        public const int Pink = clrPink;
        public const int HotPink = clrHotPink;
        public const int DeepPink = clrDeepPink;
        public const int Crimson = clrCrimson;
        public const int Tomato = clrTomato;
        public const int Salmon = clrSalmon;
        public const int Coral = clrCoral;
        public const int DarkRed = clrDarkRed;
        public const int FireBrick = clrFireBrick;
        public const int IndianRed = clrIndianRed;
        public const int DarkGreen = clrDarkGreen;
        public const int ForestGreen = clrForestGreen;
        public const int SeaGreen = clrSeaGreen;
        public const int LimeGreen = clrLimeGreen;
        public const int LawnGreen = clrLawnGreen;
        public const int Chartreuse = clrChartreuse;
        public const int GreenYellow = clrGreenYellow;
        public const int SpringGreen = clrSpringGreen;
        public const int PaleGreen = clrPaleGreen;
        public const int LightGreen = clrLightGreen;
        public const int YellowGreen = clrYellowGreen;
        public const int DarkBlue = clrDarkBlue;
        public const int MediumBlue = clrMediumBlue;
        public const int RoyalBlue = clrRoyalBlue;
        public const int SteelBlue = clrSteelBlue;
        public const int DodgerBlue = clrDodgerBlue;
        public const int DeepSkyBlue = clrDeepSkyBlue;
        public const int SkyBlue = clrSkyBlue;
        public const int LightSkyBlue = clrLightSkyBlue;
        public const int CornflowerBlue = clrCornflowerBlue;
        public const int CadetBlue = clrCadetBlue;
        public const int LightBlue = clrLightBlue;
        public const int SlateBlue = clrSlateBlue;
        public const int MidnightBlue = clrMidnightBlue;
        public const int Indigo = clrIndigo;
        public const int DarkViolet = clrDarkViolet;
        public const int BlueViolet = clrBlueViolet;
        public const int MediumPurple = clrMediumPurple;
        public const int DarkMagenta = clrDarkMagenta;
        public const int Violet = clrViolet;
        public const int Plum = clrPlum;
        public const int Orchid = clrOrchid;
        public const int Thistle = clrThistle;
        public const int Lavender = clrLavender;
        public const int Khaki = clrKhaki;
        public const int DarkKhaki = clrDarkKhaki;
        public const int Goldenrod = clrGoldenrod;
        public const int DarkGoldenrod = clrDarkGoldenrod;
        public const int Wheat = clrWheat;
        public const int Tan = clrTan;
        public const int SandyBrown = clrSandyBrown;
        public const int Peru = clrPeru;
        public const int Chocolate = clrChocolate;
        public const int SaddleBrown = clrSaddleBrown;
        public const int Sienna = clrSienna;
        public const int Brown = clrBrown;
        public const int DarkGray = clrDarkGray;
        public const int SlateGray = clrSlateGray;
        public const int LightGray = clrLightGray;
        public const int Gainsboro = clrGainsboro;
        public const int WhiteSmoke = clrWhiteSmoke;
        public const int DimGray = clrDimGray;
        public const int Beige = clrBeige;
        public const int Ivory = clrIvory;
        public const int LightYellow = clrLightYellow;
        public const int Azure = clrAzure;
        public const int Honeydew = clrHoneydew;
        public const int AliceBlue = clrAliceBlue;
        public const int MistyRose = clrMistyRose;
        public const int Turquoise = clrTurquoise;
        public const int MediumTurquoise = clrMediumTurquoise;
        public const int DarkTurquoise = clrDarkTurquoise;
        public const int Aquamarine = clrAquamarine;
        public const int PaleTurquoise = clrPaleTurquoise;
        public const int PaleVioletRed = clrPaleVioletRed;

        // Remaining bare Web-colour aliases (MQL4 names without the clr prefix).
        public const int AntiqueWhite = clrAntiqueWhite;
        public const int Bisque = clrBisque;
        public const int BlanchedAlmond = clrBlanchedAlmond;
        public const int Cornsilk = clrCornsilk;
        public const int DarkOliveGreen = clrDarkOliveGreen;
        public const int DarkOrchid = clrDarkOrchid;
        public const int DarkSeaGreen = clrDarkSeaGreen;
        public const int DarkSlateBlue = clrDarkSlateBlue;
        public const int DarkSlateGray = clrDarkSlateGray;
        public const int GoldenRod = clrGoldenRod;
        public const int LavenderBlush = clrLavenderBlush;
        public const int LemonChiffon = clrLemonChiffon;
        public const int LightCoral = clrLightCoral;
        public const int LightCyan = clrLightCyan;
        public const int LightGoldenrod = clrLightGoldenrod;
        public const int LightSeaGreen = clrLightSeaGreen;
        public const int LightSlateGray = clrLightSlateGray;
        public const int LightSteelBlue = clrLightSteelBlue;
        public const int Linen = clrLinen;
        public const int MediumAquamarine = clrMediumAquamarine;
        public const int MediumOrchid = clrMediumOrchid;
        public const int MediumSeaGreen = clrMediumSeaGreen;
        public const int MediumSlateBlue = clrMediumSlateBlue;
        public const int MediumSpringGreen = clrMediumSpringGreen;
        public const int MintCream = clrMintCream;
        public const int Moccasin = clrMoccasin;
        public const int NavajoWhite = clrNavajoWhite;
        public const int OliveDrab = clrOliveDrab;
        public const int PapayaWhip = clrPapayaWhip;
        public const int PeachPuff = clrPeachPuff;
        public const int PowderBlue = clrPowderBlue;
        public const int Seashell = clrSeashell;
        public const int Snow = clrSnow;
    }
}
