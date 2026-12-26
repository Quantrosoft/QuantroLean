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

// Shim — NinjaTrader.NinjaScript.Strategies namespace.
// Strategy : NinjaScriptBase. Adds the order-management API surface that
// strategies use (EnterLong, ExitLong, SetStopLoss, SetProfitTarget,
// CancelOrder, SubmitOrderUnmanaged, etc.).
//
// All order calls forward to ShimRuntime, which fills them by NT8's rules and
// hands the resulting market orders to the host's IShimOrderRouter.

using System;
using NinjaTrader.Cbi;
using NinjaTrader.Data;
using NinjaTrader.NinjaScript;

namespace NinjaTrader.NinjaScript.Strategies
{
   // Strategy is `partial` because each linked NT8 file carries an auto-
   // generated trailer that ADDS indicator helper-methods to it. NOT marked
   // abstract — partials must share modifiers, NT8 trailers don't declare it.
   public partial class Strategy : NinjaTrader.Gui.NinjaScript.StrategyRenderBase
   {
      public Position[] Positions
      {
         get
         {
            var bars = BarsArray ?? Array.Empty<Bars>();
            if (_positions == null || _positions.Length != bars.Length
                || (bars.Length > 0 && !ReferenceEquals(_positions[0], Position)))
            {
               string primary = bars.Length > 0 ? bars[0]?.Instrument?.FullName : null;
               for (int i = 1; i < bars.Length; i++)
               {
                  string name = bars[i]?.Instrument?.FullName;
                  if (name != primary)
                     throw new InvalidOperationException(
                        "[NINJASHIM] Positions: series " + i + " is on instrument '"
                        + name + "' but the shim hosts only '" + primary
                        + "' - a second instrument has no position here. No fallback.");
               }
               _positions = new Position[bars.Length];
               for (int i = 0; i < bars.Length; i++)
                  _positions[i] = Position;
            }
            return _positions;
         }
      }
      private Position[] _positions;

      public int Position_Quantity => _runtime?.GetPositionQuantity(0) ?? 0;
      public Position Position { get; internal set; } = new Position();

      public int DefaultQuantity { get; set; } = 1;   // an int on the platform (reflection on its metadata)
      // [PLATFORM-DEFAULTS] A property a strategy does not set holds what the platform writes into its template: read from
      // the templates of 59 probe strategies for the properties their code does not name. OrderFillResolutionType Minute,
      // ConnectionLossHandling Recalculate and IsExitOnSessionCloseStrategy true (18 of 18, as the documentation says)
      // were different here - a strategy that says nothing about the session's end kept its position overnight.
      public OrderFillResolution OrderFillResolution { get; set; } = OrderFillResolution.Standard;
      public BarsPeriodType OrderFillResolutionType { get; set; } = BarsPeriodType.Minute;
      public int            OrderFillResolutionValue { get; set; } = 1;
      public TimeInForce TimeInForce { get; set; } = TimeInForce.Gtc;
      // EntriesPerDirection is `int` in NT8 (max simultaneous entries per
      // direction), not bool. MaximumBarsLookBack is on the partial above
      // (an enum type, not int).
      public int EntriesPerDirection { get; set; } = 1;
      public NinjaTrader.NinjaScript.EntryHandling EntryHandling { get; set; } = NinjaTrader.NinjaScript.EntryHandling.AllEntries;
      public StopTargetHandling StopTargetHandling { get; set; } = StopTargetHandling.PerEntryExecution;
      public bool IncludeCommission { get; set; }
      public bool IsExitOnSessionCloseStrategy { get; set; } = true;
      public int ExitOnSessionCloseSeconds { get; set; } = 30;
      public bool IsFillLimitOnTouch { get; set; }
      public bool IsUnmanaged { get; set; }
      public RealtimeErrorHandling RealtimeErrorHandling { get; set; } = RealtimeErrorHandling.StopCancelClose;
      public bool TraceOrders { get; set; }
      public double Slippage { get; set; }
      public StartBehavior StartBehavior { get; set; } = Strategies.StartBehavior.WaitUntilFlat;
      // real-time connection and account settings (NinjaTrader.Core.xml, StrategyBase): a backtest has no
      // connection to lose and no account position apart from the strategy's
      public ConnectionLossHandling ConnectionLossHandling { get; set; } = ConnectionLossHandling.Recalculate;
      public int DisconnectDelaySeconds { get; set; } = 10;
      public int NumberRestartAttempts { get; set; } = 4;
      public int RestartsWithinMinutes { get; set; } = 5;
      public SetOrderQuantity SetOrderQuantity { get; set; } = SetOrderQuantity.Strategy;
      public bool IgnoreOverfill { get; set; }
      public bool IsWaitUntilFlat { get; set; }
      public bool IsTradingHoursBreakLineVisible { get; set; } = true;
      // ---- [NO-ATM] ATM strategy methods (NinjaTrader.Core.xml, StrategyBase.AtmStrategy*) ----------------------------
      // An ATM strategy is a stop/target template of the user's NinjaTrader configuration; the shim has none and no ATM
      // engine. NinjaTrader's own sample (@SampleAtmStrategy.cs) does not run ATM on historical data, so a strategy
      // that follows it runs without trades here. Queries about an ATM strategy that does not exist answer as for an
      // unknown id (flat, 0, an empty array); creating one, or changing or closing one, stops loudly.
      private int _atmIds;

      /// <summary>NT8: generates a unique ATM strategy id (deterministic here: ATM1, ATM2 ...).</summary>
      public string GetAtmStrategyUniqueId() => "ATM" + (++_atmIds).ToString(System.Globalization.CultureInfo.InvariantCulture);

      public void AtmStrategyCreate(OrderAction action, OrderType orderType, double limitPrice, double stopPrice,
         TimeInForce timeInForce, string orderId, string strategyTemplateName, string atmStrategyId,
         Action<ErrorCode, string> callback)
         => throw NoAtm("AtmStrategyCreate('" + strategyTemplateName + "')");

      public bool AtmStrategyCancelEntryOrder(string orderId) => throw NoAtm("AtmStrategyCancelEntryOrder");
      public bool AtmStrategyChangeEntryOrder(double limitPrice, double stopPrice, string orderId)
         => throw NoAtm("AtmStrategyChangeEntryOrder");
      public bool AtmStrategyChangeStopTarget(double limitPrice, double stopPrice, string orderName, string atmStrategyId)
         => throw NoAtm("AtmStrategyChangeStopTarget");
      public bool AtmStrategyClose(string atmStrategyId) => throw NoAtm("AtmStrategyClose");

      public MarketPosition GetAtmStrategyMarketPosition(string atmStrategyId) => MarketPosition.Flat;
      public double GetAtmStrategyPositionAveragePrice(string atmStrategyId) => 0;
      public int GetAtmStrategyPositionQuantity(string atmStrategyId) => 0;
      public double GetAtmStrategyRealizedProfitLoss(string atmStrategyId) => 0;
      public double GetAtmStrategyUnrealizedProfitLoss(string atmStrategyId) => 0;
      /// <summary>NT8: an empty array when the entry order is not found.</summary>
      public string[] GetAtmStrategyEntryOrderStatus(string orderId) => Array.Empty<string>();
      public string[,] GetAtmStrategyStopTargetOrderStatus(string orderName, string atmStrategyId) => new string[0, 3];

      private static NotSupportedException NoAtm(string call) => new NotSupportedException(
         "[NINJASHIM][NO-ATM] " + call + ": an ATM strategy needs a stop/target template of a NinjaTrader configuration; "
       + "the shim has no ATM templates and no ATM engine. NinjaTrader's own sample runs ATM only in real time.");

      /// <summary>NT8: the account's position in the instrument; the backtest account holds only this strategy's.</summary>
      public Position PositionAccount => Position;
      public Position[] PositionsAccount => Positions;

      // ---- Managed-approach order API --------------------------------------
      /// <summary>[ORDER-QUANTITY-MODE] The quantity of a managed entry, as measured on market replays of the
      /// platform. SetOrderQuantity.Strategy (also the value in the template of a probe that does not set it): the
      /// quantity passed, and 1 for none, 0 or a negative one, in the call's own direction - EnterLong("D0"),
      /// EnterLong(0), EnterShort(0) and EnterLongLimit(0, ...) gave 1 with DefaultQuantity 3, EnterLong(-1) and
      /// EnterShort(-2) gave 1 with DefaultQuantity 1, EnterLong(2, "L2") gave 2. SetOrderQuantity.DefaultQuantity:
      /// DefaultQuantity for every entry, whatever is passed - EnterLong("A"), EnterLong(2, "B"), EnterLong(0, "C")
      /// and EnterShort() each gave 3 with DefaultQuantity 3; a negative quantity is not measured in this mode and
      /// throws (no order). Before, an entry without a quantity took DefaultQuantity in either mode and one of 2 kept 2
      /// in the DefaultQuantity mode.</summary>
      internal int ShimEntryQuantity(int quantity)
      {
         if (SetOrderQuantity != SetOrderQuantity.DefaultQuantity) return quantity > 0 ? quantity : 1;
         if (quantity < 0)
            throw new NotSupportedException($"[SHIM] entry with quantity {quantity} under SetOrderQuantity."
             + "DefaultQuantity: not measured on the platform; no order is submitted [ORDER-QUANTITY-MODE].");
         return DefaultQuantity;
      }

      public Order EnterLong() => EnterLong(0, "");
      public Order EnterLong(int quantity) => EnterLong(quantity, "");
      public Order EnterLong(string signalName) => EnterLong(0, signalName);
      public Order EnterLong(int quantity, string signalName) =>
         _runtime?.EnterLong(this, 0, ShimEntryQuantity(quantity), signalName);
      // 3-arg version: barsInProgress + quantity + signal
      public Order EnterLong(int barsInProgressIndex, int quantity, string signalName) =>
         _runtime?.EnterLong(this, barsInProgressIndex, ShimEntryQuantity(quantity), signalName);

      public Order EnterShort() => EnterShort(0, "");
      public Order EnterShort(int quantity) => EnterShort(quantity, "");
      public Order EnterShort(string signalName) => EnterShort(0, signalName);
      public Order EnterShort(int quantity, string signalName) =>
         _runtime?.EnterShort(this, 0, ShimEntryQuantity(quantity), signalName);
      public Order EnterShort(int barsInProgressIndex, int quantity, string signalName) =>
         _runtime?.EnterShort(this, barsInProgressIndex, ShimEntryQuantity(quantity), signalName);

      public Order ExitLong() => ExitLong((int)DefaultQuantity, "", "");
      public Order ExitLong(int quantity) => ExitLong(quantity, "", "");
      // NT8: the single string is the entry signal the exit belongs to ("" = all entries)
      public Order ExitLong(string fromEntrySignal) => ExitLong("", fromEntrySignal);
      public Order ExitLong(string signalName, string fromEntrySignal) =>
         ExitLong(_runtime?.OpenQuantityOf(fromEntrySignal) ?? 0, signalName, fromEntrySignal);
      // [ORDER-QUANTITY-MODE] a negative exit quantity submits nothing and returns null, as measured on a market
      // replay of the platform (ExitLong(-1, "XN", "P1") while long 2: no order, no message, the entry stays open);
      // ExitShort is built the same way (not measured)
      public Order ExitLong(int quantity, string signalName, string fromEntrySignal) =>
         quantity < 0 ? null : _runtime?.ExitLong(this, 0, quantity, signalName, fromEntrySignal);
      // 4-arg version: barsInProgress + qty + signal + fromEntrySignal
      public Order ExitLong(int barsInProgressIndex, int quantity, string signalName, string fromEntrySignal) =>
         quantity < 0 ? null : _runtime?.ExitLong(this, barsInProgressIndex, quantity, signalName, fromEntrySignal);

      public Order ExitShort() => ExitShort((int)DefaultQuantity, "", "");
      public Order ExitShort(int quantity) => ExitShort(quantity, "", "");
      public Order ExitShort(string fromEntrySignal) => ExitShort("", fromEntrySignal);
      public Order ExitShort(string signalName, string fromEntrySignal) =>
         ExitShort(_runtime?.OpenQuantityOf(fromEntrySignal) ?? 0, signalName, fromEntrySignal);
      public Order ExitShort(int quantity, string signalName, string fromEntrySignal) =>
         quantity < 0 ? null : _runtime?.ExitShort(this, 0, quantity, signalName, fromEntrySignal);
      public Order ExitShort(int barsInProgressIndex, int quantity, string signalName, string fromEntrySignal) =>
         quantity < 0 ? null : _runtime?.ExitShort(this, barsInProgressIndex, quantity, signalName, fromEntrySignal);

      /// <summary>[MANAGED-ORDER-EVENTS] every order the strategy submitted, in submission order (none is removed;
      /// filled and cancelled orders keep their final state) - filled by ShimRuntime (ShimManagedOrders.cs).</summary>
      public System.Collections.ObjectModel.Collection<Order> Orders { get; set; } = new System.Collections.ObjectModel.Collection<Order>();

      // Stop-/profit-target attachments
      public void SetStopLoss(double currency) =>
         _runtime?.SetStopLoss(this, "", CalculationMode.Currency, currency, false);

      public void SetStopLoss(CalculationMode mode, double value) =>
         _runtime?.SetStopLoss(this, "", mode, value, false);

      public void SetStopLoss(string fromEntrySignal, CalculationMode mode, double value, bool isSimulatedStop) =>
         _runtime?.SetStopLoss(this, fromEntrySignal, mode, value, isSimulatedStop);

      public void SetProfitTarget(double currency) =>
         _runtime?.SetProfitTarget(this, "", CalculationMode.Currency, currency);

      public void SetProfitTarget(CalculationMode mode, double value) =>
         _runtime?.SetProfitTarget(this, "", mode, value);

      public void SetProfitTarget(string fromEntrySignal, CalculationMode mode, double value) =>
         _runtime?.SetProfitTarget(this, fromEntrySignal, mode, value);

      public void SetProfitTarget(CalculationMode mode, double value, bool isMIT) =>
         _runtime?.SetProfitTarget(this, "", mode, value);

      public void SetProfitTarget(string fromEntrySignal, CalculationMode mode, double value, bool isMIT) =>
         _runtime?.SetProfitTarget(this, fromEntrySignal, mode, value);

      public void SetTrailStop(double currency) =>
         _runtime?.SetTrailStop(this, "", CalculationMode.Currency, currency, false);

      public void SetTrailStop(CalculationMode mode, double value) =>
         _runtime?.SetTrailStop(this, "", mode, value, false);

      public void SetTrailStop(string fromEntrySignal, CalculationMode mode, double value, bool isSimulatedStop) =>
         _runtime?.SetTrailStop(this, fromEntrySignal, mode, value, isSimulatedStop);

      // [PARABOLIC-STOP] the platform's two overloads (reflection on its metadata: no optional parameters); the short
      // one uses acceleration 0.02, maximum 0.2, step 0.02 (measured, see ShimParabolicStop.cs)
      public void SetParabolicStop(CalculationMode mode, double value) =>
         _runtime?.SetParabolicStop(this, "", mode, value, false, 0.02, 0.2, 0.02);

      public void SetParabolicStop(string fromEntrySignal, CalculationMode mode, double value, bool isSimulatedStop,
                                   double acceleration, double accelerationMax, double accelerationStep) =>
         _runtime?.SetParabolicStop(this, fromEntrySignal, mode, value, isSimulatedStop, acceleration,
                                    accelerationMax, accelerationStep);

      // ---- Order management ------------------------------------------------
      public void CancelOrder(Order order) => _runtime?.CancelOrder(this, order);
      public void ChangeOrder(Order order, int quantity, double limitPrice, double stopPrice) =>
         _runtime?.ChangeOrder(this, order, quantity, limitPrice, stopPrice);

      // ---- Unmanaged approach ----------------------------------------------
      public Order SubmitOrderUnmanaged(int selectedBarsInProgress, OrderAction orderAction, OrderType orderType,
                                        int quantity, double limitPrice, double stopPrice,
                                        string oco, string signalName) =>
         _runtime?.SubmitOrderUnmanaged(this, selectedBarsInProgress, orderAction, orderType,
                                       quantity, limitPrice, stopPrice, oco, signalName);

      public Order SubmitOrderUnmanaged(int selectedBarsInProgress, OrderAction orderAction, OrderType orderType,
                                        int quantity) =>
         SubmitOrderUnmanaged(selectedBarsInProgress, orderAction, orderType, quantity, 0, 0, "", "");
      // the platform's 5-, 6- and 7-parameter overloads (reflection: limitPrice, stopPrice, oco); what is left out
      // is passed as in the 4-parameter one
      public Order SubmitOrderUnmanaged(int selectedBarsInProgress, OrderAction orderAction, OrderType orderType,
                                        int quantity, double limitPrice) =>
         SubmitOrderUnmanaged(selectedBarsInProgress, orderAction, orderType, quantity, limitPrice, 0, "", "");
      public Order SubmitOrderUnmanaged(int selectedBarsInProgress, OrderAction orderAction, OrderType orderType,
                                        int quantity, double limitPrice, double stopPrice) =>
         SubmitOrderUnmanaged(selectedBarsInProgress, orderAction, orderType, quantity, limitPrice, stopPrice, "", "");
      public Order SubmitOrderUnmanaged(int selectedBarsInProgress, OrderAction orderAction, OrderType orderType,
                                        int quantity, double limitPrice, double stopPrice, string oco) =>
         SubmitOrderUnmanaged(selectedBarsInProgress, orderAction, orderType, quantity, limitPrice, stopPrice, oco, "");

   }

   public enum StopTargetHandling { PerEntryExecution, ByStrategyPosition }
   public enum OrderFillResolution { Standard, High, ByStrategy }
   public enum RealtimeErrorHandling { StopCancelClose, StopCancelCloseIgnoreRejects, IgnoreAllErrors }
   public enum StartBehavior { WaitUntilFlat, WaitUntilFlatSynchronizeAccount, ImmediatelySubmit, ImmediatelySubmitSynchronizeAccount, AdoptAccountPosition }
   public enum CalculationMode { Currency, Percent, Pips, Price, Ticks }
   public enum ConnectionLossHandling { KeepRunning, Recalculate }
   public enum SetOrderQuantity { Strategy, DefaultQuantity }
}
