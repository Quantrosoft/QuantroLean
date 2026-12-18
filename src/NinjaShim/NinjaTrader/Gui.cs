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
      /// <summary>The file filter of a file path editor (named argument, e.g. "WAV Files (*.wav)|*.wav").</summary>
      public string Filter { get; set; }
      public PropertyEditorAttribute(string editorTypeName) { EditorTypeName = editorTypeName; }
      public PropertyEditorAttribute(string editorTypeName, string param) { EditorTypeName = editorTypeName; }
   }

   /// <summary>[PROPERTY-DESCRIPTOR-EXTENDED] The platform's wrapper a script returns from its type converter to hide
   /// or rename a property in the property grid (the stock pivot indicators hide their user-defined values this way).
   /// No property grid is shown here: the wrapper reads and writes through the wrapped descriptor, on the object the
   /// delegate maps the component to.</summary>
   public class PropertyDescriptorExtended : System.ComponentModel.PropertyDescriptor
   {
      private readonly System.ComponentModel.PropertyDescriptor _inner;
      private readonly Func<object, object> _objectDelegate;
      private readonly string _displayName;

      public PropertyDescriptorExtended(System.ComponentModel.PropertyDescriptor propertyDescriptor,
                                        Func<object, object> objectDelegate, string displayName)
         : this(propertyDescriptor, objectDelegate, propertyDescriptor?.Name, displayName, null) { }

      public PropertyDescriptorExtended(System.ComponentModel.PropertyDescriptor propertyDescriptor,
                                        Func<object, object> objectDelegate, string displayName, Attribute[] attributes)
         : this(propertyDescriptor, objectDelegate, propertyDescriptor?.Name, displayName, attributes) { }

      public PropertyDescriptorExtended(System.ComponentModel.PropertyDescriptor propertyDescriptor,
                                        Func<object, object> objectDelegate, string name, string displayName,
                                        Attribute[] attributes)
         : base(name ?? propertyDescriptor?.Name ?? "", attributes ?? Array.Empty<Attribute>())
      {
         _inner = propertyDescriptor;
         _objectDelegate = objectDelegate;
         _displayName = displayName;
      }

      private object Target(object component) => _objectDelegate != null ? _objectDelegate(component) : component;
      public override string DisplayName => _displayName ?? _inner?.DisplayName ?? Name;
      public override Type ComponentType => _inner?.ComponentType ?? typeof(object);
      public override bool IsReadOnly => _inner?.IsReadOnly ?? true;
      public override Type PropertyType => _inner?.PropertyType ?? typeof(object);
      public override bool CanResetValue(object component) => _inner?.CanResetValue(Target(component)) ?? false;
      public override object GetValue(object component) => _inner?.GetValue(Target(component));
      public override void ResetValue(object component) => _inner?.ResetValue(Target(component));
      public override void SetValue(object component, object value) => _inner?.SetValue(Target(component), value);
      public override bool ShouldSerializeValue(object component) => _inner?.ShouldSerializeValue(Target(component)) ?? false;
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

      /// <summary>[PERIOD-END-TIMES] The platform's week end the stock pivot indicators round weekly periods up to.
      /// Measured on the platform: the Friday of the time's week at 00:00, a Saturday or Sunday going to the next
      /// Friday (Mon 2026-12-14 and Fri 2026-12-18 23:59 give Fri 2026-12-18, Sat 19 and Sun 20 give Fri 25); the
      /// Kind of the time is kept.</summary>
      public static DateTime GetEndOfWeekTime(DateTime time)
         => time.Date.AddDays(((int)DayOfWeek.Friday - (int)time.DayOfWeek + 7) % 7);

      /// <summary>[PERIOD-END-TIMES] The platform's month end: the last day of the time's month at 00:00 (measured:
      /// 2026-02-27 gives 2026-02-28, 2028-02-10 gives 2028-02-29), Kind Unspecified whatever the time's Kind.</summary>
      public static DateTime GetEndOfMonthTime(DateTime time)
         => new DateTime(time.Year, time.Month, DateTime.DaysInMonth(time.Year, time.Month));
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
      public System.Windows.Controls.TabControl MainTabControl => null;
      public ChartTrader ChartTrader => null;
   }

   public class ChartTab
   {
      public ChartControl ChartControl => null;
   }

   // the platform's ChartTrader is a UserControl (reflection on its metadata), so a window helper's result casts to it
   public class ChartTrader : System.Windows.Controls.UserControl
   {
      /// <summary>The platform's members (reflection: AtmStrategy, Account, Quantity, Instrument). The chart trader
      /// is a chart control; a backtest has no chart, so nothing sets them here.</summary>
      public NinjaTrader.NinjaScript.AtmStrategy AtmStrategy { get; set; }
      public NinjaTrader.Cbi.Account Account { get; set; }
      public int Quantity { get; set; }
      public NinjaTrader.Cbi.Instrument Instrument { get; set; }
   }

   public partial class ChartControl
   {
      /// <summary>The platform's ChartControl.CanvasLeft / CanvasRight (reflection: int, get only; before double,
      /// so `float x = cond ? chartControl.CanvasRight : intValue` did not compile in 3 corpus files). No chart
      /// here: 0.</summary>
      public int CanvasLeft { get; }
      public int CanvasRight { get; }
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
