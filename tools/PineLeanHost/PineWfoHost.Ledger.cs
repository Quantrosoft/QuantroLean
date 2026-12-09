/*
MIT License
Copyright (c) 2025 Quantrosoft Pte. Ltd.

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

#if WFOCORE && TDSCOMMONS_LEDGER
using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using QuantroLean.Pine.Runtime;
using WfoCore;

namespace QuantroLean.Pine.LeanHost
{
    /// <summary>
    /// The trial ledger of the walk-forward (WfoCore's IWfoTrialLedger): every parameter set a window evaluates and the chosen
    /// procedure's stitched test path become rows of the strategy's ledger (TdsCommons OosTrialLedger: one file per run under
    /// %LOCALAPPDATA%\Quantrosoft\OosGuard\trials\&lt;script name&gt;), and the stitched path gets the overfitting measures from
    /// TdsCommons CoFu: the number of procedures N tried on the same symbols and the variance V of their Sharpe ratios
    /// (OosTrialLedger.CountProcedures), the expected maximum Sharpe of N trials, the probabilistic Sharpe ratio against 0, the
    /// Deflated Sharpe ratio and the minimum track record length. The same calls as ctrader-cli's wfo; no formula here. The
    /// daily equity P&amp;L of a trial is the child report's equityRatios.periods.daily (the Pine host with TdsCommons).
    /// TdsCommons is Quantrosoft's library: PineLeanHost.csproj links OosTrialLedger.cs, CoFu.Ratios.cs and CoFu.Overfit.cs
    /// when it finds them; without them the walk-forward runs the same and its summary says "overfit": null.
    /// </summary>
    public sealed partial class PineWfoHost : IWfoTrialLedger
    {
        private readonly object _ledgerLock = new object();
        private TdsCommons.OosTrialRow? _ledgerTemplate;
        private readonly HashSet<string> _runSets = new HashSet<string>(StringComparer.Ordinal);

        /// <summary>One evaluated set ("set": is / oos) or the stitched test path ("procedure") as a row of the ledger. sharpeDaily
        /// is CoFu.SharpeMoments of the trial's daily equity P&amp;L (per period, not annualized). A row that cannot be built or
        /// written stops the walk-forward (exit code 3).</summary>
        public void Trial(WfoTrial trial)
        {
            try
            {
                lock (_ledgerLock)
                {
                    var t = EnsureLedger();
                    double? sharpe = null;
                    int periods = 0;
                    if (trial.DailyPnl != null)
                    {
                        var m = TdsCommons.CoFu.SharpeMoments(trial.DailyPnl.Select(p => p.Pnl).ToList());
                        periods = m.n;
                        if (double.IsFinite(m.sharpe))
                            sharpe = m.sharpe;
                    }
                    var row = new TdsCommons.OosTrialRow
                    {
                        Level = trial.Level,
                        Bot = t.Bot,
                        RunId = t.RunId,
                        Tuple = new Dictionary<string, string>(t.Tuple),
                        ConfigSha256 = t.ConfigSha256,
                        Engine = t.Engine,
                        DataMode = t.DataMode,
                        Symbols = t.Symbols,
                        DataSource = t.DataSource,
                        ProcedureText = trial.ProcedureText,
                        ProcedureId = TdsCommons.OosTrialLedger.ProcedureId(trial.ProcedureText),
                        WindowIndex = trial.WindowIndex,
                        WindowPart = trial.WindowPart,
                        // the walk-forward's days are UTC days for this host (the chart window keeps the bars that open from
                        // --start 00:00 UTC to the end of --end)
                        WindowFromUtc = DateTime.SpecifyKind(trial.WindowFromDay.Date, DateTimeKind.Utc),
                        WindowToUtc = DateTime.SpecifyKind(trial.WindowToDayExclusive.Date, DateTimeKind.Utc),
                        ParamsHash = TdsCommons.OosTrialLedger.ParamsHash(trial.Parameters),
                        Fitness = trial.Fitness,
                        SharpeDaily = sharpe,
                        Periods = periods,
                        Trades = trial.Trades,
                        WrittenUtc = DateTime.UtcNow,
                    };
                    TdsCommons.OosTrialLedger.Append(row);
                    if (row.Level == "set")
                        _runSets.Add(row.ParamsHash);
                }
            }
            catch (Exception ex) when (ex is not WfoStopException)
            {
                throw new WfoStopException($"trial ledger: the row of {trial.Level} {trial.WindowPart} w{trial.WindowIndex} cannot be written - "
                    + ex.GetType().Name + ": " + ex.Message);
            }
        }

        /// <summary>The overfitting measures of the stitched test path. The first procedure of a strategy on its symbols has
        /// N = 1 and no V: the expected maximum Sharpe is 0 and the Deflated Sharpe ratio is the probabilistic Sharpe ratio
        /// against 0. No probability of backtest overfitting (no trials-by-periods matrix here).</summary>
        public WfoOverfit? Overfit(WfoTrial stitched)
        {
            try
            {
                lock (_ledgerLock)
                {
                    var t = EnsureLedger();
                    var rows = TdsCommons.OosTrialLedger.ReadBot(t.Bot, out int files);
                    (int n, double v) = TdsCommons.OosTrialLedger.CountProcedures(rows, t.Symbols);
                    var pnl = stitched.DailyPnl?.Select(p => p.Pnl).ToList() ?? new List<double>();
                    var m = TdsCommons.CoFu.SharpeMoments(pnl);
                    bool single = n == 1 && double.IsNaN(v);
                    double vUsed = single ? 0.0 : v;
                    var notes = new List<string> { "PBO not computed (PineLeanHost wfo builds no trials-by-periods matrix)" };
                    if (single)
                        notes.Add("the first procedure of this strategy and these symbols: SR0 = 0, the DSR is the PSR against 0");
                    if (stitched.DailyPnl == null)
                        notes.Add("no daily equity P&L of the test windows (the Pine host was built without TdsCommons)");
                    return new WfoOverfit
                    {
                        TrialsProcedures = n,
                        TrialsSets = _runSets.Count,
                        SharpeVariance = v,
                        Periods = m.n,
                        SharpeDaily = m.sharpe,
                        Skew = m.skew,
                        Kurt = m.kurt,
                        ExpectedMaxSharpe = TdsCommons.CoFu.ExpectedMaxSharpe(n, vUsed),
                        Psr0 = TdsCommons.CoFu.ProbabilisticSharpe(m.sharpe, 0.0, m.n, m.skew, m.kurt),
                        Dsr = TdsCommons.CoFu.DeflatedSharpe(m.sharpe, m.n, m.skew, m.kurt, n, vUsed),
                        MinTrackRecordLength = TdsCommons.CoFu.MinTrackRecordLength(m.sharpe, m.skew, m.kurt, 0.0, 0.95),
                        Pbo = null,
                        Ledger = new WfoLedgerInfo { Folder = TdsCommons.OosTrialLedger.Folder(t.Bot), Files = files, Rows = rows.Count, Malformed = 0 },
                        Note = string.Join("; ", notes),
                    };
                }
            }
            catch (Exception ex) when (ex is not WfoStopException)
            {
                throw new WfoStopException("trial ledger: the overfit of the stitched path cannot be computed - " + ex.GetType().Name + ": " + ex.Message);
            }
        }

        /// <summary>The fixed part of every row, once: the strategy is the script (bot = its file name without extension, tuple =
        /// its SHA-256; the base configuration is the script's own defaults, so the config hash is the same), the engine is the
        /// Pine launcher's compiler, runtime and host assemblies, the symbol is the chart's (its sidecar JSON, else
        /// --prefix:--ticker) and the data source the bars file with its SHA-256.</summary>
        private TdsCommons.OosTrialRow EnsureLedger()
        {
            if (_ledgerTemplate != null)
                return _ledgerTemplate;
            if (_script.Length == 0 || _bars.Length == 0)
                throw new WfoStopException("trial ledger: the script and the bars are known after Resolve");
            var t = new TdsCommons.OosTrialRow { Level = "set", Bot = Path.GetFileNameWithoutExtension(_script) };
            TdsCommons.OosTrialLedger.Folder(t.Bot);   // refuses a name that is no plain folder name
            string scriptSha = TdsCommons.OosTrialLedger.Sha256Hex(File.ReadAllBytes(_script));
            t.Tuple["scriptSha256"] = scriptSha;
            t.ConfigSha256 = scriptSha;

            string launcherDir = Path.GetDirectoryName(BacktestCommand.Launcher(_options))!;
            string Sha12(string file)
            {
                string path = Path.Combine(launcherDir, file);
                if (!File.Exists(path))
                    throw new WfoStopException($"trial ledger: {file} not found next to the Pine launcher in {launcherDir}");
                return TdsCommons.OosTrialLedger.Sha256Hex(File.ReadAllBytes(path)).Substring(0, 12);
            }
            t.Engine = "PineLeanHost compiler " + Sha12("QuantroLean.Pine.Compiler.dll") + " runtime " + Sha12("QuantroLean.Pine.Runtime.dll")
                + " host " + Sha12("QuantroLean.Pine.Host.dll");

            string symbol;
            string source;
            if (PineBarsFile.TryLoadSidecar(_bars) is { } chart)
                (symbol, source) = (chart.Symbol.TickerId, chart.Source.Length > 0 ? chart.Source : "source not named");
            else if (_options.TryGetValue("ticker", out var ticker) && ticker.Length > 0)
                (symbol, source) = ((_options.TryGetValue("prefix", out var prefix) && prefix.Length > 0 ? prefix + ":" : "") + ticker, "source not named");
            else
                throw new WfoStopException("trial ledger: the chart's symbol is not known (no sidecar JSON next to the bars and no --ticker)");
            t.Symbols = new[] { symbol };
            t.DataMode = "chart bars" + (_options.TryGetValue("feeds", out var feeds) && feeds.Length > 0 ? " + feeds" : "");
            t.DataSource = Path.GetFileName(_bars) + " sha256 " + TdsCommons.OosTrialLedger.Sha256Hex(File.ReadAllBytes(_bars)).Substring(0, 12)
                + " (" + source + ")";
            t.RunId = TdsCommons.OosTrialLedger.RunId(_startUtc, Environment.ProcessId);
            _ledgerTemplate = t;
            Console.WriteLine("[TRIAL-LEDGER] wfo: every evaluated set and the stitched test path are trials of " + t.Bot + " (script sha256 "
                + scriptSha.Substring(0, 12) + ", " + symbol + ") in " + TdsCommons.OosTrialLedger.FilePath(t.Bot, t.RunId)
                + "; wfo_summary.json gets overfit of the stitched path");
            return t;
        }
    }
}
#endif
