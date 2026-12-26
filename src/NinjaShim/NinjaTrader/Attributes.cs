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

namespace NinjaTrader.NinjaScript
{
   [AttributeUsage(AttributeTargets.Property | AttributeTargets.Field, AllowMultiple = false)]
   public class NinjaScriptPropertyAttribute : Attribute
   {
      public bool IsVisible { get; set; } = true;
      public bool IsRequired { get; set; }
      public string DisplayName { get; set; }
   }

   // Range / numeric constraint attributes (used heavily in strategy parameters).
   [AttributeUsage(AttributeTargets.Property)]
   public class RangeAttribute : Attribute
   {
      public double Min { get; }
      public double Max { get; }
      public RangeAttribute(double min, double max) { Min = min; Max = max; }
      public RangeAttribute(int min, int max) { Min = min; Max = max; }
   }

   // NT8 uses [Browsable(false)] from System.ComponentModel — already in BCL,
   // no shim needed. Same for [TypeConverter], [XmlIgnore].
}

// NT8 declares the property-grid category attributes in NinjaTrader.Gui (NinjaTrader.Gui.xml:
// T:NinjaTrader.Gui.CategoryOrderAttribute, T:NinjaTrader.Gui.CategoryExpandedAttribute); scripts write
// [Gui.CategoryOrder(...)] or [CategoryOrder(...)] with `using NinjaTrader.Gui;`.
namespace NinjaTrader.Gui
{
   [AttributeUsage(AttributeTargets.Class, AllowMultiple = true)]
   public class CategoryOrderAttribute : Attribute
   {
      public string Category { get; set; }
      public int Order { get; set; }
      public CategoryOrderAttribute() { }
      public CategoryOrderAttribute(string category, int order)
      {
         Category = category;
         Order = order;
      }
      // the category name comes from a resource class (display text only)
      public CategoryOrderAttribute(Type resourceType, string category, int order) : this(category, order) { }
   }

   [AttributeUsage(AttributeTargets.Class)]
   public class CategoryDefaultExpandedAttribute : Attribute
   {
      public CategoryDefaultExpandedAttribute(bool expanded) { Expanded = expanded; }
      public bool Expanded { get; }
   }

   public abstract class NotifyPropertyChangedBase : System.ComponentModel.INotifyPropertyChanged
   {
      public event System.ComponentModel.PropertyChangedEventHandler PropertyChanged;
      protected virtual void OnPropertyChanged(string propertyName) =>
         PropertyChanged?.Invoke(this, new System.ComponentModel.PropertyChangedEventArgs(propertyName));
      protected bool SetField<T>(ref T field, T value, [System.Runtime.CompilerServices.CallerMemberName] string propertyName = null)
      {
         if (System.Collections.Generic.EqualityComparer<T>.Default.Equals(field, value)) return false;
         field = value;
         OnPropertyChanged(propertyName);
         return true;
      }
   }

   [AttributeUsage(AttributeTargets.Class | AttributeTargets.Property, AllowMultiple = true)]
   public class CategoryExpandedAttribute : Attribute
   {
      public string Category { get; set; }
      public bool Expanded { get; set; }
      public CategoryExpandedAttribute() { }
      public CategoryExpandedAttribute(string category, bool expanded)
      {
         Category = category;
         Expanded = expanded;
      }
      // the category name comes from a resource class (display text only)
      public CategoryExpandedAttribute(Type resourceType, string category, bool expanded) : this(category, expanded) { }
   }
}
