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
using System.Linq;

namespace QuantroLean.ZorroShim
{
   /// <summary>Where the engine's fills go, and what the engine asks its host.</summary>
   public interface IZorroHost
   {
      /// <summary>A fill at the engine's price: signed units of the asset.</summary>
      void Route(AssetData asset, double signedUnits, double price, string tag);
      /// <summary>Account currency per unit of the asset's quote currency, now.</summary>
      double QuoteRate(AssetData asset);
      void Print(string text);
   }

   /// <summary>One minute of an asset: ask and bid.</summary>
   public struct MinuteQuote
   {
      public double AskO, AskH, AskL, AskC, BidO, BidH, BidL, BidC, Volume;
   }

   /// <summary>An asset of the run: its contract values, its bars (one per bar number of the simulation) and the script's
   /// parameters that belong to the asset.</summary>
   public sealed class AssetData
   {
      public string Name = "";
      public string Symbol;             // null = the name
      public object Tag;                 // the host's security
      // contract values as an asset list of the platform holds them, account currency USD
      public double Pip = 0.0001, LotAmount = 1000, Leverage = 100;
      public double PipCostSet, MarginCostSet;      // set by the script, 0 = computed
      // the script's parameters that are switched with the asset
      public double Stop, TakeProfit, Trail, Entry, TrailSlope = 100, TrailLock, TrailStep, TrailSpeed = 100;
      public double Commission, RollLong, RollShort, Slippage = 5, Penalty;
      public Ptr<double> AssetVar = new Ptr<double>(16);
      // bars, index = bar number
      public readonly List<double> O = new List<double>(), H = new List<double>(), L = new List<double>(),
         C = new List<double>(), M = new List<double>(), S = new List<double>(), Vol = new List<double>();
      public int First = -1;             // first bar with a price
      // the forming bar
      public int N;
      public double Fo, Fh, Fl, Fm, Fv;
      // the last quote
      public double Ask, Bid;
      public DateTime QuoteUtc = DateTime.MinValue;
      public double Spread => Ask - Bid;
   }

   /// <summary>Wins and losses of one component (asset + algo) and direction.</summary>
   public sealed class Tally
   {
      public int Wins, Losses, WinStreak, LossStreak, MaxWinStreak, MaxLossStreak;
      public double Win, Loss, MaxWin, MaxLoss;
      public void Add(double result)
      {
         if (result > 0)
         {
            Wins++; Win += result; WinStreak++; LossStreak = 0;
            MaxWin = Math.Max(MaxWin, result); MaxWinStreak = Math.Max(MaxWinStreak, WinStreak);
         }
         else
         {
            Losses++; Loss -= result; LossStreak++; WinStreak = 0;
            MaxLoss = Math.Max(MaxLoss, -result); MaxLossStreak = Math.Max(MaxLossStreak, LossStreak);
         }
      }
   }

   /// <summary>Base class of a translated script: the simulation (this file) and the platform's functions and variables
   /// (the other files). Names that start with Z_ are the shim's own; the script's own names carry the prefix u_, so
   /// neither side can hide the other's.
   ///
   /// The simulation follows the platform's published manual for a test on bars: run() is called once before the
   /// simulation (INITRUN) and then at the end of every bar; every price is an ask price, a long trade opens at the ask
   /// and closes at the bid, a short trade the other way round. [MINUTE-WALK] Entry limits, stops, targets and trailing
   /// are checked on every minute of the data, stop before target within one minute, a level beyond the minute's open
   /// fills at the open.</summary>
   public abstract partial class ZorroScript
   {
      private const int StaleMinutes = 10;
      /// <summary>[NO-PRICE] What a price is before the asset's first quote: the flat price of the platform's dummy assets.
      /// A 0 would poison every static sum of log(price()) from the initial run on.</summary>
      private const double NoPrice = 50;
      public IZorroHost Z_Host;
      /// <summary>Selects an asset by its name; null = the run has no data for it.</summary>
      public Func<string, AssetData> Z_Resolve = _ => null;
      public string Z_DefaultAsset = "EUR/USD";
      public int Z_MinLookBack;                       // [LOOKBACK-RERUN]
      /// <summary>No entry and LOOKBACK set before this time (the start date of the test), whatever the bars say.</summary>
      public DateTime Z_TradeFromUtc = DateTime.MinValue;
      public readonly List<string> Z_MissingAssets = new List<string>();
      /// <summary>[ASSET-LIST] Asset lists of the script's author, by their upper case name without extension.</summary>
      public Dictionary<string, string[]> Z_Lists = new Dictionary<string, string[]>();
      public readonly List<string> Z_AssetNames = new List<string>();   // in the order the script selected them
      public readonly HashSet<string> Z_Notes = new HashSet<string>();

      private readonly Dictionary<string, AssetData> Z_Assets = new Dictionary<string, AssetData>(StringComparer.OrdinalIgnoreCase);
      private AssetData Z_A = new AssetData();         // the current asset
      private AssetData Z_FirstAsset;
      /// <summary>The asset chosen in the panel: the current one until the script selects its first.</summary>
      public AssetData Z_Panel { set => Z_A = value; }
      private string Z_Algo = "";
      private readonly List<string> Z_Algos = new List<string>();
      private readonly List<DateTime> Z_BarEnd = new List<DateTime>();
      private DateTime Z_FormingEnd = DateTime.MinValue, Z_NowUtc, Z_FirstUtc;
      private bool Z_InRun, Z_Started, Z_Probing, Z_MarketClosed;
      private int Z_Needed;                            // largest history an indicator asked for
      private int Z_SeriesLen = 80;
      private readonly List<Trade> Z_Live = new List<Trade>(), Z_Done = new List<Trade>();
      private readonly Dictionary<(string, string, bool), Tally> Z_Tallies = new Dictionary<(string, string, bool), Tally>();
      private readonly Tally Z_All = new Tally(), Z_AllLong = new Tally(), Z_AllShort = new Tally();
      private double Z_ClosedProfit, Z_PeakEquity, Z_MaxDrawdown;
      private int Z_TradeId;
      private double Z_MarginMax;

      // what the translated script provides
      public virtual void Z_Main() { }
      public abstract void Z_Run();
      public virtual void Z_Tick() { }
      public virtual bool Z_HasTick => false;
      public virtual int Z_Manage() => 0;
      public virtual bool Z_HasManage => false;
      public virtual void Z_Init() { }                 // global and static variables

      public int Z_Bars => Z_BarEnd.Count;
      private int Z_I => Z_BarEnd.Count - 1;           // the current bar's place in the price lists
      private int Z_Surplus = -1;                      // bars of history beyond the lookback
      public int Z_TradeCount => Z_Done.Count;
      public IReadOnlyList<Trade> Z_ClosedTrades => Z_Done;
      public bool Z_Ticks => Z_Is(TICKS);
      public int Z_BarMinutes => Math.Max(1, (int)Math.Round(BarPeriod));
      private int Z_History;                           // bars of history the indicators need, when the script set fewer
      public int Z_LookBackBars => Math.Max(LookBack, Z_History);

      /// <summary>First pass of the script without data: what it wants (assets, bar period, lookback, flags).</summary>
      public void Z_Probe()
      {
         Z_Probing = true;
         Z_InitRun(DateTime.MinValue);
      }

      private void Z_InitRun(DateTime utc)
      {
         Z_NowUtc = utc;
         Z_SeriesLen = 80;
         Z_Flags |= INITRUN | FIRSTINITRUN | LOOKBACK | TESTMODE;
         Z_Init();
         Z_Main();
         Z_CallRun();
         if (Z_FirstAsset == null && Z_MissingAssets.Count == 0)
            Z_Select(Z_DefaultAsset, true);            // a script without an asset() call trades the asset chosen in the panel
         Z_Flags &= ~(INITRUN | FIRSTINITRUN);
         if (BarPeriod < 1)
            throw new ZorroScriptException($"bar period {BarPeriod * 60:0.###} s: the data are minute bars");
         // [LOOKBACK] left at its default the lookback grows to what the indicators asked for; a script that sets it too
         // short stops with an error on the platform - here it gets the history it needs, with a note
         var need = Math.Max(Z_Needed, Z_MinLookBack);
         if (need > LookBack && !Z_LookBackSet) Z_LookBack = need;
         else if (need > LookBack)
         {
            Z_Notes.Add($"lookback {LookBack}: the indicators got {need} bars of history");
            Z_History = need;                          // LookBack itself keeps the script's value: it counts with it
         }
         Z_SeriesLen = Math.Max(Z_LookBackBars, 2);
         Z_SeriesN = 0;
      }

      private void Z_CallRun()
      {
         Z_InRun = true;
         Z_SeriesN = 0;
         TimeFrame = 1;
         FrameOffset = 0;
         if (Z_FirstAsset != null) Z_A = Z_FirstAsset;
         Z_Algo = "";
         try { Z_Run(); }
         finally { Z_InRun = false; }
      }

      /// <summary>One minute of the data for every asset that has it (bar times in UTC).</summary>
      public void Z_Minute(DateTime startUtc, DateTime endUtc, IReadOnlyList<(AssetData Asset, MinuteQuote Quote)> quotes)
      {
         if (!Z_Started)
         {
            foreach (var (a, q) in quotes) { a.Ask = q.AskO; a.Bid = q.BidO; a.QuoteUtc = startUtc; }
            Z_FirstUtc = startUtc;
            Z_InitRun(startUtc);
            Z_Started = true;
         }
         if (Z_FormingEnd != DateTime.MinValue && startUtc >= Z_FormingEnd)
         {
            var end = Z_FormingEnd;
            Z_CloseBar(end);
            if ((BarMode & BR_FLAT) != 0)              // bars without a quote, at the last price
               while ((end = Z_BarEndOf(end)) <= startUtc) Z_CloseBar(end);
         }
         Z_MarketClosed = Z_ClosedAt(startUtc);
         if (Z_FormingEnd == DateTime.MinValue)
            Z_FormingEnd = Z_BarEndOf(startUtc);
         foreach (var (a, q) in quotes)
         {
            Z_NowUtc = endUtc;
            Z_Walk(a, q, startUtc, endUtc);
            if (a.N == 0) { a.Fo = q.AskO; a.Fh = q.AskH; a.Fl = q.AskL; a.Fm = 0; a.Fv = 0; }
            a.Fh = Math.Max(a.Fh, q.AskH);
            a.Fl = Math.Min(a.Fl, q.AskL);
            a.Fm += (q.AskO + q.AskH + q.AskL + q.AskC) / 4;
            a.Fv += q.Volume;
            a.N++;
         }
         if (Z_Ticks && Z_HasTick && Bar >= 0)
            foreach (var (a, _) in quotes)
               Z_InContext(a, "", Z_Tick);
         if (Z_Ticks)
            Z_ManageTrades(false);
         Z_TrackEquity();
         if (endUtc >= Z_FormingEnd)
            Z_CloseBar(Z_FormingEnd);
      }

      /// <summary>End of the bar that holds a minute: multiples of the bar period from midnight of the bar zone on, shifted
      /// by BarOffset (daily and weekly bars: 15:40 unless set); weekly bars end on a Friday.</summary>
      private DateTime Z_BarEndOf(DateTime startUtc)
      {
         var p = (long)Z_BarMinutes;
         var offset = (long)Math.Round(BarOffset >= 0 ? BarOffset : p >= 1440 ? 940 : 0);
         if (p == 10080) offset += 1440;               // 02.01.1970 was a Friday
         var zone = TimeSpan.FromMinutes(Z_ZoneMinutes(BarZone, startUtc));
         var m = (long)Math.Floor((startUtc + zone - DateTime.UnixEpoch).TotalMinutes) - offset;
         var end = DateTime.UnixEpoch.AddMinutes((long)Math.Floor((double)m / p) * p + p + offset) - zone;
         var limit = end.AddDays(60);
         while (Z_ClosedAt(end))
         {
            end = end.AddMinutes(p);
            if (end > limit)
               throw new ZorroScriptException($"BarMode {BarMode}: no bar of {p} minutes ends inside the market hours");
         }
         return end;
      }

      /// <summary>[WEEKEND] BarMode BR_WEEKEND (set by default): no bar ends and no trade opens from EndWeek (Friday 20:00) to
      /// StartWeek (Sunday 23:00) in the bar zone, the bar before runs on until then; BR_MARKET the same for bars of less than
      /// a day outside StartMarket .. EndMarket. Open trades keep their stops and targets.</summary>
      private bool Z_ClosedAt(DateTime utc) =>
         ((BarMode & BR_WEEKEND) != 0 && Weekend != 0 && Z_WeekendAt(utc))
         || ((BarMode & BR_MARKET) != 0 && Z_BarMinutes < 1440 && Z_OffMarketAt(utc));

      private bool Z_WeekendAt(DateTime utc)
      {
         var t = utc.AddMinutes(Z_ZoneMinutes(BarZone, utc));
         var tow = Z_Dow(t) * 10000 + t.Hour * 100 + t.Minute;
         return StartWeek > EndWeek ? tow >= EndWeek && tow < StartWeek : tow >= EndWeek || tow < StartWeek;
      }

      private bool Z_OffMarketAt(DateTime utc)
      {
         var t = utc.AddMinutes(Z_ZoneMinutes(BarZone, utc));
         var tod = t.Hour * 100 + t.Minute;
         return StartMarket != EndMarket && (StartMarket < EndMarket ? tod >= EndMarket || tod < StartMarket : tod >= EndMarket && tod < StartMarket);
      }

      /// <summary>BR_LEISURE: no entry and no trade management outside the market hours and at the weekend, bars or not.</summary>
      private bool Z_Leisure => (BarMode & BR_LEISURE) != 0 && (Z_WeekendAt(Z_NowUtc) || Z_OffMarketAt(Z_NowUtc));

      private void Z_CloseBar(DateTime endUtc)
      {
         Z_FormingEnd = DateTime.MinValue;
         Z_NowUtc = endUtc;
         if ((BarMode & BR_FLAT) == 0)
         {
            // [FIRST-ASSET] the bars are those of the first asset, as on the platform: without a quote of it there is none
            if (Z_FirstAsset != null && Z_FirstAsset.N == 0) return;
            // [NO-PRICE] the first bar waits up to three days for the first quote of every asset
            if (Z_BarEnd.Count == 0 && endUtc < Z_FirstUtc.AddDays(3) && Z_Assets.Values.Any(a => a.Ask <= 0)) return;
         }
         Z_BarEnd.Add(endUtc);
         // [BAR-NUMBER] the first bar that may trade is bar LookBack, as on the platform; the history the data hold beyond
         // the lookback has no number of its own
         if (endUtc < Z_TradeFromUtc) Bar = Math.Min(Z_I, Math.Max(0, LookBack - 1));
         else
         {
            if (Z_Surplus < 0) Z_Surplus = Math.Max(0, Z_I - LookBack);
            Bar = Z_I - Z_Surplus;
            if (endUtc.Date != Z_LastDay) { Z_LastDay = endUtc.Date; Day++; }
         }
         foreach (var a in Z_Assets.Values)
         {
            if (a.N > 0)
            {
               if (a.First < 0) a.First = Z_I;
               a.O.Add(a.Fo); a.H.Add(a.Fh); a.L.Add(a.Fl); a.C.Add(a.Ask); a.M.Add(a.Fm / a.N); a.Vol.Add(a.Fv);
            }
            else
            {
               a.O.Add(a.Ask); a.H.Add(a.Ask); a.L.Add(a.Ask); a.C.Add(a.Ask); a.M.Add(a.Ask); a.Vol.Add(0);
            }
            a.S.Add(a.Spread);
            a.N = 0;
         }
         if (Bar >= LookBack && endUtc >= Z_TradeFromUtc) Z_Flags &= ~LOOKBACK;
         foreach (var t in Z_Live.ToArray())
         {
            if (t.Pending && --t.EntryBars <= 0) { t.Pending = false; t.Missed = true; Z_Live.Remove(t); }
            else if (t.Open && t.Life > 0 && Bar - t.BarOpen >= t.Life) Z_ExitNow(t, 0, 4);
            else if (t.Open && t.TrailStep > 0) Z_TrailStepOf(t);
         }
         Z_ManageTrades(true);
         if (!Z_Ticks)
         {
            if (Z_HasTick) Z_InContext(Z_FirstAsset ?? Z_A, "", Z_Tick);
         }
         Z_CallRun();
         Z_CheckSeriesCount();
         Z_TrackEquity();
      }

      /// <summary>End of the data: the open trades are closed at the last price, then the last run with EXITRUN.</summary>
      public void Z_Finish()
      {
         if (!Z_Started) return;
         foreach (var t in Z_Live.ToArray())
         {
            if (t.Open) Z_Close(t, t.Asset.Ask, t.Long ? t.Asset.Bid : t.Asset.Ask, 5);
            else Z_Live.Remove(t);
         }
         if (Bar < 0) return;
         Z_Flags |= EXITRUN;
         Z_CallRun();
         Z_Flags &= ~EXITRUN;
      }

      private void Z_InContext(AssetData a, string algo, Action action)
      {
         var (asset, name, frame) = (Z_A, Z_Algo, TimeFrame);
         Z_A = a; Z_Algo = algo; TimeFrame = 1;
         try { action(); }
         finally { Z_A = asset; Z_Algo = name; TimeFrame = frame; }
      }

      // ------------------------------------------------------------------------------------------- assets

      private bool Z_Select(string name, bool quiet = false)
      {
         if (string.IsNullOrEmpty(name)) return false;
         if (!Z_Assets.TryGetValue(name, out var a))
         {
            a = Z_Resolve(name);
            if (a == null)
            {
               if (!quiet && !Z_MissingAssets.Contains(name)) Z_MissingAssets.Add(name);
               return false;
            }
            if (Z_Started && !Z_InitOrBefore())
               throw new ZorroScriptException($"asset {name} is selected for the first time after the initial run");
            Z_Assets[name] = a;
            Z_AssetNames.Add(name);
            if (Z_FirstAsset == null) Z_FirstAsset = a;
         }
         Z_A = a;
         return true;
      }

      private bool Z_InitOrBefore() => Z_Is(INITRUN) || Bar < 0;

      // ------------------------------------------------------------------------------------------- frames

      private static int Z_Mod(int a, int b) => ((a % b) + b) % b;

      /// <summary>Does the current time frame end at this bar? Frames of n bars are counted from the start of the simulation.</summary>
      private bool Z_FrameEnds()
      {
         var n = TimeFrame;
         if (n == 0) return false;
         if (n < 0 || n == 1) return true;
         return Z_Mod(Z_I - FrameOffset, n) == 0;
      }

      /// <summary>First and last bar of the time frame that lies off frames back; the frame of offset 0 ends now.</summary>
      private (int From, int To) Z_Frame(int off)
      {
         var n = TimeFrame > 1 ? TimeFrame : 1;
         if (off < 0) throw new ZorroScriptException("the script reads a price of the future (PEEK)");
         if (n == 1) { var i = Z_I - off; return (i, i); }
         var last = Z_I - 1 - Z_Mod(Z_I - 1 - FrameOffset, n);     // the last frame end before this bar
         if (off == 0) return (last + 1, Z_I);
         var to = last - (off - 1) * n;
         return (to - n + 1, to);
      }

      private double Z_Price(List<double> x, int off, int kind)
      {
         var a = Z_A;
         if (Bar < 0 || a.First < 0) return a.Ask > 0 ? a.Ask : NoPrice;
         var (from, to) = Z_Frame(off);
         from = Math.Max(a.First, Math.Min(Z_I, from));
         to = Math.Max(a.First, Math.Min(Z_I, to));
         if (from == to) return x[to];
         switch (kind)
         {
            case 0: return x[from];
            case 1: { var h = double.MinValue; for (var i = from; i <= to; i++) h = Math.Max(h, x[i]); return h; }
            case 2: { var l = double.MaxValue; for (var i = from; i <= to; i++) l = Math.Min(l, x[i]); return l; }
            case 4: { double s = 0; for (var i = from; i <= to; i++) s += x[i]; return s / (to - from + 1); }
            case 5: { double s = 0; for (var i = from; i <= to; i++) s += x[i]; return s; }
            default: return x[to];
         }
      }

      private DateTime Z_TimeOf(int off)
      {
         if (Z_BarEnd.Count == 0) return Z_NowUtc == DateTime.MinValue ? new DateTime(2000, 1, 3) : Z_NowUtc;
         var i = Z_Frame(Math.Max(0, off)).To;
         return Z_BarEnd[Math.Max(0, Math.Min(Z_I, i))];
      }

      // ------------------------------------------------------------------------------------------- trades

      private bool Z_Fresh(AssetData a) => a.Ask > 0 && (Z_NowUtc - a.QuoteUtc).TotalMinutes <= StaleMinutes;

      private double Z_UnitsOf(AssetData a, double quantity) => quantity * (Z_Host?.QuoteRate(a) ?? 1);

      private double Z_PipCost(AssetData a) => a.PipCostSet > 0 ? a.PipCostSet : a.Pip * Z_UnitsOf(a, a.LotAmount);

      private double Z_MarginCost(AssetData a)
      {
         if (a.MarginCostSet > 0) return a.MarginCostSet;
         return Math.Max(1e-9, a.Ask * Z_UnitsOf(a, a.LotAmount) / Math.Max(1, a.Leverage));
      }

      /// <summary>A stop, target, trail or entry of the script as a price: below half the price it is a distance.</summary>
      private static bool Z_IsDistance(double raw, double price) => Math.Abs(raw) < 0.5 * price;

      private Trade Z_Enter(bool isLong, double lotsArg, double entry, double stop, double take, double trail, double slope,
         double lockPart, double step, Tmf f, double[] v)
      {
         var a = Z_A;
         if (Z_Probing || Z_Is(INITRUN) || Z_Is(EXITRUN) || Bar < LookBack || Z_NowUtc < Z_TradeFromUtc || a.Ask <= 0 || a.First < 0)
            return null;
         if (Z_InRun && !Z_FrameEnds() || Z_Leisure) return null;
         if (entry == 0) entry = a.Entry;
         var suppressed = Z_Algo != null && (isLong ? Z_Algo.EndsWith(":S", StringComparison.Ordinal) : Z_Algo.EndsWith(":L", StringComparison.Ordinal));
         var lots = Z_LotsOf(a, lotsArg, stop == 0 ? a.Stop : stop);
         if (lots < 0) { isLong = !isLong; lots = -lots; }
         if (entry == 0 || suppressed || lots == 0)
            Z_CloseOpposite(a, isLong);
         if (suppressed || lots == 0) return null;
         var t = new Trade
         {
            nID = ++Z_TradeId, Asset = a, Algo = Z_Algo, Long = isLong, Lots = lots, LotsTarget = lots, Pending = true,
            StopRaw = stop == 0 ? a.Stop : stop, TakeRaw = take == 0 ? a.TakeProfit : take, TrailRaw = trail == 0 ? a.Trail : trail,
            TrailSlope = slope == 0 ? a.TrailSlope : slope, TrailLock = lockPart == 0 ? a.TrailLock : lockPart,
            TrailStep = step == 0 ? a.TrailStep : step, TrailSpeed = a.TrailSpeed,
            EntryBars = Math.Max(1, EntryTime), Life = LifeTime > 0 ? LifeTime : ExitTime, Manage = f, V = v, BarOpen = Bar, TimeOpen = Z_NowUtc,
         };
         var limit = isLong ? MaxLong : MaxShort;
         if (limit != 0 && Z_Live.Count(x => x.Asset == a && x.Algo == Z_Algo && x.Long == isLong) >= Math.Abs(limit))
         {
            if (limit > 0)
               foreach (var o in Z_Live.Where(x => x.Asset == a && x.Algo == Z_Algo && x.Long == isLong && x.Open))
                  Z_UpdateLimits(o, t);
            return null;
         }
         if (entry != 0)
         {
            var up = isLong == entry > 0;              // the price has to rise to the level
            t.EntryIsStop = entry > 0;
            t.EntryLevel = Z_IsDistance(entry, a.Ask) ? a.Ask + (up ? 1 : -1) * Math.Abs(entry) : Math.Abs(entry);
            if (up == a.Ask >= t.EntryLevel && Z_Fresh(a))
            {
               // the condition holds already: opened at the worse of market and entry
               if (Z_Event(t, 1, a.Ask, a.Spread, out _)) return null;
               var p = t.EntryIsStop ? a.Ask : isLong ? Math.Min(a.Ask, t.EntryLevel) : Math.Max(a.Ask, t.EntryLevel);
               Z_CloseOpposite(a, isLong);
               return Z_Open(t, p, a.Spread) ? t : null;
            }
            Z_Live.Add(t);
            return t;
         }
         if (!Z_Fresh(a)) { Z_Live.Add(t); return t; }  // [STALE-QUOTE] the market is closed: at the next price
         return Z_Open(t, a.Ask, a.Spread) ? t : null;
      }

      private int Z_LotsOf(AssetData a, double lotsArg, double stop)
      {
         if (lotsArg != 0) return Lc.I(lotsArg);
         double lots = Lots;
         if (Margin <= 0 || lots == 0) return 0;
         if (Margin > 1e-6) lots = Math.Max(Math.Abs(lots), Math.Floor(Margin / Z_MarginCost(a) + 1e-9)) * Math.Sign(lots);
         if (Risk > 0 && stop > 0)
         {
            var distance = Z_IsDistance(stop, a.Ask) ? stop : Math.Abs(a.Ask - stop);
            lots = Math.Max(1, Math.Floor(Risk / Math.Max(1e-9, (a.Spread + distance) * Z_UnitsOf(a, a.LotAmount)) + 1e-9));
         }
         if (LotLimit > 0) lots = Math.Max(-LotLimit, Math.Min(LotLimit, lots));
         return Lc.I(lots);
      }

      private void Z_CloseOpposite(AssetData a, bool isLong)
      {
         if (Hedge >= 2) return;
         foreach (var o in Z_Live.Where(x => x.Asset == a && x.Long != isLong && (Hedge == 0 || x.Algo == Z_Algo)).ToArray())
            Z_ExitNow(o, 0, 3);
      }

      /// <summary>Opens the trade at an ask price; false = skipped, a stop or target lies on the wrong side.</summary>
      private bool Z_Open(Trade t, double ask, double spread)
      {
         double Level(double raw, double sign) => raw == 0 ? 0 : Z_IsDistance(raw, ask) ? ask + sign * Math.Abs(raw) : Math.Abs(raw);
         var d = t.Direction;
         var stop = Level(t.StopRaw, -d);
         var take = Level(t.TakeRaw, d);
         if ((stop > 0 && d * (ask - stop) <= 0) || (take > 0 && d * (take - ask) <= 0))
         {
            Z_Live.Remove(t);
            t.Pending = false; t.Missed = true;
            Z_Skipped++;
            return false;
         }
         t.StopLimit = t.StopStart = stop;
         t.StopDistance = stop > 0 ? Math.Abs(ask - stop) : 0;
         t.ProfitLimit = take;
         t.TrailLimit = Level(t.TrailRaw, d);
         t.PriceOpen = ask;
         t.FillOpen = t.Long ? ask : ask - spread;
         t.Best = t.MaxAsk = t.MinAsk = ask;
         t.Quantity = t.Lots * t.Asset.LotAmount;
         t.Units = Z_UnitsOf(t.Asset, t.Quantity);
         t.Margin = t.Lots * Z_MarginCost(t.Asset);
         t.Risk = (t.StopDistance > 0 ? t.StopDistance + spread : 0.01 * ask) * t.Units;
         t.Pending = false; t.Open = true;
         t.BarOpen = Math.Max(0, Bar); t.TimeOpen = Z_NowUtc;
         if (!Z_Live.Contains(t)) Z_Live.Add(t);
         Z_Host?.Route(t.Asset, t.Direction * t.Quantity, t.FillOpen, Z_TagOf(t, "in"));
         Z_MarginMax = Math.Max(Z_MarginMax, MarginTotal);
         return true;
      }

      private static string Z_TagOf(Trade t, string what) => $"{(t.Long ? "L" : "S")}{t.nID} {t.Algo} {what}".Replace("  ", " ");

      private void Z_UpdateLimits(Trade t, Trade fresh)
      {
         var (ask, d) = (t.Asset.Ask, t.Direction);
         double Level(double raw, double sign) => raw == 0 ? 0 : Z_IsDistance(raw, ask) ? ask + sign * Math.Abs(raw) : Math.Abs(raw);
         if (fresh.StopRaw != 0) t.StopLimit = Level(fresh.StopRaw, -d);
         if (fresh.TakeRaw != 0) t.ProfitLimit = Level(fresh.TakeRaw, d);
      }

      /// <summary>Exit at the current price, or at the next one while the market is closed; lots 0 = all of the trade.</summary>
      private void Z_ExitNow(Trade t, int lots, int reason)
      {
         if (t.Pending) { t.Pending = false; t.Missed = true; Z_Live.Remove(t); return; }
         if (!t.Open) return;
         if (lots > 0 && lots < t.Lots) t = Z_Split(t, lots);
         if (!Z_Fresh(t.Asset)) { t.ExitAtMarket = true; t.ExitReason = reason; return; }
         Z_Close(t, t.Asset.Ask, t.Long ? t.Asset.Bid : t.Asset.Ask, reason);
      }

      /// <summary>Takes lots out of a trade as a trade of their own (partial exit).</summary>
      private Trade Z_Split(Trade t, int lots)
      {
         var part = (double)lots / t.Lots;
         var s = new Trade
         {
            nID = t.nID, Asset = t.Asset, Algo = t.Algo, Long = t.Long, Lots = lots, LotsTarget = lots, Open = true,
            StopLimit = t.StopLimit, ProfitLimit = t.ProfitLimit, TrailLimit = t.TrailLimit, StopStart = t.StopStart, StopDistance = t.StopDistance,
            TrailSlope = t.TrailSlope, TrailLock = t.TrailLock, TrailStep = t.TrailStep, TrailSpeed = t.TrailSpeed,
            PriceOpen = t.PriceOpen, FillOpen = t.FillOpen, Units = t.Units * part, Quantity = t.Quantity * part, Best = t.Best,
            MaxAsk = t.MaxAsk, MinAsk = t.MinAsk, Margin = t.Margin * part, Risk = t.Risk * part, BarOpen = t.BarOpen, TimeOpen = t.TimeOpen, Life = t.Life,
         };
         t.Lots -= lots; t.LotsTarget = t.Lots;
         t.Units -= s.Units; t.Quantity -= s.Quantity; t.Margin -= s.Margin; t.Risk -= s.Risk;
         Z_Live.Add(s);
         return s;
      }

      private void Z_Close(Trade t, double ask, double fill, int reason)
      {
         t.Open = false; t.Closed = true;
         t.PriceClose = ask; t.FillClose = fill;
         t.BarClose = Math.Max(0, Bar); t.TimeClose = Z_NowUtc;
         t.ExitReason = reason;
         t.Units = Z_UnitsOf(t.Asset, t.Quantity);
         t.Result = t.Direction * (fill - t.FillOpen) * t.Units;
         if (t.Event > 1) t.ExitReason = reason = t.Event - 1;   // closed by its own function at the stop or target
         Z_Live.Remove(t);
         Z_Done.Add(t);
         Z_ClosedProfit += t.Result;
         Z_All.Add(t.Result);
         (t.Long ? Z_AllLong : Z_AllShort).Add(t.Result);
         Z_TallyOf(t.Asset.Name, t.Algo, t.Long).Add(t.Result);
         Z_Host?.Route(t.Asset, -t.Direction * t.Quantity, fill, Z_TagOf(t, reason switch
         {
            1 => "stop", 2 => "target", 3 => "exit", 4 => "time", 5 => "end", 6 => "tmf", _ => "out",
         }));
         if (reason != 5) Z_Event(t, 0, ask, t.Asset.Spread, out _);
      }

      private Tally Z_TallyOf(string asset, string algo, bool isLong)
      {
         var key = (asset, algo ?? "", isLong);
         if (!Z_Tallies.TryGetValue(key, out var t)) Z_Tallies[key] = t = new Tally();
         return t;
      }

      /// <summary>[MINUTE-WALK] The asset's trades along one minute.</summary>
      private void Z_Walk(AssetData a, MinuteQuote q, DateTime startUtc, DateTime endUtc)
      {
         var spread = Math.Max(0, q.AskO - q.BidO);
         foreach (var t in Z_Live.Where(x => x.Asset == a).ToArray())
         {
            var limitFill = false;
            if (t.Pending)
            {
               if (Z_MarketClosed) continue;           // [WEEKEND]
               double ask;
               if (t.EntryLevel == 0) ask = q.AskO;
               else
               {
                  var up = t.Long == t.EntryIsStop;
                  if (up ? q.AskH < t.EntryLevel : q.AskL > t.EntryLevel) continue;
                  ask = up ? Math.Max(t.EntryLevel, q.AskO) : Math.Min(t.EntryLevel, q.AskO);
                  if (!t.EntryIsStop) ask = t.Long ? Math.Min(t.EntryLevel, q.AskO) : Math.Max(t.EntryLevel, q.AskO);
                  a.QuoteUtc = startUtc;
                  if (Z_Event(t, 1, ask, spread, out var cancel))
                  {
                     if (cancel) Z_ExitNow(t, 0, 6);
                     continue;
                  }
               }
               var algo = Z_Algo;
               Z_Algo = t.Algo;
               a.Ask = q.AskO; a.Bid = q.BidO; a.QuoteUtc = startUtc;
               Z_CloseOpposite(a, t.Long);
               Z_Algo = algo;
               if (!Z_Open(t, ask, spread)) continue;
               limitFill = t.EntryLevel != 0 && !t.EntryIsStop;
            }
            if (!t.Open) continue;
            if (t.ExitAtMarket) { Z_Close(t, q.AskO, t.Long ? q.BidO : q.AskO, t.ExitReason); continue; }
            var d = t.Direction;
            if (t.StopLimit > 0 && (t.Long ? q.AskL <= t.StopLimit : q.AskH >= t.StopLimit))
            {
               var ask = t.Long ? Math.Min(t.StopLimit, q.AskO) : Math.Max(t.StopLimit, q.AskO);
               a.QuoteUtc = startUtc;
               if (Z_Event(t, 2, ask, spread, out _)) continue;
               Z_Close(t, ask, t.Long ? ask - spread : ask, 1);
               continue;
            }
            // [LIMIT-MINUTE] the price came to an entry limit from the target's side: within that minute only its close tells
            // that the target was reached afterwards
            var (high, low) = limitFill ? (q.AskC, q.AskC) : (q.AskH, q.AskL);
            if (t.ProfitLimit > 0 && (t.Long ? high >= t.ProfitLimit : low <= t.ProfitLimit))
            {
               var ask = limitFill ? t.ProfitLimit : t.Long ? Math.Max(t.ProfitLimit, q.AskO) : Math.Min(t.ProfitLimit, q.AskO);
               a.QuoteUtc = startUtc;
               if (Z_Event(t, 3, ask, spread, out _)) continue;
               Z_Close(t, ask, t.Long ? ask - spread : ask, 2);
               continue;
            }
            t.MaxAsk = Math.Max(t.MaxAsk, high);
            t.MinAsk = Math.Min(t.MinAsk, low);
            t.Best = t.Long ? t.MaxAsk : t.MinAsk;
            Z_TrailOf(t);
         }
         a.Ask = q.AskC; a.Bid = q.BidC; a.QuoteUtc = endUtc;
      }

      /// <summary>Trailing: beyond the trail level the stop follows the best price at the distance stop + trail, scaled by
      /// TrailSlope; TrailLock keeps a share of the best excursion.</summary>
      private static void Z_TrailOf(Trade t)
      {
         if (t.TrailLimit <= 0 || t.StopStart <= 0) return;
         var d = t.Direction;
         var beyond = d * (t.Best - t.TrailLimit);
         if (beyond < 0) return;
         var stop = t.StopStart + d * beyond * t.TrailSlope / 100;
         if (t.TrailSpeed > 100 && d * (stop - t.PriceOpen) < 0)
         {
            var fast = t.StopStart + d * beyond * t.TrailSpeed / 100;
            stop = d * (fast - t.PriceOpen) < 0 ? fast : t.PriceOpen;
         }
         if (t.TrailLock > 0)
         {
            var part = t.PriceOpen + d * d * (t.Best - t.PriceOpen) * (t.TrailLock < 1 ? t.TrailLock : t.TrailLock / 100);
            if (d * (part - stop) > 0) stop = part;
         }
         if (d * (stop - t.StopLimit) > 0) t.StopLimit = stop;
      }

      private static void Z_TrailStepOf(Trade t)
      {
         if (t.TrailLimit <= 0 || t.StopLimit <= 0 || t.Direction * (t.Best - t.TrailLimit) < 0) return;
         var gap = t.Direction * (t.Asset.Ask - t.StopLimit);
         if (gap > 0) t.StopLimit += t.Direction * gap * (t.TrailStep < 1 ? t.TrailStep : t.TrailStep / 100);
      }

      private int Z_TmfDepth;

      /// <summary>Calls the trade management function of a trade.</summary>
      private int Z_CallTmf(Trade t)
      {
         if (Z_TmfDepth > 40)
            throw new ZorroScriptException("endless loop: a trade management function opens trades with the same function");
         var saved = ThisTrade;
         var r = 0;
         Z_TmfDepth++;
         try
         {
            Z_InContext(t.Asset, t.Algo, () =>
            {
               ThisTrade = t;
               r = t.Manage != null ? t.Manage(t.V ?? Array.Empty<double>()) : Z_Manage();
            });
         }
         finally { ThisTrade = saved; Z_TmfDepth--; }
         return t.Mode = r;
      }

      /// <summary>[TMF-EVENTS] The trade management function runs right before a trade opens at its entry limit (1), right
      /// before it closes at its stop (2) or target (3), at that price, and once more after it was closed (0). True = the limit
      /// is not executed: the function returned 4, or the trade is gone by its own doing.</summary>
      private bool Z_Event(Trade t, int what, double ask, double spread, out bool cancel)
      {
         cancel = false;
         if (t.Manage == null && !Z_HasManage) return false;
         var a = t.Asset;
         var (wasAsk, wasBid) = (a.Ask, a.Bid);
         a.Ask = ask; a.Bid = ask - spread;
         t.Event = what;
         int r;
         try { r = Z_CallTmf(t); }
         finally { t.Event = 0; a.Ask = wasAsk; a.Bid = wasBid; }
         cancel = what == 1 && (r & 1) != 0;
         return what == 0 || (r & 4) != 0 || cancel || (what == 1 ? !t.Pending : !t.Open);
      }

      private void Z_ManageTrades(bool atBar)
      {
         if (Z_Leisure) return;
         foreach (var t in Z_Live.ToArray())
         {
            if (t.Manage == null && !Z_HasManage) continue;
            if (!t.Open && !t.Pending) continue;
            // 8 = once per bar instead of every tick, 16 = at the events only
            var perBar = !Z_Ticks || (t.Mode & 8) != 0;
            if (perBar != atBar || (t.Mode & 24) == 16) continue;
            var r = Z_CallTmf(t);
            if ((r & 1) != 0) Z_ExitNow(t, 0, 6);
            else if ((r & 2) != 0 && t.Pending && Z_Fresh(t.Asset)) Z_Open(t, t.Asset.Ask, t.Asset.Spread);
         }
      }

      private double Z_OpenProfit(Trade t) =>
         t.Open ? t.Direction * ((t.Long ? t.Asset.Bid : t.Asset.Ask) - t.FillOpen) * t.Units : 0;

      private void Z_TrackEquity()
      {
         if (Z_Live.Count == 0 && Z_Done.Count == 0) return;
         var e = Z_ClosedProfit;
         foreach (var t in Z_Live) e += Z_OpenProfit(t);
         if (e > Z_PeakEquity) Z_PeakEquity = e;
         if (Z_PeakEquity - e > Z_MaxDrawdown) Z_MaxDrawdown = Z_PeakEquity - e;
      }

      private int Z_Skipped;
      public int Z_SkippedTrades => Z_Skipped;
   }
}
