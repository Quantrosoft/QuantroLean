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
// Ninja7Shim - the indicator base class of NinjaTrader 7 on the shim's Indicator (see Script.cs).
using System;
using System.Collections.Generic;
using System.Drawing;
using NinjaTrader.Data;
using NinjaTrader.NinjaScript;

namespace NinjaTrader.Indicator
{
   /// <summary>An indicator as NinjaTrader 7 scripts derive from it. The region NinjaTrader 7 generated into every
   /// indicator file makes, keeps and hands out its instances: a new one gets its input and parameters, joins
   /// <see cref="Indicators"/> of the script that asked and is set up - hosted by the shim's runtime.</summary>
   public abstract class IndicatorBase : NinjaTrader.NinjaScript.Indicators.Indicator
   {
      private NinjaScriptBase _script;

      protected IndicatorBase() { Indicators = new IndicatorCollection(this); }

      protected override void OnStateChange() => Nt7StateChange();

      /// <summary>One value series per plot, there from Initialize() on: OnStartUp() may read them.</summary>
      internal override void AfterInitialize()
      {
         if (Plots.Count == 0) return;
         var values = new Series<double>[Plots.Count];
         for (int i = 0; i < values.Length; i++)
            values[i] = i < Values.Length && Values[i] != null ? Values[i] : new Series<double>();
         Values = values;
      }

      /// <summary>In an indicator the first bar its plots show; it computes from the first bar on.</summary>
      public new int BarsRequired { get => BarsRequiredToPlot; set => BarsRequiredToPlot = value; }
      public new NinjaTrader.Gui.Chart.DrawObjectCollection DrawObjects { get; } = new NinjaTrader.Gui.Chart.DrawObjectCollection();
      public new NinjaTrader.Gui.Chart.ChartControl ChartControl => null;

      protected void Add(NinjaTrader.NinjaScript.Indicators.Plot plot) => Plots.Add(plot);
      protected void Add(NinjaTrader.NinjaScript.Indicators.Line line) => Lines.Add(line);

      /// <summary>NinjaTrader 7's drawing of the plots; nothing is drawn in a backtest.</summary>
      public virtual void Plot(Graphics graphics, Rectangle bounds, double min, double max) { }
      public virtual void GetMinMaxValues(NinjaTrader.Gui.Chart.ChartControl chartControl, ref double min, ref double max) { }

      public IndicatorCollection Indicators { get; }
      /// <summary>The indicator whose value stands for this one where it is an input.</summary>
      public virtual NinjaTrader.NinjaScript.Indicators.Indicator LeadIndicator => this;
      public int FirstBarIndexPainted => 0;
      public int LastBarIndexPainted => CurrentBar;
      /// <summary>Whether the indicator has a value at a bar (the bar's index, not bars ago).</summary>
      public bool IsValidPlot(int barIndex) => Values != null && Values.Length > 0 && Values[0].IsValidPlot(barIndex);

      /// <summary>Hosts the indicator: it runs on the bars of its input, Initialize() and OnStartUp() included. The
      /// generated region of older files calls it before it adds the indicator to <see cref="Indicators"/>, where the
      /// indicator learns which script asked: it is hosted then.</summary>
      public void SetUp()
      {
         var script = _script;
         if (script == null) { _setUpDue = true; return; }
         _setUpDue = false;
         if (script._runtime == null)
            throw new InvalidOperationException("[SHIM] " + GetType().Name + ".SetUp: the script that asked for the indicator is not hosted.");
         script._runtime.RegisterHostedIndicator(this, Input, script);
      }

      /// <summary>The indicator object of a strategy or column: it only makes indicators for that script.</summary>
      internal void Serve(NinjaScriptBase script, int barsRequired)
      {
         _script = script;
         _runtime = script._runtime;
         Bars = script.Bars;
         BarsArray = script.BarsArray;
         CurrentBars = script.CurrentBars;
         CurrentBar = script.CurrentBar;
         _hostIdx = script.BarsInProgress;
         Calculate = script.Calculate;
         BarsRequired = barsRequired;
         ForceMaximumBarsLookBack256 = script.ForceMaximumBarsLookBack256;
         MaximumBarsLookBack = script.MaximumBarsLookBack;
         _serves = true;
      }
      private bool _serves;
      private bool _setUpDue;

      public sealed class IndicatorCollection : List<NinjaTrader.NinjaScript.Indicators.Indicator>
      {
         private readonly IndicatorBase _of;
         internal IndicatorCollection(IndicatorBase of) { _of = of; }
         public new void Add(NinjaTrader.NinjaScript.Indicators.Indicator indicator)
         {
            if (indicator is IndicatorBase own)
            {
               own._script = _of._serves ? _of._script : _of;
               own._runtime = _of._runtime;
               own.BarsArray = _of.BarsArray;
               own.CurrentBars = _of.CurrentBars;
               own.Bars = _of.Bars;
               if (own._setUpDue) own.SetUp();
            }
            base.Add(indicator);
         }
      }
   }

   public partial class Indicator : IndicatorBase { }
}

namespace NinjaTrader.MarketAnalyzer
{
   /// <summary>NinjaTrader 7's market analyzer columns: the generated region of an indicator adds its method to
   /// them. They never run in a backtest.</summary>
   public abstract class ColumnBase : NinjaScriptBase
   {
      protected NinjaTrader.Indicator.Indicator _indicator { get; } = new NinjaTrader.Indicator.Indicator();
   }

   public partial class Column : ColumnBase { }
}
