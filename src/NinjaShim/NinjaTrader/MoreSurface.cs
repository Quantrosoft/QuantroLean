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

// [MORE-SURFACE] Members of the platform that indicators and helper files of the corpus name and the shim did not have. One such member
// drops the whole file, and with it every strategy that uses the indicator. Names, types and accessors are those of the platform's
// assemblies (reflection); a backtest draws nothing, so the colours and widths are only kept.

using System;
using System.ComponentModel;
using System.Linq;

namespace NinjaTrader.NinjaScript
{
   /// <summary>The platform's base of every script, drawing tool and chart style: a type of this name in the namespace of the
   /// same name, so that `NinjaScript.Log(...)` and `(NinjaScript)drawing` read as they do there.</summary>
   public abstract class NinjaScript
   {
      public bool IsVisible { get; set; } = true;
      /// <summary>A line of the platform's log tab, from code without a script of its own: nobody reads it here.</summary>
      public static void Log(string message, NinjaTrader.Cbi.LogLevel logLevel) { }
   }

   public partial class NinjaScriptBase
   {
      public System.Windows.Media.Brush CandleOutlineBrush { get; set; }
      public bool AreLinesConfigurable { get; set; } = true;
   }

   /// <summary>The list of the accounts' names for a parameter of the property grid.</summary>
   public class AccountNameConverter : TypeConverter
   {
      public override bool GetStandardValuesSupported(ITypeDescriptorContext context) => true;
      public override bool GetStandardValuesExclusive(ITypeDescriptorContext context) => true;
      public override StandardValuesCollection GetStandardValues(ITypeDescriptorContext context)
      {
         lock (NinjaTrader.Cbi.Account.All)
            return new StandardValuesCollection(NinjaTrader.Cbi.Account.All.Select(a => a.Name).ToArray());
      }
   }
}

namespace NinjaTrader.NinjaScript.ChartStyles
{
   /// <summary>The style the chart's bars are drawn with: kept, nothing is drawn.</summary>
   public class ChartStyle : NinjaTrader.NinjaScript.NinjaScript
   {
      public NinjaTrader.Gui.Stroke Stroke { get; set; } = new NinjaTrader.Gui.Stroke();
      public NinjaTrader.Gui.Stroke Stroke2 { get; set; } = new NinjaTrader.Gui.Stroke();
      public System.Windows.Media.Brush UpBrush { get; set; }
      public System.Windows.Media.Brush DownBrush { get; set; }
      public double BarWidth { get; set; } = 1;
      public int BarWidthUI { get; set; } = 1;
   }
}

namespace NinjaTrader.Cbi
{
   public partial class Instrument
   {
      /// <summary>[DATA-CONNECTION] The connection the instrument's prices come from. The host publishes the playback
      /// connection of a market replay; any other backtest has none and reads as disconnected, as its account
      /// does.</summary>
      public static NinjaTrader.Data.PlaybackConnectionInfo HostConnection { get; set; }

      private static readonly NinjaTrader.Data.PlaybackConnectionInfo NotConnected = new NinjaTrader.Data.PlaybackConnectionInfo();

      public NinjaTrader.Data.PlaybackConnectionInfo GetMarketDataConnection() => HostConnection ?? NotConnected;
   }
}

namespace NinjaTrader.Gui.Tools
{
   /// <summary>The order quantity box of a chart panel. Nobody turns it: it keeps the value the script gives and tells
   /// the script's handler of a change, as the control does.</summary>
   public class QuantityUpDown : System.Windows.Controls.UserControl
   {
      private int _value = 1;
      public int Value
      {
         get => _value;
         set
         {
            if (value == _value) return;
            _value = value;
            ValueChanged?.Invoke(this, new System.Windows.RoutedEventArgs());
         }
      }
      public int Minimum { get; set; }
      public int Maximum { get; set; } = int.MaxValue;
      public int LotSize { get; set; } = 1;
      public NinjaTrader.Cbi.Instrument Instrument { get; set; }
      public bool IsNegativeValueAllowed { get; set; }
      public bool IsZeroValueAllowed { get; set; }
      public bool IsNumberAbbreviationAllowed { get; set; }
      public bool IsPopupEnabled { get; set; }
      public System.Windows.Thickness InnerPadding { get; set; }
      public event System.Windows.RoutedEventHandler ValueChanged;
   }
}

// Two namespaces of the .NET Framework that NinjaTrader 8 runs on and today's .NET does not have.

namespace System.Runtime.Remoting.Contexts
{
   /// <summary>Here so that `using System.Runtime.Remoting.Contexts;`, which code editors add by themselves, finds its
   /// namespace; there is no remoting.</summary>
   [AttributeUsage(AttributeTargets.Class)]
   public class SynchronizationAttribute : Attribute { }
}

namespace System.Web.Script.Serialization
{
   /// <summary>The framework's JSON writer and reader, over System.Text.Json: public properties and fields, names read
   /// without regard to case.</summary>
   public class JavaScriptSerializer
   {
      private static readonly System.Text.Json.JsonSerializerOptions Options = new System.Text.Json.JsonSerializerOptions
      {
         IncludeFields = true,
         PropertyNameCaseInsensitive = true,
         NumberHandling = System.Text.Json.Serialization.JsonNumberHandling.AllowReadingFromString
                        | System.Text.Json.Serialization.JsonNumberHandling.AllowNamedFloatingPointLiterals,
      };

      public int MaxJsonLength { get; set; } = 2097152;
      public int RecursionLimit { get; set; } = 100;

      public string Serialize(object value) => System.Text.Json.JsonSerializer.Serialize(value, value?.GetType() ?? typeof(object), Options);
      public T Deserialize<T>(string input)
      {
         if (typeof(T) == typeof(object) || typeof(T) == typeof(System.Collections.Generic.Dictionary<string, object>))
            return (T)DeserializeObject(input);
         return System.Text.Json.JsonSerializer.Deserialize<T>(input, Options);
      }

      /// <summary>An object is a dictionary, a list an object array, a number int, decimal or double, as the framework's
      /// reader gives them.</summary>
      public object DeserializeObject(string input)
      {
         using (var document = System.Text.Json.JsonDocument.Parse(input))
            return Plain(document.RootElement);
      }

      private static object Plain(System.Text.Json.JsonElement e)
      {
         switch (e.ValueKind)
         {
            case System.Text.Json.JsonValueKind.Object:
               var pairs = new System.Collections.Generic.Dictionary<string, object>();
               foreach (var p in e.EnumerateObject()) pairs[p.Name] = Plain(p.Value);
               return pairs;
            case System.Text.Json.JsonValueKind.Array:
               return e.EnumerateArray().Select(Plain).ToArray();
            case System.Text.Json.JsonValueKind.String:
               return e.GetString();
            case System.Text.Json.JsonValueKind.Number:
               if (e.TryGetInt32(out var i)) return i;
               if (e.TryGetInt64(out var l)) return l;
               if (e.TryGetDecimal(out var m)) return m;
               return e.GetDouble();
            case System.Text.Json.JsonValueKind.True:
               return true;
            case System.Text.Json.JsonValueKind.False:
               return false;
            default:
               return null;
         }
      }
   }
}
