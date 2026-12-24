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
using System.Globalization;
using QuantroLean.NinjaShim;
using QuantroLean.NinjaShim.Hosting;
using QuantConnect;
using QuantConnect.Algorithm;
using QuantConnect.Orders;
using QuantConnect.Orders.Fees;
using QuantConnect.Orders.Fills;
using QuantConnect.Securities;

namespace QuantroLean.NinjaHost
{
   /// <summary>Mirrors the hosted strategy's orders as Lean market orders. The shim decides every fill by
   /// NinjaTrader's rules (stop loss and profit target included, checked tick by tick) and hands the resulting
   /// market orders to this router; Lean executes them with its own fill model and brokerage - in a backtest the
   /// backtesting brokerage, live the brokerage the launcher is configured with. Every order carries a tag
   /// (ShimOrderTag) that names the NinjaScript signal it belongs to.
   /// [MIRROR-FILLS] With mirrorFills (backtest only) Lean books every order at the price the strategy's fill has
   /// (ShimRuntime.RoutedFillPrice), through the fill model MirrorFills() gives the host: Lean's own fill of a market order takes the
   /// tick after the shim's fill, which for a limit or stop is a price beyond its level (measured 20.12.2026 on a
   /// SPY minute run of a limit-entry strategy: 938 of 962 trades at other prices, the account +9073.00 USD before
   /// fees where the strategy's own trades made -5188.00 USD).</summary>
   public sealed class LeanShimOrderRouter : IShimOrderRouter
   {
      private readonly QCAlgorithm _algorithm;
      private readonly Symbol _symbol;
      private readonly ShimRuntime _runtime;
      private readonly bool _mirrorFills;
      private readonly Queue<(decimal Quantity, decimal Price, string Tag)> _mirrorQueue =
         new Queue<(decimal Quantity, decimal Price, string Tag)>();

      public LeanShimOrderRouter(QCAlgorithm algorithm, Symbol symbol, ShimRuntime runtime = null, bool mirrorFills = false)
      {
         _algorithm = algorithm ?? throw new ArgumentNullException(nameof(algorithm));
         _symbol = symbol ?? throw new ArgumentNullException(nameof(symbol));
         _runtime = runtime;
         _mirrorFills = mirrorFills;
         if (mirrorFills && runtime == null)
            throw new ArgumentException("[MIRROR-FILLS] the router needs the shim runtime for the fill prices.");
         if (mirrorFills && algorithm.LiveMode)
            throw new ArgumentException("[MIRROR-FILLS] is a backtest mode: live, the broker fills the orders.");
      }

      /// <summary>[MIRROR-FILLS] The fill model for the routed security: it fills a routed market order at the price of
      /// the strategy's fill it mirrors (the price the shim booked by the platform's rules: a limit at its limit, a
      /// stop at its stop, a market order at the side of the book), completely, at the time Lean places it. The fee
      /// stays Lean's: the backtesting brokerage applies the security's fee model to every fill, as with Lean's own
      /// fill model (which also returns OrderFee.Zero).</summary>
      public FillModel MirrorFills() => new MirrorFillModel(this);

      private sealed class MirrorFillModel : FillModel
      {
         private readonly LeanShimOrderRouter _router;

         public MirrorFillModel(LeanShimOrderRouter router) => _router = router;

         public override OrderEvent MarketFill(Security asset, MarketOrder order)
         {
            var utc = asset.LocalTime.ConvertToUtc(asset.Exchange.TimeZone);
            return new OrderEvent(order, utc, OrderFee.Zero)
            {
               FillPrice = _router.MirrorFillPrice(order),
               FillQuantity = order.Quantity,
               Status = OrderStatus.Filled,
            };
         }
      }

      /// <summary>[MIRROR-FILLS] The strategy's fill price of a routed order, for the fill model: the orders reach Lean
      /// in the order the router submitted them, each one is checked against its quantity and tag.</summary>
      private decimal MirrorFillPrice(Order order)
      {
         if (_mirrorQueue.Count == 0)
            throw new InvalidOperationException(string.Format(CultureInfo.InvariantCulture,
               "[MIRROR-FILLS] Lean fills order {0} '{1}' ({2}) that the router did not submit. No fallback.",
               order.Id, order.Tag, order.Quantity));
         var next = _mirrorQueue.Dequeue();
         if (next.Quantity != order.Quantity || next.Tag != order.Tag)
            throw new InvalidOperationException(string.Format(CultureInfo.InvariantCulture,
               "[MIRROR-FILLS] Lean fills order {0} '{1}' ({2}), the router submitted '{3}' ({4}) next. "
               + "No fallback.", order.Id, order.Tag, order.Quantity, next.Tag, next.Quantity));
         return next.Price;
      }

      /// <summary>Entry orders routed (market entries and shim-side limit fills).</summary>
      public int EntryOrders { get; private set; }

      /// <summary>Exit orders routed (strategy exits, stop loss, profit target, session-end close).</summary>
      public int ExitOrders { get; private set; }

      public void MarketLong(int qty, string signalName)
      {
         Submit(qty, ShimOrderTag.EncodeEntry(signalName));
         EntryOrders++;
      }

      public void MarketShort(int qty, string signalName)
      {
         Submit(-qty, ShimOrderTag.EncodeEntry(signalName));
         EntryOrders++;
      }

      public void ExitLong(int qty, string exitSignal, string fromSignal)
      {
         Submit(-qty, ShimOrderTag.EncodeExit(fromSignal, exitSignal));
         ExitOrders++;
      }

      public void ExitShort(int qty, string exitSignal, string fromSignal)
      {
         Submit(qty, ShimOrderTag.EncodeExit(fromSignal, exitSignal));
         ExitOrders++;
      }

      public void LimitEntryFilled(int qty, bool isLong, string signalName)
      {
         Submit(isLong ? qty : -qty, ShimOrderTag.EncodeEntry(signalName));
         EntryOrders++;
      }

      private void Submit(int signedQuantity, string tag)
      {
         if (signedQuantity == 0)
            throw new InvalidOperationException($"[NINJAHOST] order with quantity 0 for {_symbol} ({tag}). No fallback.");
         // Lean cuts an order's tag at OrderRequest.MaxTagLength characters; the queue holds the tag the order will carry
         tag = tag.Truncate(OrderRequest.MaxTagLength);
         if (_mirrorFills)
         {
            double price = _runtime.TakeRoutedFillPrice();
            if (double.IsNaN(price) || double.IsInfinity(price) || price <= 0)
               throw new InvalidOperationException(string.Format(CultureInfo.InvariantCulture,
                  "[MIRROR-FILLS] order {0} {1} ({2}) without the strategy's fill price ({3}): a market entry "
                  + "that fills at a later tick (fill-at-next-tick) has no price when it is routed. No fallback.",
                  signedQuantity, _symbol, tag, price));
            _mirrorQueue.Enqueue((signedQuantity, (decimal)price, tag));
         }
         var ticket = _algorithm.MarketOrder(_symbol, signedQuantity, asynchronous: _algorithm.LiveMode, tag: tag);
         if (ticket.Status == OrderStatus.Invalid)
            throw new InvalidOperationException(
               $"[NINJAHOST] Lean rejected the market order {signedQuantity} {_symbol} ({tag}): "
               + $"{ticket.SubmitRequest?.Response?.ErrorMessage}. The engine position would no longer match the "
               + "strategy's - stopping. No fallback.");
      }
   }
}
