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
    }

    /// <summary>MQL5 <c>CPositionInfo</c>: the selected position's properties.</summary>
    public class CPositionInfo
    {
        private static IMqlEnvironment Env => MqlRuntimeContext.Current;

        public bool Select(string symbol) => Env.PositionSelect(symbol);
        public bool SelectByMagic(string symbol, long magic) => Env.PositionSelect(symbol);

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
        public string Symbol() => Env.PositionGetSymbol(0);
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

        /// <summary>The free margin that would remain after opening the order; negative means not enough money.</summary>
        public double FreeMarginCheck(string symbol, int orderType, double volume, double price) =>
            FreeMargin() - Env.OrderCalcMargin(orderType, symbol, volume, price);
    }
}
