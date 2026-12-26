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
"""[STANDARD-FUNCTIONS] The functions EasyLanguage programs take for granted, written here in EasyLanguage from their published
formulas; el_translate.py translates the ones a program calls along with it, as it does the functions of the program's own
file. The ones without a bar history of their own (Average, Highest, StdDev ...) are in
src/MultiChartsShim/EasyLanguage/ElRuntime.cs.

Conventions where the formulas leave a choice:
- FastD, SlowK and SlowD smooth the %K of the lookback exponentially with the factor 0.5 (three bars); Stochastic smooths by
  sums (type 1) or exponentially (type 2). A bar range of zero gives %K 0.
- DirMovement, ADX, DMIPlus, DMIMinus, SmoothedAverage and Volatility are Wilder's: a simple average of the first Length
  bars, then one Length-th of each new value.
- HighD, LowD, OpenD, CloseD (and HighS ... of the session) count days by the bars' date; a day the chart does not have yet
  is -1.
- A function whose loop may end early reads its furthest bar first: the bars back it needs are known at its first bar.
- SwingHigh / SwingLow: a swing high is at least as high as the Strength bars before it and higher than the Strength bars
  after it, as the shim's own."""

SOURCE = """
Function: FastK
inputs: KLength(numericsimple);
vars: hi(0), lo(0);
hi = Highest(High, KLength);
lo = Lowest(Low, KLength);
if hi > lo then FastK = 100 * (Close - lo) / (hi - lo) else FastK = 0;

Function: FastD
inputs: KLength(numericsimple);
vars: k(0);
k = FastK(KLength);
if CurrentBar <= 1 then FastD = k else FastD = FastD[1] + 0.5 * (k - FastD[1]);

Function: SlowK
inputs: KLength(numericsimple);
SlowK = FastD(KLength);

Function: SlowD
inputs: KLength(numericsimple);
vars: k(0);
k = FastD(KLength);
if CurrentBar <= 1 then SlowD = k else SlowD = SlowD[1] + 0.5 * (k - SlowD[1]);

Function: Stochastic
inputs: PriceH(numericseries), PriceL(numericseries), PriceC(numericseries), StochLength(numericsimple), Length1(numericsimple),
  Length2(numericsimple), SmoothingType(numericsimple), oFastK(numericref), oFastD(numericref), oSlowK(numericref), oSlowD(numericref);
vars: hi(0), lo(0), num(0), den(0), k(0), d(0), sd(0), sn(0), sm(0);
hi = Highest(PriceH, StochLength);
lo = Lowest(PriceL, StochLength);
num = PriceC - lo;
den = hi - lo;
if den > 0 then k = 100 * num / den else k = 0;
if SmoothingType = 1 then begin
  sn = Summation(num, Length1);
  sm = Summation(den, Length1);
  if sm > 0 then d = 100 * sn / sm else d = 0;
  sd = Average(d, Length2);
end else begin
  if CurrentBar <= 1 then d = k else d = d[1] + 2 / (Length1 + 1) * (k - d[1]);
  if CurrentBar <= 1 then sd = d else sd = sd[1] + 2 / (Length2 + 1) * (d - sd[1]);
end;
oFastK = k;
oFastD = d;
oSlowK = d;
oSlowD = sd;
if den > 0 then Stochastic = 1 else Stochastic = -1;

Function: MACD
inputs: Price(numericseries), FastLength(numericsimple), SlowLength(numericsimple);
MACD = XAverage(Price, FastLength) - XAverage(Price, SlowLength);

Function: SmoothedAverage
inputs: Price(numericseries), Length(numericsimple);
if CurrentBar <= 1 then SmoothedAverage = Average(Price, Length)
else SmoothedAverage = SmoothedAverage[1] + (Price - SmoothedAverage[1]) / Length;

Function: Volatility
inputs: Length(numericsimple);
if CurrentBar <= 1 then Volatility = AvgTrueRange(Length)
else Volatility = Volatility[1] + (TrueRange - Volatility[1]) / Length;

Function: DirMovement
inputs: PriceH(numericseries), PriceL(numericseries), PriceC(numericseries), Length(numericsimple), oDMIPlus(numericref),
  oDMIMinus(numericref), oDMI(numericref), oADX(numericref), oADXR(numericref), oVolty(numericref);
vars: up(0), dn(0), p(0), m(0), r(0), sp(0), sm(0), sr(0), dp(0), dm(0), dx(0), ax(0), j(0);
if CurrentBar <= 1 then begin
  sp = 0; sm = 0; sr = 0;
  for j = Length - 1 downto 0 begin
    up = PriceH[j] - PriceH[j + 1];
    dn = PriceL[j + 1] - PriceL[j];
    if up > dn and up > 0 then sp = sp + up / Length;
    if dn > up and dn > 0 then sm = sm + dn / Length;
    sr = sr + (MaxList(PriceH[j], PriceC[j + 1]) - MinList(PriceL[j], PriceC[j + 1])) / Length;
  end;
end else begin
  up = PriceH - PriceH[1];
  dn = PriceL[1] - PriceL;
  if up > dn and up > 0 then p = up else p = 0;
  if dn > up and dn > 0 then m = dn else m = 0;
  r = MaxList(PriceH, PriceC[1]) - MinList(PriceL, PriceC[1]);
  sp = sp[1] + (p - sp[1]) / Length;
  sm = sm[1] + (m - sm[1]) / Length;
  sr = sr[1] + (r - sr[1]) / Length;
end;
if sr > 0 then begin
  dp = 100 * sp / sr;
  dm = 100 * sm / sr;
end else begin
  dp = 0;
  dm = 0;
end;
if dp + dm > 0 then dx = 100 * AbsValue(dp - dm) / (dp + dm) else dx = 0;
if CurrentBar <= 1 then ax = dx
else if CurrentBar <= Length then ax = ax[1] + (dx - ax[1]) / CurrentBar
else ax = ax[1] + (dx - ax[1]) / Length;
oDMIPlus = dp;
oDMIMinus = dm;
oDMI = dx;
oADX = ax;
if CurrentBar > Length then oADXR = (ax + ax[Length - 1]) / 2 else oADXR = ax;
oVolty = sr;
DirMovement = 1;

Function: ADX
inputs: Length(numericsimple);
vars: a(0), b(0), c(0), d(0), e(0), f(0);
Value1 = DirMovement(High, Low, Close, Length, a, b, c, d, e, f);
ADX = d;

Function: DMIPlus
inputs: Length(numericsimple);
vars: a(0), b(0), c(0), d(0), e(0), f(0);
Value1 = DirMovement(High, Low, Close, Length, a, b, c, d, e, f);
DMIPlus = a;

Function: DMIMinus
inputs: Length(numericsimple);
vars: a(0), b(0), c(0), d(0), e(0), f(0);
Value1 = DirMovement(High, Low, Close, Length, a, b, c, d, e, f);
DMIMinus = b;

Function: Parabolic
inputs: AfStep(numericsimple);
vars: side(0), af(0), ep(0), sar(0);
Value1 = Low[2];
if CurrentBar <= 1 then begin
  af = AfStep;
  if Close >= Close[1] then begin
    side = 1; ep = MaxList(High, High[1]); sar = MinList(Low, Low[1]);
  end else begin
    side = -1; ep = MinList(Low, Low[1]); sar = MaxList(High, High[1]);
  end;
end else begin
  sar = sar[1] + af[1] * (ep[1] - sar[1]);
  if side[1] = 1 then begin
    sar = MinList(sar, Low[1], Low[2]);
    if Low <= sar then begin
      side = -1; sar = MaxList(ep[1], High); ep = Low; af = AfStep;
    end else if High > ep[1] then begin
      ep = High; af = MinList(af[1] + AfStep, 0.2);
    end;
  end else begin
    sar = MaxList(sar, High[1], High[2]);
    if High >= sar then begin
      side = 1; sar = MinList(ep[1], Low); ep = High; af = AfStep;
    end else if Low < ep[1] then begin
      ep = Low; af = MinList(af[1] + AfStep, 0.2);
    end;
  end;
end;
Parabolic = sar;

Function: PercentR
inputs: Length(numericsimple);
PercentR = FastK(Length);

Function: MidPoint
inputs: Price(numericseries), Length(numericsimple);
MidPoint = (Highest(Price, Length) + Lowest(Price, Length)) / 2;

Function: KeltnerChannel
inputs: Price(numericseries), Length(numericsimple), NumATRs(numericsimple);
KeltnerChannel = Average(Price, Length) + NumATRs * AvgTrueRange(Length);

Function: MoneyFlow
inputs: Length(numericsimple);
vars: up(0), all_(0), j(0), tp(0);
tp = (High + Low + Close) / 3;
up = 0; all_ = 0;
for j = Length - 1 downto 0 begin
  Value1 = (High[j] + Low[j] + Close[j]) / 3;
  Value2 = (High[j + 1] + Low[j + 1] + Close[j + 1]) / 3;
  if Value1 > Value2 then up = up + Value1 * Volume[j];
  if Value1 <> Value2 then all_ = all_ + Value1 * Volume[j];
end;
if all_ > 0 then MoneyFlow = 100 * up / all_ else MoneyFlow = 0;

Function: AccumDist
inputs: AnyVol(numericseries);
if High > Low then AccumDist = AccumDist[1] + (Close - Open) / (High - Low) * AnyVol else AccumDist = AccumDist[1];

Function: OBV
if Close > Close[1] then OBV = OBV[1] + Volume
else if Close < Close[1] then OBV = OBV[1] - Volume
else OBV = OBV[1];

Function: CountIf
inputs: Test(truefalseseries), Length(numericsimple);
vars: j(0), n(0);
n = 0;
for j = Length - 1 downto 0 begin
  if Test[j] then n = n + 1;
end;
CountIf = n;

Function: LinearRegSlope
inputs: Price(numericseries), Length(numericsimple);
LinearRegSlope = LinearRegValue(Price, Length, 0) - LinearRegValue(Price, Length, 1);

Function: LinearRegAngle
inputs: Price(numericseries), Length(numericsimple);
LinearRegAngle = ArcTangent(LinearRegValue(Price, Length, 0) - LinearRegValue(Price, Length, 1));

Function: Correlation
inputs: PriceA(numericseries), PriceB(numericseries), Length(numericsimple);
vars: j(0), ma(0), mb(0), sab(0), saa(0), sbb(0);
ma = Average(PriceA, Length);
mb = Average(PriceB, Length);
sab = 0; saa = 0; sbb = 0;
for j = 0 to Length - 1 begin
  sab = sab + (PriceA[j] - ma) * (PriceB[j] - mb);
  saa = saa + (PriceA[j] - ma) * (PriceA[j] - ma);
  sbb = sbb + (PriceB[j] - mb) * (PriceB[j] - mb);
end;
if saa > 0 and sbb > 0 then Correlation = sab / SquareRoot(saa * sbb) else Correlation = 0;

Function: SwingHigh
inputs: Occur(numericsimple), Price(numericseries), Strength(numericsimple), Length(numericsimple);
vars: j(0), k(0), found(0), good(true), res(0);
res = -1; found = 0;
Value1 = Price[Length - 1 + Strength];
for j = Strength to Length - 1 begin
  if found < Occur then begin
    good = true;
    for k = 1 to Strength begin
      if Price[j - k] >= Price[j] or Price[j + k] > Price[j] then good = false;
    end;
    if good then begin
      found = found + 1;
      if found = Occur then res = Price[j];
    end;
  end;
end;
SwingHigh = res;

Function: SwingLow
inputs: Occur(numericsimple), Price(numericseries), Strength(numericsimple), Length(numericsimple);
vars: j(0), k(0), found(0), good(true), res(0);
res = -1; found = 0;
Value1 = Price[Length - 1 + Strength];
for j = Strength to Length - 1 begin
  if found < Occur then begin
    good = true;
    for k = 1 to Strength begin
      if Price[j - k] <= Price[j] or Price[j + k] < Price[j] then good = false;
    end;
    if good then begin
      found = found + 1;
      if found = Occur then res = Price[j];
    end;
  end;
end;
SwingLow = res;

Function: HighD
inputs: PeriodsAgo(numericsimple);
vars: j(0);
arrays: dv[60](-1);
if CurrentBar <= 1 or Date <> Date[1] then begin
  for j = 60 downto 1 begin dv[j] = dv[j - 1]; end;
  dv[0] = High;
end else dv[0] = MaxList(dv[0], High);
HighD = dv[PeriodsAgo];

Function: LowD
inputs: PeriodsAgo(numericsimple);
vars: j(0);
arrays: dv[60](-1);
if CurrentBar <= 1 or Date <> Date[1] then begin
  for j = 60 downto 1 begin dv[j] = dv[j - 1]; end;
  dv[0] = Low;
end else dv[0] = MinList(dv[0], Low);
LowD = dv[PeriodsAgo];

Function: OpenD
inputs: PeriodsAgo(numericsimple);
vars: j(0);
arrays: dv[60](-1);
if CurrentBar <= 1 or Date <> Date[1] then begin
  for j = 60 downto 1 begin dv[j] = dv[j - 1]; end;
  dv[0] = Open;
end;
OpenD = dv[PeriodsAgo];

Function: CloseD
inputs: PeriodsAgo(numericsimple);
vars: j(0);
arrays: dv[60](-1);
if CurrentBar <= 1 or Date <> Date[1] then begin
  for j = 60 downto 1 begin dv[j] = dv[j - 1]; end;
end;
dv[0] = Close;
CloseD = dv[PeriodsAgo];
"""

# the functions of the session: on a chart of day sessions those of the date
SAME = {"highs": "highd", "lows": "lowd", "opens": "opend", "closes": "closed"}


def sources() -> dict[str, str]:
    """{name in lower case: the function's text}"""
    out = {}
    for part in SOURCE.split("\nFunction: ")[1:]:
        name, _, body = part.partition("\n")
        out[name.strip().lower()] = body
    return out
