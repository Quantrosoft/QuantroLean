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
"""formula.py: strategies in the Chinese formula languages - Wenhua's My language (also FMZ's edition) and Tongdaxin's formulas - made into one Python function.

    units(text) -> [Unit]: the formulas of a file that send orders. A file may be the bare formula, a page or a document with formulas in fences.
    Unit.source is the function walk(...) of formula_market.py; Unit.error says why a formula is not run.

What a formula is: statements that end with ";". NAME := x, NAME : x, NAME ^^ x, NAME .. x give a name to a value of every bar; "condition, BK(2)" is an order
(BK buy to open, SP sell to close, SK sell to open, BP buy to close, BPK and SPK close the other side and open, CLOSEOUT); Tongdaxin writes ENTERLONG: condition.
All statements are reckoned once per bar in the order they stand in (formula_market.py: when).

- [NO-LOOK-AHEAD] BACKSET, ZIG, PEAK, TROUGH, REFX and their like change bars that are over: a formula that uses one is not run.
- [NOT-IN-BARS] Open interest, balance sheets, the order book, other contracts: not run either, with the word it used.
- [ASKED] A name that is given no value anywhere is a parameter: the value comes from the page's table of arguments or from a comment that tells it
  (N1 5 100 20), else from KNOWN; what is not there either ends in an error with the name.
- Drawing, sound, messages and settings of the order desk are left out."""
from __future__ import annotations

import html
import re

ORDERS = ("BK", "SK", "BP", "SP", "BPK", "SPK", "CLOSEOUT")
TDX = {"ENTERLONG": "BK", "EXITLONG": "SP", "ENTERSHORT": "SK", "EXITSHORT": "BP", "BUYSHORT": "BP", "SELLSHORT": "SK"}
SAYS = re.compile(r"[,\uff0c]\s*(?:BK|SK|BP|SP|BPK|SPK|CLOSEOUT)\b|\b(?:ENTERLONG|ENTERSHORT)\s*:", re.I)
TDX_ORDER = re.compile(r"(?i)\bENTER(LONG|SHORT)\s*:")
WIDE = str.maketrans({"\uff08": "(", "\uff09": ")", "\uff0c": ",", "\uff1b": ";", "\uff1a": ":", "\uff1e": ">", "\uff1c": "<", "\uff1d": "=", "\u3000": " ", "\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"',
                      "\uff0b": "+", "\uff0d": "-", "\uff0a": "*", "\uff0f": "/", "\uff06": "&", "\uff5c": "|", "\u2265": ">=", "\u2264": "<=", "\u2260": "<>", "\xa0": " ", "\u2212": "-", "\u2013": "-", "\ufeff": "",
                      "\u200b": "", "\xd7": "*", "\xf7": "/", "\uff0e": ".", "\u3001": ","})
AHEAD = set("BACKSET ZIG ZIGZAG PEAK PEAKBARS TROUGH TROUGHBARS REFX REFXV BARSNEXT ISLASTBAR FINDHIGH FINDLOW ZIGA PEAKA TROUGHA FLATZIG FLATZIGA FFT PLOYLINE POLYLINE DRAWLINE1 BARSTATUS TOTALBARSCOUNT CURRBARSCOUNT".split())
ELSEWHERE = set("OPI OPID SETTLE1 FINANCE DYNAINFO CAPITAL TOTALCAPITAL FROMOPEN INDEXC INDEXH INDEXL INDEXO INDEXV INDEXA ADVANCE DECLINE WINNER COST COSTEX LWINNER PWINNER PPART SCR ASK1 BID1 ASK1VOL BID1VOL ASK2 BID2 "
                "BUYVOL SELLVOL ISBUYORDER CJLVOL LARGEINTRDVOL LARGEOUTTRDVOL ACTINVOL ACTOUTVOL OUTVOL INVOL BLOCKVOL BIGVOL HYBLOCK TICKBUYVOL TICKSELLVOL GPJYVALUE FINVALUE FINONE BIDVOL ASKVOL BUYVOLUME "
                "CODELIKE NAMELIKE INBLOCK SCJYVALUE BKJYVALUE EXTERNVALUE EXTDATA_USER".split())
SKIP = re.compile(r"^(?:DRAW\w*|STICKLINE\w*|PARTLINE\w*|POLYLINE\w*|FILLRGN\w*|KTEXT|TEXTOUT\w*|PLAYSOUND|SOUNDS|ALERT\w*|INFO\w*|MSG\w*|VERTLINE\w*|HORLINE\w*|HOLLOW|NODRAW|COLOR\w*|SETSTYLECOLOR|WORDCOLOR|ICON|PRINT\w*|"
                  r"BACKGROUNDSTYLE|SET\w+|SHOW\w*|TRADE_(?!AGAIN)\w+|CHECKSIG\w*|CLOSEKLINE\w*|CANCEL_ORDER\w*|IDLE|AUTOFINANCING|FEE|BUY_SMART|PRICEPRECISION\w*|LOADTYPE|MAINPLOT\w*|DOT|CIRCLEDOT|CROSSDOT|POINTDOT|"
                  r"LINETHICK\w*|ALIGN\w*|VALIGN\w*|MAX_\w+|DIVERGENCE\w*|SIGCOUNT|T_\w+|GROUP|NOTEXT|PRECIS\w*|AXIS\w*|DELETE_TIME|NOP|COMBTRADE|VOLUMESTICK|STICK|NOSTICK|VOLSTICK|LINESTICK|COLORSTICK|FONTSIZE\w*|SPLIT\w*|"
                  r"KLINE\w*|STRIP|EXPLAIN|SELECT|CONDITION_ORDER|STOCKT0|PANZHONG_MIN|DAYTRADE1?|MONTHTRADE1?|QUARTERTRADE1?|YEARTRADE1?|FULLDAYTRADE)$")
KNOWN = {"N": 20, "M": 5, "P": 20, "N1": 10, "N2": 20, "N3": 60, "M1": 5, "M2": 10, "M3": 20, "SHORT": 12, "LONG": 26, "MID": 9, "LOTS": 1, "SS": 1, "LOT": 1, "TC": 1, "LEN": 14, "XX": 1, "K1": 0.5, "K2": 0.5, "KS": 0.5,
         "KX": 0.5, "K": 0.5, "PERCENT": 1, "TRADEAMOUNT": 1, "SLOSS": 1, "STOPLOSS": 1, "LL": 1, "HANDS": 1, "RATIO": 0.01, "SL": 2, "TP": 3, "CEILINGAMT": 60, "FLOORAMT": 20,
         "SDEV": 2, "MOMLEN": 10, "AVGLENGTH": 20, "LENGTH": 20, "LENGTH1": 10, "LENGTH2": 20, "DTP": 1, "S": 0.5, "BOLBANDTRIG": 2, "AVGLEN": 20, "ATRPCNT": 0.5, "SETUPLEN": 5, "PERIOD1": 10, "PERIOD2": 20}
# name: (what its arguments are: s a series, x a number; template). {0}.. arguments, {r} an array of its own for each {r}
F = {
    "REF": ("sx", "S.ref({0}, k, {1})"), "REFV": ("sx", "S.ref({0}, k, {1})"), "MA": ("sx", "S.ma({0}, k, {1})"), "MV": ("sx", "S.ma({0}, k, {1})"),
    "SUM": ("sx", "S.total({0}, {r}, k, {1})"), "COUNT": ("sx", "S.count({0}, {r}, k, {1})"), "HHV": ("sx", "S.hhv({0}, {r}, k, {1})"), "LLV": ("sx", "S.llv({0}, {r}, k, {1})"),
    "HV": ("sx", "S.hv({0}, k, {1})"), "LV": ("sx", "S.lv({0}, k, {1})"), "HHVBARS": ("sx", "S.hhvbars({0}, k, {1})"), "LLVBARS": ("sx", "S.llvbars({0}, k, {1})"),
    "EMA": ("xx", "S.smooth({0}, {r}, k, 2 / ({1} + 1))"), "EXPMA": ("xx", "S.smooth({0}, {r}, k, 2 / ({1} + 1))"), "EMAWH": ("xx", "S.smooth({0}, {r}, k, 2 / ({1} + 1))"),
    "EXPMEMA": ("xx", "S.smooth({0}, {r}, k, 2 / ({1} + 1))"), "MEMA": ("xx", "S.smooth({0}, {r}, k, 1 / ({1}))"), "SMMA": ("xx", "S.smooth({0}, {r}, k, 1 / ({1}))"),
    "SMA": ("xxx", "S.smooth({0}, {r}, k, ({2}) / ({1}))"), "DMA": ("xx", "S.smooth({0}, {r}, k, {1})"), "WMA": ("sx", "S.wma({0}, k, {1})"), "EMA2": ("sx", "S.wma({0}, k, {1})"),
    "TSMA": ("sx", "S.line({0}, k, {1}, 1)"), "FORCAST": ("sx", "S.line({0}, k, {1}, 1)"), "SLOPE": ("sx", "S.line({0}, k, {1}, 0)"),
    "VAR": ("sx", "S.spread({0}, k, {1}, 0)"), "STD": ("sx", "S.spread({0}, k, {1}, 1)"), "STDDEV": ("sx", "S.spread({0}, k, {1}, 1)"), "VARP": ("sx", "S.spread({0}, k, {1}, 2)"), "STDP": ("sx", "S.spread({0}, k, {1}, 3)"),
    "DEVSQ": ("sx", "S.spread({0}, k, {1}, 4)"), "AVEDEV": ("sx", "S.spread({0}, k, {1}, 5)"), "COVAR": ("ssx", "S.together({0}, {1}, k, {2}, 0)"),
    "COEFFICIENTR": ("ssx", "S.together({0}, {1}, k, {2}, 1)"), "CORRELATION": ("ssx", "S.together({0}, {1}, k, {2}, 1)"), "RELATE": ("ssx", "S.together({0}, {1}, k, {2}, 1)"),
    "EVERY": ("sx", "S.every({0}, k, {1})"), "EXIST": ("sx", "S.exist({0}, k, {1})"), "EXISTR": ("sxx", "S.exist({0}, k, {1})"), "LAST": ("sxx", "S.between({0}, k, {1}, {2})"),
    "BARSLAST": ("x", "S.barslast({0}, {r}, k)"), "BARSSINCE": ("x", "S.barssince({0}, {r}, k)"), "BARSCOUNT": ("x", "S.barscount({0}, {r}, k)"), "BARSLASTCOUNT": ("x", "S.inarow({0}, {r}, k)"),
    "VALUEWHEN": ("xx", "S.valuewhen({0}, {1}, {r}, k)"), "FILTER": ("xx", "S.filtered({0}, {r}, k, {1})"), "TFILTER": ("xxx", "S.filtered({0}, {r}, k, {2})"),
    "CROSS": ("ss", "S.cross({0}, {1}, k)"), "CROSSUP": ("ss", "S.cross({0}, {1}, k)"), "CROSSDOWN": ("ss", "S.cross({1}, {0}, k)"), "LONGCROSS": ("ssx", "S.longcross({0}, {1}, k, {2})"),
    "SUMBARS": ("sx", "S.sumbars({0}, k, {1})"), "HARMEAN": ("sx", "S.harmean({0}, k, {1})"), "MEDIAN": ("sx", "S.median({0}, k, {1})"), "MODE": ("sx", "S.mode({0}, k, {1})"),
    "SKEWNESS": ("sx", "S.shape({0}, k, {1}, 0)"), "KURTOSIS": ("sx", "S.shape({0}, k, {1}, 1)"), "ROUND": ("x*", ""), "SAR": ("xxx", "S.sar(H, L, {r}, {r}, {r}, {r}, k, {0}, ({1}) / 100, ({2}) / 100)"),
    "SAR1": ("xxx", "S.sar(H, L, {r}, {r}, {r}, {r}, k, {0}, {1}, {2})"),
    "ABS": ("x", "abs({0})"), "INTPART": ("x", "math.trunc({0}) if {0} == {0} else nan"), "INT": ("x", "math.trunc({0}) if {0} == {0} else nan"), "FRACPART": ("x", "math.fmod({0}, 1.0)"),
    "CEILING": ("x*", "math.ceil({0}) if {0} == {0} else nan"), "FLOOR": ("x*", "math.floor({0}) if {0} == {0} else nan"), "MOD": ("xx", "(math.fmod({0}, {1}) if {1} != 0 else nan)"),
    "SQRT": ("x", "(math.sqrt({0}) if {0} >= 0 else nan)"), "SQUARE": ("x", "({0}) ** 2"), "CUBE": ("x", "({0}) ** 3"), "POW": ("xx", "({0}) ** ({1})"), "POWER": ("xx", "({0}) ** ({1})"), "EXP": ("x", "math.exp({0})"),
    "LN": ("x", "(math.log({0}) if {0} > 0 else nan)"), "LOG": ("x", "(math.log10({0}) if {0} > 0 else nan)"), "LOG10": ("x", "(math.log10({0}) if {0} > 0 else nan)"), "SGN": ("x", "(1.0 if {0} > 0 else -1.0 if {0} < 0 else 0.0)"),
    "SIGN": ("x", "(1.0 if {0} > 0 else -1.0 if {0} < 0 else 0.0)"), "REVERSE": ("x", "(-({0}))"), "SIN": ("x", "math.sin({0})"), "COS": ("x", "math.cos({0})"), "TAN": ("x", "math.tan({0})"), "ATAN": ("x", "math.atan({0})"),
    "ASIN": ("x", "math.asin({0})"), "ACOS": ("x", "math.acos({0})"), "NOT": ("x", "(0.0 if {0} < 0 or {0} > 0 else 1.0)"), "ISNULL": ("x", "(1.0 if {0} != {0} else 0.0)"), "NORMAL": ("x", "{0}"),
    "RANGE": ("xxx", "(1.0 if {1} < {0} < {2} else 0.0)"), "BETWEEN": ("xxx", "(1.0 if {1} <= {0} <= {2} or {2} <= {0} <= {1} else 0.0)"), "ISEQUAL": ("", "(1.0 if O[k] == C[k] else 0.0)"),
    "UPNDAY": ("sx", "(1.0 if S.nup({0}, k, {1}, 1.0) else 0.0)"), "DOWNNDAY": ("sx", "(1.0 if S.nup({0}, k, {1}, -1.0) else 0.0)"), "NDAY": ("ssx", "S.above({0}, {1}, k, {2})"),
}
# what stands for itself; P: the position, see formula_studies.act
WORDS = {
    "C": "C[k]", "CLOSE": "C[k]", "O": "O[k]", "OPEN": "O[k]", "H": "H[k]", "HIGH": "H[k]", "L": "L[k]", "LOW": "L[k]", "V": "V[k]", "VOL": "V[k]", "VOLUME": "V[k]", "NEW": "C[k]", "SETTLE": "C[k]", "AMOUNT": "(V[k] * C[k])", "AMO": "(V[k] * C[k])",
    "DATE": "T[0, k]", "DATE1": "T[0, k]", "TIME": "T[1, k]", "TIME0": "T[1, k] * 100", "CURRENTTIME": "T[1, k]", "CURRENTDATE": "T[0, k]", "YEAR": "T[2, k]", "MONTH": "T[3, k]", "DAY": "T[4, k]", "HOUR": "T[5, k]", "MINUTE": "T[6, k]",
    "WEEKDAY": "T[7, k]", "WEEK": "T[7, k]", "DAYBARPOS": "T[8, k]", "OPENMINUTE": "T[9, k]", "CLOSEMINUTE": "T[10, k]", "CLOSEMINUTE1": "T[10, k]", "QUARTER": "T[11, k]",
    "BARPOS": "(k + 1.0)", "PERIOD": "float(PER)", "DATATYPE": "float(PER)", "MINPRICE": "TICK", "MINPRICE1": "TICK", "MINDIFF": "TICK", "PRICETICK": "TICK", "MINPRICED": "TICK", "UNIT": "1.0", "UNIT1": "1.0", "UNITLIMIT": "1.0", "VOLUNIT": "1.0", "MULTIPLIER": "1.0", "MARGIN": "0.1", "MARGIN1": "0.1", "STKTYPE": "2.0", "MYVOL": "1.0", "FEE": "0.0", "MINMARGIN": "0.1",
    "MONEY": "1e6", "MONEYTOT": "1e6", "MONEYREAL": "1e6", "INITMONEY": "1e6", "MONEYRATIO": "0.0", "PROFIT": "(P[0] * (C[k] - P[6]) + P[1] * (P[7] - C[k]))", "OFFSETPROFIT": "0.0", "OFFSETPROFIT1": "0.0", "TRUE": "1.0", "FALSE": "0.0", "NULL": "nan", "DRAWNULL": "nan",
    "ISUP": "(1.0 if C[k] > O[k] else 0.0)", "ISDOWN": "(1.0 if C[k] < O[k] else 0.0)",
    "BKVOL": "P[0]", "SKVOL": "P[1]", "BKVOL1": "P[0]", "SKVOL1": "P[1]", "BKVOL2": "P[0]", "SKVOL2": "P[1]", "BUYVOL2": "P[0]", "SELLVOL2": "P[1]", "T_BKVOL": "P[0]", "T_SKVOL": "P[1]", "COINS": "0.0", "BKPRICE": "P[2]", "SKPRICE": "P[3]", "BKPRICE1": "P[2]", "SKPRICE1": "P[3]", "BKPRICE2": "P[2]", "SKPRICE2": "P[3]",
    "SPPRICE": "P[4]", "BPPRICE": "P[5]", "SPPRICE1": "P[4]", "BPPRICE1": "P[5]", "BKPRICEAV": "(P[6] if P[0] > 0 else 0.0)", "SKPRICEAV": "(P[7] if P[1] > 0 else 0.0)", "BKPRICEAV1": "(P[6] if P[0] > 0 else 0.0)", "SKPRICEAV1": "(P[7] if P[1] > 0 else 0.0)",
    "BKHIGH": "P[8]", "BKLOW": "P[9]", "SKHIGH": "P[10]", "SKLOW": "P[11]", "BKHIGH1": "P[8]", "BKLOW1": "P[9]", "SKHIGH1": "P[10]", "SKLOW1": "P[11]", "BARSBK": "(float(k - P[12]) if 0 <= P[12] < k else nan)", "BARSSK": "(float(k - P[13]) if 0 <= P[13] < k else nan)",
    "BARSSP": "(float(k - P[14]) if 0 <= P[14] < k else nan)", "BARSBP": "(float(k - P[15]) if 0 <= P[15] < k else nan)", "LASTSIG": "P[16]", "NOPOS": "(1.0 if P[0] == 0 and P[1] == 0 else 0.0)",
}
WORDS |= {"ISLAST" + s: f"(1.0 if P[16] == {i} else 0.0)" for i, s in enumerate(ORDERS, 1)} | {"ISLASTSTOP": "0.0", "ISLASTCLOSEOUT": "(1.0 if P[16] == 7 else 0.0)", "SELL": "0.0"}
SERIES = {"C": "C", "CLOSE": "C", "O": "O", "OPEN": "O", "H": "H", "HIGH": "H", "L": "L", "LOW": "L", "V": "V", "VOL": "V", "VOLUME": "V", "NEW": "C", "SETTLE": "C"}
TOKEN = re.compile(r"\s*(?:(?P<num>\d+(?:\.(?!\.)\d*)?(?:[eE][-+]?\d+)?|\.\d+)|(?P<name>[^\W\d]\w*)|(?P<str>'[^'\n]*'|\"[^\"\n]*\")|(?P<op>:[ \t]*=|\^\^|\.\.|>=|<=|<>|!=|==|&&|\|\||[-+*/<>=:;,()\[\]!%#.@&|$~^?\\{}]))", re.S)


class FormulaError(Exception):
    """what this layer does not run; the text says why"""


class Unit:
    def __init__(self, text, line, args):
        self.text, self.line, self.args, self.error, self.source, self.orders, self.asked, self.live, self.tdx, self.day = text, line, args, None, None, [], {}, False, False, False


# ------------------------------------------------------------------------------------------------ what a file holds
def _arguments(text: str) -> dict:
    """the table of arguments of an FMZ page: |Argument|Default|Description|"""
    out = {}
    for m in re.finditer(r"(?m)^\|\s*([^|\n]+?)\s*\|\s*([^|\n]*?)\s*\|", text):
        try:
            out[m[1].upper()] = float(m[2].replace(",", ""))
        except ValueError:
            if m[2].lower() in ("true", "false"):
                out[m[1].upper()] = float(m[2].lower() == "true")
    for m in re.finditer(r"(?m)^args:\s*(\[\[.*\]\])", text):          # what the page's own test was run with
        for a in re.finditer(r'\["([^"]+)",\s*(-?[\d.]+)', m[1]):
            out[a[1].upper()] = float(a[2])
    return out


def _told(text: str) -> dict:
    """[ASKED] values of parameters in comments: //N1 5 100 20 / N(1,100,20) / N:=20 is a statement and not looked for here; [[N,1,100,20]]"""
    out = {}
    num = r"[-+]?\d+(?:\.\d+)?"
    for m in re.finditer(rf"(?m)\b([A-Za-z_]\w*)\s*[\[(:,\s]\s*({num})\s*[,;\s]\s*({num})\s*[,;\s]\s*({num})(?:\s*[,;\s]\s*({num}))?\s*[\])]?", text):
        v = [float(x) for x in m.groups()[1:] if x]
        lo, hi = min(v[:2]), max(v[:2])
        if lo < hi and lo <= v[2] <= hi:
            out.setdefault(m[1].upper(), v[2])
        elif lo <= v[0] <= hi and len(v) > 2 and v[1] <= v[0] <= v[2]:
            out.setdefault(m[1].upper(), v[0])
    return out


def units(text: str) -> list:
    if "&lt;" in text or "&gt;" in text or "&amp;" in text:
        text = html.unescape(text)
    args, blocks = _arguments(text), []
    if "```" in text or "~~~" in text:
        for m in re.finditer(r"(?ms)^[ \t>]*(?:```|~~~)[^\n]*\n(.*?)^[ \t>]*(?:```|~~~)", text):
            blocks.append((m[1], text.count("\n", 0, m.start(1)) + 1))
    if not any(SAYS.search(_bare(b)) for b, _ in blocks):
        blocks = [(text, 1)]
    out, seen = [], set()
    for b, line in blocks:
        bare = _bare(b)
        if not SAYS.search(bare):
            continue
        same = re.sub(r"\s+", "", bare).upper()
        if same in seen:
            continue
        seen.add(same)
        u = Unit(bare, line, _told(b) | args)
        try:
            _make(u)
        except FormulaError as e:
            u.error = str(e)
        except RecursionError:
            u.error = "nested too deep"
        out.append(u)
    return out


def _bare(text: str) -> str:
    """without comments and FMZ's insets of JavaScript, in narrow characters"""
    text = re.sub(r"(?ms)^\s*%%.*?^\s*%%", " ", text)
    text = re.sub(r"//[^\n]*|/\*.*?\*/|\(\*.*?\*\)|'[^'\n]*'", lambda m: m[0] if m[0][0] == "'" else "\n" * m[0].count("\n") or " ", text, flags=re.S)
    text = text.translate(WIDE)
    text = re.sub(r"\{[^{}]*\}|\*/", " ", text)
    for name in set(re.findall(r"(?m)^[ \t]*([A-Za-z]\w*(?:[ \t]+[A-Za-z]\w*)+)[ \t]*(?::|\^\^)", text)):              # a translated name of several words
        if not re.search(r"(?i)\b(?:IF|THEN|ELSE|BEGIN|END|AND|OR|VARIABLE|GLOBAL|INPUT)\b", name):
            text = re.sub(r"\b" + r"[ \t]+".join(name.split()) + r"\b", "_".join(name.split()), text)
    return re.sub(r"(:[ \t]*=|\^\^)([^;]*)", _opened, text)


def _opened(m) -> str:
    """X:=H+L+C)/3 with the bracket nobody opened"""
    return m[1] + "(" + m[2] if m[2].count(")") == m[2].count("(") + 1 else m[0]


# ------------------------------------------------------------------------------------------------ the parser
class Parser:
    def __init__(self, text):
        self.toks, at = [], 0
        text = text.rstrip()
        while at < len(text):
            m = TOKEN.match(text, at)
            if not m:
                rest = text[at:].lstrip()
                if not rest:
                    break
                raise FormulaError(f"line {text.count(chr(10), 0, at) + 1}: cannot read {rest[:20]!r}")
            kind = m.lastgroup
            v = m[kind].upper() if kind == "name" else m[kind]
            self.toks.append((kind, ":=" if v[0] == ":" and v[-1] == "=" else v, text.count("\n", 0, m.start(kind)) + 1))
            at = m.end()
        self.i = 0

    def peek(self, d=0):
        return self.toks[self.i + d][1] if self.i + d < len(self.toks) else None

    def kind(self, d=0):
        return self.toks[self.i + d][0] if self.i + d < len(self.toks) else None

    def take(self, want=None):
        if self.i >= len(self.toks):
            raise FormulaError(f"ends where {want or 'more'} should be")
        kind, v, line = self.toks[self.i]
        if want and v != want:
            raise FormulaError(f"line {line}: {want} expected, {v!r} found")
        self.i += 1
        return v

    def program(self, until=()) -> list:
        out = []
        while self.i < len(self.toks) and self.peek() not in until:
            if self.peek() == ";":
                self.i += 1
                continue
            s = self.statement()
            if s:
                out.append(s)
            if self.peek() == ";":
                self.i += 1
            elif self.i < len(self.toks) and self.peek() not in until and s and s[0] != "if":
                # a line without its semicolon ends with the line
                if self.toks[self.i][2] == self.toks[self.i - 1][2]:
                    raise FormulaError(f"line {self.toks[self.i][2]}: ; expected, {self.peek()!r} found")
        return out

    def rest(self):
        """leaves out what is left of the statement"""
        deep = 0
        while self.i < len(self.toks) and (self.peek() != ";" or deep > 0):
            deep += {"(": 1, ")": -1}.get(self.peek(), 0)
            self.i += 1

    def statement(self):
        name, nxt = self.peek(), self.peek(1)
        if name == "IF" and nxt != "(" or name == "IF" and self._then():
            return self.condition()
        if name == "#":
            raise FormulaError("other periods or formulas (#" + str(nxt) + ")")
        if name in ("VARIABLE", "GLOBAL") and nxt == ":":
            self.i += 2
            out = []
            while True:
                n = self.take()
                self.take(":=" if self.peek() == ":=" else ":" if self.peek() == ":" else "=")
                out.append((n, self.expr()))
                if self.peek() != ",":
                    return ("global", out)
                self.i += 1
        if self.kind() == "name" and nxt in (":=", ":", "^^", "..", "=") and not (nxt == "=" and self._order_line()):
            self.i += 2
            if name in TDX and nxt != ":=":
                e = self.expr()
                self.rest()
                return ("order", e, TDX[name], None, None)
            e = self.expr()
            if self.peek() == ",":
                self.rest()
            return ("let", name, e)
        if self.kind() == "name" and (SKIP.match(name) or name in ("AUTOFILTER", "MULTSIG", "MULTSIG_MIN", "TRADE_AGAIN", "STOP")) and nxt in ("(", ";", None, ","):
            self.i += 1
            args = self.args() if self.peek() == "(" else []
            self.rest()
            return ("call", name, args) if not SKIP.match(name) else None
        e = self.expr()
        if self.peek() != ",":
            return ("value", e)
        self.i += 1
        what, group, lots = self.peek(), None, None
        if what in ORDERS or what == "STOP":
            self.i += 1
            if self.peek() == "(":
                a = self.args(True)
                if a and a[0][0] == "str":
                    group = a.pop(0)[1]
                lots = a[0] if a else None
                if what == "STOP":
                    raise FormulaError("STOP as an order")
            self.rest()
            return ("order", e, what, lots, group)
        self.rest()
        return ("value", e)

    def _then(self):
        """an IF with a THEN behind its condition is a statement"""
        deep, j = 0, self.i + 1
        while j < len(self.toks):
            v = self.toks[j][1]
            deep += {"(": 1, ")": -1}.get(v, 0)
            if v == ";" and deep <= 0:
                return False
            if v == "THEN":
                return True
            j += 1
        return False

    def _order_line(self):
        """A=1,BK; is a condition; A=1; a value given in the way of other languages"""
        deep, j = 0, self.i
        while j < len(self.toks) and self.toks[j][1] != ";":
            deep += {"(": 1, ")": -1}.get(self.toks[j][1], 0)
            if self.toks[j][1] == "," and deep <= 0:
                return True
            j += 1
        return False

    def block(self):
        if self.peek() == "BEGIN":
            self.i += 1
            out = self.program(until=("END",))
            self.take("END")
            return out
        s = self.statement()
        return [s] if s else []

    def condition(self):
        self.take("IF")
        c = self.expr()
        self.take("THEN")
        yes, no = self.block(), []
        k = self.i + (1 if self.peek() == ";" else 0)
        if k < len(self.toks) and self.toks[k][1] == "ELSE":
            self.i = k + 1
            no = self.block()
        return ("if", c, yes, no)

    def args(self, words=False):
        self.take("(")
        out = []
        while self.peek() != ")":
            if self.kind() == "str" and words:
                out.append(("str", self.take()[1:-1]))
            else:
                out.append(self.expr())
            if self.peek() == ",":
                self.i += 1
            elif self.peek() != ")":
                raise FormulaError(f"line {self.toks[min(self.i, len(self.toks) - 1)][2]}: ) expected, {self.peek()!r} found")
        self.i += 1
        return out

    LEVELS = (("OR", "||", "|"), ("AND", "&&", "&"), (">", "<", ">=", "<=", "=", "==", "<>", "!="), ("+", "-"), ("*", "/", "%"))

    def expr(self, level=0):
        if level == len(self.LEVELS):
            return self.unary()
        a = self.expr(level + 1)
        while self.peek() in self.LEVELS[level] and self.kind() in ("op", "name"):
            op = self.take()
            a = ("bin", {"||": "OR", "|": "OR", "&&": "AND", "&": "AND", "==": "=", "!=": "<>"}.get(op, op), a, self.expr(level + 1))
        return a

    def unary(self):
        if self.peek() in ("-", "+"):
            s = self.take()
            a = self.unary()
            return ("neg", a) if s == "-" else a
        if self.peek() == "!" or self.peek() == "NOT" and self.peek(1) != "(":
            self.i += 1
            return ("call", "NOT", [self.unary()])
        return self.atom()

    def atom(self):
        kind, v = self.kind(), self.take()
        if kind == "num":
            return ("num", float(v))
        if kind == "str":
            return ("str", v[1:-1])
        if v == "(":
            e = self.expr()
            self.take(")")
            return e
        if kind != "name":
            raise FormulaError(f"line {self.toks[self.i - 1][2]}: {v!r} where a value should be")
        if self.peek() == "(":
            return ("call", v, self.args())
        if self.peek() == "." and self.kind(1) == "name":
            raise FormulaError(f"another formula's value {v}.{self.peek(1)}")
        return ("name", v)


# ------------------------------------------------------------------------------------------------ Python of it
class Maker:
    def __init__(self, unit, program):
        self.u, self.arrays, self.lines, self.deep, self.names, self.globals, self.locals, self.n = unit, 0, [], 2, {}, {}, set(), 0
        self.given = set()
        for s in self.all(program):
            if s[0] == "let":
                self.given.add(s[1])
            elif s[0] == "global":
                self.given |= {n for n, _ in s[1]}
        self.lots = 0

    def all(self, program):
        for s in program:
            yield s
            if s[0] == "if":
                yield from self.all(s[2])
                yield from self.all(s[3])

    def used(self, e):
        if e[0] == "name":
            yield e[1]
        for q in e[1:]:
            for z in q if isinstance(q, list) else [q]:
                if isinstance(z, tuple):
                    yield from self.used(z)

    def out(self, line):
        self.lines.append("    " * self.deep + line)

    def array(self):
        self.arrays += 1
        return f"A[{self.arrays - 1}]"

    def name(self, n):
        """the variable and the series of a name of the formula"""
        if n not in self.names:
            self.names[n] = (f"v{len(self.names)}", self.array())
        return self.names[n]

    def series(self, e):
        if e[0] == "name" and e[1] not in self.given and e[1] in SERIES:
            return SERIES[e[1]]
        if e[0] == "name" and e[1] in self.names:
            return self.names[e[1]][1]
        a = self.array()
        self.out(f"{a}[k] = {self.x(e)}")
        return a

    def fresh(self, code):
        """a number used twice in a template is worked out once"""
        if re.fullmatch(r"[\w.]+(?:\[[\w, ]+\])*", code):
            return code
        self.n += 1
        self.out(f"t{self.n} = float({code})")
        return f"t{self.n}"

    def x(self, e) -> str:
        what = e[0]
        if what == "num":
            return repr(e[1])
        if what == "str":
            raise FormulaError("a text where a number should be")
        if what == "neg":
            return f"(-{self.x(e[1])})"
        if what == "bin":
            op = e[1]
            a, b = self.x(e[2]), self.x(e[3])
            if op in ("AND", "OR"):
                return f"(1.0 if S.yes({a}) {op.lower()} S.yes({b}) else 0.0)"
            if op in (">", "<", ">=", "<=", "=", "<>"):
                a, b = (self.fresh(q) if op == "<>" else q for q in (a, b))
                sign = {"=": "==", "<>": "!="}.get(op, op)
                return f"(1.0 if {a} {sign} {b}" + (f" and {a} == {a} and {b} == {b}" if op == "<>" else "") + " else 0.0)"
            if op == "%":
                return f"math.fmod({a}, {b})"
            return f"({a} {op} {b})"
        if what == "name":
            return self.word(e[1])
        return self.call(e[1], e[2])

    def word(self, n):
        if n in self.globals:
            return self.globals[n]
        if n in self.names:
            return self.names[n][0]
        if n in self.given and n not in WORDS and n not in F:
            raise FormulaError(f"{n} is used before it has a value")
        if n in AHEAD or n in ELSEWHERE:
            raise FormulaError(("looks ahead: " if n in AHEAD else "not in bars: ") + n)
        if n in WORDS:
            if n in ("TIME", "TIME0", "CURRENTTIME", "HOUR", "MINUTE", "DAYBARPOS", "OPENMINUTE", "CLOSEMINUTE", "CLOSEMINUTE1"):
                self.u.day = True
            return WORDS[n]
        if n == "RAND":
            raise FormulaError("RAND")
        for told in (self.u.args, KNOWN):
            if n in told:
                v = told[n]
                if told is KNOWN and v >= 5 and re.search(rf"(?i)\b{n}[ \t]*\*|\*[ \t]*{n}\b", self.u.text) and not re.search(rf"(?i),[ \t]*{n}\b", self.u.text):
                    v = 2                                                # N*ATR: a factor, no length
                self.u.asked[n] = v
                return repr(float(v))
        raise FormulaError(f"no value for {n}")

    def call(self, n, args):
        if n in AHEAD or n in ELSEWHERE:
            raise FormulaError(("looks ahead: " if n in AHEAD else "not in bars: ") + n)
        if n in ("IF", "IFELSE", "IFF", "IFN"):
            if len(args) != 3:
                raise FormulaError(n + " with " + str(len(args)) + " arguments")
            c, a, b = (self.x(q) for q in args)
            return f"({a} if S.yes({c}) else {b})" if n != "IFN" else f"({b} if S.yes({c}) else {a})"
        if n in ("MAX", "MIN", "MAX1", "MIN1"):
            got = [self.fresh(self.x(q)) for q in args]
            out = got[0]
            for b in got[1:]:
                out = f"S.{n[:3].lower()}2({out}, {b})"
            return out
        if n == "ROUND":
            return f"S.nround({self.x(args[0])}, {self.x(args[1]) if len(args) > 1 else 0})"
        if n == "MEDIAN1":
            got = [f"float({self.x(q)})" for q in args]
            return f"S.middle(np.array([{', '.join(got)}]))" if got else "nan"
        if n == "TRMA":
            a = self.array()
            m = self.fresh(self.x(args[1]))
            self.out(f"{a}[k] = S.ma({self.series(args[0])}, k, {m} // 2 + 1 if {m} % 2 == 0 else ({m} + 1) // 2)")
            return f"S.ma({a}, k, {m} // 2 if {m} % 2 == 0 else ({m} + 1) // 2)"
        if n == "CONDBARS":
            raise FormulaError("CONDBARS")
        if n == "ISCONTRACT":
            pat = args[0][1] if args and args[0][0] == "str" else ""
            return "1.0" if pat.startswith("@") and re.search(pat[1:], "Futures_CTP") else "0.0"
        if n in ("TR", "ATR", "RSI", "CCI", "MACD") and n not in F:
            raise FormulaError(f"{n} as a function")
        if n not in F:
            if n in WORDS and not args:
                return self.word(n)
            raise FormulaError(f"the function {n}")
        kinds, tpl = F[n]
        kinds = kinds.replace("*", "")
        if len(args) < len(kinds):
            if n in ("BARSCOUNT", "EVERY") or len(args) < len(kinds) - 1:
                raise FormulaError(f"{n} with {len(args)} arguments")
            args = [*args, ("num", 1.0)]
        got = [self.series(q) if kd == "s" else self.x(q) for q, kd in zip(args, kinds)]
        got = [self.fresh(g) if kd == "x" and tpl.count("{%d}" % i) > 1 else g for i, (g, kd) in enumerate(zip(got, kinds))]
        while "{r}" in tpl:
            tpl = tpl.replace("{r}", self.array(), 1)
        for i, g in enumerate(got):
            tpl = tpl.replace("{%d}" % i, g)
        return "(" + tpl + ")" if " if " in tpl and not tpl.startswith("(") else tpl

    def statements(self, program):
        for s in program:
            if s[0] == "let":
                if s[1] in self.globals:
                    self.out(f"{self.globals[s[1]]} = {self.x(s[2])}")
                    v, a = self.name(s[1])
                    self.out(f"{a}[k] = {self.globals[s[1]]}")
                    continue
                if s[1] not in self.names and s[1] in self.used(s[2]):       # X := IF(..., 1, X): its own value of before
                    self.name(s[1])
                code = self.x(s[2]) if s[2][0] != "str" else "nan"
                v, a = self.name(s[1])
                self.locals.add(v)
                self.out(f"{v} = float({code})")
                self.out(f"{a}[k] = {v}")
            elif s[0] == "global":
                for n, e in s[1]:
                    if e[0] not in ("num", "neg"):
                        raise FormulaError(f"VARIABLE {n} begins with something reckoned")
                    self.globals[n] = f"g{len(self.globals)}"
                    self.u.globals.append((self.globals[n], self.x(e)))
                    a = self.name(n)[1]
                    self.out(f"{a}[k] = {self.globals[n]}")
            elif s[0] == "value":
                self.x(s[1])
            elif s[0] == "call":
                self.setting(s[1], s[2])
            elif s[0] == "if":
                self.out(f"if S.yes({self.x(s[1])}):")
                for part in (s[2], s[3]):
                    self.deep += 1
                    self.out("pass")
                    self.statements(part)
                    self.deep -= 1
                    if part is s[2]:
                        self.out("else:")
            else:
                self.order(*s[1:])

    def setting(self, n, args):
        if n == "STOP":
            raise FormulaError("STOP")

    def order(self, cond, what, lots, group):
        self.lots += 1
        self.u.orders.append(what)
        c = self.x(cond)
        n = self.x(lots) if lots else "nan"
        self.out(f"if P[17] < TIMES and S.yes({c}):")
        self.out(f"    S.act(P, {ORDERS.index(what) + 1}, {self.lots}, float({n}), FILTERED, AGAIN, C[k], k, i, fi, fq)")


HEAD = """def walk(i0, BAR, SO, SH, SL, SC, SV, O, H, L, C, V, T, A, PER, TICK, FILTERED, TIMES, AGAIN, LIVE, fi, fq):
    P = S.position()
"""
LOOP = """    for i in range(len(SC)):
        k = BAR[i]
        S.step(P, i, k, SO, SH, SL, SC, SV, O, H, L, C, V, LIVE, TIMES if i < i0 else 0)
"""


def _make(u: Unit):
    p = Parser(u.text)
    program = p.program()
    if p.i < len(p.toks):
        raise FormulaError(f"line {p.toks[p.i][2]}: {p.peek()!r} without a beginning")
    mk = Maker(u, program)
    u.globals = []
    calls = {s[1]: s[2] for s in mk.all(program) if s[0] == "call"}
    u.filtered = "AUTOFILTER" in calls or bool(TDX_ORDER.search(u.text))
    u.live = "MULTSIG" in calls or "MULTSIG_MIN" in calls
    u.times = u.again = 1
    if u.live:
        a = calls.get("MULTSIG") or calls.get("MULTSIG_MIN") or []
        u.times = int(a[2][1]) if len(a) > 2 and a[2][0] == "num" and a[2][1] > 0 else 1
    a = calls.get("TRADE_AGAIN")
    if a:
        u.again = int(a[0][1]) if a[0][0] == "num" else int(u.args.get(a[0][1], KNOWN.get(a[0][1], 10))) if a[0][0] == "name" else 10
    mk.statements(program)
    if not u.orders:
        raise FormulaError("no order")
    if not {"BK", "SK", "BPK", "SPK"} & set(u.orders):
        raise FormulaError("opens nothing")
    first = "".join(f"    {g} = {v}\n" for g, v in u.globals) + "".join(f"    {v} = nan\n" for v in sorted(mk.locals))
    u.arrays = mk.arrays
    u.places = {n: int(x[2:-1]) for n, (_, x) in mk.names.items()}
    u.source = HEAD + first + LOOP + "\n".join(mk.lines) + "\n        if P[18] >= len(fi):\n            break\n    return int(P[18])\n"
