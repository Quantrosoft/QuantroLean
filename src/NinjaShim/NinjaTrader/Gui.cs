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

// Shim — NinjaTrader.Gui* namespaces (chart, tools, drawing).
// All no-ops in Lean (GUI-less backtest). Stubs exist so that NT8 source code
// referencing them compiles without modification.

using System;
using System.Windows.Media;

namespace NinjaTrader.Gui
{
   public static class BrushHelpers
   {
      public static Brush GetSolidBrush(Color color) => null;
   }

   [AttributeUsage(AttributeTargets.All, AllowMultiple = false)]
   public class PropertyEditorAttribute : Attribute
   {
      public string EditorTypeName { get; }
      public PropertyEditorAttribute(string editorTypeName) { EditorTypeName = editorTypeName; }
      public PropertyEditorAttribute(string editorTypeName, string param) { EditorTypeName = editorTypeName; }
   }
}

namespace NinjaTrader.Gui.Tools
{
   /// <summary>The platform's font of drawings and texts, with its member types (reflection on its metadata): Family a
   /// FontFamily, Size a double. Measured on the platform's own type: new SimpleFont("Arial", 12) has Family Arial,
   /// Size 12, TextFormatHeight 12 and an empty FamilySerialize. Nothing renders it here.</summary>
   public class SimpleFont : System.ICloneable
   {
      public System.Windows.Media.FontFamily Family { get; set; } = new System.Windows.Media.FontFamily("Arial");
      public string FamilySerialize { get; set; }
      public double Size { get; set; } = 10;
      public bool Bold { get; set; }
      public bool Italic { get; set; }
      public System.Windows.Media.Typeface Typeface => new System.Windows.Media.Typeface(Family,
         Italic ? System.Windows.FontStyles.Italic : System.Windows.FontStyles.Normal,
         Bold ? System.Windows.FontWeights.Bold : System.Windows.FontWeights.Normal, System.Windows.FontStretches.Normal);
      public float TextFormatHeight => (float)Size;
      public SimpleFont() { }
      public SimpleFont(string familyName, int size) : this(familyName, (double)size) { }
      public SimpleFont(string familyName, double size) { Family = new System.Windows.Media.FontFamily(familyName); Size = size; }
      public SimpleFont(System.Windows.DependencyObject parent) { }
      public object Clone() => MemberwiseClone();
      public void CopyTo(SimpleFont simpleFont)
      {
         if (simpleFont == null) return;
         simpleFont.Family = Family; simpleFont.Size = Size; simpleFont.Bold = Bold; simpleFont.Italic = Italic;
      }
      public void ApplyTo(System.Windows.DependencyObject target) { }

      /// <summary>Measured on the platform's type: ("Arial", 12) bold gives family Arial, size 12, weight Bold, style Normal,
      /// stretch Normal, word wrapping Wrap, alignment Leading / Near; italic gives weight Regular (400) and style
      /// Italic.</summary>
      public SharpDX.DirectWrite.TextFormat ToDirectWriteTextFormat()
         => new SharpDX.DirectWrite.TextFormat(null, Family?.Source,
               Bold ? SharpDX.DirectWrite.FontWeight.Bold : SharpDX.DirectWrite.FontWeight.Normal,
               Italic ? SharpDX.DirectWrite.FontStyle.Italic : SharpDX.DirectWrite.FontStyle.Normal, (float)Size);
   }

   /// <summary>The platform's collection helper. Measured: null and an empty list give true, a list with one element
   /// false.</summary>
   public static class Extensions
   {
      public static bool IsNullOrEmpty(this System.Collections.IEnumerable collection)
      {
         if (collection == null) return true;
         var e = collection.GetEnumerator();
         try { return !e.MoveNext(); }
         finally { (e as System.IDisposable)?.Dispose(); }
      }
   }

   public class AccountSelector : System.Windows.Controls.ComboBox
   {
      public NinjaTrader.Cbi.Account SelectedAccount { get; set; }
      public string DesiredAccount { get; set; }
   }
}

namespace NinjaTrader.Gui.Chart
{
   public class Chart : System.Windows.Window
   {
      public object FindFirst(string name) => null;
      public System.Windows.Controls.TabControl MainTabControl => null;
      public ChartTrader ChartTrader => null;
   }

   public class ChartTab
   {
      public ChartControl ChartControl => null;
   }

   public class ChartTrader
   {
      public object Content => null;
   }

   public partial class ChartControl
   {
      public double CanvasLeft { get; set; }
      public double CanvasRight { get; set; }
      public double CanvasWidth => CanvasRight - CanvasLeft;
   }

   public partial class ChartScale
   {
      public int GetYByValue(double value) => 0;
      public double GetValueByY(double y) => 0;
   }

   public partial class ChartBars { }
   public partial class ChartPanel { }
}

namespace NinjaTrader.Gui.NinjaScript
{
   public class NinjaScriptVisualType { }
}

namespace NinjaTrader.Gui.SuperDom
{
   public class SuperDomBase { }
   public enum SuperDomNoteRelativePosition { Below, Above, Left, Right }
}
