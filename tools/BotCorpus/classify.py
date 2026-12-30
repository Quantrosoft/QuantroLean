# MIT License
# Copyright (c) 2026 Quantrosoft Pte. Ltd.
#
# Permission is hereby granted, free of charge, to any person obtaining a copy
# of this software and associated documentation files (the "Software"), to deal
# in the Software without restriction, including without limitation the rights
# to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
# copies of the Software, and to permit persons to whom the Software is
# furnished to do so, subject to the following conditions:
#
# The above copyright notice and this permission notice shall be included in all
# copies or substantial portions of the Software.
#
# THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
# IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
# FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
# AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
# LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
# OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
# SOFTWARE.
"""Sort a corpus of downloaded trading sources into bots and everything else, per platform.

A bot is a source that decides on its own when to enter and exit (a strategy class, an expert advisor, a trading
system); indicators, libraries, tools, manual-trading panels, framework copies and unreadable files are kept apart, so
the run-all test of the shims takes the bots only. The decision reads the text only (nothing is imported or run - the
sources are not ours) and is made per platform by the rules in RULES: a file is a bot when its platform's `bot`
pattern matches and none of its `not` patterns does; every other file gets the first `kind` whose pattern matches, else
`other`.

The corpus layout is the one the downloader writes: <corpus>/<platform>/<sha256>.<ext> plus a files CSV
(platform;repo;path;commit;sha256;...) naming where each file came from.

Output: <out>/inventory.csv (platform;sha256;ext;kind;reason;classes;imports;first_repo;first_path;copies) and one
summary line per platform (files, bots, then the other kinds).

    python -I classify.py --corpus <dir> --files <files.csv> --out <dir> [--platform p,...]
"""
from __future__ import annotations

import argparse
import csv
import os
import re
import sys
from collections import Counter, defaultdict

M = re.MULTILINE


def rx(p, flags=M):
    return re.compile(p, flags)


# Per platform: "bot" = the patterns that ALL must match for a bot; "not" = a match makes it no bot; "kinds" = the
# label of a file that is no bot (first match wins). Patterns are matched against the text with comments left in -
# a commented-out strategy is rare and the run test reports it.
RULES = {
    "pine": {
        "bot": [rx(r"^\s*strategy\s*\("), rx(r"strategy\.(entry|order)\s*\(")],
        "not": [],
        "kinds": [("library", rx(r"^\s*library\s*\(")), ("indicator", rx(r"^\s*(indicator|study)\s*\(")),
                  ("strategy-without-orders", rx(r"^\s*strategy\s*\("))],
    },
    "freqtrade": {
        "bot": [rx(r"^class\s+\w+\s*\((?!\s*\))[^)]*\)\s*:"),
                rx(r"def\s+(populate_entry_trend|populate_buy_trend|populate_exit_trend|populate_sell_trend)\s*\("
                   r"|^class\s+\w+\s*\((?!\s*\)|[^)]*\b(IStrategy|ABC|object|Enum|NamedTuple)\b)[^)]*\)\s*:[\s\S]*def\s+(populate_indicators|custom_stake_amount|leverage|confirm_trade_entry)\s*\(")],
        "not": [rx(r"^class\s+IStrategy\s*\(")],
        "kinds": [("framework", rx(r"^class\s+IStrategy\s*\(")), ("hyperopt", rx(r"IHyperOptLoss|IHyperOpt\b")),
                  ("freqai-model", rx(r"IFreqaiModel|BaseRegressionModel|BaseClassifierModel")),
                  ("init", rx(r"\A\s*(from|import)[^\n]*\n(\s*(from|import)[^\n]*\n|\s*\n)*\Z"))],
    },
    "backtrader": {
        # a bt.Strategy; or a class over a base of its repository (itself a bt.Strategy) that sends orders. An indented
        # class is one inside the function that runs it, or under "if bt is not None": the worker calls such functions
        "bot": [rx(r"^[ \t]*class\s+\w+\s*\(\s*[\w.]*Strategy\b[^)]*\)|^class\s+\w+\s*\(\s*(?!Base(Model|Exception|Settings)\b)\w*([Ss]trat|Base|Template|Skeleton)\w*\s*\)"),
                rx(r"def\s+next\s*\("),
                rx(r"^[ \t]*class\s+\w+\s*\(\s*[\w.]*Strategy\b[^)]*\)|\bself\.(buy|sell|close|order_target\w*)\s*\("), rx(r"\bbacktrader\b|\bbt\.|^class\s+\w+\s*\(\s*[\w.]*Strategy\s*\)")],
        "not": [rx(r"^class\s+(MetaStrategy|BackBroker)\b")],
        "kinds": [("framework", rx(r"^class\s+(MetaStrategy|BackBroker)\b")), ("indicator", rx(r"^class\s+\w+\s*\(\s*[\w.]*Indicator\s*\)")),
                  ("analyzer", rx(r"^class\s+\w+\s*\(\s*[\w.]*Analyzer\s*\)")),
                  ("feed", rx(r"^class\s+\w+\s*\(\s*[\w.]*(DataBase|PandasData|GenericCSVData)\s*\)"))],
    },
    "backtestingpy": {
        "bot": [rx(r"^[ \t]*class\s+\w+\s*\(\s*[\w.]*(Strategy|TrailingStrategy|SignalStrategy)\s*\)"), rx(r"def\s+next\s*\(")],
        "not": [],
        "kinds": [],
    },
    "mt5_python": {     # a live program: it logs in, asks for prices, sends orders and has a start of its own
        "bot": [rx(r"^\s*(import|from)\s+(MetaTrader5|mt5linux|pymt5linux)\b"), rx(r"\border_send\s*\("),
                rx(r"\bcopy_(rates|ticks)_\w+\s*\(|\bsymbol_info_tick\s*\("),
                rx(r"^if\s+__name__\s*==|^while\b|^(asyncio\.)?\w*(main|run|start|loop|bot|trade)\w*(\.\w+)*\s*\(|^(if\s+not\s+)?mt5\.initialize"
                   r"|^\s*(async\s+)?def\s+(main|run|start|trade|bot|launch|execute|loop|begin|live)(_\w*)?\s*\(")],
        "not": [rx(r"\bFlask\s*\(|\bFastAPI\s*\(|\bFastMCP\s*\(|\bHTTPServer\s*\(|\brpyc\.Service\b|\bzmq\.Context\s*\(|\bsocketserver\b|\bAPIRouter\s*\("),
                rx(r"^\s*(import|from)\s+(telethon|pyrogram)\b"), rx(r"^\s*(import|from)\s+(unittest|pytest)\b")],
        "kinds": [("signal-copier", rx(r"^\s*(import|from)\s+(telethon|pyrogram)\b")), ("test", rx(r"^\s*(import|from)\s+(unittest|pytest)\b")),
                  ("service", rx(r"\bFlask\s*\(|\bFastAPI\s*\(|\bFastMCP\s*\(|\bHTTPServer\s*\(|\brpyc\.Service\b|\bzmq\.Context\s*\(|\bsocketserver\b|\bAPIRouter\s*\(")),
                  ("library", rx(r"^(class|def)\s+\w+"))],
    },
    "exchange_py": {     # a live program around the client of an exchange or a broker: prices, orders and a start of its own
        "bot": [rx(r"^\s*(from\s+|import\s[\w ,.]*\b)(ccxt|ccxtpro|binance|alpaca|alpaca_trade_api|ib_insync|ib_async|ibapi|pyupbit|pybithumb|pybit|oandapyV20|v20|tpqoa|oanda_candles|hyperliquid|okx|okex|bitmex|bitmex_websocket|kucoin|kucoin_futures|krakenex|pykrakenapi|kiteconnect|dhanhq|SmartApi|smartapi|fyers_apiv3|openalgo|coinbase|cbpro|gdax|coinbasepro|futu|futuquant|moomoo|robin_stocks|xtquant)\b|api\.((exchange|pro)\.)?coinbase\.com|api\.bitget\.com|open-api(-vst)?\.bingx\.com|(contract|api|futures)\.mexc\.com|gateio\.ws|gateapi\.io|api-futures\.kucoin\.com|(api|cdn|cdn-ind|testnet-api)\.(\w+\.)*(delta\.exchange|deltaex\.org)|\b(binance\.(com|us|vision)|alpaca\.markets|api\.bybit\.com|api.hyperliquid.xyz|okx.com/api|bitmex.com/api|api.kucoin.com|api.kraken.com|api.kite.trade|fx(trade|practice)\.oanda\.com)"),
                rx(r"(?i)\b(create|place|submit|new|send|futures_create)_?(\w+_)?(order|orders|oco|bracket)(_\w+)?\s*\(|\border_(market|limit|oco|buy|sell)\w*\s*\(|\b(market|limit|stop_limit|trigger_bracket)_order(_\w+)?\s*\(|/orders?\b|\b(buy|sell)_(market|limit)_order\s*\(|\b(OrderCreate|market_open|bulk_orders|placesmartorder|placeOrderFullResponse|order_stock|order_stock_async)\s*\("),
                rx(r"(?i)ohlcv|klines?\b|get_(latest_)?(bars?|barset)\b|get_(stock|crypto)_(latest_)?(bars?|quote|trade)|reqHistoricalData|reqMktData|reqRealTimeBars|fetch_tickers?\b|get_symbol_ticker"
                   r"|ticker/price|\bget_(candles|product\w*|best_bid_ask|market_snapshot|stock_quote|order_book|rt_ticker|latest_price|stock_historicals|crypto_historicals|quotes)\s*\(|/products/|get_(latest|last)_(trade|quote)|\bget_current_price\s*\(|\bget_tickers\s*\(|latest_information_for_symbol|subscribe_(bars|quotes|trades)|historical_data\w*\s*\(|watch_(ticker|trades|order_book)"
                   r"|\bInstrumentsCandles|\bPricing(Info|Stream)\b|/(candles|pricing)\b|\b(get_collector|candles_snapshot|all_mids|l2_snapshot|user_state)\s*\(|\bget_history\s*\(|\bgetCandleData\s*\(|\bintraday_minute_data\s*\(|\bhistorical_daily_data\s*\(|\bltpData\s*\(|\bkite\w*\.(ltp|quote|ohlc)\s*\(|\bget_(market_data|market_data_ex|local_data|full_tick)\s*\(|\bsubscribe_(whole_)?quote\s*\(|\bfyers\w*\.(history|quotes)\s*\(|\bclient\.(history|quotes)\s*\(\s*symbol|\b(KiteTicker|SmartWebSocketV2|FyersDataSocket)\b"),
                rx(r"^if\s+__name__\s*==|^while\b|^(asyncio\.)?\w*(main|run|start|loop|bot|trade)\w*(\.\w+)*\s*\(|\brun_forever\s*\(|\bwhile\s+(True|1)\b|\badd_job\s*\(|\bschedule\.every"
                   r"|^\s*(async\s+)?def\s+(main|run|start|trade|bot|launch|execute|loop|begin|live)(_\w*)?\s*\(")],
        "not": [rx(r"\bFlask\s*\(|\bFastAPI\s*\(|\bFastMCP\s*\(|\bHTTPServer\s*\(|\brpyc\.Service\b|\bzmq\.Context\s*\(|\bsocketserver\b|\bAPIRouter\s*\(|\bBlueprint\s*\(|^\s*import\s+streamlit\b"),
                rx(r"^\s*(import|from)\s+(telethon|pyrogram)\b"), rx(r"^\s*(import|from)\s+(unittest|pytest)\b|\bMagicMock\b"),
                rx(r"^\s*(import|from)\s+(MetaTrader5|mt5linux|freqtrade|backtrader|hummingbot|vnpy|jesse|lumibot|nautilus_trader|octobot\w*|investing_algorithm_framework)\b"),
                rx(r"^\s*class\s+(Exchange|binance|bybit|okx|kraken|EClient|EWrapper|IB)\b")],
        "kinds": [("signal-copier", rx(r"^\s*(import|from)\s+(telethon|pyrogram)\b")), ("test", rx(r"^\s*(import|from)\s+(unittest|pytest)\b|\bMagicMock\b")),
                  ("service", rx(r"\bFlask\s*\(|\bFastAPI\s*\(|\bFastMCP\s*\(|\bHTTPServer\s*\(|\brpyc\.Service\b|\bzmq\.Context\s*\(|\bsocketserver\b|\bAPIRouter\s*\(|\bBlueprint\s*\(|^\s*import\s+streamlit\b")),
                  ("other-platform", rx(r"^\s*(import|from)\s+(MetaTrader5|mt5linux|freqtrade|backtrader|hummingbot|vnpy|jesse|lumibot|nautilus_trader|octobot\w*|investing_algorithm_framework)\b")),
                  ("library", rx(r"^(class|def)\s+\w+"))],
    },
    "vnpy": {
        "bot": [rx(r"^class\s+\w+\s*\(\s*[\w.]*(CtaTemplate|TargetPosTemplate)\s*\)"), rx(r"\.(buy|short|sell|cover|sendOrder|send_order|set_target_pos|setTargetPos)\s*\(")],
        "not": [rx(r"^class\s+(CtaTemplate|BacktestingEngine|CtaEngine)\b")],
        "kinds": [("framework", rx(r"^class\s+(CtaTemplate|BacktestingEngine|CtaEngine)\b")), ("portfolio-strategy", rx(r"\(\s*(StrategyTemplate|SpreadStrategyTemplate)\s*\)")),
                  ("signal", rx(r"\(\s*CtaSignal\s*\)"))],
    },
    "bt": {         # portfolios of the bt library: a script around a bt.Strategy
        "bot": [rx(r"^\s*(import\s+bt\b|from\s+bt\b|import\s+[\w, ]*\bbt\b)"), rx(r"\bStrategy\s*\(|\bBacktest\s*\("), rx(r"\balgos\b|\bAlgo\b")],
        "not": [rx(r"^class\s+(StrategyBase|Backtest|AlgoStack|RunOnce|SelectAll)\b|\bTestCase\b|^\s*(import|from)\s+(unittest|pytest)\b|^def\s+test_")],
        "kinds": [("framework", rx(r"^class\s+(StrategyBase|Backtest|AlgoStack|RunOnce|SelectAll)\b")), ("test", rx(r"\bTestCase\b|^\s*(import|from)\s+(unittest|pytest)\b|^def\s+test_"))],
    },
    "tqsdk": {      # programs of their own around a TqApi
        "bot": [rx(r"^\s*(from|import)\s+tqsdk\b"), rx(r"\bTqApi\s*\("), rx(r"\b(insert_order|set_target_volume)\s*\(|\bTargetPosTask\b")],
        "not": [rx(r"^class\s+(TqApi|TargetPosTask|TqSim)\b|\bTestCase\b|^\s*(import|from)\s+(unittest|pytest)\b")],
        "kinds": [("framework", rx(r"^class\s+(TqApi|TargetPosTask|TqSim)\b")), ("data", rx(r"\bTqApi\s*\("))],
    },
    "pyalgotrade": {
        "bot": [rx(r"^class\s+\w+\s*\([^)]*(BacktestingStrategy|BaseStrategy|strategy\.Strategy|LiveStrategy)[^)]*\)"), rx(r"def\s+onBars\s*\(")],
        "not": [rx(r"^class\s+(BacktestingStrategy|BaseStrategy)\b|\bTestCase\b|^\s*(import|from)\s+(unittest|pytest)\b")],
        "kinds": [("framework", rx(r"^class\s+(BacktestingStrategy|BaseStrategy)\b")), ("test", rx(r"\bTestCase\b|^\s*(import|from)\s+(unittest|pytest)\b"))],
    },
    "lumibot": {        # news read by a language model and options have no data here
        "bot": [rx(r"^class\s+\w+\s*\([^)]*Strategy[^)]*\)"), rx(r"def\s+on_trading_iteration\s*\("), rx(r"\bcreate_order\s*\(|\bsell_all\s*\(|\bOrder\s*\(")],
        "not": [rx(r"finbert|estimate_sentiment|\bopenai\b|\banthropic\b|create_agent|self\.agents\b"), rx(r"\bget_chains\s*\(|asset_type\s*=\s*[\"']option|AssetType\.OPTION|OptionsHelper|get_greeks"),
                rx(r"^\s*(import|from)\s+(unittest|pytest)\b"), rx(r"^class\s+Strategy\b")],
        "kinds": [("test", rx(r"^\s*(import|from)\s+(unittest|pytest)\b")), ("framework", rx(r"^class\s+Strategy\b")),
                  ("news-model", rx(r"finbert|estimate_sentiment|\bopenai\b|\banthropic\b|create_agent|self\.agents\b")),
                  ("options", rx(r"\bget_chains\s*\(|asset_type\s*=\s*[\"']option|AssetType\.OPTION|OptionsHelper|get_greeks"))],
    },
    "lean_py": {
        "bot": [rx(r"^class\s+\w+\s*\(\s*[\w.]*Algorithm\w*\s*\)"), rx(r"def\s+(Initialize|initialize)\s*\("), rx(r"\bQCAlgorithm(Framework(Bridge)?)?\b|\bAlgorithmImports\b")],
        "not": [],
        "kinds": [("alpha-model", rx(r"\(\s*AlphaModel\s*\)")), ("framework-model",
                  rx(r"\(\s*(PortfolioConstructionModel|RiskManagementModel|ExecutionModel|UniverseSelectionModel)"))],
    },
    "lean_cs": {
        "bot": [rx(r"class\s+\w+\s*:\s*[^{]*\bQCAlgorithm\b"), rx(r"override\s+void\s+Initialize\s*\(")],
        "not": [],
        "kinds": [("framework-model", rx(r":\s*(AlphaModel|PortfolioConstructionModel|RiskManagementModel)"))],
    },
    "mql5": {
        "bot": [rx(r"\bvoid\s+OnTick\s*\("), rx(r"\bCTrade\b|\bOrderSend\s*\(|\bPositionOpen\s*\(|\bCExpert\b")],
        "not": [rx(r"#property\s+indicator_")],
        "kinds": [("indicator", rx(r"#property\s+indicator_|\bOnCalculate\s*\(")),
                  ("script", rx(r"\bvoid\s+OnStart\s*\(")), ("include", rx(r"^\s*class\s+\w+"))],
    },
    "mql4": {
        "bot": [rx(r"\b(void|int)\s+(OnTick|start)\s*\("), rx(r"\bOrderSend\s*\(")],
        "not": [rx(r"#property\s+indicator_"), rx(r"#property\s+show_inputs")],
        "kinds": [("indicator", rx(r"#property\s+indicator_|\bOnCalculate\s*\(|SetIndexBuffer\s*\(")),
                  ("script", rx(r"#property\s+show_inputs|\bvoid\s+OnStart\s*\("))],
    },
    "nt8": {
        "bot": [rx(r"namespace\s+NinjaTrader\.NinjaScript\.Strategies"), rx(r"class\s+\w+\s*:\s*(\w*Strategy\b|(?!MarketAnalyzer|Indicator|NinjaScript)\w*([Ss]trat|Algo|Base)\w*)")],
        "not": [],
        "kinds": [("indicator", rx(r"namespace\s+NinjaTrader\.NinjaScript\.Indicators")),
                  ("addon", rx(r"namespace\s+NinjaTrader\.NinjaScript\.AddOns"))],
    },
    "nt7": {
        "bot": [rx(r"namespace\s+NinjaTrader\.Strategy"), rx(r"class\s+\w+\s*:\s*(\w*Strategy|(?!Indicator|Strategy|MarketAnalyzer|NinjaScript|Column)\w+Base)\b")],
        "not": [],
        "kinds": [("indicator", rx(r"namespace\s+NinjaTrader\.Indicator"))],
    },
    "vectorbt": {
        "bot": [rx(r"Portfolio\.from_(signals|orders|order_func)\s*\(")],
        "not": [],
        "kinds": [],
    },
    "nautilus": {
        "bot": [rx(r"^[ \t]*class\s+\w+\s*\(\s*[\w.]*Strategy(Base)?\s*\)"), rx(r"def\s+on_(bar|quote_tick|trade_tick|data|order_book)")],
        "not": [],
        "kinds": [("config", rx(r"StrategyConfig\b"))],
    },
    "jesse": {
        "bot": [rx(r"^class\s+\w+\s*\(\s*[\w.]*Strategy\s*\)"), rx(r"def\s+(should_long|should_short|go_long|go_short)\s*\(")],
        "not": [],
        "kinds": [],
    },
    "zipline": {
        "bot": [rx(r"def\s+initialize\s*\("), rx(r"\border(_target|_percent|_target_percent|_value|_target_value)?\s*\(")],
        "not": [],
        "kinds": [],
    },
    "hummingbot": {
        "bot": [rx(r"^class\s+\w+\s*\(\s*[\w.]*(ScriptStrategyBase|StrategyV2Base|DirectionalStrategyBase|StrategyPyBase)\s*\)")],
        "not": [],
        "kinds": [("controller", rx(r"Controller(Base|Config)"))],
    },
    "ctrader_py": {
        "bot": [rx(r"def\s+on_(bar|tick|start)\s*\("), rx(r"(ExecuteMarketOrder|execute_market_order|place_|close_position)")],
        "not": [],
        "kinds": [],
    },
    "multicharts": {
        # a signal; or a class over a base of its repository (itself a signal) that sends orders
        "bot": [rx(r":\s*(Portfolio)?SignalObject\b|namespace\s+PowerLanguage\.Strategy\b"), rx(r":\s*(Portfolio)?SignalObject\b|\bOrderCreator\s*\."),
                rx(r":\s*(Portfolio)?SignalObject\b|class\s+\w+\s*:\s*_\w+")],
        "not": [],
        "kinds": [("indicator", rx(r":\s*IndicatorObject\b")), ("function", rx(r":\s*FunctionSeries|FunctionSimple"))],
    },
    "quantower": {
        "bot": [rx(r"class\s+\w+\s*:\s*Strategy\b")],
        "not": [],
        "kinds": [("indicator", rx(r":\s*Indicator\b"))],
    },
    "easylanguage": {
        "bot": [rx(r"\b(buy|sellshort|sell short)\b", re.I)],
        "not": [],
        "kinds": [],
    },
    "afl": {
        # an entry and an exit, also in one line or in one assignment (Buy = Cover = ...); all four set to one constant are none
        "bot": [rx(r"(^|[=;{}])\s*(Buy|Short)\s*=(?!=)", re.M | re.I), rx(r"(^|[=;{}])\s*(Sell|Cover)\s*=(?!=)|\bApplyStop\s*\(", re.M | re.I),
                rx(r"(^|[=;{}])\s*(Buy|Short)\s*=\s*(?!(\w+\s*=\s*)*([01]|True|False|Null)?\s*;)[^;]*;", re.M | re.I)],
        "not": [],
        "kinds": [],
    },
    "prorealtime": {
        "bot": [rx(r"\b(BUY|SELLSHORT)\b[^\n]*\bAT\s+MARKET\b"
                   r"|^[ \t]*(?:IF\b[^\n]*\bTHEN[ \t]+)?(?:BUY|SELLSHORT)\b[^\n]*\bAT\b[^\n]+\b(?:STOP|LIMIT)\b[ \t]*(?://[^\n]*)?$", re.I | re.M)],
        "not": [],
        "kinds": [],
    },
    "sierra": {
        "bot": [rx(r"\bsc\.(BuyEntry|SellEntry|BuyOrder|SellOrder)\s*\(")],
        "not": [rx(r"\bscsf_(TradingSpreadOrderEntry|TradingTriggeredLimitOrderEntry|BidAskQuantityTriggeredStopOrder)\b")],      # tools of the platform for orders by hand
        "kinds": [("header", rx(r"#pragma\s+once|#ifndef"))],
    },
    "gekko": {
        "bot": [rx(r"\badvice\s*\(\s*[^)\s]"), rx(r"\bmodule\.exports\b|^export\s+default\b"), rx(r"\b(check|update|init)\b\s*(=|:|\()")],
        "not": [rx(r"\bmodule\.exports\s*=\s*(Base|Actor|TradingAdvisor)\b")],
        "kinds": [("framework", rx(r"\bmodule\.exports\s*=\s*(Base|Actor|TradingAdvisor)\b")), ("template", rx(r"\badvice\s*\(")), ("indicator", rx(r"prototype\.update\s*="))],
    },
    "zenbot": {
        "bot": [rx(r"\bonPeriod\s*(:|\(|=)"), rx(r"\bgetOptions\b"), rx(r"\bmodule\.exports\b|^export\s+default\b"), rx(r"\bsignal\s*=[^=]")],
        "not": [],
        "kinds": [("framework", rx(r"\bonPeriod\b"))],
    },
    "fmz": {      # a page of the platform's strategy collection, or the source alone
        "bot": [rx(r"``` ?(javascript|js)\b|^\s*function\s+main\s*\("), rx(r"\b(main|onTick)\s*(\(|=)"), rx(r"\.(Buy|Sell|CreateOrder)\b|\$\.(Buy|Sell|CTA|OpenLong|OpenShort)\b")],
        "not": [],
        "kinds": [("template", rx(r"\$\.\w+\s*=\s*function")), ("tool", rx(r"\b(main|onTick)\s*(\(|=)"))],
    },
    "fmz_python": {      # the same collection, the pages whose source is Python
        "bot": [rx(r"``` ?python\b|^\s*def\s+main\s*\("), rx(r"^\s*def\s+(main|onTick)\s*\("), rx(r"\.(Buy|Sell|CreateOrder)\s*\(")],
        "not": [],
        "kinds": [("tool", rx(r"^\s*def\s+main\s*\("))],
    },
    "motivewave": {     # a study that is told to trade
        "bot": [rx(r"\bcom\.motivewave\.platform\.sdk\b"), rx(r"@StudyHeader\b"), rx(r"\.(buy|sell|submitOrders|closeAtMarket|createMarketOrder)\s*\(")],
        "not": [],
        "kinds": [("study", rx(r"@StudyHeader\b")), ("library", rx(r"\bcom\.motivewave\.platform\.sdk\b"))],
    },
    "jforex": {         # a class of the platform's strategy interface, itself or by a base class of its repository
        "bot": [rx(r"\bcom\.dukascopy\.api\b"), rx(r"\bpublic\s+(final\s+)?class\s+\w+[^{]*\b(implements|extends)\b[^{]*(\bIStrategy\b|Strategy\b)")],
        "not": [rx(r"\babstract\s+class\s+\w+[^{]*\bIStrategy\b")],
        "kinds": [("framework", rx(r"\bIStrategy\b")), ("indicator", rx(r"\bimplements\s+[^{]*\bIIndicator\b")), ("library", rx(r"\bcom\.dukascopy\.api\b"))],
    },
    "indicore_lua": {   # a strategy of the platform that sends orders; without them it only signals
        "bot": [rx(r"^[ \t]*(local\s+)?function\s+(Prepare|Init)\s*\("), rx(r"\bstrategy\s*(:|\.parameters)"), rx(r"\bterminal\s*:\s*execute\s*\(")],
        "not": [],
        "kinds": [("signal", rx(r"\bstrategy\s*(:|\.parameters)")), ("indicator", rx(r"\bindicator\s*(:|\.parameters)"))],
    },
    "catalyst": {       # an algorithm of Catalyst (Enigma): zipline for coins
        "bot": [rx(r"^\s*(from|import)\s+catalyst\b"), rx(r"\bdef\s+initialize\s*\(")],
        "not": [rx(r"catalyst\.testing|unittest|\bTestCase\b")],
        "kinds": [("indicator", rx(r"^\s*(from|import)\s+catalyst\b"))],
    },
    "thinkscript": {    # a strategy of thinkorswim: it adds orders
        "bot": [rx(r"(?i)\bAddOrder\s*\("), rx(r"(?i)^\s*(def|input|plot|rec)\s+[\"\w]")],
        "not": [rx(r"(?i)<!DOCTYPE|<html"), rx(r"^\s*(import|from)\s+\w+|^\s*(export|const|let|describe|class)\b"), rx(r"^diff --git|^@@ ")],
        "kinds": [("study", rx(r"(?i)^\s*plot\s+\w"))],
    },
    "qstrader": {       # a strategy or an alpha model of the package, or a script that starts a backtest of one
        "bot": [rx(r"\bqstrader\b"), rx(r"\bcalculate_signals\b|\(\s*AlphaModel\s*\)|\b(BacktestTradingSession|TradingSession|Backtest)\s*\(")],
        "not": [rx(r"\bTestCase\b|^\s*import pytest"), rx(r"^\s*class\s+(AbstractStrategy|TradingSession|Backtest|BacktestTradingSession|AlphaModel|FixedSignalsAlphaModel)\b")],
        "kinds": [("part", rx(r"\bqstrader\b"))],
    },
    "pybroker": {       # a script that gives a strategy of the package its functions
        "bot": [rx(r"^\s*(from|import)\s+pybroker\b"), rx(r"\.(add_execution|enable_rotation)\s*\(")],
        "not": [rx(r"^\s*import pytest\b|\bunittest\b|^\s*def test_\w+\(.*\bassert\b|@pytest\b"), rx(r"^\s*class\s+(ExecContext|ExecResult|BaseContext|WalkforwardMixin|BacktestMixin)\b")],
        "kinds": [("part", rx(r"\bpybroker\b"))],
    },
    "joinquant": {      # a strategy of JoinQuant or of a platform that speaks its language: it is set up, is called and sends orders
        "bot": [rx(r"^\s*def\s+(initialize|handle_data|process_initialize)\s*\("), rx(r"\b(order(_\w+)?|buy_open|sell_open|sell_close|buy_close)\s*\(")],
        "not": [rx(r"^\s*def\s+(attribute_history|order_target_value|get_current_data|run_daily)\s*\("), rx(r"\bTestCase\b|^\s*import pytest"), rx(r"^\s*(from|import)\s+(zipline|quantopian|catalyst)\b"),
                rx(r"\bdef\s+handle_bar\s*\(|^\s*(from|import)\s+(rqalpha|gm\.api)\b")],
        "kinds": [("part", rx(r"\bjq(data|lib|factor)\b|\bXSH[GE]\b"))],
    },
    "ricequant": {      # a strategy of RiceQuant or rqalpha
        "bot": [rx(r"^\s*def\s+(init|handle_bar)\s*\(\s*context"), rx(r"\b(order(_\w+)?|buy_open|sell_open|sell_close|buy_close)\s*\(")],
        "not": [rx(r"^\s*def\s+(history_bars|order_shares|order_target_percent|run_func)\s*\("), rx(r"\bTestCase\b|^\s*import pytest|^\s*from\s+gm\.api\b|^\s*(from|import)\s+(zipline|quantopian)\b")],
        "kinds": [("part", rx(r"\brqalpha\b|\brqdatac?\b|\bbar_dict\b"))],
    },
    "supermind": {      # Tonghuashun's platform
        "bot": [rx(r"\b(mindgo_api|get_datetime|get_last_datetime|set_volume_limit|PriceSlippage|PerShare|get_iwencai|stock_account)\b"), rx(r"^\s*def\s+(init|handle_bar)\s*\("), rx(r"\border(_\w+)?\s*\(")],
        "not": [rx(r"\brqalpha\b|\bTestCase\b|^\s*import pytest")],
        "kinds": [("part", rx(r"\bmindgo_api\b"))],
    },
    "goldminer": {      # a strategy of MyQuant
        "bot": [rx(r"^\s*(from\s+gm\.api\s+import|import\s+gm\.api|from\s+gm\s+import)\b"), rx(r"^\s*def\s+init\s*\(\s*context"), rx(r"\border_(volume|value|percent|target_\w+|batch|close_all)\s*\(")],
        "not": [rx(r"\bTestCase\b|^\s*import pytest")],
        "kinds": [("part", rx(r"\bgm\.api\b|\bgmsdk\b"))],
    },
    "qmt": {            # a strategy inside QMT (ContextInfo); a program on its client xtquant is an exchange_py
        "bot": [rx(r"^\s*def\s+(handlebar|init|after_init)\s*\(\s*(ContextInfo|C|context|ctx)\b"), rx(r"\b(passorder|smart_algo_passorder|algo_passorder|order_(shares|lots|value|percent|target_value|target_percent)|run_time)\s*\("),
                rx(r"\bContextInfo\b|\bpassorder\b|\bget_trade_detail_data\b")],
        "not": [rx(r"^\s*def\s+(passorder|get_trade_detail_data)\s*\("), rx(r"\bTestCase\b|^\s*import pytest|^\s*from\s+(gm\.api|rqalpha)\b")],
        "kinds": [("client", rx(r"^\s*(from|import)\s+xtquant\b")), ("part", rx(r"\bContextInfo\b|\bpassorder\b|\bxtquant\b"))],
    },
    "investing_framework": {    # a strategy class of the investing algorithm framework, not the framework's own files and tests
        "bot": [rx(r"^\s*from\s+investing_algorithm_framework\b"), rx(r"^\s*class\s+\w+\s*\([^)]*\bTradingStrategy\b")],
        "not": [rx(r"^\s*(import|from)\s+(pytest|unittest)\b|\bTestCase\b|^\s*from\s+tests\b"), rx(r"^\s*class\s+(TradingStrategy|Algorithm|Context|BacktestService|StrategyOrchestratorService)\b"),
                rx(r"^\s*from\s+(\.\.|investing_algorithm_framework\.app\b)|^\s*from IPython\b")],
        "kinds": [("part", rx(r"\binvesting_algorithm_framework\b"))],
    },
    "octobot": {    # a technical or real-time evaluator of OctoBot, not its framework, web pages, trading modes and tests
        "bot": [rx(r"^\s*class\s+\w+\s*\(\s*(\w+\.)*(TA|RealTime)Evaluator\s*\)")],
        "not": [rx(r"^\s*(import|from)\s+(pytest|unittest)\b|\bTestCase\b"), rx(r"^\s*class\s+(AbstractEvaluator|TAEvaluator|GPTEvaluator|RequestEvaluator|DSLRealtimeEvaluator|Fake\w+)\b")],
        "kinds": [("part", rx(r"\boctobot(_\w+)?\b"))],
    },
    "quantstrat": {     # an R script that gives a strategy of quantstrat its rules
        "bot": [rx(r"\badd\.rule\s*\(|\badd\.rules\s*\("), rx(r"\badd\.(signal|indicator)\s*\(")],
        "not": [rx(r"^\\(name|docType)\{")],
        "kinds": [("part", rx(r"\badd\.(signal|indicator|rule)\s*\("))],
    },
    "ntsl": {           # a script of Profit (Nelogica) that sends orders; a program that only carries such a script in a string is none
        "bot": [rx(r"(?i)\b(BuyAtMarket|SellShortAtMarket|(Buy|SellShort)(Stop|Limit)|SendOrder)\b"), rx(r"(?i)\b(begin|inicio|in.cio)\b")],
        "not": [rx(r"^\s*(def \w+\(|from \w[\w.]* import |import \w|class \w+\s*[({:]|export (default|const|function)|using \w[\w.]*;|<!DOCTYPE|#include\b)")],
        "kinds": [("part", rx(r"(?i)\b(PaintBar|HasPosition|IsBought)\b"))],
    },
    "zorro": {          # lite-C: run() is written with "function", "void" or a type
        "bot": [rx(r"\b(function|void|int|var)\s+run\s*\(\s*(void)?\s*\)"), rx(r"\b(enter|reverse)(Long|Short)\s*\(")],
        "not": [],
        "kinds": [],
    },
}

CLASS_RX = rx(r"^\s*(?:public\s+|internal\s+|sealed\s+|partial\s+)*class\s+(\w+)")
PY_IMPORT_RX = rx(r"^\s*(?:from\s+([\w.]+)\s+import|import\s+([\w.]+))")
INCLUDE_RX = rx(r'^\s*#include\s*[<"]([^>"]+)[>"]')
PINE_IMPORT_RX = rx(r"^\s*import\s+([\w/.-]+)")
PY = {"freqtrade", "backtrader", "backtestingpy", "lean_py", "vectorbt", "nautilus", "jesse", "zipline", "hummingbot",
      "ctrader_py", "mt5_python", "exchange_py", "vnpy", "pyalgotrade", "lumibot", "tqsdk", "bt", "joinquant", "ricequant", "supermind", "goldminer", "qmt"}


def read_text(path):
    raw = open(path, "rb").read()
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16", errors="replace")
    if b"\x00" in raw[:4096]:
        return None   # binary (an EasyLanguage .els archive, an .ex4 renamed ...)
    text = raw.decode("utf-8", errors="replace")
    return text[1:] if text.startswith("﻿") else text


def classify(platform, text):
    """-> (kind, reason)"""
    if text is None:
        return "binary", "not text"
    rule = RULES[platform]
    blocked = next((p.pattern for p in rule["not"] if p.search(text)), None)
    if blocked:
        reason = "has " + blocked[:60]
    else:
        missing = [p.pattern for p in rule["bot"] if not p.search(text)]
        if not missing:
            return "bot", ""
        reason = "no " + missing[0][:60]
    for kind, p in rule["kinds"]:
        if p.search(text):
            return kind, reason
    return "other", reason


def deps(platform, text):
    if text is None:
        return ""
    if platform in PY:
        mods = {(a or b).split(".")[0] for a, b in PY_IMPORT_RX.findall(text)}
        return " ".join(sorted(mods))
    if platform in ("mql4", "mql5", "sierra", "zorro"):
        return " ".join(sorted(set(INCLUDE_RX.findall(text))))
    if platform == "pine":
        return " ".join(sorted(set(PINE_IMPORT_RX.findall(text))))
    return ""


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--corpus", required=True)
    ap.add_argument("--files", required=True, help="the downloader's files CSV (platform;repo;path;commit;sha256;...)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--platform", default="", help="comma list; default every folder of the corpus with a rule")
    a = ap.parse_args()
    origin, copies = {}, Counter()
    with open(a.files, encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f, delimiter=";"):
            key = (r["platform"], r["sha256"])
            copies[key] += 1
            origin.setdefault(key, (r["repo"], r["path"]))
    plats = [p for p in a.platform.split(",") if p] or sorted(p for p in os.listdir(a.corpus) if p in RULES)
    os.makedirs(a.out, exist_ok=True)
    rows, summary = [], defaultdict(Counter)
    for p in plats:
        folder = os.path.join(a.corpus, p)
        for name in sorted(os.listdir(folder)):
            path = os.path.join(folder, name)
            if not os.path.isfile(path) or name.endswith(".done"):
                continue
            sha, _, ext = name.partition(".")
            text = read_text(path)
            kind, reason = classify(p, text)
            classes = " ".join(CLASS_RX.findall(text)[:6]) if text else ""
            repo, rpath = origin.get((p, sha), ("", ""))
            rows.append({"platform": p, "sha256": sha, "ext": ext, "kind": kind, "reason": reason, "classes": classes,
                         "imports": deps(p, text), "first_repo": repo, "first_path": rpath, "copies": copies[(p, sha)]})
            summary[p][kind] += 1
    out = os.path.join(a.out, "inventory.csv")
    with open(out, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), delimiter=";")
        w.writeheader()
        w.writerows(rows)
    total = Counter()
    for p in plats:
        c = summary[p]
        total.update(c)
        rest = ", ".join(f"{k} {n}" for k, n in c.most_common() if k != "bot")
        print(f"{p:14} files {sum(c.values()):6}  bots {c['bot']:6}  {rest}")
    print(f"{'ALL':14} files {sum(total.values()):6}  bots {total['bot']:6} -> {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
