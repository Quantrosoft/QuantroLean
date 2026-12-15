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

using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Text;
using System.Text.Json;
using System.Text.Json.Nodes;

namespace QuantroLean.Lean.WfoHost
{
    /// <summary>
    /// `LeanWfoHost backtest`: one backtest of a C# or Python Lean algorithm through QuantroLeanLauncher. The launcher's
    /// own config.json is the base; this command sets the algorithm's identity (type name, language, location), its Lean
    /// parameters and its results folder (&lt;report&gt;.lean next to the report), so any number of backtests run side by
    /// side. --start / --end are passed to the algorithm as the parameters wfo-start / wfo-end (yyyy-MM-dd); a
    /// walk-forward-ready algorithm reads them to set its backtest period. After the run this command reads Lean's own
    /// result JSON and writes Quantrosoft's backtest report (--report-json) with it (<see cref="LeanReport"/>). The
    /// console gets one line per run; the launcher's whole output stays in &lt;report&gt;.lean/lean.log. A run that fails
    /// keeps its folder; a run that succeeds keeps the log only, unless --keep-run=true.
    /// </summary>
    public static class BacktestCommand
    {
        /// <summary>The options this command consumes itself; every other --key=value is a Lean parameter (QCAlgorithm.GetParameter).</summary>
        internal static readonly string[] Reserved =
        {
            "algorithm-type-name", "algorithm-language", "algorithm-location",
            "start", "end", "report-json", "launcher", "keep-run", "data-folder", "sizes-proportional",
        };

        public static int Run(string[] args)
        {
            Dictionary<string, string> options = Parse(args);

            string report = Path.GetFullPath(options.TryGetValue("report-json", out string? r) && r.Length > 0 ? r
                : throw new UsageException("backtest needs --report-json=..."));
            bool keep = options.TryGetValue("keep-run", out string? keepText) && Flag("keep-run", keepText);
            bool sizesProportional = options.TryGetValue("sizes-proportional", out string? sp) && Flag("sizes-proportional", sp);
            string launcher = Launcher(options);
            string launcherDir = Path.GetDirectoryName(launcher)!;

            // the Lean parameters of this run: every option that is not one of this command's own, plus the window as
            // wfo-start / wfo-end (yyyy-MM-dd) so a walk-forward-ready algorithm reads its backtest period from them
            var parameters = new SortedDictionary<string, string>(StringComparer.Ordinal);
            foreach (KeyValuePair<string, string> kv in options.Where(kv => !Reserved.Contains(kv.Key)))
                parameters[kv.Key] = kv.Value;
            foreach (string key in new[] { "start", "end" }.Where(options.ContainsKey))
                parameters["wfo-" + key] = Day(key, options[key]);

            // the run's own folder and configuration: the launcher's config.json with this algorithm, its parameters and
            // its results folder
            string runDir = Path.Combine(Path.GetDirectoryName(report)!, Path.GetFileNameWithoutExtension(report) + ".lean");
            if (Directory.Exists(runDir))
                Directory.Delete(runDir, recursive: true);
            Directory.CreateDirectory(runDir);
            if (File.Exists(report))
                File.Delete(report);

            JsonObject config = BaseConfig(launcherDir);
            ApplyIdentity(config, options, out string algoTypeName, out string algoLanguage, out string algoLocation);
            var leanParameters = new JsonObject();
            foreach (KeyValuePair<string, string> kv in parameters)
                leanParameters[kv.Key] = kv.Value;
            config["parameters"] = leanParameters;
            config["close-automatically"] = true;
            config["results-destination-folder"] = runDir;
            // the launcher's output goes to the console, which this command keeps in lean.log; Lean's own shared log file
            // would be written by every backtest that runs in the launcher's folder at the same time
            config["log-handler"] = "QuantConnect.Logging.ConsoleLogHandler";
            if (options.TryGetValue("data-folder", out string? df) && df.Length > 0)
                config["data-folder"] = Path.GetFullPath(df);
            string runConfig = Path.Combine(runDir, "config.json");
            File.WriteAllText(runConfig, config.ToJsonString(new JsonSerializerOptions { WriteIndented = true }), new UTF8Encoding(false));

            // run the launcher in its own folder (its relative paths: the algorithm, the data folder)
            string logPath = Path.Combine(runDir, "lean.log");
            var psi = new ProcessStartInfo(launcher)
            {
                UseShellExecute = false,
                WorkingDirectory = launcherDir,
                RedirectStandardOutput = true,
                RedirectStandardError = true,
                StandardOutputEncoding = Encoding.UTF8,
                StandardErrorEncoding = Encoding.UTF8,
            };
            psi.ArgumentList.Add("--config");
            psi.ArgumentList.Add(runConfig);
            var clock = Stopwatch.StartNew();
            int exit;
            using (var log = new StreamWriter(logPath, false, new UTF8Encoding(false)) { AutoFlush = true })
            using (var process = new Process { StartInfo = psi })
            {
                object gate = new();
                void Line(string? line)
                {
                    if (line is null) return;
                    lock (gate) log.WriteLine(line);
                }
                process.OutputDataReceived += (_, e) => Line(e.Data);
                process.ErrorDataReceived += (_, e) => Line(e.Data);
                if (!process.Start())
                    throw new InvalidOperationException($"QuantroLeanLauncher {launcher} did not start");
                process.BeginOutputReadLine();
                process.BeginErrorReadLine();
                process.WaitForExit();
                exit = process.ExitCode;
            }

            string window = (parameters.TryGetValue("wfo-start", out string? s) ? s : "config start") + ".."
                + (parameters.TryGetValue("wfo-end", out string? e) ? e : "config end");
            string leanResult = FindResult(runDir, algoTypeName);
            if (exit != 0 || leanResult.Length == 0)
            {
                Console.Error.WriteLine($"[LEANWFOHOST] {algoTypeName} ({algoLanguage}) {window}: the launcher "
                    + (exit != 0 ? $"exited with {exit}" : "wrote no result JSON") + $" after {clock.Elapsed.TotalSeconds:F0} s; its output: {logPath}");
                foreach (string line in File.ReadLines(logPath).Where(x => x.Contains("ERROR::") || x.Contains("Runtime Error")).TakeLast(30))
                    Console.Error.WriteLine("  " + line);
                return exit != 0 ? exit : 1;
            }

            LeanResult result = LeanResult.Read(leanResult);
            ReportSummary summary = LeanReport.Write(report, algoTypeName, algoLocation, algoLanguage, window, result, sizesProportional);
            Console.WriteLine($"[LEANWFOHOST] {algoTypeName} ({algoLanguage}) {window}: {Describe(summary)} "
                + $"({clock.Elapsed.TotalSeconds:F0} s) -> {report}");
            if (!keep)
                foreach (string entry in Directory.EnumerateFileSystemEntries(runDir).Where(p => !p.Equals(logPath, StringComparison.OrdinalIgnoreCase)).ToList())
                {
                    if (Directory.Exists(entry))
                        Directory.Delete(entry, recursive: true);
                    else
                        File.Delete(entry);
                }
            return 0;
        }

        /// <summary>The options as --key=value pairs (a bare --key is true); a key given twice is a usage error.</summary>
        public static Dictionary<string, string> Parse(IEnumerable<string> args)
        {
            var options = new Dictionary<string, string>(StringComparer.Ordinal);
            foreach (string arg in args)
            {
                if (!arg.StartsWith("--", StringComparison.Ordinal) || arg.Length < 3)
                    throw new UsageException($"'{arg}' is not an option (--key=value)");
                int eq = arg.IndexOf('=');
                string key = eq < 0 ? arg.Substring(2) : arg.Substring(2, eq - 2);
                string value = eq < 0 ? "true" : arg.Substring(eq + 1).Trim();
                if (!options.TryAdd(key, value))
                    throw new UsageException($"--{key} is given twice");
            }
            return options;
        }

        private static bool Flag(string key, string text) =>
            bool.TryParse(text, out bool flag) ? flag : throw new UsageException($"--{key}={text} is not true/false");

        /// <summary>A day as the algorithm takes it (yyyy-MM-dd) from DD/MM/YYYY (WfoCore's form) or yyyy-MM-dd.</summary>
        private static string Day(string key, string text)
        {
            var ic = CultureInfo.InvariantCulture;
            if (DateTime.TryParseExact(text, new[] { "dd/MM/yyyy", "yyyy-MM-dd" }, ic, DateTimeStyles.None, out DateTime day))
                return day.ToString("yyyy-MM-dd", ic);
            throw new UsageException($"--{key}={text} is not a day (DD/MM/YYYY or YYYY-MM-DD)");
        }

        /// <summary>The launcher's config.json (comments skipped) as the base configuration.</summary>
        internal static JsonObject BaseConfig(string launcherDir)
        {
            string file = Path.Combine(launcherDir, "config.json");
            if (!File.Exists(file))
                throw new UsageException($"{file} does not exist: build src/Lean/QuantroLeanLauncher (in this tool's configuration) or name the launcher with --launcher=<file>");
            return JsonNode.Parse(File.ReadAllText(file), null,
                new JsonDocumentOptions { CommentHandling = JsonCommentHandling.Skip, AllowTrailingCommas = true }) as JsonObject
                ?? throw new InvalidOperationException($"{file} is not a JSON object");
        }

        /// <summary>Sets the algorithm's identity on the config from the options, or keeps the launcher config's own values
        /// when an option is absent (so `backtest --report-json=...` runs the launcher's default algorithm).</summary>
        private static void ApplyIdentity(JsonObject config, IReadOnlyDictionary<string, string> options,
            out string typeName, out string language, out string location)
        {
            if (options.TryGetValue("algorithm-type-name", out string? tn) && tn.Length > 0)
                config["algorithm-type-name"] = tn;
            if (options.TryGetValue("algorithm-language", out string? lang) && lang.Length > 0)
                config["algorithm-language"] = lang;
            if (options.TryGetValue("algorithm-location", out string? loc) && loc.Length > 0)
                config["algorithm-location"] = loc;   // kept as given; Lean resolves it against the launcher's folder
            typeName = (config["algorithm-type-name"]?.GetValue<string>()) ?? throw new UsageException("no algorithm-type-name (neither --algorithm-type-name nor the launcher config has one)");
            language = (config["algorithm-language"]?.GetValue<string>()) ?? "CSharp";
            location = (config["algorithm-location"]?.GetValue<string>()) ?? "";
        }

        /// <summary>The LeanWfoHost launcher a run uses: --launcher, else the repository's QuantroLeanLauncher of this
        /// tool's build configuration; it must exist.</summary>
        internal static string Launcher(IReadOnlyDictionary<string, string> options)
        {
            string launcher = options.TryGetValue("launcher", out string? l) ? Path.GetFullPath(l) : DefaultLauncher();
            if (!File.Exists(launcher))
                throw new UsageException($"QuantroLeanLauncher {launcher} does not exist: build src/Lean/QuantroLeanLauncher (in the "
                    + "configuration of this tool) or name it with --launcher=<file>");
            return launcher;
        }

        private static string DefaultLauncher()
        {
            var bin = new DirectoryInfo(AppContext.BaseDirectory);
            string configuration = bin.Name;
            for (DirectoryInfo? dir = bin; dir is not null; dir = dir.Parent)
                if (File.Exists(Path.Combine(dir.FullName, "QuantroLean.sln")))
                    return Path.Combine(dir.FullName, "src", "Lean", "QuantroLeanLauncher", "bin", configuration,
                        "QuantroLeanLauncher" + (OperatingSystem.IsWindows() ? ".exe" : ""));
            throw new UsageException($"no QuantroLean.sln above {bin.FullName}: name the launcher with --launcher=<file>");
        }

        /// <summary>Lean's own result JSON in the run folder: &lt;algorithm-type-name&gt;.json, or the one main result file
        /// (not a -summary / -order-events / -alpha-results / data-monitor side file, not the config). "" when none.</summary>
        private static string FindResult(string runDir, string algoTypeName)
        {
            string direct = Path.Combine(runDir, algoTypeName + ".json");
            if (File.Exists(direct))
                return direct;
            foreach (string f in Directory.EnumerateFiles(runDir, "*.json"))
            {
                string name = Path.GetFileName(f);
                if (name.Equals("config.json", StringComparison.OrdinalIgnoreCase)
                    || name.StartsWith("data-monitor", StringComparison.OrdinalIgnoreCase)
                    || name.EndsWith("-summary.json", StringComparison.OrdinalIgnoreCase)
                    || name.EndsWith("-order-events.json", StringComparison.OrdinalIgnoreCase)
                    || name.EndsWith("-alpha-results.json", StringComparison.OrdinalIgnoreCase))
                    continue;
                return f;
            }
            return "";
        }

        private static string Describe(ReportSummary s)
        {
            var ic = CultureInfo.InvariantCulture;
            string Num(double v) => double.IsFinite(v) ? v.ToString("0.####", ic) : "n/a";
            return $"{s.Trades} closed trades, net profit {Num(s.NetProfit)} {s.Currency}, equity drawdown on start {Num(s.DrawdownOnStart)} {s.Currency}, "
                + $"Calmar {Num(s.Calmar)}, Sharpe {Num(s.Sharpe)}, Sortino {Num(s.Sortino)}, goal fitness {Num(s.GoalFitness)}";
        }
    }
}
