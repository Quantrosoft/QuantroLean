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
using System.Runtime.CompilerServices;
using NinjaTrader.Cbi;

namespace QuantroLean.NinjaShim.Hosting
{
   /// <summary>[ACCOUNT-VALUES] The values a strategy reads with Account.Get(AccountItem, Currency), as measured on the
   /// platform's replay account (a strategy on a market replay, 39 readings over four days, seven trades of one
   /// contract, no commission):
   /// <list type="bullet">
   /// <item>CashValue = the starting cash + the realized profit. A closed trade shows there only after its exit
   /// execution: inside the exit's OnExecutionUpdate the old value still stands, from the next bar update on the new
   /// one. RealizedProfitLoss and GrossRealizedProfitLoss follow the same way (equal without commission).</item>
   /// <item>UnrealizedProfitLoss is 0 at every bar update while a position is open (6 of 6 readings). At the exit
   /// execution it holds the closing position marked at the last trade price before the fill (7 of 7 exits against
   /// the tick tape of those days: -110 / -105 / 535 / -515 / -1455 / -355 / -130 where the trades made -110 / -125 /
   /// 515 / -525 / -1465 / -355 / -160), and it keeps that value after the position is flat until the next entry
   /// execution sets it to 0.</item>
   /// <item>NetLiquidation = CashValue + UnrealizedProfitLoss as of the last of those two events; like the unrealized
   /// value it is not updated in between (after an exit it keeps the old cash plus that profit).</item>
   /// <item>BuyingPower 0, Commission 0, ExcessInitialMargin the starting cash (it stayed at 100000 while the cash
   /// fell to 98290).</item>
   /// </list>
   /// Any other item is not measured and throws. The host sets <see cref="StartCash"/>; an account without it throws
   /// instead of answering 0.
   /// <para>The account's collections, measured in the same run: <c>Account.Executions</c> holds every execution, the
   /// current one already inside its own OnExecutionUpdate; <c>Account.Orders</c> holds every order of the strategy and
   /// keeps the filled ones (10 after 10 orders); <c>Account.Positions</c> changes only after the execution event: at
   /// an entry's execution it is still empty, at an exit's execution it still holds the position, at the next bar it
   /// holds the open position (instrument, side, quantity) or nothing when flat.</para></summary>
   public sealed class ShimAccountValues
   {
      private readonly System.Collections.Generic.HashSet<Order> _orders = new System.Collections.Generic.HashSet<Order>();
      private Position _position;   // the account's own position object (not the strategy's)

      /// <summary>An order of the account was updated: the account keeps it.</summary>
      internal void OrderSeen(Account account, Order order)
      {
         if (order != null && _orders.Add(order)) account.Orders.Add(order);
      }

      /// <summary>An execution is about to reach the script: the account holds it (and its order) already.</summary>
      internal void ExecutionSeen(Account account, Execution execution)
      {
         if (execution == null) return;
         OrderSeen(account, execution.Order);
         account.Executions.Add(execution);
      }

      /// <summary>After an execution event: the account's position follows the strategy's.</summary>
      internal void SyncPosition(Account account, Position strategyPosition, Instrument instrument)
      {
         bool open = strategyPosition != null && strategyPosition.MarketPosition != MarketPosition.Flat
                     && strategyPosition.Quantity != 0;
         if (!open)
         {
            if (_position != null) { account.Positions.Remove(_position); _position = null; }
            return;
         }
         if (_position == null)
         {
            _position = new Position { Account = account };
            account.Positions.Add(_position);
         }
         _position.Instrument     = strategyPosition.Instrument ?? instrument;
         _position.MarketPosition = strategyPosition.MarketPosition;
         _position.Quantity       = strategyPosition.Quantity;
         _position.AveragePrice   = strategyPosition.AveragePrice;
      }

      private static readonly ConditionalWeakTable<Account, ShimAccountValues> Table =
         new ConditionalWeakTable<Account, ShimAccountValues>();

      /// <summary>The values of one account (created on first use).</summary>
      public static ShimAccountValues For(Account account) => Table.GetValue(account, _ => new ShimAccountValues());

      private double _startCash = double.NaN;
      private double _grossVisible, _commissionVisible;   // realized, as the script sees it
      private double _grossPending, _commissionPending;   // realized by an exit, shown from the next bar update on
      private double _unrealized, _netLiquidation;

      /// <summary>The account's cash at the start of the run (the host's starting cash).</summary>
      public double StartCash
      {
         get => _startCash;
         set { _startCash = value; _netLiquidation = value + _grossVisible - _commissionVisible + _unrealized; }
      }

      private double Cash => _startCash + _grossVisible - _commissionVisible;

      /// <summary>A trade of the account closed (called before its exit execution reaches the script);
      /// <paramref name="unrealizedAtExit"/> is the position marked at the last trade before the fill.</summary>
      internal void TradeClosed(double grossProfit, double commission, double unrealizedAtExit)
      {
         _grossPending += grossProfit;
         _commissionPending += commission;
         _unrealized = unrealizedAtExit;
         _netLiquidation = Cash + _unrealized;
      }

      /// <summary>An entry execution is about to reach the script.</summary>
      internal void EntryExecution()
      {
         _unrealized = 0;
         _netLiquidation = Cash;
      }

      /// <summary>A bar update is about to reach the strategy: realized profit of earlier exits becomes visible.</summary>
      internal void BarUpdate()
      {
         if (_grossPending == 0 && _commissionPending == 0) return;
         _grossVisible += _grossPending;
         _commissionVisible += _commissionPending;
         _grossPending = _commissionPending = 0;
      }

      public double Get(AccountItem item)
      {
         if (double.IsNaN(_startCash))
            throw new InvalidOperationException(
               "[ACCOUNT-VALUES] Account.Get(" + item + ") on an account whose starting cash the host never set. "
             + "No fallback to 0.");
         switch (item)
         {
            case AccountItem.CashValue:               return Cash;
            case AccountItem.RealizedProfitLoss:      return _grossVisible - _commissionVisible;
            case AccountItem.GrossRealizedProfitLoss: return _grossVisible;
            case AccountItem.Commission:              return _commissionVisible;
            case AccountItem.UnrealizedProfitLoss:    return _unrealized;
            case AccountItem.NetLiquidation:          return _netLiquidation;
            case AccountItem.BuyingPower:             return 0;
            case AccountItem.ExcessInitialMargin:     return _startCash;
            default:
               throw new NotSupportedException(
                  "[ACCOUNT-VALUES] Account.Get(" + item + ") is not measured on the platform's replay account; "
                + "only CashValue, RealizedProfitLoss, GrossRealizedProfitLoss, Commission, UnrealizedProfitLoss, "
                + "NetLiquidation, BuyingPower and ExcessInitialMargin are. No fallback to 0.");
         }
      }
   }
}
