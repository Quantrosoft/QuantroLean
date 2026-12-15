/*
MIT License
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

#if WFOCORE && TDSCOMMONS_LEDGER
using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text.Json;
using WfoCore;

namespace QuantroLean.Lean.WfoHost
{
    /// <summary>
    /// The trial ledger of the walk-forward (WfoCore's IWfoTrialLedger): every parameter set a window evaluates and the
    /// chosen procedure's stitched test path become rows of the algorithm's ledger (TdsCommons OosTrialLedger: one file
    /// per run under %LOCALAPPDATA%\Quantrosoft\OosGuard\trials\&lt;algorithm&gt;), and the stitched path gets the
    /// overfitting measures from TdsCommons CoFu: the number of procedures N tried on the same symbols and the variance V
    /// of their Sharpe ratios (OosTrialLedger.CountProcedures), the expected maximum Sharpe of N trials, the probabilistic
    /// Sharpe ratio against 0, the Deflated Sharpe ratio and the minimum track record length. The same calls as the Pine
    /// host and ctrader-cli's wfo; no formula here. The daily equity P&amp;L of a trial is the child report's
    /// equityRatios.periods.daily. TdsCommons is Quantrosoft's library: LeanWfoHost.csproj links OosTrialLedger.cs,
    /// CoFu.Ratios.cs and CoFu.Overfit.cs when it finds them; without them the walk-forward runs the same and its summary
    /// says "overfit": null.
    /// </summary>
    public sealed partial class LeanWfoHost : IWfoTrialLedger
    {
        private readonly object _ledgerLock = new();
        private TdsCommons.OosTrialRow? _ledgerTemplate;
        private readonly HashSet<string> _runSets = new(StringComparer.Ordinal);
        private string _firstReportSymbol = "";

        /// <summary>One evaluated set ("set": is / oos) or the stitched test path ("procedure") as a row of the ledger.
        /// sharpeDaily is CoFu.SharpeMoments of the trial's daily equity P&amp;L (per period, not annualized). A row that
        /// cannot be built or written stops the walk-forward (exit code 3).</summary>
        public void Trial(WfoTrial trial)
        {
            try
            {
                lock (_ledgerLock)
                {
                    if (_firstReportSymbol.Length == 0 && trial.Report.Length > 0 && File.Exists(trial.Report))
                        _firstReportSymbol = ReadReportSymbol(trial.Report);
                    TdsCommons.OosTrialRow t = EnsureLedger();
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
                        // the walk-forward's days are UTC days for this host (--start/--end read as UTC dates)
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

        /// <summary>The overfitting measures of the stitched test path. The first procedure of an algorithm on its symbols
        /// has N = 1 and no V: the expected maximum Sharpe is 0 and the Deflated Sharpe ratio is the probabilistic Sharpe
        /// ratio against 0. No probability of backtest overfitting (no trials-by-periods matrix here).</summary>
        public WfoOverfit? Overfit(WfoTrial stitched)
        {
            try
            {
                lock (_ledgerLock)
                {
                    TdsCommons.OosTrialRow t = EnsureLedger();
                    List<TdsCommons.OosTrialRow> rows = TdsCommons.OosTrialLedger.ReadBot(t.Bot, out int files);
                    (int n, double v) = TdsCommons.OosTrialLedger.CountProcedures(rows, t.Symbols);
                    List<double> pnl = stitched.DailyPnl?.Select(p => p.Pnl).ToList() ?? new List<double>();
                    var m = TdsCommons.CoFu.SharpeMoments(pnl);
                    bool single = n == 1 && double.IsNaN(v);
                    double vUsed = single ? 0.0 : v;
                    var notes = new List<string> { "PBO not computed (LeanWfoHost wfo builds no trials-by-periods matrix)" };
                    if (single)
                        notes.Add("the first procedure of this algorithm and these symbols: SR0 = 0, the DSR is the PSR against 0");
                    if (stitched.DailyPnl == null)
                        notes.Add("no daily equity P&L of the test windows");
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

        /// <summary>The fixed part of every row, once: the algorithm is the bot (bot = its type name; tuple = the SHA-256 of
        /// the algorithm file, which is also the config hash), the engine is the launcher assembly, the symbol is the one the
        /// first report named (else the type name) and the data source the algorithm file with its SHA-256.</summary>
        private TdsCommons.OosTrialRow EnsureLedger()
        {
            if (_ledgerTemplate != null)
                return _ledgerTemplate;
            if (_algoTypeName.Length == 0)
                throw new WfoStopException("trial ledger: the algorithm identity is known after Resolve");
            var t = new TdsCommons.OosTrialRow { Level = "set", Bot = _algoTypeName };
            TdsCommons.OosTrialLedger.Folder(t.Bot);   // refuses a name that is no plain folder name

            string launcherDir = Path.GetDirectoryName(BacktestCommand.Launcher(_options))!;
            string algoFile = _algoLocation.Length > 0 ? Path.GetFullPath(Path.Combine(launcherDir, _algoLocation)) : "";
            string algoSha = algoFile.Length > 0 && File.Exists(algoFile)
                ? TdsCommons.OosTrialLedger.Sha256Hex(File.ReadAllBytes(algoFile))
                : throw new WfoStopException($"trial ledger: the algorithm file {(_algoLocation.Length > 0 ? algoFile : "(no algorithm-location)")} was not found");
            t.Tuple["algorithmSha256"] = algoSha;
            t.Tuple["language"] = _algoLanguage;
            t.ConfigSha256 = algoSha;

            string Sha12(string file)
            {
                string path = Path.Combine(launcherDir, file);
                if (!File.Exists(path))
                    throw new WfoStopException($"trial ledger: {file} not found next to QuantroLeanLauncher in {launcherDir}");
                return TdsCommons.OosTrialLedger.Sha256Hex(File.ReadAllBytes(path)).Substring(0, 12);
            }
            t.Engine = "LeanWfoHost launcher " + Sha12("QuantroLeanLauncher.dll");

            string symbol = _firstReportSymbol.Length > 0 ? _firstReportSymbol : _algoTypeName;
            t.Symbols = new[] { symbol };
            t.DataMode = "lean " + _algoLanguage;
            t.DataSource = Path.GetFileName(algoFile) + " sha256 " + algoSha.Substring(0, 12);
            t.RunId = TdsCommons.OosTrialLedger.RunId(_startUtc, Environment.ProcessId);
            _ledgerTemplate = t;
            Console.WriteLine("[TRIAL-LEDGER] wfo: every evaluated set and the stitched test path are trials of " + t.Bot
                + " (algorithm sha256 " + algoSha.Substring(0, 12) + ", " + symbol + ") in " + TdsCommons.OosTrialLedger.FilePath(t.Bot, t.RunId)
                + "; wfo_summary.json gets overfit of the stitched path");
            return t;
        }

        /// <summary>The primary symbol of a child report (main.symbol, else the first history item's symbol); "" when none.</summary>
        private static string ReadReportSymbol(string reportPath)
        {
            try
            {
                using JsonDocument doc = JsonDocument.Parse(File.ReadAllBytes(reportPath));
                JsonElement root = doc.RootElement;
                if (root.TryGetProperty("main", out JsonElement main) && main.TryGetProperty("symbol", out JsonElement sym)
                    && sym.ValueKind == JsonValueKind.String && sym.GetString() is { Length: > 0 } s)
                    return s;
                if (root.TryGetProperty("history", out JsonElement hist) && hist.TryGetProperty("items", out JsonElement items)
                    && items.ValueKind == JsonValueKind.Array && items.GetArrayLength() > 0
                    && items[0].TryGetProperty("symbol", out JsonElement hs) && hs.ValueKind == JsonValueKind.String && hs.GetString() is { Length: > 0 } hsv)
                    return hsv;
            }
            catch { /* the symbol is a convenience for the ledger; a report we cannot read falls back to the type name */ }
            return "";
        }
    }
}
#endif
