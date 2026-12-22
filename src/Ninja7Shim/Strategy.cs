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
// Ninja7Shim - the strategy base class of NinjaTrader 7 on the shim's Strategy (see Script.cs).
using System;
using System.Collections.Generic;
using NinjaTrader.Cbi;
using NinjaTrader.Data;
using NinjaTrader.NinjaScript;

namespace NinjaTrader.Strategy
{
   /// <summary>NinjaTrader 7's strategy members under their names; the orders, positions and events are the shim's.
   /// The generated region of a script's indicators adds their methods to the partial class
   /// <see cref="Strategy"/>.</summary>
   public abstract class StrategyBase : NinjaTrader.NinjaScript.Strategies.Strategy
   {
      private NinjaTrader.Indicator.Indicator _nt7Indicators;

      protected override void OnStateChange()
      {
         if (State == State.SetDefaults)
         {
            // [NT7-DEFAULTS] the strategy properties of a NinjaTrader 7 strategy that sets none of them
            ExitOnClose = true;
            ExitOnCloseSeconds = 30;
            // [NT7-BARS-REQUIRED] NinjaTrader 7 holds OnBarUpdate back until BarsRequired (BarUpdateDue), it ignores no
            // order as NinjaTrader 8 does before BarsRequiredToTrade
            BarsRequiredToTrade = 0;
         }
         Nt7StateChange();
      }

      internal override void AfterInitialize()
      {
         // the host reads the order handling after SetDefaults; a NinjaTrader 7 strategy sets Unmanaged in Initialize
         if (_runtime == null) return;
         _runtime.UnmanagedNt8Events = IsUnmanaged;
         _runtime.ExecutionsFromLedger = !IsUnmanaged;
         _runtime.ManagedOrderEvents = !IsUnmanaged;
      }

      /// <summary>[NT7-POSITION-INSTRUMENT] a script reads Position.Instrument from its first bar on (as a dictionary
      /// key, for one); the shim's own position names it with the first fill.</summary>
      internal override void BeforeStartUp()
      {
         if (Position != null && Position.Instrument == null) Position.Instrument = Instrument;
      }

      /// <summary>[NT7-BARS-REQUIRED] "OnBarUpdate() is not triggered until CurrentBar >= BarsRequired"; with several
      /// bar series the rule looks at the primary one only. Default 20.</summary>
      public new int BarsRequired { get; set; } = 20;
      internal override bool BarUpdateDue
         => (CurrentBars != null && CurrentBars.Length > 0 ? CurrentBars[0] : CurrentBar) >= BarsRequired;

      // ---- Properties under their NinjaTrader 7 names -------------------------------------------------------------
      public bool ExitOnClose { get => IsExitOnSessionCloseStrategy; set => IsExitOnSessionCloseStrategy = value; }
      public int ExitOnCloseSeconds { get => ExitOnSessionCloseSeconds; set => ExitOnSessionCloseSeconds = value; }
      public bool Unmanaged { get => IsUnmanaged; set => IsUnmanaged = value; }
      public bool IgnoreOverFill { get => IgnoreOverfill; set => IgnoreOverfill = value; }
      public bool SyncAccountPosition { get; set; }
      public bool WaitUntilFlat { get => IsWaitUntilFlat; set => IsWaitUntilFlat = value; }
      public SystemPerformance Performance => SystemPerformance;
      public new NinjaTrader.Gui.Chart.DrawObjectCollection DrawObjects { get; } = new NinjaTrader.Gui.Chart.DrawObjectCollection();
      public new NinjaTrader.Gui.Chart.ChartControl ChartControl => null;

      protected void Disable() => CloseStrategy("");

      // ---- Indicators ---------------------------------------------------------------------------------------------
      /// <summary>The indicator object whose generated methods make and keep the indicators of this strategy.</summary>
      protected NinjaTrader.Indicator.Indicator _indicator
      {
         get
         {
            _nt7Indicators ??= new NinjaTrader.Indicator.Indicator();
            _nt7Indicators.Serve(this, BarsRequired);
            return _nt7Indicators;
         }
      }

      protected void Add(NinjaTrader.NinjaScript.Indicators.Indicator indicator) => AddChartIndicator(indicator);

      /// <summary>ATM strategies are templates of the platform's order entry: not in a backtest (the shim says so).</summary>
      public void AtmStrategyCreate(OrderAction action, OrderType orderType, double limitPrice, double stopPrice,
         TimeInForce timeInForce, string orderId, string strategyTemplateName, string atmStrategyId)
         => AtmStrategyCreate(action, orderType, limitPrice, stopPrice, timeInForce, orderId, strategyTemplateName, atmStrategyId, null);

      // ---- Orders -------------------------------------------------------------------------------------------------
      public Order EnterLongStop(double stopPrice) => EnterLongStopMarket(stopPrice);
      public Order EnterLongStop(double stopPrice, string signalName) => EnterLongStopMarket(stopPrice, signalName);
      public Order EnterLongStop(int quantity, double stopPrice) => EnterLongStopMarket(quantity, stopPrice);
      public Order EnterLongStop(int quantity, double stopPrice, string signalName) => EnterLongStopMarket(quantity, stopPrice, signalName);
      public Order EnterLongStop(int barsInProgress, bool liveUntilCancelled, int quantity, double stopPrice, string signalName)
         => EnterLongStopMarket(barsInProgress, liveUntilCancelled, quantity, stopPrice, signalName);
      public Order EnterShortStop(double stopPrice) => EnterShortStopMarket(stopPrice);
      public Order EnterShortStop(double stopPrice, string signalName) => EnterShortStopMarket(stopPrice, signalName);
      public Order EnterShortStop(int quantity, double stopPrice) => EnterShortStopMarket(quantity, stopPrice);
      public Order EnterShortStop(int quantity, double stopPrice, string signalName) => EnterShortStopMarket(quantity, stopPrice, signalName);
      public Order EnterShortStop(int barsInProgress, bool liveUntilCancelled, int quantity, double stopPrice, string signalName)
         => EnterShortStopMarket(barsInProgress, liveUntilCancelled, quantity, stopPrice, signalName);
      public Order ExitLongStop(double stopPrice) => ExitLongStopMarket(stopPrice);
      public Order ExitLongStop(int quantity, double stopPrice) => ExitLongStopMarket(quantity, stopPrice);
      public Order ExitLongStop(double stopPrice, string fromEntrySignal) => ExitLongStopMarket(stopPrice, fromEntrySignal);
      public Order ExitLongStop(double stopPrice, string signalName, string fromEntrySignal) => ExitLongStopMarket(stopPrice, signalName, fromEntrySignal);
      public Order ExitLongStop(int quantity, double stopPrice, string signalName, string fromEntrySignal)
         => ExitLongStopMarket(quantity, stopPrice, signalName, fromEntrySignal);
      public Order ExitLongStop(int barsInProgress, bool liveUntilCancelled, int quantity, double stopPrice, string signalName, string fromEntrySignal)
         => ExitLongStopMarket(barsInProgress, liveUntilCancelled, quantity, stopPrice, signalName, fromEntrySignal);
      public Order ExitShortStop(double stopPrice) => ExitShortStopMarket(stopPrice);
      public Order ExitShortStop(int quantity, double stopPrice) => ExitShortStopMarket(quantity, stopPrice);
      public Order ExitShortStop(double stopPrice, string fromEntrySignal) => ExitShortStopMarket(stopPrice, fromEntrySignal);
      public Order ExitShortStop(double stopPrice, string signalName, string fromEntrySignal) => ExitShortStopMarket(stopPrice, signalName, fromEntrySignal);
      public Order ExitShortStop(int quantity, double stopPrice, string signalName, string fromEntrySignal)
         => ExitShortStopMarket(quantity, stopPrice, signalName, fromEntrySignal);
      public Order ExitShortStop(int barsInProgress, bool liveUntilCancelled, int quantity, double stopPrice, string signalName, string fromEntrySignal)
         => ExitShortStopMarket(barsInProgress, liveUntilCancelled, quantity, stopPrice, signalName, fromEntrySignal);

      public Order SubmitOrder(int barsInProgress, OrderAction orderAction, OrderType orderType, int quantity,
         double limitPrice, double stopPrice, string ocoId, string signalName)
         => SubmitOrderUnmanaged(barsInProgress, orderAction, orderType, quantity, limitPrice, stopPrice, ocoId, signalName);

      /// <summary>The bars since the last entry / exit execution, -1 before the first one.</summary>
      public int BarsSinceEntry() => BarsSinceEntryExecution();
      public int BarsSinceEntry(string signalName) => BarsSinceEntryExecution(signalName);
      public int BarsSinceEntry(int barsInProgressIndex, string signalName, int entriesAgo)
         => BarsSinceEntryExecution(barsInProgressIndex, signalName, entriesAgo);
      public int BarsSinceExit() => BarsSinceExitExecution();
      public int BarsSinceExit(string signalName) => BarsSinceExitExecution(signalName);
      public int BarsSinceExit(int barsInProgressIndex, string signalName, int exitsAgo)
         => BarsSinceExitExecution(barsInProgressIndex, signalName, exitsAgo);

      /// <summary>[NT7-ACCOUNT-VALUE] An account value; 0 on historical bars.</summary>
      public double GetAccountValue(AccountItem accountItem)
         => Historical || Account == null ? 0 : Account.Get(accountItem, Currency.UsDollar);

      // ---- Events -------------------------------------------------------------------------------------------------
      protected virtual void OnOrderUpdate(Order order) { }
      protected virtual void OnExecution(Execution execution) { }
      protected virtual void OnPositionUpdate(Position position) { }

      protected sealed override void OnOrderUpdate(Order order, double limitPrice, double stopPrice, int quantity, int filled,
         double averageFillPrice, OrderState orderState, DateTime time, ErrorCode error, string nativeError)
      {
         order.Error = error;
         order.NativeError = nativeError ?? "";
         OnOrderUpdate(order);
      }

      protected sealed override void OnExecutionUpdate(Execution execution, string executionId, double price, int quantity,
         MarketPosition marketPosition, string orderId, DateTime time) => OnExecution(execution);

      protected sealed override void OnPositionUpdate(Position position, double averagePrice, int quantity,
         MarketPosition marketPosition) => OnPositionUpdate(position);
   }

   /// <summary>Not abstract, as in NinjaTrader 7 (its scripts make one to call its helper methods).</summary>
   public partial class Strategy : StrategyBase { }
}
