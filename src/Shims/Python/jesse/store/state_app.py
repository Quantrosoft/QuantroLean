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
"""Application clock and session totals (store.app)."""
from datetime import datetime, timezone


class AppState:
    def __init__(self):
        self.time = int(datetime.now(timezone.utc).timestamp()) * 1000
        self.starting_time = None
        self.ending_time = None
        self.daily_balance = []
        self.daily_balance_timestamps = []
        self.total_open_trades = 0
        self.total_open_pl = 0
        self.total_liquidations = 0
        self.session_id = ''
        self.session_info = {}
        self.exchange_api_key = None
        self.notifications_api_key = None
        self.shared_exchange_account_name = None

    def set_session_id(self, session_id) -> None:
        self.session_id = session_id

    def exchange_label(self, exchange: str) -> str:
        if self.shared_exchange_account_name is None:
            return exchange
        return f'{exchange} | {self.shared_exchange_account_name}'
