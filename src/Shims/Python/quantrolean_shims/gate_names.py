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
"""gate_names.py: `gate_api`, the client Gate generates from its documentation, for programs that use its methods instead of its addresses.

Every method is one address (CALLS); venue_names.py answers it as it answers a program that asks the address itself. An answer is an object with the names of
the documentation as attributes (`position.entry_price`, `book.asks[0].p`), `to_dict()` gives it back as a dictionary; an order that is refused raises
GateApiException with Gate's label."""
from __future__ import annotations

import types

from . import exchange as ex
from . import venue_names

HOST = "https://api.gateio.ws/api/v4/"
FUTURES, SPOT = "futures/{settle}/", "spot/"
# method -> (verb, address, its arguments in their order; the last one, marked with *, is the body)
CALLS = {
    "list_futures_contracts": ("GET", FUTURES + "contracts", "settle"),
    "get_futures_contract": ("GET", FUTURES + "contracts/{contract}", "settle contract"),
    "list_futures_order_book": ("GET", FUTURES + "order_book", "settle contract"),
    "list_futures_trades": ("GET", FUTURES + "trades", "settle contract"),
    "list_futures_candlesticks": ("GET", FUTURES + "candlesticks", "settle contract"),
    "list_futures_tickers": ("GET", FUTURES + "tickers", "settle contract"),
    "list_futures_funding_rate_history": ("GET", FUTURES + "funding_rate", "settle contract"),
    "list_futures_accounts": ("GET", FUTURES + "accounts", "settle"),
    "list_positions": ("GET", FUTURES + "positions", "settle"),
    "get_position": ("GET", FUTURES + "positions/{contract}", "settle contract"),
    "update_position_margin": ("POST", FUTURES + "positions/{contract}/margin", "settle contract change"),
    "update_position_leverage": ("POST", FUTURES + "positions/{contract}/leverage", "settle contract leverage cross_leverage_limit"),
    "update_position_risk_limit": ("POST", FUTURES + "positions/{contract}/risk_limit", "settle contract risk_limit"),
    "update_position_cross_mode": ("POST", FUTURES + "positions/cross_mode", "settle *"),
    "set_dual_mode": ("POST", FUTURES + "dual_mode", "settle dual_mode"),
    "get_dual_mode_position": ("GET", FUTURES + "dual_comp/positions/{contract}", "settle contract"),
    "update_dual_mode_position_margin": ("POST", FUTURES + "dual_comp/positions/{contract}/margin", "settle contract change dual_side"),
    "update_dual_mode_position_leverage": ("POST", FUTURES + "dual_comp/positions/{contract}/leverage", "settle contract leverage"),
    "list_futures_orders": ("GET", FUTURES + "orders", "settle status"),
    "create_futures_order": ("POST", FUTURES + "orders", "settle *"),
    "cancel_futures_orders": ("DELETE", FUTURES + "orders", "settle contract"),
    "create_batch_futures_order": ("POST", FUTURES + "batch_orders", "settle *"),
    "get_futures_order": ("GET", FUTURES + "orders/{order_id}", "settle order_id"),
    "amend_futures_order": ("PUT", FUTURES + "orders/{order_id}", "settle order_id *"),
    "cancel_futures_order": ("DELETE", FUTURES + "orders/{order_id}", "settle order_id"),
    "get_my_trades": ("GET", FUTURES + "my_trades", "settle"),
    "list_position_close": ("GET", FUTURES + "position_close", "settle"),
    "list_price_triggered_orders": ("GET", FUTURES + "price_orders", "settle status"),
    "create_price_triggered_order": ("POST", FUTURES + "price_orders", "settle *"),
    "cancel_price_triggered_order_list": ("DELETE", FUTURES + "price_orders", "settle contract"),
    "get_price_triggered_order": ("GET", FUTURES + "price_orders/{order_id}", "settle order_id"),
    "cancel_price_triggered_order": ("DELETE", FUTURES + "price_orders/{order_id}", "settle order_id"),
    "get_system_time": ("GET", SPOT + "time", ""),
    "list_currencies": ("GET", SPOT + "currencies", ""),
    "list_currency_pairs": ("GET", SPOT + "currency_pairs", ""),
    "get_currency_pair": ("GET", SPOT + "currency_pairs/{currency_pair}", "currency_pair"),
    "list_tickers": ("GET", SPOT + "tickers", ""),
    "list_order_book": ("GET", SPOT + "order_book", "currency_pair"),
    "list_trades": ("GET", SPOT + "trades", "currency_pair"),
    "list_candlesticks": ("GET", SPOT + "candlesticks", "currency_pair"),
    "list_spot_accounts": ("GET", SPOT + "accounts", ""),
    "list_all_open_orders": ("GET", SPOT + "open_orders", ""),
    "list_orders": ("GET", SPOT + "orders", "currency_pair status"),
    "create_order": ("POST", SPOT + "orders", "*"),
    "create_batch_orders": ("POST", SPOT + "batch_orders", "*"),
    "cancel_orders": ("DELETE", SPOT + "orders", "currency_pair"),
    "get_order": ("GET", SPOT + "orders/{order_id}", "order_id currency_pair"),
    "amend_order": ("PATCH", SPOT + "orders/{order_id}", "order_id currency_pair *"),
    "cancel_order": ("DELETE", SPOT + "orders/{order_id}", "order_id currency_pair"),
    "list_my_trades": ("GET", SPOT + "my_trades", ""),
    "list_spot_price_triggered_orders": ("GET", SPOT + "price_orders", "status"),
    "create_spot_price_triggered_order": ("POST", SPOT + "price_orders", "*"),
    "cancel_spot_price_triggered_order_list": ("DELETE", SPOT + "price_orders", ""),
    "get_spot_price_triggered_order": ("GET", SPOT + "price_orders/{order_id}", "order_id"),
    "cancel_spot_price_triggered_order": ("DELETE", SPOT + "price_orders/{order_id}", "order_id"),
}
MODELS = ("Order", "FuturesOrder", "FuturesInitialOrder", "FuturesPriceTrigger", "FuturesPriceTriggeredOrder", "FuturesOrderAmendment", "SpotPriceTriggeredOrder", "SpotPricePutOrder", "SpotPriceTrigger", "Transfer", "Ticker", "OrderPatch",
          "CountdownCancelAllFuturesTask", "CountdownCancelAllSpotTask", "Position", "Contract", "FuturesTicker", "FuturesCandlestick", "FuturesAccount", "SpotAccount", "FuturesOrderBook", "OrderBook", "CancelBatchOrder", "BatchOrder", "Trade", "CurrencyPair",
          "FuturesTrade", "MyFuturesTrade", "SubAccountTransfer")
APIS = ("FuturesApi", "SpotApi", "WalletApi", "AccountApi", "MarginApi", "DeliveryApi", "UnifiedApi", "EarnApi", "SubAccountApi", "OptionsApi")


# [MEANT] names FuturesApi has not, though programs that were never tried call them: what they mean is plain, and it is their rule that is asked for here
MEANT = {"get_futures_account": "list_futures_accounts", "get_futures_accounts": "list_futures_accounts", "list_futures_positions": "list_positions", "create_order": "create_futures_order", "cancel_order": "cancel_futures_order",
         "cancel_orders": "cancel_futures_orders", "list_orders": "list_futures_orders", "get_order": "get_futures_order", "list_tickers": "list_futures_tickers", "list_candlesticks": "list_futures_candlesticks",
         "list_order_book": "list_futures_order_book", "get_futures_position": "get_position"}


class OpenApiException(Exception):
    pass


class ApiException(OpenApiException):
    def __init__(self, status=None, reason=None, http_resp=None):
        super().__init__(f"({status})" + chr(10) + f"Reason: {reason}")
        self.status, self.reason, self.body, self.headers = status, reason, reason, {}


class GateApiException(ApiException):
    def __init__(self, label="", message="", detail=None, status=400, **k):
        super().__init__(status, message)
        self.label, self.message, self.detail = label, message, detail

    def __str__(self):
        return f"label: {self.label}, message: {self.message}"


class Thing:
    """a model of the client: what it is made with, and None for the rest"""

    def __init__(self, *a, **k):
        k.pop("local_vars_configuration", None)
        self.__dict__.update(k)

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return None

    def to_dict(self) -> dict:
        return {k: plain(v) for k, v in self.__dict__.items()}

    def to_str(self) -> str:
        return str(self.to_dict())

    __repr__ = __str__ = to_str

    def __eq__(self, other):
        return isinstance(other, Thing) and self.to_dict() == other.to_dict()

    __hash__ = object.__hash__


class Answer(Thing):
    """what the venue says: a name that is not in it is an AttributeError, as `hasattr(account, "locked")` expects"""

    def __getattr__(self, name):
        raise AttributeError(f"object has no attribute {name!r}")


def plain(value):
    if isinstance(value, Thing):
        return value.to_dict()
    return [plain(v) for v in value] if isinstance(value, (list, tuple)) else value


def shaped(value):
    if isinstance(value, dict):
        return Answer(**{str(k): shaped(v) for k, v in value.items()})
    return [shaped(v) for v in value] if isinstance(value, list) else value


class Configuration:
    def __init__(self, host="https://api.gateio.ws/api/v4", key=None, secret=None, *a, **k):
        self.host, self.key, self.secret, self.timeout, self.debug, self.verify_ssl = host, key, secret, None, False, True


class ApiClient:
    def __init__(self, configuration=None, *a, **k):
        self.configuration, self.default_headers = configuration or Configuration(), {}

    def set_default_header(self, name, value):
        self.default_headers[name] = value

    def close(self):
        return None

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return None


class Later:
    """async_req=True: the answer behind get()"""

    def __init__(self, value):
        self.value = value

    def get(self, timeout=None):
        return self.value


class Api:
    ask = staticmethod(lambda question=None: 0.0)

    def __init__(self, api_client=None):
        self.api_client = api_client or ApiClient()

    def __getattr__(self, name):
        name, whole = (name[:-15], True) if name.endswith("_with_http_info") else (name, False)
        if isinstance(self, Futures):
            name = MEANT.get(name, name)
        if name not in CALLS:
            raise AttributeError(f"{type(self).__name__!r} object has no attribute {name!r}")
        verb, address, order = CALLS[name]
        order = order.split()

        def call(*a, **k):
            later = k.pop("async_req", False)
            k = {key: v for key, v in k.items() if v is not None and key not in ("_request_timeout", "_preload_content", "x_gate_exptime")}
            if len(a) > len(order):
                raise TypeError(f"{name}() takes {len(order)} positional arguments but {len(a)} were given")
            body = None
            if a and isinstance(a[0], Thing) and order[0] != "*":       # [MEANT] create_order(order, settle="usdt")
                body, a = a[0], a[1:]
            elif "settle" in k and a and order[0] == "settle":              # cancel_order(order.id, settle="usdt", contract=...)
                a = (k["settle"], *a)
            for key, v in zip(order, a):
                if key == "*":
                    body = v
                else:
                    k[key] = v
            if "*" in order and body is None:       # by its own name: futures_order=, order=, futures_price_triggered_order=
                body = next((k.pop(key) for key in list(k) if isinstance(k[key], (Thing, dict, list))), None)
                if body is None:
                    raise TypeError(f"Missing the required parameter when calling `{name}`")
            missing = [key for key in order if "{" + key + "}" in address and key not in k]
            if missing:
                raise ValueError(f"Missing the required parameter `{missing[0]}` when calling `{name}`")
            if "_from" in k:
                k["from"] = k.pop("_from")
            path = address.format(**{key: k.pop(key) for key in ("settle", "contract", "order_id", "currency_pair") if "{" + key + "}" in address})
            data = plain(body)
            if isinstance(data, dict):
                data = {key: v for key, v in data.items() if v is not None}
            status, answer = venue_names.rest(verb, HOST + path, k, data)
            if status >= 400:
                raise GateApiException(answer.get("label", ""), answer.get("message", ""), None, status) if isinstance(answer, dict) else ApiException(status, str(answer))
            answer = shaped(answer)
            if whole:
                answer = (answer, status, {})
            return Later(answer) if later else answer

        return call

    # ---- what has no address among the venue's
    def countdown_cancel_all_futures(self, settle, countdown_cancel_all_futures_task=None, **k):
        return Thing(trigger_time=0)

    countdown_cancel_all_spot = countdown_cancel_all_futures

    def update_leverage(self, settle="usdt", leverage=None, contract=None, **k):
        return self.update_position_leverage(settle, contract, leverage)

    def get_total_balance(self, **k):
        total = self.list_futures_accounts("usdt").total
        return Thing(total=Thing(currency="USDT", amount=total), details={"futures": Thing(currency="USDT", amount=total)})

    def transfer(self, transfer=None, **k):
        return Thing(tx_id=1, currency="USDT")

    def list_unified_accounts(self, **k):
        a = self.list_futures_accounts("usdt")
        return Thing(user_id=1, total=a.total, unified_account_total=a.total, unified_account_total_equity=a.total, balances={"USDT": Thing(available=a.available, equity=a.total, freeze="0", borrowed="0")})

    def get_account_detail(self, **k):
        return Thing(user_id=1, tier=1, ip_whitelist=[], currency_pairs=[], key=Thing(mode=1))

    def get_trade_fee(self, **k):
        return Thing(user_id=1, taker_fee="0", maker_fee="0", futures_taker_fee="0", futures_maker_fee="0", gt_discount=False)

    get_fee = get_trade_fee


class Futures(Api):
    pass


def modules(account: ex.Account, ask) -> dict:
    Api.ask = staticmethod(ask)
    m, errors, models, api, rest, conf = (types.ModuleType(n) for n in ("gate_api", "gate_api.exceptions", "gate_api.models", "gate_api.api", "gate_api.rest", "gate_api.configuration"))
    given = {n: type(n, (Thing,), {}) for n in MODELS}
    apis = {n: type(n, (Futures if n in ("FuturesApi", "DeliveryApi") else Api,), {}) for n in APIS}
    said = {"OpenApiException": OpenApiException, "ApiException": ApiException, "GateApiException": GateApiException, "ApiTypeError": TypeError, "ApiValueError": ValueError}
    m.__dict__.update(given | apis | said | {"Configuration": Configuration, "ApiClient": ApiClient, "exceptions": errors, "models": models, "api": api, "rest": rest, "configuration": conf, "__version__": "4.98.0"})
    errors.__dict__.update(said)
    models.__dict__.update(given)
    api.__dict__.update(apis)
    rest.ApiException = ApiException
    conf.Configuration = Configuration
    m.__path__, models.__path__, api.__path__ = [], [], []
    out = {x.__name__: x for x in (m, errors, models, api, rest, conf)}
    for folder, classes in ((models, given), (api, apis)):
        for n, c in classes.items():
            word = "".join("_" + x.lower() if x.isupper() else x for x in n).lstrip("_")
            one = out[f"{folder.__name__}.{word}"] = types.ModuleType(f"{folder.__name__}.{word}")
            setattr(one, n, c)
            setattr(folder, word, one)
    return out
