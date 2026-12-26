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
using System.Reflection;
using PowerLanguage;

namespace QuantroLean.MultiChartsShim
{
   /// <summary>Where the engine's fills go (the Lean host books them as market orders at the engine's price).</summary>
   public interface IMcOrderRouter
   {
      void Route(int signedQuantity, double price, string tag);
   }

   /// <summary>The run's settings. They are the conventions of the corpus runs where the API leaves a value to the
   /// platform's settings: one contract per order, no second entry in the direction of a held position, special orders
   /// per position, the maximum bars back detected from what the strategy references.</summary>
   public sealed class McSettings
   {
      public int DefaultLots { get; set; } = 1;
      public double InitialCapital { get; set; } = 100000;
      public int MaxEntriesSameDirection { get; set; } = 1;
      public ESpecOrdersMode SpecOrdersMode { get; set; } = ESpecOrdersMode.PerPosition;
      public int MaxBarsBack { get; set; }                 // start value; auto-detect raises it
      public bool AutoMaxBarsBack { get; set; } = true;
      public string SymbolName { get; set; } = "SPY";
      public double MinMove { get; set; } = 1;
      public double PriceScale { get; set; } = 100;
      public double BigPointValue { get; set; } = 1;
      public EResolution ResolutionType { get; set; } = EResolution.Minute;
      public int ResolutionSize { get; set; } = 1;
      public Action<string> Output { get; set; }
      /// <summary>The close (UTC) of the last bar of the run: Bars.LastBarOnChart on that bar.</summary>
      public DateTime? LastBarEndUtc { get; set; }
      public string Exchange { get; set; } = "";
      /// <summary>The root of a futures symbol, empty for another one, and the expiry of its contract.</summary>
      public string SymbolRoot { get; set; } = "";
      public DateTime Expiry { get; set; }
      /// <summary>The zone of the bars' times: the exchange's or this PC's.</summary>
      public RequestTimeZone TimeZone { get; set; } = RequestTimeZone.Exchange;
      public ESymbolCategory Category { get; set; } = ESymbolCategory.Stock;
      public BuildVolumeOn BuildVolumeOn { get; set; } = BuildVolumeOn.Volume;
      public System.Collections.Generic.List<SessionObject> Sessions { get; set; } = new System.Collections.Generic.List<SessionObject>();
      public DateTime FirstDay { get; set; }
      public DateTime LastDay { get; set; }
      /// <summary>[STREAMS] The chart's further data series (data 2, 3 ...), each the same symbol in another resolution.</summary>
      public System.Collections.Generic.List<McStream> Streams { get; set; } = new System.Collections.Generic.List<McStream>();
   }

   /// <summary>[STREAMS] A further data series of the chart. At a bar of data 1 its current bar is the last one that has ended by
   /// then: Status Close when it ends with the bar of data 1, else None. A bar still forming is not shown.</summary>
   public sealed class McStream
   {
      private readonly List<McBar> _bars = new List<McBar>();
      private double _last = double.NaN;
      private int _at = -1;

      public McStream(int number, EResolution type, int size, int barsBack)
      {
         if (number < 2)
            throw new ArgumentException("[MCSHIM] a further data series has a number from 2 on, not " + number + ".");
         Number = number; Type = type; Size = size; BarsBack = barsBack;
      }

      public int Number { get; }
      public EResolution Type { get; }
      public int Size { get; }
      /// <summary>The most bars back of it the study asked for: the study starts when so many have ended before the current one.</summary>
      public int BarsBack { get; internal set; }
      /// <summary>The index of its current bar at the study's first calculation.</summary>
      internal int FirstIndex { get; set; }
      internal McBar this[int index] => _bars[index];

      internal void Tick(double price, double volume, DateTime barTime, DateTime barEndUtc, bool lastInSession)
      {
         var bar = _bars.Count > 0 ? _bars[_bars.Count - 1] : null;
         if (bar == null || bar.EndUtc != barEndUtc)
            _bars.Add(bar = new McBar { Time = barTime, EndUtc = barEndUtc, LastInSession = lastInSession, Open = price, High = price, Low = price });
         bar.High = Math.Max(bar.High, price);
         bar.Low = Math.Min(bar.Low, price);
         bar.Close = price;
         bar.Volume += volume;
         bar.Ticks += 1;
         if (price > _last) bar.UpTicks += 1;
         else if (price < _last) bar.DownTicks += 1;
         _last = price;
      }

      /// <summary>The index of the last bar that has ended by `utc`, -1 when none has.</summary>
      internal int EndedBy(DateTime utc)
      {
         if (_at >= _bars.Count || _at >= 0 && _bars[_at].EndUtc > utc)
            _at = -1;      // the study started again
         while (_at + 1 < _bars.Count && _bars[_at + 1].EndUtc <= utc)
            _at++;
         return _at;
      }
   }

   /// <summary>[MBB-RESTART] The strategy referenced more bars back than the current maximum: with auto-detect the
   /// run starts again from the first bar with the larger maximum, as the platform recalculates a study.</summary>
   public sealed class MaxBarsBackException : Exception
   {
      public MaxBarsBackException(int needed, McStream stream = null) : base("[MCSHIM] max bars back " + needed.ToString(CultureInfo.InvariantCulture)
                                                                             + (stream == null ? "" : " data " + stream.Number))
      { Needed = needed; Stream = stream; }
      public int Needed { get; }
      /// <summary>The further data series the bars are of; null = data 1.</summary>
      public McStream Stream { get; }
   }

   /// <summary>Raised when a restart would have to undo fills already booked: the host stops and the run is made again
   /// with the maximum bars back given from the start.</summary>
   public sealed class MaxBarsBackRerunException : Exception
   {
      public MaxBarsBackRerunException(int needed, McStream stream = null)
         : base("[MCHOST][MBB-RERUN] max bars back " + needed.ToString(CultureInfo.InvariantCulture) + (stream == null ? "" : " data " + stream.Number) + " found after fills were booked")
      { Needed = needed; }
      public int Needed { get; }
   }

   public sealed class McBar
   {
      public DateTime Time;          // the bar's close time in the chart's time zone (as the platform stamps bars)
      public DateTime EndUtc;
      public double Open, High, Low, Close, Volume, Ticks, UpTicks, DownTicks;
      public bool LastInSession;
      public int FirstTick, TickCount; // the bar's ticks in the engine's tick store
   }

   internal enum OrderKind { MarketNextBar, MarketThisBar, Limit, Stop, StopLimit }

   /// <summary>An order object of the strategy (OrderCreator): sending it makes it active for the next bar.</summary>
   internal sealed class McOrder : IOrderMarket, IOrderPriced, IOrderStopLimit
   {
      private readonly McEngine _engine;

      public McOrder(McEngine engine, OrderKind kind, SOrderParameters info, int id)
      {
         _engine = engine; Kind = kind; Info = info; ID = id;
      }

      public OrderKind Kind { get; }
      public SOrderParameters Info { get; }
      public int ID { get; }
      public bool IsEntry => Info.Action == EOrderAction.Buy || Info.Action == EOrderAction.SellShort;
      public bool IsBuy => Info.Action == EOrderAction.Buy || Info.Action == EOrderAction.BuyToCover;

      public string DefaultName => Info.Name ?? Info.Action.ToString();

      public void Send() => _engine.Send(this, null, double.NaN, double.NaN, null);
      public void Send(int numLots) => _engine.Send(this, null, double.NaN, double.NaN, numLots);
      public void Send(string newName) => _engine.Send(this, newName, double.NaN, double.NaN, null);
      public void Send(string newName, int numLots) => _engine.Send(this, newName, double.NaN, double.NaN, numLots);
      public void Send(double price) => _engine.Send(this, null, price, double.NaN, null);
      public void Send(double price, int numLots) => _engine.Send(this, null, price, double.NaN, numLots);
      public void Send(string newName, double price) => _engine.Send(this, newName, price, double.NaN, null);
      public void Send(string newName, double price, int numLots) => _engine.Send(this, newName, price, double.NaN, numLots);
      public void Send(double stopPrice, double limitPrice) => _engine.Send(this, null, stopPrice, limitPrice, null);
      public void Send(double stopPrice, double limitPrice, int numLots) => _engine.Send(this, null, stopPrice, limitPrice, numLots);
      public void Send(string newName, double stopPrice, double limitPrice) => _engine.Send(this, newName, stopPrice, limitPrice, null);
      public void Send(string newName, double stopPrice, double limitPrice, int numLots) => _engine.Send(this, newName, stopPrice, limitPrice, numLots);
   }

   /// <summary>One Send of an order: active for one bar.</summary>
   internal sealed class SentOrder
   {
      public McOrder Order;
      public string Name;
      public double Price;      // limit or stop price
      public double Limit;      // the limit of a stop-limit
      public int? Lots;
      public int Seq;
      public bool Done;
      public bool Triggered;    // a stop-limit whose stop was reached
   }

   internal sealed class Entry
   {
      public int Id;
      public string Name;
      public int OrderId;
      public bool Long;
      public int Lots;          // still open
      public int InitialLots;
      public double Price;
      public DateTime Time;
      public int BarIndex;
      public readonly HashSet<string> ExitsDone = new HashSet<string>(StringComparer.Ordinal);
   }

   internal sealed class McOrderRecord : IOrder
   {
      public string Name { get; set; }
      public double Price { get; set; }
      public DateTime Time { get; set; }
      public int BarNumber { get; set; }
      public int Contracts { get; set; }
      public EOrderAction Action { get; set; }
      public bool IsLong { get; set; }
   }

   internal sealed class McTrade : ITrade
   {
      public IOrder EntryOrder { get; set; }
      public IOrder ExitOrder { get; set; }
      public double Profit { get; set; }
      public bool IsOpen { get; set; }
      public bool IsLong { get; set; }
      public double Commission => 0;
      public double CommissionValue => 0;
   }

   /// <summary>A position from its first entry to the moment it is flat again.</summary>
   internal sealed class McPosition : IMarketPosition
   {
      private readonly McEngine _engine;
      public McPosition(McEngine engine) { _engine = engine; }

      public readonly List<Entry> Entries = new List<Entry>();
      public readonly List<McTrade> Closed = new List<McTrade>();
      public bool Long;
      public int FirstBarIndex;
      public double FirstEntryPrice;
      public DateTime FirstEntryTime;
      public double MaxRunUpValue, MaxDrawDownValue;
      public double ClosedProfit;
      public bool IsCurrent;

      public int Value => IsCurrent ? _engine.MarketPosition : 0;
      public int OpenLots => IsCurrent ? Math.Abs(_engine.MarketPosition) : 0;
      public EMarketPositionSide Side => !IsCurrent || _engine.MarketPosition == 0 ? (Entries.Count == 0 ? EMarketPositionSide.Flat : Long ? EMarketPositionSide.Long : EMarketPositionSide.Short)
         : _engine.MarketPosition > 0 ? EMarketPositionSide.Long : EMarketPositionSide.Short;
      public double OpenProfit => IsCurrent ? _engine.OpenProfit : 0;
      public double Profit => ClosedProfit + OpenProfit;
      public double MaxRunUp => MaxRunUpValue;
      public double MaxDrawDown => MaxDrawDownValue;
      public IROList<ITrade> OpenTrades => new ROList<ITrade>(Entries.Where(e => e.Lots > 0).Select(e => (ITrade)new McTrade
      {
         EntryOrder = new McOrderRecord { Name = e.Name, Price = e.Price, Time = e.Time, BarNumber = e.BarIndex, Contracts = e.Lots, IsLong = e.Long,
            Action = e.Long ? EOrderAction.Buy : EOrderAction.SellShort },
         IsOpen = true, IsLong = e.Long, Profit = _engine.EntryOpenProfit(e),
      }).ToList());
      public IROList<ITrade> ClosedTrades => new ROList<ITrade>(Closed.Cast<ITrade>().ToList());
   }

   /// <summary>
   /// Runs one MultiCharts .NET strategy (SignalObject) on bars it builds from the host's ticks.
   ///
   /// Calculation: the strategy is calculated at the close of each bar (CalcBar), from the bar whose index is the
   /// maximum bars back on, with further data series from the first bar at which each of them has its bars back
   /// (Bars.CurrentBar = 1 there). An order sent in CalcBar is active for the next bar only: a
   /// market order for the next bar fills at its first tick (the open), a limit or stop order on the first tick of the
   /// bar's path that reaches its price - at its price, or at the tick's price when the open is already beyond it.
   /// MarketThisBar fills at the close of the bar it is sent on. At one tick the exits of the position held go before
   /// entries at the open; an entry in the opposite direction first closes the position. An exit closes the entries it
   /// names (all, the ones of one entry order, or the position in total), each entry once per exit name, and never more
   /// than is held; an exit sent while flat stays active for the bar and closes an entry made later in it.
   /// Special orders (GenerateStopLoss ...) are active for the next bar like orders and act on the position of the
   /// moment, tick by tick.
   ///
   /// [MBB-AUTO] A reference [n] beyond the maximum bars back raises it to n and runs the study again from the first
   /// bar (MaxBarsBackException) - a fresh strategy object over the stored ticks. When fills were already booked by the
   /// router, the run stops with MaxBarsBackRerunException: the host's caller runs it again with the maximum given.
   /// </summary>
   public sealed class McEngine
   {
      private readonly Type _studyType;
      private readonly IReadOnlyDictionary<string, string> _inputs;
      private readonly IMcOrderRouter _router;
      public McSettings Settings { get; }

      // the data: every tick and every closed bar
      private readonly List<double> _tickPrice = new List<double>();
      private readonly List<DateTime> _tickUtc = new List<DateTime>();
      private readonly List<double> _tickVolume = new List<double>();
      private readonly List<McBar> _bars = new List<McBar>();
      private McBar _forming;
      private double _lastPrice = double.NaN;
      private readonly SortedDictionary<int, McStream> _streams = new SortedDictionary<int, McStream>();

      // the study's run
      private CStudyControl _study;
      private readonly List<CStudyControl> _functions = new List<CStudyControl>();
      private int _barIndex = -1;          // the bar the study sees as current
      private int _mbb;
      private bool _calcAtOpenNextBar;
      private int _pendingCalcBar = -1;    // [CALC-AT-OPEN-NEXT-BAR] bar whose CalcBar runs at the next bar's open
      private bool _replaying;
      private bool _routedAny;
      private int _orderIds;
      private int _sendSeq;
      private List<SentOrder> _sent = new List<SentOrder>();       // sent in the current CalcBar
      private List<SentOrder> _active = new List<SentOrder>();     // active for the forming bar
      private SpecialOrders _specSent = new SpecialOrders();
      private SpecialOrders _specActive = new SpecialOrders();

      // the position
      private readonly List<McPosition> _positions = new List<McPosition>();
      private McPosition _current;
      private int _entryIds;
      private double _closedEquity;
      private double _grossProfit, _grossLoss;
      private int _totalTrades, _winTrades, _lossTrades;
      private double _peakEquity, _maxDrawDown;
      private double _favorable = double.NaN; // best price since the position was opened (trailing special orders)

      public McEngine(Type studyType, IReadOnlyDictionary<string, string> inputs, McSettings settings, IMcOrderRouter router)
      {
         _studyType = studyType ?? throw new ArgumentNullException(nameof(studyType));
         _inputs = inputs ?? new Dictionary<string, string>();
         Settings = settings ?? new McSettings();
         _router = router;
         _mbb = Math.Max(0, Settings.MaxBarsBack);
         foreach (var s in Settings.Streams)
            _streams.Add(s.Number, s);
         StartStudy();
      }

      public int MaxBarsBack => _mbb;
      /// <summary>[FIRST-CALCULATION] The index of the bar the study was first calculated on: its CurrentBar is 1.</summary>
      internal int FirstIndex { get; private set; }
      public int BarsProcessed => _bars.Count;
      public int StrategyTrades => _totalTrades;
      /// <summary>[SIZE-ZERO] entries that were due with no contract: a size the strategy calculates from an amount of money.</summary>
      public int EntriesOfSizeZero { get; private set; }
      public int Restarts { get; private set; }
      public CStudyControl Study => _study;
      internal IReadOnlyList<McBar> Bars => _bars;
      internal int BarIndex => _barIndex;
      internal bool IsRealTime => false;

      /// <summary>[STREAMS] Data series `number`: null for data 1; a number the chart does not have stops the run.</summary>
      internal McStream Stream(int number) => number <= 1 ? null : _streams.TryGetValue(number, out var s) ? s
         : throw new NotSupportedException("[MCSHIM] data stream " + number.ToString(CultureInfo.InvariantCulture)
                                           + ": the run's chart has no such data series (host parameter streams).");
      internal bool HasStream(int number) => number == 1 || _streams.ContainsKey(number);
      internal int MaxStream => _streams.Count == 0 ? 1 : _streams.Keys.Max();
      /// <summary>The bar of data 1 the study is at: in StartCalc the first one it will calculate.</summary>
      internal int CurrentIndex => _barIndex >= 0 ? _barIndex : StartCalcBar;
      internal int StreamIndex(McStream s) => CurrentIndex < 0 ? -1 : s.EndedBy(_bars[CurrentIndex].EndUtc);

      /// <summary>The chart's volume profile: made when a study asks for it, from the first bar on.</summary>
      private PowerLanguage.VolumeProfile.McProfiles _profiles;
      internal PowerLanguage.VolumeProfile.IProfilesCollection Profiles
      {
         get
         {
            if (_profiles == null)
            {
               _profiles = new PowerLanguage.VolumeProfile.McProfiles(Settings.MinMove / Settings.PriceScale);
               for (var i = 0; i < _bars.Count; i++)
                  AddToProfiles(i);
            }
            return _profiles;
         }
      }

      private void AddToProfiles(int index)
      {
         var bar = _bars[index];
         _profiles.Add(index, Enumerable.Range(bar.FirstTick, bar.TickCount).Select(t => (_tickPrice[t], _tickVolume[t])), bar.LastInSession);
      }

      /// <summary>One tick of the host for data series `number`, given before the tick of data 1; the bar as in OnTick.</summary>
      public void OnStreamTick(int number, double price, double volume, DateTime barTime, DateTime barEndUtc, bool lastBarInSession) =>
         _streams[number].Tick(price, volume, barTime, barEndUtc, lastBarInSession);

      // ------------------------------------------------------------------------------------------ study lifecycle

      /// <summary>CurSpecOrdersMode: kept from bar to bar; the special orders of a calculation take the mode at its end.</summary>
      internal ESpecOrdersMode SpecMode { get; set; }

      internal bool IsLastBar(int index) => Settings.LastBarEndUtc.HasValue && index >= 0 && index < _bars.Count
         && _bars[index].EndUtc >= Settings.LastBarEndUtc.Value;

      /// <summary>[CALC-AT-OPEN-NEXT-BAR] the open and time of the bar after the current one: known when the study is
      /// calculated at that bar's first tick.</summary>
      internal double NextBarOpen()
      {
         if (!_calcAtOpenNextBar || _forming == null || _barIndex != _bars.Count - 1)
            throw new InvalidOperationException("[MCSHIM] OpenNextBar needs a strategy calculated at the open of the next bar (CalcAtOpenNextBar).");
         return _forming.Open;
      }

      internal DateTime NextBarTime()
      {
         if (!_calcAtOpenNextBar || _forming == null || _barIndex != _bars.Count - 1)
            throw new InvalidOperationException("[MCSHIM] TimeNextBar needs a strategy calculated at the open of the next bar (CalcAtOpenNextBar).");
         return _forming.Time;
      }

      private void StartStudy()
      {
         _functions.Clear();
         _profiles = null;
         SpecMode = Settings.SpecOrdersMode;
         _barIndex = -1;
         _study = (CStudyControl)Activator.CreateInstance(_studyType, new object[] { this });
         _calcAtOpenNextBar = _studyType.GetCustomAttributes(typeof(CalcAtOpenNextBarAttribute), true)
            .Cast<CalcAtOpenNextBarAttribute>().Any(a => a.Value);
         ApplyInputs(_study);
         _study.McCreate();
         CreateFunctions(0);
         _functionsStarted = 0;
         _started = false;
      }

      private bool _started;

      /// <summary>The bar StartCalc sees as the current one; -1 outside StartCalc.</summary>
      internal int StartCalcBar { get; private set; } = -1;

      /// <summary>[START-CALC-AT-FIRST-BAR] StartCalc runs when the first bar to calculate is complete, directly before
      /// its CalcBar: a chart's bars are loaded when a study starts, and studies read them there (a text placed at
      /// Bars.Time[0]). Series and variables written in StartCalc still count as written before the first bar.</summary>
      private void StartCalc(int index)
      {
         _started = true;
         FirstIndex = index;
         foreach (var s in _streams.Values)
            s.FirstIndex = s.EndedBy(_bars[index].EndUtc);
         StartCalcBar = index;
         try
         {
            _study.McStartCalc();
            StartFunctions();
         }
         finally
         {
            StartCalcBar = -1;
         }
      }

      private int _functionsCreated, _functionsStarted;

      private void CreateFunctions(int from)
      {
         for (var i = from; i < _functions.Count; i++)
            _functions[i].McCreate();
         _functionsCreated = _functions.Count;
      }

      private void StartFunctions()
      {
         for (var i = 0; i < _functions.Count; i++)
         {
            if (i >= _functionsCreated)
            {
               _functions[i].McCreate();
               _functionsCreated = i + 1;
            }
            _functions[i].McStartCalc();
         }
         _functionsStarted = _functions.Count;
      }

      internal void RegisterFunction(CStudyControl function)
      {
         _functions.Add(function);
      }

      /// <summary>A function made after the study started (in StartCalc or CalcBar) is created and started at once.</summary>
      internal void EnsureStarted(CStudyControl function)
      {
         var i = _functions.IndexOf(function);
         if (i < 0 || i < _functionsStarted)
            return;
         while (_functionsStarted <= i)
         {
            var f = _functions[_functionsStarted];
            if (_functionsCreated <= _functionsStarted)
            {
               f.McCreate();
               _functionsCreated = _functionsStarted + 1;
            }
            _functionsStarted++;
            f.McStartCalc();
         }
      }

      private void ApplyInputs(object study)
      {
         foreach (var kv in _inputs)
         {
            var prop = _studyType.GetProperty(kv.Key, BindingFlags.Public | BindingFlags.Instance | BindingFlags.IgnoreCase);
            if (prop == null || !prop.CanWrite)
               throw new ArgumentException($"[MCSHIM] the strategy has no input '{kv.Key}'.");
            var type = Nullable.GetUnderlyingType(prop.PropertyType) ?? prop.PropertyType;
            object value = type.IsEnum ? Enum.Parse(type, kv.Value, true)
               : Convert.ChangeType(kv.Value, type, CultureInfo.InvariantCulture);
            prop.SetValue(study, value);
         }
      }

      /// <summary>[MBB-AUTO] A loop over growing offsets (a function summing Price[0 .. Length - 1] on its first bar)
      /// raises the maximum once per offset; such restarts come early and replay few ticks.</summary>
      private const int MaxRestarts = 1000;

      /// <summary>[MBB-AUTO] start again with the larger maximum and replay the stored ticks.</summary>
      private void Restart(int needed, McStream stream)
      {
         if (!Settings.AutoMaxBarsBack)
            throw new InvalidOperationException(string.Format(CultureInfo.InvariantCulture,
               "[MCSHIM] the strategy references {0} bars back, the maximum bars back is {1}.", needed, stream == null ? _mbb : stream.BarsBack));
         if (_routedAny)
            throw new MaxBarsBackRerunException(needed, stream);
         Restarts++;
         if (Restarts > MaxRestarts)
            throw new InvalidOperationException($"[MCSHIM] max bars back still rises after {MaxRestarts} restarts. No fallback.");
         if (stream == null)
            _mbb = needed;
         else
            stream.BarsBack = needed;
         var ticks = _tickPrice.Count;
         var bars = _bars.ToList();
         var forming = _forming;
         // reset the run's state and replay every closed bar through a fresh study object
         _bars.Clear();
         _forming = null;
         _lastPrice = double.NaN;
         _sent = new List<SentOrder>();
         _active = new List<SentOrder>();
         _specSent = new SpecialOrders();
         _specActive = new SpecialOrders();
         _pendingCalcBar = -1;
         ResetPosition();
         StartStudy();
         _replaying = true;
         try
         {
            foreach (var bar in bars)
            {
               for (var t = bar.FirstTick; t < bar.FirstTick + bar.TickCount; t++)
                  ProcessTick(_tickUtc[t], _tickPrice[t], _tickVolume[t], bar.Time, bar.EndUtc, bar.LastInSession, t, false);
               CloseBar();
            }
            if (forming != null)
               for (var t = forming.FirstTick; t < ticks; t++)
                  ProcessTick(_tickUtc[t], _tickPrice[t], _tickVolume[t], forming.Time, forming.EndUtc, forming.LastInSession, t, false);
         }
         finally
         {
            _replaying = false;
         }
         if (_routedAny)   // the replay made fills in the past: they cannot be booked any more
            throw new MaxBarsBackRerunException(needed, stream);
      }

      private void ResetPosition()
      {
         _positions.Clear();
         _current = null;
         EntriesOfSizeZero = 0;
         _entryIds = 0;
         _closedEquity = 0;
         _grossProfit = _grossLoss = 0;
         _totalTrades = _winTrades = _lossTrades = 0;
         _peakEquity = _maxDrawDown = 0;
         _favorable = double.NaN;
      }

      internal void CheckBarsBack(int barsAgo, McStream stream = null)
      {
         if (barsAgo > (stream == null ? _mbb : stream.BarsBack))
            throw new MaxBarsBackException(barsAgo, stream);
      }

      // ------------------------------------------------------------------------------------------ data in

      /// <summary>One tick of the host. barTime / barEndUtc name the bar the tick belongs to (its close time in chart
      /// time and in UTC); a tick of another bar than the forming one closes the forming bar first.</summary>
      public void OnTick(DateTime utc, double price, double volume, DateTime barTime, DateTime barEndUtc, bool lastBarInSession)
      {
         if (_forming != null && _forming.EndUtc != barEndUtc)
            RunGuarded(CloseBar);
         _tickUtc.Add(utc);
         _tickPrice.Add(price);
         _tickVolume.Add(volume);
         RunGuarded(() => ProcessTick(utc, price, volume, barTime, barEndUtc, lastBarInSession, _tickPrice.Count - 1, true));
      }

      /// <summary>The forming bar is complete (its last tick was given).</summary>
      public void CloseFormingBar()
      {
         if (_forming != null)
            RunGuarded(CloseBar);
      }

      /// <summary>[MBB-AUTO] runs a step of the study; a reference beyond the maximum bars back restarts the run
      /// (the replay includes the step), as often as the maximum keeps rising.</summary>
      private void RunGuarded(Action action)
      {
         MaxBarsBackException needed;
         try
         {
            action();
            return;
         }
         catch (MaxBarsBackException e)
         {
            needed = e;
         }
         while (true)
         {
            try
            {
               Restart(needed.Needed, needed.Stream);
               return;
            }
            catch (MaxBarsBackException e)
            {
               needed = e;
            }
         }
      }

      private void ProcessTick(DateTime utc, double price, double volume, DateTime barTime, DateTime barEndUtc, bool lastInSession,
         int tickIndex, bool live)
      {
         var atOpen = false;
         var prev = _lastPrice;
         if (_forming == null)
         {
            _forming = new McBar
            {
               Time = barTime, EndUtc = barEndUtc, LastInSession = lastInSession,
               Open = price, High = price, Low = price, Close = price, FirstTick = tickIndex,
            };
            atOpen = true;
            // [CALC-AT-OPEN-NEXT-BAR] the previous bar's calculation runs now, with the open of this bar known
            if (_pendingCalcBar >= 0)
            {
               var bar = _pendingCalcBar;
               _pendingCalcBar = -1;
               Calculate(bar, utc);
            }
         }
         else
         {
            _forming.High = Math.Max(_forming.High, price);
            _forming.Low = Math.Min(_forming.Low, price);
            _forming.Close = price;
         }
         _forming.Volume += volume;
         _forming.Ticks += 1;
         if (!double.IsNaN(prev))
         {
            if (price > prev) _forming.UpTicks += 1;
            else if (price < prev) _forming.DownTicks += 1;
         }
         _forming.TickCount = tickIndex - _forming.FirstTick + 1;
         Fills(double.IsNaN(prev) ? price : prev, price, atOpen, utc);
         _lastPrice = price;
         if (_current != null)
            _favorable = double.IsNaN(_favorable) ? price : _current.Long ? Math.Max(_favorable, price) : Math.Min(_favorable, price);
         UpdateEquity(price);
      }

      private void CloseBar()
      {
         var bar = _forming;
         _forming = null;
         _bars.Add(bar);
         var index = _bars.Count - 1;
         if (_profiles != null)
            AddToProfiles(index);
         _active = new List<SentOrder>();
         _specActive = new SpecialOrders();
         if (index < _mbb || _streams.Values.Any(s => s.EndedBy(bar.EndUtc) < s.BarsBack))
            return;
         if (_calcAtOpenNextBar)
            _pendingCalcBar = index;
         else
            Calculate(index, bar.EndUtc);
      }

      /// <summary>The study's calculation for bar `index`, then the orders it sent: MarketThisBar at the bar's close,
      /// the rest active for the next bar.</summary>
      private void Calculate(int index, DateTime utc)
      {
         if (!_started)
            StartCalc(index);
         _barIndex = index;
         _sent = new List<SentOrder>();
         _specSent = new SpecialOrders();
         _study.McCalcBar();
         foreach (var f in _functions.ToList())
            f.McEnsureCalculated();
         _specSent.Mode = SpecMode;
         var bar = _bars[index];
         var thisBar = _sent.Where(s => s.Order.Kind == OrderKind.MarketThisBar).ToList();
         if (thisBar.Count > 0)
            AtPrice(thisBar, bar.Close, utc, index);
         if (_specSent.ExitOnClose && bar.LastInSession && MarketPosition != 0)
            ExitAll("Exit on Close", bar.Close, utc, index);
         _active = _sent.Where(s => s.Order.Kind != OrderKind.MarketThisBar).ToList();
         _specActive = _specSent;
      }

      // ------------------------------------------------------------------------------------------ orders

      internal McOrder CreateOrder(OrderKind kind, SOrderParameters info) => new McOrder(this, kind, info, ++_orderIds);

      internal void Send(McOrder order, string name, double price, double limit, int? lots)
      {
         if (order.Kind == OrderKind.Limit || order.Kind == OrderKind.Stop || order.Kind == OrderKind.StopLimit)
         {
            if (double.IsNaN(price) || double.IsInfinity(price))
               throw new ArgumentException($"[MCSHIM] order '{name ?? order.DefaultName}' sent without a valid price ({price}).");
            if (order.Kind == OrderKind.StopLimit && (double.IsNaN(limit) || double.IsInfinity(limit)))
               throw new ArgumentException($"[MCSHIM] stop-limit order '{name ?? order.DefaultName}' sent without a valid limit ({limit}).");
         }
         if (_barIndex < 0)
            throw new InvalidOperationException("[MCSHIM] an order was sent outside CalcBar.");
         if (order.Kind == OrderKind.Limit)
            price = Tradeable(price, !order.IsBuy);
         else if (order.Kind == OrderKind.Stop || order.Kind == OrderKind.StopLimit)
            price = Tradeable(price, order.IsBuy);
         if (order.Kind == OrderKind.StopLimit)
            limit = Tradeable(limit, !order.IsBuy);
         // the same order object sent again in one calculation replaces its earlier Send
         _sent.RemoveAll(s => s.Order == order);
         _sent.Add(new SentOrder { Order = order, Name = name ?? order.DefaultName, Price = price, Limit = limit, Lots = lots, Seq = ++_sendSeq });
      }

      /// <summary>[TICK-GRID] The first price of the symbol's grid that reaches a level: the one above it for a buy stop and
      /// a sell limit, the one below it for a sell stop and a buy limit. A level a strategy calculates (an average of closes,
      /// a percentage) is seldom a price the symbol trades at.</summary>
      private double Tradeable(double level, bool above)
      {
         var ticks = level * Settings.PriceScale / Settings.MinMove;
         var near = Math.Round(ticks);
         var on = Math.Abs(ticks - near) < 1e-5 ? near : above ? Math.Ceiling(ticks) : Math.Floor(ticks);
         return on * Settings.MinMove / Settings.PriceScale;
      }

      internal SpecialOrders Special => _specSent;

      private int LotsOf(SentOrder s)
      {
         var c = s.Order.Info.Lots;
         switch (c.McKind)
         {
            case Contracts.Kind.Fixed: return c.McLots;
            case Contracts.Kind.UserSpecified: return s.Lots ?? Settings.DefaultLots;
            default: return s.Lots ?? Settings.DefaultLots;
         }
      }

      /// <summary>Market orders at one price (the open of a bar, or the close for MarketThisBar): exits of the position
      /// held first, then entries, each group in the order they were sent.</summary>
      private void AtPrice(List<SentOrder> orders, double price, DateTime utc, int barIndex)
      {
         foreach (var s in orders.Where(o => !o.Order.IsEntry).OrderBy(o => o.Seq))
         {
            TryExit(s, price, utc, barIndex);
            s.Done = true;
         }
         foreach (var s in orders.Where(o => o.Order.IsEntry).OrderBy(o => o.Seq))
         {
            TryEntry(s, price, utc, barIndex);
            s.Done = true;
         }
      }

      /// <summary>The fills of one tick: the path moved from `from` to `to` (at a bar's open it jumped there).</summary>
      private void Fills(double from, double to, bool atOpen, DateTime utc)
      {
         var barIndex = _bars.Count;   // the forming bar's index
         if (atOpen)
         {
            var market = _active.Where(s => s.Order.Kind == OrderKind.MarketNextBar && !s.Done).ToList();
            if (market.Count > 0)
               AtPrice(market, to, utc, barIndex);
         }
         var up = to >= from;
         for (var guard = 0; guard < 200; guard++)
         {
            var candidates = new List<FillCandidate>();
            foreach (var s in _active)
            {
               if (s.Done || s.Order.Kind == OrderKind.MarketNextBar)
                  continue;
               if (!s.Order.IsEntry && !HasExitTarget(s))
                  continue;
               if (s.Order.IsEntry && !EntryAllowed(s))
                  continue;
               var c = Check(s, from, to, atOpen);
               if (c != null)
                  candidates.Add(c);
            }
            if (MarketPosition != 0)   // a special exit whose level is not reached at this tick yields null
               candidates.AddRange(SpecialFillCandidates(from, to, atOpen).Where(c => c != null));
            if (candidates.Count == 0)
               return;
            var next = candidates
               .OrderBy(c => c.Rank)
               .ThenBy(c => c.Rank == 0 ? 0 : up ? c.Level : -c.Level)
               .ThenBy(c => c.Order?.Seq ?? 0)
               .First();
            if (next.Special != null)
            {
               ExitAll(next.Special, next.FillPrice, utc, barIndex);
               continue;
            }
            if (next.Order.Order.IsEntry)
            {
               TryEntry(next.Order, next.FillPrice, utc, barIndex);
               next.Order.Done = true;
            }
            else if (!TryExit(next.Order, next.FillPrice, utc, barIndex))
               return;   // nothing it could close: no progress possible at this tick
         }
         throw new InvalidOperationException("[MCSHIM] more than 200 fills at one tick. No fallback.");
      }

      /// <summary>Whether a limit / stop / stop-limit order fills on the move from -> to, and at which price.</summary>
      private static FillCandidate Check(SentOrder s, double from, double to, bool atOpen)
      {
         var buy = s.Order.IsBuy;
         switch (s.Order.Kind)
         {
            case OrderKind.Limit:
               return Level(s, s.Price, buy ? to <= s.Price : to >= s.Price, buy ? from > s.Price : from < s.Price, to, atOpen);
            case OrderKind.Stop:
               return Level(s, s.Price, buy ? to >= s.Price : to <= s.Price, buy ? from < s.Price : from > s.Price, to, atOpen);
            case OrderKind.StopLimit:
               if (!s.Triggered)
               {
                  var reached = buy ? to >= s.Price : to <= s.Price;
                  if (!reached)
                     return null;
                  s.Triggered = true;
                  var crossed = !atOpen && (buy ? from < s.Price : from > s.Price);
                  var at = crossed ? s.Price : to;
                  // the limit part takes the price where the stop was reached
                  if (buy ? at <= s.Limit : at >= s.Limit)
                     return new FillCandidate { Order = s, FillPrice = at, Rank = crossed ? 1 : 0, Level = at };
                  from = at;
               }
               return Level(s, s.Limit, buy ? to <= s.Limit : to >= s.Limit, buy ? from > s.Limit : from < s.Limit, to, atOpen);
         }
         return null;
      }

      private static FillCandidate Level(SentOrder s, double level, bool reached, bool crossedFromOtherSide, double to, bool atOpen)
      {
         if (!reached)
            return null;
         var crossed = !atOpen && crossedFromOtherSide;
         return new FillCandidate { Order = s, FillPrice = crossed ? level : to, Rank = crossed ? 1 : 0, Level = level };
      }

      // ------------------------------------------------------------------------------------------ position

      public int MarketPosition => _current == null ? 0 : (_current.Long ? 1 : -1) * _current.Entries.Sum(e => e.Lots);

      public double AvgEntryPrice
      {
         get
         {
            if (_current == null) return 0;
            var lots = _current.Entries.Sum(e => e.Lots);
            return lots == 0 ? 0 : _current.Entries.Sum(e => e.Price * e.Lots) / lots;
         }
      }

      public double OpenProfit => _current == null || double.IsNaN(_lastPrice) ? 0 : _current.Entries.Sum(EntryOpenProfit);

      internal double EntryOpenProfit(Entry e) => (e.Long ? _lastPrice - e.Price : e.Price - _lastPrice) * e.Lots * Settings.BigPointValue;

      public double ClosedEquity => _closedEquity;
      public double GrossProfit => _grossProfit;
      public double GrossLoss => _grossLoss;
      public int TotalTrades => _totalTrades;
      public int WinTrades => _winTrades;
      public int LossTrades => _lossTrades;
      public double MaxDrawDown => _maxDrawDown;

      /// <summary>The position `ago` positions back: 0 = the current one (flat: an empty one), 1 = the one before.</summary>
      internal McPosition PositionAgo(int ago)
      {
         if (ago == 0)
            return _current ?? new McPosition(this);
         var i = _positions.Count - ago - (_current != null ? 1 : 0);
         return i >= 0 && i < _positions.Count ? _positions[i] : null;
      }

      internal IReadOnlyList<McPosition> Positions => _positions;
      internal McPosition Current => _current;

      private bool EntryAllowed(SentOrder s)
      {
         var buy = s.Order.Info.Action == EOrderAction.Buy;
         if (_current == null || _current.Long != buy)
            return true;
         return _current.Entries.Count(e => e.Lots > 0) < Settings.MaxEntriesSameDirection;
      }

      private bool TryEntry(SentOrder s, double price, DateTime utc, int barIndex)
      {
         if (!EntryAllowed(s))
            return false;
         var buy = s.Order.Info.Action == EOrderAction.Buy;
         var lots = LotsOf(s);
         if (lots <= 0)
         {
            EntriesOfSizeZero++;
            return false;
         }
         if (_current != null && _current.Long != buy)
            ExitAll(s.Name, price, utc, barIndex);   // the entry reverses: the position closes first
         if (_current == null)
         {
            _current = new McPosition(this) { Long = buy, FirstBarIndex = barIndex, FirstEntryPrice = price, FirstEntryTime = TimeOf(utc), IsCurrent = true };
            _positions.Add(_current);
            _favorable = price;
         }
         var entry = new Entry
         {
            Id = ++_entryIds, Name = s.Name, OrderId = s.Order.ID, Long = buy, Lots = lots, InitialLots = lots, Price = price,
            Time = TimeOf(utc), BarIndex = barIndex,
         };
         _current.Entries.Add(entry);
         Route(buy ? lots : -lots, price, "MC entry " + s.Name);
         return true;
      }

      private bool HasExitTarget(SentOrder s)
      {
         if (_current == null)
            return false;
         var sellsLong = s.Order.Info.Action == EOrderAction.Sell;
         if (_current.Long != sellsLong)
            return false;
         return Targets(s).Any();
      }

      private IEnumerable<Entry> Targets(SentOrder s)
      {
         var exit = s.Order.Info.ExitInfo;
         var open = _current.Entries.Where(e => e.Lots > 0 && !e.ExitsDone.Contains(s.Name));
         if (exit.McKind == OrderExit.Kind.FromEntry)
         {
            var id = exit.McEntry?.ID ?? -1;
            open = open.Where(e => e.OrderId == id);
         }
         return open.ToList();
      }

      private bool TryExit(SentOrder s, double price, DateTime utc, int barIndex)
      {
         if (!HasExitTarget(s))
            return false;
         var exit = s.Order.Info.ExitInfo;
         var defaultSize = s.Order.Info.Lots.McKind == Contracts.Kind.Default && s.Lots == null;
         var lots = LotsOf(s);
         var any = false;
         if (exit.McKind == OrderExit.Kind.Total)
         {
            var left = defaultSize ? int.MaxValue : lots;
            foreach (var e in Targets(s))
            {
               if (left <= 0) break;
               var n = Math.Min(left, e.Lots);
               Close(e, n, s.Name, price, utc, barIndex);
               left -= n;
               any = true;
            }
         }
         else
         {
            foreach (var e in Targets(s))
            {
               var n = defaultSize ? e.Lots : Math.Min(lots, e.Lots);
               Close(e, n, s.Name, price, utc, barIndex);
               e.ExitsDone.Add(s.Name);
               any = true;
            }
         }
         if (any)
            s.Done = true;
         AfterExit();
         return any;
      }

      internal void ExitAll(string name, double price, DateTime utc, int barIndex)
      {
         if (_current == null)
            return;
         foreach (var e in _current.Entries.Where(e => e.Lots > 0).ToList())
            Close(e, e.Lots, name, price, utc, barIndex);
         AfterExit();
      }

      private void AfterExit()
      {
         if (_current != null && _current.Entries.All(e => e.Lots == 0))
         {
            _current.IsCurrent = false;
            _current = null;
            _favorable = double.NaN;
         }
      }

      private void Close(Entry e, int lots, string exitName, double price, DateTime utc, int barIndex)
      {
         if (lots <= 0)
            return;
         e.Lots -= lots;
         var pnl = (e.Long ? price - e.Price : e.Price - price) * lots * Settings.BigPointValue;
         _closedEquity += pnl;
         _current.ClosedProfit += pnl;
         _totalTrades++;
         if (pnl > 0) { _winTrades++; _grossProfit += pnl; }
         else if (pnl < 0) { _lossTrades++; _grossLoss += pnl; }
         _current.Closed.Add(new McTrade
         {
            EntryOrder = new McOrderRecord { Name = e.Name, Price = e.Price, Time = e.Time, BarNumber = e.BarIndex, Contracts = lots, IsLong = e.Long,
               Action = e.Long ? EOrderAction.Buy : EOrderAction.SellShort },
            ExitOrder = new McOrderRecord { Name = exitName, Price = price, Time = TimeOf(utc), BarNumber = barIndex, Contracts = lots, IsLong = !e.Long,
               Action = e.Long ? EOrderAction.Sell : EOrderAction.BuyToCover },
            Profit = pnl, IsLong = e.Long,
         });
         Route(e.Long ? -lots : lots, price, "MC exit " + exitName + " from " + e.Name);
      }

      private void Route(int signedLots, double price, string tag)
      {
         if (_replaying)
         {
            _routedAny = true;   // a fill in the past: Restart() stops the run
            return;
         }
         _routedAny = true;
         _router?.Route(signedLots, price, tag);
      }

      private void UpdateEquity(double price)
      {
         var equity = _closedEquity + OpenProfit;
         if (equity > _peakEquity) _peakEquity = equity;
         _maxDrawDown = Math.Min(_maxDrawDown, equity - _peakEquity);
         if (_current != null)
         {
            var open = OpenProfit;
            _current.MaxRunUpValue = Math.Max(_current.MaxRunUpValue, open);
            _current.MaxDrawDownValue = Math.Min(_current.MaxDrawDownValue, open);
         }
      }

      private DateTime TimeOf(DateTime utc)
      {
         // the chart time of a fill: the forming bar's offset between chart time and UTC
         var bar = _forming ?? (_bars.Count > 0 ? _bars[_bars.Count - 1] : null);
         return bar == null ? utc : utc + (bar.Time - bar.EndUtc);
      }

      // ------------------------------------------------------------------------------------------ special orders

      internal sealed class SpecialOrders
      {
         public double StopLoss = double.NaN, ProfitTarget = double.NaN, BreakEven = double.NaN;
         public double PercentTrailingAmount = double.NaN, PercentTrailingPct = double.NaN, DollarTrailing = double.NaN;
         public double StopLossPt = double.NaN, ProfitTargetPt = double.NaN;
         public double PercentTrailingPtAmount = double.NaN, PercentTrailingPtPct = double.NaN;
         public ESpecOrdersMode Mode;
         public bool ExitOnClose;
      }

      private IEnumerable<FillCandidate> SpecialFillCandidates(double from, double to, bool atOpen)
      {
         var sp = _specActive;
         var lots = Math.Abs(MarketPosition);
         if (lots == 0)
            yield break;
         var longPos = _current.Long;
         var entry = AvgEntryPrice;
         var bpv = Settings.BigPointValue;
         double Dist(double amount) => sp.Mode == ESpecOrdersMode.PerPosition ? amount / (lots * bpv) : amount / bpv;
         FillCandidate Reached(string name, double level, bool above)
         {
            level = Tradeable(level, above);
            return (above ? Level(null, level, to >= level, from < level, to, atOpen) : Level(null, level, to <= level, from > level, to, atOpen))
               ?.Named(name);
         }
         FillCandidate Stop(string name, double level) => Reached(name, level, !longPos);
         FillCandidate Target(string name, double level) => Reached(name, level, longPos);
         var fav = double.IsNaN(_favorable) ? entry : _favorable;
         var bestGain = longPos ? fav - entry : entry - fav;   // in price per contract
         if (!double.IsNaN(sp.StopLoss))
            yield return Stop("Stop Loss", longPos ? entry - Dist(sp.StopLoss) : entry + Dist(sp.StopLoss));
         if (!double.IsNaN(sp.StopLossPt))
            yield return Stop("Stop Loss", longPos ? entry - sp.StopLossPt : entry + sp.StopLossPt);
         if (!double.IsNaN(sp.ProfitTarget))
            yield return Target("Profit Target", longPos ? entry + Dist(sp.ProfitTarget) : entry - Dist(sp.ProfitTarget));
         if (!double.IsNaN(sp.ProfitTargetPt))
            yield return Target("Profit Target", longPos ? entry + sp.ProfitTargetPt : entry - sp.ProfitTargetPt);
         if (!double.IsNaN(sp.BreakEven) && bestGain >= Dist(sp.BreakEven))
            yield return Stop("Breakeven Stop", entry);
         if (!double.IsNaN(sp.DollarTrailing))
            yield return Stop("Dollar Trailing", longPos ? fav - Dist(sp.DollarTrailing) : fav + Dist(sp.DollarTrailing));
         if (!double.IsNaN(sp.PercentTrailingAmount) && bestGain >= Dist(sp.PercentTrailingAmount))
         {
            var keep = bestGain * (1 - sp.PercentTrailingPct / 100.0);
            yield return Stop("Pct Trailing", longPos ? entry + keep : entry - keep);
         }
         if (!double.IsNaN(sp.PercentTrailingPtAmount) && bestGain >= sp.PercentTrailingPtAmount)
         {
            var keep = bestGain * (1 - sp.PercentTrailingPtPct / 100.0);
            yield return Stop("Pct Trailing", longPos ? entry + keep : entry - keep);
         }
      }

      // ------------------------------------------------------------------------------------------ out

      internal void Print(string text)
      {
         if (!_replaying)
            Settings.Output?.Invoke(text);
      }
   }

   internal sealed class FillCandidate
   {
      public SentOrder Order;
      public string Special;
      public double FillPrice;
      public int Rank;        // 0 = beyond at this tick (gap / open), 1 = reached on the way
      public double Level;

      public FillCandidate Named(string special)
      {
         Special = special;
         return this;
      }
   }
}
