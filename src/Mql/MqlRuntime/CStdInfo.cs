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

namespace QuantroLean.Mql.Runtime
{
    // The MQL5 standard-library info wrappers (from Trade\SymbolInfo.mqh, Trade\PositionInfo.mqh,
    // Trade\AccountInfo.mqh). An EA's #include of them is ignored by the compiler; these runtime types supply the
    // classes, reading through the ambient MqlRuntimeContext. A starter subset, grown as the corpus needs more.

    /// <summary>MQL5 <c>CSymbolInfo</c>: a symbol's quotes and specification.</summary>
    public class CSymbolInfo
    {
        private string _name = "";
        private static IMqlEnvironment Env => MqlRuntimeContext.Current;

        public bool Name(string name) { _name = name; return true; }
        public string Name() => _name;
        public bool Refresh() => true;
        public bool RefreshRates() => true;
        public bool Select() => true;

        public double Bid() => Env.SymbolInfoDouble(_name, MqlEnums.SYMBOL_BID);
        public double Ask() => Env.SymbolInfoDouble(_name, MqlEnums.SYMBOL_ASK);
        public double Last() => Env.SymbolInfoDouble(_name, MqlEnums.SYMBOL_LAST);
        public double Point() => Env.SymbolInfoDouble(_name, MqlEnums.SYMBOL_POINT);
        public int Digits() => (int)Env.SymbolInfoInteger(_name, MqlEnums.SYMBOL_DIGITS);
        public int Spread() => (int)Env.SymbolInfoInteger(_name, MqlEnums.SYMBOL_SPREAD);
        public int StopsLevel() => (int)Env.SymbolInfoInteger(_name, MqlEnums.SYMBOL_TRADE_STOPS_LEVEL);
        public double LotsMin() => Env.SymbolInfoDouble(_name, MqlEnums.SYMBOL_VOLUME_MIN);
        public double LotsMax() => Env.SymbolInfoDouble(_name, MqlEnums.SYMBOL_VOLUME_MAX);
        public double LotsStep() => Env.SymbolInfoDouble(_name, MqlEnums.SYMBOL_VOLUME_STEP);
        public double TickValue() => Env.SymbolInfoDouble(_name, MqlEnums.SYMBOL_TRADE_TICK_VALUE);
        public double TickSize() => Env.SymbolInfoDouble(_name, MqlEnums.SYMBOL_TRADE_TICK_SIZE);
        public double ContractSize() => Env.SymbolInfoDouble(_name, MqlEnums.SYMBOL_TRADE_CONTRACT_SIZE);
        public double VolumeMin() => Env.SymbolInfoDouble(_name, MqlEnums.SYMBOL_VOLUME_MIN);
        public double VolumeMax() => Env.SymbolInfoDouble(_name, MqlEnums.SYMBOL_VOLUME_MAX);
        public double VolumeStep() => Env.SymbolInfoDouble(_name, MqlEnums.SYMBOL_VOLUME_STEP);
        public int TradeFillFlags() => (int)Env.SymbolInfoInteger(_name, MqlEnums.SYMBOL_FILLING_MODE);
        public int TradeMode() => (int)Env.SymbolInfoInteger(_name, MqlEnums.SYMBOL_TRADE_MODE);
        public int TradeCalcMode() => (int)Env.SymbolInfoInteger(_name, MqlEnums.SYMBOL_TRADE_CALC_MODE);
        public int TradeExecution() => (int)Env.SymbolInfoInteger(_name, MqlEnums.SYMBOL_TRADE_EXEMODE);
        public double FreezeLevel() => Env.SymbolInfoDouble(_name, MqlEnums.SYMBOL_TRADE_FREEZE_LEVEL);
        public double MarginInitial() => Env.SymbolInfoDouble(_name, MqlEnums.SYMBOL_MARGIN_INITIAL);
        public double SwapLong() => Env.SymbolInfoDouble(_name, MqlEnums.SYMBOL_SWAP_LONG);
        public double SwapShort() => Env.SymbolInfoDouble(_name, MqlEnums.SYMBOL_SWAP_SHORT);
        public string CurrencyBase() { string v = ""; Env.SymbolInfoString(_name, MqlEnums.SYMBOL_CURRENCY_BASE, ref v); return v; }
        public string CurrencyProfit() { string v = ""; Env.SymbolInfoString(_name, MqlEnums.SYMBOL_CURRENCY_PROFIT, ref v); return v; }
        public string CurrencyMargin() { string v = ""; Env.SymbolInfoString(_name, MqlEnums.SYMBOL_CURRENCY_MARGIN, ref v); return v; }
        public string Description() { string v = ""; Env.SymbolInfoString(_name, MqlEnums.SYMBOL_DESCRIPTION, ref v); return v; }

        /// <summary>Rounds a price to the symbol's tick size, then to its digits - MQL5 CSymbolInfo::NormalizePrice.</summary>
        public double NormalizePrice(double price)
        {
            double tick = TickSize();
            if (tick > 0) price = System.Math.Round(price / tick) * tick;
            return System.Math.Round(price, Digits());
        }
    }

    /// <summary>MQL5 <c>CPositionInfo</c>: the selected position's properties.</summary>
    public class CPositionInfo
    {
        private static IMqlEnvironment Env => MqlRuntimeContext.Current;

        public bool Select(string symbol) => Env.PositionSelect(symbol);
        public bool SelectBySymbol(string symbol) => Env.PositionSelect(symbol);
        public bool SelectByMagic(string symbol, long magic) => Env.PositionSelect(symbol);
        public bool SelectByIndex(int index) => Env.PositionSelect(Env.PositionGetSymbol(index));
        public bool SelectByTicket(long ticket) => false;   // NOT-WIRED: no by-ticket position state yet

        public int PositionType() => (int)Env.PositionGetInteger(MqlEnums.POSITION_TYPE);
        public long Magic() => Env.PositionGetInteger(MqlEnums.POSITION_MAGIC);
        public long Ticket() => Env.PositionGetInteger(MqlEnums.POSITION_TICKET);
        public double Volume() => Env.PositionGetDouble(MqlEnums.POSITION_VOLUME);
        public double PriceOpen() => Env.PositionGetDouble(MqlEnums.POSITION_PRICE_OPEN);
        public double PriceCurrent() => Env.PositionGetDouble(MqlEnums.POSITION_PRICE_CURRENT);
        public double StopLoss() => Env.PositionGetDouble(MqlEnums.POSITION_SL);
        public double TakeProfit() => Env.PositionGetDouble(MqlEnums.POSITION_TP);
        public double Profit() => Env.PositionGetDouble(MqlEnums.POSITION_PROFIT);
        public double Swap() => Env.PositionGetDouble(MqlEnums.POSITION_SWAP);
        public double Commission() => 0.0; // POSITION_COMMISSION is not an MQL5 position property (NOT-WIRED)
        public long Identifier() => Env.PositionGetInteger(MqlEnums.POSITION_IDENTIFIER);
        public long TimeMsc() => Env.PositionGetInteger(MqlEnums.POSITION_TIME_MSC);
        public long TimeUpdate() => Env.PositionGetInteger(MqlEnums.POSITION_TIME_UPDATE);
        public string Comment() => Env.PositionGetString(MqlEnums.POSITION_COMMENT);
        public string ExternalId() => Env.PositionGetString(MqlEnums.POSITION_EXTERNAL_ID);
        public string Symbol() => Env.PositionGetSymbol(0);
        public int Type() => (int)Env.PositionGetInteger(MqlEnums.POSITION_TYPE);
        public long Time() => Env.PositionGetInteger(MqlEnums.POSITION_TIME);
    }

    /// <summary>MQL5 <c>CAccountInfo</c>: the account's money figures.</summary>
    public class CAccountInfo
    {
        private static IMqlEnvironment Env => MqlRuntimeContext.Current;

        public double Balance() => Env.AccountInfoDouble(MqlEnums.ACCOUNT_BALANCE);
        public double Credit() => Env.AccountInfoDouble(MqlEnums.ACCOUNT_CREDIT);
        public double Profit() => Env.AccountInfoDouble(MqlEnums.ACCOUNT_PROFIT);
        public double Equity() => Env.AccountInfoDouble(MqlEnums.ACCOUNT_EQUITY);
        public double Margin() => Env.AccountInfoDouble(MqlEnums.ACCOUNT_MARGIN);
        public double FreeMargin() => Env.AccountInfoDouble(MqlEnums.ACCOUNT_MARGIN_FREE);
        public long Login() => Env.AccountInfoInteger(MqlEnums.ACCOUNT_LOGIN);
        public int Leverage() => (int)Env.AccountInfoInteger(MqlEnums.ACCOUNT_LEVERAGE);
        public int MarginMode() => (int)Env.AccountInfoInteger(MqlEnums.ACCOUNT_MARGIN_MODE);
        public double MarginLevel() => Env.AccountInfoDouble(MqlEnums.ACCOUNT_MARGIN_LEVEL);
        public bool MarginCheck(string symbol, int orderType, double volume, double price, ref double margin) { margin = 0; return true; } // NOT-WIRED
        public double MarginCall() => Env.AccountInfoDouble(MqlEnums.ACCOUNT_MARGIN_SO_CALL);
        public double MarginStopOut() => Env.AccountInfoDouble(MqlEnums.ACCOUNT_MARGIN_SO_SO);
        public int TradeMode() => (int)Env.AccountInfoInteger(MqlEnums.ACCOUNT_TRADE_MODE);
        public bool TradeAllowed() => Env.AccountInfoInteger(MqlEnums.ACCOUNT_TRADE_ALLOWED) != 0;
        public bool TradeExpert() => Env.AccountInfoInteger(MqlEnums.ACCOUNT_TRADE_EXPERT) != 0;
        // The env has no account-string accessor yet, so these are NOT-WIRED (return empty).
        public string Currency() => "";
        public string Company() => "";
        public string Name() => "";
        public string Server() => "";
        public double MarginInitial() => Env.AccountInfoDouble(MqlEnums.ACCOUNT_MARGIN_INITIAL);
        public double MarginMaintenance() => Env.AccountInfoDouble(MqlEnums.ACCOUNT_MARGIN_MAINTENANCE);

        /// <summary>The free margin that would remain after opening the order; negative means not enough money.</summary>
        public double FreeMarginCheck(string symbol, int orderType, double volume, double price) =>
            FreeMargin() - Env.OrderCalcMargin(orderType, symbol, volume, price);
    }

    /// <summary>MQL5 <c>CDealInfo</c> (Trade\DealInfo.mqh): a deal from the trade history. NOT-WIRED: no history yet.</summary>
    public class CDealInfo
    {
        public bool SelectByIndex(int index) => false;
        public long Ticket() => 0;
        public void Ticket(long ticket) { }  // MT5 CDealInfo setter form: select the deal by ticket. NOT-WIRED.
        public int DealType() => 0;          // ENUM_DEAL_TYPE
        public int Entry() => 0;             // ENUM_DEAL_ENTRY
        public double Profit() => 0.0;
        public double Price() => 0.0;
        public double Volume() => 0.0;
        public double Swap() => 0.0;
        public double Commission() => 0.0;
        public long Magic() => 0;
        public long PositionId() => 0;
        public long Time() => 0;
        public string Symbol() => "";
        public string Comment() => "";
        public long InfoInteger(int propId) => 0;
        public double InfoDouble(int propId) => 0.0;
        public string InfoString(int propId) => "";
    }

    /// <summary>MQL5 <c>COrderInfo</c> (Trade\OrderInfo.mqh): a pending order. NOT-WIRED: no order state yet.</summary>
    public class COrderInfo
    {
        public bool Select(long ticket) => false;
        public bool SelectByIndex(int index) => false;
        public long Ticket() => 0;
        public void Ticket(long ticket) { }  // MT5 COrderInfo setter form: select the order by ticket. NOT-WIRED.
        public int OrderType() => 0;         // ENUM_ORDER_TYPE
        public int State() => 0;             // ENUM_ORDER_STATE
        public long Magic() => 0;
        public long TimeSetup() => 0;
        public long TimeExpiration() => 0;
        public double VolumeInitial() => 0.0;
        public double VolumeCurrent() => 0.0;
        public double PriceOpen() => 0.0;
        public double PriceCurrent() => 0.0;
        public double StopLoss() => 0.0;
        public double TakeProfit() => 0.0;
        public string Symbol() => "";
        public string Comment() => "";
        public long InfoInteger(int propId) => 0;
        public double InfoDouble(int propId) => 0.0;
        public string InfoString(int propId) => "";
    }

    /// <summary>MQL5 <c>CMoneyFixedMargin</c> (Expert\Money\MoneyFixedMargin.mqh): position sizing by a fixed margin
    /// percentage. NOT-WIRED sizing: returns the symbol's minimum lot until the broker/money manager is wired.</summary>
    public class CMoneyFixedMargin
    {
        private static IMqlEnvironment Env => MqlRuntimeContext.Current;
        private double _percent = 10.0;
        private string _symbol = "";

        public bool Init(object symbol, int period, double point) { return true; }
        public double Percent() => _percent;
        public void Percent(double percent) => _percent = percent;
        public double CheckOpenLong(double price, double sl) => Env.SymbolInfoDouble(_symbol, MqlEnums.SYMBOL_VOLUME_MIN);
        public double CheckOpenShort(double price, double sl) => Env.SymbolInfoDouble(_symbol, MqlEnums.SYMBOL_VOLUME_MIN);
    }
}
