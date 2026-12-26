# MIT License
#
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
"""Lua strategies of the Indicore platform (run_indicore.py, js/lua.js, js/indicore*.js) on made bid and ask minutes: the language, bars,
indicators and orders against an independent reckoning in numpy, the account, the values a user gives, errors, the walls. Needs Node.js;
without it the test says so and passes."""
import json
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_fmz as J  # noqa: E402
import test_jforex as X  # noqa: E402

import talib  # noqa: E402

FAILS, check = J.FAILS, J.check
START, END = X.START, X.END
PIP = 0.0001

HEAD = """
function Init()
    strategy:name("%s"); strategy:type(core.Both)
    strategy.parameters:addGroup("Trade")
    strategy.parameters:addString("TF", "Time frame", "", "H1"); strategy.parameters:setFlag("TF", core.FLAG_PERIODS)
    strategy.parameters:addBoolean("AllowTrade", "Allow", "", false); strategy.parameters:setFlag("AllowTrade", core.FLAG_ALLOW_TRADE)
    strategy.parameters:addString("Account", "Account", "", ""); strategy.parameters:setFlag("Account", core.FLAG_ACCOUNT)
    strategy.parameters:addInteger("Amount", "Lots", "", %s)
end
function said(...) terminal:alertMessage(instance.bid:instrument(), instance.bid[NOW], table.concat({...}, " "), instance.bid:date(NOW)) end
function order(kind, side, more)
    local v = core.valuemap()
    v.Command = "CreateOrder"; v.OrderType = kind; v.BuySell = side
    v.OfferID = core.host:findTable("offers"):find("Instrument", instance.bid:instrument()).OfferID
    v.AcctID = instance.parameters.Account
    v.Quantity = instance.parameters.Amount * core.host:execute("getTradingProperty", "baseUnitSize", instance.bid:instrument(), v.AcctID)
    for k, x in pairs(more or {}) do v[k] = x end
    return v
end
"""

LANGUAGE = HEAD % ("The language", 1) + r"""
local t = {}
local function add(...) for i, x in ipairs({...}) do t[#t + 1] = tostr(x) end end
function tostr(x) return tostring(x) end
function Prepare(nameOnly)
    instance:name(profile:id())
    local a, b = string.find("key = value", "(%w+)%s*=%s*(%w+)")
    add(a, b, ("%05.2f|%s|%d"):format(3.14159, "x", 7), 7 % -3, -7 % 3, 2 ^ 10, 10 / 4, #"abc", "10" + 5)
    local s = string.gsub("hello world", "o", {o = "0"})
    add(s, select("#", nil, nil), select(2, "a", "b"), (function(...) return ... end)(1, 2))
    local ok, m = pcall(function() local q = nil; return q.x end)
    add(ok, m:match("index") ~= nil, pcall(error, {}))
    local m = setmetatable({}, {__index = function(_, k) return k .. "!" end, __call = function(self, x) return x * 2 end})
    add(m.a, m(4))
    local n = 0; for i = 10, 1, -3 do n = n + i end
    for k in string.gmatch("a,b,c", "%a") do n = n + 1 end
    repeat local z = n; n = n + 1 until z > 26
    add(n, type(nil), 1e15, 0.1, 100, 1 / 0 > 5, nil == false)
    table.sort(t, function(x, y) return false end)
    said(table.concat(t, " "))
    said(core.formatDate(core.host:execute("getServerTime")), core.dateToTable(core.datetime(2025, 3, 4, 5, 6, 7)).hour, core.crossesOver({1}, 2) == nil)
end
function Update() end
""".replace(', core.crossesOver({1}, 2) == nil', '')

CROSS = HEAD % ("Crossings", 2) + r"""
local fast, slow, bars
function Prepare(nameOnly)
    instance:name(profile:id() .. "(" .. instance.bid:name() .. ")")
    if nameOnly then return end
    ExtSetupSignal(profile:id() .. ":", false)
    bars = ExtSubscribe(1, nil, instance.parameters.TF, true, "bar")
    fast = core.indicators:create("MVA", bars.close, 5)
    slow = core.indicators:create("DOUBLE", bars.close, 10)
end
function ExtUpdate(id, source, period)
    fast:update(core.UpdateLast); slow:update(core.UpdateLast)
    if period < slow.DATA:first() + 1 or not instance.parameters.AllowTrade then return end
    local side = core.crossesOver(fast.DATA, slow.DATA, period) and "B" or core.crossesUnder(fast.DATA, slow.DATA, period) and "S" or nil
    if side == nil then return end
    if core.host:findTable("trades"):enumerator():next() ~= nil then
        assert(terminal:execute(100, order("CM", side, {NetQtyFlag = "Y"})))
    end
    local ok, msg = terminal:execute(200, order("OM", side))
    if not ok then said(msg) end
end
dofile(core.app_path() .. "\\strategies\\standard\\include\\helper.lua");
"""

DOUBLE = """
function Init()
    indicator:name("Twice an average"); indicator:requiredSource(core.Tick); indicator:type(core.Indicator)
    indicator.parameters:addInteger("N", "Number", "", 5, 1, 1000)
    indicator.parameters:addColor("clr", "Color", "", core.rgb(255, 0, 0))
end
local A, out, n
function Prepare(nameOnly)
    n = instance.parameters.N
    instance:name(profile:id() .. n)
    if nameOnly then return end
    A = instance:addInternalStream(instance.source:first() + n - 1, 0)
    out = instance:addStream("D", core.Line, "D", "D", instance.parameters.clr, A:first() + n - 1)
end
function Update(period, mode)
    if period >= A:first() then A[period] = mathex.avg(instance.source, period - n + 1, period) %s end
    if period >= out:first() then out[period] = mathex.avg(A, core.rangeTo(period, n)) end
end
"""

NEST = """      -- an indicator that works on a stream of its own through another one, and reads what it has not written yet as 0
function Init()
    indicator:name("Nested"); indicator:requiredSource(core.Tick); indicator:type(core.Indicator)
    indicator.parameters:addInteger("N", "Number", "", 5); indicator.parameters:addColor("clr", "Color", "", 0)
end
local A, E, F, out, seen, text, line
function Prepare(nameOnly)
    instance:name(profile:id())
    if nameOnly then return end
    E = core.indicators:create("EMA", instance.source, instance.parameters.N)
    A = instance:addInternalStream(0, 0)
    F = core.indicators:create("EMA", A, instance.parameters.N)
    out = instance:addStream("NEST", core.Line, "NEST", "NEST", core.colors().Lime, 0)
    seen = instance:addStream("COUNT", core.Line, "COUNT", "COUNT", 0, 0)
    line = instance:addInternalStream(0, 0)
    text = instance:createTextOutput("Up", "UP", "Wingdings", 10, core.H_Center, core.V_Top, 77, 0)
end
function Update(period, mode)
    E:update(mode)
    A[period] = 2 * instance.source[period]
    F:update(mode)
    out[period] = F.DATA[NOW] * 0 + F.DATA[period]
    if period % 2 == 0 then
        local z, c = period - period % 4 - 4, instance.source
        local drawn = z < 24 or line[z] == c[z] and line[z + 3] == c[z + 3] and math.abs(3 * line[z + 1] - 2 * c[z] - c[z + 3]) < 1e-9 and not line:hasData(z - 12) and line:hasData(z - 8)
        out:setColor(period, core.rgb(255, 0, 0)); text:set(period, c[period], drawn and 'up' or 'no line', 'tip')
    end
    if period > 12 and period % 4 == 3 then      -- a line over four bars, the one of twelve bars ago wiped out
        core.drawLine(line, core.range(period - 3, period), instance.source[period - 3], period - 3, instance.source[period], period)
        core.eraseStream(line, core.rangeTo(period - 12, 4))
    end
    if period > 0 then seen[period] = seen[period - 1] + (seen:hasData(period - 1) and 1 or 0) end
    if mode ~= core.UpdateAll and mode ~= core.UpdateLast then error("mode") end
end
"""

TWICE = """
function Init()
    indicator:name("One of two of the same name"); indicator:requiredSource(core.Tick); indicator:type(core.Indicator)
    indicator.parameters:addInteger("Period", "Number", "", 5); %s
end
local out
function Prepare(nameOnly) out = instance:addStream("%s", core.Line, "o", "o", 0, 0) end
function Update(period, mode) out[period] = %s end
"""

VIEW = """      -- bars of its own: a new one whenever the bid is ten pips from the open of the last
function Init() indicator:name("Bricks"); indicator:type(core.View); indicator.parameters:addString("instrument", "I", "", "EUR/USD"); indicator.parameters:addInteger("Step", "S", "", 5) end
local open, close, offer, weights
function Prepare(nameOnly)
    if nameOnly then return end
    assert(instance.source == nil)
    offer = core.host:findTable("offers"):find("Instrument", instance.parameters.instrument)
    instance:initView(instance.parameters.instrument, offer.Digits, offer.PointSize, true, true)
    open = instance:addStream("open", core.Line, "open", "open", 0, 0, 0); close = instance:addStream("close", core.Line, "close", "close", 0, 0, 0)
    instance:createCandleGroup("candle", "candle", open, close, open, close, close, "m1")
    core.host:execute("subscribeTradeEvents", 2000, "offers")
    weights = core.makeArray(3); assert(weights[0] == 0 and weights[2] == 0)
end
function Update(period, mode) end
function AsyncOperationFinished(cookie, success, id)
    if cookie ~= 2000 or id ~= offer.OfferID then return end
    local bid, last = core.host:findTable("offers"):find("OfferID", id).Bid, open:size() - 1
    if last < 0 or math.abs(bid - open[last]) >= instance.parameters.Step * open:pipSize() then
        instance:addViewBar(core.now()); last = last + 1; open[last] = bid
    end
    close[last] = bid
end
"""

BRICKS = HEAD % ("Bricks", 1) + """
local view, mean
function Prepare(nameOnly) view = core.indicators:create("BRICKS", nil, instance.bid:instrument(), 10); mean = core.indicators:create("MVA", view.close, 5) end
function Update() mean:update(core.UpdateLast) end
function ReleaseInstance() said(view.close:size(), string.format("%.5f %.5f %.7f", view.open[NOW], view.close[NOW], mean.DATA[NOW])) end
"""

WHOLE = HEAD % ("Whole numbers", 1) + r"""      -- indexes with a fraction, labels that are not there, an indicator with bars of its own that is given a source
local bars, view, F, near
function Prepare(nameOnly)
    near = core.indicators:create("SLOW", instance.bid)
    near = near ~= nil and near.DATA ~= nil and core.indicators:findIndicator("BR ICK_S") ~= nil and core.indicators:findIndicator("BRICKSX") == nil
    bars = core.host:execute("getHistory", 1, instance.bid:instrument(), "H1", 0, 0, true)
    view = core.indicators:create("BRICKS", bars, instance.bid:instrument(), 10)
    F = core.indicators:create("FRACTAL", bars)
end
function Update() F:update(core.UpdateLast) end
function ReleaseInstance()
    local up, dn, h, l, c, n = F:getTextOutput(0), F:getTextOutput(1), bars.high, bars.low, bars.close, bars:size() - 3
    local ups, wrong, back = 0, 0, 0
    for i = 2, n do
        local a = h[i] > h[i - 2] and h[i] > h[i - 1] and h[i] > h[i + 1] and h[i] > h[i + 2]
        local b = l[i] < l[i - 2] and l[i] < l[i - 1] and l[i] < l[i + 1] and l[i] < l[i + 2]
        if a then ups = ups + 1 end
        if up:hasData(i) ~= a or dn:hasData(i) ~= b or a and up:get(i) ~= h[i] then wrong = wrong + 1 end
        if bars:date(i) <= bars:date(i - 1) then back = back + 1 end
    end
    said(ups > 3, wrong, back, c[NOW] == instance.bid[NOW], view.close:size() > 1, near)
    local top, at = core.max(h, core.range(n - 4.6, n - 0.4))
    local level, label, tip, color = up:get(0)
    local s, e = core.getcandle("H1", 0, 0)
    said(mathex.avg(c, n - 4.6, n - 0.4) == mathex.avg(c, n - 5, n - 1), top == mathex.max(h, n - 5, n - 1), at == math.floor(at), c[n - 0.5] == c[n - 1], c:hasData(n - 0.5), level, #label, #tip, color, e - s <= 1 / 24)
end
function said(...) local x = {}; for i = 1, select("#", ...) do x[i] = tostring((select(i, ...))) end; terminal:alertMessage("", 0, table.concat(x, " "), 0) end
"""

VALUES = HEAD % ("Values", 1) + r"""
local list, bars, day, other, ticks, live = {}
local function make(name, source, ...) local i = core.indicators:create(name, source, ...); list[#list + 1] = {i, name}; return i end
function Prepare(nameOnly)
    if nameOnly then return end
    bars = core.host:execute("getHistory", 1000, instance.bid:instrument(), "H1", 0, 0, true)
    day = core.host:execute("getSyncHistory", instance.bid:instrument(), "D1", true, 0, 1, 2)
    other = core.host:execute("getHistory1", 1001, "USD/JPY", "m15", 100, 0, false)
    make("EMA", bars.close, 7); make("LWMA", bars.close, 9); make("REGRESSION", bars.close, 9); make("TMA", bars.close, 7); make("KAMA", bars.close, 10); make("RSI", bars.close, 14); make("ROC", bars.close, 12)
    make("MACD", bars.close, 12, 26, 9); make("BB", bars.close, 20, 2); make("ATR", bars, 14); make("CCI", bars, 14); make("RLW", bars, 14); make("STOCHASTIC", bars, 5, 3, 3); make("ADX", bars, 14); make("DMI", bars, 14)
    make("AROON", bars, 25); make("SAR", bars, 0.02, 0.2); make("ICH", bars, 9, 26, 52); make("PIVOT", bars, "D1", "Pivot", "HIST"); make("SFK", bars, 5, 3); make("TSI", bars.close, 25, 13)
    make("NEST", bars.close, math.sqrt(60)); make("TWICE", bars.close, 5, "yes"); make("OTHER", bars.close, 5)
    if list[#list][1].SLOW == nil then error("the other OTHER") end
    core.host:execute("setTimer", 7, 3600)
end
function AsyncOperationFinished(cookie, success, message) if cookie == 7 then live = (live or 0) + 1 end end
function Update() end
function ReleaseInstance()
    local p, text = bars:size() - 2, {}
    for _, x in ipairs(list) do
        x[1]:update(core.UpdateLast)
        for k = 0, x[1]:getStreamCount() - 1 do
            local s, sum = x[1]:getStream(k), 0
            for q = p - 99, p do sum = sum + (s:hasData(q) and s[q] or 0) end
            text[#text + 1] = string.format("%.7f", sum / 100)
        end
    end
    local a, b, c, d = mathex.minmax(bars, p - 9, p)
    local nest, words = list[#list - 2][1].NEST, list[#list - 2][1]:getTextOutput(0)
    local even = p - p % 2
    local level, label, tip, color = words:get(even)
    local spoken = level == bars.close[even] and label == 'up' and tip == 'tip' and color == 77 and words:hasData(even) and not words:hasData(even - 1) and words:get(even - 1) == 0 and 1 or 0
    local found = core.findDate(instance.bid, instance.bid:date(NOW), false) - instance.bid:size()
    for _, x in ipairs({a, b, c - p, d - p, mathex.stdev(bars.close, p - 9, p), day.close[day:size() - 2], other:size(), other.close[other:size() - 1], live, bars.median[p], bars.close[NOW - 1], mathex.max(bars.high, NOW - 5, NOW), nest:colorI(NOW) + nest:colorI(NOW - 1) == core.colors().Red + core.rgb(0, 255, 0) and 1 or 0, spoken, found, core.host:findTable("offers"):find("Instrument", "USD/JPY").Ask}) do text[#text + 1] = string.format("%.7f", x) end
    for i = 1, #text, 8 do error_list = (error_list or "") .. table.concat(text, " ", i, math.min(#text, i + 7)) .. " " end
    instance.parameters.Account = error_list
    local db = {}
    for i = 1, 5 do said(string.sub(error_list, (i - 1) * 120 + 1, i * 120)) end
    error("REST" .. string.sub(error_list, 601), 0)
end
"""

REST = HEAD % ("Resting orders", 3) + r"""
local step, req, ids = 0
function Prepare(nameOnly) end
function Update()
    if step == 0 then
        step = 1
        local ask = instance.ask[NOW]
        local ok, r = terminal:execute(1, order("LE", "B", {Rate = ask - 0.0020, RateStop = ask - 0.0050, RateLimit = ask + 0.0010, CustomID = "mine"}))
        req = r
        said(tostring(ok), tostring(core.host:findTable("orders"):find("RequestID", r) == nil))
        ok, r = terminal:execute(2, order("LE", "B", {Rate = ask + 0.0020}))
        said(tostring(ok))
        ok, r = terminal:execute(3, {})
        said(tostring(ok), r)
    end
end
function AsyncOperationFinished(cookie, ok, message)
    if cookie == 2 then said(tostring(ok), message) end
    if cookie == 1 then local o = core.host:findTable("orders"):find("RequestID", req); said(o.Type, o.BS, o.QTXT, string.format("%.5f %.5f", o.Rate - o.Stop, o.Limit - o.Rate), o.Lot, o.IsEntryOrder and "entry" or "") end
end
"""

TRAIL = HEAD % ("A stop that follows", 1) + r"""
local step = 0
function Prepare(nameOnly) core.host:execute("subscribeTradeEvents", 9, "trades") end
function Update()
    if step == 0 then step = 1; terminal:execute(1, order("OM", "B", {PegTypeStop = "O", PegPriceOffsetPipsStop = -30, TrailStepStop = 1})) end
    if step == 2 then step = 3; terminal:execute(1, order("OM", "S", {PegTypeStop = "M", PegPriceOffsetPipsStop = 30, TrailStepStop = 10})) end
end
function AsyncOperationFinished(cookie, ok, trade, orderId)
    if cookie == 9 and core.host:findTable("trades"):find("TradeID", trade) == nil then step = step + 1 end
end
"""

PAIR = HEAD % ("One cancels the other", 1) + r"""
local step, first, moved = 0
function Prepare(nameOnly) core.host:execute("setTimer", 5, 60) end
function Update()
    if step == 0 then
        step, first = 1, instance.bid:date(NOW)
        local oco = core.valuemap(); oco.Command = "CreateOCO"
        oco:append(order("SE", "B", {Rate = instance.ask[NOW] + 0.0030})); oco:append(order("SE", "S", {Rate = instance.bid[NOW] - 0.0030}))
        assert(terminal:execute(1, oco))
    end
end
function AsyncOperationFinished(cookie, ok, message)
    if cookie ~= 5 then return end
    local t = core.host:findTable("trades"):enumerator():next()
    if t == nil then return end
    if t.StopOrderID == "" then
        moved = instance.bid:date(NOW)
        local v = order("S", t.BS == "B" and "S" or "B", {TradeID = t.TradeID, Rate = t.Open + (t.BS == "B" and -0.0100 or 0.0100)})
        said(core.host:findTable("orders"):size(), t.BS)
        terminal:execute(2, v)
    elseif step == 1 and instance.bid:date(NOW) >= moved + 1 / 24 then
        step = 2
        local v = core.valuemap()
        v.Command = "EditOrder"; v.OrderID = t.StopOrderID; v.OfferID = t.OfferID; v.AcctID = t.AccountID; v.Rate = t.Open + (t.BS == "B" and -0.0040 or 0.0040)
        terminal:execute(3, v)
    elseif instance.bid:date(NOW) >= moved + 10 then
        terminal:execute(4, order("CM", t.BS == "B" and "S" or "B", {TradeID = t.TradeID, Quantity = t.Lot}))
    end
end
"""

RICH = HEAD % ("Too much for the account", 5000) + r"""
local sent
function Prepare(nameOnly) end
function Update() if not sent then sent = true; terminal:execute(1, order("OM", "S")) end end
"""

ERRORS = HEAD % ("Errors", 1) + r"""
local n = 0
function Prepare(nameOnly) end
function Update()
    n = n + 1
    if n == 3 then terminal:execute(1, order("OM", "B")) end
    if n % 1000 == 0 then local x = nil; x.field = 1 end
end
"""

WALLS = HEAD % ("Walls", 1) + r"""
function Prepare(nameOnly)
    local f, why = io.open("C:\\Windows\\win.ini", "r")
    local out = {tostring(f), tostring(os.getenv("PATH")), tostring(pcall(require, "socket"))}
    for _, x in ipairs({core, core.host, win32, instance, terminal, math, string, instance.bid, core.valuemap(), resources}) do out[#out + 1] = tostring(x.constructor) .. tostring(x.__proto__) end
    out[#out + 1] = tostring(("x").constructor)
    out[#out + 1] = tostring(process) .. tostring(globalThis) .. tostring(_G.require ~= nil)
    require("http_lua"); local q = http_lua.createRequest(); q:start("http://localhost/"); out[#out + 1] = tostring(q:loading())
    require("storagedb"); local db = storagedb.get_db("a"); db:put("k", 5); out[#out + 1] = db:get("k", "0") .. db:get("none", "7")
    said(table.concat(out, " "))
end
function Update() end
"""

CHOICE = """      -- the user decides what a signal does, and the author has decided for nothing
function Init()
    strategy:name("Choice"); strategy.parameters:addString("Account", "Account", "", ""); strategy.parameters:setFlag("Account", core.FLAG_ACCOUNT)
    local names = {"Overbought Level CrossOver Action", "Overbought Level CrossUnder Action", "Central Line Cross Over", "Central Cross  Under", "Squeeze"}
    for i, name in ipairs(names) do
        strategy.parameters:addString("Action" .. i, name, "", "NO")
        for _, v in ipairs({"NO", "SELL", "BUY", "CLOSE"}) do strategy.parameters:addStringAlternative("Action" .. i, v, "", v) end
    end
end
local step = 0
function Prepare(nameOnly) instance:name("Choice") end
function Update()
    step = step + 1
    local what = instance.parameters:getString("Action" .. step)
    if step > 5 or what == "NO" then return end
    local m = core.valuemap()
    m.OrderType, m.OfferID, m.AcctID, m.BuySell = "OM", core.host:findTable("offers"):find("Instrument", instance.bid:instrument()).OfferID, instance.parameters.Account, string.sub(what, 1, 1)
    m.Quantity = 1000 * step
    terminal:execute(1, m)
end
"""

PLAIN = HEAD % ("An indicator that is missing", 1) + """
function Prepare(nameOnly) core.indicators:create("NOBODY_WROTE_IT", instance.bid) end
function Update() end
"""


def quotes_of(x):
    """the four prices of each minute, the bid's nearer extreme first: (bid, ask), one row a minute"""
    up = x[:, 1] - x[:, 0] <= x[:, 0] - x[:, 2]
    order = np.where(up[:, None], [[0, 1, 2, 3]], [[0, 2, 1, 3]])
    return np.take_along_axis(x[:, :4], order, 1), np.take_along_axis(x[:, 4:], order, 1)


def trailing(bid, ask, at, side, pips, step):
    """entry at quote `at` of the flattened quotes, a stop `pips` behind that follows: (quote of the exit, price)"""
    out = bid if side > 0 else ask
    entry = (ask if side > 0 else bid)[at]
    stop, base = (entry if side > 0 else out[at]) - side * pips * PIP, out[at]
    for i in range(at + 1, len(out)):
        p = out[i]
        if side * (p - stop) <= 0:
            return i, (p if i % 4 == 0 or side * (out[i - 1] - stop) <= 0 else stop)
        gone = side * (p - base)
        if gone > 0 and gone >= step * PIP:
            by = np.floor(gone / (step * PIP) + 1e-9) * step * PIP if step else gone
            base += side * by
            stop += side * by
    return len(out) - 1, out[-1]


def one(r, i=0):
    rows = r.get("results") or [{}]
    return rows[i] if i < len(rows) else {}


def near(a, b, eps=1e-7):
    return abs(a - b) <= eps


def run(folder, name, text, *args):
    file = folder / f"{name}.lua"
    file.write_text(text, encoding="utf-8")
    p = subprocess.run([sys.executable, "-B", str(J.ROOT / "quantrolean_shims" / "run_indicore.py"), "--file", str(file), "--run-dir", str(folder / name), "--quotes", str(folder / "quotes"), "--indicators", str(folder / "shelf"),
                        "--start", f"{START:%Y-%m-%d}", "--end", f"{END:%Y-%m-%d}", "--trades", *args], capture_output=True, text=True, stdin=subprocess.DEVNULL, check=False)
    f = folder / name / "result.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {"status": p.stderr[-1500:]}


def main():
    if shutil.which("node") is None:
        print("Node.js is not installed: nothing tested")
        return
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        t, x, v = X.lay(folder / "quotes", "EURUSD", 3, 1.1)
        tj, xj, _ = X.lay(folder / "quotes", "USDJPY", 4, 150.0)
        for number, extra in ((99, "+ 5"), (123, "")):
            (folder / "shelf" / "files" / str(number)).mkdir(parents=True)
            (folder / "shelf" / "files" / str(number) / "double.lua").write_text(DOUBLE % extra, encoding="utf-8")
        for number, name, text in ((1, "nest", NEST), (1, "bricks", VIEW), (7, "twice", TWICE % ('indicator.parameters:addString("Mode", "Mode", "", "no")', "A", "instance.source[period] * 3")), (8, "twice", TWICE % ('indicator.parameters:addColor("Mode", "Mode", "", 0)', "A", "0")),
                                   (7, "fractal", TWICE % ("", "Up", "0")), (7, "slow with alert", TWICE % ("", "S", "7")), (7, "other", TWICE % ("", "SLOW", "instance.source[period] * 5")), (8, "other", TWICE % ("", "FAST", "0"))):
            (folder / "shelf" / "files" / str(number)).mkdir(exist_ok=True)
            (folder / "shelf" / "files" / str(number) / f"{name}.lua").write_text(text, encoding="utf-8")
        jobs = {"Language": (LANGUAGE,), "Cross": (CROSS, "--markets", "EURUSD,USDJPY", "--timeframes", "own,m30", "--equity"), "Values": (VALUES,), "Rest": (REST, "--timeframes", "own,H1,H4"), "Bricks": (BRICKS,), "Whole": (WHOLE,), "Trail": (TRAIL,), "Pair": (PAIR,), "Rich": (RICH,), "Errors": (ERRORS,),
                "Walls": (WALLS,), "Plain": (PLAIN,), "Choice": (CHOICE, "--markets", "EURUSD,USDJPY", "--timeframes", "own,H1"), "Broken": ("function Init( strategy:name('x') end",)}
        with ThreadPoolExecutor(5) as pool:
            got = dict(zip(jobs, pool.map(lambda k: run(folder, k, *jobs[k]), jobs)))
        equity = list((folder / "Cross").glob("equity*"))

    r = one(got["Language"])
    want = "1 11 03.14|x|7 -2 2 1024 2.5 3 15 hell0 w0rld 2 b 1 2 false true false table: 00010010 a! 8 28 nil 1e+15 0.1 100 true false"
    text = (r.get("said") or [""])[0]
    check("the language", text == want[:120] and r.get("alerts") == 2, str(r)[:500] + " | " + want)
    check("dates", (r.get("said") or ["", ""])[-1] == "02/03/2025 19:00:00 5", str(r.get("said")))

    a = int(np.searchsorted(t, START.timestamp()))
    gain = lambda e, sym: (e[4] - e[2]) * e[1] * 2000 * (1 if sym == "EURUSD" else 1 / xj[np.searchsorted(tj, e[3]), 0])  # noqa: E731 - at the rate of the hour, within a hundredth
    for i, (sym, tt, xx, step) in enumerate((("EURUSD", t, x, 3600), ("EURUSD", t, x, 1800), ("USDJPY", tj, xj, 3600), ("USDJPY", tj, xj, 1800))):
        tt, xx = tt[:np.searchsorted(tt, END.timestamp())], xx[:np.searchsorted(tt, END.timestamp())]
        b0 = int(np.searchsorted(tt, START.timestamp()))
        g = pd.DataFrame({"c": xx[:, 3], "i": np.arange(len(tt))}).groupby(tt // step * step).agg({"c": "last", "i": "first"})
        g = g[(g["i"] >= b0) | (g["i"] >= g["i"][g["i"] < b0].iloc[-300])]
        c = g["c"]
        fast, slow = c.rolling(5).mean().to_numpy(), c.rolling(10).mean().rolling(10).mean().to_numpy()
        mine, at = [], None
        for k in range(1, len(c)):
            s = 1 if fast[k - 1] <= slow[k - 1] and fast[k] > slow[k] else -1 if fast[k - 1] >= slow[k - 1] and fast[k] < slow[k] else 0
            if not s or k < 19 or k + 1 >= len(c) or g["i"].iloc[k + 1] < b0:
                continue
            m = g["i"].iloc[k + 1]
            if at:
                mine.append((*at, tt[m], xx[m, 0] if at[1] > 0 else xx[m, 4]))
            at = (tt[m], s, xx[m, 4] if s > 0 else xx[m, 0])
        if at:
            mine.append((*at, tt[-1] + 59, 0))
        r = one(got["Cross"], i)
        rows = r.get("trade_list") or []
        check(f"the crossings of {sym} on {step // 60} minutes", r.get("symbol") == sym and len(rows) == len(mine) > 5 and all(
            near(q[0], e[0]) and q[2] == 2000 and near(q[3], e[2]) and (q[7] == "long") == (e[1] > 0) and (j == len(mine) - 1 or near(q[1], e[3]) and near(q[4], e[4]) and near(q[5], gain(e, sym), 0.01 + 0.01 * abs(gain(e, sym))))
            for j, (q, e) in enumerate(zip(rows, mine))), f"{len(rows)} {len(mine)} {rows[:2]} {mine[:2]} {str(r)[:300]}")
    r = one(got["Cross"], 1)
    check("the switch, the account and the period of the job", r.get("settings") == {"AllowTrade": True} and r.get("periods") == {"TF": "m30"} and r.get("own") == {"TF": "H1"} and r.get("indicators") == ["DOUBLE"] and not r.get("errors"), str(r)[:500])
    check("the equity is written", len(equity) >= 1, str(equity))

    r = one(got["Values"])
    have = [float(q) for q in ("".join(s.ljust(120) for s in r.get("said") or []) + str((r.get("first_error") or {}).get("msg", "")).partition("REST")[2]).split()] if r.get("said") else []
    e = int(np.searchsorted(t, END.timestamp()))
    f = pd.DataFrame(x[:e, :4], columns=["o", "h", "l", "c"]).groupby(t[:e] // 3600 * 3600).agg({"o": "first", "h": "max", "l": "min", "c": "last"})
    f = f[len(f[f.index < START.timestamp()]) - 300:]
    o, h, low, c = (f[k].to_numpy() for k in "ohlc")
    ny = pd.to_datetime(t[:e], unit="s", utc=True).tz_convert("America/New_York").tz_localize(None) + pd.Timedelta(hours=7)
    d = pd.DataFrame(x[:e, :4], columns=["o", "h", "l", "c"]).groupby(ny.normalize()).agg({"o": "first", "h": "max", "l": "min", "c": "last"})
    ema = lambda s, n: pd.Series(s).ewm(span=n, adjust=False).mean().to_numpy()  # noqa: E731
    mean = lambda s, n: pd.Series(s).rolling(n).mean().to_numpy()  # noqa: E731
    mid = lambda n: (pd.Series(h).rolling(n).max().to_numpy() + pd.Series(low).rolling(n).min().to_numpy()) / 2  # noqa: E731
    late = lambda s, n: np.concatenate([np.full(n, np.nan), s[:-n]])  # noqa: E731
    macd = ema(c, 12) - ema(c, 26)
    signal = mean(macd, 9)
    dev = pd.Series(c).rolling(20).std(ddof=0).to_numpy()
    tr = np.maximum(h[1:], c[:-1]) - np.minimum(low[1:], c[:-1])
    k, q = talib.STOCH(h, low, c, 5, 3, 0, 3, 0)
    fk, fd = talib.STOCHF(h, low, c, 5, 3, 0)
    sar = talib.SAR(h, low, 0.02, 0.2)
    dn, up = talib.AROON(h, low, 25)
    move = np.diff(c, prepend=np.nan)
    tsi = 100 * ema(ema(move[1:], 25), 13) / ema(ema(np.abs(move[1:]), 25), 13)
    day = (pd.to_datetime(f.index, unit="s", utc=True).tz_convert("America/New_York").tz_localize(None) + pd.Timedelta(hours=7)).normalize()
    before = d.shift(1).reindex(day)
    dh, dl, dc = (before[z].to_numpy() for z in "hlc")
    p = (dh + dl + dc) / 3
    tenkan, kijun = mid(9), mid(26)
    lists = {"EMA": ema(c, 7), "LWMA": talib.WMA(c, 9), "REGRESSION": talib.LINEARREG(c, 9), "TMA": talib.TRIMA(c, 7), "KAMA": talib.KAMA(c, 10), "RSI": talib.RSI(c, 14), "ROC": talib.ROC(c, 12), "MACD": macd, "its signal": signal, "its histogram": macd - signal,
             "BB top": mean(c, 20) + 2 * dev, "BB bottom": mean(c, 20) - 2 * dev, "BB middle": mean(c, 20), "ATR": np.concatenate([[np.nan], mean(tr, 14)]), "CCI": talib.CCI(h, low, c, 14), "RLW": talib.WILLR(h, low, c, 14), "STOCHASTIC K": k, "STOCHASTIC D": q,
             "ADX": talib.ADX(h, low, c, 14), "DIP": talib.PLUS_DI(h, low, c, 14), "DIM": talib.MINUS_DI(h, low, c, 14), "AROON up": up, "AROON down": dn, "SAR above": np.where(sar > h, sar, 0), "SAR below": np.where(sar < low, sar, 0),
             "ICH SL": tenkan, "ICH TL": kijun, "ICH CS": np.concatenate([c[26:], np.full(26, 0.0)]), "ICH SA": late((tenkan + kijun) / 2, 26), "ICH SB": late(mid(52), 26),
             "PIVOT": p, "R1": 2 * p - dl, "R2": p + dh - dl, "R3": 2 * p + dh - 2 * dl, "R4": 3 * p + dh - 3 * dl, "S1": 2 * p - dh, "S2": p - dh + dl, "S3": 2 * p - 2 * dh + dl, "S4": 3 * p - 3 * dh + dl, "SFK K": fk, "SFK D": fd, "TSI": np.concatenate([[np.nan], tsi]),
             "an indicator on its own stream": np.where(np.arange(len(c)) < 6, 0, ema(2 * c, 7)), "a count": np.arange(len(c)) - 1.0, "the version that fits the call": c * 3, "the version that has the output": c * 5}
    ones = []
    for name, s in lists.items():
        s = np.array(s, float)
        if name == "ICH CS":      # the bar that is still growing has written its close, too
            s[len(c) - 27] = c[-1]
        ones.append((name, float(np.nansum(s[-101:-1])) / 100))
    z = len(c) - 2
    e_j = int(np.searchsorted(tj, END.timestamp()))
    last10 = c[z - 9:z + 1]
    quarter = np.unique(tj[:e_j][tj[:e_j] >= START.timestamp()] // 900)
    ones += [("the lowest low", low[z - 9:z + 1].min()), ("the highest high", h[z - 9:z + 1].max()), ("its bar", int(np.flatnonzero(low[z - 9:z + 1] == low[z - 9:z + 1].min())[-1]) - 9), ("the other's bar", int(np.flatnonzero(h[z - 9:z + 1] == h[z - 9:z + 1].max())[-1]) - 9),
             ("the deviation", last10.std(ddof=0)), ("the day before", d["c"].iloc[-2]), ("the bars of another market", 100 + len(quarter)), ("its last price", xj[e_j - 1, 7]), ("the calls of a timer", None), ("the median", (h[z] + low[z]) / 2), ("the last but one", c[z]), ("the highest of the last", h[-6:].max()), ("the colors of a line", 1), ("the labels of an indicator, a line drawn into a stream", 1), ("the newest of the live prices", -1), ("the offer of the other", xj[e_j - 1, 7])]
    check("as many values as asked for", len(have) == len(ones), f"{len(have)} {len(ones)} {str(r)[:600]}")
    for (name, w), g in zip(ones, have):
        if w is not None:
            check(name, near(g, w, 2e-6 * max(1, abs(w))), f"{g} {w}")
    hours = dict(zip([n for n, _ in ones], have)).get("the calls of a timer", 0)
    check("a timer of an hour", abs(hours - (e - a) / 60) <= 2, str(hours))

    ask0 = x[a, 4]
    limit, stop, goal = ask0 - 0.0020, ask0 - 0.0050, ask0 + 0.0010
    bid, ask = quotes_of(x[a:e])
    B, A = bid.ravel(), ask.ravel()
    i = 1 + int(np.argmax(A[1:] <= limit))
    j = i + 1 + int(np.argmax((B[i + 1:] <= stop) | (B[i + 1:] >= goal)))
    r = one(got["Rest"])
    check("the same periods are not run twice", [q.get("timeframe") for q in got["Rest"].get("results") or []] == ["own", "H4"], str(got["Rest"])[:300])
    q = (r.get("trade_list") or [[0] * 8])[0]
    paid = lambda n, level: B[n] if n % 4 == 0 else level  # noqa: E731
    check("a resting order, its stop and its limit", near(q[3], A[i] if i % 4 == 0 else limit) and 0 <= q[0] - t[a + i // 4] < 60 and 0 <= q[1] - t[a + j // 4] < 60 and near(q[4], paid(j, stop if B[j] <= stop else goal)), str((q, limit, stop, goal, i, j)))
    said = r.get("said") or []
    check("the orders of the table", said[:3] == ["true true", "true", "false a valuemap is expected"] and said[3:4] == ["LE B mine 0.00300 0.00300 3000 entry"] and said[4:5] == ["false the rate of the entry order is on the wrong side of the market"], str(said))

    starts = [0]
    for i in range(1, len(B)):
        if abs(B[i] - B[starts[-1]]) >= 10 * PIP:
            starts.append(i)
    ends = B[np.array(starts[1:] + [len(B)]) - 1]
    said = one(got["Whole"]).get("said") or []
    check("the platform's own fractals, and the prices of a strategy that gives them to an indicator with bars of its own", said[:1] == ["true 0 0 true true true"], str(got["Whole"])[:600])
    check("whole indexes, no label and an hour", said[1:] == ["true true true true true 0 0 0 0 true"], str(said))
    said = (one(got["Bricks"]).get("said") or [""])[0].split()
    check("an indicator that lays its own bars", len(said) == 4 and int(said[0]) == len(starts) and near(float(said[1]), B[starts[-1]]) and near(float(said[2]), B[-1]) and near(float(said[3]), ends[-5:].mean()), f"{str(got['Bricks'])[:500]} {len(starts)} {B[starts[-1]]} {B[-1]} {ends[-5:].mean()}")

    rows = one(got["Trail"]).get("trade_list") or []
    i, px = trailing(B, A, 0, 1, 30, 0)
    check("a stop that follows every price", len(rows) == 2 and near(rows[0][3], A[0]) and near(rows[0][4], px) and 0 <= rows[0][1] - t[a + i // 4] < 60, str((rows, i, px)))
    n = i + (0 if len(rows) < 2 else int(np.argmin(np.abs(B[i:i + 8] - rows[1][3]))))
    i, px = trailing(B, A, n, -1, 30, 10)
    check("a stop that follows by ten pips", len(rows) == 2 and near(rows[1][3], B[n]) and near(rows[1][4], px) and 0 <= rows[1][1] - t[a + i // 4] < 60, str((rows, n, i, px)))

    r = one(got["Pair"])
    q = (r.get("trade_list") or [[0] * 8])[0]
    up, down = A[0] + 0.0030, B[0] - 0.0030
    i = 1 + int(np.argmax((A[1:] >= up) | (B[1:] <= down)))
    s = 1 if A[i] >= up else -1
    out = B if s > 0 else A
    k = int(np.searchsorted(t[a:e], q[0] + 3600)) * 4 + 4
    stop = q[3] - s * 0.0040
    j = k + int(np.argmax(s * (out[k:] - stop) <= 0))
    check("one cancels the other", r.get("orders") == 3 and near(q[3], (up if s > 0 else down) if i % 4 else (A if s > 0 else B)[i]) and (q[7] == "long") == (s > 0) and r.get("said") == [f"0 {'B' if s > 0 else 'S'}"], str((r, up, down, i))[:700])
    check("a stop that is moved", near(q[4], stop if j % 4 else out[j]) and 0 <= q[1] - t[a + j // 4] < 60, str((q, stop, j, t[a + j // 4])))

    r = one(got["Rich"])
    check("a hundred times the money", r.get("deposit") == 1000000.0 and r.get("trades") == 1 and r.get("own_money", {}).get("refused") == {"not enough usable margin": 1}, str(r)[:500])
    r = one(got["Errors"])
    check("errors are counted", r.get("status") == "ok" and r.get("errors") == (e - a) * 4 // 1000 and "Errors:" in r["first_error"]["msg"] and r.get("trades") == 1, str(r)[:500])
    r = one(got["Walls"])
    said = (r.get("said") or [""])[0].split()
    check("the walls", said[:3] == ["nil", "nil", "false"] and set(said[3:13]) == {"nilnil"} and said[13:] == ["nil", "nilniltrue", "false", "57"], str(r)[:700])
    r = got["Choice"].get("results") or []
    check("a signal does what a user would choose", [q.get("choice") for q in r] == [{"Action1": "BUY", "Action2": "SELL"}, {"Action3": "BUY", "Action4": "SELL"}] * 2, str(r)[:600])
    check("on each market", [(q["class"], q["symbol"], [(s[6], s[7], s[2]) for s in q["trade_list"]]) for q in r]
          == [(f"Choice Action{a}=BUY Action{a + 1}=SELL", s, [(s, "long", 1000 * a), (s, "short", 1000 * a + 1000)]) for s in ("EURUSD", "USDJPY") for a in (1, 3)], str(r)[:900])
    r = got["Plain"]
    check("an indicator nobody has", r.get("status") == "error" and one(r).get("missing") == ["NOBODY_WROTE_IT"], str(r)[:400])
    r = got["Broken"]
    check("a program that is none", r.get("status") == "error" and "Broken:1" in str(r.get("error")), str(r)[:400])
    print("FAILED: " + ", ".join(FAILS) if FAILS else "all passed")
    sys.exit(bool(FAILS))


if __name__ == "__main__":
    main()
