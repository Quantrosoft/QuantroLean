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
"""jesse.services.logger: in a backtest, log lines are kept in store.logs (info / errors) with the data-stream time."""
import jesse.helpers as jh


def _entry(msg) -> dict:
    from jesse.store import store
    return {'id': jh.generate_unique_id(), 'session_id': store.app.session_id, 'timestamp': jh.now_to_timestamp(),
            'message': str(msg)}


def reset() -> None:
    pass


def info(msg: str, send_notification=False, webhook=None) -> None:
    from jesse.store import store
    store.logs.info.append(_entry(msg))


def error(msg: str, send_notification=True) -> None:
    from jesse.store import store
    info(msg)
    store.logs.errors.append(_entry(msg))


def log_exchange_message(exchange, message) -> None:
    pass


def log_optimize_mode(message, session_id: str) -> None:
    pass


def log_monte_carlo(message, session_id: str) -> None:
    pass


def broadcast_error_without_logging(msg: str) -> None:
    pass
