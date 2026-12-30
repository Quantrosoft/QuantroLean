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
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using System.Text;

namespace QuantroLean.ZorroShim
{
   /// <summary>The platform's constants, variables and non-indicator functions, written from its published manual. The
   /// translator (tools/LiteC/litec_translate.py) reads the names and types of every line that starts with "public"
   /// here and in Indicators.cs: one declaration per line.</summary>
   public abstract partial class ZorroScript
   {
      // ------------------------------------------------------------------------------------------- constants
      // system flags (set, reset, is)
      public const int DIAG = 1 << 4, ALERT = 1 << 5;       // flags of Verbose, which writes nothing here
      public const long INITRUN = 1L << 0, FIRSTINITRUN = 1L << 1, LOOKBACK = 1L << 2, EXITRUN = 1L << 3, TESTMODE = 1L << 4, TRAINMODE = 1L << 5, TRADEMODE = 1L << 6, RUNNING = 1L << 7;
      public const long TICKS = 1L << 8, PLOTNOW = 1L << 9, LOGFILE = 1L << 10, PARAMETERS = 1L << 11, FACTORS = 1L << 12, RULES = 1L << 13, TESTNOW = 1L << 14, PEEK = 1L << 15;
      public const long PRELOAD = 1L << 16, NOSHIFT = 1L << 17, NFA = 1L << 18, OPENEND = 1L << 19, LEAN = 1L << 20, BINARY = 1L << 21, MARGINLIMIT = 1L << 22, RISKLIMIT = 1L << 23;
      public const long ACCUMULATE = 1L << 24, HEDGING = 1L << 25, SKIP1 = 1L << 26, SKIP2 = 1L << 27, SKIP3 = 1L << 28, ALLCYCLES = 1L << 29, PLOTSTATS = 1L << 30, STEPWISE = 1L << 31;
      public const long LOGMSG = 1L << 32, NOLOCK = 1L << 33, BALANCED = 1L << 34, FIRSTRUN = 1L << 35, COMMONSTART = 1L << 36, NOFLAT = 1L << 37, LEANER = 1L << 38, PLOTLONG = 1L << 39;
      public const long RECALCULATE = 1L << 40, MONTECARLO = 1L << 41, FACTORSONLY = 1L << 42, NOLOGO = 1L << 43, STOPPED = 1L << 44, INTRABAR = 1L << 45, MARGINCALL = 1L << 46, EXE = 1L << 47, SPONSORED = 1L << 48;
      public const long CHANGED = 1L << 49, ASKED = 1L << 50, COMMAND = 1L << 51, SELECTED = 1L << 52, BALANCE = 1L << 53, OFF = 1L << 62;
      // flags of mode variables (setf, resf, isf)
      public const long ASCENT = 1, BRUTE = 2, GENETIC = 4, PEAK = 8, SHAPE = 16, SETFACTORS = 32, TRADES = 64, PRR = 128;
      public const long BR_FLAT = 1, BR_WEEKEND = 2, BR_LEISURE = 4, BR_SLEEP = 8, BR_NOSHIFT = 16, BR_LOCAL = 32, BR_MARKET = 64, BR_LOGOFF = 128;
      public const long TR_GTC = 1, TR_FILLED = 2, TR_PHANTOM = 4, TR_FRC = 8, TR_EXTEND = 16, TR_ANYSTOP = 32, TR_NOSHORT = 64, TR_GAP = 128, TR_MAIN = 256, TR_CMD = 512, TR_OPEN = 1024;
      public const long PL_FINE = 1, PL_FILE = 2, PL_ALL = 4, PL_LONG = 8, PL_DIFF = 16, PL_BENCHMARK = 32, PL_ALLTRADES = 64, PL_ALLEQUITY = 128;
      public const long SV_TRADES = 1, SV_SLIDERS = 2, SV_ALGOVARS = 4, SV_ALGOVARS2 = 8, SV_BARS = 16, SV_STATS = 32, SV_HTML = 64, SV_NEW = 128;
      public const long NEW = 1L << 0, LINE = 1L << 1, BARS = 1L << 2, DOT = 1L << 3, CROSS = 1L << 4, SQUARE = 1L << 5, TRIANGLE = 1L << 6, TRIANGLE2 = 1L << 7, TRIANGLE3 = 1L << 8, TRIANGLE4 = 1L << 9;
      public const long SUM = 1L << 10, AVG = 1L << 11, DEV = 1L << 12, LBL2 = 1L << 13, AXIS2 = 1L << 14, MAIN = 1L << 15, SAME = 1L << 16, LOG = 1L << 17, BAND1 = 1L << 18, BAND2 = 1L << 19, STATS = 1L << 20, MINV = 1L << 21, MAXV = 1L << 22, NUL = 1L << 23, END = 1L << 24, SPLINE = 1L << 25, DISC = 1L << 26, PDIFF = 1L << 27, TRANSP = 0x80000000L;
      public const int NOW = -1000000000, BLACK = 0x111111, WHITE = 0xffffff, RED = 0xff0000, GREEN = 0x00cc00, BLUE = 0x0000ff, GREY = 0x888888, SILVER = 0xcccccc, ORANGE = 0xffaa00, CYAN = 0x00aaff, MAGENTA = 0xff00ff, YELLOW = 0xffff00, DARKGREEN = 0x006600, DARKBLUE = 0x000088, MAROON = 0x880000, OLIVE = 0x888800, PURPLE = 0x880088, LIGHTBLUE = 0xaaaaff;
      public const int MONDAY = 1, TUESDAY = 2, WEDNESDAY = 3, THURSDAY = 4, FRIDAY = 5, SATURDAY = 6, SUNDAY = 7;
      public const int UTC = 0, WET = 100, CET = 101, ET = 102, EST = 102, CST = 103, AEST = 104, AEDT = 104, JST = 9, GMT = 0;
      public const int MAType_SMA = 0, MAType_EMA = 1, MAType_WMA = 2, MAType_DEMA = 3, MAType_TEMA = 4, MAType_TRIMA = 5, MAType_KAMA = 6, MAType_MAMA = 7, MAType_T3 = 8, MAType_HMA = 9, MAType_ZMA = 10, MAType_Median = 11;
      public const int FROM_AV = 1, FROM_YAHOO = 2, FROM_STOOQ = 3, FROM_QUANDL = 4, FROM_GOOGLE = 5, FROM_IEX = 6, FROM_TIINGO = 7, FROM_COT = 8, FROM_CRYPTOCOMPARE = 9, FROM_FILE = 1024, UNADJUSTED = 2048;
      public const int FOREX = 1, INDEX = 2, CMDTY = 3, STOCK = 4, CRYPTO = 5, FUTURE = 6, TO_LOG = 1, TO_FILE = 2, TO_WINDOW = 3, TO_ANY = 4, TO_DIAG = 5, TO_ALERT = 6, TO_HTML = 7, TO_OUT = 8, TO_CSV = 9, TO_TITLE = 10, TO_INFO = 11, TO_PANEL = 12;
      public const int SET_PATCH = 1, SET_DIAGNOSTICS = 2, SET_ORDERTEXT = 3, SET_ORDERTYPE = 4, SET_PRICETYPE = 5, SET_LOTS = 6, SET_SYMBOL = 7, SET_COMBO_LEGS = 8, SET_MAGIC = 9, SET_WAIT = 10, SET_SLIPPAGE = 11, SET_LIMIT = 12, SET_DELAY = 13, SET_VOLTYPE = 14, SET_AMOUNT = 15, SET_BWINDOW = 16, SET_CCY = 17, SET_LEVERAGE = 18;
      public const int GET_POSITION = 101, GET_AVGENTRY = 102, GET_OPTIONS = 103, GET_FUTURES = 104, GET_FOP = 105, GET_UNDERLYING = 106, GET_TIME = 107, GET_TRADES = 108, GET_ORDERS = 109, GET_PRICE = 110, GET_VOLUME = 111, GET_BROKERZONE = 112, GET_MAXREQUESTS = 113, GET_COMPLIANCE = 114, GET_DELAY = 115, GET_WAIT = 116, GET_LOCK = 117, GET_MAXTICKS = 118, GET_SERVERSTATE = 119, DO_CANCEL = 120, DO_EXERCISE = 121;
      public const int VALLEY = 16, PARABOLIC = 1024;              // predict(), with CROSSOVER and PEAK
      public const int CROSSOVER = 1, PERCEPTRON = 1, DTREE = 2, PATTERN = 4, NEURAL = 8, SIGNALS = 16, FAST = 32, FUZZY = 64, MULTILAYER = 128, RETURNS = 256, SHUFFLE = 512;
      public const int NAMESIZE = 16, NAMESIZE2 = 64, ASSETS = 512, TREND = 1, SHARPE = 2, NOPRICE = 4, CURVE = 8, INVERT = 16, RECIPROCAL = 32, SHUFFLEP = 64, BOOTSTRAP = 128;
      public const double PI = Math.PI, NIL = 0;
      public const string YMD = "%Y%m%d", HMS = "%H:%M:%S", HM = "%H:%M", YMDHMS = "%y%m%d %H:%M:%S";

      private long Z_Flags = 1L << 4;      // TESTMODE
      private bool Z_Is(long flags) => (Z_Flags & flags) != 0;

      public void set(params long[] f) { foreach (var x in f) { if ((x & OFF) != 0) Z_Flags &= ~x; else Z_Flags |= x; } }
      public void reset(params long[] f) { foreach (var x in f) Z_Flags &= ~x; }
      public bool @is(long f) => Z_Is(f);
      public bool mode(long f) => Z_Is(f);
      public bool isf(long v, long f) => (v & f) != 0;

      // ------------------------------------------------------------------------------------------- bars and simulation
      public double BarPeriod = 60, BarOffset = -1, TickTime = 100, TockTime = 60000, TickFix, StartDate, EndDate, NumYears, UpdateDays, TimeFrameD;
      public int Bar = -1, TimeFrame = 1, FrameOffset, BarZone, UnstablePeriod = 40, StartWeek = 72300, EndWeek = 52000, StartMarket = 930, EndMarket = 1600, Weekend = 1, AssetZone, LogZone, MaxBars, GapDays;
      private int Z_LookBack = 80;
      private bool Z_LookBackSet;
      public int LookBack { get => Z_LookBack; set { if (Z_Is(INITRUN)) { Z_LookBack = Math.Max(0, value); Z_LookBackSet = true; } } }
      public int NumBars => Bar + 1;
      private DateTime Z_LastDay;
      public int Day;       // the trading days since the lookback period; days without a bar are not counted
      public int FirstBar => 0;
      public int StartBar => LookBack;
      public int BarMode = 2, TradeMode, PlotMode, SaveMode, TrainMode;
      public int NumWFOCycles, NumOptCycles, NumSampleCycles, NumTotalCycles, NumTrainCycles, NumCores, SelectWFO, WFOCycle, WFOPeriod, WFOBar, TotalCycle = 1, OptCycle, SampleCycle = 1, TrainCycle, StepCycle, ParCycle, Core, DataSlope, DataSkip, DataSplit, DataHorizon, InOutSample, Detrend, Verbose, LogNumber, MaxRequests, SelectSampleCycle, ReTrain, ReTrade, Recalculate, MonteCarlo, Confidence, StepNext = 1, Command0, ExitCode, Itor1, Itor2, NumLoops1, NumLoops2, TrainTime;
      public bool Train => false;
      public bool Test => true;
      public bool Live => false;
      public bool Trade0 => false;
      public bool Init => Z_Is(INITRUN);
      public int Mode => 1;
      public string Script => "script";
      public string Broker => "";
      public string Account => "";
      public string Algo { get => Z_Algo; set => Z_Algo = value ?? ""; }
      public string Asset => Z_A.Name;
      /// <summary>The broker's name of the asset in the asset list; without a broker the asset's own name.</summary>
      public string Symbol { get => Z_A.Symbol ?? Z_A.Name; set => Z_A.Symbol = value; }
      public string AssetPrev, AssetBox, AssetList, AssetStr, History, LogFile, SymbolTrade, SymbolLive, SymbolHist, Curves, PlotText, Loop1, Loop2, AssetGroup, ScriptFolder = "";
      public Ptr<double> Var = new Ptr<double>(16);
      public readonly Ptr<int> ColorBars = new Ptr<int>(8);
      public readonly Ptr<int> Command = new Ptr<int>(4);   // the numbers of the command line (-i), none here
      public Ptr<double> AssetVar => Z_A.AssetVar;
      private readonly Dictionary<(string, string), Ptr<double>> Z_AlgoVars = new Dictionary<(string, string), Ptr<double>>();
      public Ptr<double> AlgoVar { get { var k = (Z_A.Name, Z_Algo); if (!Z_AlgoVars.TryGetValue(k, out var v)) Z_AlgoVars[k] = v = new Ptr<double>(16); return v; } }
      public Ptr<string> Assets { get { var a = Z_AssetsOfList(); var p = new Ptr<string>(a.Length + 1); for (var i = 0; i < a.Length; i++) p[i] = a[i]; return p; } }
      public Ptr<string> Algos { get { var n = Z_Algos.Count; var p = new Ptr<string>(n + 1); for (var i = 0; i < n; i++) p[i] = Z_Algos[i]; return p; } }
      public int NumAssetsUsed => Z_AssetNames.Count;
      public int NumAssetsListed => Z_AssetNames.Count;

      // plot settings: no effect
      public double PlotScale, PlotBars, PlotWidth, PlotHeight1, PlotHeight2, PlotPeriod, PlotDate, PlotStat, PlotLabels, PlotGroup;
      public int ColorUp, ColorDn, ColorWin, ColorLoss, ColorEquity, ColorDD, ColorPlot, ColorPanel, ColorTicks, LineWidth;

      // ------------------------------------------------------------------------------------------- asset and trade parameters
      public double PIP { get => Z_A.Pip; set => Z_A.Pip = value; }
      public double PIPCost { get => Z_PipCost(Z_A); set => Z_A.PipCostSet = value; }
      public double MarginCost { get => Z_MarginCost(Z_A); set => Z_A.MarginCostSet = value; }
      public double LotAmount { get => Z_A.LotAmount; set => Z_A.LotAmount = value > 0 ? value : Z_A.LotAmount; }
      public double Leverage { get => Z_A.Leverage; set => Z_A.Leverage = value > 0 ? value : Z_A.Leverage; }
      public double Spread { get => Z_A.Spread; set => Z_Notes.Add("the script sets Spread: the spread of the data is used"); }
      public double AskPrice => Z_A.Ask;
      public double BidPrice => Z_A.Bid;
      public double Commission { get => Z_A.Commission; set => Z_A.Commission = value; }
      public double RollLong { get => Z_A.RollLong; set => Z_A.RollLong = value; }
      public double RollShort { get => Z_A.RollShort; set => Z_A.RollShort = value; }
      public double Interest;      // percent a year on the margin loan: like the swap not part of the run
      public double Slippage { get => Z_A.Slippage; set => Z_A.Slippage = value; }
      public double Penalty { get => Z_A.Penalty; set => Z_A.Penalty = value; }
      public double Stop { get => Z_A.Stop; set => Z_A.Stop = value; }
      public double TakeProfit { get => Z_A.TakeProfit; set => Z_A.TakeProfit = value; }
      public double Trail { get => Z_A.Trail; set => Z_A.Trail = value; }
      public double Entry { get => Z_A.Entry; set => Z_A.Entry = value; }
      public double TrailSlope { get => Z_A.TrailSlope; set => Z_A.TrailSlope = value; }
      public double TrailLock { get => Z_A.TrailLock; set => Z_A.TrailLock = value; }
      public double TrailStep { get => Z_A.TrailStep; set => Z_A.TrailStep = value; }
      public double TrailSpeed { get => Z_A.TrailSpeed; set => Z_A.TrailSpeed = value; }
      public double StopFactor = 1, StopPool, Limit, OrderLimit, OrderDelay, OrderDuration, Capital, Margin = 1e-8, Risk, Amount, Multiplier = 1, LotOffset, WinPayout, LossPayout, Outlier, PriceOffset, PriceJump, ScholzBrake;
      public int Lots = 1, LotLimit = 1000000000, LifeTime, ExitTime, EntryTime = 1, EntryDelay, WaitTime, MaxLong, MaxShort, MaxTrades, Hedge = 1, Fill = 1, TradesPerBar = 1, MinutesPerDay = 1440;
      public double OptimalF => 1;
      public double OptimalFLong => 1;
      public double OptimalFShort => 1;

      // ------------------------------------------------------------------------------------------- account and statistics
      private double Z_WinAdd, Z_LossAdd;
      private IEnumerable<Trade> Z_Component(bool isLong) => Z_Live.Where(t => t.Asset == Z_A && t.Algo == Z_Algo && t.Long == isLong);
      private int Z_CountOpen(bool isLong) { var n = 0; foreach (var t in Z_Live) if (t.Open && t.Long == isLong && t.Asset == Z_A && t.Algo == Z_Algo) n++; return n; }
      private int Z_CountPending(bool isLong) { var n = 0; foreach (var t in Z_Live) if (t.Pending && t.Long == isLong && t.Asset == Z_A && t.Algo == Z_Algo) n++; return n; }
      private double Z_OpenOf(bool isLong) { double s = 0; foreach (var t in Z_Live) if (t.Open && t.Long == isLong && t.Asset == Z_A && t.Algo == Z_Algo) s += Z_OpenProfit(t); return s; }
      private Tally Z_L => Z_TallyOf(Z_A.Name, Z_Algo, true);
      private Tally Z_S => Z_TallyOf(Z_A.Name, Z_Algo, false);

      public double WinTotal { get => Z_All.Win + Z_WinAdd; set => Z_WinAdd = value - Z_All.Win; }
      public double LossTotal { get => Z_All.Loss + Z_LossAdd; set => Z_LossAdd = value - Z_All.Loss; }
      public double Balance => Math.Max(0, Capital) + WinTotal - LossTotal;
      public double TradeVal { get { double s = 0; foreach (var t in Z_Live) s += Z_OpenProfit(t); return s; } }
      public double Equity => Balance + TradeVal;
      public double EquityLong => Z_L.Win - Z_L.Loss + Z_OpenOf(true);
      public double EquityShort => Z_S.Win - Z_S.Loss + Z_OpenOf(false);
      public double MarginTotal { get { double s = 0; foreach (var t in Z_Live) if (t.Open) s += t.Margin; return s; } }
      public double MarginVal => MarginTotal;
      public double MarginMax => Z_MarginMax;
      public double RiskTotal { get { double s = 0; foreach (var t in Z_Live) if (t.Open) s += t.Risk; return s; } }
      public double DrawDownMax => Z_MaxDrawdown;
      public double ProfitClosed => Z_L.Win - Z_L.Loss + Z_S.Win - Z_S.Loss;
      public double ProfitOpen => Z_OpenOf(true) + Z_OpenOf(false);
      public double ProfitTotal => WinTotal - LossTotal + TradeVal;
      public double WinLong => Z_L.Win;
      public double WinShort => Z_S.Win;
      public double LossLong => Z_L.Loss;
      public double LossShort => Z_S.Loss;
      public double WinMaxLong => Z_L.MaxWin;
      public double WinMaxShort => Z_S.MaxWin;
      public double WinMaxTotal => Z_All.MaxWin;
      public double LossMaxLong => Z_L.MaxLoss;
      public double LossMaxShort => Z_S.MaxLoss;
      public double LossMaxTotal => Z_All.MaxLoss;
      private double Z_OpenPart(bool isLong, int sign) { double s = 0; foreach (var t in Z_Live) if (t.Open && t.Long == isLong && t.Asset == Z_A && t.Algo == Z_Algo) s += Math.Max(0, sign * Z_OpenProfit(t)); return s; }
      public double WinValLong => Z_OpenPart(true, 1);
      public double WinValShort => Z_OpenPart(false, 1);
      public double LossValLong => Z_OpenPart(true, -1);
      public double LossValShort => Z_OpenPart(false, -1);
      public double WinValTotal { get { double s = 0; foreach (var t in Z_Live) s += Math.Max(0, Z_OpenProfit(t)); return s; } }
      public double LossValTotal { get { double s = 0; foreach (var t in Z_Live) s += Math.Max(0, -Z_OpenProfit(t)); return s; } }
      public int NumOpenLong => Z_CountOpen(true);
      public int NumOpenShort => Z_CountOpen(false);
      public int NumOpenTotal { get { var n = 0; foreach (var t in Z_Live) if (t.Open) n++; return n; } }
      public int NumPendingLong => Z_CountPending(true);
      public int NumPendingShort => Z_CountPending(false);
      public int NumPendingTotal { get { var n = 0; foreach (var t in Z_Live) if (t.Pending) n++; return n; } }
      public int NumWinLong => Z_L.Wins;
      public int NumWinShort => Z_S.Wins;
      public int NumWinTotal => Z_All.Wins;
      public int NumLossLong => Z_L.Losses;
      public int NumLossShort => Z_S.Losses;
      public int NumLossTotal => Z_All.Losses;
      public int NumLongTotal => Z_AllLong.Wins + Z_AllLong.Losses;
      public int NumShortTotal => Z_AllShort.Wins + Z_AllShort.Losses;
      public int NumTradesTotal => Z_All.Wins + Z_All.Losses;
      public int NumTrades => Z_TradeId;
      public int LossStreakLong => Z_L.LossStreak;
      public int LossStreakShort => Z_S.LossStreak;
      public int LossStreakTotal => Z_All.LossStreak;
      public int WinStreakLong => Z_L.WinStreak;
      public int WinStreakShort => Z_S.WinStreak;
      public int WinStreakTotal => Z_All.WinStreak;
      public int LossMaxStreakTotal => Z_All.MaxLossStreak;
      public int WinMaxStreakTotal => Z_All.MaxWinStreak;

      // ------------------------------------------------------------------------------------------- the current trade
      public Trade ThisTrade;
      private Trade Z_T => ThisTrade ?? Z_LastTrade();
      /// <summary>[TRADE-VAR] The manual gives a trade variable outside a trade function or a trade loop no meaning; scripts that
      /// read one there mean the last trade of the asset and algo. That is what they get, before the first trade an empty one,
      /// and the run carries a note.</summary>
      private Trade Z_LastTrade()
      {
         Z_Notes.Add("a trade variable is read outside a trade loop: it gives the last trade of the asset and algo");
         Trade last = null;
         foreach (var t in Z_Live)
            if (t.Asset == Z_A && t.Algo == Z_Algo && (last == null || t.nID > last.nID)) last = t;
         if (last != null) return last;
         for (var i = Z_Done.Count - 1; i >= 0; i--)
            if (Z_Done[i].Asset == Z_A && Z_Done[i].Algo == Z_Algo) return Z_Done[i];
         return new Trade { Asset = Z_A, Algo = Z_Algo };
      }
      public int TradeID => Z_T.nID;
      public string TradeAlgo => Z_T.Algo;
      public string TradeAsset => Z_T.Asset.Name;
      public bool TradeIsLong => Z_T.Long;
      public bool TradeIsShort => !Z_T.Long;
      public bool TradeIsOpen => Z_T.Open;
      public bool TradeIsClosed => Z_T.Closed;
      public bool TradeIsPending => Z_T.Pending;
      public bool TradeIsMissed => Z_T.Missed;
      public bool TradeIsUnfilled => Z_T.Pending;
      // [TMF-EVENTS] in a trade management function: the limit was hit and the trade opens or closes next; elsewhere the
      // reason a closed trade ended
      public bool TradeIsEntry => Z_T.Event == 1;
      public bool TradeIsStop => Z_TmfDepth > 0 ? Z_T.Event == 2 : Z_T.Closed && Z_T.ExitReason == 1;
      public bool TradeIsProfit => Z_TmfDepth > 0 ? Z_T.Event == 3 : Z_T.Closed && Z_T.ExitReason == 2;
      public bool TradeIsPhantom => false;
      public bool TradeIsPool => false;
      public double TradeDir => Z_T.Direction;
      public int TradeLots => Z_T.Lots;
      public int TradeLotsTarget { get => Z_T.LotsTarget; set { var t = Z_T; if (t.Open && value < t.Lots) { if (value <= 0) Z_ExitNow(t, 0, 6); else Z_ExitNow(t, t.Lots - value, 6); } } }
      public double TradeUnits => Z_T.Units;
      public double TradePIP => Z_T.Asset.Pip;
      public double TradePIPCost => Z_PipCost(Z_T.Asset);
      public double TradePriceOpen { get => Z_T.PriceOpen; set => Z_T.PriceOpen = value; }
      public double TradeFill => Z_T.FillOpen;
      public double TradePriceClose => Z_T.Closed ? Z_T.PriceClose : Z_T.Asset.Ask;
      public double TradeResult => Z_T.Closed ? Z_T.Result : Z_OpenProfit(Z_T);
      public double TradeProfit => Z_T.Closed ? Z_T.Result : Z_OpenProfit(Z_T);
      public double TradeRoll => 0;
      public double TradeCommission { get => 0; set { } }
      public double TradeMFE => Math.Max(0, Z_T.Long ? Z_T.MaxAsk - Z_T.PriceOpen : Z_T.PriceOpen - Z_T.MinAsk);
      public double TradeMAE => Math.Max(0, Z_T.Long ? Z_T.PriceOpen - Z_T.MinAsk : Z_T.MaxAsk - Z_T.PriceOpen);
      public double TradeEntryLimit { get => Z_T.EntryLevel; set => Z_T.EntryLevel = value; }
      public double TradeStopLimit { get => Z_T.StopLimit; set { var t = Z_T; t.StopLimit = value; if (t.StopStart == 0) t.StopStart = value; } }
      public double TradeStopDiff => Z_T.StopDistance;
      public double TradeProfitLimit { get => Z_T.ProfitLimit; set => Z_T.ProfitLimit = value; }
      public double TradeTrailLimit { get => Z_T.TrailLimit; set => Z_T.TrailLimit = value; }
      public double TradeTrailSlope { get => Z_T.TrailSlope; set => Z_T.TrailSlope = value; }
      public double TradeTrailLock { get => Z_T.TrailLock; set => Z_T.TrailLock = value; }
      public double TradeTrailStep { get => Z_T.TrailStep; set => Z_T.TrailStep = value; }
      public double TradeExitLimit { get => Z_T.ExitLevel; set => Z_T.ExitLevel = value; }
      public double TradeDate => Z_T.TimeOpen.ToOADate();
      public double TradeExitDate => Z_T.TimeClose.ToOADate();
      public double TradeTime => ((Z_T.Closed ? Z_T.TimeClose : Z_NowUtc) - Z_T.TimeOpen).TotalMinutes;
      public int TradeBars => (Z_T.Closed ? Z_T.BarClose : Bar) - Z_T.BarOpen;
      public int TradeBarOpen => Z_T.BarOpen;
      public int TradeBarClose => Z_T.BarClose;
      public int TradeLife { get => Z_T.Life; set => Z_T.Life = value; }
      public Ptr<double> TradeVar => Z_T.TradeVar;
      public Ptr<int> TradeInt => Z_T.TradeInt;

      /// <summary>The trades a for(..._trades) loop visits (a snapshot: the loop may open and close trades).</summary>
      public IEnumerable<Trade> Z_Loop(string kind)
      {
         List<Trade> list;
         switch (kind)
         {
            case "open_trades": list = Z_Live.ToList(); break;
            case "current_trades": list = Z_Live.Where(t => t.Asset == Z_A && t.Algo == Z_Algo).ToList(); break;
            case "last_trades": list = Z_Done.Concat(Z_Live).Where(t => t.Asset == Z_A && t.Algo == Z_Algo).Reverse().ToList(); break;
            case "closed_trades": case "past_trades": list = Z_Done.Where(t => kind == "closed_trades" || (t.Asset == Z_A && t.Algo == Z_Algo)).Reverse().ToList(); break;
            case "all_trades": list = Z_Done.Concat(Z_Live).ToList(); break;
            default: throw new ZorroScriptException("unknown trade loop " + kind);
         }
         var saved = ThisTrade;
         foreach (var t in list) { ThisTrade = t; yield return t; }
         ThisTrade = saved;
      }

      // ------------------------------------------------------------------------------------------- trading
      public Trade enterLong(double lots = 0, double entry = 0, double stop = 0, double takeProfit = 0, double trail = 0, double trailSlope = 0, double trailLock = 0, double trailStep = 0) => Z_Enter(true, lots, entry, stop, takeProfit, trail, trailSlope, trailLock, trailStep, null, null);
      public Trade enterShort(double lots = 0, double entry = 0, double stop = 0, double takeProfit = 0, double trail = 0, double trailSlope = 0, double trailLock = 0, double trailStep = 0) => Z_Enter(false, lots, entry, stop, takeProfit, trail, trailSlope, trailLock, trailStep, null, null);
      public Trade enterLong(Tmf f, params double[] v) => Z_Enter(true, 0, 0, 0, 0, 0, 0, 0, 0, f, Z_Eight(v));
      public Trade enterShort(Tmf f, params double[] v) => Z_Enter(false, 0, 0, 0, 0, 0, 0, 0, 0, f, Z_Eight(v));
      private static double[] Z_Eight(double[] v) { var a = new double[Math.Max(8, v.Length)]; Array.Copy(v, a, v.Length); return a; }
      public Trade reverseLong(int maxTrades = 1, Tmf f = null, params double[] v) => Z_Reverse(true, maxTrades, f, v);
      public Trade reverseShort(int maxTrades = 1, Tmf f = null, params double[] v) => Z_Reverse(false, maxTrades, f, v);
      private Trade Z_Reverse(bool isLong, int n, Tmf f, double[] v)
      {
         var (l, s) = (MaxLong, MaxShort);
         if (isLong) MaxLong = Math.Max(1, n); else MaxShort = Math.Max(1, n);
         try { return Z_Enter(isLong, 0, 0, 0, 0, 0, 0, 0, 0, f, f == null ? null : Z_Eight(v)); }
         finally { MaxLong = l; MaxShort = s; }
      }
      public int exitLong(string filter = null, double price = 0, int lots = 0) => Z_ExitAll(true, filter, price, lots);
      public int exitShort(string filter = null, double price = 0, int lots = 0) => Z_ExitAll(false, filter, price, lots);
      private int Z_ExitAll(bool isLong, string filter, double price, int lots)
      {
         if (Z_Is(INITRUN) || Bar < 0) return 0;
         if (Z_InRun && !Z_FrameEnds()) return 0;
         var n = 0;
         foreach (var t in Z_Live.Where(x => x.Long == isLong).ToArray())
         {
            var match = string.IsNullOrEmpty(filter) ? t.Asset == Z_A && t.Algo == Z_Algo
               : filter == "**" || (filter == "*" ? t.Asset == Z_A
               : string.Equals(filter, t.Asset.Name, StringComparison.OrdinalIgnoreCase) || (filter == t.Algo && t.Asset == Z_A));
            if (match) n += Z_ExitOne(t, price, lots);
         }
         return n;
      }
      private int Z_ExitOne(Trade t, double price, int lots)
      {
         if (price == 0) { var k = t.Pending ? 0 : lots > 0 ? Math.Min(lots, t.Lots) : t.Lots; Z_ExitNow(t, lots, 3); return k; }
         if (!t.Open) return 0;
         // an exit level replaces the stop (positive) or the target (negative)
         var ask = t.Asset.Ask;
         if (price > 0) t.StopLimit = Z_IsDistance(price, ask) ? ask - t.Direction * price : price;
         else t.ProfitLimit = Z_IsDistance(price, ask) ? ask - t.Direction * price : -price;
         return t.Lots;
      }
      public int exitTrade(Trade t, double price = 0, int lots = 0) => t == null ? 0 : Z_ExitOne(t, price, lots);
      /// <summary>[TRADE-ID] a trade kept in an int variable: its number, and the trade of a number.</summary>
      public static int Z_IdOf(Trade t) => t == null ? 0 : t.nID;
      public Trade Z_TradeOf(int id) { foreach (var t in Z_Loop("all_trades")) if (t.nID == id) return t; return null; }
      /// <summary>The name of a trade: algo, side, asset.</summary>
      public string strtr(Trade t) => t == null ? "" : $"[{t.Asset.Name}:{t.Algo}:{(t.Long ? "L" : "S")}{t.nID}]";
      public int cancelTrade(Trade t) { if (t != null && t.Pending) Z_ExitNow(t, 0, 3); return 1; }
      public Trade tradeUpdate(Trade t) => t;

      // ------------------------------------------------------------------------------------------- assets, algos, loops
      private readonly Dictionary<int, (int Index, int Level)> Z_Loops = new Dictionary<int, (int, int)>();

      public bool asset(string name)
      {
         if (string.IsNullOrEmpty(name)) return false;
         AssetPrev = Z_A.Name;
         return Z_Select(name);
      }
      public bool assetAdd(string name, params object[] more) { var (a, prev) = (Z_A, AssetPrev); var ok = Z_Select(name, true); if (!ok) return false; Z_A = a; AssetPrev = prev; if (a.Name == "") Z_A = Z_FirstAsset; return true; }
      public bool assetSelect(string name) => asset(name);
      public int assetHistory(string name, params object[] more) => 1;
      public int assetList(string name = null, params object[] more) { if (!string.IsNullOrEmpty(name)) AssetList = name; return 1; }

      /// <summary>[ASSET-LIST] The platform's default asset list; a script's own list file is not there: the script may name it
      /// as long as it selects its assets itself, but cannot loop over it.</summary>
      private static readonly string[] s_assetsFix =
      {
         "AUD/USD", "EUR/CHF", "EUR/USD", "GBP/USD", "GER30", "NAS100", "SPX500", "UK100", "US30", "USD/CAD", "USD/CHF", "USD/JPY", "XAG/USD", "XAU/USD",
      };
      private string[] Z_WithData(string[] list)
      {
         var have = new List<string>();
         foreach (var a in list)
            if (Z_Assets.ContainsKey(a) || Z_Resolve(a) != null) have.Add(a);
            else if (!Z_MissingAssets.Contains(a)) Z_MissingAssets.Add(a);
         return have.ToArray();
      }
      private string[] Z_AssetsOfList()
      {
         var name = System.IO.Path.GetFileNameWithoutExtension((AssetList ?? "").Replace((char)92, '/')).ToUpperInvariant();
         if (Z_Lists.TryGetValue(name, out var own)) return Z_WithData(own);
         if (name.Length == 0 || name.StartsWith("ASSETSFIX", StringComparison.Ordinal) || name.StartsWith("ASSETSOANDA", StringComparison.Ordinal)
             || name.StartsWith("ASSETSFXCM", StringComparison.Ordinal) || name.StartsWith("OANDA", StringComparison.Ordinal))
            return Z_WithData(s_assetsFix);
         throw new ZorroScriptException($"[ZHOST][NO-DATA] no asset list {AssetList}: the script loops over the assets of its own list file");
      }
      /// <summary>Currency strength: ccySet adds a value to the pair's currency and takes it from the counter currency;
      /// the strength is the mean over the pairs that hold the currency, of a pair the difference of its two.</summary>
      private readonly Dictionary<string, (double Sum, int N)> Z_Ccy = new();
      private readonly List<string> Z_CcyPairs = new();
      private void Z_CcyAdd(string c, double v) { Z_Ccy.TryGetValue(c, out var x); Z_Ccy[c] = (x.Sum + v, x.N + 1); }
      public void ccyReset() { Z_Ccy.Clear(); Z_CcyPairs.Clear(); }
      public void ccySet(double strength)
      {
         var a = Asset;
         if (a == null || a.Length != 7) return;       // no currency pair
         Z_CcyAdd(a.Substring(0, 3), strength);
         Z_CcyAdd(a.Substring(4), -strength);
         if (!Z_CcyPairs.Contains(a)) Z_CcyPairs.Add(a);
      }
      public double ccyStrength(string currency)
      {
         if (currency == null) return 0;
         if (currency.Length == 7) return ccyStrength(currency.Substring(0, 3)) - ccyStrength(currency.Substring(4));
         return Z_Ccy.TryGetValue(currency, out var x) ? x.Sum / x.N : 0;
      }
      public string ccyMax() => Z_CcyPairs.Count == 0 ? "" : Z_CcyPairs.MaxBy(ccyStrength);
      public string ccyMin() => Z_CcyPairs.Count == 0 ? "" : Z_CcyPairs.MinBy(ccyStrength);
      public int assetType(string name) => name == null ? 0 : name.StartsWith("XA") || name.StartsWith("GOLD") || name.StartsWith("SILVER") ? CMDTY : name.StartsWith("BTC") || name.StartsWith("ETH") ? CRYPTO : name.Contains('/') ? FOREX : name.Any(char.IsDigit) ? INDEX : STOCK;
      public string algo(string name)
      {
         if (name == null) return null;
         Z_Algo = name;
         if (!Z_Algos.Contains(name)) Z_Algos.Add(name);
         return name;
      }

      /// <summary>loop(...): the next of its values per call, null after the last. The site is the number the translator
      /// gave the call; assets = the names go straight into asset(), those without data are left out.</summary>
      public string Z_LoopNext(int site, bool assets, params string[] names)
      {
         Z_Loops.TryGetValue(site, out var state);
         if (state.Index == 0)
         {
            var level = 1;
            foreach (var s in Z_Loops) if (s.Key != site && s.Value.Index > 0) level = 2;
            state = (0, level);
         }
         var i = state.Index;
         while (i < names.Length && names[i] != null && assets && !Z_HasData(names[i])) i++;
         if (i >= names.Length || names[i] == null) { Z_Loops[site] = (0, 0); return null; }
         Z_Loops[site] = (i + 1, state.Level);
         if (state.Level == 1) { Loop1 = names[i]; Itor1 = i; NumLoops1 = names.Length; }
         else { Loop2 = names[i]; Itor2 = i; NumLoops2 = names.Length; }
         return names[i];
      }
      public string Z_LoopNext(int site, bool assets, Ptr<string> names) => Z_LoopNext(site, assets, names.IsNull ? Array.Empty<string>() : names.A.Skip(names.O).ToArray());
      public double Z_LoopNumber(int site, params double[] values)
      {
         Z_Loops.TryGetValue(site, out var state);
         if (state.Index >= values.Length) { Z_Loops[site] = (0, 0); return 0; }
         Z_Loops[site] = (state.Index + 1, 1);
         return values[state.Index];
      }
      private bool Z_HasData(string name)
      {
         if (Z_Assets.ContainsKey(name)) return true;
         if (Z_MissingAssets.Contains(name)) return false;
         if (Z_Resolve(name) != null) return true;
         Z_MissingAssets.Add(name);
         return false;
      }

      public double optimize(double value, double min = 0, double max = 0, double step = 0, double bias = 0) => value;
      public double optimize(string name, double value, double min = 0, double max = 0, double step = 0, double bias = 0) => value;
      public double slider(int number, double value = 0, double min = 0, double max = 0, string name = null, string tip = null) => value;

      // ------------------------------------------------------------------------------------------- prices
      public double price(int offset = 0) => Z_Price(Z_A.M, offset, 4);
      public double priceO(int offset = 0) => Z_Price(Z_A.O, offset, 0);
      public double priceH(int offset = 0) => Z_Price(Z_A.H, offset, 1);
      public double priceL(int offset = 0) => Z_Price(Z_A.L, offset, 2);
      public double priceC(int offset = 0) => offset == 0 ? Z_A.Ask : Z_Price(Z_A.C, offset, 3);
      public double priceOpen(int offset = 0) => priceO(offset);
      public double priceHigh(int offset = 0) => priceH(offset);
      public double priceLow(int offset = 0) => priceL(offset);
      public double priceClose(int offset = 0) => priceC(offset);
      public double priceReal(int offset = 0) => priceC(offset);
      public double marketVol(int offset = 0) => Z_Price(Z_A.Vol, offset, 5) / Math.Max(1, Z_BarMinutes * Math.Max(1, TimeFrame));
      public double marketVal(int offset = 0) => Z_Price(Z_A.S, offset, 4);
      public Ptr<double> seriesO(int unused = 0) => Z_Temp(i => priceO(i));
      public Ptr<double> seriesH(int unused = 0) => Z_Temp(i => priceH(i));
      public Ptr<double> seriesL(int unused = 0) => Z_Temp(i => priceL(i));
      public Ptr<double> seriesC(int unused = 0) => Z_Temp(i => priceC(i));
      private Ptr<double> Z_Temp(Func<int, double> at)
      {
         var n = Math.Max(2, Z_Is(INITRUN) ? Math.Max(1000, LookBack) : Z_SeriesLen);
         var p = new Ptr<double>(n);
         for (var i = 0; i < n; i++) p.A[i] = at(i);
         return p;
      }

      // ------------------------------------------------------------------------------------------- series
      private sealed class SeriesData { public double[] A; public int O, L; public bool Static, Ended; }
      private readonly List<SeriesData> Z_SeriesList = new List<SeriesData>();
      private int Z_SeriesN;
      private bool Z_NotFinite;

      public Ptr<double> series(double value = 0, int length = 0) => Z_Series(value, length);

      private Ptr<double> Z_Series(double value, int length)
      {
         var n = length == 0 ? Z_SeriesLen : Math.Abs(length);
         var index = Z_SeriesN++;
         if (Z_Is(INITRUN) || Z_Probing)
         {
            // [LOOKBACK] the initial run has no prices: a temporary array, long enough for what the script reads
            var t = new Ptr<double>(Math.Max(n, Math.Max(LookBack, 1000)));
            if (value != 0) Array.Fill(t.A, value);
            return t;
         }
         if (!Z_InRun) throw new ZorroScriptException("series() is called outside of run()");
         if (!double.IsFinite(value) && !Z_NotFinite)
         {
            Z_NotFinite = true;                        // a recursive filter keeps it for good: the result has to be looked at
            Z_Notes.Add($"a series gets {value} at bar {Bar} ({Z_A.Name}), call {index + 1} of the run");
         }
         if (index == Z_SeriesList.Count)
         {
            var cap = n + Math.Max(16, Math.Min(n, 4096));
            var s = new SeriesData { A = new double[cap], O = cap - n, L = n, Static = length < 0, Ended = Z_FrameEnds() };
            Array.Fill(s.A, value, s.O, n);
            Z_SeriesList.Add(s);
            return new Ptr<double>(s.A, s.O);
         }
         var d = Z_SeriesList[index];
         if (d.L != n || d.Static != length < 0)
            throw new ZorroScriptException($"inconsistent series calls: call {index + 1} of the run has length {n}, before {d.L}");
         if (d.Static) return new Ptr<double>(d.A, d.O);
         if (d.Ended && !Z_Is(NOSHIFT))
         {
            if (d.O == 0)
            {
               var top = d.A.Length - n;
               Array.Copy(d.A, 0, d.A, top + 1, n - 1);
               d.O = top;
            }
            else d.O--;
         }
         d.Ended = Z_FrameEnds();
         d.A[d.O] = value;
         return new Ptr<double>(d.A, d.O);
      }

      private void Z_CheckSeriesCount()
      {
         if (Z_SeriesList.Count > 0 && Z_SeriesN != Z_SeriesList.Count && Z_SeriesN != 0)
            Z_Notes.Add("the number of series calls varies from run to run");
      }

      /// <summary>An indicator reads n bars back.</summary>
      private bool Z_Need(int n)
      {
         if (n > Z_Needed) Z_Needed = n;
         if (Z_Is(INITRUN) || Z_Probing) return false;
         if (n > Z_SeriesLen) throw new ZorroLookBackException(n);
         return true;
      }
      public int checkLookBack(int n) => Lc.I(Z_Need(n));

      // ------------------------------------------------------------------------------------------- time
      private static readonly TimeZoneInfo Z_NewYork = TimeZoneInfo.FindSystemTimeZoneById("America/New_York"), Z_London = TimeZoneInfo.FindSystemTimeZoneById("Europe/London"),
         Z_Berlin = TimeZoneInfo.FindSystemTimeZoneById("Europe/Berlin"), Z_Chicago = TimeZoneInfo.FindSystemTimeZoneById("America/Chicago"), Z_Sydney = TimeZoneInfo.FindSystemTimeZoneById("Australia/Sydney");

      private static double Z_ZoneMinutes(int zone, DateTime utc)
      {
         var t = DateTime.SpecifyKind(utc, DateTimeKind.Utc);
         switch (zone)
         {
            case WET: return Z_London.GetUtcOffset(t).TotalMinutes;
            case CET: return Z_Berlin.GetUtcOffset(t).TotalMinutes;
            case ET: return Z_NewYork.GetUtcOffset(t).TotalMinutes;
            case CST: return Z_Chicago.GetUtcOffset(t).TotalMinutes;
            case AEST: return Z_Sydney.GetUtcOffset(t).TotalMinutes;
            case JST: return 540;
         }
         var dst = zone == 0 ? 0 : zone <= -4 ? Lc.I(Z_NewYork.IsDaylightSavingTime(t)) : zone >= 10 ? Lc.I(Z_Sydney.IsDaylightSavingTime(t)) : Lc.I(Z_London.IsDaylightSavingTime(t));
         return (zone + dst) * 60;
      }

      private DateTime Z_At(double offset)
      {
         if (offset == NOW) return Z_NowUtc == DateTime.MinValue ? new DateTime(2000, 1, 3) : Z_NowUtc;
         return offset > 30000 ? DateTime.FromOADate(offset) : Z_TimeOf(Lc.I(offset));
      }
      private DateTime Z_Local(int zone, double offset) { var t = Z_At(offset); return t.AddMinutes(Z_ZoneMinutes(zone, t)); }
      private static int Z_Dow(DateTime t) => t.DayOfWeek == DayOfWeek.Sunday ? 7 : (int)t.DayOfWeek;
      private static bool Z_Workday(DateTime t) => t.DayOfWeek != DayOfWeek.Saturday && t.DayOfWeek != DayOfWeek.Sunday;

      public int year(double offset = 0) => Z_At(offset).Year;
      public int month(double offset = 0) => Z_At(offset).Month;
      public int week(double offset = 0) => CultureInfo.InvariantCulture.Calendar.GetWeekOfYear(Z_At(offset), CalendarWeekRule.FirstFullWeek, DayOfWeek.Monday);
      public int day(double offset = 0) => Z_At(offset).Day;
      public int dom(double offset = 0) { var t = Z_At(offset); return DateTime.DaysInMonth(t.Year, t.Month); }
      public int tdm(double offset = 0) { var t = Z_At(offset); var n = 0; for (var d = 1; d <= t.Day; d++) if (Z_Workday(new DateTime(t.Year, t.Month, d))) n++; return Math.Max(1, n); }
      public int tom(double offset = 0) { var t = Z_At(offset); var n = 0; for (var d = 1; d <= DateTime.DaysInMonth(t.Year, t.Month); d++) if (Z_Workday(new DateTime(t.Year, t.Month, d))) n++; return n; }
      public int dow(double offset = 0) => Z_Dow(Z_At(offset));
      public int ndow(double offset = 0) => (Z_At(offset).Day - 1) / 7 + 1;
      public int ldow(int zone, double offset = 0) => Z_Dow(Z_Local(zone, offset));
      public int hour(double offset = 0) => Z_At(offset).Hour;
      public int lhour(int zone, double offset = 0) => Z_Local(zone, offset).Hour;
      public int minute(double offset = 0) => Z_At(offset).Minute;
      public int tod(double offset = 0) { var t = Z_At(offset); return t.Hour * 100 + t.Minute; }
      public int ltod(int zone, double offset = 0) { var t = Z_Local(zone, offset); return t.Hour * 100 + t.Minute; }
      public int tow(double offset = 0) { var t = Z_At(offset); return Z_Dow(t) * 10000 + t.Hour * 100 + t.Minute; }
      public int ltow(int zone, double offset = 0) { var t = Z_Local(zone, offset); return Z_Dow(t) * 10000 + t.Hour * 100 + t.Minute; }
      public double second(double time = 0) => Z_At(time).Second;
      public double wdate(double offset = 0) => Z_At(offset).ToOADate();
      public double ldate(int zone, double offset = 0) => Z_Local(zone, offset).ToOADate();
      public double minutesAgo(int bar) => Math.Round((Z_TimeOf(0) - Z_TimeOf(bar)).TotalMinutes);
      public double minutesWithin(int bar) => Z_BarMinutes;
      public bool workday(double offset = 0) => Z_Workday(Z_At(offset));
      public bool market(int zone, double offset = 0) { var t = ltod(zone, offset); return Z_Workday(Z_Local(zone, offset)) && t >= StartMarket && t <= EndMarket; }
      public int dst(int zone, double offset = 0) { var t = Z_At(offset); return Z_ZoneMinutes(zone, t) != Z_ZoneMinutes(zone, new DateTime(t.Year, zone == AEST ? 7 : 1, 1)) ? 1 : 0; }
      public double dmy(int yyyymmdd) { var y = yyyymmdd / 10000; return y < 1 ? 0 : new DateTime(y, Math.Max(1, yyyymmdd / 100 % 100), Math.Max(1, yyyymmdd % 100)).ToOADate(); }
      public int ymd(double date) { var t = Z_At(date); return t.Year * 10000 + t.Month * 100 + t.Day; }
      public int utm(double date) => Lc.I((Z_At(date) - DateTime.UnixEpoch).TotalSeconds);
      public double mtu(int unix) => DateTime.UnixEpoch.AddSeconds(unix).ToOADate();
      public double nthDay(int year, int month, int dow, int n) { var t = new DateTime(year, month, 1); while (Z_Dow(t) != dow) t = t.AddDays(1); return t.AddDays(7 * (Math.Max(1, n) - 1)).ToOADate(); }
      public string strdate(string format, double offset = 0) => Z_Strftime(format, Z_At(offset));
      public string strdate(string format, int zone, double offset) => Z_Strftime(format, Z_Local(zone, offset));
      public string datetime() => strdate("%d.%m.%Y %H:%M:%S");
      public double timer() => Bar;
      public int wait(int ms = 0) => 1;
      /// <summary>Bars between the current bar and the one that holds the given local time days ago (0 = this bar).</summary>
      public int timeOffset(int zone, int days, int hour, int minute = 0)
      {
         if (Bar < 0) return 0;
         var now = Z_BarEnd[Z_I];
         var local = now.AddMinutes(Z_ZoneMinutes(zone, now)).Date;
         for (var d = days; d > 0;) { local = local.AddDays(-1); if (Z_Workday(local)) d--; }
         var t = local.AddHours(hour).AddMinutes(minute);
         var utc = t.AddMinutes(-Z_ZoneMinutes(zone, t));
         utc = t.AddMinutes(-Z_ZoneMinutes(zone, utc));
         if (utc > now) return -Lc.I(Math.Ceiling((utc - now).TotalMinutes / Z_BarMinutes));
         var i = Z_I;
         while (i > 0 && Z_BarEnd[i - 1] >= utc) i--;
         return Z_I - i;
      }
      public bool at(int hhmm) { var end = Z_Local(BarZone, 0); var t = end.Date.AddHours(hhmm / 100).AddMinutes(hhmm % 100); return t <= end && t > end.AddMinutes(-Z_BarMinutes); }

      private static string Z_Strftime(string f, DateTime t)
      {
         var o = new StringBuilder();
         for (var i = 0; f != null && i < f.Length; i++)
         {
            if (f[i] != '%' || i + 1 >= f.Length) { o.Append(f[i]); continue; }
            var c = f[++i];
            if (c == '#' && i + 1 < f.Length) c = f[++i];
            o.Append(c switch
            {
               'Y' => t.ToString("yyyy", CultureInfo.InvariantCulture), 'y' => t.ToString("yy", CultureInfo.InvariantCulture), 'm' => t.ToString("MM", CultureInfo.InvariantCulture),
               'd' => t.ToString("dd", CultureInfo.InvariantCulture), 'H' => t.ToString("HH", CultureInfo.InvariantCulture), 'M' => t.ToString("mm", CultureInfo.InvariantCulture),
               'S' => t.ToString("ss", CultureInfo.InvariantCulture), 'b' => t.ToString("MMM", CultureInfo.InvariantCulture), 'B' => t.ToString("MMMM", CultureInfo.InvariantCulture),
               'a' => t.ToString("ddd", CultureInfo.InvariantCulture), 'A' => t.ToString("dddd", CultureInfo.InvariantCulture), 'j' => t.DayOfYear.ToString("000", CultureInfo.InvariantCulture),
               'I' => t.ToString("hh", CultureInfo.InvariantCulture), 'p' => t.Hour < 12 ? "AM" : "PM", _ => c.ToString(),
            });
         }
         return o.ToString();
      }

      // [DAY-PRICES] prices of a working day inside the market hours
      private bool Z_Day(int zone, int day, out int from, out int to)
      {
         from = to = -1;
         if (Bar < 0 || Z_Is(LOOKBACK) || Z_A.First < 0) return false;
         DateTime Local(int i) => Z_BarEnd[i].AddMinutes(Z_ZoneMinutes(zone, Z_BarEnd[i]));
         var date = Local(Z_I).Date;
         while (!Z_Workday(date)) date = date.AddDays(-1);
         for (var d = day; d > 0;) { date = date.AddDays(-1); if (Z_Workday(date)) d--; }
         var start = date.AddHours(StartMarket / 100).AddMinutes(StartMarket % 100);
         var end = date.AddHours(EndMarket / 100).AddMinutes(EndMarket % 100);
         for (var i = Z_I; i >= Z_A.First; i--)
         {
            var t = Local(i);
            if (t <= start) break;
            if (t > end) continue;
            if (to < 0) to = i;
            from = i;
         }
         return to >= 0;
      }
      public double dayOpen(int zone, int day) => Z_Day(zone, day, out var f, out _) ? Z_A.O[f] : 0;
      public double dayClose(int zone, int day) => Z_Day(zone, day, out _, out var t) ? Z_A.C[t] : 0;
      public double dayHigh(int zone, int day) { if (!Z_Day(zone, day, out var f, out var t)) return 0; var h = double.MinValue; for (var i = f; i <= t; i++) h = Math.Max(h, Z_A.H[i]); return h; }
      public double dayLow(int zone, int day) { if (!Z_Day(zone, day, out var f, out var t)) return 0; var l = double.MaxValue; for (var i = f; i <= t; i++) l = Math.Min(l, Z_A.L[i]); return l; }
      public double dayPivot(int zone, int day) => (dayHigh(zone, day) + dayLow(zone, day) + dayClose(zone, day)) / 3;

      public bool frame(int offset = 0) => Z_FrameEnds();
      /// <summary>Bars skipped (negative) when a period of the clock ends at this bar, else 0.</summary>
      public int frameSync(int period)
      {
         if (Bar < 0) return 1;
         long Slot(DateTime end) => (long)Math.Floor(((end - DateTime.UnixEpoch).TotalMinutes - 1 - FrameOffset * Z_BarMinutes) / Math.Max(1, period * Z_BarMinutes));
         var next = Z_BarEnd[Z_I].AddMinutes(Z_BarMinutes);
         if (Slot(next) == Slot(Z_BarEnd[Z_I])) return 0;
         var n = 1;
         while (Z_I - n >= 0 && Slot(Z_BarEnd[Z_I - n]) == Slot(Z_BarEnd[Z_I])) n++;
         return -n;
      }

      // ------------------------------------------------------------------------------------------- math
      public double min(double a, double b) => a < b ? a : b;
      public double max(double a, double b) => a > b ? a : b;
      public double min(double a, double b, double c) => Math.Min(a, Math.Min(b, c));
      public double max(double a, double b, double c) => Math.Max(a, Math.Max(b, c));
      public double abs(double x) => Math.Abs(x);
      public double fabs(double x) => Math.Abs(x);
      public double floor(double x) => Math.Floor(x);
      public double ceil(double x) => Math.Ceiling(x);
      public double sqrt(double x) => Math.Sqrt(x);
      public double pow(double x, double y) => Math.Pow(x, y);
      public double log(double x) => Math.Log(x);
      public double log10(double x) => Math.Log10(x);
      public double log2(double x) => Math.Log2(x);
      public double exp(double x) => Math.Exp(x);
      public double sin(double x) => Math.Sin(x);
      public double cos(double x) => Math.Cos(x);
      public double tan(double x) => Math.Tan(x);
      public double atan(double x) => Math.Atan(x);
      public double atan2(double y, double x) => Math.Atan2(y, x);
      public double asin(double x) => Math.Asin(x);
      public double acos(double x) => Math.Acos(x);
      public double tanh(double x) => Math.Tanh(x);
      public double fmod(double x, double y) => Math.IEEERemainder(x, y) is var r && y != 0 ? x - y * Math.Truncate(x / y) : r;
      public int sign(double x) => Math.Sign(x);
      public double clamp(double x, double low, double high) => x < low ? low : x > high ? high : x;
      public bool between(double x, double low, double high) => x >= low && x <= high;
      public double ifelse(bool c, double a, double b) => c ? a : b;
      public string ifelse(bool c, string a, string b) => c ? a : b;
      public Ptr<double> ifelse(bool c, Ptr<double> a, Ptr<double> b) => c ? a : b;
      public double fix0(double x) => x == 0 ? 1e-99 : x;
      public double round(double x, double step = 1) => step == 0 ? x : Math.Floor(x / step + 0.5) * step;
      public double roundto(double x, double step = 1) => step == 0 ? x : Math.Floor(x / step + 0.5) * step;
      public double modf(double x, int unused = 0) => x - Math.Truncate(x);
      public double saturate(double x) => clamp(x, 0, 1);
      public bool invalid(double x) => double.IsNaN(x) || double.IsInfinity(x);
      public bool isnan(double x) => double.IsNaN(x);
      public double fixv(double x) => invalid(x) ? 0 : x;
      private ulong Z_Rng = 0x9E3779B97F4A7C15UL;
      private double Z_Random() { Z_Rng ^= Z_Rng << 13; Z_Rng ^= Z_Rng >> 7; Z_Rng ^= Z_Rng << 17; return (Z_Rng >> 11) / 9007199254740992.0; }
      public void seed(int n) => Z_Rng = 0x9E3779B97F4A7C15UL ^ ((ulong)(uint)n * 0xBF58476D1CE4E5B9UL + 1);
      /// <summary>random(): uniform in -1..+1; random(Max): uniform in 0..Max. The generator is not the platform's.</summary>
      public double random(double max = 0) => max == 0 ? 2 * Z_Random() - 1 : max * Z_Random();
      public double cdf(double x) => 0.5 * (1 + erf(x / Math.Sqrt(2)));
      public double erf(double x)
      {
         var a = Math.Abs(x);
         if (a > 6) return Math.Sign(x);
         double term = a, sum = a;
         if (a < 3)
         {
            for (var n = 1; n < 200 && Math.Abs(term) > 1e-17 * Math.Abs(sum); n++) { term *= -a * a / n; sum += term / (2 * n + 1); }
            return Math.Sign(x) * 2 / Math.Sqrt(Math.PI) * sum;
         }
         var f = 0.0;
         for (var n = 60; n > 0; n--) f = n / 2.0 / (a + f);
         return Math.Sign(x) * (1 - Math.Exp(-a * a) / Math.Sqrt(Math.PI) / (a + f));
      }

      // ------------------------------------------------------------------------------------------- text and files
      public string strf(string f, params object[] a) => Lc.Format(f, a);
      public int strlen(string s) => s?.Length ?? 0;
      public string strstr(string s, string part) { if (s == null || part == null) return null; var i = s.IndexOf(part, StringComparison.Ordinal); return i < 0 ? null : s.Substring(i); }
      public string strstri(string s, string part) { if (s == null || part == null) return null; var i = s.IndexOf(part, StringComparison.OrdinalIgnoreCase); return i < 0 ? null : s.Substring(i); }
      public string strchr(string s, int c) { if (s == null) return null; var i = s.IndexOf((char)c); return i < 0 ? null : s.Substring(i); }
      public string strrchr(string s, int c) { if (s == null) return null; var i = s.LastIndexOf((char)c); return i < 0 ? null : s.Substring(i); }
      public string strmid(string s, int first, int count) { if (s == null || first >= s.Length) return ""; first = Math.Max(0, first); return s.Substring(first, Math.Min(Math.Max(0, count), s.Length - first)); }
      public string strtr(string s, string from, string to) { if (s == null) return null; var b = new StringBuilder(s); for (var i = 0; i < b.Length; i++) { var k = from.IndexOf(b[i]); if (k >= 0 && k < to.Length) b[i] = to[k]; } return b.ToString(); }
      public int @lock() => 1;       // one script at a time: nothing to wait for
      public void unlock() { }
      public string strupr(string s) => s?.ToUpperInvariant();
      public string strlwr(string s) => s?.ToLowerInvariant();
      public int strcmp(string a, string b) => Math.Sign(string.CompareOrdinal(a, b));
      public int stricmp(string a, string b) => Math.Sign(string.Compare(a, b, StringComparison.OrdinalIgnoreCase));
      public int strncmp(string a, string b, int n) => Math.Sign(string.CompareOrdinal(a, 0, b, 0, n));
      public int strcount(string s, int c) => s == null ? 0 : s.Count(x => x == c);
      public string sftoa(double x, int digits = 5) => x.ToString("F" + Math.Max(0, Math.Min(15, digits < 0 ? -digits : digits)), CultureInfo.InvariantCulture);
      public string itoa(int x) => x.ToString(CultureInfo.InvariantCulture);
      public double atof(string s) => Lc.Atof(s);
      public int atoi(string s) => Lc.I(Lc.Atof(s));

      // [NO-FILES] files live in memory for the run: nothing is read from or written to the disk
      private readonly Dictionary<string, StringBuilder> Z_Files = new Dictionary<string, StringBuilder>(StringComparer.OrdinalIgnoreCase);
      private StringBuilder Z_File(string name) { if (!Z_Files.TryGetValue(name ?? "", out var b)) Z_Files[name ?? ""] = b = new StringBuilder(); return b; }
      private const int Z_FileLimit = 4_000_000;
      public int file_append(string name, string text, int size = 0) { var b = Z_File(name); if (b.Length < Z_FileLimit) b.Append(text); return 1; }
      public int file_write(string name, string text, int size = 0) { var b = Z_File(name); b.Clear(); b.Append(text); return 1; }
      public string file_content(string name) => Z_Files.TryGetValue(name ?? "", out var b) ? b.ToString() : null;
      public int file_length(string name) => Z_Files.TryGetValue(name ?? "", out var b) ? b.Length : 0;
      public double file_date(string name) => 0;
      public int file_delete(string name) => Lc.I(Z_Files.Remove(name ?? ""));

      // ------------------------------------------------------------------------------------------- output and windows: no effect
      private int Z_Printed;
      public int printf(string f, params object[] a)
      {
         if (!Z_Probing && Z_Printed++ < 400) Z_Host?.Print(Lc.Format(f, a));
         return 1;
      }
      public int print(int to, string f, params object[] a) => to is TO_WINDOW or TO_LOG or TO_ANY ? printf(f, a) : 1;
      public int print(int to, double unused) => 1;
      public int msg(string f, params object[] a) => 1;
      public int alert(string f, params object[] a) => 1;
      public void watch(params object[] a) { }
      public int require(double version) => 1;
      private readonly Dictionary<string, double> Z_FileVars = new Dictionary<string, double>();
      /// <summary>A variable of a file: kept for the run, not written.</summary>
      public double getvar(string file, string name) => Z_FileVars.TryGetValue(file + "|" + name, out var v) ? v : 0;
      public void putvar(string file, string name, double value) => Z_FileVars[file + "|" + name] = value;
      public double version() => 2.66;
      public int TimeExit { get => ExitTime; set => ExitTime = value; }
      public int quit(string text = null) => throw new ZorroQuitException(text ?? "");
      public int plot(params object[] a) => 0;
      public int plotBar(params object[] a) => 0;
      public int plotGraph(params object[] a) => 0;
      public int plotData(params object[] a) => 0;
      public int plotText(params object[] a) => 0;
      public int plotOHLC(params object[] a) => 0;
      public int plotHeatmap(params object[] a) => 0;
      public int plotMAEGraph(params object[] a) => 0;
      public int plotMAEPercentGraph(params object[] a) => 0;
      public int plotMFEGraph(params object[] a) => 0;
      public int plotMFEPercentGraph(params object[] a) => 0;
      public int plotPriceProfile(params object[] a) => 0;
      public int plotTradeProfile(params object[] a) => 0;
      public int plotWeekProfit(params object[] a) => 0;
      public int plotWFOCycle(params object[] a) => 0;
      public int plotWFOProfit(params object[] a) => 0;
      public int plotDayProfit(params object[] a) => 0;
      public int plotMonthProfit(params object[] a) => 0;
      public int plotQuarterProfit(params object[] a) => 0;
      public int plotYearProfit(params object[] a) => 0;
      public int plotCorrel(params object[] a) => 0;
      public int plotCorrelogram(params object[] a) => 0;
      public int plotContract(params object[] a) => 0;
      public int plotBuyHold(params object[] a) => 0;
      public int plotChart(params object[] a) => 0;
      public int panel(params object[] a) => 0;
      public int panelSet(params object[] a) => 0;
      public int panelLoad(params object[] a) => 0;
      public int panelSave(params object[] a) => 0;
      public int panelMerge(params object[] a) => 0;
      public int panelFix(params object[] a) => 0;
      public string panelGet(int row, int col) => "";
      public int sound(params object[] a) => 1;
      public int exec(params object[] a) => 0;
      public int progress(params object[] a) => 1;
      public int color(params object[] a) => 0;
      public int colorScale(params object[] a) => 0;
      public double brokerCommand(int command, double value = 0) => 0;
      public double brokerCommand(int command, string value) => 0;
      public int brokerTrades(int mode = 0) => 0;
      public int keys(params object[] a) => 0;
      public int mouseX(params object[] a) => 0;
      public int mouseY(params object[] a) => 0;
      public int timerStart(params object[] a) => 0;
   }
}
