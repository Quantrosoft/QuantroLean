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
using System.Collections.Generic;
using System.Diagnostics.Metrics;
using System.Globalization;
using System.Linq;
using System.Reflection;
using QuantroLean.QuantowerShim;

namespace TradingPlatform.BusinessLayer
{
   /// <summary>Marks an input of a strategy or indicator. variants: name, value, name, value ...</summary>
   [AttributeUsage(AttributeTargets.Field | AttributeTargets.Property)]
   public class InputParameterAttribute : Attribute
   {
      public InputParameterAttribute(string name = "", int sortIndex = 0, double minimum = int.MinValue, double maximum = int.MaxValue,
         double increment = 0.01, int decimalPlaces = 2, object[] variants = null)
      {
         Name = name; SortIndex = sortIndex; Minimum = minimum; Maximum = maximum; Increment = increment; DecimalPlaces = decimalPlaces; Variants = variants;
      }
      public string Name { get; }
      public int SortIndex { get; }
      public double Minimum { get; }
      public double Maximum { get; }
      public double Increment { get; }
      public int DecimalPlaces { get; }
      public object[] Variants { get; }
   }

   public interface ICurrentSymbol { Symbol CurrentSymbol { get; set; } }
   public interface ICurrentAccount { Account CurrentAccount { get; set; } }

   // ------------------------------------------------------------------------------------------------- settings

   public class SettingItemSeparatorGroup
   {
      public SettingItemSeparatorGroup(string text = "", int sortIndex = 0) { Text = text; SortIndex = sortIndex; }
      public string Text { get; }
      public int SortIndex { get; }
   }

   public abstract class SettingItemRelation
   {
      protected SettingItemRelation(string settingItemName, object[] values) { SettingItemName = settingItemName; Values = values; }
      public string SettingItemName { get; }
      public object[] Values { get; }
   }

   public class SettingItemRelationVisibility : SettingItemRelation
   {
      public SettingItemRelationVisibility(string settingItemName, params object[] values) : base(settingItemName, values) { }
   }

   public class SettingItemRelationEnability : SettingItemRelation
   {
      public SettingItemRelationEnability(string settingItemName, params object[] values) : base(settingItemName, values) { }
   }

   public class SettingItem : System.ComponentModel.INotifyPropertyChanged
   {
      public SettingItem(string name, object value, int sortIndex = 0) { Name = name; Text = name; Value = value; SortIndex = sortIndex; }
      public string Name { get; }
      public string Text { get; set; }
      public string Description { get; set; }
      private object _value;
      public virtual object Value
      {
         get => _value;
         set { _value = value; PropertyChanged?.Invoke(this, new System.ComponentModel.PropertyChangedEventArgs(nameof(Value))); }
      }
      public event System.ComponentModel.PropertyChangedEventHandler PropertyChanged;
      public int SortIndex { get; set; }
      public bool Visible { get; set; } = true;
      public bool Enabled { get; set; } = true;
      public VisibilityMode VisibilityMode { get; set; }
      public SettingItemRelation Relation { get; set; }
      public SettingItemSeparatorGroup SeparatorGroup { get; set; }
      public DateTime ValueChangingTime { get; set; }
      public T GetValue<T>() => (T)SettingsTools.Convert(Value, typeof(T));
   }

   public abstract class SettingItemNumber : SettingItem
   {
      protected SettingItemNumber(string name, object value, int sortIndex) : base(name, value, sortIndex) { }
      public double Minimum { get; set; } = int.MinValue;
      public double Maximum { get; set; } = int.MaxValue;
      public double Increment { get; set; } = 1;
      public string Dimension { get; set; }
   }

   public class SettingItemBoolean : SettingItem { public SettingItemBoolean(string name, bool value, int sortIndex = 0) : base(name, value, sortIndex) { } }
   public class SettingItemInteger : SettingItemNumber { public SettingItemInteger(string name, int value, int sortIndex = 0) : base(name, value, sortIndex) { } }
   public class SettingItemDouble : SettingItemNumber
   {
      public SettingItemDouble(string name, double value, int sortIndex = 0) : base(name, value, sortIndex) { }
      public int DecimalPlaces { get; set; } = 2;
   }
   public class SettingItemString : SettingItem { public SettingItemString(string name, string value, int sortIndex = 0) : base(name, value, sortIndex) { } }
   public class SettingItemObject : SettingItem { public SettingItemObject(string name, object value, int sortIndex = 0) : base(name, value, sortIndex) { } }
   public class SettingItemPeriod : SettingItem { public SettingItemPeriod(string name, Period value, int sortIndex = 0) : base(name, value, sortIndex) { } }
   public class SettingItemSymbol : SettingItem { public SettingItemSymbol(string name, Symbol value, int sortIndex = 0) : base(name, value, sortIndex) { } }
   public class SettingItemAccount : SettingItem { public SettingItemAccount(string name, Account value, int sortIndex = 0) : base(name, value, sortIndex) { } }
   public class SettingItemColor : SettingItem { public SettingItemColor(string name, System.Drawing.Color value, int sortIndex = 0) : base(name, value, sortIndex) { } }
   public class SettingItemGroup : SettingItem { public SettingItemGroup(string name, IList<SettingItem> value, int sortIndex = 0) : base(name, value, sortIndex) { } }

   public enum DatePickerFormat { Date, Time, DateTime, LongTime }

   public class SettingItemDateTime : SettingItem
   {
      public SettingItemDateTime(string name, DateTime value, int sortIndex = 0) : base(name, value, sortIndex) { }
      public DatePickerFormat Format { get; set; }
      public TimeZoneInfo TimeZone { get; set; }
   }

   /// <summary>One choice of a list: its text and its value.</summary>
   public class SelectItem
   {
      public SelectItem(string text, object value) { Text = text; Value = value; }
      public SelectItem(string text) : this(text, text) { }
      public string Text { get; }
      public object Value { get; }
      public override bool Equals(object obj) => obj is SelectItem s && Equals(s.Value, Value);
      public override int GetHashCode() => Value?.GetHashCode() ?? 0;
      public override string ToString() => Text;
   }

   public class SettingItemSelector : SettingItem
   {
      public SettingItemSelector(string name, string value, List<string> items, int sortIndex = 0) : base(name, value, sortIndex) { Items = items; }
      public List<string> Items { get; set; }
   }

   public class SettingItemSelectorLocalized : SettingItem
   {
      public SettingItemSelectorLocalized(string name, SelectItem value, List<SelectItem> items, int sortIndex = 0) : base(name, value, sortIndex) { Items = items; }
      public List<SelectItem> Items { get; set; }
   }

   public class SettingsHolder
   {
      private readonly IList<SettingItem> _settings;
      public SettingsHolder(IList<SettingItem> settings) { _settings = settings; }
      public bool TryGetValue(string name, out SettingItem item) => (item = _settings.GetItemByName(name)) != null;
   }

   public static class SettingItemExtensions
   {
      public static void AddRange(this IList<SettingItem> settings, IEnumerable<SettingItem> items)
      {
         foreach (var item in items) settings.Add(item);
      }

      public static SettingItem GetItemByName(this IEnumerable<SettingItem> settings, string name) => settings?.FirstOrDefault(s => s.Name == name);
      public static T GetValue<T>(this IEnumerable<SettingItem> settings, string name) => settings.GetItemByName(name) is { } item ? item.GetValue<T>() : default;
      public static bool TryGetValue<T>(this IEnumerable<SettingItem> settings, string name, out T value)
      {
         var item = settings.GetItemByName(name);
         value = item == null ? default : item.GetValue<T>();
         return item != null;
      }
      public static void UpdateItemValue(this IEnumerable<SettingItem> settings, string name, object value)
      {
         if (settings.GetItemByName(name) is { } item) item.Value = value;
      }
      public static T GetValueOrDefault<T>(this IEnumerable<SettingItem> settings, T defaultValue, params string[] names)
      {
         foreach (var name in names)
            if (settings.GetItemByName(name) is { } item) return item.GetValue<T>();
         return defaultValue;
      }
   }

   /// <summary>The inputs of a strategy or indicator as setting items, and back.</summary>
   internal static class SettingsTools
   {
      private const BindingFlags Members = BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.DeclaredOnly;

      public static List<(MemberInfo Member, InputParameterAttribute Attribute)> Inputs(Type type)
      {
         var found = new List<(MemberInfo, InputParameterAttribute)>();
         var chain = new List<Type>();
         for (var t = type; t != null && t != typeof(object); t = t.BaseType) chain.Insert(0, t);
         foreach (var t in chain)
            foreach (var member in t.GetMembers(Members))
               if ((member is FieldInfo || member is PropertyInfo) && member.GetCustomAttribute<InputParameterAttribute>() is { } attribute)
                  found.Add((member, attribute));
         return found.OrderBy(f => f.Item2.SortIndex).ToList();
      }

      public static Type TypeOf(MemberInfo member) => member is FieldInfo f ? f.FieldType : ((PropertyInfo)member).PropertyType;
      public static object Get(MemberInfo member, object target) => member is FieldInfo f ? f.GetValue(target) : ((PropertyInfo)member).GetValue(target);
      public static void Set(MemberInfo member, object target, object value)
      {
         var converted = Convert(value, TypeOf(member));
         if (member is FieldInfo f) f.SetValue(target, converted);
         else ((PropertyInfo)member).SetValue(target, converted);
      }

      public static object Convert(object value, Type type)
      {
         if (value == null || type.IsInstanceOfType(value))
            return value;
         if (value is SelectItem select)
            return Convert(select.Value, type);
         var target = Nullable.GetUnderlyingType(type) ?? type;
         if (target.IsEnum)
            return value is string name ? Enum.Parse(target, name, ignoreCase: true) : Enum.ToObject(target, System.Convert.ToInt64(value, CultureInfo.InvariantCulture));
         if (value is string text)
         {
            if (target == typeof(Period))
               return Period.TryParse(text, out var period) ? period : throw new FormatException($"[QTSHIM] '{text}' is no period.");
            if (target == typeof(DateTime))
               return DateTime.Parse(text, CultureInfo.InvariantCulture, DateTimeStyles.None);
            if (target == typeof(TimeSpan))
               return TimeSpan.Parse(text, CultureInfo.InvariantCulture);
            if (target == typeof(Symbol))
               return Core.Instance.Symbols.FirstOrDefault(s => s.Root.Equals(text, StringComparison.OrdinalIgnoreCase) || s.Name == text)
                  ?? throw new ArgumentException($"[QTSHIM] the run has no symbol '{text}'.");
         }
         return System.Convert.ChangeType(value, target, CultureInfo.InvariantCulture);
      }

      public static List<SettingItem> Read(object target)
      {
         var settings = new List<SettingItem>();
         foreach (var (member, attribute) in Inputs(target.GetType()))
         {
            var name = string.IsNullOrEmpty(attribute.Name) ? member.Name : attribute.Name;
            var value = Get(member, target);
            var index = attribute.SortIndex;
            if (attribute.Variants is { Length: > 1 } variants)
            {
               var items = new List<SelectItem>();
               for (var i = 0; i + 1 < variants.Length; i += 2) items.Add(new SelectItem(System.Convert.ToString(variants[i], CultureInfo.InvariantCulture), variants[i + 1]));
               settings.Add(new SettingItemSelectorLocalized(name, items.FirstOrDefault(i => Equals(i.Value, value)) ?? new SelectItem("", value), items, index));
               continue;
            }
            settings.Add(value switch
            {
               bool b => new SettingItemBoolean(name, b, index),
               int i => new SettingItemInteger(name, i, index) { Minimum = attribute.Minimum, Maximum = attribute.Maximum },
               double d => new SettingItemDouble(name, d, index) { Minimum = attribute.Minimum, Maximum = attribute.Maximum },
               string s => new SettingItemString(name, s, index),
               DateTime t => new SettingItemDateTime(name, t, index),
               Period p => new SettingItemPeriod(name, p, index),
               Symbol s => new SettingItemSymbol(name, s, index),
               Account a => new SettingItemAccount(name, a, index),
               _ => new SettingItemObject(name, value, index),
            });
         }
         return settings;
      }

      public static void Write(object target, IList<SettingItem> settings)
      {
         if (settings == null)
            return;
         foreach (var (member, attribute) in Inputs(target.GetType()))
         {
            var name = string.IsNullOrEmpty(attribute.Name) ? member.Name : attribute.Name;
            if (settings.GetItemByName(name) is { } item)
               Set(member, target, item.Value);
         }
      }
   }

   // ------------------------------------------------------------------------------------------------- strategy

   public abstract class ExecutionEntity
   {
      public string Name { get; set; }
      public string Description { get; set; }
      public virtual IList<SettingItem> Settings
      {
         get => SettingsTools.Read(this);
         set => SettingsTools.Write(this, value);
      }
      protected Core Core => Core.Instance;
      protected virtual void OnSettingsUpdated() { }
      internal void SettingsChanged() => OnSettingsUpdated();
   }

   public class StrategyMetric
   {
      public string Name { get; set; }
      public string FormattedValue { get; set; }
   }

   public static class StrategyMetricExtensions
   {
      public static void Add(this List<StrategyMetric> metrics, string name, object value) =>
         metrics.Add(new StrategyMetric { Name = name, FormattedValue = System.Convert.ToString(value, CultureInfo.InvariantCulture) });
   }

   public class StrategyEventArgs : EventArgs
   {
      public string Message { get; internal set; }
      public StrategyLoggingLevel Level { get; internal set; }
      public DateTime DateTime { get; internal set; }
   }

   /// <summary>The base class of a strategy. The host makes it, sets its inputs and calls Run; Stop ends it.</summary>
   public abstract class Strategy : ExecutionEntity, IDisposable
   {
      public string Id { get; } = Guid.NewGuid().ToString("N");
      public string InstanceName { get; set; }
      public StrategyState State { get; private set; } = StrategyState.Created;
      public virtual string[] MonitoringConnectionsIds => Array.Empty<string>();

      public event Action<Strategy, StrategyEventArgs> NewLog;

      protected virtual void OnCreated() { }
      protected virtual void OnRun() { }
      protected virtual void OnStop() { }
      protected virtual void OnRemove() { }
      protected virtual List<StrategyMetric> OnGetMetrics() => new List<StrategyMetric>();
      protected virtual void OnInitializeMetrics(Meter meter) { }

      protected void Log(string message, StrategyLoggingLevel level = StrategyLoggingLevel.Info)
      {
         QtEngine.Active.StrategyLog(level, message);
         NewLog?.Invoke(this, new StrategyEventArgs { Message = message, Level = level, DateTime = SimClock.UtcNow });
      }

      public void LogInfo(string message) => Log(message, StrategyLoggingLevel.Info);
      public void LogError(string message) => Log(message, StrategyLoggingLevel.Error);
      public void LogTrading(string message) => Log(message, StrategyLoggingLevel.Trading);

      public List<StrategyMetric> GetMetrics() => OnGetMetrics();

      internal void Create() => OnCreated();

      private Meter _meter;

      public void Run()
      {
         if (State == StrategyState.Working)
            return;
         State = StrategyState.Working;
         OnRun();
         if (_meter == null)
            OnInitializeMetrics(_meter = new Meter("QuantowerShim.Strategy"));
      }

      public void Stop()
      {
         if (State != StrategyState.Working)
            return;
         State = StrategyState.Stopped;
         QtEngine.Active.StrategyStopped();
         OnStop();
      }

      public void Remove()
      {
         Stop();
         if (State == StrategyState.Removed)
            return;
         State = StrategyState.Removed;
         OnRemove();
      }

      public virtual void Dispose() { _meter?.Dispose(); }
   }
}
