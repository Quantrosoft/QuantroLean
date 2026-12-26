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
using System.Collections.Generic;
using NinjaTrader.Cbi;
using NinjaTrader.Data;
using NinjaTrader.NinjaScript;

namespace QuantroLean.NinjaShim
{
   /// <summary>
   /// A simple tick record fed into ShimRuntime.PumpTick().
   /// </summary>
   public sealed class ShimTick
   {
      public DateTime Ts;
      public double   Price;
      public double   Bid;
      public double   Ask;
      public long     Volume;

      public bool     IsLast = true;

      // [LIMIT-QUEUE] the sizes shown at the best bid / ask with this tick's book (a quote row of data written with every
      // L1 event and its size); -1 = the source carries none (the queue keeps the last known ones)
      public long     BidSize = -1;
      public long     AskSize = -1;
   }

   /// <summary>[LIMIT-QUEUE 22.12.2026] a resting limit's place in the queue at its level, as ShimRuntime.QueueFilled moves
   /// it: the level the queue belongs to (NaN = none yet; another level = a changed order, which the platform queues
   /// anew), the size ahead fixed at the first touch (-1 = not touched yet), the volume traded at the level and the price
   /// of the latest trade since the order works at that level (NaN = none yet), and the size the own side last showed at
   /// the level (-1 = not yet). Taken unchanged from the NinjaShim of the QuantroTrader port, where the rule was measured
   /// against the platform's market replay (see ShimRuntime.LimitQueue).</summary>
   public sealed class LimitQueue
   {
      public double Level = double.NaN;
      public long   Ahead = -1;
      public long   Traded;
      public double LastTrade = double.NaN;
      public long   SizeAtL = -1;
   }

   /// <summary>
   /// One open position tracked by ShimRuntime. Mirrors NT8's position
   /// state at a minimal level — entry price/ts, SL/TP, qty.
   /// </summary>
   public sealed class ShimPosition
   {
      public string SignalName;
      public DateTime EntryTs;
      public double   EntryPrice;
      public int      Quantity;
      public bool     IsLong;        // true=Long, false=Short
      public int      EntryBarIdx;
      public int      EntryBip;      // [TRADE-EXECUTIONS] data series the entry order was submitted to
      // [LIMIT-QUEUE] the target's place in the queue at its level (ShimRuntime.Nt8LimitQueue)
      public readonly LimitQueue Queue = new LimitQueue();
      /// <summary>[TRADE-MAE-MFE] highest / lowest trade price since the entry (NaN before the first trade tick
      /// after the fill; the entry price counts as well).</summary>
      public double   MaxPx = double.NaN, MinPx = double.NaN;
      public double   StopLossPx;
      public double   TakeProfitPx;

      public NinjaTrader.Cbi.Order EntryOrder;
      public NinjaTrader.Cbi.Order StopOrder;
      public NinjaTrader.Cbi.Order TargetOrder;
      /// <summary>[MANAGED-ORDER-EVENTS] the stop loss / trailing / parabolic stop and the profit target order of a
      /// managed position (ShimManagedOrders.cs); null when it has none or managed order events are off.</summary>
      public NinjaTrader.Cbi.Order MStopLeg, MTargetLeg;
      /// <summary>[BRACKET-FROM-ENTRY] the fromEntrySignal of the SetStopLoss / SetTrailStop / SetParabolicStop and
      /// of the SetProfitTarget call that gave this position its stop and target: "" for the form without a signal
      /// name. The platform puts it into the orders' FromEntrySignal (measured: "L1" for SetStopLoss("L1", ...) in
      /// OrdersProbe, "" for SetStopLoss(CalculationMode.Ticks, 400) in CloseStrategyProbe2).</summary>
      public string StopFromSignal = "", TargetFromSignal = "";
      /// <summary>[PARABOLIC-STOP] the stop follows a parabolic SAR (SetParabolicStop): its unrounded value, the
      /// extreme price, the acceleration with its maximum and step, and whether the step at the fill is still due
      /// (ShimParabolicStop.cs).</summary>
      public bool ParabolicActive;
      public double ParaSar, ParaXp, ParaAf, ParaAMax, ParaAStep;
      public bool ParaFirstStepDue;
      public NinjaScriptBase Owner;
      public bool RaiseOrderEvents;

      public DateTime StopActiveTs;
      public DateTime TargetActiveTs;
      public double   PendingStopPx = double.NaN;
      public DateTime PendingStopActiveTs;
      public double   PendingTargetPx = double.NaN;
      public DateTime PendingTargetActiveTs;
      public DateTime StopTriggerTs = DateTime.MinValue;
      /// <summary>[STOP-FILL-TRADED] the trigger price of the last event this position's stop was checked on
      /// (NaN before the first: the entry price stands in).</summary>
      public double   LastTrigPx = double.NaN;
      public NinjaTrader.Cbi.Order PendingExitOrder;

      /// <summary>SetTrailStop: the stop follows the price at this distance (NaN = no trailing stop).</summary>
      public double TrailDistance = double.NaN;
      /// <summary>Exit orders at a price of the managed approach (ExitLongStopMarket, ExitLongLimit, ...): their level
      /// (NaN = none), the primary bar they were (re)submitted on and whether they live until cancelled - otherwise
      /// NT8 cancels them when the strategy does not submit them again on the next bar.</summary>
      public double OrderStopPx = double.NaN, OrderLimitPx = double.NaN;
      public int OrderStopBar, OrderLimitBar;
      public bool OrderStopLive, OrderLimitLive;
   }

   /// <summary>
   /// One completed trade — entry + exit recorded by ShimRuntime.
   /// </summary>
   public sealed class ShimTrade
   {
      public int      Idx;
      public string   SignalName;
      public DateTime EntryTs;
      public double   EntryPrice;
      public DateTime ExitTs;
      public double   ExitPrice;
      public int      Quantity;
      public bool     IsLong;
      public int      EntryBarIdx;   // [BARINDEX] primary-bar index at entry
      public int      ExitBarIdx;    // [BARINDEX] primary-bar index at exit
      public int      EntryBip;      // [TRADE-EXECUTIONS] data series of the entry order
      public int      ExitBip;       // [TRADE-EXECUTIONS] data series of the exit order
      public double   MaxPx = double.NaN, MinPx = double.NaN;   // [TRADE-MAE-MFE] see ShimPosition
      public string   ExitReason;    // "SL", "TP", "EmergencyClose", "EndOfData"
      /// <summary>[COMMISSION] round-turn commission of THIS trade in account currency
      /// (0 unless ShimRuntime.CommissionPerSide is set). Every consumer that turns
      /// points into money subtracts it - the trade carries its own cost.</summary>
      public double   Commission;
   }

   public interface IShimOrderRouter
   {
      void MarketLong(int qty, string signalName);

      /// <summary>Submit a market SELL for `qty` contracts.</summary>
      void MarketShort(int qty, string signalName);

      /// <summary>Close an open long position via market SELL.
      /// `fromSignal` matches the entry signal name; `exitSignal` carries
      /// the reason ("SL"/"TP"/"EmergencyClose"/"exit") for the log.</summary>
      void ExitLong(int qty, string exitSignal, string fromSignal);

      /// <summary>Close an open short via market BUY-to-cover.</summary>
      void ExitShort(int qty, string exitSignal, string fromSignal);

      void LimitEntryFilled(int qty, bool isLong, string signalName) { }
   }

   public partial class ShimRuntime
   {
      private readonly List<NinjaScriptBase> _hosted = new();
      private readonly Dictionary<string, ShimPosition> _openPositions = new();

      private struct PendingProtection {
         public double SlValue, TpValue, TrailValue;
         public NinjaTrader.NinjaScript.Strategies.CalculationMode SlMode, TpMode, TrailMode;
         public bool SlSet, TpSet, TrailSet;
         // [PARABOLIC-STOP] SetParabolicStop: start offset and the acceleration, its maximum and step
         public double ParaValue, ParaA0, ParaAMax, ParaAStep;
         public NinjaTrader.NinjaScript.Strategies.CalculationMode ParaMode;
         public bool ParaSet;
      }
      // NT8: SetStopLoss / SetProfitTarget / SetTrailStop with a signal name apply to every entry of that name, without
      // one to every entry; the values stay until they are set again (they are not used up by an entry).
      private readonly Dictionary<string, PendingProtection> _pendingProtection = new();
      private PendingProtection _allProtection;
      public readonly List<ShimTrade> TradeLedger = new();

      public double OpenFloatingPoints(double lastPrice)
      {
         double pts = 0;
         foreach (var kv in _openPositions)
         {
            var p = kv.Value;
            pts += (lastPrice - p.EntryPrice) * (p.IsLong ? 1.0 : -1.0) * p.Quantity;
         }
         return pts;
      }

      public double OpenFloatingPointsAtExit()
      {
         double pts = 0;
         foreach (var kv in _openPositions)
         {
            var p = kv.Value;
            pts += (FillPx(!p.IsLong) - p.EntryPrice) * (p.IsLong ? 1.0 : -1.0) * p.Quantity;
         }
         return pts;
      }

      /// <summary>Number of currently open shim positions.</summary>
      public int OpenPositionCount => _openPositions.Count;
      public int WorkingOrderCount => _pendingLimits.Count;   // [EXIT-CANCELS-ORDERS] entry limits / stops / MITs

      private sealed class PendingEntry
      {
         public string SignalName;
         public int    Bip;           // [TRADE-EXECUTIONS]
         public bool   IsLong;
         public int    Quantity;
         public PendingProtection Protection;
         public bool   HasProtection;
         public DateTime SubmitTs;
         public DateTime ActiveTs;      // [NT8-SECOND-GRID] working from here on (= SubmitTs when off)
         public double SubmitBid;
         public double SubmitAsk;
         public double SubmitPrice;
         // the second grid's book of the batch the entry was submitted in (GridBid/GridAsk at the submit; 0 when the
         // grid is off) - see Nt8SecondGridEntryAtGridBook
         public double SubmitGridBid;
         public double SubmitGridAsk;

         public NinjaTrader.Cbi.Order NtOrder;
         public NinjaScriptBase Owner;
         public bool RaiseOrderEvents;
         public bool HeldFromPause;   // [PAUSE-QUOTES] submitted on a pause row: fills at the first session trade
      }
      private readonly Queue<PendingEntry> _pendingEntries = new();
      private PendingEntry _lastEnqueuedEntry;

      /// <summary>Signed quantity of the market entries that are submitted (the router already has them) but
      /// not yet filled shim-side - they fill on a later tick (FinalisePendingEntries). A host that mirrors the
      /// orders compares its engine position against the strategy's Position plus this.</summary>
      internal int PendingEntryNetQuantity
      {
         get
         {
            int net = 0;
            foreach (var e in _pendingEntries) net += e.IsLong ? e.Quantity : -e.Quantity;
            return net;
         }
      }

      private sealed class PendingLimit
      {
         public string SignalName;
         public int    Bip;           // [TRADE-EXECUTIONS]
         public bool   IsLong;
         public int    Quantity;
         public double LimitPrice;
         public DateTime SubmitTs;
         public DateTime ActiveTs;      // [NT8-SECOND-GRID] working from here on (= SubmitTs when off)
         public NinjaTrader.Cbi.Order NtOrder;
         public NinjaScriptBase Owner;
         public PendingProtection Protection;
         public bool   HasProtection;
         // [NT8-UNMANAGED] true when submitted via SubmitOrderUnmanaged: the
         // strategy holds NtOrder and gets OnOrderUpdate/OnExecutionUpdate on it.
         public bool   RaiseOrderEvents;
         public bool   CheckMarketableNext;
         // [LIMIT-QUEUE] the entry's place in the queue at its limit (Nt8LimitQueue)
         public readonly LimitQueue Queue = new LimitQueue();
         // managed stop entries (EnterLongStopMarket, ...) wait here too: IsStop = triggered by a trade at or beyond
         // LimitPrice (the stop price) and filled at that trade's price
         public bool   IsStop;
         // [STOP-LIMIT-ENTRY] a stop-limit entry waits as a stop (LimitPrice = its stop price) and holds its limit
         // here; NaN for every other order
         public double StopLimitPx = double.NaN;
         // [MIT-ORDERS] market-if-touched entries (EnterLongMIT, ...) wait here as well: a trade at or through
         // LimitPrice (the trigger; below the market for a buy) turns the order into a market order (TriggerMit)
         public bool   IsMit;
         // the managed approach: the signal name the strategy gave (empty = the default entry of its direction), the
         // primary bar of the last (re)submission and whether the order lives until cancelled
         public string RequestedSignal;
         public int    SubmitBar;
         public bool   LiveUntilCancelled = true;
         // [LIMIT-FILL-TRADED] the price of the last event this limit was checked against (NaN before the first)
         public double LastEventPx = double.NaN;
      }
      private readonly List<PendingLimit> _pendingLimits = new();
      private readonly HashSet<string> _limitOrigin = new();

      public NinjaTrader.Cbi.Instrument DefaultInstrument
      {
         get => _defaultInstrument;
         set
         {
            _defaultInstrument = value;
            NinjaTrader.Cbi.Instrument.HostDefault = value;
         }
      }
      private NinjaTrader.Cbi.Instrument _defaultInstrument;

      /// <summary>When set, the market orders of the strategy's entries and exits go to this router
      /// (stop loss and profit target included: the shim checks them tick by tick and exits at
      /// market), so a host can mirror them as engine orders. ShimPosition and TradeLedger are
      /// kept either way.</summary>
      public IShimOrderRouter OrderRouter { get; set; }

      /// <summary>[MIRROR-FILLS] The price of the fill the shim hands to OrderRouter in the call that follows: the
      /// price the trade ledger booked (an exit, a limit entry), or, for a market entry (routed when it is submitted),
      /// the price FinalisePendingEntries will book (EntryFillPrice; NaN when a later tick decides it). A host that
      /// books its engine's fills at the strategy's prices takes it in the router call (TakeRoutedFillPrice).</summary>
      public double RoutedFillPrice { get; private set; } = double.NaN;

      /// <summary>[MIRROR-FILLS] RoutedFillPrice, reset to NaN, so a router call without a price set before it shows
      /// as NaN instead of the price of the call before.</summary>
      public double TakeRoutedFillPrice()
      {
         double price = RoutedFillPrice;
         RoutedFillPrice = double.NaN;
         return price;
      }

      // ---- Bar consolidator ----------------------------------------------
      private BarStream _barStream;

      public int SessionAdvances => _barStream?.SessionAdvances ?? -1;

      public NinjaTrader.Data.Bars PrimaryBars => _bars;

      public NinjaTrader.Data.Bars SignalBars
         => _secondaries.Count > 0 ? _secondaries[0].bars : _bars;

      private NinjaTrader.Data.Bars _bars;

      private readonly List<(NinjaTrader.Data.Bars bars, BarStream stream)> _secondaries = new();

      public IReadOnlyList<NinjaTrader.NinjaScript.Indicators.Indicator> HostedIndicators
         => _indicators;

      // ---- Per-series observer events -----------------------------------------------------------------------
      // For code outside the shim that has to follow every tick and every bar close of a bar series, e.g. an
      // order-flow indicator that accumulates the prints of the forming bar and rolls them at its close. Raised
      // per series (0 = primary, 1.. = AddDataSeries order), in this order for every tick:
      //   1. SeriesBarClosed      for each bar the tick closes, at the start of that close - BEFORE the hosted
      //                           strategies see the closed bar; closedIdx = the closed bar's index in `series`
      //                           (Count - 1, or Count - 2 when the forming slot is already open on the series);
      //   2. SeriesTickConsolidated once, after the series consolidated the tick (all closes done) and BEFORE the
      //                           strategies' per-tick (forming bar) call; anyBarClosed = the tick closed a bar;
      //   3. SeriesTickDispatched once, after every dispatch of the tick on that series - the print then belongs to
      //                           the bar that is forming now.
      // The primary series runs 1-3 before the first secondary series.

      /// <summary>See the order above. Arguments: series index, the series, closed bar index, close time (UTC).</summary>
      public event Action<int, NinjaTrader.Data.Bars, int, DateTime> SeriesBarClosed;

      /// <summary>See the order above. Arguments: series index, the tick, whether the tick closed a bar of that series.</summary>
      public event Action<int, ShimTick, bool> SeriesTickConsolidated;

      /// <summary>See the order above. Arguments: series index, the tick.</summary>
      public event Action<int, ShimTick> SeriesTickDispatched;

      /// <summary>Raised once per priced tick at the very end of its processing: after every series consolidated and
      /// dispatched it, after the hosted scripts were set back to the primary series and the primary bars' first-bar-
      /// of-session flag was set for the bar that is forming. For code outside the shim that has to see the tick once
      /// the bars have taken it, e.g. an indicator that accumulates the prints of the forming bar in OnMarketData.</summary>
      public event Action<ShimTick> TickCompleted;

      private void RaiseSeriesBarClosed(int seriesIdx, NinjaTrader.Data.Bars series, DateTime closeTimeUtc)
      {
         var h = SeriesBarClosed;
         if (h == null) return;
         if (series == null || series.Count < 1)
            throw new InvalidOperationException(
               $"[NINJASHIM] bar close of series {seriesIdx} without bars.");
         int closedIdx = series.Count - (series.FormingSlotMirrored ? 2 : 1);
         if (closedIdx < 0)
            throw new InvalidOperationException(
               $"[NINJASHIM] bar close of series {seriesIdx} with only a forming slot in the series.");
         h(seriesIdx, series, closedIdx, closeTimeUtc);
      }

      // [SESSION-CLOSE-GATE] the end-of-data flush books EVERY position still open at the end of the data,
      // including one of a strategy without IsExitOnSessionCloseStrategy whose session-end close the gate
      // skips. What NinjaTrader does with such a position at the end of a backtest is not characterised here.
      public void FlushOpenPositionsAtEndOfData()
      {
         FlushSecondGrid();   // [NT8-SECOND-GRID] the last collected second still has to run
         if (_openPositions.Count == 0) return;
         // Prefer the last pre-session-end tick (matches what
         // CheckOpenPositionsExit would have used). Falls back to Now if
         // no such tick was tracked (e.g. day with no session boundary).
         var exitTs = _lastTickTsBeforeSessionEnd != DateTime.MinValue
            ? _lastTickTsBeforeSessionEnd
            : Now;
         var exitPx = _lastTickTsBeforeSessionEnd != DateTime.MinValue
            ? _lastTickPxBeforeSessionEnd
            : LastPrice;
         var exitBid = _lastTickTsBeforeSessionEnd != DateTime.MinValue ? _lastTickBidBeforeSessionEnd : LastBid;
         var exitAsk = _lastTickTsBeforeSessionEnd != DateTime.MinValue ? _lastTickAskBeforeSessionEnd : LastAsk;
         WriteLine?.Invoke(
            $"[NT8-PARITY-FLUSH] {_openPositions.Count} open position(s) at end of data — " +
            $"flushing with emergency exit @ {exitTs:yyyy-MM-dd HH:mm:ss} px={exitPx:F2}");
         foreach (var (label, pos) in _openPositions)
         {
            TradeLedger.Add(new ShimTrade
            {
               Idx = TradeLedger.Count + 1,
               SignalName = pos.SignalName, EntryBip = pos.EntryBip, ExitBip = pos.EntryBip, MaxPx = pos.MaxPx, MinPx = pos.MinPx,
               EntryTs    = pos.EntryTs,
               EntryPrice = pos.EntryPrice,
               ExitTs     = exitTs,
               ExitPrice  = SessionClosePx(pos, exitPx, exitBid, exitAsk),   // [SESSION-CLOSE-BBO]
               Quantity   = pos.Quantity,
               IsLong     = pos.IsLong,
               Commission = CommissionFor(pos.Quantity),

                  EntryBarIdx = pos.EntryBarIdx,

                  ExitBarIdx  = _bars?.Count ?? 0,
               ExitReason = "EndOfData",
            });
            AppendStrategyTrade(TradeLedger[TradeLedger.Count - 1], "EndOfData");
            // Don't flatten Lean (algorithm is ending anyway) — just record.
         }
         _openPositions.Clear();
         // [MANAGED-ORDER-EVENTS] the run has ended: no position event for a managed strategy after its data
         if (ManagedOrderEvents) SyncHostedPositionFields(out _, out _, out _);
         else SyncHostedPositions();
      }
      // [NT8-PARITY-FLUSH] END ──────────────────────────────────────────────

      private bool _unmanagedLifecycleActive;
      private NinjaTrader.Cbi.MarketPosition _lastSyncedNetMp = NinjaTrader.Cbi.MarketPosition.Flat;
      // [MANAGED-EXIT-ORDER] the net quantity of the last field sync and whether that sync changed it: the platform
      // raises OnPositionUpdate also when only the quantity changes (Long 1 -> Long 2 -> Long 1, TickRoundProbe)
      private int _lastSyncedNet;
      private bool _syncNetChanged;

      public bool UnmanagedNt8Events { get; internal set; } = false;

      /// <summary>[UNMANAGED-NET] True (with UnmanagedNt8Events): the orders of an unmanaged strategy net into ONE position
      /// per instrument, whatever their OrderAction, as on the platform. Measured on the platform's market replay (MNQ
      /// 03-26, 07.01.2026, Tick Replay, unmanaged probe, EntriesPerDirection 1, two runs with the same 8 fills): a Sell
      /// while flat opened a short, a BuyToCover while flat a long; a Buy of 2 at a short of 1 left a long of 1 (one
      /// execution); a Buy of 1 at a long of 1 made a long of 2 (EntriesPerDirection does not limit unmanaged orders);
      /// a Sell of 3 at a long of 2 closed the older lot first and left a short of 1; a Sell Limit while flat worked and
      /// filled as a short entry. Nothing was rejected; market orders filled inside the call at the strategy's touch.
      /// Here an order first closes the open lots against it, oldest first (a lot partly), and opens a lot with the
      /// rest; a priced Sell / BuyToCover without a position on the side it closes is an entry; a limit entry that
      /// fills against an open position closes it first. Not built: the fill of a market order larger than the touch's
      /// size (the platform filled the rest one tick worse, one sample). False (default): orders work as before.</summary>
      public bool UnmanagedNetPosition { get; set; }
      public long UnmanagedNetCloses { get; private set; }     // orders and fills that closed lots against the position
      private bool _netEntry;                                  // an entry of the netting: no EntriesPerDirection

      /// <summary>[UNMANAGED-NET] A label no open lot, pending entry or working limit uses: the signal name, else the
      /// signal name with "#2", "#3" ... (a second lot of the same name would replace the first in the ledger).</summary>
      private string NetLabel(string sig, string prefix)
      {
         string baseLabel = string.IsNullOrEmpty(sig) ? UnnamedEntryLabel(prefix) : sig;
         string label = baseLabel;
         for (int k = 2; LabelInUse(label) || PendingLimitLabelInUse(label); k++)
            label = baseLabel + "#" + k.ToString(System.Globalization.CultureInfo.InvariantCulture);
         return label;
      }

      private bool PendingLimitLabelInUse(string label)
      {
         foreach (var pl in _pendingLimits) if (pl.SignalName == label) return true;
         return false;
      }

      /// <summary>[UNMANAGED-NET] Closes up to `qty` of the open lots of one side at `px`, oldest entry first, a lot
      /// partly when less is left to close. Each closed part is a trade of the ledger and (route) an engine exit. The
      /// caller raises the order's events and its ONE execution (the platform reported one execution of 2 for a Buy of
      /// 2 at a short of 1). Returns what it closed.</summary>
      private int CloseLotsAgainst(NinjaScriptBase from, bool closeLongs, int qty, Order order, double px, bool route = true)
      {
         var lots = new List<ShimPosition>();
         foreach (var p in _openPositions.Values) if (p.IsLong == closeLongs) lots.Add(p);
         lots.Sort((a, b) => a.EntryTs.CompareTo(b.EntryTs));   // List.Sort is not stable: equal times keep no order
         int closed = 0;
         var exitName = string.IsNullOrEmpty(order.Name) ? (closeLongs ? "Sell" : "BuyToCover") : order.Name;
         foreach (var pos in lots)
         {
            if (closed >= qty) break;
            int c = Math.Min(qty - closed, pos.Quantity);
            TradeLedger.Add(new ShimTrade
            {
               Idx = TradeLedger.Count + 1, SignalName = pos.SignalName,
               EntryBip = pos.EntryBip, ExitBip = pos.EntryBip, MaxPx = pos.MaxPx, MinPx = pos.MinPx,
               EntryTs = pos.EntryTs, EntryPrice = pos.EntryPrice,
               ExitTs = Now, ExitPrice = px, Quantity = c,
               IsLong = pos.IsLong, ExitReason = exitName,
               EntryBarIdx = pos.EntryBarIdx, ExitBarIdx = _bars?.Count ?? 0,
            });
            AppendStrategyTrade(TradeLedger[TradeLedger.Count - 1], exitName);
            if (c < pos.Quantity) pos.Quantity -= c;
            else
            {
               _openPositions.Remove(pos.SignalName);
               _limitOrigin.Remove(pos.SignalName);
            }
            if (route)   // a fill of an entry the engine has already (it nets the entry itself)
            {
               RoutedFillPrice = px;   // [MIRROR-FILLS]
               if (closeLongs) OrderRouter?.ExitLong(c, exitName, pos.SignalName);
               else            OrderRouter?.ExitShort(c, exitName, pos.SignalName);
            }
            closed += c;
            UnmanagedNetCloses++;
         }
         return closed;
      }

      /// <summary>[UNMANAGED-NET] A market order of an unmanaged strategy. One that only closes (its quantity at most the
      /// position against it) fills at the touch inside the call: the lots close oldest first, then Filled, ONE
      /// execution, the position event. One that opens (or reverses) is ONE market entry of its whole quantity
      /// (EnterLong / EnterShort, which fill in the call in real time with FillEntriesInCall); its fill closes the lots
      /// against it first (NetFillAgainst) and opens a lot with the rest, with one execution of the whole quantity.</summary>
      private Order SubmitUnmanagedNetMarket(NinjaScriptBase from, int bip, bool isBuy, int qty, string sig, Order order)
      {
         if (HoldInPause(() => SubmitUnmanagedNetMarket(from, bip, isBuy, qty, sig, order))) return order;   // [PAUSE-QUOTES]
         int net = GetPositionQuantity(bip);
         int against = isBuy ? Math.Max(0, -net) : Math.Max(0, net);
         if (qty <= against)
         {
            if (SeriesWarmup) return order;   // the warm-up trades nothing (as an entry there is refused)
            double px = FillPx(isBuy);
            CloseLotsAgainst(from, closeLongs: !isBuy, qty, order, px);
            bool mpChanged = SyncHostedPositionFields(out int netNow, out double lastEntry, out var newMp);
            FireOrderUpdate(from, order, OrderState.Filled, px, qty);
            FireLimitExecution(from, order, px, qty, isLong: isBuy, isExit: true, idSuffix: "_net");
            if (mpChanged) RaiseHostedPositionUpdates(netNow, lastEntry, newMp);
            return order;
         }
         var label = NetLabel(sig, isBuy ? "long_" : "short_");
         _netEntry = true;
         _netEntryName = sig;
         _netEntryAction = order.OrderAction;
         try { return isBuy ? EnterLong(from, bip, qty, label) : EnterShort(from, bip, qty, label); }
         finally { _netEntry = false; _netEntryName = null; }
      }

      private string _netEntryName;
      private OrderAction _netEntryAction;
      // [UNMANAGED-NET] the order objects of net entries: their action may be Sell / BuyToCover, which the exit
      // heuristics of CancelOrder / ChangeOrder must not read as an exit (reference equality, as the order object is)
      private readonly HashSet<Order> _netEntryOrders = new HashSet<Order>(ReferenceEqualityComparer.Instance);

      /// <summary>[UNMANAGED-NET] The market entry of the netting gets the strategy's order name and action and raises
      /// the unmanaged order events BEFORE it can fill: with FillEntriesInCall it fills inside EnterLong / EnterShort,
      /// and before this switch the unmanaged flags came only after that call (no OnOrderUpdate Filled then).</summary>
      private void NetEntryPrepare(NinjaScriptBase from, Order ntOrder)
      {
         if (!string.IsNullOrEmpty(_netEntryName)) ntOrder.Name = _netEntryName;   // unmanaged: Name == signalName
         ntOrder.OrderAction = _netEntryAction;                                   // the strategy's action
         _netEntryOrders.Add(ntOrder);
         _lastEnqueuedEntry.Owner = from;
         _lastEnqueuedEntry.RaiseOrderEvents = true;
         _unmanagedLifecycleActive = true;
      }

      /// <summary>[UNMANAGED-NET] A fill of an unmanaged entry (a limit, stop or MIT entry, or a market entry filled after
      /// the call) against an open position: it closes that position first, oldest lot first, at the fill price. The
      /// engine already has the whole entry (it nets it), so nothing is routed for the close. Returns what is left to
      /// open as a lot.</summary>
      private int NetFillAgainst(NinjaScriptBase owner, int bip, bool isLong, int qty, Order order, double fillPx)
      {
         int netQ = GetPositionQuantity(bip);
         int against = isLong ? Math.Max(0, -netQ) : Math.Max(0, netQ);
         int c = Math.Min(qty, against);
         if (c > 0) CloseLotsAgainst(owner, closeLongs: !isLong, c, order, fillPx, route: false);
         return qty - c;
      }

      /// <summary>[BOOK-MANAGED-TRADES] true: every closed trade goes into the hosted strategy's SystemPerformance
      /// (AllTrades, its winning/losing lists and TradesPerformance; RealTimeTrades in market replay and live) also for
      /// managed entries, as the platform keeps it for every strategy - a strategy's daily profit target or loss limit
      /// reads it. Default false: managed entries stay out of it unless an unmanaged order armed the trade list (the
      /// behaviour hosts had before this switch).</summary>
      public bool BookManagedTrades { get; set; }

      /// <summary>[OTHER-INSTRUMENT-SERIES] The shim serves the data of one instrument. Null (the default, the behaviour
      /// hosts had before): AddDataSeries gives every instrument name the hosted instrument's data. Set: the names the
      /// hosted data stands for besides its own (compared by the name's first word, case ignored, e.g. "ES" for
      /// "ES 03-26"); AddDataSeries for any other instrument throws, so that a strategy that needs a second
      /// instrument's data (a pair, a spread, an index filter) does not run on a copy of its own series.</summary>
      public ISet<string> InstrumentStandIn { get; set; }

      /// <summary>[ORDER-PRICE-TICK-GRID] True: the price of a managed order is put on the instrument's tick grid when
      /// it is submitted (MasterInstrument.RoundToTickSize), as the platform does: measured on a replay of the platform,
      /// SetStopLoss and SetProfitTarget in price mode, EnterLongLimit, EnterShortStopMarket and ExitShortStopMarket
      /// 0.52 ticks off the grid were submitted at the nearest tick in 20 of 20 cases, and a limit filled at that tick.
      /// Stops and targets in ticks mode are put on the grid too (entry price plus whole ticks). A second replay
      /// measured the formula's result on the nearest tick for stops and targets in percent and currency mode (4 of 4
      /// each), a percent trail stop (4 of 4), ChangeOrder of a managed order (3 of 3) and SubmitOrderUnmanaged
      /// limit and stop prices (16 of 16); all of these go on the grid as well (the trail stop at every move).
      /// Not measured: ChangeOrder of an unmanaged order (stays as given). Default false: prices stay as the strategy
      /// gave them (the behaviour hosts had before this switch).</summary>
      public bool RoundOrderPrices { get; set; }

      /// <summary>[FILL-IN-CALL] True: in State.Realtime a managed market entry (EnterLong, EnterShort) fills inside the
      /// call, as on the platform: measured on a market replay, 44 of 44 market and marketable calls returned their order
      /// Filled with the strategy's Position already updated, all order, execution and position events inside the call
      /// (SyncFillProbe) - an EnterLong followed by an ExitLong in one OnBarUpdate leaves the strategy flat. The fill is
      /// the submit tick's price and time as without the switch; only the position and the events come at once instead
      /// of at the next tick. Not in State.Historical (the platform fills there at the next bar) and not for an entry
      /// submitted from OnMarketData before the tick reached the bars. Limit and stop entries keep their own fill rule.
      /// Default false (the behaviour hosts had before this switch).</summary>
      public bool FillEntriesInCall { get; set; }

      /// <summary>[PROTECTION-AT-FILL] True: a new position takes the stop and target its signal name has when the entry
      /// fills. The platform's documentation of SetStopLoss: the orders are "submitted immediately to the market upon
      /// receiving an execution from an entry order" - so a strategy that calls EnterLong first and SetStopLoss with a
      /// price after it in the same OnBarUpdate protects this trade, not the next one. False: the values the name had
      /// when the entry was submitted (the trade before's: a price of an earlier day closes the position on its first
      /// tick). With FillEntriesInCall the entries of State.Realtime fill before such a call, which then moves the
      /// orders of the open position: no difference there. Default false (the behaviour hosts had before).</summary>
      public bool ProtectionAtFill { get; set; }

      /// <summary>[DUPLICATE-SERIES] True: AddDataSeries with the period of the primary series or of a series added
      /// before is a series of its own, as on the platform: measured on a market replay (DupSeriesProbe, 1-minute chart
      /// with AddDataSeries(Minute, 1), AddDataSeries(Instrument.FullName, Minute, 1) and AddDataSeries(Minute, 5)),
      /// BarsArray.Length was 4, series 1 and 2 had the primary's bars, and every minute OnBarUpdate came for
      /// BarsInProgress 0, 1, 2 in this order (4139 calls each over 4 sessions). False (the behaviour hosts had before
      /// this switch): such a call adds nothing, and BarsArray[1] does not exist. Not built: on the platform the
      /// CurrentBars of all three 1-minute series had advanced already at the call for BarsInProgress 0; the shim
      /// advances a secondary series at its own call, as for every secondary series.</summary>
      public bool DuplicateSeries { get; set; }

      /// <summary>[HOSTED-INDICATOR-SERIES] The indicator whose State.Configure runs now (null: none). Its AddDataSeries
      /// of a period the run already has uses that series, with or without DuplicateSeries; and a new series it adds
      /// reaches its own BarsArray and CurrentBars. Before, with DuplicateSeries on, such an indicator added a series
      /// of its own while it kept the old arrays and ran once only (HostedDupProbe: 1 OnBarUpdate instead of 97001;
      /// corpus RenkoReversal_04_Exhaustion read a probability that never changed and made 7360 trades instead of
      /// 1329). The platform's own behaviour for this case is not measured yet.</summary>
      private NinjaTrader.NinjaScript.Indicators.Indicator _indiInConfigure;

      private void FillEntryInCall(NinjaScriptBase from)
      {
         if (!FillEntriesInCall || from == null || from.State != NinjaTrader.NinjaScript.State.Realtime) return;
         if (_inPause) return;   // [PAUSE-QUOTES] the entry waits for the first session trade
         var tick = _curQuoteRow ?? _curTick;   // [QUOTE-ROW-EVENTS] a call from a quote row's event fills there
         if (tick == null || tick.Ts != Now) return;
         FinalisePendingEntries(tick);
      }

      /// <summary>[ORDER-PRICE-TICK-GRID] The nearest tick as the double a price of the data has (696.68 at 0.01, not
      /// 696.6800000000001 as round(price / tick) * tick in double gives for many prices of a tick size that is not a
      /// binary fraction; a sell limit there did not fill on a trade at 696.68 - on the platform a limit filled at its
      /// tick, 20 of 20). Which tick: the rule of MasterInstrument.RoundToTickSize ([ROUND-TO-TICK]: price / tick
      /// rounded in double, midpoints away from zero). Measured on a market replay (OrderMidpointProbe, NQ): six buy
      /// limits at a half tick plus -3e-11 .. +1e-9 went to the price RoundToTickSize gave in 6 of 6 cases, two of them
      /// down although their price read in 15 digits was the midpoint (26674.124999999989 -> 26674). Before, the shim
      /// rounded in decimal of the price's 15 digits and put those two one tick up.</summary>
      private double OnTickGrid(double price)
      {
         double tick = DefaultInstrument?.MasterInstrument?.TickSize ?? 0;
         if (!RoundOrderPrices || tick <= 0 || double.IsNaN(price) || Math.Abs(price) >= FAR_PRICE) return price;
         return MasterInstrument.RoundToTick(price, tick);
      }

      /// <summary>[OTHER-INSTRUMENT-SERIES] The message of the first AddDataSeries this run refused (null: none); a host
      /// stops the run with it after State.Configure, as the strategy's Configure did not run to its end.</summary>
      public string UnservedInstrument { get; private set; }

      private bool ServesInstrument(string name)
      {
         var hosted = _bars?.Instrument ?? DefaultInstrument;
         string trimmed = name.Trim();
         string root = trimmed.Split(' ')[0];
         if (hosted != null && (string.Equals(trimmed, hosted.FullName, StringComparison.OrdinalIgnoreCase)
                                || string.Equals(root, hosted.MasterInstrument?.Name, StringComparison.OrdinalIgnoreCase)))
            return true;
         foreach (var s in InstrumentStandIn)
            if (string.Equals(root, s, StringComparison.OrdinalIgnoreCase)) return true;
         return false;
      }

      public bool ExecutionsFromLedger { get; internal set; } = false;

      private int _ledgerExecSeq;
      private void RaiseLedgerFill(NinjaScriptBase owner, bool isEntry, string signal,
                                   string fromSignal, string exitSignal, bool isLong,
                                   int qty, double price, DateTime tsUtc, Order order = null)
      {
         var strat = owner as NinjaTrader.NinjaScript.Strategies.Strategy;
         if (strat == null)
            foreach (var ns in _hosted)
               if (ns is NinjaTrader.NinjaScript.Strategies.Strategy s) { strat = s; break; }
         if (strat == null) return;
         _ledgerExecSeq++;
         try
         {
            // [MANAGED-ORDER-EVENTS] `order`: the strategy's own order object the execution belongs to
            QuantroLean.NinjaShim.Hosting.ShimFillBridge.RaiseFill(strat,
               isEntry: isEntry, signal: signal, fromSignal: fromSignal, exitSignal: exitSignal,
               isLong: isLong, qty: qty, price: price, time: ScriptTime(tsUtc),
               orderId: "ledger_" + _ledgerExecSeq.ToString(System.Globalization.CultureInfo.InvariantCulture),
               instrument: DefaultInstrument, order: order);
         }
         catch (Exception ex) { LogShimError(owner ?? (NinjaScriptBase)strat, isEntry ? "OnExecutionUpdate(ledger entry)" : "OnExecutionUpdate(ledger exit)", ex); }
      }

      public bool QuoteDrivenExecution { get; internal set; } = false;

      private void SyncHostedPositions()
      {
         if (SyncHostedPositionFields(out int net, out double lastEntry, out var newMp))
            RaiseHostedPositionUpdates(net, lastEntry, newMp);
      }

      // Field half of SyncHostedPositions: the hosted Position mirrors the
      // ledger. Returns true when the market position changed; the caller
      // decides WHEN OnPositionUpdate fires (see [NT8-UNMANAGED]).
      private bool SyncHostedPositionFields(out int net, out double lastEntry,
                                            out NinjaTrader.Cbi.MarketPosition newMp,
                                            IReadOnlyList<ShimPosition> alsoOpen = null)
      {
         net = 0; lastEntry = 0;
         double notional = 0; int gross = 0;
         foreach (var kv in _openPositions)
         {
            var p = kv.Value;
            net += p.IsLong ? p.Quantity : -p.Quantity;
            lastEntry = p.EntryPrice;
            notional += p.EntryPrice * p.Quantity;
            gross += p.Quantity;
         }
         // [MANAGED-EXIT-ORDER] positions an exit sequence has taken out already but whose fill comes later
         if (alsoOpen != null)
            foreach (var p in alsoOpen)
            {
               net += p.IsLong ? p.Quantity : -p.Quantity;
               notional += p.EntryPrice * p.Quantity;
               gross += p.Quantity;
            }
         _syncNetChanged = net != _lastSyncedNet;
         _lastSyncedNet = net;
         newMp = net > 0
            ? NinjaTrader.Cbi.MarketPosition.Long
            : net < 0 ? NinjaTrader.Cbi.MarketPosition.Short
                      : NinjaTrader.Cbi.MarketPosition.Flat;
         double averagePrice = gross > 0 ? notional / gross : lastEntry;
         bool mpChanged = newMp != _lastSyncedNetMp;
         _lastSyncedNetMp = newMp;
         foreach (var ns in _hosted)
         {
            if (ns is NinjaTrader.NinjaScript.Strategies.Strategy st && st.Position != null)
            {
               st.Position.MarketPosition = newMp;
               st.Position.Quantity = Math.Abs(net);
               st.Position.AveragePrice = averagePrice;
               st.Position.Instrument = DefaultInstrument;
            }
         }
         return mpChanged;
      }

      // Event half of SyncHostedPositions (gate: unmanaged lifecycle, or NT8 semantics - see
      // [NT8-LIFECYCLE-GATE] at AppendStrategyTrade).
      private void RaiseHostedPositionUpdates(int net, double lastEntry,
                                              NinjaTrader.Cbi.MarketPosition newMp)
      {
         if (!PositionEventsOn) return;   // [MANAGED-ORDER-EVENTS] managed strategies get it as well
         foreach (var ns in _hosted)
         {
            if (ns is NinjaTrader.NinjaScript.Strategies.Strategy st && st.Position != null)
            {
               try { st.RaisePositionUpdate(st.Position, lastEntry, Math.Abs(net), newMp); }
               catch (Exception ex) { LogShimError(ns, "OnPositionUpdate", ex); }
            }
         }
      }

      private void AppendStrategyTrade(ShimTrade t, string exitName)
      {
         if (!_unmanagedLifecycleActive && !UnmanagedNt8Events && !BookManagedTrades) return;
         double pointValue = DefaultInstrument?.MasterInstrument?.PointValue ?? 1.0;
         double tickSize   = DefaultInstrument?.MasterInstrument?.TickSize ?? 0.01;
         double dir        = t.IsLong ? 1.0 : -1.0;
         double points     = (t.ExitPrice - t.EntryPrice) * dir;
         // [TRADE-MAE-MFE] adverse / favourable excursion from the entry price, in points (never negative)
         double hiPx = double.IsNaN(t.MaxPx) ? t.EntryPrice : Math.Max(t.MaxPx, t.EntryPrice);
         double loPx = double.IsNaN(t.MinPx) ? t.EntryPrice : Math.Min(t.MinPx, t.EntryPrice);
         double mae = t.IsLong ? t.EntryPrice - loPx : hiPx - t.EntryPrice;
         double mfe = t.IsLong ? hiPx - t.EntryPrice : t.EntryPrice - loPx;
         // [ACCOUNT-VALUES] the account's unrealized value at the exit execution: the position marked at the last
         // trade before the filling tick (no trade yet: the fill)
         double markPx = double.IsNaN(_tradePxBeforeTick) ? t.ExitPrice : _tradePxBeforeTick;
         double unrealizedAtExit = (markPx - t.EntryPrice) * dir * pointValue * t.Quantity;
         foreach (var ns in _hosted)
         {
            if (ns is not NinjaTrader.NinjaScript.Strategies.Strategy st) continue;
            var trades = st.SystemPerformance?.AllTrades;
            if (trades == null) continue;
            var trade = new NinjaTrader.Cbi.Trade
            {
               EntryTime  = ScriptTime(t.EntryTs),   // [SCRIPT-TIME-ZONE]
               ExitTime   = ScriptTime(t.ExitTs),
               EntryPrice = t.EntryPrice,
               ExitPrice  = t.ExitPrice,
               Quantity   = t.Quantity,
               ProfitPoints   = points,
               ProfitTicks    = tickSize > 0 ? points / tickSize : 0,
               MaePoints = mae, MaeTicks = tickSize > 0 ? mae / tickSize : 0, MaeCurrency = mae * pointValue * t.Quantity,
               MfePoints = mfe, MfeTicks = tickSize > 0 ? mfe / tickSize : 0, MfeCurrency = mfe * pointValue * t.Quantity,
               ProfitCurrency = points * pointValue * t.Quantity,
               TradeNumber    = trades.Count + 1,
               // [TRADE-EXECUTIONS] the platform's trade holds its entry and exit executions
               Entry = new Execution
               {
                  Time = ScriptTime(t.EntryTs), Price = t.EntryPrice, Quantity = t.Quantity,
                  Name = t.SignalName, Instrument = DefaultInstrument, BarsInProgress = t.EntryBip,
                  MarketPosition = t.IsLong ? NinjaTrader.Cbi.MarketPosition.Long
                                            : NinjaTrader.Cbi.MarketPosition.Short,
               },
               Exit = new Execution
               {
                  Time = ScriptTime(t.ExitTs), Price = t.ExitPrice, Quantity = t.Quantity,
                  Name = exitName ?? t.ExitReason, Instrument = DefaultInstrument, BarsInProgress = t.ExitBip,
               },
            };
            trades.Add(trade);
            AddToPerformance(trades.TradesPerformance, trade);
            if (st.Account != null)   // [ACCOUNT-VALUES] before the exit execution reaches the script
               QuantroLean.NinjaShim.Hosting.ShimAccountValues.For(st.Account)
                  .TradeClosed(trade.ProfitCurrency, t.Commission, unrealizedAtExit);

            trades.TradesCount++;
            var bucket = trade.ProfitCurrency > 0 ? trades.WinningTrades
                                                  : trades.LosingTrades;
            if (bucket != null)
            {
               bucket.Add(trade);
               bucket.TradesCount++;
               AddToPerformance(bucket.TradesPerformance, trade);
            }

            // NT8 fills SystemPerformance.RealTimeTrades with trades closed in real time
            // (live or market replay, once past the warm-up gate); a plain backtest leaves it empty.
            if ((PlaybackMode || LiveMode) && _warmupGateOpen)
            {
               var realtime = st.SystemPerformance?.RealTimeTrades;
               if (realtime != null)
               {
                  realtime.Add(trade);
                  realtime.TradesCount++;
                  AddToPerformance(realtime.TradesPerformance, trade);
               }
            }
         }
      }

      private static void AddToPerformance(NinjaTrader.Cbi.TradesPerformance perf,
                                           NinjaTrader.Cbi.Trade trade)
      {
         if (perf == null) return;
         perf.Currency.CumProfit += trade.ProfitCurrency;
         perf.Points.CumProfit   += trade.ProfitPoints;
         perf.Ticks.CumProfit    += trade.ProfitTicks;
         if (trade.ProfitCurrency > 0) perf.GrossProfit += trade.ProfitCurrency;
         else                          perf.GrossLoss   += trade.ProfitCurrency;
         perf.NetProfit += trade.ProfitCurrency;
         perf.TradesCount++;
      }

      /// <summary>
      /// Attach a primary Bars object to the runtime + every hosted strategy.
      /// Subsequent PumpTick calls consolidate into this Bars, increment
      /// CurrentBars[0], and fire DispatchBarUpdate on boundary crossings.
      /// </summary>
      public void AttachPrimaryBars(NinjaTrader.Data.Bars bars, TimeSpan period)
      {
         bars.TradingHours = NewSessionTradingHours();   // [NO-UTC-DEFAULT]
         _bars = bars;
         _barStream = new BarStream(bars, period) { EmulateFormingBar = EmulateFormingBar, SessionBars = SessionBars };
         foreach (var ns in _hosted)
         {
            ns.Bars = bars;
            ns.BarsArray = new[] { bars };
            ns.CurrentBars = new[] { -1 };   // [CURRENT-BAR-BEFORE-FIRST] no bar yet
         }
      }

      public void AttachPrimaryBars(NinjaTrader.Data.Bars bars, int ticksPerBar)
      {
         bars.TradingHours = NewSessionTradingHours();   // [NO-UTC-DEFAULT]
         _bars = bars;
         _barStream = new BarStream(bars, ticksPerBar);
         foreach (var ns in _hosted)
         {
            ns.Bars = bars;
            ns.BarsArray = new[] { bars };
            ns.CurrentBars = new[] { -1 };   // [CURRENT-BAR-BEFORE-FIRST] no bar yet
         }
      }

      /// <summary>Create a hosted NT8 bars type (Renko/Tick/Range, linked from the local NinjaTrader install via
      /// NINJASHIM_NT8_BARSTYPES) by period type. Returns null when this build does not link it and no
      /// SecondaryHostedBarsTypeResolver serves it. Kept in this assembly so a caller (e.g. NinjaHost) needs
      /// neither the NT8 bars-type classes nor the build symbol.</summary>
      public NinjaTrader.NinjaScript.BarsType CreateHostedBarsType(BarsPeriodType type, int value)
      {
         switch (type)
         {
#if NINJASHIM_NT8_BARSTYPES
            case BarsPeriodType.Range: return new NinjaTrader.NinjaScript.BarsTypes.RangeBarsType();
            case BarsPeriodType.Renko: return new NinjaTrader.NinjaScript.BarsTypes.RenkoBarsType();
            case BarsPeriodType.Tick:  return new NinjaTrader.NinjaScript.BarsTypes.TickBarsType();
#endif
            default:
               return SecondaryHostedBarsTypeResolver?.Invoke(type, value).hosted;
         }
      }

      /// <summary>Attach a hosted NT8 bars type (Range/Renko) as the PRIMARY series, by period type, so the host
      /// can request a hosted primary without referencing NT8's bars-type classes or NINJASHIM_NT8_BARSTYPES.
      /// Throws loud when the type is not linked in this build - a missing primary bars type makes every result
      /// worthless.</summary>
      public void AttachPrimaryHostedBars(NinjaTrader.Data.Bars bars, BarsPeriodType type, int value,
                                          bool isResetOnNewTradingDay)
      {
         var hosted = CreateHostedBarsType(type, value);
         if (hosted == null)
            throw new NotSupportedException(
               $"[SHIM] primary bars type {type} ({value}) is not linked in this build. Build the NinjaShim "
             + "with NINJASHIM_NT8_BARSTYPES (needs a local NinjaTrader 8 install) or register a "
             + "SecondaryHostedBarsTypeResolver. No silent fallback.");
         AttachPrimaryBars(bars, hosted, isResetOnNewTradingDay);
      }

      public void AttachPrimaryBars(NinjaTrader.Data.Bars bars,
                                    NinjaTrader.NinjaScript.BarsType hostedType,
                                    bool isResetOnNewTradingDay)
      {
         if (hostedType == null) throw new ArgumentNullException(nameof(hostedType));
         _bars = bars;

         var shadow = new NinjaTrader.Data.Bars
         {
            Instrument  = bars.Instrument,
            BarsPeriod  = bars.BarsPeriod,
            FromDate    = bars.FromDate,
            ToDate      = bars.ToDate,
            IsResetOnNewTradingDay = isResetOnNewTradingDay,
            LocalWallTimes = bars.LocalWallTimes,
            UtcFeed = true,   // [SESSION-SCRIPT-TIMES] the bars type gets the tick times in UTC
            TradingHours = NewSessionTradingHours(),   // [NO-UTC-DEFAULT] was `?? TimeZoneInfo.Utc`
         };
         // The strategy series inherits the same session settings so that a
         // later reader (indicator, strategy) does not meet different
         // boundaries than the bar type.
         bars.TradingHours           = shadow.TradingHours;
         bars.IsResetOnNewTradingDay = isResetOnNewTradingDay;

         hostedType.DispatchStateChange(NinjaTrader.NinjaScript.State.SetDefaults);
         hostedType.BarsPeriod = bars.BarsPeriod;
         hostedType.DispatchStateChange(NinjaTrader.NinjaScript.State.Configure);

         _barStream = new BarStream(bars, hostedType, shadow)
         {
            SessionTrace = msg => WriteLine?.Invoke(msg),
            EmulateFormingBar = EmulateFormingBar,
         };
         WriteLine?.Invoke(
            $"[BARSTYPE] hosted bars type {hostedType.GetType().Name} "
            + $"(Value={bars.BarsPeriod.Value}, Value2={bars.BarsPeriod.Value2}, "
            + $"TickSize={bars.Instrument?.MasterInstrument?.TickSize}, "
            + $"IsResetOnNewTradingDay={isResetOnNewTradingDay}, "
            + $"session end {SessionEndMinuteOfDay} min "
            + $"{shadow.TradingHours.SessionEndTimeZone.Id})");

         foreach (var ns in _hosted)
         {
            ns.Bars = bars;
            ns.BarsArray = new[] { bars };
            ns.CurrentBars = new[] { -1 };   // [CURRENT-BAR-BEFORE-FIRST] no bar yet
         }
      }

      // ---- Latest tick state (drives GetCurrentBid/Ask/Time accessors) ----
      public double LastBid  { get; private set; }
      public double LastAsk  { get; private set; }
      public double LastPrice{ get; private set; }
      public long   LastVol  { get; private set; }
      // ---- Properties read by NinjaScriptBase forwarders -----------------
      public DateTime Now { get; internal set; } = DateTime.UtcNow;
      public bool IsConnected { get; internal set; } = true;
      public bool IsBacktest  { get; internal set; } = true;

      public bool PlaybackMode { get; internal set; } = false;

      public bool LiveMode { get; internal set; } = false;

      public bool FillAtBbo { get; internal set; } = false;

      public bool FillAtNextTick { get; internal set; } = false;

      public bool Nt8SecondGrid { get; internal set; } = false;
      public string Nt8SecondGridQuote { get; internal set; } = "end";
      /// <summary>[NT8-SECOND-GRID] whole seconds a protective leg or a stop/target change waits
      /// after the second it was placed in (1 = effective from the next whole second).</summary>
      public int Nt8SecondGridLegDelaySeconds { get; internal set; } = 1;
      public bool Nt8SecondGridTouchThrough { get; internal set; } = false;
      /// <summary>With Nt8SecondGrid: a MARKET entry submitted inside second S fills at the book NinjaTrader's Market
      /// Replay hands the strategy for S - the end book of the batch (GridBid/GridAsk at the submit) - and is stamped
      /// at the submit tick, instead of the first event of its side from S + 1 on. Measured on a strategy suite against
      /// NinjaTrader Market Replay (99 entries, 01.01.2025-12.06.2026): this book equals NinjaTrader's fill in 99 of 99,
      /// the first event from S + 1 on in 43. Default false = unchanged behaviour.</summary>
      public bool Nt8SecondGridEntryAtGridBook { get; internal set; } = false;
      /// <summary>With Nt8SecondGrid: a triggered STOP fills at the worse of the stop level, the next event's price
      /// and - when that event is a trade - the book side the order trades against on the same event (bid for a
      /// long's sell stop, ask for a short's buy stop). Measured on the 54 stop exits of the same Market Replay run
      /// against a trades tape that carries the book on each trade: 53 of 54 fill prices, the next trade's price
      /// alone 47. Market exits the strategy submitted keep the next event's price. Default false = unchanged.</summary>
      public bool Nt8SecondGridStopFillWorst { get; internal set; } = false;
      /// <summary>With Nt8SecondGrid: true (default) = GetCurrentBid/Ask answer the book at the end of the dispatched
      /// second's batch (GridBid/GridAsk); false = the book of the event being dispatched (LastBid/LastAsk), as without
      /// the grid. Measured on a strategy suite's Market Replay runs: with the
      /// batch-end book its spread filter let entries through that NinjaTrader blocked (a long entry 06.07.2026
      /// 09:42:00 ET: 2 ticks at the batch end, 4 at the dispatched tick). The grid's fill rules do not change.</summary>
      public bool Nt8SecondGridStrategyBookAtBatchEnd { get; internal set; } = true;
      public bool LimitJournalAlways { get; internal set; } = false;
      public bool LimitBookTouch { get; internal set; } = false;

      public double OrderDelayMs { get; internal set; } = 0.0;

      /// <summary>True when an order carries an activation time at all - either from the
      /// NT8 second grid or from OrderDelayMs. The gates below ask THIS, not the grid, so
      /// the delay works on its own. Both off = the untouched first-principles path
      /// (fill on the submit event).</summary>
      private bool OrderActivationInUse => Nt8SecondGrid || OrderDelayMs > 0;

      public double CommissionPerSide { get; internal set; } = 0.0;

      /// <summary>Round-turn cost of a position of this size - the one place that decides
      /// how CommissionPerSide becomes money (entry side + exit side).</summary>
      private double CommissionFor(int quantity) => 2.0 * CommissionPerSide * quantity;
      // prices are exact tick multiples as doubles; the epsilon only guards the comparison itself
      private const double TickSizeEpsilon = 1e-6;
      /// <summary>[BOOK-TOUCH] counters for the host's end line: limits filled by the book touch, book-only
      /// ticks that reached the limit check, limits still pending when a book-only tick arrived.</summary>
      public int TouchFills { get; private set; }
      public long BookOnlyTicksChecked { get; private set; }
      /// <summary>[NEXT-EVENT-FILL] counters for the host's end line: limits that were marketable on the
      /// tick after their submit tick and filled at that tick's price; stops filled on the tick after
      /// their trigger tick.</summary>
      public int MarketableFills { get; private set; }
      public int NextEventStopFills { get; private set; }
      /// <summary>[NT8-SECOND-GRID] the book GetCurrentBid/Ask answer while a second is dispatched.</summary>
      public double GridBid { get; private set; }
      public double GridAsk { get; private set; }
      private readonly List<ShimTick> _gridBatch = new();
      private DateTime _gridBatchEnd = DateTime.MinValue;   // exclusive end (whole second) of the batch being collected
      private string _gridSymbol;

      private static DateTime FloorSecond(DateTime ts)
         => new DateTime(ts.Ticks - ts.Ticks % TimeSpan.TicksPerSecond, ts.Kind);
      /// <summary>Start of the whole second after the one `ts` lies in, plus `delaySeconds - 1`.</summary>
      private static DateTime NextSecond(DateTime ts, int delaySeconds = 1)
         => FloorSecond(ts).AddSeconds(delaySeconds);
      // [ORDER-DELAY] the ONE place that says when a submitted order is working:
      // the grid moves it to the next whole second, OrderDelayMs adds the simulator's
      // latency on top. Both off = working at the submit event, as before.
      private DateTime ActivationFor(DateTime submitTs)
      {
         var ts = Nt8SecondGrid ? NextSecond(submitTs) : submitTs;
         return OrderDelayMs > 0 ? ts.AddMilliseconds(OrderDelayMs) : ts;
      }
      private DateTime LegActivationFor(DateTime submitTs)
      {
         if (Nt8SecondGrid)
            return NextSecond(submitTs, Nt8SecondGridLegDelaySeconds).AddMilliseconds(OrderDelayMs);
         // MinValue = "live immediately" for the t.Ts >= ActiveTs tests below.
         return OrderDelayMs > 0 ? submitTs.AddMilliseconds(OrderDelayMs) : DateTime.MinValue;
      }

      public bool ExitTriggerAtBbo { get; internal set; } = false;

      /// <summary>[BAR-OPEN-FILL] the ticks are the paths of 1-minute bars (tools/BotCorpus/lean_ticks.py: open at the
      /// minute's first millisecond, then low/high, high/low, close at its last millisecond). Inside a bar the path
      /// stands for the prices the minute traded, so a level it crosses fills at the level; from one bar's close to the
      /// next bar's open nothing traded in between, so an order the open jumps across fills at the open - as the
      /// platform's backtest on bars fills a gap, and as consecutive real ticks do. Default false: every crossing
      /// fills at the level (real tick data are not marked this way).</summary>
      public bool BarPathTicks { get; internal set; } = false;

      public bool EmulateFormingBar { get; internal set; } = false;

      /// <summary>[ON-PRICE-CHANGE] The strategies whose [0] is the forming bar: Calculate.OnEachTick and
      /// Calculate.OnPriceChange. The platform runs the second one's OnBarUpdate at the trades of the first one's, except a
      /// trade at the price of the trade before it; a trade that opens a bar runs both (its help, Calculate: of two ticks in
      /// a row with the same price the second does not trigger OnBarUpdate; note 2: called when the price has changed
      /// intrabar or the bar has closed). Such a strategy ran on bar closes here before.</summary>
      internal static bool ReadsFormingBar(Calculate c) => c == Calculate.OnEachTick || c == Calculate.OnPriceChange;

      // [ON-PRICE-CHANGE] a trade at the price of the trade before it, inside a bar: no OnBarUpdate for this strategy
      private bool SamePriceForPriceChange(NinjaScriptBase ns, ShimTick t)
         => ns.Calculate == Calculate.OnPriceChange && t.Price == _tradePxBeforeTick;

      /// <summary>[FORMING-BAR-ONEACHTICK 22.12.2026] The forming bar is the view of a Calculate.OnEachTick strategy
      /// (the measurement of [REPLAY-FORMING-BAR]); a strategy that runs on bar closes reads [0] as the bar its
      /// CurrentBar points at, the last closed one. Measured on a market replay of the platform (CountProbe,
      /// Calculate.OnBarClose, NQ 1 min): in State.Realtime the first OnBarUpdate read CurrentBar 0 with Count 2. The
      /// shim's bar series read [0] at the end of the series, so with the forming slot on an OnBarClose strategy read
      /// the bar the closing tick had just opened (Open = High = Low = Close = that tick): a strategy whose bands come
      /// from High[0] - Low[0] never crossed them (CBASTesting on real MNQ ticks 16.-19.12.2025: 0 trades with the
      /// forming bar, 80 without it and 80 with the Tick Replay event order alone). Called after State.Configure (the
      /// place where a strategy sets Calculate at the latest) and before the first tick: with no hosted strategy on
      /// Calculate.OnEachTick or OnPriceChange the forming bar goes off on the primary and on every secondary series, the
      /// strategy runs on closed bars as without the switch. Not measured: the platform's Count of such a strategy in real time is
      /// CurrentBar + 2 (the probe above), the shim's stays CurrentBar + 1 as before the switch. Returns true when it
      /// switched the forming bar off.</summary>
      public bool LimitFormingBarToOnEachTick()
      {
         if (!EmulateFormingBar) return false;
         for (int i = 0; i < _hosted.Count; i++)
            if (ReadsFormingBar(_hosted[i].Calculate)) return false;
         if ((_bars?.Count ?? 0) > 0)
            throw new InvalidOperationException(
               "[FORMING-BAR-ONEACHTICK] the forming bar is decided before the first tick; the primary series has bars.");
         EmulateFormingBar = false;
         if (_barStream != null) _barStream.EmulateFormingBar = false;
         foreach (var sec in _secondaries) sec.stream.EmulateFormingBar = false;
         return true;
      }

      /// <summary>[TICK-REPLAY-ORDER] the platform's event order with Tick Replay. Measured on a market replay of the
      /// platform (version 8.1.9.3; a probe strategy, MNQ 1 min, Calculate.OnEachTick, Tick Replay on): per trade the
      /// bars take the trade and OnBarUpdate runs first (the first one at CurrentBar 0, Count 1, IsFirstTickOfBar true,
      /// BarsArray[0].IsTickReplay true), then OnMarketData type Last and then OnMarketData type DailyVolume (price 0),
      /// both with the reads of that OnBarUpdate (Time[0], CurrentBar, IsFirstTickOfBar, Close[0]), from the first
      /// trade of the run on. Without the switch OnMarketData (Last) runs before the bars take the trade and only after
      /// the 20-trade warm-up gate, so it reads the bar of the trade before, and no DailyVolume event comes. The
      /// order was measured in State.Realtime; State.Historical with Tick Replay is not measurable with the market
      /// replay tool, the same order is used there. The DailyVolume event's volume is the sum of the trades of the
      /// session the run saw (the provider's own count is not in the data). Bid / Ask events keep their place.</summary>
      public bool Nt8TickReplayOrder { get; internal set; } = false;
      private long _sessionVolume;   // [TICK-REPLAY-ORDER] the DailyVolume event's volume

      /// <summary>[LIMIT-QUEUE 22.12.2026] A resting limit - an entry limit (EnterLongLimit, a Limit order of
      /// SubmitOrderUnmanaged, ...) and a position's target (SetProfitTarget, ExitLongLimit, ...) - fills by its place in the
      /// queue at its level, as the platform's market replay simulator does, instead of at the first trade at the level.
      /// ONE rule for both, QueueFilled, taken unchanged from the NinjaShim of the QuantroTrader port: a buy limit rests on
      /// the bid against the ask, a sell limit on the ask against the bid; the queue is the size the own side last showed
      /// at the level when its best first stands there, fixed; the order fills on a trade through the level, on the book
      /// crossing it, when the volume traded at the level exceeds the queue, or when the own side leaves the level after a
      /// trade at or through it. Measured there against the platform's simulator trace: 34 of 34 target episodes (15
      /// filled, 19 not), 18 of 18 sell targets, 131 of 131 buy targets; resting entry limits 280 of 296 later fills in
      /// the same millisecond, 0 early. The fill is at the limit; when the book crosses it, at that side (the ask below a
      /// buy limit). Runs on every trade and every quote row after the order's submit tick, in State.Realtime only (the
      /// history before a replay's start is filled by the platform's backtest engine); the whole quantity fills at once.
      /// Needs data with every L1 event and its size (BidSize / AskSize; a tick of the own side at the level without a
      /// size stops the run). Off (default) nothing changes.</summary>
      public bool Nt8LimitQueue { get; internal set; } = false;
      private long _queueBidSize = -1, _queueAskSize = -1;   // [LIMIT-QUEUE] the sizes of the latest quote row
      public long QueueEntryFills { get; private set; }
      public long QueueTargetFills { get; private set; }
      private bool QueueRealtime => _hosted.Count > 0 && _hosted[0].State == State.Realtime;

      /// <summary>[QUOTE-ROW-EVENTS 22.12.2026] The platform's Bid / Ask events in State.Realtime of a market replay, from
      /// every quote row of the data (one row = one L1 event of the recording, with its sizes). Measured on the platform's
      /// market replay (version 8.1.9.3; probe strategies, MNQ 1 min, Calculate.OnEachTick, Tick Replay on, 07.01.2026
      /// from 10:00 ET): OnMarketData Bid 6,053,182 and Ask 6,037,766 against 903,881 trades, for a managed and an unmanaged
      /// strategy alike (every probe line equal); they come only between two trades, never inside a trade's OnBarUpdate ->
      /// Last -> DailyVolume, in the recording's order (inside one millisecond both before and after a trade); each event
      /// is one side: Price and Volume = that side's price and size (a size-only change is an event too), Bid / Ask = the
      /// book, the other side double.MinValue until it came once; the reads are those of the OnBarUpdate before it (the
      /// last trade's bar, CurrentBar, Close[0], IsFirstTickOfBar). DailyVolume events carry double.MinValue as Bid and
      /// Ask there, Last events the events' book (LastEventBook). The side of a row: the side whose price changed, else whose size changed; a row that changes
      /// neither is counted (QuoteRowEventsSideUnknown) and raises nothing. In State.Realtime the shim's earlier Bid / Ask
      /// events of unmanaged strategies at trade ticks are off with the switch. State.Historical is not measured (the
      /// replay probe had no history): there nothing changes, the earlier events stay. Needs data with every L1 event and
      /// its size. Off (default) nothing changes.</summary>
      public bool QuoteRowStrategyEvents { get; internal set; } = false;
      public long QuoteRowEventsRaised { get; private set; }
      public long QuoteRowEventsSideUnknown { get; private set; }
      private double _rowBid, _rowAsk;                         // [QUOTE-ROW-EVENTS] the last row's book
      private long _rowBidSize = -1, _rowAskSize = -1;
      private bool _rtBidSeen, _rtAskSeen;                     // a side raised once in State.Realtime
      private bool _lastTradeOpenedBar;                        // IsFirstTickOfBar of the last trade's OnBarUpdate
      private bool QuoteEventsNow => QuoteRowStrategyEvents && QueueRealtime;

      /// <summary>[QUOTE-ROW-EVENTS] the Bid or Ask event of one quote row to every hosted strategy (see
      /// QuoteRowStrategyEvents).</summary>
      private void RaiseQuoteRowEvents(ShimTick t)
      {
         bool bidEv = t.Bid != _rowBid, askEv = t.Ask != _rowAsk;
         if (!bidEv && !askEv)
         {
            bidEv = t.BidSize >= 0 && t.BidSize != _rowBidSize;
            askEv = !bidEv && t.AskSize >= 0 && t.AskSize != _rowAskSize;
         }
         _rowBid = t.Bid; _rowAsk = t.Ask;
         if (t.BidSize >= 0) _rowBidSize = t.BidSize;
         if (t.AskSize >= 0) _rowAskSize = t.AskSize;
         if (SeriesWarmup || !QuoteEventsNow) return;
         if (!bidEv && !askEv) { QuoteRowEventsSideUnknown++; return; }
         _curQuoteRow = t;
         try
         {
            if (bidEv) RaiseQuoteEvent(t, MarketDataType.Bid);
            if (askEv) RaiseQuoteEvent(t, MarketDataType.Ask);
         }
         finally { _curQuoteRow = null; }
      }

      /// <summary>[QUOTE-ROW-EVENTS] The quote row whose Bid / Ask events are being raised (null otherwise): a market
      /// order of such an event fills inside the call with FillEntriesInCall, as one of a trade's events does. Measured
      /// on the platform's market replay (MNQ 03-26, 07.01.2026, unmanaged probe): market orders from a Bid event (2 of
      /// 2) and from an Ask event (1 of 1) were filled before SubmitOrderUnmanaged returned. Until 22.12.2026 they filled
      /// at the next trade here.</summary>
      private ShimTick _curQuoteRow;

      /// <summary>[QUOTE-ROW-EVENTS] The book of a Last event: the book of the Bid / Ask events before it, a side
      /// double.MinValue until its first event, a trade above the ask with the trade price as ask and one below the bid
      /// with it as bid. Measured on the platform's market replay (MNQ 03-26, 07.01.2026, Tick Replay, two probes, the
      /// events printed in order): 443 of 443 Last events of one probe and 88 of 91 of the other (the 3 are the first
      /// lines of a print window, the book before them not printed). Until 22.12.2026 the Last events here carried
      /// double.MinValue for both sides (read from the stream start, where neither side had come yet); the DailyVolume
      /// events do carry it.</summary>
      private void LastEventBook(double price, out double bid, out double ask)
      {
         bid = _rtBidSeen ? Math.Min(_rowBid, price) : double.MinValue;
         ask = _rtAskSeen ? Math.Max(_rowAsk, price) : double.MinValue;
      }

      private void RaiseQuoteEvent(ShimTick t, MarketDataType side)
      {
         bool isBid = side == MarketDataType.Bid;
         if (isBid) _rtBidSeen = true; else _rtAskSeen = true;
         var ev = new MarketDataEventArgs
         {
            Time = ScriptTime(t.Ts), Price = isBid ? t.Bid : t.Ask, Volume = Math.Max(0, isBid ? t.BidSize : t.AskSize),
            // [QUOTE-ROW-EVENTS] a Bid above the book's ask shows that price as ask, an Ask below the book's bid shows it
            // as bid - for this event only, the book keeps its side (as LastEventBook for a trade). Measured on the
            // platform's market replay (MNQ 03-26, 07.01.2026, three probes): 322 of 322, 4,081 of 4,084 (the 3 are the
            // first lines of a print window) and 9,467 of 9,467 Bid / Ask events.
            Bid = !_rtBidSeen ? double.MinValue : isBid ? t.Bid : Math.Min(t.Bid, t.Ask),
            Ask = !_rtAskSeen ? double.MinValue : isBid ? Math.Max(t.Ask, t.Bid) : t.Ask,
            MarketDataType = side,
         };
         QuoteRowEventsRaised++;
         int formingIdx = (_bars?.Count ?? 0) - 1;
         foreach (var ns in _hosted)
         {
            bool onEachTick = ReadsFormingBar(ns.Calculate);
            if (NoBarYet(onEachTick)) continue;   // [NO-BAR-YET]
            int idx = EmulateFormingBar && onEachTick ? formingIdx : ClosedBarIndex;
            if (ns.CurrentBars != null && ns.CurrentBars.Length > 0)
               ns.CurrentBars[0] = idx;
            ns.CurrentBar     = idx;
            ns.BarsInProgress = 0;
            if (onEachTick) ns.IsFirstTickOfBar = _lastTradeOpenedBar;
            try { ns.DispatchMarketData(ev); }
            catch (Exception ex) { LogShimError(ns, isBid ? "OnMarketData(Bid)" : "OnMarketData(Ask)", ex); }
            if (onEachTick) ns.IsFirstTickOfBar = false;
         }
      }

      /// <summary>[PAUSE-QUOTES] True: the host hands the rows stamped while the exchange is closed (the daily pause of a
      /// futures session, 17:00-18:00 New York for the CME index futures) to PumpPauseTick, and the strategy sees them in
      /// OnMarketData; the fill engine never does. Measured on the platform's market replay (MNQ 03-26, 07.01.2026, Tick
      /// Replay, unmanaged probe): the strategy received 11 Bid and 4 Ask events inside the pause, no Last, the book
      /// locked and crossed at times; nothing filled inside the pause; a market order submitted there filled on the first
      /// trade after the 18:00 reopen (the opening print), a buy limit at its limit on the first trade that reached it,
      /// and a buy limit submitted before the pause on the first trade at its price after the reopen. Default false: the
      /// host gets no such rows (Lean's market hours drop them), as before.</summary>
      public bool PauseQuotes { get; internal set; } = false;
      public long PauseRows { get; private set; }
      public long PauseCallsHeld { get; private set; }
      private bool _inPause;                                  // dispatching a pause row to the strategies
      private readonly List<Action> _pauseHeld = new List<Action>();

      /// <summary>[PAUSE-QUOTES] One row stamped while the exchange is closed: its Bid / Ask (and a Last of a trade row)
      /// to the strategies' OnMarketData under the same rules as a session row with QuoteRowStrategyEvents, nothing else -
      /// no bar, no fill check, no position update. The book and the last price the fill engine works with stay those of
      /// the last session row: they are the row's only while the strategies run, so GetCurrentBid / GetCurrentAsk answer
      /// with the pause book there. A market call the strategies make meanwhile is held (EnqueuePendingEntry,
      /// ExitLong / ExitShort, CloseUnmanagedAtMarket) and runs at the first session trade (ReleasePauseHeld).</summary>
      public void PumpPauseTick(ShimTick t)
      {
         if (!PauseQuotes)
            throw new InvalidOperationException("[PAUSE-QUOTES] a pause row reached the shim with PauseQuotes off.");
         if (!QuoteRowStrategyEvents)
            throw new InvalidOperationException("[PAUSE-QUOTES] needs QuoteRowStrategyEvents (data with every L1 row): the "
               + "pause rows reach the strategies as the quote row events of the session do.");
         if (Nt8SecondGrid)
            throw new InvalidOperationException("[PAUSE-QUOTES] is not built for the second grid.");
         bool hasPrice = t.Price > 0, hasBbo = t.Bid > 0 && t.Ask > 0;
         if (!hasPrice && !hasBbo) return;
         PauseRows++;
         double bid = LastBid, ask = LastAsk, last = LastPrice;
         Now = t.Ts;
         if (hasBbo) { LastBid = t.Bid; LastAsk = t.Ask; }
         if (hasPrice && t.IsLast) LastPrice = t.Price;
         _inPause = true;
         try
         {
            if (!hasPrice) RaiseQuoteRowEvents(t);
            else if (t.IsLast && !SeriesWarmup && _warmupGateOpen && QuoteEventsNow)
            {
               // a trade while the exchange is closed (none in the measured pause): its Last event with the book as
               // the session's Last events carry it
               LastEventBook(t.Price, out double pb, out double pa);
               var ev = new MarketDataEventArgs
               {
                  Time = ScriptTime(t.Ts), Price = t.Price, Bid = pb, Ask = pa,
                  Volume = t.Volume, MarketDataType = MarketDataType.Last,
               };
               foreach (var ns in _hosted)
               {
                  try { ns.DispatchMarketData(ev); }
                  catch (Exception ex) { LogShimError(ns, "OnMarketData(Last, pause)", ex); }
               }
            }
         }
         finally
         {
            _inPause = false;
            LastBid = bid; LastAsk = ask; LastPrice = last;
         }
      }

      /// <summary>[PAUSE-QUOTES] Holds a market call made while a pause row is dispatched; ReleasePauseHeld runs it at the
      /// first session trade, with that trade's time and book.</summary>
      private bool HoldInPause(Action call)
      {
         if (!_inPause) return false;
         _pauseHeld.Add(call);
         PauseCallsHeld++;
         return true;
      }

      private bool _releasingPause;   // the held market exits run now and fill at the trade's price

      private void ReleasePauseHeld()
      {
         var calls = _pauseHeld.ToArray();
         _pauseHeld.Clear();
         _releasingPause = true;
         try { foreach (var call in calls) call(); }
         finally { _releasingPause = false; }
      }

      /// <summary>[LIMIT-QUEUE] The queue rule for a resting limit at L (see Nt8LimitQueue) - ONE place for the targets and
      /// the entry limits. Moves the queue `q` by this event and says whether the order fills on it; `bid` / `ask` = the
      /// platform's book of the event (the other side clipped at a trade's price), `crossedThrough` = the fill came from
      /// the opposite side standing strictly through L. Called once per event and order. Unchanged from the reference
      /// port (its ShimRuntime.QueueFilled) but for the trade test: this shim has no fills-only rows.</summary>
      private bool QueueFilled(LimitQueue q, bool sellLimit, double L, ShimTick t, string what, string sig,
                               out bool trade, out double bid, out double ask, out bool crossedThrough)
      {
         crossedThrough = false;
         if (!(q.Level == L))   // a new order or a changed one: the platform queues it anew (NaN compares unequal)
         {
            q.Level = L;
            q.Ahead = -1;
            q.Traded = 0;
            q.LastTrade = double.NaN;
            q.SizeAtL = -1;
         }
         trade = t.IsLast && t.Price > 0;
         double p = t.Price;
         if (trade) q.LastTrade = p;
         // the platform's book of this event: the latest bid / ask, the other side clipped at a trade's price
         bid = t.Bid; ask = t.Ask;
         if (trade)
         {
            bid = bid > 0 ? Math.Min(bid, p) : p;
            ask = ask > 0 ? Math.Max(ask, p) : p;
         }
         double own = sellLimit ? ask : bid, opp = sellLimit ? bid : ask;
         bool ownAtL = own > 0 && Math.Abs(own - L) <= TickSizeEpsilon;
         // the size the own side shows AT L: its latest event stands at L (unclipped book)
         double ownEvent = sellLimit ? t.Ask : t.Bid;
         if (ownEvent > 0 && Math.Abs(ownEvent - L) <= TickSizeEpsilon)
         {
            long size = sellLimit ? _queueAskSize : _queueBidSize;
            if (size < 0)
               throw new InvalidOperationException($"[LIMIT-QUEUE] the {what} of '{sig}' at {L:F2} meets its side at L at "
                  + $"{t.Ts:yyyy-MM-dd HH:mm:ss.ffffff} but the book carries no size - the queue rule needs data with every L1 "
                  + "event and its size (real_lean_ticks.py --all-quotes). No fallback.");
            q.SizeAtL = size;
         }
         // the touch: the platform's book stands at L and a size at L is known - a trade's clip alone sets no queue
         if (ownAtL && q.Ahead < 0 && q.SizeAtL >= 0)
            q.Ahead = q.SizeAtL;
         bool filled = false;
         if (trade)
         {
            if (sellLimit ? p > L + TickSizeEpsilon : p < L - TickSizeEpsilon)
               filled = true;                                                   // a trade through L
            else if (Math.Abs(p - L) <= TickSizeEpsilon)
            {
               q.Traded += t.Volume;                                            // on the platform's book the own best is at L
               if (q.Ahead >= 0 && q.Traded > q.Ahead)
                  filled = true;                                                // the lots beyond the queue reach it
            }
         }
         if (!filled && opp > 0 && (sellLimit ? opp >= L - TickSizeEpsilon : opp <= L + TickSizeEpsilon))
         {
            filled = true;                                                      // the book crosses L
            crossedThrough = sellLimit ? opp > L + TickSizeEpsilon : opp < L - TickSizeEpsilon;
         }
         if (!filled && q.Ahead >= 0 && own > 0 && (sellLimit ? own > L + TickSizeEpsilon : own < L - TickSizeEpsilon)
             && !double.IsNaN(q.LastTrade)
             && (sellLimit ? q.LastTrade >= L - TickSizeEpsilon : q.LastTrade <= L + TickSizeEpsilon))
            filled = true;                                                      // the level cleared after a trade at / through it
         return filled;
      }

      public bool HostedIndicatorsFollowStrategyCalculate { get; internal set; } = false;

      public bool DriveIndicatorInputFirst { get; internal set; } = false;

      public bool PlotSeriesAtSetDefaults { get; internal set; } = false;

      /// <summary>True while the switch above applies: forming bar on and a
      /// hosted strategy with Calculate.OnEachTick or OnPriceChange.</summary>
      internal bool FormingViewForAllHosted
      {
         get
         {
            if (!HostedIndicatorsFollowStrategyCalculate || !EmulateFormingBar) return false;
            for (int i = 0; i < _hosted.Count; i++)
               if (ReadsFormingBar(_hosted[i].Calculate)) return true;
            return false;
         }
      }

      public Func<BarsPeriodType, int, (NinjaTrader.NinjaScript.BarsType hosted, string periodTypeName)>
         SecondaryHostedBarsTypeResolver { get; set; }

      public bool DiscardNonTradeTicks { get; internal set; } = false;

      /// <summary>Bar times (Time[0]) in the PC's local zone, as the platform stamps them, instead of UTC.
      /// [GENERAL-OPTIONS-ZONE] Setting it also sets Globals.GeneralOptions.TimeZoneInfo, the platform's zone of its
      /// bar times, to the same zone: a script converting Time[0] from it to the exchange zone (67 corpus files read
      /// it) was an hour off with the UTC it kept until 17.12.2026 (bar closing 09:36 New York read as 10:36).</summary>
      public bool Nt8LocalBarTimes
      {
         get => _nt8LocalBarTimes;
         internal set
         {
            _nt8LocalBarTimes = value;
            NinjaTrader.Core.Globals.GeneralOptions.TimeZoneInfo = value ? TimeZoneInfo.Local : TimeZoneInfo.Utc;
         }
      }
      private bool _nt8LocalBarTimes;

      /// <summary>[SCRIPT-TIME-ZONE] A time handed to the script (an order's, an execution's, a trade's) in the zone of
      /// its bar times: the platform reports them in the same zone as Time[0] (measured on a replay: a bar closing at
      /// 08:30:00, the order submitted on that close and its execution both at 08:30:03). The shim's own bookkeeping
      /// stays in UTC.</summary>
      internal DateTime ScriptTime(DateTime utc) => Nt8LocalBarTimes ? LocalWallTimeSeries.ToLocalWall(utc) : utc;

      /// <summary>The time of the event being processed, in the zone the strategy reads its bar times in.</summary>
      public DateTime ScriptNow => ScriptTime(Now);

      /// <summary>Fill price of a market order. `isBuy` = buy (long entry
      /// or short exit). Falls back to LastPrice when the BBO is missing
      /// — a tick without a book must not book a price of 0.</summary>
      private double FillPx(bool isBuy)
      {
         if (!FillAtBbo || _releasingPause) return LastPrice;   // [PAUSE-QUOTES] a market exit of the pause: the print
         var px = isBuy ? LastAsk : LastBid;
         return px > 0 ? px : LastPrice;
      }
      public Account Account  { get; internal set; }

      // ---- Output ----------------------------------------------------------
      public Action<string> WriteLine { get; set; } = Console.WriteLine;

      /// <summary>The runtime created last: the platform's static output (Code.Output.Process) writes through its
      /// WriteLine, where Print writes.</summary>
      internal static ShimRuntime Current { get; private set; }
      public ShimRuntime() { Current = this; }

      private bool _warmupGateOpen;
      private int _warmupLastTicks;
      public bool SeriesWarmup { get; set; }
      public int WarmupEntriesRefused { get; private set; }
      // [NT8-UNMANAGED] last BBO values raised as Bid/Ask OnMarketData events.
      private double _lastBidEvent, _lastAskEvent;

      // ---- Host management -------------------------------------------------
      public void Host(NinjaScriptBase ns)
      {
         ns._runtime = this;
         ns.IsTickReplay = true;
         _hosted.Add(ns);
      }
      public void DriveLifecycle(NinjaScriptBase ns, State target)
      {
         // [CLOSE-STRATEGY] a strategy that closed itself is Terminated already; the host's end does not repeat it
         if (target == State.Terminated && ns.State == State.Terminated) return;
         if (ns.State == State.Terminated) return;   // [ERROR-TERMINATES] a disabled strategy does not come back
         AdvanceHostedIndicators(target);   // [INDICATOR-STATES]
         ns.DispatchStateChange(target);
      }

      /// <summary>[INDICATOR-STATES] An indicator follows the state of the script that hosts it: one created in
      /// State.Configure (a common place for it) is registered at Configure and must still run its DataLoaded branch,
      /// where the stock indicators create their working series (RSI, ADX ...); without it every bar threw a null
      /// reference and the indicator stayed at 0 for the whole run (corpus: 154 files create stock indicators in
      /// Configure). One created in DataLoaded or later likewise reaches Historical, Transition and Realtime with its
      /// host. The indicators move first, so the host's handler for the new state reads them already in it; one
      /// created by that handler is registered at the new state and is not moved again.</summary>
      private void AdvanceHostedIndicators(State target)
      {
         int to = System.Array.IndexOf(_indiLifecycle, target);
         if (to < 0) return;
         // index loop: a state handler may create and register further indicators
         for (int i = 0; i < _indicators.Count; i++)
         {
            var indi = _indicators[i];
            int at = System.Array.IndexOf(_indiLifecycle, indi.State);
            if (at < 0) continue;
            for (int k = at + 1; k <= to; k++) indi.DispatchStateChange(_indiLifecycle[k]);
         }
      }

      public IReadOnlyList<NinjaScriptBase> HostedStrategies => _hosted;

      private ShimTick _curTick;
      private bool     _anyBarClosed;
      private Action   _onBarClosed;

      private int ClosedBarIndex
         => Math.Max(0, (_barStream != null ? _barStream.ClosedCount : (_bars?.Count ?? 0)) - 1);

      private void DispatchBoundaryForOnEachTick()
      {
         for (int i = 0; i < _hosted.Count; i++)
         {
            var ns = _hosted[i];
            if (!ReadsFormingBar(ns.Calculate)) continue;
            int idx = Math.Max(0, (_bars?.Count ?? 0) - 1);
            if (ns.CurrentBars != null && ns.CurrentBars.Length > 0)
               ns.CurrentBars[0] = idx;
            ns.CurrentBar       = idx;
            ns.BarsInProgress   = 0;
            // [FIRST-BAR-FLAG] the flag of the bar this tick opened (the platform's help: "if the current bar processing is
            // the first bar updated in a trading session"), not of the bar it closed, which DispatchBarClose left: a strategy
            // that resets its day at IsFirstBarOfSession && IsFirstTickOfBar did so one bar late
            if (ns.Bars != null) ns.Bars.IsFirstBarOfSession = _formingBarIsFirst;
            ns.IsFirstTickOfBar = true;
            DriveOnEachTickIndicators();
            try { ns.DispatchBarUpdate(); }
            catch (Exception ex) { LogShimError(ns, "OnBarUpdate(boundary)", ex); }
            ns.IsFirstTickOfBar = false;
         }
      }

      // [NO-BAR-YET] The platform raises market data for a strategy that runs, and one runs only with its historical bars
      // loaded: Close[0] always has a bar. A run whose data begins with its first quote has none - the events before the
      // first bar the strategy could read (the forming one for Calculate.OnEachTick, else a closed one) are left out.
      // ClosedBarIndex is 0 before the first closed bar too, so the bars are counted here.
      private bool NoBarYet(bool onEachTick)
         => (EmulateFormingBar && onEachTick ? _bars?.Count ?? 0 : _barStream?.ClosedCount ?? _bars?.Count ?? 0) == 0;

      /// <summary>[TICK-REPLAY-ORDER] a trade's OnMarketData after the bars took it: type Last, then type DailyVolume
      /// (price 0, volume = the session's trades so far), on the primary series with the reads the strategy's
      /// OnBarUpdate of this trade had - CurrentBar the forming bar for Calculate.OnEachTick (else the last closed
      /// bar) and IsFirstTickOfBar true when the trade began a bar.</summary>
      private void DispatchTradeMarketData(MarketDataEventArgs last, ShimTick t, bool tickOpensBar)
      {
         bool noBook = QuoteEventsNow;   // [QUOTE-ROW-EVENTS] the platform's DailyVolume event carries no book there
         var daily = new MarketDataEventArgs
         {
            Time = ScriptTime(t.Ts), Price = 0, Bid = noBook ? double.MinValue : t.Bid, Ask = noBook ? double.MinValue : t.Ask,
            Volume = _sessionVolume, MarketDataType = MarketDataType.DailyVolume,
         };
         int formingIdx = (_bars?.Count ?? 0) - 1;
         foreach (var ns in _hosted)
         {
            bool onEachTick = ReadsFormingBar(ns.Calculate);
            if (NoBarYet(onEachTick)) continue;   // [NO-BAR-YET]
            int idx = EmulateFormingBar && onEachTick ? formingIdx : ClosedBarIndex;
            if (ns.CurrentBars != null && ns.CurrentBars.Length > 0)
               ns.CurrentBars[0] = idx;
            ns.CurrentBar     = idx;
            ns.BarsInProgress = 0;
            if (onEachTick) ns.IsFirstTickOfBar = tickOpensBar;
            try { ns.DispatchMarketData(last); ns.DispatchMarketData(daily); }
            catch (Exception ex) { LogShimError(ns, "OnMarketData", ex); }
            if (onEachTick) ns.IsFirstTickOfBar = false;
         }
      }

      private void DispatchBarClose()
      {
         _anyBarClosed = true;
         var t = _curTick;
         RaiseSeriesBarClosed(0, _bars, t.Ts);   // observers before the strategies (order: see the events)

         // [NO-CRUTCH] IsNewBar fires on every clock bar (no NT8 timeline gate).

         _closesThisTick++;
         bool _isNewSession =
            _closesThisTick == 1 ? _formingBarIsFirst
            : (_closesThisTick == 2 && _tickOpensNewSession);
         if (_closesThisTick == 1)
            _formingBarIsFirst = false;   // first-bar status is used up
         foreach (var ns in _hosted)
         {
            int _barIdx = ClosedBarIndex;   // NT8: INDEX, not count - the just-closed bar, [0] of the series here
            if (ns.CurrentBars != null && ns.CurrentBars.Length > 0)
               ns.CurrentBars[0] = _barIdx;
            ns.CurrentBar = _barIdx;
            ns.BarsInProgress = 0;   // primary series
            if (ns.Bars != null) ns.Bars.IsFirstBarOfSession = _isNewSession;
            ns.IsFirstTickOfBar = true;
            DriveHostedIndicators();   // bring indicators current before signal eval
            if (EmulateFormingBar && ReadsFormingBar(ns.Calculate))
            {
               ns.IsFirstTickOfBar = false;
               continue;
            }
            try { ns.DispatchBarUpdate(); }
            catch (Exception ex) { LogShimError(ns, "OnBarUpdate", ex); }
            ns.IsFirstTickOfBar = false;   // clear for secondary + per-tick OnMarketData passes
         }
         ExpireManagedOrders();   // orders of the managed approach the strategy did not submit again on this bar
         // [PARABOLIC-STOP] after the strategy's bar update, at the event that closed the bar (ParaProbe: the stop
         // change follows the bar print in the same handler slot)
         if (UpdateParabolicStops() && ManagedOrderEvents) SyncManagedLegs();
      }

      public void PumpTick(ShimTick t, string symbol = null)
      {
         if (!Nt8SecondGrid) { PumpTickCore(t, symbol); return; }
         if (_gridBatch.Count > 0 && t.Ts >= _gridBatchEnd.AddMilliseconds(1)) FlushSecondGrid(t, hasNext: true);
         if (_gridBatch.Count == 0) { _gridBatchEnd = NextSecond(t.Ts); _gridSymbol = symbol; }
         _gridBatch.Add(t);
      }

      private void FlushSecondGrid(ShimTick next, bool hasNext)
      {
         double bid = 0, ask = 0;
         if (Nt8SecondGridQuote == "next" && hasNext && next.Bid > 0 && next.Ask > 0)
         {
            bid = next.Bid; ask = next.Ask;
         }
         else
         {
            for (int i = _gridBatch.Count - 1; i >= 0; i--)
               if (_gridBatch[i].Bid > 0 && _gridBatch[i].Ask > 0) { bid = _gridBatch[i].Bid; ask = _gridBatch[i].Ask; break; }
         }
         GridBid = bid; GridAsk = ask;
         var batch = _gridBatch.ToArray();
         _gridBatch.Clear();
         foreach (var b in batch) PumpTickCore(b, _gridSymbol);
      }

      public void FlushSecondGrid()
      {
         if (_gridBatch.Count > 0) FlushSecondGrid(null, hasNext: false);
      }

      private void PumpTickCore(ShimTick t, string symbol)
      {
         bool hasPrice = t.Price > 0;
         bool hasBbo   = t.Bid > 0 && t.Ask > 0;
         if (!hasPrice && !hasBbo) return;

         _prevBid = LastBid; _prevAsk = LastAsk;   // [SIDE-EVENTS] the book before this tick, see SideEventPx
         _tradePxBeforeTick = _lastTradePx;        // [ACCOUNT-VALUES]
         if (hasPrice && t.IsLast) _lastTradePx = t.Price;
         if (hasBbo) { LastBid = t.Bid; LastAsk = t.Ask; }
         if (hasPrice) LastPrice = t.Price;
         if (t.BidSize >= 0) _queueBidSize = t.BidSize;   // [LIMIT-QUEUE]
         if (t.AskSize >= 0) _queueAskSize = t.AskSize;
         LastVol  = t.Volume;
         Now      = t.Ts;
         {
            // [SESSION-OPEN-FILL] does this event open a new trading day? (_curSessionTradeDate rolls further down, at
            // the bar consolidation, with the same 18:00 rule)
            var etl = ToSessionLocal(t.Ts);
            var td  = etl.TimeOfDay.TotalMinutes >= 18 * 60 ? etl.Date.AddDays(1) : etl.Date;
            _eventOpensSession = _curSessionTradeDate != DateTime.MinValue && td != _curSessionTradeDate;
            // [BAR-OPEN-FILL] the open of a bar path is a jump from the previous bar's close as well
            _eventJumps = _eventOpensSession || (BarPathTicks && t.Ts.Ticks % TimeSpan.TicksPerMinute == 0);
         }
         FlushDeferredOrderEvents();

         // [EXIT-CANCELS-ORDERS] no trade of the exit window cancelled the ended session's working orders: the first
         // tick after its end does, before it can fill one of them
         if (_pendingLimits.Count > 0 && _anchorSessionDate != DateTime.MinValue
             && _anchorSessionDate > _lastSessionOrderCancelDate
             && ToSessionLocal(t.Ts) >= _anchorSessionDate.AddMinutes(SessionEndMinuteOfDay))
            CancelOrdersAtSessionExit(_anchorSessionDate);

         if (Nt8SecondGrid)
         {
            if (_openPositions.Count > 0) FillTriggeredStops(t);
            if (_pendingLimits.Count > 0) CheckMarketableLimits(t);
         }

         if (!hasPrice)
         {
            if ((Nt8SecondGrid || LimitBookTouch || Nt8LimitQueue) && _pendingLimits.Count > 0) { BookOnlyTicksChecked++; CheckPendingLimits(t); }   // [LIMIT-BOOK-TOUCH] [LIMIT-QUEUE]
            if (Nt8LimitQueue && _openPositions.Count > 0) CheckTargetQueues(t);   // [LIMIT-QUEUE] a quote row moves the targets' queues
            if (QuoteRowStrategyEvents && hasBbo) RaiseQuoteRowEvents(t);          // [QUOTE-ROW-EVENTS] after the fills of the row
            return;
         }

         if (DiscardNonTradeTicks && !t.IsLast) return;

         if (_pauseHeld.Count > 0 && t.IsLast) ReleasePauseHeld();   // [PAUSE-QUOTES] the market calls of the pause, at this trade
         FinalisePendingEntries(t);
         if (_closedStrategies.Count > 0 && _openPositions.Count > 0) CloseClosedStrategyPositions(t);   // [CLOSE-STRATEGY]

         // [TRADE-MAE-MFE] the trade prices an open position goes through (the platform's MAE/MFE of a trade is the
         // distance from the entry price to the high/low of the bars the position was open, measured on a replay).
         // After FinalisePendingEntries: a market entry is booked at the submit tick's price and time, but its position
         // is created here on the next tick, and this tick's price already belongs to the trade.
         if (t.IsLast && _openPositions.Count > 0)
            foreach (var op in _openPositions.Values)
            {
               if (!(op.MaxPx >= t.Price)) op.MaxPx = t.Price;
               if (!(op.MinPx <= t.Price)) op.MinPx = t.Price;
            }

         // [MANAGED-ORDER-EVENTS] stop / target changes the strategy made since the last tick (SetStopLoss and the
         // like in its events) reach its orders on this tick: the platform raised them on the event after the bar
         // close (ParaProbe: the stop changed at 06:11:01 for the bar that closed at 06:11:00).
         ParabolicFirstSteps();   // [PARABOLIC-STOP] the step at the fill, before its order change is raised
         SyncManagedLegs();

         // [LIMIT-ORDERS] fill any working limit whose price this tick reaches
         // (before SL/TP so a same-bar limit-fill→stop sequence is possible).
         CheckPendingLimits(t);

         // SL/TP check against any open position FIRST (tick-by-tick, before
         // the strategy sees the tick — mirrors NT8's order-fill priority).
         CheckOpenPositionsExit(t);

         if (!SeriesWarmup && !_warmupGateOpen)
         {
            // [QUOTE-DRIVEN] a quote-only stream has no Last to count - every
            // tick counts there (see QuoteDrivenExecution).
            if ((t.IsLast || QuoteDrivenExecution) && ++_warmupLastTicks >= 20)
               _warmupGateOpen = true;   // [BARS-REQUIRED-TO-TRADE] BarsRequiredToTrade is no longer set to 1 here
         }
         if (!SeriesWarmup && UnmanagedNt8Events && !QuoteEventsNow && (PlaybackMode || LiveMode) && _warmupGateOpen)
         {
            if (t.Bid > 0 && t.Bid != _lastBidEvent)
            {
               _lastBidEvent = t.Bid;
               var bev = new MarketDataEventArgs
               {
                  Time = ScriptTime(t.Ts), Price = t.Bid, Bid = t.Bid, Ask = t.Ask,
                  Volume = 0, MarketDataType = MarketDataType.Bid,
               };
               foreach (var ns in _hosted)
               {
                  if (NoBarYet(ReadsFormingBar(ns.Calculate))) continue;   // [NO-BAR-YET]
                  try { ns.DispatchMarketData(bev); }
                  catch (Exception ex) { LogShimError(ns, "OnMarketData(Bid)", ex); }
               }
            }
            if (t.Ask > 0 && t.Ask != _lastAskEvent)
            {
               _lastAskEvent = t.Ask;
               var aev = new MarketDataEventArgs
               {
                  Time = ScriptTime(t.Ts), Price = t.Ask, Bid = t.Bid, Ask = t.Ask,
                  Volume = 0, MarketDataType = MarketDataType.Ask,
               };
               foreach (var ns in _hosted)
               {
                  if (NoBarYet(ReadsFormingBar(ns.Calculate))) continue;   // [NO-BAR-YET]
                  try { ns.DispatchMarketData(aev); }
                  catch (Exception ex) { LogShimError(ns, "OnMarketData(Ask)", ex); }
               }
            }
         }
         double lastBid = t.Bid, lastAsk = t.Ask;
         if (QuoteEventsNow) LastEventBook(t.Price, out lastBid, out lastAsk);   // [QUOTE-ROW-EVENTS] the events' book
         var mev = new MarketDataEventArgs
         {
            Time = ScriptTime(t.Ts), Price = t.Price, Bid = lastBid, Ask = lastAsk,
            Volume = t.Volume, MarketDataType = MarketDataType.Last,
         };
         if (!SeriesWarmup && _warmupGateOpen && !Nt8TickReplayOrder)   // [TICK-REPLAY-ORDER] there: after the bars
            foreach (var ns in _hosted)
            {
               if (NoBarYet(ReadsFormingBar(ns.Calculate))) continue;   // [NO-BAR-YET]
               try { ns.DispatchMarketData(mev); }
               catch (Exception ex) { LogShimError(ns, "OnMarketData", ex); }
            }

         // Consolidate the tick into bars. A single tick can close SEVERAL bars
         // (a hosted bars type can finish several), so OnTick invokes DispatchBarClose
         // once per closed bar. Time and tick-count modes close at most one. The callback is
         // cached (_onBarClosed) to avoid a per-tick delegate allocation.
         _curTick      = t;
         _anyBarClosed = false;
         _onBarClosed ??= DispatchBarClose;
         {
            var _etLocal = ToSessionLocal(t.Ts);
            var _tdTick  = _etLocal.TimeOfDay.TotalMinutes >= 18 * 60
                           ? _etLocal.Date.AddDays(1) : _etLocal.Date;
            _tickOpensNewSession = _tdTick != _curSessionTradeDate;
            if (_tickOpensNewSession) _curSessionTradeDate = _tdTick;
            _closesThisTick = 0;
         }
         if (Nt8TickReplayOrder)   // [TICK-REPLAY-ORDER] the session's volume including this trade
            _sessionVolume = (_tickOpensNewSession ? 0 : _sessionVolume) + t.Volume;
         int barsBeforeTick = _bars?.Count ?? 0;
         if (_barStream != null)
            _barStream.OnTick(t.Ts, t.Price, t.Bid, t.Ask, t.Volume, _onBarClosed);
         // a bar began with this tick: one closed (its successor opens here) or the first forming slot opened
         bool tickOpensBar = _anyBarClosed || (_bars?.Count ?? 0) > barsBeforeTick;
         _lastTradeOpenedBar = tickOpensBar;   // [QUOTE-ROW-EVENTS] the reads of the quote events until the next trade
         // After the closes: does the now FORMING bar belong to the new
         // session as its first bar? Only if this tick rolled AND the
         // first bar was not already closed again within the same tick
         // (_closesThisTick <= 1: at most the OLD bar was closed).
         if (_tickOpensNewSession)
            _formingBarIsFirst = _closesThisTick <= 1;
         SeriesTickConsolidated?.Invoke(0, t, _anyBarClosed);

         if (!_anyBarClosed)
         {
            for (int i = 0; EmulateFormingBar && i < _hosted.Count; i++)
            {
               var ns = _hosted[i];
               if (!ReadsFormingBar(ns.Calculate)) continue;
               if (!tickOpensBar && SamePriceForPriceChange(ns, t)) continue;   // [ON-PRICE-CHANGE]
               int _formingIdx = Math.Max(0, (_bars?.Count ?? 0) - 1);
               if (ns.CurrentBars != null && ns.CurrentBars.Length > 0)
                  ns.CurrentBars[0] = _formingIdx;
               ns.CurrentBar      = _formingIdx;
               ns.BarsInProgress  = 0;
               // the first tick was the bar close; [TICK-REPLAY-ORDER] the run's first trade opens the first bar
               // without a close and is its first tick (the platform: CurrentBar 0, IsFirstTickOfBar true)
               ns.IsFirstTickOfBar = Nt8TickReplayOrder && tickOpensBar;
               if (tickOpensBar && ns.Bars != null) ns.Bars.IsFirstBarOfSession = _formingBarIsFirst;   // [FIRST-BAR-FLAG]
               DriveOnEachTickIndicators();   // NOT the OnBarClose indicators
               try { ns.DispatchBarUpdate(); }
               catch (Exception ex) { LogShimError(ns, "OnBarUpdate(OnEachTick)", ex); }
               ns.IsFirstTickOfBar = false;
            }
         }
         else if (EmulateFormingBar)
         {
            DispatchBoundaryForOnEachTick();
         }
         SeriesTickDispatched?.Invoke(0, t);

         // ---- Secondary timeframe series (MTF) ---------------------------
         // Feed every secondary consolidator the same tick. On a secondary
         // bar boundary, advance that series' CurrentBars[i], set
         // BarsInProgress=i, and dispatch OnBarUpdate so the strategy (and,
         // once Phase-4 indicator hosting lands, its MTF indicators) update
         // on the secondary timeframe. Primary dispatch already happened above.

         for (int si = 0; si < _secondaries.Count; si++)
         {
            var sek       = _secondaries[si];
            int seriesIdx = 1 + si;                 // primary is 0
            bool formingDispatch = EmulateFormingBar && sek.stream.EmulateFormingBar;
            int  countBefore     = sek.bars.Count;
            bool secClosed       = false;
            sek.stream.OnTick(t.Ts, t.Price, t.Bid, t.Ask, t.Volume, () =>
            {
            secClosed = true;
            RaiseSeriesBarClosed(seriesIdx, sek.bars, t.Ts);   // observers before the strategies
            // [TIME-SECONDARY-FORMING] the just-closed bar's index from the stream's closed count: with
            // EmulateFormingBar a time secondary opens the next bar's forming slot BEFORE this callback
            // (BarStream time mode), so sek.bars.Count - 1 would be that forming bar; ClosedCount excludes the
            // open forming slot. On the hosted path the slot is dropped during the closes, so ClosedCount == Count
            // and the value is unchanged.
            int closedCount = sek.stream.ClosedCount - 1;
            if (StopTraceEnabled && si == 0)
               DispatchTrace.Add(new DispatchRow {
                  TickUtc = t.Ts, BarIdx = closedCount,
                  BarUtc  = closedCount >= 0 ? sek.bars.Time.GetValueAt(closedCount) : default,
                  TickPx  = t.Price });
            foreach (var ns in _hosted)
            {
               if (ns.CurrentBars != null && seriesIdx < ns.CurrentBars.Length)
                  ns.CurrentBars[seriesIdx] = closedCount;
               if (formingDispatch && ReadsFormingBar(ns.Calculate))
               {
                  // [FORMING-SECONDARY] indicators advance on the finished bar
                  // here; the strategy sees this bar as [1] after the tick.
                  DriveHostedIndicators();
                  continue;
               }
               ns.CurrentBar = closedCount;
               ns.BarsInProgress = seriesIdx;
               ns.IsFirstTickOfBar = true;
               DriveHostedIndicators();
               try { ns.DispatchBarUpdate(); }
               catch (Exception ex) { LogShimError(ns, "OnBarUpdate(secondary)", ex); }
               ns.IsFirstTickOfBar = false;   // clear it as in the primary path
            }
            });
            SeriesTickConsolidated?.Invoke(seriesIdx, t, secClosed);
            if (formingDispatch && t.Price > 0)
            {
               // [FORMING-SECONDARY] the strategy's calls for this tick: one per
               // bar the tick ADDED (first tick of each, [0] = that bar), or one
               // on the forming bar (not its first tick). Count includes the
               // forming slot (mirrored again after the closes), so the new bars
               // are exactly the indices countBefore .. Count-1.
               int countAfter = sek.bars.Count;
               int last       = countAfter - 1;
               if (last >= 0)
                  foreach (var ns in _hosted)
                  {
                     if (!ReadsFormingBar(ns.Calculate)) continue;
                     if (ns.CurrentBars == null || seriesIdx >= ns.CurrentBars.Length) continue;
                     if (countAfter > countBefore)
                        for (int b = countBefore; b <= last; b++)
                           DispatchSecondaryFormingTick(ns, sek.bars, sek.stream, seriesIdx, b, firstTick: true);
                     else if (sek.bars.FormingSlotMirrored && !SamePriceForPriceChange(ns, t))   // [ON-PRICE-CHANGE]
                        DispatchSecondaryFormingTick(ns, sek.bars, sek.stream, seriesIdx, last, firstTick: false);
                  }
            }
            SeriesTickDispatched?.Invoke(seriesIdx, t);
         }
         if (_secondaries.Count > 0)
            foreach (var ns in _hosted)
            {
               ns.BarsInProgress = 0;
               ns.CurrentBar     = (EmulateFormingBar && ReadsFormingBar(ns.Calculate))
                                   ? Math.Max(0, (_bars?.Count ?? 0) - 1) : ClosedBarIndex;
            }

         foreach (var ns in _hosted)
            if (ns.Bars != null)
               ns.Bars.IsFirstBarOfSession = _formingBarIsFirst;

         if (Nt8TickReplayOrder && !SeriesWarmup)
            DispatchTradeMarketData(mev, t, tickOpensBar);   // [TICK-REPLAY-ORDER] after the bars took the trade

         TickCompleted?.Invoke(t);
      }

      /// <summary>One pre-aggregated bid/ask-aware bar (runner-side DTO).</summary>
      public sealed class ShimBar
      {
         public DateTime StartUtc, EndUtc;
         public double LastO, LastH, LastL, LastC;
         public double BidO,  BidH,  BidL,  BidC;
         public double AskO,  AskH,  AskL,  AskC;
         public long AskVol, BidVol;
         public IReadOnlyDictionary<int, long> AskLevels, BidLevels;
         public bool LongDirection = true;
      }

      public void PumpFootprintBar(ShimBar b)
      {
         if (b.LastC <= 0)
            return;
         // Inject the PREVIOUS bar's aggregates so the boundary tick that is
         // about to close it rolls the correct accumulators into history.

         bool lng = b.LongDirection;
         PumpTick(new ShimTick { Ts = b.StartUtc,
            Price = b.LastO, Bid = b.BidO, Ask = b.AskO, Volume = 0 });
         PumpTick(new ShimTick { Ts = b.StartUtc.AddMilliseconds(1),
            Price = lng ? b.LastL : b.LastH,
            Bid   = lng ? b.BidL  : b.BidH,
            Ask   = lng ? b.AskL  : b.AskH, Volume = 0 });
         PumpTick(new ShimTick { Ts = b.StartUtc.AddMilliseconds(2),
            Price = lng ? b.LastH : b.LastL,
            Bid   = lng ? b.BidH  : b.BidL,
            Ask   = lng ? b.AskH  : b.AskL, Volume = 0 });
         PumpTick(new ShimTick { Ts = b.EndUtc.AddMilliseconds(-1),
            Price = b.LastC, Bid = b.BidC, Ask = b.AskC,
            Volume = b.AskVol + b.BidVol });
      }

      // Called by the runner when a bar boundary crosses — fires OnBarUpdate.
      public void FireBarUpdate(int barsInProgress = 0)
      {
         foreach (var ns in _hosted)
         {
            try { ns.DispatchBarUpdate(); }
            catch (Exception ex) { LogShimError(ns, "OnBarUpdate", ex); }
         }
      }

      /// <summary>Session-end timezone = the exchange's LOCAL zone (e.g. "Eastern Standard Time" for CME US
      /// Index Futures; the session end 17:00 is local time, so its UTC instant moves with the zone's
      /// daylight-saving changes). Used by CheckOpenPositionsExit (when the daily session close arrives),
      /// ToSessionLocal and the trading hours every bar series gets (NewSessionTradingHours).
      /// [NO-UTC-DEFAULT] No default any more (it was TimeZoneInfo.Utc): unset = every reader stops
      /// (RequireSessionZone), never a silent fallback to UTC.</summary>
      public TimeZoneInfo SessionEndTimeZone { get; set; }

      /// <summary>[NO-UTC-DEFAULT] The session zone, or a stop naming the reader - never UTC in its place.</summary>
      public TimeZoneInfo RequireSessionZone(string reader)
         => SessionEndTimeZone ?? throw new InvalidOperationException(
               $"[SHIM] {reader}: the runtime has no SessionEndTimeZone (the exchange's local zone, e.g. "
             + "\"Eastern Standard Time\" for CME). No fallback to UTC.");

      /// <summary>[NO-UTC-DEFAULT] The trading hours EVERY bar series of this runtime carries - primary (time,
      /// tick-count, hosted bar type) and secondary alike: the session zone and SessionEndMinuteOfDay, the two
      /// values the forced session close uses too (one source). Until then only a HOSTED primary got them;
      /// every other series kept Bars' default (zone UTC, minute 0), so a SessionIterator on it computed its
      /// boundaries at 00:00 UTC.</summary>
      public NinjaTrader.Data.TradingHours NewSessionTradingHours()
         => new NinjaTrader.Data.TradingHours
            {
               Name                  = TradingHoursName,
               SessionEndTimeZone    = RequireSessionZone("session trading hours of a bar series"),
               SessionEndMinuteOfDay = SessionEndMinuteOfDay,
               SessionBeginMinuteOfDay = SessionBeginMinuteOfDay,
            };

      public int SessionEndMinuteOfDay { get; set; } = 1020;

      /// <summary>[SESSION-BARS] The minute of day (exchange time) the trading session begins at; set, the time series
      /// cut their bars from it (BarStream.SessionBars) and SessionIterator.ActualSessionBegin is it. Null (default):
      /// bars are slices of the UTC clock and a session begins where the one before ended.</summary>
      public int? SessionBeginMinuteOfDay { get; set; }

      /// <summary>[SESSION-BARS] true when the session begin is set.</summary>
      public bool SessionBars => SessionBeginMinuteOfDay.HasValue;

      /// <summary>[TRADING-HOURS-NAME] The name of the trading hours template every bar series carries
      /// (Bars.TradingHours.Name), set by the host from the instrument as the platform's instrument database names
      /// it (measured there: SPY, QQQ and the other US stocks "US Equities RTH", the CME index futures "CME US
      /// Index Futures ETH"). Scripts check it: a corpus strategy that trades only on an RTH template refused the
      /// name "ShimSession" used until 17.12.2026. Default: the platform's template for an instrument without
      /// another one.</summary>
      public string TradingHoursName { get; set; } = "Default 24 x 7";

      /// <summary>The latest tick observed with localMinute &lt;
      /// SessionEndMinuteOfDay. Reset at the start of each new
      /// session-local day. Used as the exit-Ts/Price for session-end
      /// emergency closes.</summary>
      private DateTime _lastTickTsBeforeSessionEnd = DateTime.MinValue;

      private DateTime _anchorSessionDate = DateTime.MinValue;
      private double   _lastTickPxBeforeSessionEnd;
      private double   _lastTickBidBeforeSessionEnd;
      private double   _lastTickAskBeforeSessionEnd;
      /// <summary>Local date on which the most recent session-end close
      /// already fired (in SessionEndTimeZone). Guarantees one emergency-
      /// close per local session-day.</summary>
      private DateTime _lastSessionEndCloseDate = DateTime.MinValue;
      private DateTime _curSessionTradeDate = DateTime.MinValue;
      private bool     _formingBarIsFirst;      // forming bar = session's first bar
      private bool     _tickOpensNewSession;    // THIS tick rolled the trading day
      /// <summary>[SESSION-OPEN-FILL] the event being processed is the first of a new trading day. A resting order
      /// the session's opening price jumped across fills at that price: no event of the series traded at its level,
      /// the session was closed in between (the host subscribes an equity with extended-market-hours off by default:
      /// nothing from 16:00 to 09:30 ET). Found on the corpus files trendlinesLive (2d6220e16e27) and PsarStratLive
      /// (c8df5926111d): 31 / 32 long limit entries at 09:30:00 ET filled at a limit up to 12.96
      /// above the opening minute's high (25.11.2026: a limit at 717.75 from the day before, the session opened at
      /// 704.32 in the minute 703.33 - 704.79), each stopped out at once 8 ticks below it.</summary>
      private bool     _eventOpensSession;
      /// <summary>[SESSION-OPEN-FILL] / [BAR-OPEN-FILL] no trade happened between the previous event's price and this
      /// event's: a resting order this event jumps across fills at this event's price, not at its level.</summary>
      private bool     _eventJumps;
      private int      _closesThisTick;         // DispatchBarClose counter per tick

      public DateTime ToSessionLocal(DateTime utcTs)
      {
         var zone = RequireSessionZone("ToSessionLocal");   // [NO-UTC-DEFAULT]
         return zone == TimeZoneInfo.Utc
            ? utcTs
            : TimeZoneInfo.ConvertTime(DateTime.SpecifyKind(utcTs, DateTimeKind.Utc), zone);
      }

      public int TickDrivenSessionCloses { get; private set; }

      public int CloseSessionPositionsBeforeClose(ShimTick t)
      {
         if (_openPositions.Count == 0 && _pendingLimits.Count == 0) return 0;
         var localT = ToSessionLocal(t.Ts);
         var boundaryLocal = localT.Date.AddMinutes(SessionEndMinuteOfDay);
         if (localT >= boundaryLocal)
            throw new InvalidOperationException(
               $"[EXEC-SESSION-CLOSE] tick {t.Ts:yyyy-MM-dd HH:mm:ss.fff}Z lies at/after the session end "
               + $"{boundaryLocal:yyyy-MM-dd HH:mm} (session zone) - the close before the end needs a tick before it.");
         CancelOrdersAtSessionExit(localT.Date);   // [EXIT-CANCELS-ORDERS] first the orders, then the positions
         if (_openPositions.Count == 0) return 0;
         // [SESSION-CLOSE-ONCE] the platform closes the session's positions once: a position the strategy opens after
         // its exit on session close (inside the ExitOnSessionCloseSeconds window) is neither closed again in that
         // window nor at that session's end; it is carried into the next session and closed by that session's exit on
         // session close. Measured on a market replay (SessionCloseProbe, NQ 1-minute bars, Calculate.OnBarClose,
         // ExitOnSessionCloseSeconds 600, 08.-10.12.2026): exit at 22:50:01, re-entry at 22:51:06, held to the next
         // day's exit at 22:50:01, on each of the 3 sessions. Not measured: a strategy that is flat when the window
         // begins and enters inside it (here closed at the next tick, as before).
         if (_lastSessionEndCloseDate >= localT.Date) return 0;
         int closed = CloseSessionPositions(t.Ts, t.Price, t.Bid, t.Ask, boundaryLocal);
         if (closed > 0) _lastSessionEndCloseDate = localT.Date;   // also keeps the tick-driven close at the end out
         return closed;
      }

      /// <summary>[EXIT-CANCELS-ORDERS] the exit on session close cancels every working order of a strategy with
      /// IsExitOnSessionCloseStrategy before it closes the positions - entry limits and stops that live until
      /// cancelled, the stop and target orders, also when the strategy is flat. Measured with a position (probe
      /// sp28/sp28b, market replay realtime, NQ 1-minute bars, 08.-14.12.2026, platform 8.1.9.3: at end - 30 s every
      /// working order Cancelled, then one market "Exit on session close"); the flat case is the platform's own
      /// documentation of the switch ("cancel all strategy generated orders and close all open strategy positions").
      /// Once per session: orders the strategy submits after the exit live on - in realtime the session's last bar
      /// closes with the next session's first tick, and the orders it submits work in that session (sp28b; Historical
      /// would cancel them too, sp28h). Runs at the first trade of the exit window (CloseSessionPositionsBeforeClose)
      /// or, without one, at the first tick after the session end, before that tick can fill anything
      /// (PumpTickCore).</summary>
      private void CancelOrdersAtSessionExit(DateTime sessionDateLocal)
      {
         if (_lastSessionOrderCancelDate >= sessionDateLocal) return;
         _lastSessionOrderCancelDate = sessionDateLocal;
         foreach (var pl in _pendingLimits.ToArray())
            if (ExitsOnSessionClose(pl.Owner, $"working order '{pl.SignalName}'", "[EXIT-CANCELS-ORDERS]"))
               CancelOrder(pl.Owner ?? _hosted[0], pl.NtOrder, "exit on session close");
      }
      private DateTime _lastSessionOrderCancelDate = DateTime.MinValue;

      private double SessionClosePx(ShimPosition pos, double px, double bid, double ask)
      {
         if (!FillAtBbo) return px;
         var side = pos.IsLong ? bid : ask;
         return side > 0 ? side : px;
      }

      /// <summary>[SESSION-CLOSE-GATE] true when the strategy that owns <paramref name="pos"/> has NinjaTrader's
      /// "Exit on session close" (IsExitOnSessionCloseStrategy) set - only such a position is closed at the session
      /// end, as in NinjaTrader; with the switch off NinjaTrader holds the position over the session end and its stop
      /// and target stay active. The owner is the position's own Owner (unmanaged path), or else the single hosted
      /// strategy (the managed path leaves ShimPosition.Owner null; a host runs exactly one strategy). No owner to
      /// ask is an error, never a silent default.</summary>
      private bool ClosesAtSessionEnd(ShimPosition pos)
         => ExitsOnSessionClose(pos.Owner, $"position '{pos.SignalName}'", "[SESSION-CLOSE-GATE]");

      /// <summary>IsExitOnSessionCloseStrategy of the strategy that owns a position or a working order: its own
      /// owner, or else the single hosted strategy. No owner to ask, or an owner that is no strategy, is an error,
      /// never a silent default.</summary>
      private bool ExitsOnSessionClose(object owner, string what, string tag)
      {
         if (owner == null)
         {
            if (_hosted.Count != 1)
               throw new InvalidOperationException(
                  $"{tag} {what} has no owning strategy and the runtime hosts "
                  + $"{_hosted.Count} - no strategy to ask for IsExitOnSessionCloseStrategy.");
            owner = _hosted[0];
         }
         if (owner is not NinjaTrader.NinjaScript.Strategies.Strategy strat)
            throw new InvalidOperationException(
               $"{tag} the owner of {what} is a {owner.GetType().Name}, "
               + "not a strategy - no IsExitOnSessionCloseStrategy to ask.");
         return strat.IsExitOnSessionCloseStrategy;
      }

      /// <summary>[SESSION-CLOSE-GATE] true when at least one open position is closed at the session end.</summary>
      private bool AnyPositionClosesAtSessionEnd()
      {
         foreach (var (_, pos) in _openPositions)
            if (ClosesAtSessionEnd(pos)) return true;
         return false;
      }

      private int CloseSessionPositions(DateTime emergencyTs, double emergencyPx, double emergencyBid,
                                        double emergencyAsk, DateTime boundaryLocal)
      {
         List<string> toClose = null;
         List<ShimPosition> closedPositions = null;
         Dictionary<ShimPosition, ShimTrade> sessionTrades = null;
         foreach (var (label, pos) in _openPositions)
         {
            if (ToSessionLocal(pos.EntryTs) >= boundaryLocal) continue;
            if (!ClosesAtSessionEnd(pos)) continue;   // [SESSION-CLOSE-GATE] NinjaTrader holds it over the end
            TradeLedger.Add(new ShimTrade
            {
               Idx = TradeLedger.Count + 1,
               SignalName = pos.SignalName, EntryBip = pos.EntryBip, ExitBip = pos.EntryBip, MaxPx = pos.MaxPx, MinPx = pos.MinPx,
               EntryTs    = pos.EntryTs,
               EntryPrice = pos.EntryPrice,
               ExitTs     = emergencyTs,
               ExitPrice  = SessionClosePx(pos, emergencyPx, emergencyBid, emergencyAsk),   // [SESSION-CLOSE-BBO]
               Quantity   = pos.Quantity,
               IsLong     = pos.IsLong,
               Commission = CommissionFor(pos.Quantity),

                  EntryBarIdx = pos.EntryBarIdx,

                  ExitBarIdx  = _bars?.Count ?? 0,
               ExitReason = "EmergencyClose",
            });
            // [MANAGED-EXIT-ORDER] a managed exit's trade goes into SystemPerformance at its execution (below)
            if (ManagedOrderEvents && !pos.RaiseOrderEvents)
               (sessionTrades ??= new Dictionary<ShimPosition, ShimTrade>())[pos] = TradeLedger[TradeLedger.Count - 1];
            else
               AppendStrategyTrade(TradeLedger[TradeLedger.Count - 1], "EmergencyClose");
            (toClose ??= new List<string>()).Add(label);
            (closedPositions ??= new List<ShimPosition>()).Add(pos);
            // Flatten Lean's position to match.
            RoutedFillPrice = TradeLedger[TradeLedger.Count - 1].ExitPrice;   // [MIRROR-FILLS]
            if (pos.IsLong)  OrderRouter?.ExitLong(pos.Quantity, "EmergencyClose", pos.SignalName);
            else             OrderRouter?.ExitShort(pos.Quantity, "EmergencyClose", pos.SignalName);
            if ((UnmanagedNt8Events && pos.RaiseOrderEvents) || (ManagedOrderEvents && !pos.RaiseOrderEvents))
            {
               _limitOrigin.Remove(pos.SignalName);   // [NT8-UNMANAGED] / [MANAGED-ORDER-EVENTS] events below
               continue;
            }
            if (_limitOrigin.Remove(pos.SignalName))
               FireLimitExit(pos, "EmergencyClose");
            else if (ExecutionsFromLedger)   // [EXECUTIONS-FROM-LEDGER] exit at the ledger price
               RaiseLedgerFill(pos.Owner, isEntry: false, signal: null, fromSignal: pos.SignalName,
                               exitSignal: "EmergencyClose", isLong: pos.IsLong, qty: pos.Quantity,
                               price: TradeLedger[TradeLedger.Count - 1].ExitPrice, tsUtc: emergencyTs);
         }
         bool nt8Close = UnmanagedNt8Events && closedPositions != null
                         && closedPositions.Exists(p => p.RaiseOrderEvents);
         bool managedClose = ManagedOrderEvents && closedPositions != null
                             && closedPositions.Exists(p => !p.RaiseOrderEvents);
         if (toClose != null)
         {
            foreach (var l in toClose) _openPositions.Remove(l);
            if (!nt8Close && !managedClose) SyncHostedPositions();
         }
         if (managedClose)
         {
            // [MANAGED-ORDER-EVENTS] the exit on session close as an order of the strategy; [MANAGED-EXIT-ORDER] per
            // position: its events and the cancelled stop / target orders with the position before it, then the
            // position fields, the trade in SystemPerformance, the execution, the position event
            var managedClosed = closedPositions.FindAll(p => !p.RaiseOrderEvents);
            for (int i = 0; i < managedClosed.Count; i++)
            {
               var pos = managedClosed[i];
               var closeOrder = new NinjaTrader.Cbi.Order
               {
                  OrderAction = pos.IsLong ? OrderAction.Sell : OrderAction.BuyToCover,
                  Quantity    = pos.Quantity,
                  Name        = "Exit on session close",
                  SignalName  = "Exit on session close",
                  FromEntrySignal = pos.SignalName,
               };
               var closePx = SessionClosePx(pos, emergencyPx, emergencyBid, emergencyAsk);   // [SESSION-CLOSE-BBO]
               ManagedExitOrderFilled(pos.Owner, closeOrder, closePx, pos.Quantity);
               ManagedLegsCancelled(pos);
               var later = managedClosed.GetRange(i + 1, managedClosed.Count - i - 1);
               bool mpChangedM = SyncHostedPositionFields(out int netM, out double lastEntryM, out var newMpM, later)
                                 | _syncNetChanged;
               if (sessionTrades != null && sessionTrades.TryGetValue(pos, out var sessionTrade))
                  AppendStrategyTrade(sessionTrade, "EmergencyClose");
               if (ExecutionsFromLedger)
                  RaiseLedgerFill(pos.Owner, isEntry: false, signal: null, fromSignal: pos.SignalName,
                                  exitSignal: "EmergencyClose", isLong: pos.IsLong, qty: pos.Quantity,
                                  price: closePx, tsUtc: emergencyTs, order: closeOrder);
               if (mpChangedM) RaiseHostedPositionUpdates(netM, lastEntryM, newMpM);
            }
         }
         if (closedPositions != null && !nt8Close)
            foreach (var pos in closedPositions)
               if (pos.RaiseOrderEvents)
               {
                  FireOrderUpdate(pos.Owner, pos.StopOrder,   OrderState.Cancelled, 0, 0);
                  FireOrderUpdate(pos.Owner, pos.TargetOrder, OrderState.Cancelled, 0, 0);
               }
         if (nt8Close)
         {
            bool mpChanged = SyncHostedPositionFields(out int net, out double lastEntry, out var newMp);
            foreach (var pos in closedPositions)
            {
               if (!pos.RaiseOrderEvents) continue;
               FireOrderUpdate(pos.Owner, pos.StopOrder,   OrderState.Cancelled, 0, 0);
               FireOrderUpdate(pos.Owner, pos.TargetOrder, OrderState.Cancelled, 0, 0);
               var closeOrder = new NinjaTrader.Cbi.Order
               {
                  OrderAction = pos.IsLong ? OrderAction.Sell : OrderAction.BuyToCover,
                  OrderType   = OrderType.Market,
                  Quantity    = pos.Quantity,
                  Name        = "Exit on session close",
                  FromEntrySignal = pos.SignalName,
                  Instrument  = DefaultInstrument,
                  Time        = emergencyTs,
               };
               var closePx = SessionClosePx(pos, emergencyPx, emergencyBid, emergencyAsk);   // [SESSION-CLOSE-BBO]
               FireOrderUpdate(pos.Owner, closeOrder, OrderState.Filled, closePx, pos.Quantity);
               FireExitExecution(pos, closeOrder, closeOrder.Name, closePx, newMp);
            }
            if (mpChanged) RaiseHostedPositionUpdates(net, lastEntry, newMp);
         }
         return closedPositions?.Count ?? 0;
      }

      // Check open positions against latest tick — exit on SL/TP hit OR
      // by the emergency close at the daily session end (the latter only for a
      // strategy with IsExitOnSessionCloseStrategy — [SESSION-CLOSE-GATE]).
      /// <summary>[CLOSE-STRATEGY] The strategies that called CloseStrategy, with the signal name the platform names
      /// its closing order after (see StrategyBase.CloseStrategy).</summary>
      private readonly Dictionary<NinjaScriptBase, string> _closedStrategies = new();

      public void CloseStrategy(NinjaScriptBase ns, string signalName)
      {
         if (ns == null || ns.State == State.Terminated) return;
         // the strategy's working orders: limits and stops, then the stop and target orders of its positions
         foreach (var pl in _pendingLimits.ToArray())
            if (pl.Owner == null || ReferenceEquals(pl.Owner, ns)) CancelOrder(ns, pl.NtOrder);
         foreach (var pos in new List<ShimPosition>(_openPositions.Values))
         {
            if (pos.Owner != null && !ReferenceEquals(pos.Owner, ns)) continue;
            ManagedLegsCancelledByClose(pos);
            if (pos.StopOrder != null)  CancelOrder(ns, pos.StopOrder);
            if (pos.TargetOrder != null) CancelOrder(ns, pos.TargetOrder);
            pos.StopLossPx = pos.IsLong ? -FAR_PRICE : FAR_PRICE;
            pos.TakeProfitPx = pos.IsLong ? FAR_PRICE : -FAR_PRICE;
            pos.TrailDistance = double.NaN;
            pos.ParabolicActive = false;
         }
         _closedStrategies[ns] = signalName ?? "";
         WriteLine?.Invoke($"[SHIM][CLOSE-STRATEGY] {ns.Name}: CloseStrategy(\"{signalName}\") at {Now:yyyy-MM-dd HH:mm:ss}Z, "
                           + $"{_openPositions.Count} position(s) close at the next tick");
         DriveLifecycle(ns, State.Terminated);
      }

      /// <summary>[CLOSE-STRATEGY] The platform's market order over the whole position of a strategy that closed
      /// itself, at this tick; the strategy hears nothing of it.</summary>
      private void CloseClosedStrategyPositions(ShimTick t)
      {
         List<string> toClose = null;
         foreach (var (label, pos) in _openPositions)
         {
            var owner = pos.Owner ?? (_hosted.Count == 1 ? _hosted[0] : null);
            if (owner == null || !_closedStrategies.TryGetValue(owner, out var signal)) continue;
            TradeLedger.Add(new ShimTrade
            {
               Idx = TradeLedger.Count + 1,
               SignalName = pos.SignalName, EntryBip = pos.EntryBip, ExitBip = pos.EntryBip, MaxPx = pos.MaxPx, MinPx = pos.MinPx,
               EntryTs    = pos.EntryTs,
               EntryPrice = pos.EntryPrice,
               ExitTs     = t.Ts,
               ExitPrice  = SessionClosePx(pos, t.Price, t.Bid, t.Ask),   // a market order: the side of the book
               Quantity   = pos.Quantity,
               IsLong     = pos.IsLong,
               Commission = CommissionFor(pos.Quantity),
               EntryBarIdx = pos.EntryBarIdx,
               ExitBarIdx  = _bars?.Count ?? 0,
               ExitReason = signal,
            });
            AppendStrategyTrade(TradeLedger[TradeLedger.Count - 1], signal);
            RoutedFillPrice = TradeLedger[TradeLedger.Count - 1].ExitPrice;   // [MIRROR-FILLS]
            if (pos.IsLong) OrderRouter?.ExitLong(pos.Quantity, signal, pos.SignalName);
            else            OrderRouter?.ExitShort(pos.Quantity, signal, pos.SignalName);
            _limitOrigin.Remove(pos.SignalName);
            (toClose ??= new List<string>()).Add(label);
         }
         if (toClose == null) return;
         foreach (var l in toClose) _openPositions.Remove(l);
         SyncHostedPositions();
      }

      private void CheckOpenPositionsExit(ShimTick t)
      {
         var localT  = ToSessionLocal(t.Ts);
         var localMin = (int)localT.TimeOfDay.TotalMinutes;
         bool isAtOrPastSessionEnd = localMin >= SessionEndMinuteOfDay;

         bool closeOnSameDay = isAtOrPastSessionEnd
                               && localT.Date > _lastSessionEndCloseDate
                               && _anchorSessionDate == localT.Date;
         bool closeOnSessionRollover = _anchorSessionDate != DateTime.MinValue
                               && localT.Date > _anchorSessionDate
                               && _anchorSessionDate > _lastSessionEndCloseDate;
         // [SESSION-CLOSE-GATE] only positions of a strategy with IsExitOnSessionCloseStrategy count:
         // when none is open the block is skipped as with no position at all - the anchor keeps tracking
         // and the stop/target check below runs on this tick.
         if ((closeOnSameDay || closeOnSessionRollover)
             && _lastTickTsBeforeSessionEnd != DateTime.MinValue
             && _openPositions.Count > 0
             && AnyPositionClosesAtSessionEnd())
         {
            _lastSessionEndCloseDate = closeOnSessionRollover ? _anchorSessionDate : localT.Date;
            // [ROLLOVER-OWN-SESSION] on the rollover the session that ended is the anchor's: only positions entered
            // before ITS end are closed (at its last price). A position the new session opened belongs to it and is
            // held to that session's own exit (probe sp28b: an order from the last bar, filled in the first second of
            // the new session, held to 22:59:30) - before, the new session's end was the boundary, and such a
            // position was closed at once at the previous session's last price, its exit before its entry (corpus
            // bot 3e7e3a7ff0b7: 10 of 212 trades, none since).
            var boundary = closeOnSessionRollover ? _anchorSessionDate.AddMinutes(SessionEndMinuteOfDay)
                                                  : localT.Date.AddMinutes(SessionEndMinuteOfDay);
            int closed = CloseSessionPositions(_lastTickTsBeforeSessionEnd, _lastTickPxBeforeSessionEnd,
               _lastTickBidBeforeSessionEnd, _lastTickAskBeforeSessionEnd, boundary);
            TickDrivenSessionCloses += closed;
            // Reset the tracker so a stale value can't bleed across days.
            _lastTickTsBeforeSessionEnd = DateTime.MinValue;
            _anchorSessionDate = DateTime.MinValue;   // [STALE-ANCHOR-FIX]
            if (closed > 0) return;
            // nothing of the ended session was open: this tick goes on like any other (tracking, stops, targets)
         }

         if (!isAtOrPastSessionEnd)
         {
            _lastTickTsBeforeSessionEnd = t.Ts;
            _lastTickPxBeforeSessionEnd = t.Price;
            _lastTickBidBeforeSessionEnd = t.Bid;   // [SESSION-CLOSE-BBO]
            _lastTickAskBeforeSessionEnd = t.Ask;
            _anchorSessionDate = localT.Date;   // [STALE-ANCHOR-FIX] track it along
         }

         List<string> slTpClose = null;
         List<(ShimPosition pos, string reason, double exitPx)> nt8Exits = null;   // [NT8-UNMANAGED]
         foreach (var (label, pos) in _openPositions)
         {
            string reason = null;
            double exitPx = 0;
            // [NEXT-EVENT-FILL] a stop already triggered fills in FillTriggeredStops; no further check here
            if (pos.StopTriggerTs != DateTime.MinValue) continue;
            // [NT8-SECOND-GRID] a stop/target change becomes effective at its whole second; a leg is
            // evaluated only from its activation second on (both MinValue/NaN when the grid is off).
            bool slLive = true, tpLive = true;
            if (OrderActivationInUse)   // [ORDER-DELAY] the legs are latent too
            {
               if (!double.IsNaN(pos.PendingStopPx) && t.Ts >= pos.PendingStopActiveTs)
               { pos.StopLossPx = pos.PendingStopPx; pos.PendingStopPx = double.NaN; }
               if (!double.IsNaN(pos.PendingTargetPx) && t.Ts >= pos.PendingTargetActiveTs)
               { pos.TakeProfitPx = pos.PendingTargetPx; pos.PendingTargetPx = double.NaN; }
               slLive = t.Ts >= pos.StopActiveTs;
               tpLive = t.Ts >= pos.TargetActiveTs;
            }
            double trigPx = t.Price;
            // [NT8-SECOND-GRID] NT8's Market Replay triggers a stop on the LAST print and fills the
            // resulting market order on the next market data event (FillTriggeredStops) - so on the
            // grid the trigger stays the trade price even with ExitTriggerAtBbo.
            if (ExitTriggerAtBbo && !Nt8SecondGrid)
            {
               var side = pos.IsLong ? t.Bid : t.Ask;
               if (side > 0) trigPx = side;
            }
            // SetTrailStop: the stop follows every new extreme of the trade price at its distance
            if (!double.IsNaN(pos.TrailDistance) && t.IsLast && t.Price > 0)
            {
               // [ORDER-PRICE-TICK-GRID] the trail stop's level goes on the grid as well (measured for a percent trail)
               var trail = OnTickGrid(pos.IsLong ? t.Price - pos.TrailDistance : t.Price + pos.TrailDistance);
               if (pos.IsLong ? trail > pos.StopLossPx : trail < pos.StopLossPx) pos.StopLossPx = trail;
            }
            // the exit orders at a price of the managed approach (ExitAtPrice) work beside the stop / target
            double slPx = pos.StopLossPx, tpPx = pos.TakeProfitPx;
            string slReason = "SL", tpReason = "TP";
            if (!double.IsNaN(pos.OrderStopPx) && (pos.IsLong ? pos.OrderStopPx > slPx : pos.OrderStopPx < slPx))
            { slPx = pos.OrderStopPx; slReason = "Stop"; }
            if (!double.IsNaN(pos.OrderLimitPx) && (pos.IsLong ? pos.OrderLimitPx < tpPx : pos.OrderLimitPx > tpPx))
            { tpPx = pos.OrderLimitPx; tpReason = "Limit"; }
            bool stopHit = pos.IsLong ? (slLive && trigPx <= slPx) : (slLive && trigPx >= slPx);
            // [STOP-FILL-TRADED] the price before this event, for this position: the stop level is a price that
            // traded only when the market crossed it between that price and this event's
            double prevTrigPx = double.IsNaN(pos.LastTrigPx) ? pos.EntryPrice : pos.LastTrigPx;
            if (trigPx > 0) pos.LastTrigPx = trigPx;
            if (stopHit)
            {
               // [NEXT-EVENT-FILL] on the grid the stop is only TRIGGERED here; its market order fills on
               // the next market data event at that event's price (FillTriggeredStops). Off the grid the
               // level is booked at once, as before.
               if (Nt8SecondGrid) { pos.StopTriggerTs = t.Ts; continue; }
               // [STOP-FILL-TRADED] Off the grid the level is booked only when the market came from the safe side
               // of it (it crossed the level between the price before and this event). A stop that was already
               // beyond the market when this event came - placed or moved there by the strategy (SetStopLoss at a
               // price through the market, a breakeven stop above a falling price) - is a market order: it fills
               // at this event's price. Until 20.12.2026 the level was booked in that case too, a price outside the
               // traded range: corpus bot MNQ_MES_FlagStrategy (6a0d99a674aa, run nt8_r) had 652 of its 769 stop
               // exits outside their minute bar, all of them better than the market (trade 1009: a short's stop
               // filled at 281.36 in the bar 284.015 - 284.641), and showed Calmar 39.55 / Sharpe 13.00 / Sortino
               // 77.51 for the year.
               // [SESSION-OPEN-FILL] [BAR-OPEN-FILL] nothing traded between the previous price and this one: this price fills
               bool crossedHere = !_eventJumps && (pos.IsLong ? prevTrigPx > slPx : prevTrigPx < slPx);
               reason = slReason; exitPx = crossedHere ? slPx : trigPx;
            }
            else if (Nt8LimitQueue && QueueRealtime && Math.Abs(tpPx) < FAR_PRICE)
            {
               // [LIMIT-QUEUE] the target's place in the queue at its level decides; it fills at the level
               if (tpLive && QueueTargetFilled(pos, tpPx, t)) { reason = tpReason; exitPx = tpPx; }
            }
            else if (pos.IsLong ? (tpLive && trigPx >= tpPx) : (tpLive && trigPx <= tpPx))
            {
               // [STOP-FILL-TRADED] likewise a target already through the market when this event came is a
               // marketable limit: it fills at this event's price, not at its worse limit (UnmanagedOCOBracketExample
               // with [UNMANAGED-STOP-ENTRY]: 26 of 109 targets booked outside their minute bar, a long's target
               // at 666.48 in the bar 678.08 - 679.13).
               bool crossedHere = !_eventJumps && (pos.IsLong ? prevTrigPx < tpPx : prevTrigPx > tpPx);
               reason = tpReason; exitPx = crossedHere ? tpPx : trigPx;
            }
            if (reason != null)
               BookExit(label, pos, reason, exitPx, t.Ts, ref slTpClose, ref nt8Exits);
         }
         FinishExits(slTpClose, nt8Exits);
      }

      /// <summary>[LIMIT-QUEUE] one market event (a trade or a quote row) for a working target under Nt8LimitQueue: moves its
      /// queue and says whether it fills on this event. Called once per event and position while the target works.</summary>
      private bool QueueTargetFilled(ShimPosition pos, double L, ShimTick t)
      {
         bool filled = QueueFilled(pos.Queue, sellLimit: pos.IsLong, L, t, "target", pos.SignalName,
                                   out bool trade, out double bid, out double ask, out _);
         if (filled)
         {
            QueueTargetFills++;
            WriteLine?.Invoke(FormattableString.Invariant($"[LIMIT-QUEUE] {(pos.IsLong ? "L" : "S")} sig='{pos.SignalName}' target={L:F2} queue ahead ")
                            + FormattableString.Invariant($"{pos.Queue.Ahead} traded at L {pos.Queue.Traded} - filled on the {(trade ? "trade " + t.Price.ToString("F2", System.Globalization.CultureInfo.InvariantCulture) : "quote row")} ")
                            + FormattableString.Invariant($"at {t.Ts:yyyy-MM-dd HH:mm:ss.ffffff} (bid {bid:F2} ask {ask:F2})"));
         }
         return filled;
      }

      /// <summary>[LIMIT-QUEUE] a quote row (no trade) moves the queues of the working targets and fills those it reaches,
      /// at their level. Only the targets: a quote row triggers no stop (the stop rules of CheckOpenPositionsExit test a
      /// trade's price, which a quote row has none of).</summary>
      private void CheckTargetQueues(ShimTick t)
      {
         if (!QueueRealtime) return;
         List<string> closed = null;
         List<(ShimPosition pos, string reason, double exitPx)> nt8Exits = null;
         foreach (var (label, pos) in _openPositions)
         {
            if (pos.StopTriggerTs != DateTime.MinValue) continue;   // its stop fills first (FillTriggeredStops)
            if (OrderActivationInUse)   // [ORDER-DELAY] as in CheckOpenPositionsExit: a changed target from its second on
            {
               if (!double.IsNaN(pos.PendingTargetPx) && t.Ts >= pos.PendingTargetActiveTs)
               { pos.TakeProfitPx = pos.PendingTargetPx; pos.PendingTargetPx = double.NaN; }
               if (t.Ts < pos.TargetActiveTs) continue;
            }
            double tpPx = pos.TakeProfitPx;
            string tpReason = "TP";
            if (!double.IsNaN(pos.OrderLimitPx) && (pos.IsLong ? pos.OrderLimitPx < tpPx : pos.OrderLimitPx > tpPx))
            { tpPx = pos.OrderLimitPx; tpReason = "Limit"; }
            if (!(Math.Abs(tpPx) < FAR_PRICE)) continue;
            if (!QueueTargetFilled(pos, tpPx, t)) continue;
            BookExit(label, pos, tpReason, tpPx, t.Ts, ref closed, ref nt8Exits);
         }
         FinishExits(closed, nt8Exits);
      }

      private void BookExit(string label, ShimPosition pos, string reason, double exitPx, DateTime exitTs,
                            ref List<string> closed, ref List<(ShimPosition pos, string reason, double exitPx)> nt8Exits)
      {
         TradeLedger.Add(new ShimTrade
         {
            Idx = TradeLedger.Count + 1,
            SignalName = pos.SignalName, EntryBip = pos.EntryBip, ExitBip = pos.EntryBip, MaxPx = pos.MaxPx, MinPx = pos.MinPx,
            EntryTs    = pos.EntryTs,
            EntryPrice = pos.EntryPrice,
            ExitTs     = exitTs,
            ExitPrice  = exitPx,
            Quantity   = pos.Quantity,
            IsLong     = pos.IsLong,
            Commission = CommissionFor(pos.Quantity),
            EntryBarIdx = pos.EntryBarIdx,
            ExitBarIdx  = _bars?.Count ?? 0,
            ExitReason = reason,
         });
         // [MANAGED-EXIT-ORDER] a managed exit's trade goes into SystemPerformance at its execution (FinishExits)
         if (!(ManagedOrderEvents && !pos.RaiseOrderEvents))
            AppendStrategyTrade(TradeLedger[TradeLedger.Count - 1], reason);
         (closed ??= new List<string>()).Add(label);
         RoutedFillPrice = exitPx;   // [MIRROR-FILLS]
         if (pos.IsLong)  OrderRouter?.ExitLong(pos.Quantity, reason, pos.SignalName);
         else             OrderRouter?.ExitShort(pos.Quantity, reason, pos.SignalName);
         if (UnmanagedNt8Events && pos.RaiseOrderEvents)
         {
            // [NT8-UNMANAGED] events fire AFTER the position is removed
            // (FinishExits), in NT8's order; nothing else here.
            _limitOrigin.Remove(pos.SignalName);
            (nt8Exits ??= new List<(ShimPosition, string, double)>()).Add((pos, reason, exitPx));
            return;
         }
         if (ManagedOrderEvents && !pos.RaiseOrderEvents)
         {
            // [MANAGED-ORDER-EVENTS] the events fire in FinishExits, after the position is removed - not inside the
            // caller's loop over the open positions (the strategy may submit or exit there)
            _managedExits.Add((pos, reason, exitPx, exitTs, _limitOrigin.Remove(pos.SignalName),
                               TradeLedger[TradeLedger.Count - 1]));
            return;
         }
         if (_limitOrigin.Remove(pos.SignalName))
            FireLimitExit(pos, reason);
         else if (ExecutionsFromLedger)   // [EXECUTIONS-FROM-LEDGER] exit at the ledger price
            RaiseLedgerFill(pos.Owner, isEntry: false, signal: null, fromSignal: pos.SignalName,
                            exitSignal: reason, isLong: pos.IsLong, qty: pos.Quantity,
                            price: exitPx, tsUtc: exitTs);
         if (pos.RaiseOrderEvents)
         {
            var leg = ExitLegFor(pos, reason);
            FireOrderUpdate(pos.Owner, leg, OrderState.Filled, exitPx, pos.Quantity);
         }
      }

      // [MANAGED-ORDER-EVENTS] exits BookExit booked for managed positions, raised in FinishExits
      private readonly List<(ShimPosition pos, string reason, double exitPx, DateTime exitTs, bool fromLimit, ShimTrade trade)> _managedExits = new();

      /// <summary>Remove the positions BookExit closed and raise the position/execution events
      /// (nothing when `closed` is null).</summary>
      private void FinishExits(List<string> closed, List<(ShimPosition pos, string reason, double exitPx)> nt8Exits)
      {
         if (closed == null) return;
         foreach (var l in closed) _openPositions.Remove(l);
         if (_managedExits.Count > 0)
         {
            // [MANAGED-EXIT-ORDER] as measured: each fill runs through before the next one - the stop / target
            // order fills and the other one is cancelled while the strategy's Position still shows the position
            // before this fill, then the position fields, the trade in SystemPerformance, the execution, the position
            // event (the positions are out of the open list already, so a handler that exits finds none of them)
            var exits = _managedExits.ToArray();
            _managedExits.Clear();
            for (int i = 0; i < exits.Length; i++)
            {
               var (pos, reason, exitPx, exitTs, fromLimit, trade) = exits[i];
               var leg = reason == "SL" ? pos.MStopLeg : reason == "TP" ? pos.MTargetLeg : null;
               ManagedLegFilled(pos, reason, exitPx);
               ManagedLegsCancelled(pos);
               var later = new List<ShimPosition>();
               for (int k = i + 1; k < exits.Length; k++) later.Add(exits[k].pos);
               bool mpChangedM = SyncHostedPositionFields(out int netM, out double lastEntryM, out var newMpM, later)
                                 | _syncNetChanged;
               AppendStrategyTrade(trade, reason);
               if (fromLimit)
                  FireLimitExit(pos, reason, leg);
               else if (ExecutionsFromLedger)
                  RaiseLedgerFill(pos.Owner, isEntry: false, signal: null, fromSignal: pos.SignalName,
                                  exitSignal: reason, isLong: pos.IsLong, qty: pos.Quantity,
                                  price: exitPx, tsUtc: exitTs, order: leg);
               if (mpChangedM) RaiseHostedPositionUpdates(netM, lastEntryM, newMpM);
            }
            if (nt8Exits == null) return;
         }
         if (nt8Exits == null) { SyncHostedPositions(); return; }
         // [NT8-UNMANAGED] Position first, then per closed position
         // OnOrderUpdate(Filled) on the bracket leg and ONE execution with
         // the position AFTER the fill, then OnPositionUpdate.
         bool mpChanged = SyncHostedPositionFields(out int net, out double lastEntry, out var newMp);
         foreach (var (pos, reason, exitPx) in nt8Exits)
         {
            var leg = ExitLegFor(pos, reason);
            FireOrderUpdate(pos.Owner, leg, OrderState.Filled, exitPx, pos.Quantity);
            FireExitExecution(pos, leg, leg?.Name ?? reason, exitPx, newMp);
         }
         if (mpChanged) RaiseHostedPositionUpdates(net, lastEntry, newMp);
      }

      /// <summary>[NEXT-EVENT-FILL] fill the market orders of the stops CheckOpenPositionsExit triggered
      /// on an earlier tick: the price of the first tick of the ORDER'S side after the trigger tick -
      /// its last when it is a trade, its bid (long exit) / ask (short exit) when it is a quote-only
      /// tick (a quote of the other side only is skipped, SideEventPx). Runs for every tick,
      /// before the tick's own trigger checks (see PumpTickCore). Grid only.</summary>
      private void FillTriggeredStops(ShimTick t)
      {
         List<string> closed = null;
         List<(ShimPosition pos, string reason, double exitPx)> nt8Exits = null;
         foreach (var (label, pos) in _openPositions)
         {
            if (pos.StopTriggerTs == DateTime.MinValue || t.Ts <= pos.StopTriggerTs) continue;
            // a long exits with a sell, a short with a buy: the order's side is the opposite of the position's
            double px = SideEventPx(t, orderIsBuy: !pos.IsLong);
            if (px <= 0) continue;   // a quote event of the other side only - not this order's event
            // [MARKET-EXIT-NEXT-EVENT] a market exit the strategy submitted fills the same way, under its name
            string reason = pos.PendingExitOrder != null
               ? (string.IsNullOrEmpty(pos.PendingExitOrder.Name) ? (pos.IsLong ? "ExitLong" : "ExitShort") : pos.PendingExitOrder.Name)
               : "SL";
            // see Nt8SecondGridStopFillWorst
            if (Nt8SecondGridStopFillWorst && reason == "SL")
            {
               double own = t.Price > 0 ? (pos.IsLong ? t.Bid : t.Ask) : 0;
               if (pos.IsLong) { px = Math.Min(px, pos.StopLossPx); if (own > 0) px = Math.Min(px, own); }
               else            { px = Math.Max(px, pos.StopLossPx); if (own > 0) px = Math.Max(px, own); }
            }
            NextEventStopFills++;
            WriteLine?.Invoke($"[STOP-FILL] {(pos.IsLong ? "L" : "S")} sig='{pos.SignalName}' {(reason == "SL" ? $"stop={pos.StopLossPx:F2}" : $"market '{reason}'")} "
                            + $"trigger {pos.StopTriggerTs:yyyy-MM-dd HH:mm:ss.ffffff} fill {t.Ts:HH:mm:ss.ffffff} px={px:F2} on {(t.Price > 0 ? "last" : "book")}");
            BookExit(label, pos, reason, px, t.Ts, ref closed, ref nt8Exits);
         }
         FinishExits(closed, nt8Exits);
      }

      /// <summary>the order whose fill closes the position: a market exit the strategy submitted itself,
      /// else the bracket leg the reason names.</summary>
      private static Order ExitLegFor(ShimPosition pos, string reason)
         => pos.PendingExitOrder ?? (reason == "SL" || reason == "Stop" ? pos.StopOrder : pos.TargetOrder);

      // ---- Output forwarders -----------------------------------------------
      public void Print(NinjaScriptBase from, string msg)
         => WriteLine?.Invoke($"[{from.GetType().Name}] {msg}");
      public void Log(NinjaScriptBase from, string msg, LogLevel level)
         => WriteLine?.Invoke($"[{from.GetType().Name}][{level}] {msg}");
      public void LogShimError(NinjaScriptBase from, string hook, Exception ex)
      {
         WriteLine?.Invoke($"[SHIM][{from.GetType().Name}][{hook}] {ex.GetType().Name}: {ex.Message}");
         if (VerboseErrors && ex.StackTrace != null)
         {
            foreach (var line in ex.StackTrace.Split('\n'))
            {
               WriteLine?.Invoke("    " + line.TrimEnd());
            }
         }
         // [ERROR-TERMINATES] an unhandled exception in one of the strategy's own handlers disables it
         if (TerminateOnError && hook != "Dispatcher action" && _hosted.Contains(from) && from.State != State.Terminated)
         {
            // [READ-BEFORE-FIRST-BAR] In a historical run the platform has loaded the bars before DataLoaded: there
            // Time[0] and Close[0] read bar 0 and nothing throws (measured: CurrentBar -1, Time[0] the time of bar 0,
            // Close[0] its close). The shim streams its data and has no bar yet, so such a read throws here only: it
            // does not disable the strategy (the rest of that OnStateChange still did not run). Not exempt, as
            // measured: an indicator read there (SMA(14)[0], ParabolicSAR[0] threw), any read in the Historical
            // OnStateChange (all four threw), and playback and live runs (all four threw in DataLoaded too).
            if (hook == "OnStateChange" && from.State == State.DataLoaded && !PlaybackMode && !LiveMode
                && ex is ArgumentOutOfRangeException aex && aex.ParamName == "barsAgo" && aex.ActualValue is int ago && ago == 0
                && IsEmptyBarSeriesOf(from.BarsArray, ex.Data["LookbackSeries"]))
            {
               WriteLine?.Invoke($"[SHIM][READ-BEFORE-FIRST-BAR] {from.GetType().Name}: not disabled - its {from.State} read a bar "
                                 + "before the first one, which a historical run of the platform serves with bar 0");
               return;
            }
            WriteLine?.Invoke($"[SHIM][ERROR-TERMINATES] {from.Name}: error in {hook}, "
                              + "the strategy is disabled; its working orders stay and it hears nothing more");
            DriveLifecycle(from, State.Terminated);
         }
      }

      /// <summary>[READ-BEFORE-FIRST-BAR] True when the series is one of the bar series of the script's bars (open, high,
      /// low, close, volume, time) and holds no bar yet.</summary>
      private static bool IsEmptyBarSeriesOf(Bars[] barsArray, object series)
      {
         if (series == null || barsArray == null) return false;
         foreach (var b in barsArray)
         {
            if (b == null || b.Time.Count != 0) continue;
            if (ReferenceEquals(series, b.Open) || ReferenceEquals(series, b.High) || ReferenceEquals(series, b.Low)
                || ReferenceEquals(series, b.Close) || ReferenceEquals(series, b.Volume) || ReferenceEquals(series, b.Time))
               return true;
         }
         return false;
      }

      /// <summary>[ERROR-TERMINATES] As measured on a market replay (Realtime): an unhandled exception in the strategy's
      /// OnBarUpdate ("Error on calling 'OnBarUpdate' method on bar 30") moves it to Terminated and disables it; no
      /// OnBarUpdate, OnOrderUpdate, OnExecutionUpdate or OnPositionUpdate runs again, no order is cancelled and none
      /// closes the position (RealtimeErrorHandling StopCancelClose did nothing): its stop loss and profit target kept
      /// working and filled, a working entry limit filled afterwards and left a position. An exception in OnStateChange
      /// (DataLoaded) disabled the strategy before its first bar. Here such an exception does the same: the strategy's
      /// working orders stay in the market and fill, and the strategy hears of none of it. The same switch stops an
      /// indicator whose OnBarUpdate throws ([INDICATOR-ERROR-TERMINATES], Indicators.cs): it computes no more and reads
      /// of it throw from the next bar, while the strategy goes on.</summary>
      public bool TerminateOnError { get; set; } = true;

      /// <summary>If true, LogShimError prints the full stack trace.</summary>
      public bool VerboseErrors { get; set; }

      /// <summary>Counter: how many OnBarUpdate dispatches actually fired.</summary>
      public int BarUpdateCallCount { get; private set; }
      internal void NotifyBarUpdateCalled(NinjaScriptBase ns) => BarUpdateCallCount++;

      // ---- Data subscriptions --------------------------------------------
      internal void CheckTradingHours(string name)
      {
         if (!string.IsNullOrEmpty(name) && name != TradingHoursName)
            throw new NotSupportedException($"[SHIM] a series with the trading hours '{name}': every series of this run has those of the "
               + $"chart, '{TradingHoursName}'. No fallback.");
      }

      /// <summary>[ORDER-FLOW] A volumetric series: a series of its base period, always one of its own, that keeps the volume of
      /// its bars by price.</summary>
      public void AddVolumetric(string instrument, BarsPeriodType type, int value, NinjaTrader.Data.VolumetricDeltaType deltaType,
                                int ticksPerLevel, int sizeFilter, string tradingHoursName)
      {
         CheckTradingHours(tradingHoursName);
         int before = _secondaries.Count;
         AddDataSeries(instrument, type, value, MarketDataType.Last, true);
         if (_secondaries.Count > before) _secondaries[_secondaries.Count - 1].bars.MakeVolumetric(deltaType, ticksPerLevel, sizeFilter);
      }

      public void AddDataSeries(string instrument, BarsPeriodType type, int value, MarketDataType mdt, bool ofItsOwn = false)
      {
         if (value <= 0) return;
         // [SERIES-MARKET-DATA-TYPE] every series is built from the trade (Last) data; before, a Bid or Ask series got
         // that data without a word.
         if (mdt != MarketDataType.Last)
            throw new NotSupportedException($"[SHIM] AddDataSeries: a {mdt} series is not served - every series of this "
             + "run is built from the trade (Last) data [SERIES-MARKET-DATA-TYPE].");
         if (InstrumentStandIn != null && !string.IsNullOrWhiteSpace(instrument) && !ServesInstrument(instrument))
         {
            var served = _bars?.Instrument ?? DefaultInstrument;
            string msg = $"[SHIM] AddDataSeries: instrument '{instrument}' is not served - this run serves one instrument, "
             + $"'{served?.FullName}'" + (InstrumentStandIn.Count > 0 ? " (standing in for " + string.Join(", ", InstrumentStandIn) + ")" : "")
             + ". A series of another instrument needs that instrument's data; no stand-in [OTHER-INSTRUMENT-SERIES].";
            UnservedInstrument ??= msg;
            throw new NotSupportedException(msg);
         }

         TimeSpan period = TimeSpan.Zero;
         NinjaTrader.NinjaScript.BarsType hosted = null;
         string hostedName = null;
         switch (type)
         {
            case BarsPeriodType.Second: period = TimeSpan.FromSeconds(value); break;
            case BarsPeriodType.Minute: period = TimeSpan.FromMinutes(value); break;
            case BarsPeriodType.Day:    period = TimeSpan.FromDays(value);    break;
            case BarsPeriodType.Range:
#if NINJASHIM_NT8_BARSTYPES
               hosted = new NinjaTrader.NinjaScript.BarsTypes.RangeBarsType(); break;
#else
               throw new NotSupportedException(
                  "[SHIM] AddDataSeries: Range as a secondary series requires NT8's "
                + "@RangeBarsType.cs. This build does not link it (symbol "
                + "NINJASHIM_NT8_BARSTYPES missing) - add the source to the .csproj, "
                + "no rebuild.");
#endif
            case BarsPeriodType.Renko:
#if NINJASHIM_NT8_BARSTYPES
               hosted = new NinjaTrader.NinjaScript.BarsTypes.RenkoBarsType(); break;
#else
               throw new NotSupportedException(
                  "[SHIM] AddDataSeries: Renko as a secondary series requires NT8's "
                + "@RenkoBarsType.cs. This build does not link it (symbol "
                + "NINJASHIM_NT8_BARSTYPES missing) - add the source to the .csproj, "
                + "no rebuild.");
#endif
            case BarsPeriodType.Tick:
#if NINJASHIM_NT8_BARSTYPES
               hosted = new NinjaTrader.NinjaScript.BarsTypes.TickBarsType(); break;
#else
               throw new NotSupportedException(
                  "[SHIM] AddDataSeries: Tick as a secondary series requires NT8's "
                + "@TickBarsType.cs. This build does not link it (symbol "
                + "NINJASHIM_NT8_BARSTYPES missing) - add the source to the .csproj, "
                + "no rebuild.");
#endif
            default:
            {
               var resolved = SecondaryHostedBarsTypeResolver?.Invoke(type, value)
                              ?? (hosted: null, periodTypeName: null);
               if (resolved.hosted != null)
               {
                  hosted = resolved.hosted;
                  hostedName = resolved.periodTypeName;
                  break;
               }
               // 🔴 FAIL-LOUD: a registered series that does not
               // exist makes every number about it worthless — and unnoticed at that.
               throw new NotSupportedException(
                  $"[SHIM] AddDataSeries: bars type {type} ({value}) is not served as a "
                + "secondary series. Time based (Second/Minute/Day), hosted NT8 "
                + "bars types (Renko/Tick/Range) and what SecondaryHostedBarsTypeResolver "
                + "serves are possible. No silent skip - the bot would otherwise "
                + "have carried on without its series.");
            }
         }

         // [DUPLICATE-SERIES] a period added before is a series of its own only when the strategy adds it; an indicator
         // in its State.Configure that adds a period the run has uses that series [HOSTED-INDICATOR-SERIES]
         if (!ofItsOwn && (!DuplicateSeries || _indiInConfigure != null))
         {
            if (_bars?.BarsPeriod != null &&
                _bars.BarsPeriod.BarsPeriodType == type && _bars.BarsPeriod.Value == value)
               return;
            foreach (var sec in _secondaries)
               if (sec.bars.BarsPeriod.BarsPeriodType == type && sec.bars.BarsPeriod.Value == value)
                  return;
         }

         var secBars = new NinjaTrader.Data.Bars
         {
            Instrument = _bars?.Instrument ?? DefaultInstrument,
            BarsPeriod = new NinjaTrader.Data.BarsPeriod { BarsPeriodType = type, Value = value },
            FromDate   = _bars?.FromDate ?? default,
            ToDate     = _bars?.ToDate ?? default,
            LocalWallTimes = Nt8LocalBarTimes,
            TradingHours = NewSessionTradingHours(),   // [NO-UTC-DEFAULT] the session of every series from the one source
         };
         BarStream secStream;
         if (hosted != null)
         {
            // Shadow series as for the primary series: there the bar type works
            // with NT8 semantics (last bar = forming one), only the finished
            // bars are mirrored.
            var secShadow = new NinjaTrader.Data.Bars
            {
               Instrument = secBars.Instrument,
               BarsPeriod = new NinjaTrader.Data.BarsPeriod
                            { BarsPeriodType = type, Value = value },
               IsResetOnNewTradingDay = true,
               LocalWallTimes = secBars.LocalWallTimes,
               // [NO-UTC-DEFAULT] was `_bars?.TradingHours ?? new TradingHours()` (UTC midnight); secBars now
               // carries the real session hours (NewSessionTradingHours).
               TradingHours = secBars.TradingHours,
            };
            if (hostedName != null)
            {
               secBars.BarsPeriod.BarsPeriodTypeName = hostedName;
               secShadow.BarsPeriod.BarsPeriodTypeName = hostedName;
            }
            secStream = new BarStream(secBars, hosted, secShadow)
            {
               SessionTrace = msg => WriteLine?.Invoke(msg),
               EmulateFormingBar = EmulateFormingBar,
            };
            WriteLine?.Invoke($"[SHIM][SECONDARY-HOSTED] {hosted.GetType().Name} "
                            + $"({type} {value}) created as a secondary series.");
         }
         // [TIME-SECONDARY-FORMING] a time secondary carries its forming bar like the primary
         // (AttachPrimaryBars) and the hosted secondaries above: under a Calculate.OnEachTick strategy NT8
         // delivers [0] = the forming bar and [1] = the bar that just closed. Without it [0] was the last
         // CLOSED bar, so an indicator on the series read [1] one bar too old.
         else secStream = new BarStream(secBars, period) { EmulateFormingBar = EmulateFormingBar, SessionBars = SessionBars };
         _secondaries.Add((secBars, secStream));

         // NT8: BarsArray index = AddDataSeries call order (primary = 0).
         // Append to every hosted strategy + the indicator factory so created
         // indicators index the full array.
         foreach (var ns in _hosted)
         {
            var oldBarsArray = ns.BarsArray;
            var oldCurrentBars = ns.CurrentBars;
            ns.BarsArray   = AppendArray(ns.BarsArray, secBars);
            ns.CurrentBars = AppendArray(ns.CurrentBars, -1);
            // [INDICATOR-HOST-ARRAYS] an indicator created before this call (State.Configure, ahead of the
            // AddDataSeries) holds the host's arrays by reference; it must follow the grown ones, or its bar count
            // stays at the old array's value (0) and it never computes past its first bar
            foreach (var indi in _indicators)
            {
               if (ReferenceEquals(indi.CurrentBars, oldCurrentBars)) indi.CurrentBars = ns.CurrentBars;
               if (ReferenceEquals(indi.BarsArray, oldBarsArray)) indi.BarsArray = ns.BarsArray;
            }
            // [HOSTED-INDICATOR-SERIES] the indicator whose State.Configure makes this call is not in _indicators yet
            var cfg = _indiInConfigure;
            if (cfg != null)
            {
               if (ReferenceEquals(cfg.CurrentBars, oldCurrentBars)) cfg.CurrentBars = ns.CurrentBars;
               if (ReferenceEquals(cfg.BarsArray, oldBarsArray)) cfg.BarsArray = ns.BarsArray;
            }
         }
         WriteLine?.Invoke($"[SHIM] AddDataSeries: secondary {type} {value} → BarsArray[{_secondaries.Count}].");
      }

      private static T[] AppendArray<T>(T[] arr, T item)
      {
         int n = arr?.Length ?? 0;
         var grown = new T[n + 1];
         if (n > 0) System.Array.Copy(arr, grown, n);
         grown[n] = item;
         return grown;
      }

      public void RegisterHostedIndicator(
         NinjaTrader.NinjaScript.Indicators.Indicator indi,
         NinjaTrader.NinjaScript.ISeries<double> input,
         NinjaTrader.NinjaScript.NinjaScriptBase caller)
      {
         if (indi == null) return;
         var host = _hosted.Count > 0 ? _hosted[0] : caller;

         indi._runtime    = this;
         indi.Bars        = host?.Bars;
         indi.BarsArray   = host?.BarsArray;
         indi.CurrentBars = host?.CurrentBars;
         if (input != null) indi.Input = input;

         indi._hostIdx = ResolveHostIndex(indi.Input, host, caller);

         if (host?.BarsArray != null && indi._hostIdx >= 0
             && indi._hostIdx < host.BarsArray.Length)
            indi.Bars = host.BarsArray[indi._hostIdx];

         var target = host?.State ?? NinjaTrader.NinjaScript.State.DataLoaded;

         var nspSnapshot = new System.Collections.Generic.List<(System.Reflection.PropertyInfo, object)>();
         foreach (var p in indi.GetType().GetProperties(
                     System.Reflection.BindingFlags.Public | System.Reflection.BindingFlags.Instance))
            if (p.CanRead && p.CanWrite && HasNinjaScriptPropertyAttribute(p))
               nspSnapshot.Add((p, p.GetValue(indi)));

         DriveIndicatorLifecycle(indi, target, afterSetDefaults: () =>
         {
            foreach (var (p, v) in nspSnapshot)
               try { p.SetValue(indi, v); } catch { /* type quirk → keep SetDefaults value */ }
            if (PlotSeriesAtSetDefaults && indi.Plots != null && indi.Plots.Count > 0)
            {
               var early = new NinjaTrader.NinjaScript.Series<double>[indi.Plots.Count];
               for (int i = 0; i < early.Length; i++)
                  early[i] = i < indi.Values.Length && indi.Values[i] != null
                           ? indi.Values[i]
                           : new NinjaTrader.NinjaScript.Series<double>();
               indi.Values = early;
            }
         });

         int plots = indi.Plots != null ? indi.Plots.Count : 0;
         if (plots == 0)
         {
            // No AddPlot: in NT8 Values.Length would be 0 here and every access
            // to Values[0] an index error. That happens only with shim-own
            // classes without an NT8 original; they get ONE series and are
            // reported by name, instead of silently inheriting a wrong column count.
            plots = 1;
            Print(indi, "[SHIM][PLOTS] " + indi.GetType().Name
                      + " declares no plot (no AddPlot). NT8 would have "
                      + "Values.Length = 0 here; the shim creates ONE value series.");
         }
         // One line per indicator: which SERIES it is bound to and how many
         // value series it keeps. Both silently decide every result —
         // an indicator on the wrong series computes the wrong thing flawlessly.
         var _bp = indi.Bars != null ? indi.Bars.BarsPeriod : null;
         Print(indi, "[SHIM][INDICATOR] " + indi.GetType().Name + ": series " + indi._hostIdx
                   + " (" + (_bp != null ? _bp.BarsPeriodType + ":" + _bp.Value : "?") + ")"
                   + ", Plots " + plots);
         var werte = new NinjaTrader.NinjaScript.Series<double>[plots];
         for (int i = 0; i < plots; i++)
         {
            werte[i] = i < indi.Values.Length && indi.Values[i] != null
                     ? indi.Values[i]   // keep the series set in the constructor
                     : new NinjaTrader.NinjaScript.Series<double>();
            werte[i]._plotOwner ??= indi;   // [PLOT-READ-UPDATES] a read of the plot brings the indicator up to date
         }
         indi.Values = werte;

         _indicators.Add(indi);
      }

      private readonly List<NinjaTrader.NinjaScript.Indicators.Indicator> _indicators = new();

      private static bool HasNinjaScriptPropertyAttribute(System.Reflection.PropertyInfo p)
      {
         foreach (var attr in p.GetCustomAttributes(true))
            if (attr.GetType().Name == "NinjaScriptPropertyAttribute") return true;
         return false;
      }

      private void DispatchSecondaryFormingTick(NinjaScriptBase ns, NinjaTrader.Data.Bars bars,
                                                BarStream stream, int seriesIdx, int b, bool firstTick)
      {
         ns.CurrentBars[seriesIdx] = b;
         ns.CurrentBar             = b;
         ns.BarsInProgress         = seriesIdx;
         ns.IsFirstTickOfBar       = firstTick;
         bars.IsFirstBarOfSession  = b == stream.SessionStartIndex;
         DriveHostedIndicators();
         DriveOnEachTickIndicators();
         try { ns.DispatchBarUpdate(); }
         catch (Exception ex) { LogShimError(ns, "OnBarUpdate(secondary, forming)", ex); }
         ns.IsFirstTickOfBar      = false;
         bars.IsFirstBarOfSession = false;
      }

      public void DriveHostedIndicators()
      {
         // index loop (not foreach): an indicator's OnBarUpdate may create+
         // register a new inline indicator (e.g. RSI(macdLine,…)) mid-drive.
         for (int i = 0; i < _indicators.Count; i++) _indicators[i].EnsureUpdated();
      }

      private void DriveOnEachTickIndicators()
      {
         bool all = FormingViewForAllHosted;
         for (int i = 0; i < _indicators.Count; i++)
            if (all || ReadsFormingBar(_indicators[i].Calculate))
               _indicators[i].EnsureUpdated();
      }

      private static readonly NinjaTrader.NinjaScript.State[] _indiLifecycle =
      {
         NinjaTrader.NinjaScript.State.SetDefaults,
         NinjaTrader.NinjaScript.State.Configure,
         NinjaTrader.NinjaScript.State.DataLoaded,
         NinjaTrader.NinjaScript.State.Historical,
         NinjaTrader.NinjaScript.State.Transition,
         NinjaTrader.NinjaScript.State.Realtime,
      };

      private void DriveIndicatorLifecycle(
         NinjaTrader.NinjaScript.Indicators.Indicator indi,
         NinjaTrader.NinjaScript.State target,
         System.Action afterSetDefaults = null)
      {
         foreach (var st in _indiLifecycle)
         {
            var outer = _indiInConfigure;
            if (st == NinjaTrader.NinjaScript.State.Configure) _indiInConfigure = indi;   // [HOSTED-INDICATOR-SERIES]
            try { indi.DispatchStateChange(st); }
            finally { _indiInConfigure = outer; }
            if (st == NinjaTrader.NinjaScript.State.SetDefaults) afterSetDefaults?.Invoke();
            if (st == target) break;
         }
      }

      private int ResolveHostIndex(
         NinjaTrader.NinjaScript.ISeries<double> input,
         NinjaTrader.NinjaScript.NinjaScriptBase host,
         NinjaTrader.NinjaScript.NinjaScriptBase caller)
      {
         var arr = host?.BarsArray;
         if (input != null && arr != null)
            for (int k = 0; k < arr.Length; k++)
               // BarsArray[k] itself (an ISeries<double> of its closes, Data.cs) as well as its price series
               if (arr[k] != null && (object.ReferenceEquals(input, arr[k]) || object.ReferenceEquals(input, arr[k].Close) || object.ReferenceEquals(input, arr[k].Open)
                     || object.ReferenceEquals(input, arr[k].High) || object.ReferenceEquals(input, arr[k].Low)
                     || object.ReferenceEquals(input, arr[k].Volume)))
                  return k;
         // [INPUT-HOST-SERIES] an indicator runs on the bars of its input: an input that is another indicator, one of
         // its plots or one of its own series puts this one on that indicator's bar series. Before, an indicator a
         // strategy builds on an indicator of a secondary series (SMA(ATR(BarsArray[1], 14), 5)) ran on the primary
         // bars and read Input[Period] while its input held fewer values.
         if (input != null)
            for (int i = 0; i < _indicators.Count; i++)
            {
               var other = _indicators[i];
               if (other == null) continue;
               if (object.ReferenceEquals(input, other)) return other._hostIdx;
               if (other.Values != null)
                  for (int v = 0; v < other.Values.Length; v++)
                     if (object.ReferenceEquals(input, other.Values[v])) return other._hostIdx;
               for (int s = 0; s < other._ownedSeries.Count; s++)
                  if (object.ReferenceEquals(input, other._ownedSeries[s])) return other._hostIdx;
            }
         // Computed-series input (e.g. RSI on macdLine): inherit the creating
         // indicator's host series so it advances on the same timeline.
         if (caller is NinjaTrader.NinjaScript.Indicators.Indicator ci) return ci._hostIdx;
         return 0;
      }

      private const double FAR_PRICE = 1e9;

      public int EnterLongCallCount, EnterShortCallCount;

      /// <summary>When true, log a one-line position snapshot every time
      /// EnterLong/EnterShort is called (diagnostics of a strategy's re-entry
      /// gating).</summary>
      public bool DiagPositionsOnEnter { get; set; }

      private void LogPositionsSnapshot(NinjaScriptBase from, string ctx)
      {
         if (!DiagPositionsOnEnter || WriteLine == null) return;
         try
         {
            var posField = from.GetType().GetField("Positions",
               System.Reflection.BindingFlags.Public |
               System.Reflection.BindingFlags.NonPublic |
               System.Reflection.BindingFlags.Instance |
               System.Reflection.BindingFlags.FlattenHierarchy);
            var positions = posField?.GetValue(from) as System.Collections.IEnumerable;
            if (positions == null) return;
            int n = 0, valid = 0;
            string firstLabel = null;
            DateTime firstEntry = default;
            string firstSym = null;
            foreach (var p in positions)
            {
               n++;
               var t = p.GetType();
               var entryT = t.GetProperty("EntryTime")?.GetValue(p);
               var lbl    = t.GetProperty("Label")?.GetValue(p) as string;
               var sym    = t.GetProperty("SymbolName")?.GetValue(p) as string;
               if (entryT is DateTime et && et > DateTime.MinValue) valid++;
               if (n == 1) { firstLabel = lbl; firstEntry = entryT is DateTime ee ? ee : default; firstSym = sym; }
            }
            WriteLine($"[ShimRuntime] {ctx} Positions={n} (valid={valid}) " +
                       $"first[Label='{firstLabel}' EntryTime={firstEntry:HH:mm:ss} SymbolName='{firstSym}']");
         }
         catch (Exception ex)
         {
            WriteLine($"[ShimRuntime] LogPositionsSnapshot failed: {ex.Message}");
         }
      }

      /// <summary>[BARS-REQUIRED-TO-TRADE] As measured on a market replay (BarsRequiredProbe, real time): with
      /// BarsRequiredToTrade 20 the value stayed 20 in every state and on every bar, OnBarUpdate ran from bar 0, and the
      /// market entries of bars 5 and 10, their exits and a limit entry of bar 12 made no order and no order event; the
      /// platform logged one line, at the first of them ("An order placed at ... has been ignored since the order was
      /// submitted before the strategy property BarsRequiredToTrade had been met"); the entry of bar 22 filled. Here every
      /// order method of a strategy (entries, exits, exits at a price, unmanaged orders) is ignored while its primary
      /// series has fewer bars than BarsRequiredToTrade, with one line per strategy. Before, the shim set
      /// BarsRequiredToTrade to 1 after the first 20 trade ticks (about bar 5 of 1-minute bars), so a strategy's own
      /// `CurrentBar &lt; BarsRequiredToTrade` guard let it work from there, and it ignored no order. Which series counts
      /// for a strategy with several series is not measured.</summary>
      private bool BeforeBarsRequired(NinjaScriptBase from)
      {
         if (from == null) return false;   // the order methods' caller, a strategy
         int bar = from.CurrentBars != null && from.CurrentBars.Length > 0 ? from.CurrentBars[0] : from.CurrentBar;
         if (bar >= from.BarsRequiredToTrade) return false;
         BarsRequiredOrdersIgnored++;
         if (_barsRequiredLogged.Add(from))
            WriteLine?.Invoke($"[SHIM][BARS-REQUIRED-TO-TRADE] {from.Name}: an order placed at {Now:yyyy-MM-dd HH:mm:ss} "
                              + $"(bar {bar}) is ignored, BarsRequiredToTrade is {from.BarsRequiredToTrade}; later ones are not logged");
         return true;
      }
      private readonly HashSet<object> _barsRequiredLogged = new();
      public int BarsRequiredOrdersIgnored { get; private set; }

      private bool EntryBlocked(NinjaScriptBase from, bool isLong, string sig)
      {
         if (SeriesWarmup) { WarmupEntriesRefused++; return true; }
         if (_netEntry) return false;   // [UNMANAGED-NET] EntriesPerDirection does not limit unmanaged orders
         int perDirection = 1;
         var handling = NinjaTrader.NinjaScript.EntryHandling.AllEntries;
         if (from is NinjaTrader.NinjaScript.Strategies.Strategy st)
         {
            perDirection = Math.Max(1, st.EntriesPerDirection);
            handling = st.EntryHandling;
         }
         int inDirection = 0, withName = 0;
         bool named = !string.IsNullOrEmpty(sig);
         foreach (var p in _openPositions.Values)
            if (p.IsLong == isLong) { inDirection++; if (named && p.SignalName == sig) withName++; }
         foreach (var pe in _pendingEntries)
            if (pe.IsLong == isLong) { inDirection++; if (named && pe.SignalName == sig) withName++; }
         foreach (var pl in _pendingLimits)
            if (pl.IsLong == isLong) { inDirection++; if (named && pl.SignalName == sig) withName++; }
         if (withName > 0) return true;                       // label collision (see above)
         return handling == NinjaTrader.NinjaScript.EntryHandling.UniqueEntries
            ? withName >= perDirection
            : inDirection >= perDirection;
      }

      /// <summary>NT8's managed approach: an entry against an open position first closes that position with a
      /// market order named "Close position", then enters (the reversal of EnterLong / EnterShort).</summary>
      private void CloseOpposite(NinjaScriptBase from, int bip, bool enteringLong, double price = double.NaN)
      {
         if (_netEntry) return;   // [UNMANAGED-NET] the fill nets the position (NetFillAgainst), it is not reversed
         var opposite = new List<ShimPosition>();
         foreach (var p in _openPositions.Values)
            if (p.IsLong != enteringLong) opposite.Add(p);
         foreach (var p in opposite)
            if (enteringLong) ExitShort(from, bip, p.Quantity, "Close position", p.SignalName, price);
            else              ExitLong(from, bip, p.Quantity, "Close position", p.SignalName, price);
      }

      /// <summary>Protection of a new position: the values set for every entry (SetStopLoss etc. without a signal
      /// name), overlaid by the values set for its signal name. A stop loss takes precedence over a trailing stop,
      /// as in NT8.</summary>
      private void ApplyProtection(ShimPosition pos, bool has, PendingProtection own, double lastAtSubmit = double.NaN)
      {
         var pp = _allProtection;
         if (has)
         {
            if (own.SlSet) { pp.SlSet = true; pp.SlMode = own.SlMode; pp.SlValue = own.SlValue; }
            if (own.TpSet) { pp.TpSet = true; pp.TpMode = own.TpMode; pp.TpValue = own.TpValue; }
            if (own.TrailSet) { pp.TrailSet = true; pp.TrailMode = own.TrailMode; pp.TrailValue = own.TrailValue; }
            if (own.ParaSet)
            {
               pp.ParaSet = true; pp.ParaMode = own.ParaMode; pp.ParaValue = own.ParaValue;
               pp.ParaA0 = own.ParaA0; pp.ParaAMax = own.ParaAMax; pp.ParaAStep = own.ParaAStep;
            }
         }
         // [BRACKET-FROM-ENTRY] the stop and target come from the call for this signal name when it set them
         bool stopOwn = pp.SlSet ? has && own.SlSet : pp.ParaSet ? has && own.ParaSet : has && own.TrailSet;
         pos.StopFromSignal = stopOwn ? pos.SignalName : "";
         pos.TargetFromSignal = has && own.TpSet ? pos.SignalName : "";
         if (pp.SlSet)
            pos.StopLossPx = ResolveStopPrice(pos, pp.SlMode, pp.SlValue, isLossSide: true);
         else if (pp.ParaSet)   // a parabolic stop before a trailing stop of the same entry: not measured
            StartParabolicStop(pos, pp.ParaMode, pp.ParaValue, pp.ParaA0, pp.ParaAMax, pp.ParaAStep,
                               lastAtSubmit > 0 ? lastAtSubmit : LastPrice);
         else if (pp.TrailSet)
         {
            pos.StopLossPx = ResolveStopPrice(pos, pp.TrailMode, pp.TrailValue, isLossSide: true);
            pos.TrailDistance = Math.Abs(pos.EntryPrice - pos.StopLossPx);
         }
         if (pp.TpSet)
            pos.TakeProfitPx = ResolveStopPrice(pos, pp.TpMode, pp.TpValue, isLossSide: false);
      }

      /// <summary>The managed approach's exit orders at a price (ExitLongStopMarket, ExitLongLimit, ExitLongStopLimit
      /// and the short ones): they work on the open positions of their direction (all of them, or the entry named by
      /// fromEntrySignal) until the position closes or, unless they live until cancelled, the strategy does not
      /// submit them again on the next bar. A stop-limit exit is handled as its stop.</summary>
      public Order ExitAtPrice(NinjaScriptBase from, bool exitsLong, bool isStop, double price, string signalName,
                               string fromEntrySignal, bool liveUntilCancelled)
      {
         if (BeforeBarsRequired(from)) return null;   // [BARS-REQUIRED-TO-TRADE]
         if (PricedExitIgnored(from, exitsLong, fromEntrySignal)) return null;   // [MANAGED-ORDER-RULES]
         price = OnTickGrid(price);   // [ORDER-PRICE-TICK-GRID]
         foreach (var p in _openPositions.Values)
         {
            if (p.IsLong != exitsLong) continue;
            if (!string.IsNullOrEmpty(fromEntrySignal) && p.SignalName != fromEntrySignal) continue;
            if (isStop) { p.OrderStopPx = price; p.OrderStopBar = ClosedBarIndex; p.OrderStopLive = liveUntilCancelled; }
            else { p.OrderLimitPx = price; p.OrderLimitBar = ClosedBarIndex; p.OrderLimitLive = liveUntilCancelled; }
         }
         return new Order
         {
            OrderAction = exitsLong ? OrderAction.Sell : OrderAction.BuyToCover,
            OrderType = isStop ? OrderType.StopMarket : OrderType.Limit,
            LimitPrice = isStop ? 0 : price, StopPrice = isStop ? price : 0,
            SignalName = signalName, Name = signalName, FromEntrySignal = fromEntrySignal,
            Instrument = DefaultInstrument, OrderState = OrderState.Working, Time = ScriptTime(Now),
         };
      }

      /// <summary>NT8 cancels a working order of the managed approach that is not live until cancelled when the
      /// strategy does not submit it again while processing the next bar: called after OnBarUpdate of a primary bar.</summary>
      private void ExpireManagedOrders()
      {
         int bar = ClosedBarIndex;
         // [ORDER-SCAN-SNAPSHOT] a fill or cancellation below raises the script's events, which may cancel or submit
         // orders: run over a snapshot and skip an order that is gone by its turn
         var scan = _pendingLimits.ToArray();
         for (int k = scan.Length - 1; k >= 0; k--)
         {
            var w = scan[k];
            int i = _pendingLimits.IndexOf(w);
            if (i < 0) continue;
            if (w.LiveUntilCancelled || w.SubmitBar >= bar) continue;
            _pendingLimits.RemoveAt(i);
            w.NtOrder.OrderState = OrderState.Cancelled;
            CancelPriceOrder(w.Owner, w.NtOrder, w.RaiseOrderEvents);   // [MANAGED-ORDER-EVENTS] the cancel sequence
         }
         foreach (var p in _openPositions.Values)
         {
            if (!double.IsNaN(p.OrderStopPx) && !p.OrderStopLive && p.OrderStopBar < bar) p.OrderStopPx = double.NaN;
            if (!double.IsNaN(p.OrderLimitPx) && !p.OrderLimitLive && p.OrderLimitBar < bar) p.OrderLimitPx = double.NaN;
         }
      }

      /// <summary>Bars since the last entry (exit) execution of the primary series, of all entries or of the named one;
      /// -1 when there was none. executionsAgo counts back over earlier executions (0 = the last).</summary>
      public int BarsSinceExecution(bool entry, string signalName, int executionsAgo)
      {
         var bars = new List<int>();
         foreach (var tr in TradeLedger)
            if (string.IsNullOrEmpty(signalName) || tr.SignalName == signalName)
               bars.Add(entry ? tr.EntryBarIdx : tr.ExitBarIdx);
         if (entry)
            foreach (var p in _openPositions.Values)
               if (string.IsNullOrEmpty(signalName) || p.SignalName == signalName)
                  bars.Add(p.EntryBarIdx);
         if (bars.Count <= executionsAgo) return -1;
         bars.Sort();
         return Math.Max(0, ClosedBarIndex - bars[bars.Count - 1 - Math.Max(0, executionsAgo)]);
      }

      public Order EnterLong(NinjaScriptBase from, int bip, int qty, string sig)
      {
         EnterLongCallCount++;
         if (BeforeBarsRequired(from)) return null;   // [BARS-REQUIRED-TO-TRADE]
         qty = EntryQuantity(qty);   // [ORDER-QUANTITY-MODE]
         if (EntryBlocked(from, isLong: true, sig)) return null;   // NT8 EntriesPerDirection / EntryHandling of the strategy
         CloseOpposite(from, bip, enteringLong: true);
         LogPositionsSnapshot(from, $"EnterLong sig='{sig}'");
         var label = string.IsNullOrEmpty(sig) ? UnnamedEntryLabel("long_") : sig;
         EnqueuePendingEntry(label, isLong: true, qty, bip);
         var ntOrder = new Order
         {
            OrderAction = OrderAction.Buy,
            OrderType = OrderType.Market,
            Quantity = qty,
            SignalName = label,
            Name = string.IsNullOrEmpty(sig) ? DefaultOrderName(true, true, sig) : label,   // [DEFAULT-ORDER-NAMES]
            Instrument = DefaultInstrument,
            OrderState = OrderState.Working,
         };
         _lastEnqueuedEntry.NtOrder = ntOrder;   // the fill updates the strategy's own order object
         if (_netEntry) NetEntryPrepare(from, ntOrder);   // [UNMANAGED-NET]
         ManagedEntrySubmitted(from, ntOrder);   // [MANAGED-ORDER-EVENTS]
         RoutedFillPrice = EntryFillPrice(_lastEnqueuedEntry, null);   // [MIRROR-FILLS]
         OrderRouter?.MarketLong(qty, label);
         FillEntryInCall(from);   // [FILL-IN-CALL]
         return ntOrder;
      }

      public Order EnterShort(NinjaScriptBase from, int bip, int qty, string sig)
      {
         EnterShortCallCount++;
         if (BeforeBarsRequired(from)) return null;   // [BARS-REQUIRED-TO-TRADE]
         qty = EntryQuantity(qty);   // [ORDER-QUANTITY-MODE]
         if (EntryBlocked(from, isLong: false, sig)) return null;  // NT8 EntriesPerDirection / EntryHandling of the strategy
         CloseOpposite(from, bip, enteringLong: false);
         LogPositionsSnapshot(from, $"EnterShort sig='{sig}'");
         var label = string.IsNullOrEmpty(sig) ? UnnamedEntryLabel("short_") : sig;
         EnqueuePendingEntry(label, isLong: false, qty, bip);
         var ntOrder = new Order
         {
            OrderAction = OrderAction.SellShort,
            OrderType = OrderType.Market,
            Quantity = qty,
            SignalName = label,
            Name = string.IsNullOrEmpty(sig) ? DefaultOrderName(false, true, sig) : label,   // [DEFAULT-ORDER-NAMES]
            Instrument = DefaultInstrument,
            OrderState = OrderState.Working,
         };
         _lastEnqueuedEntry.NtOrder = ntOrder;   // the fill updates the strategy's own order object
         if (_netEntry) NetEntryPrepare(from, ntOrder);   // [UNMANAGED-NET]
         ManagedEntrySubmitted(from, ntOrder);   // [MANAGED-ORDER-EVENTS]
         // Entry MarketOrder only. SL/TP via CheckOpenPositionsExit
         // tick-check — see EnterLong comment.
         RoutedFillPrice = EntryFillPrice(_lastEnqueuedEntry, null);   // [MIRROR-FILLS]
         OrderRouter?.MarketShort(qty, label);
         FillEntryInCall(from);   // [FILL-IN-CALL]
         return ntOrder;
      }

      /// <summary>[ORDER-QUANTITY-MODE] A managed entry gets its quantity from Strategy.EntryQuantity (the measured
      /// SetOrderQuantity rule, always 1 or more). Below 1 here is an unmanaged entry, whose quantity 0 or negative is
      /// not measured: it throws, no order is submitted (passed on, a negative quantity reached the engine as the
      /// opposite order, and the engine stopped the run at 0). The strategy's handler logs the error and the run goes
      /// on without that entry. An exit of quantity 0 closes the whole entry ([PARTIAL-EXIT] ExitQuantity), as
      /// measured.</summary>
      private static int EntryQuantity(int qty)
      {
         if (qty < 1)
            throw new NotSupportedException($"[SHIM] unmanaged entry with quantity {qty}: what the platform does with "
             + "it is not measured; no order is submitted [ORDER-QUANTITY-MODE].");
         return qty;
      }

      /// <summary>[DEFAULT-ORDER-NAMES] The name the platform gives a market order without a signal name, measured on
      /// a market replay (OrderNameProbe, SyncFillProbe): EnterLong 'Buy', EnterShort 'Sell short', ExitLong 'Sell',
      /// ExitShort 'Buy to cover' - the name of the order and of its execution. An unnamed entry keeps its own
      /// internal label as SignalName (the positions are told apart by it).</summary>
      internal static string DefaultOrderName(bool isLong, bool isEntry, string sig)
         => !string.IsNullOrEmpty(sig) ? sig
          : isEntry ? (isLong ? "Buy" : "Sell short")
          : (isLong ? "Sell" : "Buy to cover");

      /// <summary>[UNNAMED-ENTRY-LABELS] The internal label of an entry without a signal name: prefix + (closed
      /// trades + 1), with a suffix when an open or pending entry holds that label already - two unnamed entries
      /// before a trade closes (EntriesPerDirection 2) are two positions, as on the platform; with one label the
      /// second overwrote the first while the broker held both.</summary>
      private string UnnamedEntryLabel(string prefix)
      {
         string baseLabel = prefix + (TradeLedger.Count + 1).ToString(System.Globalization.CultureInfo.InvariantCulture);
         string label = baseLabel;
         for (int k = 2; LabelInUse(label); k++)
            label = baseLabel + "_" + k.ToString(System.Globalization.CultureInfo.InvariantCulture);
         return label;
      }

      private bool LabelInUse(string label)
      {
         if (_openPositions.ContainsKey(label)) return true;
         foreach (var e in _pendingEntries) if (e.SignalName == label) return true;
         return false;
      }

      private void EnqueuePendingEntry(string label, bool isLong, int qty, int bip)
      {
         var entry = new PendingEntry
         {
            SignalName  = label,
            Bip         = bip,
            IsLong      = isLong,
            Quantity    = qty,
            SubmitTs    = Now,
            ActiveTs    = ActivationFor(Now),   // [NT8-SECOND-GRID]
            SubmitBid   = LastBid,
            SubmitAsk   = LastAsk,
            SubmitPrice = LastPrice,
            SubmitGridBid = GridBid,   // see Nt8SecondGridEntryAtGridBook
            SubmitGridAsk = GridAsk,
            HeldFromPause = _inPause,  // [PAUSE-QUOTES]
         };
         if (_inPause) PauseCallsHeld++;
         if (_pendingProtection.TryGetValue(label, out var pp))
         {
            entry.Protection    = pp;   // NT8: the values stay for the next entry of this name as well
            entry.HasProtection = true;
         }
         _pendingEntries.Enqueue(entry);
         _lastEnqueuedEntry = entry;
      }

      private void FireOrderUpdate(NinjaScriptBase owner, Order o, OrderState st,
                                   double avgFill, int filled)
         => FireOrderUpdate(owner, o, st, avgFill, filled, ErrorCode.NoError, "");

      /// <summary>OnOrderUpdate on the strategy; `error`/`nativeError` carry NT8's rejection of a change
      /// ([STOP-CHANGE-REJECT]: ErrorCode.UnableToChangeOrder with the original order in its old state).</summary>
      private void FireOrderUpdate(NinjaScriptBase owner, Order o, OrderState st,
                                   double avgFill, int filled, ErrorCode error, string nativeError)
      {
         if (o == null) return;
         o.OrderState = st;
         if (st == OrderState.Filled) { o.AverageFillPrice = avgFill; o.Filled = filled; }
         var strat = owner as NinjaTrader.NinjaScript.Strategies.Strategy;
         if (strat == null)
            foreach (var ns in _hosted)
               if (ns is NinjaTrader.NinjaScript.Strategies.Strategy s) { strat = s; break; }
         if (strat == null) return;
         try
         {
            strat.RaiseOrderUpdate(o, o.LimitPrice, o.StopPrice, o.Quantity, filled,
               avgFill, st, ScriptTime(Now), error, nativeError ?? "");   // [SCRIPT-TIME-ZONE]
         }
         catch (Exception ex) { LogShimError((NinjaScriptBase)strat, "OnOrderUpdate", ex); }
      }

      /// <summary>The price a market entry fills at: the submit tick's price, or its side of the book with
      /// [FILL-AT-BBO]; with FillAtNextTick the price of the tick t it is finalised on, or that tick's side of the
      /// book. t = null asks at the submit ([MIRROR-FILLS]: the router gets the entry then): NaN when the price
      /// depends on the later tick, or when the second grid's book is missing (FinalisePendingEntries stops the run
      /// there).</summary>
      private double EntryFillPrice(PendingEntry p, ShimTick t)
      {
         // see Nt8SecondGridEntryAtGridBook: the book of the submit second, stamped at the submit tick
         if (Nt8SecondGrid && Nt8SecondGridEntryAtGridBook)
         {
            double gb = p.IsLong ? p.SubmitGridAsk : p.SubmitGridBid;
            if (gb > 0) return gb;
            if (t == null) return double.NaN;
            throw new InvalidOperationException("[GRID-ENTRY-BOOK] entry '" + p.SignalName + "' submitted at "
               + p.SubmitTs.ToString("yyyy-MM-dd HH:mm:ss.fff") + " without a grid book (GridBid/GridAsk "
               + p.SubmitGridBid + "/" + p.SubmitGridAsk + ") - no fill price. No fallback.");
         }
         // [PAUSE-QUOTES] a market entry of the pause fills at the first trade of the session, at its price (the opening
         // print on the platform's market replay, MNQ 07.01.2026: filled at 18:00:00.034 at the print, not at the book)
         if (p.HeldFromPause) return t == null ? double.NaN : t.Price;
         bool atTick = FillAtNextTick;
         if (atTick && t == null) return double.NaN;
         // [FILL-AT-BBO] Entry on the buy side for a long, on the sell side for a short. The submit tick's BBO is
         // carried along in the pending record (SubmitBid/SubmitAsk), so no falling back to the CURRENT tick - the
         // fill belongs to the submit moment.
         double fillPrice = atTick ? t.Price : p.SubmitPrice;
         if (FillAtBbo)
         {
            var bbo = atTick ? (p.IsLong ? t.Ask : t.Bid)
                                     : (p.IsLong ? p.SubmitAsk : p.SubmitBid);
            if (bbo > 0) fillPrice = bbo;
         }
         return fillPrice;
      }

      private void FinalisePendingEntries(ShimTick t)
      {
         if (_pendingEntries.Count == 0) return;
         var snapshot = new List<PendingEntry>();
         while (_pendingEntries.Count > 0) snapshot.Add(_pendingEntries.Dequeue());

         foreach (var p in snapshot)
         {
            // [NT8-SECOND-GRID] a market entry is working from the next whole second - not before
            if (OrderActivationInUse && t.Ts < p.ActiveTs) { _pendingEntries.Enqueue(p); continue; }
            // [PAUSE-QUOTES] an entry of the pause waits for the first trade of the session
            if (p.HeldFromPause && (_inPause || t == null || !t.IsLast)) { _pendingEntries.Enqueue(p); continue; }
            DateTime fillTs    = FillAtNextTick || p.HeldFromPause ? t.Ts : p.SubmitTs;
            double fillPrice = EntryFillPrice(p, t);
            if (Nt8SecondGrid && Nt8SecondGridEntryAtGridBook) fillTs = p.SubmitTs;   // see EntryFillPrice
            int orderQty = p.Quantity;
            if (UnmanagedNetPosition && UnmanagedNt8Events && p.RaiseOrderEvents && p.NtOrder != null)
            {
               // [UNMANAGED-NET] the entry closes an open position against it first
               int rest = NetFillAgainst(p.Owner, p.Bip, p.IsLong, p.Quantity, p.NtOrder, fillPrice);
               if (rest == 0)
               {
                  bool mpChangedN = SyncHostedPositionFields(out int netN, out double lastEntryN, out var newMpN);
                  FireOrderUpdate(p.Owner, p.NtOrder, OrderState.Filled, fillPrice, orderQty);
                  FireLimitExecution(p.Owner, p.NtOrder, fillPrice, orderQty, p.IsLong, isExit: true, idSuffix: "_net");
                  if (mpChangedN) RaiseHostedPositionUpdates(netN, lastEntryN, newMpN);
                  continue;
               }
               p.Quantity = rest;   // the lot opens with the rest
            }
            // [MANAGED-ORDER-RULES] a market entry always reverses: of a long and a short market entry submitted in one
            // call the second closes the position the first one has just opened. In real time EnterLong / EnterShort does
            // it itself, as the first entry fills inside its call. Before, the strategy held a long and a short at once,
            // each with its stop and target (10 of 448 trading files of a corpus pass, one with half of its trades).
            if (OrderRulesOn && !p.RaiseOrderEvents)
            {
               int booked = TradeLedger.Count;
               CloseOpposite(p.Owner, p.Bip, enteringLong: p.IsLong, price: fillPrice);
               for (int i = booked; i < TradeLedger.Count; i++) TradeLedger[i].ExitTs = fillTs;   // closed by this entry's fill
            }
            var pos = new ShimPosition
            {
               SignalName   = p.SignalName,
               EntryTs      = fillTs,
               EntryPrice   = fillPrice,
               EntryBarIdx  = _bars?.Count ?? 0,   // [BARINDEX] primary series
               EntryBip     = p.Bip,
               StopActiveTs   = LegActivationFor(t.Ts),   // [NT8-SECOND-GRID]
               TargetActiveTs = LegActivationFor(t.Ts),

               Quantity     = p.Quantity,
               IsLong       = p.IsLong,
               StopLossPx   = p.IsLong ? -FAR_PRICE :  FAR_PRICE,
               TakeProfitPx = p.IsLong ?  FAR_PRICE : -FAR_PRICE,
            };
            // [MANAGED-ORDER-RULES] while a priced entry of the other direction works the entry gets no Set orders
            bool oppositeWorks = OrderRulesOn && !p.RaiseOrderEvents && OppositePricedEntryWorks(p.IsLong);
            if (ProtectionAtFill) p.HasProtection = _pendingProtection.TryGetValue(p.SignalName, out p.Protection);
            if (!oppositeWorks) ApplyProtection(pos, p.HasProtection, p.Protection, p.SubmitPrice);
            _openPositions[p.SignalName] = pos;
            pos.EntryOrder       = p.NtOrder;
            pos.Owner            = p.Owner;
            pos.RaiseOrderEvents = p.RaiseOrderEvents;
            if (p.NtOrder != null && !p.RaiseOrderEvents && !ManagedOrderEvents)
            {
               // [MIT-ORDERS] the strategy's own order object of a touched market-if-touched entry (with
               // [MANAGED-ORDER-EVENTS] its Filled event sets these: the platform's order shows filled 0 at 0 in
               // Submitted, Accepted and Working, ParaProbe on a market replay)
               p.NtOrder.OrderState = OrderState.Filled; p.NtOrder.AverageFillPrice = fillPrice; p.NtOrder.Filled = p.Quantity;
            }
            if (UnmanagedNt8Events && p.RaiseOrderEvents)
            {
               // [NT8-UNMANAGED] as in CheckPendingLimits: fields first,
               // OnOrderUpdate(Filled), ONE ledger execution at the ledger fill
               // price (not the engine mirror's), then OnPositionUpdate.
               bool mpChanged = SyncHostedPositionFields(out int net, out double lastEntry, out var newMp);
               FireOrderUpdate(p.Owner, p.NtOrder, OrderState.Filled, fillPrice, orderQty);
               FireLimitExecution(p.Owner, p.NtOrder, fillPrice, orderQty, p.IsLong);   // [UNMANAGED-NET] one execution
               if (mpChanged) RaiseHostedPositionUpdates(net, lastEntry, newMp);
               continue;
            }
            if (ManagedOrderEvents && !p.RaiseOrderEvents)
            {
               // [MANAGED-ORDER-EVENTS] as measured: the entry's events (the strategy's Position still shows the state
               // before the fill), then the position fields, its stop / target orders, its execution, the position
               // event
               ManagedEntryFilled(p.Owner, p.NtOrder, fillPrice, p.Quantity);
               bool mpChangedM = SyncHostedPositionFields(out int netM, out double lastEntryM, out var newMpM)
                                 | _syncNetChanged;   // [MANAGED-EXIT-ORDER] a quantity change raises it too
               if (_openPositions.TryGetValue(p.SignalName, out var opened) && ReferenceEquals(opened, pos))
                  ManagedLegsSubmit(pos);
               if (oppositeWorks) CancelOppositePricedEntries(p.IsLong);   // [MANAGED-ORDER-RULES]
               if (ExecutionsFromLedger)
                  RaiseLedgerFill(p.Owner, isEntry: true, signal: p.SignalName, fromSignal: null,
                                  exitSignal: null, isLong: p.IsLong, qty: p.Quantity,
                                  price: fillPrice, tsUtc: fillTs, order: p.NtOrder);
               if (mpChangedM) RaiseHostedPositionUpdates(netM, lastEntryM, newMpM);
               continue;
            }
            SyncHostedPositions();
            if (p.RaiseOrderEvents)
               FireOrderUpdate(p.Owner, p.NtOrder, OrderState.Filled, fillPrice, p.Quantity);
            // [EXECUTIONS-FROM-LEDGER] the entry execution at the ledger fill
            // (price and tick), where the mirror used to raise it at submit.
            if (ExecutionsFromLedger)
               RaiseLedgerFill(p.Owner, isEntry: true, signal: p.SignalName, fromSignal: null,
                               exitSignal: null, isLong: p.IsLong, qty: p.Quantity,
                               price: fillPrice, tsUtc: fillTs);
         }
      }

      public Order EnterLongLimit(NinjaScriptBase from, int bip, int qty, double limitPrice, string sig,
                                  bool liveUntilCancelled = true)
         => EnterLimitImpl(from, qty, limitPrice, isLong: true, sig, liveUntilCancelled: liveUntilCancelled, bip: bip);
      public Order EnterShortLimit(NinjaScriptBase from, int bip, int qty, double limitPrice, string sig,
                                   bool liveUntilCancelled = true)
         => EnterLimitImpl(from, qty, limitPrice, isLong: false, sig, liveUntilCancelled: liveUntilCancelled, bip: bip);
      /// <summary>[STOP-LIMIT-ENTRY] Stop-limit entries (EnterLongStopLimit, EnterShortStopLimit; unmanaged
      /// OrderType.StopLimit): triggered like a stop entry, filled at the limit (CheckPendingLimits).</summary>
      public Order EnterLongStopLimit(NinjaScriptBase from, int bip, int qty, double limitPrice, double stopPrice,
                                      string sig, bool liveUntilCancelled)
         => EnterLimitImpl(from, qty, stopPrice, isLong: true, sig, isStop: true, liveUntilCancelled: liveUntilCancelled,
                           bip: bip, stopLimitPx: limitPrice);
      public Order EnterShortStopLimit(NinjaScriptBase from, int bip, int qty, double limitPrice, double stopPrice,
                                       string sig, bool liveUntilCancelled)
         => EnterLimitImpl(from, qty, stopPrice, isLong: false, sig, isStop: true, liveUntilCancelled: liveUntilCancelled,
                           bip: bip, stopLimitPx: limitPrice);
      /// <summary>Stop entries of the managed approach (EnterLongStopMarket, EnterShortStopMarket).</summary>
      public Order EnterLongStop(NinjaScriptBase from, int bip, int qty, double stopPrice, string sig,
                                 bool liveUntilCancelled)
         => EnterLimitImpl(from, qty, stopPrice, isLong: true, sig, isStop: true, liveUntilCancelled: liveUntilCancelled, bip: bip);
      public Order EnterShortStop(NinjaScriptBase from, int bip, int qty, double stopPrice, string sig,
                                  bool liveUntilCancelled)
         => EnterLimitImpl(from, qty, stopPrice, isLong: false, sig, isStop: true, liveUntilCancelled: liveUntilCancelled, bip: bip);

      /// <summary>[MIT-ORDERS] Market-if-touched entries (EnterLongMIT, EnterShortMIT; unmanaged OrderType.MIT). Measured
      /// on a replay of the platform (8 orders against the recorded trades and quotes): a trade at or through the trigger
      /// - a buy's at or below it, a sell's at or above it, the trade the order was submitted on included - turns the
      /// order into a market order, which filled at the ask (buy) or bid (sell) of the next event, above or below the
      /// trigger as the book stood. Here the touched order becomes a market entry and fills like EnterLong/EnterShort.
      /// </summary>
      public Order EnterLongMit(NinjaScriptBase from, int bip, int qty, double triggerPrice, string sig,
                                bool liveUntilCancelled)
         => SubmitMit(from, bip, qty, triggerPrice, isLong: true, sig, liveUntilCancelled);
      public Order EnterShortMit(NinjaScriptBase from, int bip, int qty, double triggerPrice, string sig,
                                 bool liveUntilCancelled)
         => SubmitMit(from, bip, qty, triggerPrice, isLong: false, sig, liveUntilCancelled);

      private Order SubmitMit(NinjaScriptBase from, int bip, int qty, double triggerPrice, bool isLong, string sig,
                              bool liveUntilCancelled, string oco = null, bool raiseOrderEvents = false)
      {
         var order = EnterLimitImpl(from, qty, triggerPrice, isLong, sig, oco: oco, raiseOrderEvents: raiseOrderEvents,
                                    liveUntilCancelled: liveUntilCancelled, bip: bip, isMit: true);
         if (order == null || !MitTouched(isLong, triggerPrice, LastPrice)) return order;
         // the trade the order is submitted on touches the trigger already
         for (int i = _pendingLimits.Count - 1; i >= 0; i--)
            if (ReferenceEquals(_pendingLimits[i].NtOrder, order))
            {
               var pl = _pendingLimits[i];
               _pendingLimits.RemoveAt(i);
               TriggerMit(pl);
               break;
            }
         return order;
      }

      private bool MitTouched(bool isLong, double trigger, double tradePrice)
         => tradePrice > 0 && (isLong ? tradePrice <= trigger + TickSizeEpsilon : tradePrice >= trigger - TickSizeEpsilon);

      /// <summary>[MIT-ORDERS] The touched order (already out of _pendingLimits) becomes a market entry: it fills on a
      /// later tick like EnterLong/EnterShort, with the same fill rule (FillAtNextTick, FillAtBbo).</summary>
      private void TriggerMit(PendingLimit pl)
      {
         LimitJournal("touched", Now, pl.IsLong, pl.LimitPrice, pl.SignalName, $"mit last={LastPrice}");
         if (!pl.RaiseOrderEvents) CloseOpposite(pl.Owner, pl.Bip, enteringLong: pl.IsLong);
         EnqueuePendingEntry(pl.SignalName, pl.IsLong, pl.Quantity, pl.Bip);
         var pe = _lastEnqueuedEntry;
         pe.Protection = pl.Protection; pe.HasProtection = pl.HasProtection;
         pe.NtOrder = pl.NtOrder; pe.Owner = pl.Owner; pe.RaiseOrderEvents = pl.RaiseOrderEvents;
         RoutedFillPrice = EntryFillPrice(pe, null);   // [MIRROR-FILLS]
         if (pl.IsLong) OrderRouter?.MarketLong(pl.Quantity, pl.SignalName);
         else           OrderRouter?.MarketShort(pl.Quantity, pl.SignalName);
      }

      private void LimitJournal(string what, DateTime ts, bool isLong, double limit, string sig, string extra = "", NinjaScriptBase from = null)
      {
         if (!Nt8SecondGrid && !LimitJournalAlways) return;
         string view = from == null ? "" : $" cb={from.CurrentBar} ftb={from.IsFirstTickOfBar} bip={from.BarsInProgress}";
         // microseconds: tick stamps can carry the event order inside the millisecond, so a journal
         // line names the exact tick
         WriteLine?.Invoke($"[LIMIT-JOURNAL] {what,-7} {ts:yyyy-MM-dd HH:mm:ss.ffffff} {(isLong ? "L" : "S")} lim={limit:F2} sig='{sig}' {extra}{view}");
      }

      private Order EnterLimitImpl(NinjaScriptBase from, int qty, double limitPrice, bool isLong, string sig,
                                   string oco = null, bool raiseOrderEvents = false, bool isStop = false,
                                   bool liveUntilCancelled = true, int bip = 0, bool isMit = false,
                                   double stopLimitPx = double.NaN)
      {
         if (BeforeBarsRequired(from)) return null;   // [BARS-REQUIRED-TO-TRADE]
         limitPrice = OnTickGrid(limitPrice);   // [ORDER-PRICE-TICK-GRID]
         bool isStopLimit = isStop && !double.IsNaN(stopLimitPx);   // [STOP-LIMIT-ENTRY]
         if (isStopLimit) stopLimitPx = OnTickGrid(stopLimitPx);
         qty = EntryQuantity(qty);   // [ORDER-QUANTITY-MODE]
         if (!raiseOrderEvents && !liveUntilCancelled)
         {
            // NT8's managed approach: submitting an entry of the same direction, type and signal name again changes
            // the working order (its price) and keeps it alive for one more bar instead of placing a second one
            // (orders that live until cancelled keep their earlier handling here: a second one is refused)
            var reqSig = sig ?? "";
            foreach (var w in _pendingLimits)
               if (!w.RaiseOrderEvents && !w.LiveUntilCancelled && w.IsLong == isLong && w.IsStop == isStop
                   && w.IsMit == isMit
                   && w.RequestedSignal == reqSig)
               {
                  // [CHANGE-PENDING-ENTRY] a new price is checked like a new order ([LIMIT-FILL-TRADED]): moved
                  // through the market it fills at the market. Measured 20.12.2026: SampleRoundToTickSize submits
                  // EnterShortLimit(SMA) on every bar; with the SMA below the market its short filled at the limit
                  // 683.65 in the minute 683.88-684.61 (14 entries off their bar, EMAPullback 4)
                  if (Math.Abs(w.LimitPrice - limitPrice) > TickSizeEpsilon) w.LastEventPx = double.NaN;
                  w.LimitPrice = limitPrice;
                  w.Quantity = qty;
                  w.SubmitBar = ClosedBarIndex;
                  w.LiveUntilCancelled = liveUntilCancelled;
                  w.NtOrder.IsLiveUntilCancelled = liveUntilCancelled;
                  if (isStop || isMit) w.NtOrder.StopPrice = limitPrice; else w.NtOrder.LimitPrice = limitPrice;
                  if (w.IsStop)
                  {
                     w.StopLimitPx = isStopLimit ? stopLimitPx : double.NaN;   // [STOP-LIMIT-ENTRY]
                     w.NtOrder.OrderType = isStopLimit ? OrderType.StopLimit : OrderType.StopMarket;
                     w.NtOrder.LimitPrice = isStopLimit ? stopLimitPx : 0;
                  }
                  return w.NtOrder;
               }
         }
         if (!raiseOrderEvents && PricedEntryIgnored(from, isLong)) return null;   // [MANAGED-ORDER-RULES]
         if (EntryBlocked(from, isLong, sig))      // NT8 EntriesPerDirection / EntryHandling of the strategy
         {
            LimitJournal("blocked", Now, isLong, limitPrice, sig,
               "open=" + _openPositions.Count + " pendingEntries=" + _pendingEntries.Count + " pendingLimits=" + _pendingLimits.Count);
            return null;
         }
         var label = string.IsNullOrEmpty(sig)
            ? $"{(isLong ? "long" : "short")}_{TradeLedger.Count + 1}" : sig;
         var ntOrder = new Order
         {
            OrderAction = isLong ? OrderAction.Buy : OrderAction.SellShort,
            OrderType   = isMit ? OrderType.MIT : isStopLimit ? OrderType.StopLimit
                          : isStop ? OrderType.StopMarket : OrderType.Limit,
            Quantity    = qty,
            SignalName  = label,
            Name        = OrderRulesOn && !raiseOrderEvents ? DefaultOrderName(isLong, true, sig) : label,
            LimitPrice  = isStopLimit ? stopLimitPx : isStop || isMit ? 0 : limitPrice,
            StopPrice   = isStop || isMit ? limitPrice : 0,
            Oco         = oco,
            Instrument  = DefaultInstrument,
            OrderState  = OrderState.Working,
            Time        = ScriptTime(Now),
            IsLiveUntilCancelled = raiseOrderEvents || liveUntilCancelled,
         };
         if (_netEntry)   // [UNMANAGED-NET] the strategy's action and name from the first order event on (a Sell stays a Sell)
         {
            ntOrder.OrderAction = _netEntryAction;
            if (!string.IsNullOrEmpty(_netEntryName)) ntOrder.Name = _netEntryName;
            _netEntryOrders.Add(ntOrder);
         }
         if (isStop && RejectStopEntryIfThroughMarket(from, ntOrder, isLong, limitPrice)) return ntOrder;
         var pl = new PendingLimit
         {
            SignalName = label, Bip = bip, IsLong = isLong, Quantity = qty,
            LimitPrice = limitPrice, SubmitTs = Now, ActiveTs = ActivationFor(Now), NtOrder = ntOrder, Owner = from,
            RaiseOrderEvents = raiseOrderEvents,
            CheckMarketableNext = Nt8SecondGrid && !isStop && !isMit,   // [NEXT-EVENT-FILL] the next tick decides
            IsStop = isStop, IsMit = isMit, RequestedSignal = sig ?? "", SubmitBar = ClosedBarIndex,
            StopLimitPx = isStopLimit ? stopLimitPx : double.NaN,
            LiveUntilCancelled = raiseOrderEvents || liveUntilCancelled,
         };
         if (_pendingProtection.TryGetValue(label, out var pp))
         {
            pl.Protection = pp; pl.HasProtection = true;   // NT8: the values stay for the next entry of this name
         }
         _pendingLimits.Add(pl);
         LimitJournal("submit", Now, isLong, limitPrice, label, $"active={pl.ActiveTs:HH:mm:ss.fff}", from);
         if (raiseOrderEvents) _unmanagedLifecycleActive = true;
         else ManagedPriceEntrySubmitted(from, ntOrder);   // [MANAGED-ORDER-EVENTS] into Orders, Submitted, Accepted
         // [MANAGED-ORDER-RULES] a resting stop entry stays Accepted on the platform until its stop is reached
         if (!(OrderRulesOn && !raiseOrderEvents && ntOrder.OrderType == OrderType.StopMarket))
            FireOrderUpdate(from, ntOrder, OrderState.Working, 0, 0);
         return ntOrder;
      }

      private void CheckPendingLimits(ShimTick t)
      {
         if (_pendingLimits.Count == 0) return;
         // [ORDER-SCAN-SNAPSHOT] a fill or cancellation below raises the script's events, which may cancel or submit
         // orders: run over a snapshot and skip an order that is gone by its turn
         var scan = _pendingLimits.ToArray();
         for (int k = scan.Length - 1; k >= 0; k--)
         {
            var pl = scan[k];
            int i = _pendingLimits.IndexOf(pl);
            if (i < 0) continue;
            // never on the submit tick; [NT8-SECOND-GRID] not before the next whole second
            if (OrderActivationInUse ? t.Ts < pl.ActiveTs : t.Ts <= pl.SubmitTs) continue;
            bool hit;
            double fillPx = pl.LimitPrice;
            if (pl.IsMit)
            {
               // [MIT-ORDERS] a trade at or through the trigger turns the order into a market order
               if (!(t.IsLast && MitTouched(pl.IsLong, pl.LimitPrice, t.Price))) continue;
               _pendingLimits.RemoveAt(i);
               TriggerMit(pl);
               continue;
            }
            if (pl.IsStop)
            {
               // a stop entry becomes a market order at the first trade at or beyond its stop price and fills there
               hit = t.IsLast && t.Price > 0
                     && (pl.IsLong ? t.Price >= pl.LimitPrice - TickSizeEpsilon : t.Price <= pl.LimitPrice + TickSizeEpsilon);
               if (!hit) continue;
               fillPx = t.Price;
               if (!double.IsNaN(pl.StopLimitPx))
               {
                  // [STOP-LIMIT-ENTRY] the trade at the stop turns the order into its limit. Measured on the platform's
                  // market replay (NQ 1 min, Buy StopLimit with the limit 2 ticks above the stop, unmanaged): filled at
                  // the limit in 2 of 2 real-time and 4 of 4 historical runs, also where the triggering trade and the
                  // ask were below the limit. A limit already behind the triggering trade (the market ran through
                  // stop and limit) rests as a limit order at its price.
                  bool limitReachable = pl.IsLong ? pl.StopLimitPx >= t.Price - TickSizeEpsilon
                                                  : pl.StopLimitPx <= t.Price + TickSizeEpsilon;
                  if (!limitReachable)
                  {
                     pl.IsStop = false;
                     pl.LimitPrice = pl.StopLimitPx;
                     pl.StopLimitPx = double.NaN;
                     pl.LastEventPx = t.Price;   // [LIMIT-FILL-TRADED] it rests: the market reaches it later
                     LimitJournal("stoplimit-rests", t.Ts, pl.IsLong, pl.LimitPrice, pl.SignalName, $"trigger={t.Price:F2}");
                     continue;
                  }
                  fillPx = pl.StopLimitPx;
               }
               _pendingLimits.RemoveAt(i);
               FillPendingLimit(pl, t, fillPx);
               continue;
            }
            if (Nt8LimitQueue && QueueRealtime)   // [LIMIT-QUEUE] its place in the queue decides, from the submit on
            {
               if (!QueueFilled(pl.Queue, sellLimit: !pl.IsLong, pl.LimitPrice, t, "entry limit", pl.SignalName,
                                out bool qTrade, out double qBid, out double qAsk, out bool crossed))
                  continue;
               double qPx = crossed ? (pl.IsLong ? qAsk : qBid) : pl.LimitPrice;
               QueueEntryFills++;
               LimitJournal("fill", t.Ts, pl.IsLong, pl.LimitPrice, pl.SignalName,
                  FormattableString.Invariant($"px={qPx:F2} rule=queue ahead={pl.Queue.Ahead} tradedAtL={pl.Queue.Traded} on ")
                  + FormattableString.Invariant($"{(qTrade ? "trade " + t.Price.ToString("F2", System.Globalization.CultureInfo.InvariantCulture) : "quote row")} bid={qBid:F2} ask={qAsk:F2}"));
               _pendingLimits.RemoveAt(i);
               FillPendingLimit(pl, t, qPx);
               continue;
            }
            double eventPx = 0;   // [LIMIT-FILL-TRADED] the price the rule below tests the limit against
            if (QuoteDrivenExecution)
            {
               hit = pl.IsLong ? (t.Ask > 0 && t.Ask <= pl.LimitPrice)
                               : (t.Bid > 0 && t.Bid >= pl.LimitPrice);
               eventPx = pl.IsLong ? t.Ask : t.Bid;
            }
            else
            {
               hit = t.IsLast
                     && (pl.IsLong ? (t.Price > 0 && t.Price <= pl.LimitPrice)
                                   : (t.Price > 0 && t.Price >= pl.LimitPrice));
               if (t.IsLast && t.Price > 0) eventPx = t.Price;
               if (!hit && (Nt8SecondGrid || LimitBookTouch))   // [LIMIT-BOOK-TOUCH] also without the grid
               {
                  eventPx = pl.IsLong ? t.Ask : t.Bid;
                  if (Nt8SecondGridTouchThrough)
                     hit = pl.IsLong ? (t.Ask > 0 && t.Ask < pl.LimitPrice - TickSizeEpsilon)
                                     : (t.Bid > 0 && t.Bid > pl.LimitPrice + TickSizeEpsilon);
                  else
                     hit = pl.IsLong ? (t.Ask > 0 && t.Ask <= pl.LimitPrice + TickSizeEpsilon)
                                     : (t.Bid > 0 && t.Bid >= pl.LimitPrice - TickSizeEpsilon);
                  if (hit) TouchFills++;
                  if (hit) LimitJournal("fill", t.Ts, pl.IsLong, pl.LimitPrice, pl.SignalName, $"px={fillPx:F2} rule=touch bid={t.Bid} ask={t.Ask}");
               }
               else if (hit) LimitJournal("fill", t.Ts, pl.IsLong, pl.LimitPrice, pl.SignalName, $"px={fillPx:F2} rule=print last={t.Price}");
            }
            // [LIMIT-FILL-TRADED] a limit already through the market at the first event it is checked against was
            // marketable: it fills at that event's price, which is better than the limit, not at the limit outside
            // the market. Only a limit the market reaches after it rested fills at the limit. Off the second grid
            // only: there [NEXT-EVENT-FILL] (CheckMarketableLimits) decides a marketable limit, as measured. Found on
            // the corpus file CloseEMACrossStrat (9a1452dcbcf5: EnterShortLimit at Low[0] + 2 ticks, i.e. below the
            // market): 3480 of 12922 entries outside their minute bar, e.g. a short filled at 731.71 at 09:30:20 ET
            // while the bar traded 739.03-740.43. A jump across a resting limit fills at the price after the jump: at
            // a session's open ([SESSION-OPEN-FILL]) and, with BarPathTicks, at a bar's open ([BAR-OPEN-FILL]).
            bool firstCheck = double.IsNaN(pl.LastEventPx) || _eventJumps;   // [SESSION-OPEN-FILL] [BAR-OPEN-FILL]
            if (eventPx > 0) pl.LastEventPx = eventPx;
            if (!hit) continue;
            if (!Nt8SecondGrid && firstCheck && eventPx > 0)
               fillPx = pl.IsLong ? Math.Min(eventPx, pl.LimitPrice) : Math.Max(eventPx, pl.LimitPrice);
            _pendingLimits.RemoveAt(i);
            FillPendingLimit(pl, t, fillPx);
         }
      }

      private void CheckMarketableLimits(ShimTick t)
      {
         // [ORDER-SCAN-SNAPSHOT] a fill or cancellation below raises the script's events, which may cancel or submit
         // orders: run over a snapshot and skip an order that is gone by its turn
         var scan = _pendingLimits.ToArray();
         for (int k = scan.Length - 1; k >= 0; k--)
         {
            var pl = scan[k];
            int i = _pendingLimits.IndexOf(pl);
            if (i < 0) continue;
            if (!pl.CheckMarketableNext || t.Ts <= pl.SubmitTs) continue;
            if (t.Ts >= pl.ActiveTs)
            {
               pl.CheckMarketableNext = false;
               LimitJournal("rests", t.Ts, pl.IsLong, pl.LimitPrice, pl.SignalName, "no side event through the limit before the activation second");
               continue;
            }
            double p = SideEventPx(t, orderIsBuy: pl.IsLong);
            if (p <= 0) continue;   // a quote event of the other side only
            bool through = pl.IsLong ? p <= pl.LimitPrice + TickSizeEpsilon : p >= pl.LimitPrice - TickSizeEpsilon;
            if (!through) continue;
            MarketableFills++;
            LimitJournal("fill", t.Ts, pl.IsLong, pl.LimitPrice, pl.SignalName, $"px={p:F2} rule=marketable on {(t.Price > 0 ? "last" : "book")}={p}");
            _pendingLimits.RemoveAt(i);
            FillPendingLimit(pl, t, p);
         }
      }

      // [SIDE-EVENTS] the book before the current tick (set at the top of PumpTickCore)
      private double _prevBid, _prevAsk;
      // [ACCOUNT-VALUES] the latest trade price, and the one before the tick being processed (the platform marks
      // the unrealized value at an exit execution at the last trade before the fill)
      private double _lastTradePx = double.NaN, _tradePxBeforeTick = double.NaN;

      private double SideEventPx(ShimTick t, bool orderIsBuy)
      {
         if (t.Price > 0) return t.Price;
         bool bidChanged = Math.Abs(t.Bid - _prevBid) > TickSizeEpsilon;
         bool askChanged = Math.Abs(t.Ask - _prevAsk) > TickSizeEpsilon;
         if (!orderIsBuy && askChanged && !bidChanged) return 0;
         if (orderIsBuy && bidChanged && !askChanged) return 0;
         return orderIsBuy ? t.Ask : t.Bid;
      }

      /// <summary>Turn a filled PendingLimit into an open ShimPosition and raise the fill's executions
      /// and events. Shared by CheckPendingLimits (fill at the limit) and CheckMarketableLimits (fill
      /// at the next event's price). The caller has already removed `pl` from _pendingLimits.</summary>
      private void FillPendingLimit(PendingLimit pl, ShimTick t, double fillPx)
      {
         // the managed approach reverses: an entry against an open position closes it when the entry fills
         if (!pl.RaiseOrderEvents) CloseOpposite(pl.Owner, 0, enteringLong: pl.IsLong, price: fillPx);
         int orderQty = pl.Quantity;
         if (UnmanagedNetPosition && UnmanagedNt8Events && pl.RaiseOrderEvents)
         {
            // [UNMANAGED-NET] the entry closes an open position against it first
            int rest = NetFillAgainst(pl.Owner, pl.Bip, pl.IsLong, pl.Quantity, pl.NtOrder, fillPx);
            if (rest == 0)
            {
               pl.NtOrder.OrderState = OrderState.Filled;
               pl.NtOrder.AverageFillPrice = fillPx;
               pl.NtOrder.Filled = orderQty;
               RoutedFillPrice = fillPx;   // [MIRROR-FILLS] the engine gets the whole order, it nets it
               OrderRouter?.LimitEntryFilled(orderQty, pl.IsLong, pl.SignalName);
               bool mpChangedN = SyncHostedPositionFields(out int netN, out double lastEntryN, out var newMpN);
               FireOrderUpdate(pl.Owner, pl.NtOrder, OrderState.Filled, fillPx, orderQty);
               FireLimitExecution(pl.Owner, pl.NtOrder, fillPx, orderQty, pl.IsLong, isExit: true, idSuffix: "_net");
               if (mpChangedN) RaiseHostedPositionUpdates(netN, lastEntryN, newMpN);
               CancelOcoSiblings(pl.NtOrder, "oco: " + pl.SignalName + " filled");   // [OCO-ENTRIES]
               return;
            }
            pl.Quantity = rest;   // the lot opens with the rest
         }
         var pos = new ShimPosition
         {
            SignalName   = pl.SignalName,
            EntryBip     = pl.Bip,
            EntryTs      = t.Ts,
            EntryPrice   = fillPx,
            StopActiveTs   = LegActivationFor(t.Ts),   // [NT8-SECOND-GRID]
            TargetActiveTs = LegActivationFor(t.Ts),
            Quantity     = pl.Quantity,
            IsLong       = pl.IsLong,
            StopLossPx   = pl.IsLong ? -FAR_PRICE :  FAR_PRICE,
            TakeProfitPx = pl.IsLong ?  FAR_PRICE : -FAR_PRICE,
         };
         bool oppositeWorks = OrderRulesOn && !pl.RaiseOrderEvents && OppositePricedEntryWorks(pl.IsLong);
         if (ProtectionAtFill) pl.HasProtection = _pendingProtection.TryGetValue(pl.SignalName, out pl.Protection);
         if (!oppositeWorks) ApplyProtection(pos, pl.HasProtection, pl.Protection);   // [MANAGED-ORDER-RULES]
         pos.EntryOrder = pl.NtOrder; pos.Owner = pl.Owner; pos.RaiseOrderEvents = pl.RaiseOrderEvents;
         _openPositions[pl.SignalName] = pos;
         _limitOrigin.Add(pl.SignalName);

         pl.NtOrder.OrderState       = OrderState.Filled;
         pl.NtOrder.AverageFillPrice = fillPx;
         pl.NtOrder.Filled           = orderQty;   // [UNMANAGED-NET] the whole order (= pl.Quantity without netting)
         // [ROUTE-ENTRY-FIRST] The engine gets the entry before the strategy hears of the fill: a strategy that exits at
         // the market from OnOrderUpdate / OnExecutionUpdate (an exit when the price is already beyond its stop) would
         // otherwise reach the engine first and open the opposite position there (measured 18.12.2026: ScalpingRatio's
         // long entries showed in the engine's trade list as short trades). Market entries are routed when they are
         // submitted, so they were in order already.
         RoutedFillPrice = fillPx;   // [MIRROR-FILLS]
         OrderRouter?.LimitEntryFilled(orderQty, pl.IsLong, pl.SignalName);   // [UNMANAGED-NET] the engine nets it
         if (UnmanagedNt8Events && pl.RaiseOrderEvents)
         {
            // [NT8-UNMANAGED] NT8's order of events for an unmanaged limit
            // fill: Position already reflects the fill, OnOrderUpdate(Filled)
            // on the strategy's own Order, ONE execution, then OnPositionUpdate.
            bool mpChanged = SyncHostedPositionFields(out int net, out double lastEntry, out var newMp);
            FireOrderUpdate(pl.Owner, pl.NtOrder, OrderState.Filled, fillPx, orderQty);
            FireLimitExecution(pl.Owner, pl.NtOrder, fillPx, orderQty, pl.IsLong);   // [UNMANAGED-NET] one execution
            if (mpChanged) RaiseHostedPositionUpdates(net, lastEntry, newMp);
            CancelOcoSiblings(pl.NtOrder, "oco: " + pl.SignalName + " filled");   // [OCO-ENTRIES]
            return;
         }
         if (ManagedOrderEvents && !pl.RaiseOrderEvents)
         {
            // [MANAGED-ORDER-EVENTS] as for a market entry (FinalisePendingEntries): Filled (Position before the
            // fill), the position fields, the stop / target orders, the execution, then the position event
            ManagedEntryFilled(pl.Owner, pl.NtOrder, fillPx, pl.Quantity);
            bool mpChangedM = SyncHostedPositionFields(out int netM, out double lastEntryM, out var newMpM)
                              | _syncNetChanged;   // [MANAGED-EXIT-ORDER]
            if (_openPositions.TryGetValue(pl.SignalName, out var opened) && ReferenceEquals(opened, pos))
               ManagedLegsSubmit(pos);
            if (oppositeWorks) CancelOppositePricedEntries(pl.IsLong);   // [MANAGED-ORDER-RULES]
            FireLimitExecution(pl.Owner, pl.NtOrder, fillPx, pl.Quantity, pl.IsLong);
            if (mpChangedM) RaiseHostedPositionUpdates(netM, lastEntryM, newMpM);
            return;
         }
         FireLimitExecution(pl.Owner, pl.NtOrder, fillPx, pl.Quantity, pl.IsLong);

         SyncHostedPositions();
      }

      /// <summary>One execution of `o` (an entry by default; [UNMANAGED-NET] also the closing part of a netted order, with
      /// isExit and an execution id of its own). marketPosition is the execution's side, as the platform reports it.</summary>
      private void FireLimitExecution(NinjaScriptBase owner, Order o, double price,
                                      int qty, bool isLong, bool isExit = false, string idSuffix = "_lim")
      {
         var strat = owner as NinjaTrader.NinjaScript.Strategies.Strategy;
         if (strat == null)
            foreach (var ns in _hosted)
               if (ns is NinjaTrader.NinjaScript.Strategies.Strategy s) { strat = s; break; }
         if (strat == null) return;
         var mp = isLong ? NinjaTrader.Cbi.MarketPosition.Long
                         : NinjaTrader.Cbi.MarketPosition.Short;
         var exec = new NinjaTrader.Cbi.Execution
         {
            ExecutionId = o.Name + idSuffix,
            Order = o, Price = price, Quantity = qty, Time = ScriptTime(Now),
            MarketPosition = mp, Instrument = DefaultInstrument,
            Name = o.Name, OrderAction = o.OrderAction,
            IsEntry = !isExit, IsExit = isExit,
         };
         try
         {
            strat.RaiseExecutionUpdate(exec, exec.ExecutionId, price, qty, mp, o.Name, exec.Time);
         }
         catch (Exception ex) { LogShimError((NinjaScriptBase)strat, "OnExecutionUpdate(limit)", ex); }
      }

      private void FireLimitExit(ShimPosition pos, string reason, Order leg = null)
      {
         var strat = pos.Owner as NinjaTrader.NinjaScript.Strategies.Strategy;
         if (strat == null)
            foreach (var ns in _hosted)
               if (ns is NinjaTrader.NinjaScript.Strategies.Strategy s) { strat = s; break; }
         if (strat == null) return;
         // [MANAGED-ORDER-EVENTS] `leg`: the strategy's stop / target order that filled, when it has one
         var exitOrder = leg ?? new NinjaTrader.Cbi.Order
         {
            OrderState  = OrderState.Filled,
            OrderAction = pos.IsLong ? OrderAction.Sell : OrderAction.BuyToCover,
            OrderType   = OrderType.Market,
            Quantity    = pos.Quantity,
            // [FILL-AT-BBO] same side as the ledger entry: a long
            // sells (bid), a short buys back (ask). If the order notification
            // and the booking contradicted each other, the strategy would see a
            // different price than the result CSV.
            AverageFillPrice = FillPx(isBuy: !pos.IsLong),
            Name        = reason ?? "exit",
            FromEntrySignal = pos.SignalName,
            Instrument  = DefaultInstrument,
         };
         var mp = pos.IsLong ? NinjaTrader.Cbi.MarketPosition.Long
                             : NinjaTrader.Cbi.MarketPosition.Short;
         var exec = new NinjaTrader.Cbi.Execution
         {
            ExecutionId = pos.SignalName + "_limx",
            Order = exitOrder, Price = FillPx(isBuy: !pos.IsLong), Quantity = pos.Quantity, Time = ScriptTime(Now),
            MarketPosition = mp, Instrument = DefaultInstrument,
            Name = exitOrder.Name, OrderAction = exitOrder.OrderAction,
            IsEntry = false, IsExit = true,
         };
         try
         {
            strat.RaiseExecutionUpdate(exec, exec.ExecutionId, LastPrice, pos.Quantity, mp, exitOrder.Name, exec.Time);
         }
         catch (Exception ex) { LogShimError((NinjaScriptBase)strat, "OnExecutionUpdate(limit-exit)", ex); }
      }

      private void FireExitExecution(ShimPosition pos, Order exitOrder, string exitName,
                                     double price, NinjaTrader.Cbi.MarketPosition mpAfter)
      {
         var strat = pos.Owner as NinjaTrader.NinjaScript.Strategies.Strategy;
         if (strat == null)
            foreach (var ns in _hosted)
               if (ns is NinjaTrader.NinjaScript.Strategies.Strategy s) { strat = s; break; }
         if (strat == null) return;
         if (exitOrder == null)
            exitOrder = new NinjaTrader.Cbi.Order
            {
               OrderAction = pos.IsLong ? OrderAction.Sell : OrderAction.BuyToCover,
               OrderType   = OrderType.Market,
               Quantity    = pos.Quantity,
               Name        = exitName,
               FromEntrySignal = pos.SignalName,
               Instrument  = DefaultInstrument,
               Time        = ScriptTime(Now),
            };
         exitOrder.OrderState       = OrderState.Filled;
         exitOrder.AverageFillPrice = price;
         exitOrder.Filled           = pos.Quantity;
         var exec = new NinjaTrader.Cbi.Execution
         {
            ExecutionId = pos.SignalName + "_x" + TradeLedger.Count.ToString(System.Globalization.CultureInfo.InvariantCulture),
            Order = exitOrder, Price = price, Quantity = pos.Quantity, Time = ScriptTime(Now),
            MarketPosition = mpAfter, Instrument = DefaultInstrument,
            Name = exitOrder.Name, OrderAction = exitOrder.OrderAction,
            IsEntry = false, IsExit = true,
         };
         try
         {
            strat.RaiseExecutionUpdate(exec, exec.ExecutionId, price, pos.Quantity, mpAfter, exitOrder.Name, exec.Time);
         }
         catch (Exception ex) { LogShimError((NinjaScriptBase)strat, "OnExecutionUpdate(exit)", ex); }
      }

      private void CloseUnmanagedAtMarket(NinjaScriptBase from, bool exitsLong, Order order)
      {
         if (HoldInPause(() => CloseUnmanagedAtMarket(from, exitsLong, order))) return;   // [PAUSE-QUOTES] same order object
         var label = FindOpenSignal(isLong: exitsLong);
         if (label.Length == 0 || !_openPositions.TryGetValue(label, out var pos))
         {
            WriteLine?.Invoke($"[SHIM][NT8-UNMANAGED] market exit '{order.Name}' without an open "
                            + $"{(exitsLong ? "long" : "short")} position - rejected, as NT8 would.");
            FireOrderUpdate(from, order, OrderState.Rejected, 0, 0);
            return;
         }
         var exitName = string.IsNullOrEmpty(order.Name) ? (exitsLong ? "ExitLong" : "ExitShort") : order.Name;
         // [MARKET-EXIT-NEXT-EVENT] on the grid the market order fills at the first side event after this
         // tick (FillTriggeredStops), as NT8's simulator does - the order stays Working until then.
         if (Nt8SecondGrid)
         {
            pos.PendingExitOrder = order;
            pos.StopTriggerTs = Now;
            order.OrderState = OrderState.Working;
            WriteLine?.Invoke($"[MARKET-EXIT] {(pos.IsLong ? "L" : "S")} sig='{pos.SignalName}' '{exitName}' submitted {Now:yyyy-MM-dd HH:mm:ss.ffffff} - fills at the next side event");
            return;
         }
         double px = FillPx(isBuy: !exitsLong);
         TradeLedger.Add(new ShimTrade
         {
            Idx = TradeLedger.Count + 1, SignalName = pos.SignalName,
            EntryBip = pos.EntryBip, ExitBip = pos.EntryBip, MaxPx = pos.MaxPx, MinPx = pos.MinPx,
            EntryTs = pos.EntryTs, EntryPrice = pos.EntryPrice,
            ExitTs = Now, ExitPrice = px, Quantity = pos.Quantity,
            IsLong = pos.IsLong, ExitReason = exitName,
            EntryBarIdx = pos.EntryBarIdx, ExitBarIdx = _bars?.Count ?? 0,
         });
         AppendStrategyTrade(TradeLedger[TradeLedger.Count - 1], exitName);
         _openPositions.Remove(label);
         _limitOrigin.Remove(label);
         RoutedFillPrice = px;   // [MIRROR-FILLS]
         if (exitsLong) OrderRouter?.ExitLong(pos.Quantity, exitName, pos.SignalName);
         else           OrderRouter?.ExitShort(pos.Quantity, exitName, pos.SignalName);
         bool mpChanged = SyncHostedPositionFields(out int net, out double lastEntry, out var newMp);
         FireOrderUpdate(from, order, OrderState.Filled, px, pos.Quantity);
         FireExitExecution(pos, order, exitName, px, newMp);
         if (mpChanged) RaiseHostedPositionUpdates(net, lastEntry, newMp);
      }

      public Order ExitLong(NinjaScriptBase from, int bip, int qty, string sig, string fes, double price = double.NaN)
      {
         if (BeforeBarsRequired(from)) return null;   // [BARS-REQUIRED-TO-TRADE]
         if (double.IsNaN(price) && HoldInPause(() => ExitLong(from, bip, qty, sig, fes, price)))   // [PAUSE-QUOTES]
            return new Order { OrderAction = OrderAction.Sell, Quantity = qty, SignalName = sig, FromEntrySignal = fes,
                               OrderState = OrderState.Working };
         if (string.IsNullOrEmpty(fes) && FindOpenSignal(isLong: true).Length > 0)
         {
            // NT8: an exit without fromEntrySignal closes the whole long position, every entry of it
            Order last = null;
            var labels = new List<string>();
            foreach (var p in _openPositions.Values) if (p.IsLong) labels.Add(p.SignalName);
            foreach (var l in labels)
               last = ExitLong(from, bip, _openPositions[l].Quantity, DefaultOrderName(true, false, sig), l, price);
            return last;
         }
         bool had = _openPositions.TryGetValue(fes ?? "", out var pos);
         double px = 0;
         int closeQty = 0;
         bool closedAll = false, managed = false;
         ShimTrade exitTrade = null;
         if (had)
         {
            px = double.IsNaN(price) ? FillPx(isBuy: false) : price;
            closeQty = ExitQuantity(qty, pos);
            closedAll = closeQty >= pos.Quantity;
            TradeLedger.Add(new ShimTrade
            {
               Idx = TradeLedger.Count + 1, SignalName = pos.SignalName,
               EntryTs = pos.EntryTs, EntryPrice = pos.EntryPrice,
               ExitTs = Now, ExitPrice = px, Quantity = closeQty,
               IsLong = true, ExitReason = "ExitLong", EntryBip = pos.EntryBip, ExitBip = bip, MaxPx = pos.MaxPx, MinPx = pos.MinPx,
               EntryBarIdx = pos.EntryBarIdx, ExitBarIdx = _bars?.Count ?? 0,
            });
            exitTrade = TradeLedger[TradeLedger.Count - 1];
            managed = ManagedOrderEvents && !pos.RaiseOrderEvents;
            // [MANAGED-EXIT-ORDER] a managed exit's trade goes into SystemPerformance at its execution
            if (!managed) AppendStrategyTrade(exitTrade, DefaultOrderName(true, false, sig));
            if (closeQty < pos.Quantity) pos.Quantity -= closeQty;   // [PARTIAL-EXIT] the rest stays open
            else _openPositions.Remove(fes);
            if (!managed) SyncHostedPositions();   // [MANAGED-ORDER-EVENTS] managed: fields and events below
         }
         // [NO-EXIT-WITHOUT-POSITION] the platform ignores an exit that has no matching position ("This was an exit
         // order but no position exists to exit."), so the engine gets the order only when the ledger closed one -
         // a strategy that calls ExitLong() on every bar while flat would otherwise open a short in the engine.
         // The engine sells exactly what the ledger closed.
         if (had)
         {
            RoutedFillPrice = px;   // [MIRROR-FILLS]
            OrderRouter?.ExitLong(closeQty, sig ?? "exit", fes ?? "");
         }
         if (had && managed)   // [MANAGED-ORDER-EVENTS]
            return ManagedMarketExit(from, pos, exitsLong: true, sig, fes, closeQty, px, closedAll, exitTrade,
                                     DefaultOrderName(true, false, sig));
         // [EXECUTIONS-FROM-LEDGER] the mirror raised this exit only when it
         // found an engine position to close; the ledger's equivalent is "had".
         if (had && ExecutionsFromLedger)
            RaiseLedgerFill(from, isEntry: false, signal: null, fromSignal: fes ?? "",
                            exitSignal: DefaultOrderName(true, false, sig), isLong: true, qty: closeQty, price: px, tsUtc: Now);
         return new Order { OrderAction = OrderAction.Sell, Quantity = qty, SignalName = sig, FromEntrySignal = fes };
      }

      /// <summary>[PARTIAL-EXIT] The quantity an exit of one entry closes: the quantity asked for when it is less than
      /// the entry's open quantity (the entry stays open with the rest), else the whole entry. An exit asking for more
      /// than is open closes what is open (what the platform does with such an exit is not measured).</summary>
      private static int ExitQuantity(int qty, ShimPosition pos) => qty > 0 && qty < pos.Quantity ? qty : pos.Quantity;

      public Order ExitShort(NinjaScriptBase from, int bip, int qty, string sig, string fes, double price = double.NaN)
      {
         if (BeforeBarsRequired(from)) return null;   // [BARS-REQUIRED-TO-TRADE]
         if (double.IsNaN(price) && HoldInPause(() => ExitShort(from, bip, qty, sig, fes, price)))   // [PAUSE-QUOTES]
            return new Order { OrderAction = OrderAction.BuyToCover, Quantity = qty, SignalName = sig, FromEntrySignal = fes,
                               OrderState = OrderState.Working };
         if (string.IsNullOrEmpty(fes) && FindOpenSignal(isLong: false).Length > 0)
         {
            // NT8: an exit without fromEntrySignal closes the whole short position, every entry of it
            Order last = null;
            var labels = new List<string>();
            foreach (var p in _openPositions.Values) if (!p.IsLong) labels.Add(p.SignalName);
            foreach (var l in labels)
               last = ExitShort(from, bip, _openPositions[l].Quantity, DefaultOrderName(false, false, sig), l, price);
            return last;
         }
         bool had = _openPositions.TryGetValue(fes ?? "", out var pos);
         double px = 0;
         int closeQty = 0;
         bool closedAll = false, managed = false;
         ShimTrade exitTrade = null;
         if (had)
         {
            px = double.IsNaN(price) ? FillPx(isBuy: true) : price;
            closeQty = ExitQuantity(qty, pos);
            closedAll = closeQty >= pos.Quantity;
            TradeLedger.Add(new ShimTrade
            {
               Idx = TradeLedger.Count + 1, SignalName = pos.SignalName,
               EntryTs = pos.EntryTs, EntryPrice = pos.EntryPrice,
               ExitTs = Now, ExitPrice = px, Quantity = closeQty,
               IsLong = false, ExitReason = "ExitShort", EntryBip = pos.EntryBip, ExitBip = bip, MaxPx = pos.MaxPx, MinPx = pos.MinPx,
               EntryBarIdx = pos.EntryBarIdx, ExitBarIdx = _bars?.Count ?? 0,
            });
            exitTrade = TradeLedger[TradeLedger.Count - 1];
            managed = ManagedOrderEvents && !pos.RaiseOrderEvents;
            if (!managed) AppendStrategyTrade(exitTrade, DefaultOrderName(false, false, sig));   // [MANAGED-EXIT-ORDER] see ExitLong
            if (closeQty < pos.Quantity) pos.Quantity -= closeQty;   // [PARTIAL-EXIT] see ExitLong
            else _openPositions.Remove(fes);
            if (!managed) SyncHostedPositions();   // [MANAGED-ORDER-EVENTS] see ExitLong
         }
         // [NO-EXIT-WITHOUT-POSITION] see ExitLong.
         if (had)
         {
            RoutedFillPrice = px;   // [MIRROR-FILLS]
            OrderRouter?.ExitShort(closeQty, sig ?? "exit", fes ?? "");
         }
         if (had && managed)   // [MANAGED-ORDER-EVENTS]
            return ManagedMarketExit(from, pos, exitsLong: false, sig, fes, closeQty, px, closedAll, exitTrade,
                                     DefaultOrderName(false, false, sig));
         // [EXECUTIONS-FROM-LEDGER] see ExitLong.
         if (had && ExecutionsFromLedger)
            RaiseLedgerFill(from, isEntry: false, signal: null, fromSignal: fes ?? "",
                            exitSignal: DefaultOrderName(false, false, sig), isLong: false, qty: closeQty, price: px, tsUtc: Now);
         return new Order { OrderAction = OrderAction.BuyToCover, Quantity = qty, SignalName = sig, FromEntrySignal = fes };
      }

      // SetStopLoss/SetProfitTarget update the SL/TP price on the open
      // position matching `fromSig`. One source of truth: these set
      // ONLY the in-memory ShimPosition.StopLossPx / TakeProfitPx — they
      // do NOT submit a separate Lean StopMarketOrder/LimitOrder.
      // CheckOpenPositionsExit enforces SL/TP on every tick and emits an
      // ExitLong/ExitShort MarketOrder when hit.
      // NT8: the values are kept for the next entries of that signal name (empty = every entry) and change the stop /
      // target of the open positions it names at once.
      public void SetStopLoss(NinjaScriptBase from, string fromSig,
         NinjaTrader.NinjaScript.Strategies.CalculationMode mode, double value, bool isSimulated)
      {
         if (string.IsNullOrEmpty(fromSig))
         {
            _allProtection.SlValue = value; _allProtection.SlMode = mode; _allProtection.SlSet = true;
            foreach (var open in _openPositions.Values)
            {
               open.StopLossPx = ResolveStopPrice(open, mode, value, isLossSide: true);
               open.TrailDistance = double.NaN; open.ParabolicActive = false;   // a stop loss takes precedence
               if (open.MStopLeg == null) open.StopFromSignal = "";   // [BRACKET-FROM-ENTRY] a working order keeps its own
            }
            return;
         }
         _pendingProtection.TryGetValue(fromSig, out var p);
         p.SlValue = value; p.SlMode = mode; p.SlSet = true;
         _pendingProtection[fromSig] = p;
         if (_openPositions.TryGetValue(fromSig, out var pos))
         {
            pos.StopLossPx = ResolveStopPrice(pos, mode, value, isLossSide: true);
            pos.TrailDistance = double.NaN; pos.ParabolicActive = false;
            if (pos.MStopLeg == null) pos.StopFromSignal = fromSig;   // [BRACKET-FROM-ENTRY]
         }
      }

      public void SetProfitTarget(NinjaScriptBase from, string fromSig,
         NinjaTrader.NinjaScript.Strategies.CalculationMode mode, double value)
      {
         if (string.IsNullOrEmpty(fromSig))
         {
            _allProtection.TpValue = value; _allProtection.TpMode = mode; _allProtection.TpSet = true;
            foreach (var open in _openPositions.Values)
            {
               open.TakeProfitPx = ResolveStopPrice(open, mode, value, isLossSide: false);
               if (open.MTargetLeg == null) open.TargetFromSignal = "";   // [BRACKET-FROM-ENTRY]
            }
            return;
         }
         _pendingProtection.TryGetValue(fromSig, out var p);
         p.TpValue = value; p.TpMode = mode; p.TpSet = true;
         _pendingProtection[fromSig] = p;
         if (_openPositions.TryGetValue(fromSig, out var pos))
         {
            pos.TakeProfitPx = ResolveStopPrice(pos, mode, value, isLossSide: false);
            if (pos.MTargetLeg == null) pos.TargetFromSignal = fromSig;   // [BRACKET-FROM-ENTRY]
         }
      }

      /// <summary>NT8's trailing stop: starts at the stop SetStopLoss would place and follows every new extreme of the
      /// price at that distance (a stop loss of the same entry takes precedence).</summary>
      public void SetTrailStop(NinjaScriptBase from, string fromSig,
         NinjaTrader.NinjaScript.Strategies.CalculationMode mode, double value, bool isSimulated)
      {
         void Trail(ShimPosition open)
         {
            var level = ResolveStopPrice(open, mode, value, isLossSide: true);
            var distance = Math.Abs(open.EntryPrice - level);
            open.TrailDistance = distance;
            var fromLast = OnTickGrid(open.IsLong ? LastPrice - distance : LastPrice + distance);   // [ORDER-PRICE-TICK-GRID]
            if (LastPrice > 0 && (open.IsLong ? fromLast > open.StopLossPx : fromLast < open.StopLossPx))
               open.StopLossPx = fromLast;
         }
         if (string.IsNullOrEmpty(fromSig))
         {
            _allProtection.TrailValue = value; _allProtection.TrailMode = mode; _allProtection.TrailSet = true;
            foreach (var open in _openPositions.Values)
               if (!_allProtection.SlSet) Trail(open);
            return;
         }
         _pendingProtection.TryGetValue(fromSig, out var p);
         p.TrailValue = value; p.TrailMode = mode; p.TrailSet = true;
         _pendingProtection[fromSig] = p;
         if (_openPositions.TryGetValue(fromSig, out var pos) && !p.SlSet) Trail(pos);
      }

      private double ResolveStopPrice(ShimPosition pos,
         NinjaTrader.NinjaScript.Strategies.CalculationMode mode, double value, bool isLossSide)
      {
         // [SHIM-CORE] tickSize from instrument (was hardcoded 0.25)
         if (DefaultInstrument?.MasterInstrument == null)
            throw new InvalidOperationException(
               "[SHIM-CORE] ResolveStopPrice: ShimRuntime.DefaultInstrument (or its " +
               "MasterInstrument) is not set — the host must inject an Instrument with " +
               "a valid TickSize before SL/TP levels can be resolved. No fallback.");
         double tickSize = DefaultInstrument.MasterInstrument.TickSize;
         if (tickSize <= 0)
            throw new InvalidOperationException(
               $"[SHIM-CORE] ResolveStopPrice: DefaultInstrument.MasterInstrument.TickSize " +
               $"= {tickSize} is invalid (must be > 0). Fix the host's instrument spec. No fallback.");
         // Sign convention:
         //   Long  + SL = entry - X (below);  + TP = entry + X (above)
         //   Short + SL = entry + X (above);  + TP = entry - X (below)
         bool below = (pos.IsLong && isLossSide) || (!pos.IsLong && !isLossSide);
         double sign = below ? -1.0 : +1.0;
         switch (mode)
         {
            case NinjaTrader.NinjaScript.Strategies.CalculationMode.Price:
               return OnTickGrid(value);   // [ORDER-PRICE-TICK-GRID]
            case NinjaTrader.NinjaScript.Strategies.CalculationMode.Ticks:
               return OnTickGrid(pos.EntryPrice + sign * value * tickSize);
            case NinjaTrader.NinjaScript.Strategies.CalculationMode.Currency:
            {
               // value is the profit / loss of the position in the account currency: price distance =
               // value / (quantity * point value)
               double pointValue = DefaultInstrument.MasterInstrument.PointValue;
               double units = Math.Max(1, pos.Quantity) * (pointValue > 0 ? pointValue : 1.0);
               return OnTickGrid(pos.EntryPrice + sign * value / units);   // [ORDER-PRICE-TICK-GRID]
            }
            case NinjaTrader.NinjaScript.Strategies.CalculationMode.Percent:
               // a fraction of the entry price: 0.01 = 1 % (NT8's own Strategy Generator steps its percent stops by
               // 0.0025 = 0.25 %, Optimizers/@StrategyGenerator.cs)
               return OnTickGrid(pos.EntryPrice * (1.0 + sign * value));   // [ORDER-PRICE-TICK-GRID]
            default:
               return pos.EntryPrice + sign * value * tickSize;
         }
      }

      public void CancelOrder(NinjaScriptBase from, Order order, string why = "by the strategy")
      {
         if (order == null) return;
         for (int i = _pendingLimits.Count - 1; i >= 0; i--)
            if (ReferenceEquals(_pendingLimits[i].NtOrder, order))
            {
               var owner = _pendingLimits[i].Owner;
               bool raises = _pendingLimits[i].RaiseOrderEvents;
               LimitJournal("cancel", Now, _pendingLimits[i].IsLong, _pendingLimits[i].LimitPrice, _pendingLimits[i].SignalName, why, from);
               _pendingLimits.RemoveAt(i);
               order.OrderState = OrderState.Cancelled;
               // [OCO-CANCEL] cancelling one order of an OCO group cancels the other working orders of the group.
               // Measured on the platform's market replay (unmanaged stop entries, one OCO id; real time 4 of 4,
               // historical 1 of 1); in real time the platform reports the sibling's cancel before the cancelled
               // order's own, as here
               CancelOcoSiblings(order, "oco: " + order.Name + " cancelled");
               CancelPriceOrder(owner, order, raises);   // [MANAGED-ORDER-EVENTS] the cancel sequence
               return;
            }
         // [MANAGED-ORDER-EVENTS] the strategy cancels the stop / target order of a managed position
         foreach (var pos in _openPositions.Values)
         {
            if (pos.MStopLeg != null && ReferenceEquals(pos.MStopLeg, order))
            {
               pos.StopLossPx = pos.IsLong ? -FAR_PRICE : FAR_PRICE; pos.TrailDistance = double.NaN;
               pos.ParabolicActive = false; pos.MStopLeg = null;
               CancelLeg(pos.Owner, order);
               return;
            }
            if (pos.MTargetLeg != null && ReferenceEquals(pos.MTargetLeg, order))
            {
               pos.TakeProfitPx = pos.IsLong ? FAR_PRICE : -FAR_PRICE; pos.MTargetLeg = null;
               CancelLeg(pos.Owner, order);
               return;
            }
         }
         // Reference match first (unmanaged path — exact leg), then the
         // direction/type heuristic as fallback.
         bool matched = false;
         NinjaScriptBase legOwner = null;
         foreach (var pos in _openPositions.Values)
         {
            if (ReferenceEquals(pos.StopOrder, order))   { pos.StopLossPx = pos.IsLong ? -FAR_PRICE : FAR_PRICE; pos.StopOrder = null; pos.PendingStopPx = double.NaN; matched = true; legOwner = pos.Owner; }
            if (ReferenceEquals(pos.TargetOrder, order)) { pos.TakeProfitPx = pos.IsLong ? FAR_PRICE : -FAR_PRICE; pos.TargetOrder = null; pos.PendingTargetPx = double.NaN; matched = true; legOwner = pos.Owner; }
         }
         if (!matched && !_netEntryOrders.Contains(order))   // [UNMANAGED-NET] a net entry's Sell is no exit
         {
            bool exitsLong = order.OrderAction == OrderAction.Sell;
            bool exitsShort = order.OrderAction == OrderAction.BuyToCover;
            if (!exitsLong && !exitsShort) return;  // entry cancels: nothing pending shim-side
            foreach (var pos in _openPositions.Values)
            {
               if (pos.IsLong != exitsLong) continue;
               if (order.OrderType == OrderType.Stop || order.OrderType == OrderType.StopMarket
                   || order.OrderType == OrderType.StopLimit) pos.StopLossPx = pos.IsLong ? -FAR_PRICE : FAR_PRICE;
               else if (order.OrderType == OrderType.Limit || order.OrderType == OrderType.MIT)
                  pos.TakeProfitPx = pos.IsLong ? FAR_PRICE : -FAR_PRICE;
            }
         }
         order.OrderState = OrderState.Cancelled;
         if (matched && UnmanagedNt8Events)
            QueueDeferredOrderEvent(legOwner ?? from, order, OrderState.Cancelled, ErrorCode.NoError, "");
      }

      public sealed class StopTraceRow
      {
         public DateTime Utc;
         public int      Bip, CurSignal, TradeDir;
         public double   StopOld, StopNew;
         public bool     Accepted;
         public string   Reason;
         public double   Bid, Ask, High0, Low0, Close0;
      }

      /// <summary>Recording on when the host has set a path.
      /// Default off — a trace that always runs is compute time without a reader.</summary>
      public bool StopTraceEnabled { get; internal set; }
      public List<StopTraceRow> StopTrace { get; } = new List<StopTraceRow>();

      public sealed class DispatchRow
      {
         public DateTime TickUtc, BarUtc;
         public int      BarIdx;
         public double   TickPx;
      }
      public List<DispatchRow> DispatchTrace { get; } = new List<DispatchRow>();

      private void RecordStopTrace(NinjaScriptBase from, ShimPosition pos, double stopNew,
                                   string reason = "-")
      {
         if (!StopTraceEnabled) return;
         double h0 = 0, l0 = 0, c0 = 0;
         try
         {
            if (from != null && from.High != null && from.High.Count > 0)
            {
               h0 = from.High[0]; l0 = from.Low[0]; c0 = from.Close[0];
            }
         }
         catch { /* series not ready yet — columns stay 0, the row stays valid */ }

         int curSig = 0;
         if (from?.CurrentBars != null && from.CurrentBars.Length > 1) curSig = from.CurrentBars[1];

         StopTrace.Add(new StopTraceRow {
            Utc = Now, Bip = from?.BarsInProgress ?? -1, CurSignal = curSig,
            TradeDir = pos.IsLong ? 1 : -1,
            StopOld = pos.StopLossPx, StopNew = stopNew,
            Accepted = true, Reason = reason,
            Bid = LastBid, Ask = LastAsk, High0 = h0, Low0 = l0, Close0 = c0,
         });
      }

      public void ChangeOrder(NinjaScriptBase from, Order order, int qty, double limit, double stop)
      {
         if (order == null) return;
         // [ORDER-PRICE-TICK-GRID] measured for ChangeOrder of a managed order (3 of 3); an unmanaged one is not measured
         if (from is NinjaTrader.NinjaScript.Strategies.Strategy cs && !cs.IsUnmanaged)
         {
            limit = OnTickGrid(limit);
            stop = OnTickGrid(stop);
         }
         double prevStop = order.StopPrice;
         order.Quantity = qty; order.LimitPrice = limit; order.StopPrice = stop;
         bool matched = false;
         // [CHANGE-PENDING-ENTRY] a working entry order (limit, stop or MIT entry waiting in _pendingLimits) takes the
         // new price and quantity: its stop price for a stop / MIT entry, its limit price otherwise, as the order was
         // submitted. Until 20.12.2026 only position stops and targets followed ChangeOrder; an entry kept working at
         // its old price while the strategy's order object showed the new one. A new price is checked like a new
         // order ([LIMIT-FILL-TRADED]): moved through the market it fills at the market.
         foreach (var pl in _pendingLimits)
         {
            if (!ReferenceEquals(pl.NtOrder, order)) continue;
            double px = pl.IsStop || pl.IsMit ? stop : limit;
            if (px > 0 && Math.Abs(pl.LimitPrice - px) > TickSizeEpsilon) { pl.LimitPrice = px; pl.LastEventPx = double.NaN; }
            if (qty > 0) pl.Quantity = qty;
            matched = pl.RaiseOrderEvents;
            break;
         }
         foreach (var pos in _openPositions.Values)
         {
            // 🔴 Record BEFORE overwriting — afterwards `pos.StopLossPx` is
            // the new value, and the old level would silently equal the new one.
            if (ReferenceEquals(pos.StopOrder, order))
            {
               if (RejectStopChangeIfCrossed(from, pos, order, stop, prevStop)) return;
               ApplyStopChange(from, pos, stop); matched = true;
            }
            if (ReferenceEquals(pos.TargetOrder, order)) { ApplyTargetChange(pos, limit); matched = true; }
         }
         if (!matched && !_netEntryOrders.Contains(order))   // [UNMANAGED-NET] a net entry's Sell is no exit
         {
            bool exitsLong = order.OrderAction == OrderAction.Sell;
            bool exitsShort = order.OrderAction == OrderAction.BuyToCover;
            if (!exitsLong && !exitsShort) return;
            foreach (var pos in _openPositions.Values)
            {
               if (pos.IsLong != exitsLong) continue;
               if (order.OrderType == OrderType.Stop || order.OrderType == OrderType.StopMarket
                   || order.OrderType == OrderType.StopLimit)
               {
                  if (RejectStopChangeIfCrossed(from, pos, order, stop, prevStop)) return;
                  ApplyStopChange(from, pos, stop); matched = true;
               }
               else if (order.OrderType == OrderType.Limit || order.OrderType == OrderType.MIT)
               { ApplyTargetChange(pos, limit); matched = true; }
            }
         }
         // [DEFERRED-ORDER-EVENTS] NT8 confirms the change on a later event:
         // ChangePending -> Accepted -> Working with the new price. Queued for the
         // next PumpTick; the strategy's OnOrderUpdate(Accepted/Working) then
         // clears its pending-change flag and adopts the accepted stop level.
         if (matched && UnmanagedNt8Events)
            QueueDeferredOrderEvents(from, order);
      }

      private bool RejectStopChangeIfCrossed(NinjaScriptBase from, ShimPosition pos, Order order, double stop, double prevStop)
      {
         if (!Nt8SecondGrid || GridBid <= 0 || GridAsk <= 0) return false;
         bool crossed = pos.IsLong ? stop >= GridBid - TickSizeEpsilon : stop <= GridAsk + TickSizeEpsilon;
         if (!crossed) return false;
         order.StopPrice = prevStop;
         string native = pos.IsLong ? "Sell stop price can't be changed above the market"
                                    : "Buy stop price can't be changed below the market";
         WriteLine?.Invoke($"[STOP-CHANGE] {(pos.IsLong ? "L" : "S")} sig='{pos.SignalName}' {Now:yyyy-MM-dd HH:mm:ss.ffffff} "
                         + $"REJECTED {pos.StopLossPx:F2} -> {stop:F2}: {native} (grid {GridBid}/{GridAsk}, last={LastPrice} book={LastBid}/{LastAsk})");
         StopChangesRejected++;
         if (UnmanagedNt8Events)
            QueueDeferredOrderEvent(from, order, order.OrderState == OrderState.Working ? OrderState.Working : OrderState.Accepted,
                                    ErrorCode.UnableToChangeOrder, native);
         return true;
      }

      /// <summary>[STOP-CHANGE-REJECT] counter for the host's end line.</summary>
      public int StopChangesRejected { get; private set; }

      /// <summary>[STOP-ENTRY-REJECT] In real time (market replay, live) the platform rejects a stop entry whose stop
      /// price lies on the wrong side of the market, and a strategy with RealtimeErrorHandling StopCancelClose (the
      /// default) then cancels its working orders, closes its position and ends. Measured on the platform (probe sp28,
      /// Market Replay Playback101, NQ ##-## 1 min, platform 8.1.9.3, 10.12.2026 00:00:00 local): C_LongStop, stop
      /// 26928.25 after the open gapped to 27038.5, state Rejected, native error "Buy stop or buy stop limit orders
      /// can't be placed below the market.", then "Strategy has sent cancel requests, attempted to close the position
      /// and terminated itself." and B_LongLimit Cancelled (the platform's log of the probe). The side test is
      /// the one of [STOP-CHANGE-REJECT] (a buy stop at or below the ask, a sell stop at or above the bid); the sell
      /// side's text is the buy side's mirrored, not measured. The closing order carries the name the platform gave its
      /// own closing order in sp28 (side finding 4, "Close position"); its name after a rejection is not measured, the
      /// position in sp28 was flat. Historical runs (the Strategy Analyzer) are left as they were: such a stop fills
      /// at the first trade at or through it.</summary>
      private bool RejectStopEntryIfThroughMarket(NinjaScriptBase from, Order order, bool isLong, double stop)
      {
         if (!PlaybackMode && !LiveMode) return false;
         double bid = Nt8SecondGrid ? GridBid : LastBid, ask = Nt8SecondGrid ? GridAsk : LastAsk;
         if (bid <= 0 || ask <= 0) return false;
         bool through = isLong ? stop <= ask + TickSizeEpsilon : stop >= bid - TickSizeEpsilon;
         if (!through) return false;
         string native = isLong ? "Buy stop or buy stop limit orders can't be placed below the market."
                                : "Sell stop or sell stop limit orders can't be placed above the market.";
         StopEntriesRejected++;
         WriteLine?.Invoke($"[STOP-ENTRY-REJECT] {(isLong ? "L" : "S")} sig='{order.Name}' {Now:yyyy-MM-dd HH:mm:ss.ffffff} "
                         + $"stop={stop:F2} book={bid}/{ask}: {native}");
         FireOrderUpdate(from, order, OrderState.Rejected, 0, 0, ErrorCode.OrderRejected, native);
         if (from is NinjaTrader.NinjaScript.Strategies.Strategy strat
             && strat.RealtimeErrorHandling == NinjaTrader.NinjaScript.Strategies.RealtimeErrorHandling.StopCancelClose)
         {
            WriteLine?.Invoke($"[STOP-ENTRY-REJECT] {from.Name}: StopCancelClose - working orders cancelled, the position "
                            + "closed, the strategy ends");
            CloseStrategy(from, "Close position");
         }
         return true;
      }

      /// <summary>[STOP-ENTRY-REJECT] counter for the host's end line.</summary>
      public int StopEntriesRejected { get; private set; }

      /// <summary>[OCO-ENTRIES] An order of an OCO group (the strategy's own non-empty oco id) that fills ends the other
      /// working entry orders of that group: each is cancelled, with the platform's cancel sequence, after the fill's
      /// own events; an order of the group that is cancelled does the same ([OCO-CANCEL], CancelOrder). The exit orders of an unmanaged position (stop and target with one oco id) already end together
      /// with their position.</summary>
      private void CancelOcoSiblings(Order done, string why)
      {
         string oco = done?.Oco;
         if (string.IsNullOrEmpty(oco)) return;
         foreach (var w in _pendingLimits.ToArray())
         {
            if (ReferenceEquals(w.NtOrder, done) || w.NtOrder == null || w.NtOrder.Oco != oco) continue;
            if (!_pendingLimits.Contains(w)) continue;   // gone in an event raised by an earlier sibling's cancel
            OcoCancels++;
            CancelOrder(w.Owner, w.NtOrder, why);
         }
      }

      /// <summary>[OCO-ENTRIES] counter for the host's end line.</summary>
      public int OcoCancels { get; private set; }

      // [NT8-SECOND-GRID] a changed stop/target is effective from its next whole second; until then
      // the OLD level is what the market can hit (NT8 processes the change with the next data second).
      // The stop trace records the change at once, as before - it documents the strategy's decision.
      private void ApplyStopChange(NinjaScriptBase from, ShimPosition pos, double stop)
      {
         RecordStopTrace(from, pos, stop);
         if (Nt8SecondGrid)
            WriteLine?.Invoke($"[STOP-CHANGE] {(pos.IsLong ? "L" : "S")} sig='{pos.SignalName}' {Now:yyyy-MM-dd HH:mm:ss.ffffff} "
                            + $"stop {pos.StopLossPx:F2} -> {stop:F2} (pending {pos.PendingStopPx:F2}) last={LastPrice} book={LastBid}/{LastAsk} grid={GridBid}/{GridAsk}");
         if (OrderActivationInUse) { pos.PendingStopPx = stop; pos.PendingStopActiveTs = LegActivationFor(Now); }
         else pos.StopLossPx = stop;
      }

      private void ApplyTargetChange(ShimPosition pos, double limit)
      {
         if (OrderActivationInUse) { pos.PendingTargetPx = limit; pos.PendingTargetActiveTs = LegActivationFor(Now); }
         else pos.TakeProfitPx = limit;
      }

      private readonly List<(NinjaScriptBase from, Order order, OrderState state, ErrorCode error, string nativeError)> _deferredOrderEvents = new();

      private void QueueDeferredOrderEvents(NinjaScriptBase from, Order order)
      {
         _deferredOrderEvents.Add((from, order, OrderState.Accepted, ErrorCode.NoError, ""));
         _deferredOrderEvents.Add((from, order, OrderState.Working, ErrorCode.NoError, ""));
      }

      /// <summary>one deferred OnOrderUpdate: a leg's Cancelled confirmation, or NT8's rejection of a
      /// change (the original order in its old state plus the error) - raised on the next tick.</summary>
      private void QueueDeferredOrderEvent(NinjaScriptBase from, Order order, OrderState state, ErrorCode error, string nativeError)
         => _deferredOrderEvents.Add((from, order, state, error, nativeError));

      private void FlushDeferredOrderEvents()
      {
         if (_deferredOrderEvents.Count == 0) return;
         var batch = _deferredOrderEvents.ToArray();
         _deferredOrderEvents.Clear();
         foreach (var (from, order, state, error, nativeError) in batch)
         {
            // A leg that was filled or cancelled in between keeps its final state - except that the
            // queued event IS that final state's confirmation (a cancelled leg's Cancelled).
            if (order.OrderState == OrderState.Filled) continue;
            if ((order.OrderState == OrderState.Cancelled || order.OrderState == OrderState.Rejected) && state != order.OrderState) continue;
            FireOrderUpdate(from, order, state, 0, 0, error, nativeError);
         }
      }

      public Order SubmitOrderUnmanaged(NinjaScriptBase from, int bip, OrderAction action, OrderType type,
                                        int qty, double limit, double stop, string oco, string sig)
      {
         if (BeforeBarsRequired(from)) return null;   // [BARS-REQUIRED-TO-TRADE]
         limit = OnTickGrid(limit);   // [ORDER-PRICE-TICK-GRID] measured: 16 of 16 unmanaged prices on the nearest tick
         stop = OnTickGrid(stop);
         var order = new Order { OrderAction = action, OrderType = type, Quantity = qty,
                                 LimitPrice = limit, StopPrice = stop, Oco = oco, SignalName = sig,
                                 Name = sig, OrderState = OrderState.Working };

         bool net = UnmanagedNetPosition && UnmanagedNt8Events;   // [UNMANAGED-NET]
         if (net && type == OrderType.Market)
            return SubmitUnmanagedNetMarket(from, bip, action == OrderAction.Buy || action == OrderAction.BuyToCover,
                                            qty, sig, order);
         if (net && ((action == OrderAction.Sell && FindOpenSignal(isLong: true).Length == 0)
                     || (action == OrderAction.BuyToCover && FindOpenSignal(isLong: false).Length == 0)))
            action = action == OrderAction.Sell ? OrderAction.SellShort : OrderAction.Buy;   // no position to close: an entry
         if (net && (action == OrderAction.Buy || action == OrderAction.SellShort))
         {
            var label = NetLabel(sig, action == OrderAction.Buy ? "long_" : "short_");
            Order priced = null;
            _netEntry = true;
            _netEntryName = sig;
            _netEntryAction = order.OrderAction;
            try
            {
               bool buy = action == OrderAction.Buy;
               if (type == OrderType.Limit)
                  priced = EnterLimitImpl(from, qty, limit, buy, label, oco: oco, raiseOrderEvents: true, bip: bip);
               else if (type == OrderType.MIT)
                  priced = SubmitMit(from, bip, qty, stop, buy, label, liveUntilCancelled: true, oco: oco, raiseOrderEvents: true);
               else if (type == OrderType.StopMarket || type == OrderType.Stop)
                  priced = EnterLimitImpl(from, qty, stop, buy, label, oco: oco, raiseOrderEvents: true, isStop: true, bip: bip);
               else if (type == OrderType.StopLimit)
                  priced = EnterLimitImpl(from, qty, stop, buy, label, oco: oco, raiseOrderEvents: true, isStop: true, bip: bip,
                                          stopLimitPx: limit);
            }
            finally { _netEntry = false; _netEntryName = null; }
            if (priced != null)
            {
               if (!string.IsNullOrEmpty(sig)) priced.Name = sig;   // unmanaged: Name == signalName
               priced.OrderAction = order.OrderAction;               // the strategy's action (a Sell stays a Sell)
               return priced;
            }
            if (type == OrderType.Limit || type == OrderType.MIT || type == OrderType.StopMarket || type == OrderType.Stop
                || type == OrderType.StopLimit)
               return null;
         }

         if (action == OrderAction.Buy || action == OrderAction.SellShort)
         {
            if (UnmanagedNt8Events && type == OrderType.Limit)
            {
               return EnterLimitImpl(from, qty, limit, action == OrderAction.Buy, sig,
                                     oco: oco, raiseOrderEvents: true, bip: bip);
            }
            if (UnmanagedNt8Events && type == OrderType.MIT)   // [MIT-ORDERS] the trigger is the stop price
               return SubmitMit(from, bip, qty, stop, action == OrderAction.Buy, sig, liveUntilCancelled: true,
                                oco: oco, raiseOrderEvents: true);
            // [UNMANAGED-STOP-ENTRY] a stop market entry works until a trade reaches its stop price, as the managed
            // EnterLongStopMarket / EnterShortStopMarket do. Until 20.12.2026 it fell through to the market entry
            // below and filled at once, its stop price and OCO id ignored: UnmanagedOCOBracketExample (corpus
            // 5346a951e72b) places a buy stop above and a sell stop below the market with one OCO id; on 02.12.2025
            // both filled at 14:31:00Z at the market (683.24, stops 681.50 / 680.96 - sic, as the strategy logged
            // them) and the year on SPY 1 min netted 123403.15 on 100000 with 500 trades (corpus run nt8_r).
            if (UnmanagedNt8Events && (type == OrderType.StopMarket || type == OrderType.Stop))
               return EnterLimitImpl(from, qty, stop, action == OrderAction.Buy, sig,
                                     oco: oco, raiseOrderEvents: true, isStop: true, bip: bip);
            // [STOP-LIMIT-ENTRY] until 20.12.2026 a stop-limit entry fell through to the market entry below
            if (UnmanagedNt8Events && type == OrderType.StopLimit)
               return EnterLimitImpl(from, qty, stop, action == OrderAction.Buy, sig,
                                     oco: oco, raiseOrderEvents: true, isStop: true, bip: bip, stopLimitPx: limit);
            var entryOrder = action == OrderAction.Buy
               ? EnterLong(from, bip, qty, sig)
               : EnterShort(from, bip, qty, sig);
            if (entryOrder != null && _lastEnqueuedEntry != null
                && _lastEnqueuedEntry.SignalName == (string.IsNullOrEmpty(sig) ? _lastEnqueuedEntry.SignalName : sig))
            {
               entryOrder.Name = sig;             // NT8 unmanaged: Name == signalName
               entryOrder.OrderType = type;
               _lastEnqueuedEntry.NtOrder = entryOrder;
               _lastEnqueuedEntry.Owner = from;
               _lastEnqueuedEntry.RaiseOrderEvents = true;
               _unmanagedLifecycleActive = true;
            }
            return entryOrder;
         }

         // ---- Exits (Sell = close long, BuyToCover = close short) --------
         bool exitsLong = action == OrderAction.Sell;
         if (type == OrderType.Market)
         {
            if (UnmanagedNt8Events)
            {
               // [NT8-UNMANAGED] ledger close at the fill price, engine mirror,
               // NT8's order of events - see CloseUnmanagedAtMarket.
               CloseUnmanagedAtMarket(from, exitsLong, order);
               return order;
            }
            if (exitsLong) ExitLong(from, bip, qty, sig, FindOpenSignal(isLong: true));
            else           ExitShort(from, bip, qty, sig, FindOpenSignal(isLong: false));
            FireOrderUpdate(from, order, OrderState.Filled, LastPrice, qty);
            return order;
         }
         bool attachedLeg = false;   // [DEFERRED-ORDER-EVENTS] a stop/target leg found its position
         foreach (var pos in _openPositions.Values)
         {
            if (pos.IsLong != exitsLong) continue;
            if (type == OrderType.Stop || type == OrderType.StopMarket || type == OrderType.StopLimit)
            {
               RecordStopTrace(from, pos, stop, "initial");
               pos.StopLossPx = stop;
               pos.StopOrder  = order;
               pos.StopActiveTs = LegActivationFor(Now);   // [NT8-SECOND-GRID]
               pos.Owner      = pos.Owner ?? from;
               pos.RaiseOrderEvents = true;
               attachedLeg = true;
            }
            else if (type == OrderType.Limit || type == OrderType.MIT)
            {
               pos.TakeProfitPx = limit;
               pos.TargetOrder  = order;
               pos.TargetActiveTs = LegActivationFor(Now);   // [NT8-SECOND-GRID]
               pos.Owner        = pos.Owner ?? from;
               pos.RaiseOrderEvents = true;
               attachedLeg = true;
            }
         }
         if (attachedLeg && UnmanagedNt8Events)
         {
            order.OrderState = OrderState.Submitted;
            FireOrderUpdate(from, order, OrderState.Accepted, 0, 0);
            FireOrderUpdate(from, order, OrderState.Working, 0, 0);
         }
         return order;
      }

      private string FindOpenSignal(bool isLong)
      {
         foreach (var kv in _openPositions)
            if (kv.Value.IsLong == isLong) return kv.Key;
         return "";
      }

      public int GetPositionQuantity(int bip)
      {
         int q = 0;
         foreach (var pos in _openPositions.Values)
            q += pos.IsLong ? pos.Quantity : -pos.Quantity;
         return q;
      }

      internal int OpenQuantityOf(string fromEntrySignal)
         => _openPositions.TryGetValue(fromEntrySignal ?? "", out var pos) ? pos.Quantity : 0;
      public Position[] GetPositions() => Array.Empty<Position>();
   }
}
