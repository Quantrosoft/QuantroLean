// MIT License - Copyright (c) 2026 Quantrosoft Pte. Ltd.
// [MANAGED-ORDER-EVENTS] The order life cycle of the managed approach: the strategy's Orders collection and the
// OnOrderUpdate / OnPositionUpdate events of managed entries, exits and their stop loss / profit target / trailing stop
// orders, as the platform raises them in a backtest on Market Replay (Playback101).
//
// Measured on the platform's Market Replay (NQ 1-minute bars, Calculate.OnBarClose, 08.-10.12.2026, probes OrdersProbe,
// ParaProbe and ParaDefProbe):
//   - Orders holds every order the strategy submitted, in submission order; none is ever removed. Filled and cancelled
//     orders stay with their final state.
//   - A market entry raises Submitted, Accepted, Working and Filled when it fills (all four at the fill).
//   - Its stop loss ("Stop loss", StopMarket) raises Submitted, Accepted and stays Accepted; its profit target
//     ("Profit target", Limit) raises Submitted, Accepted, Working. Both carry FromEntrySignal = the fromEntrySignal of
//     the SetStopLoss / SetProfitTarget call ("L1" for SetStopLoss("L1", ...); "" for the form without a signal name,
//     CloseStrategyProbe2 [BRACKET-FROM-ENTRY]) and one Oco id (32 hex digits) shared by both; the entry order has
//     FromEntrySignal "" and Oco "".
//   - A stop order that moves (parabolic stop) raises ChangePending (old stop price), ChangeSubmitted and Accepted (new
//     stop price).
//   - A stop that fills raises Working, then Filled.
//   - A market exit ("XL1") raises Submitted, Accepted, Working, Filled (FromEntrySignal = the entry). The position's
//     target and stop are then cancelled: target CancelPending, stop CancelPending, stop CancelSubmitted, stop
//     Cancelled, target CancelSubmitted, target Cancelled.
//   - A limit entry raises Submitted, Accepted, Working when submitted; one the strategy does not submit again is
//     cancelled on the next bar: CancelPending, CancelSubmitted, Cancelled.
//   - An entry that fills (TickRoundProbe, SyncFillProbe 18.12.2026): OnOrderUpdate(Filled) while the strategy's
//     Position still shows the state before the fill, then its stop loss / profit target Submitted, Accepted (target
//     Working) with Position already updated, then OnExecutionUpdate, then OnPositionUpdate.
//   - Two stops of one direction that fill on one tick (TickRoundProbe): each fill runs through completely before the
//     next - OnOrderUpdate(Filled) with the position before it, OnExecutionUpdate (AllTrades one more), OnPositionUpdate.
//     [MANAGED-EXIT-ORDER] A market exit and the exit on session close likewise: the exit order's Submitted to Filled
//     and the cancelled stop / target (OrdersProbe: Filled, then the cancels) before the execution. OnPositionUpdate
//     comes also when only the quantity changes (Long 1 -> Long 2 at a second entry, Long 2 -> Long 1 at a stop).
//   - A profit target that fills (SyncFillProbe): Filled with the position before it, the stop CancelPending,
//     CancelSubmitted, Cancelled, then the execution (Flat, AllTrades one more).
//   - [DEFAULT-ORDER-NAMES] Market orders without a signal name (OrderNameProbe, SyncFillProbe): EnterLong 'Buy',
//     EnterShort 'Sell short', ExitLong 'Sell', ExitShort 'Buy to cover', FromEntrySignal ''; a reversal is
//     'Close position' and then the entry. An unnamed entry keeps the shim's internal label as SignalName.
// Not measured yet: the name of the exit on session close (no session-close exit in the replay). Not built: order
// events of managed exit stop / limit orders (ExitLongStopMarket, ExitShortLimit, ...) - the platform raises
// Submitted .. Filled under the order's name, the shim only the execution. Which orders the platform ignores
// (Internal Order Handling Rules): ManagedOrderRules.
using System;
using System.Collections.Generic;
using NinjaTrader.Cbi;
using NinjaTrader.NinjaScript;

namespace QuantroLean.NinjaShim
{
   public partial class ShimRuntime
   {
      /// <summary>[MANAGED-ORDER-EVENTS] true: orders of the managed approach go into the strategy's Orders collection
      /// and raise OnOrderUpdate / OnPositionUpdate as on the platform. The host sets it for a managed strategy.</summary>
      public bool ManagedOrderEvents { get; set; }

      /// <summary>[MANAGED-ORDER-RULES] True (with ManagedOrderEvents): orders of the managed approach follow the
      /// platform's Internal Order Handling Rules. Measured on the platform's market replay (OrderRulesProbe, 16 cases
      /// run twice, MNQ 1 min, 01.12.2026, version 8.1.9.3), and they hold across signal names:
      ///   - A priced entry (limit, stop, market-if-touched) against an open position is ignored while a Set order
      ///     (SetStopLoss, SetProfitTarget, ...) or a priced exit of that position works; the call returns null and
      ///     raises no order event. With nothing working it reverses the position. Market entries always reverse, also
      ///     the second of two on both sides in one call.
      ///   - While flat, a priced entry is ignored while a priced entry of the other direction works (no breakout
      ///     bracket from two stop entries).
      ///   - A priced exit is ignored while a Set order of the position works.
      ///   - An entry that fills while a priced entry of the other direction works cancels that entry, after its own
      ///     Filled and before its execution, and gets no Set orders.
      ///   - An unnamed EnterLongLimit is named "Buy", as the market entry; a resting stop entry is Accepted, not
      ///     Working (Working comes with its fill, as measured for the stop of SetStopLoss).
      /// Before, the shim filled all of them: a strategy with a stop, a target and entries on both sides reversed
      /// where the platform stays in its trade. Market-if-touched entries are taken as the other priced entries (not
      /// measured). Not built: a reversing priced entry closes the position with a "Close position" order of its own
      /// type and price, submitted with it (the shim closes at the entry's fill, at its price); a Set method called on
      /// an open position while an entry of the other direction works (ignored by the documentation, not measured).
      /// False (default): orders work as before.</summary>
      public bool ManagedOrderRules { get; set; }
      public int ManagedEntriesIgnored { get; private set; }
      public int ManagedExitsIgnored { get; private set; }
      public int ManagedEntriesCancelledByFill { get; private set; }
      private readonly HashSet<object> _orderRulesLogged = new();

      private bool OrderRulesOn => ManagedOrderRules && ManagedOrderEvents;
      private bool SetOrderWorks(ShimPosition p) => HasStop(p) || HasTarget(p);

      private static bool SetsAnOrder(PendingProtection p) => p.SlSet || p.TpSet || p.TrailSet || p.ParaSet;

      /// <summary>The platform writes one line, at the first ignored order of a strategy.</summary>
      private void LogIgnoredOrder(NinjaScriptBase from, string what)
      {
         if (_orderRulesLogged.Add(from))
            WriteLine?.Invoke($"[SHIM][MANAGED-ORDER-RULES] {from.Name}: {what} at {Now:yyyy-MM-dd HH:mm:ss} is ignored "
                              + "(Internal Order Handling Rules); later ones are not logged");
      }

      /// <summary>Whether the rules ignore a new priced entry of this direction.</summary>
      private bool PricedEntryIgnored(NinjaScriptBase from, bool isLong)
      {
         if (!OrderRulesOn) return false;
         bool flat = true, ignored = false;
         foreach (var p in _openPositions.Values)
         {
            flat = false;
            if (p.IsLong != isLong && (SetOrderWorks(p) || !double.IsNaN(p.OrderStopPx) || !double.IsNaN(p.OrderLimitPx)))
               ignored = true;
         }
         foreach (var e in _pendingEntries)   // a market entry that has not filled yet: its position is about to open
         {
            flat = false;
            if (e.IsLong != isLong && (SetsAnOrder(_allProtection) || e.HasProtection && SetsAnOrder(e.Protection)))
               ignored = true;
         }
         if (flat) ignored = OppositePricedEntryWorks(isLong);
         if (!ignored) return false;
         ManagedEntriesIgnored++;
         LogIgnoredOrder(from, isLong ? "a priced long entry" : "a priced short entry");
         return true;
      }

      /// <summary>Whether the rules ignore a priced exit of this position's direction.</summary>
      private bool PricedExitIgnored(NinjaScriptBase from, bool exitsLong, string fromEntrySignal)
      {
         if (!OrderRulesOn) return false;
         foreach (var p in _openPositions.Values)
            if (p.IsLong == exitsLong && (string.IsNullOrEmpty(fromEntrySignal) || p.SignalName == fromEntrySignal)
                && SetOrderWorks(p))
            {
               ManagedExitsIgnored++;
               LogIgnoredOrder(from, exitsLong ? "a priced exit of a long" : "a priced exit of a short");
               return true;
            }
         return false;
      }

      private bool OppositePricedEntryWorks(bool isLong)
      {
         foreach (var w in _pendingLimits)
            if (!w.RaiseOrderEvents && w.IsLong != isLong) return true;
         return false;
      }

      /// <summary>An entry of this direction has filled: the priced entries of the other direction are cancelled.</summary>
      private void CancelOppositePricedEntries(bool isLong)
      {
         foreach (var w in _pendingLimits.ToArray())   // [ORDER-SCAN-SNAPSHOT]
         {
            if (w.RaiseOrderEvents || w.IsLong == isLong || !_pendingLimits.Remove(w)) continue;
            ManagedEntriesCancelledByFill++;
            LimitJournal("cancel", Now, w.IsLong, w.LimitPrice, w.SignalName, "an entry of the other direction filled");
            CancelPriceOrder(w.Owner, w.NtOrder, raiseOrderEvents: false);
         }
      }

      private static readonly OrderState[] SubmitToWorking = { OrderState.Submitted, OrderState.Accepted, OrderState.Working };
      private static readonly OrderState[] SubmitToAccepted = { OrderState.Submitted, OrderState.Accepted };
      private static readonly OrderState[] CancelSequence =
         { OrderState.CancelPending, OrderState.CancelSubmitted, OrderState.Cancelled };

      private NinjaTrader.NinjaScript.Strategies.Strategy StrategyOf(NinjaScriptBase owner)
      {
         if (owner is NinjaTrader.NinjaScript.Strategies.Strategy s) return s;
         foreach (var ns in _hosted)
            if (ns is NinjaTrader.NinjaScript.Strategies.Strategy h) return h;
         return null;
      }

      /// <summary>Put an order into the strategy's Orders collection (once), with an id and its submission time.</summary>
      private void TrackOrder(NinjaScriptBase owner, Order o)
      {
         if (o == null) return;
         var strat = StrategyOf(owner);
         if (strat == null) return;
         if (string.IsNullOrEmpty(o.OrderId)) o.OrderId = Guid.NewGuid().ToString("N");
         if (o.Time == default) o.Time = ScriptTime(Now);
         if (o.Instrument == null) o.Instrument = DefaultInstrument;
         if (o.Account == null) o.Account = strat.Account;
         if (o.FromEntrySignal == null) o.FromEntrySignal = "";
         if (o.Oco == null) o.Oco = "";
         if (!strat.Orders.Contains(o)) strat.Orders.Add(o);
      }

      private void FireStates(NinjaScriptBase owner, Order o, OrderState[] states)
      {
         foreach (var st in states) FireOrderUpdate(owner, o, st, o.AverageFillPrice, o.Filled);
      }

      /// <summary>A managed market entry was submitted: into Orders (its events come when it fills).</summary>
      private void ManagedEntrySubmitted(NinjaScriptBase owner, Order o)
      {
         if (!ManagedOrderEvents || o == null) return;
         o.OrderType = OrderType.Market;
         o.OrderState = OrderState.Initialized;
         TrackOrder(owner, o);
      }

      /// <summary>A managed limit / stop / MIT entry was submitted: into Orders, Submitted and Accepted (the caller
      /// raises Working).</summary>
      private void ManagedPriceEntrySubmitted(NinjaScriptBase owner, Order o)
      {
         if (!ManagedOrderEvents || o == null) return;
         TrackOrder(owner, o);
         FireStates(owner, o, SubmitToAccepted);
      }

      /// <summary>A managed entry filled: a market entry raises Submitted, Accepted, Working, then every entry Filled.</summary>
      private void ManagedEntryFilled(NinjaScriptBase owner, Order o, double fillPx, int qty)
      {
         if (!ManagedOrderEvents || o == null) return;
         TrackOrder(owner, o);
         if (o.OrderType == OrderType.Market) FireStates(owner, o, SubmitToWorking);
         else if (OrderRulesOn && o.OrderType == OrderType.StopMarket) FireOrderUpdate(owner, o, OrderState.Working, 0, 0);
         FireOrderUpdate(owner, o, OrderState.Filled, fillPx, qty);
      }

      private string ManagedStopName(ShimPosition pos)
         => pos.ParabolicActive ? "Parabolic stop" : !double.IsNaN(pos.TrailDistance) ? "Trail stop" : "Stop loss";

      private bool HasStop(ShimPosition pos) => Math.Abs(pos.StopLossPx) < FAR_PRICE / 2;
      private bool HasTarget(ShimPosition pos) => Math.Abs(pos.TakeProfitPx) < FAR_PRICE / 2;

      private double OrderPx(double px)
      {
         double ts = DefaultInstrument?.MasterInstrument?.TickSize ?? 0;
         return ts > 0 ? Math.Round(px / ts, MidpointRounding.AwayFromZero) * ts : px;
      }

      /// <summary>The stop loss / profit target orders of a position that just opened, or that got a stop or target
      /// while it was open: Submitted, Accepted (and Working for the target).</summary>
      private void ManagedLegsSubmit(ShimPosition pos)
      {
         if (!ManagedOrderEvents || pos.RaiseOrderEvents) return;
         bool wantStop = HasStop(pos) && pos.MStopLeg == null;
         bool wantTarget = HasTarget(pos) && pos.MTargetLeg == null;
         if (!wantStop && !wantTarget) return;
         string oco = pos.MStopLeg?.Oco ?? pos.MTargetLeg?.Oco ?? Guid.NewGuid().ToString("N");
         var exitAction = pos.IsLong ? OrderAction.Sell : OrderAction.BuyToCover;
         if (wantStop)
         {
            pos.MStopLeg = new Order
            {
               Name = ManagedStopName(pos), SignalName = ManagedStopName(pos), OrderType = OrderType.StopMarket,
               OrderAction = exitAction, Quantity = pos.Quantity, StopPrice = OrderPx(pos.StopLossPx),
               FromEntrySignal = pos.StopFromSignal ?? "", Oco = oco,   // [BRACKET-FROM-ENTRY]
            };
            TrackOrder(pos.Owner, pos.MStopLeg);
            FireStates(pos.Owner, pos.MStopLeg, SubmitToAccepted);
         }
         if (wantTarget)
         {
            pos.MTargetLeg = new Order
            {
               Name = "Profit target", SignalName = "Profit target", OrderType = OrderType.Limit,
               OrderAction = exitAction, Quantity = pos.Quantity, LimitPrice = OrderPx(pos.TakeProfitPx),
               FromEntrySignal = pos.TargetFromSignal ?? "", Oco = oco,   // [BRACKET-FROM-ENTRY]
            };
            TrackOrder(pos.Owner, pos.MTargetLeg);
            FireStates(pos.Owner, pos.MTargetLeg, SubmitToWorking);
         }
      }

      /// <summary>Bring the stop loss / profit target orders of the open positions to their current levels: a moved
      /// level raises ChangePending (old price), ChangeSubmitted and Accepted (new price; a target Working again), a
      /// new one is submitted, a removed one cancelled.</summary>
      private void SyncManagedLegs()
      {
         if (!ManagedOrderEvents || _openPositions.Count == 0) return;
         foreach (var pos in new List<ShimPosition>(_openPositions.Values)) SyncManagedLegs(pos);
      }

      private void SyncManagedLegs(ShimPosition pos)
      {
         if (!ManagedOrderEvents || pos.RaiseOrderEvents) return;
         if (pos.MStopLeg != null)
         {
            if (!HasStop(pos)) { CancelLeg(pos.Owner, pos.MStopLeg); pos.MStopLeg = null; }
            else
            {
               double px = OrderPx(pos.StopLossPx);
               if (Math.Abs(px - pos.MStopLeg.StopPrice) > TickSizeEpsilon)
               {
                  FireOrderUpdate(pos.Owner, pos.MStopLeg, OrderState.ChangePending, 0, 0);
                  pos.MStopLeg.StopPrice = px;
                  FireOrderUpdate(pos.Owner, pos.MStopLeg, OrderState.ChangeSubmitted, 0, 0);
                  FireOrderUpdate(pos.Owner, pos.MStopLeg, OrderState.Accepted, 0, 0);
               }
            }
         }
         if (pos.MTargetLeg != null)
         {
            if (!HasTarget(pos)) { CancelLeg(pos.Owner, pos.MTargetLeg); pos.MTargetLeg = null; }
            else
            {
               double px = OrderPx(pos.TakeProfitPx);
               if (Math.Abs(px - pos.MTargetLeg.LimitPrice) > TickSizeEpsilon)
               {
                  FireOrderUpdate(pos.Owner, pos.MTargetLeg, OrderState.ChangePending, 0, 0);
                  pos.MTargetLeg.LimitPrice = px;
                  FireOrderUpdate(pos.Owner, pos.MTargetLeg, OrderState.ChangeSubmitted, 0, 0);
                  FireOrderUpdate(pos.Owner, pos.MTargetLeg, OrderState.Accepted, 0, 0);
                  FireOrderUpdate(pos.Owner, pos.MTargetLeg, OrderState.Working, 0, 0);
               }
            }
         }
         ManagedLegsSubmit(pos);
      }

      private void CancelLeg(NinjaScriptBase owner, Order leg)
      {
         if (leg == null || Order.IsTerminalState(leg.OrderState)) return;
         FireStates(owner, leg, CancelSequence);
      }

      /// <summary>A strategy's market exit of a managed position (ExitLong, ExitShort, a reversal's close, the exit on
      /// session close): into Orders, Submitted, Accepted, Working, Filled.</summary>
      private void ManagedExitOrderFilled(NinjaScriptBase owner, Order exitOrder, double px, int qty)
      {
         if (!ManagedOrderEvents || exitOrder == null) return;
         exitOrder.OrderType = OrderType.Market;
         TrackOrder(owner, exitOrder);
         FireStates(owner, exitOrder, SubmitToWorking);
         FireOrderUpdate(owner, exitOrder, OrderState.Filled, px, qty);
      }

      /// <summary>ExitLong / ExitShort (and a reversal's "Close position") of a managed position the ledger has just
      /// booked: the exit order's events, the execution on it, the position's stop / target orders cancelled when it
      /// closed completely, then the position event. Returns the strategy's exit order.</summary>
      private Order ManagedMarketExit(NinjaScriptBase from, ShimPosition pos, bool exitsLong, string sig, string fes,
                                      int closeQty, double px, bool closedAll, ShimTrade trade, string tradeExitName)
      {
         var exitOrder = new Order
         {
            OrderAction = exitsLong ? OrderAction.Sell : OrderAction.BuyToCover,
            Quantity = closeQty, SignalName = sig, Name = tradeExitName, FromEntrySignal = fes ?? "",   // [DEFAULT-ORDER-NAMES]
         };
         // [MANAGED-EXIT-ORDER] the exit order's events and the cancelled stop / target with the position before the
         // exit, then the position fields, the trade in SystemPerformance, the execution, the position event
         ManagedExitOrderFilled(from, exitOrder, px, closeQty);
         if (closedAll) ManagedLegsCancelled(pos);
         else
         {
            // [PARTIAL-EXIT] the stop / target orders of the rest keep working with the rest's quantity
            if (pos.MStopLeg != null) pos.MStopLeg.Quantity = pos.Quantity;
            if (pos.MTargetLeg != null) pos.MTargetLeg.Quantity = pos.Quantity;
         }
         bool mpChanged = SyncHostedPositionFields(out int net, out double lastEntry, out var newMp) | _syncNetChanged;
         if (trade != null) AppendStrategyTrade(trade, tradeExitName);
         if (ExecutionsFromLedger)
            RaiseLedgerFill(from, isEntry: false, signal: null, fromSignal: fes ?? "", exitSignal: tradeExitName,
                            isLong: exitsLong, qty: closeQty, price: px, tsUtc: Now, order: exitOrder);
         if (mpChanged) RaiseHostedPositionUpdates(net, lastEntry, newMp);
         return exitOrder;
      }

      /// <summary>The stop loss / profit target order whose level closed the position fills: a stop Working, then
      /// Filled; a target Filled.</summary>
      private void ManagedLegFilled(ShimPosition pos, string reason, double px)
      {
         if (!ManagedOrderEvents || pos.RaiseOrderEvents) return;
         if (reason == "SL" && pos.MStopLeg != null)
         {
            pos.MStopLeg.StopPrice = OrderPx(pos.StopLossPx);   // a trailing stop may have moved on this tick
            FireOrderUpdate(pos.Owner, pos.MStopLeg, OrderState.Working, 0, 0);
            FireOrderUpdate(pos.Owner, pos.MStopLeg, OrderState.Filled, px, pos.Quantity);
         }
         else if (reason == "TP" && pos.MTargetLeg != null)
            FireOrderUpdate(pos.Owner, pos.MTargetLeg, OrderState.Filled, px, pos.Quantity);
      }

      /// <summary>The position closed: its stop loss / profit target orders that did not fill are cancelled, in the
      /// platform's order (target CancelPending, stop CancelPending, stop CancelSubmitted, stop Cancelled, target
      /// CancelSubmitted, target Cancelled).</summary>
      private void ManagedLegsCancelled(ShimPosition pos)
      {
         if (!ManagedOrderEvents || pos.RaiseOrderEvents) return;
         var stop = pos.MStopLeg != null && !Order.IsTerminalState(pos.MStopLeg.OrderState) ? pos.MStopLeg : null;
         var target = pos.MTargetLeg != null && !Order.IsTerminalState(pos.MTargetLeg.OrderState) ? pos.MTargetLeg : null;
         pos.MStopLeg = null; pos.MTargetLeg = null;
         if (target != null) FireOrderUpdate(pos.Owner, target, OrderState.CancelPending, 0, 0);
         if (stop != null) FireStates(pos.Owner, stop, CancelSequence);
         if (target != null)
         {
            FireOrderUpdate(pos.Owner, target, OrderState.CancelSubmitted, 0, 0);
            FireOrderUpdate(pos.Owner, target, OrderState.Cancelled, 0, 0);
         }
      }

      /// <summary>[CLOSE-STRATEGY] CloseStrategy cancels a position's stop loss / profit target orders in another
      /// order than a closing position (measured, CloseStrategyProbe2, per position in entry order): stop
      /// CancelPending, target CancelPending, target CancelSubmitted, target Cancelled, stop CancelSubmitted, stop
      /// Cancelled.</summary>
      private void ManagedLegsCancelledByClose(ShimPosition pos)
      {
         if (!ManagedOrderEvents || pos.RaiseOrderEvents) { pos.MStopLeg = null; pos.MTargetLeg = null; return; }
         var stop = pos.MStopLeg != null && !Order.IsTerminalState(pos.MStopLeg.OrderState) ? pos.MStopLeg : null;
         var target = pos.MTargetLeg != null && !Order.IsTerminalState(pos.MTargetLeg.OrderState) ? pos.MTargetLeg : null;
         pos.MStopLeg = null; pos.MTargetLeg = null;
         if (stop != null) FireOrderUpdate(pos.Owner, stop, OrderState.CancelPending, 0, 0);
         if (target != null) FireStates(pos.Owner, target, CancelSequence);
         if (stop != null)
         {
            FireOrderUpdate(pos.Owner, stop, OrderState.CancelSubmitted, 0, 0);
            FireOrderUpdate(pos.Owner, stop, OrderState.Cancelled, 0, 0);
         }
      }

      /// <summary>A managed price order (limit / stop / MIT entry) is cancelled: CancelPending, CancelSubmitted,
      /// Cancelled (only Cancelled without managed order events, as before).</summary>
      private void CancelPriceOrder(NinjaScriptBase owner, Order o, bool raiseOrderEvents)
      {
         if (ManagedOrderEvents && !raiseOrderEvents) FireStates(owner, o, CancelSequence);
         else FireOrderUpdate(owner, o, OrderState.Cancelled, 0, 0);
      }

      /// <summary>Whether position events fire: the unmanaged life cycle, or managed order events.</summary>
      private bool PositionEventsOn => _unmanagedLifecycleActive || UnmanagedNt8Events || ManagedOrderEvents;
   }
}
