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

using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Text;
using System.Text.Json;
using System.Text.Json.Nodes;
using System.Text.RegularExpressions;

namespace QuantroLean.Pine.LeanHost
{
    /// <summary>
    /// `PineLeanHost backtest`: one backtest of a Pine Script strategy through the Pine launcher (QuantroLeanLauncher.Pine,
    /// the Lean host PineScriptAlgorithm). The launcher's own config.json is the base; its parameters are replaced by the
    /// ones of this command line and the run writes into a folder of its own (&lt;report&gt;.lean next to the report), so
    /// any number of backtests can run side by side. The host writes Quantrosoft's backtest report (its parameter
    /// report-json); the console gets one line per run, the launcher's whole output stays in &lt;report&gt;.lean/lean.log.
    /// A run that fails keeps its folder; a run that succeeds keeps the log only, unless --keep-run=true.
    /// </summary>
    public static class BacktestCommand
    {
        /// <summary>The options that become parameters of the Lean host as they are.</summary>
        private static readonly string[] PassedOn = { "ticker", "prefix", "any-library-version", "sizes-proportional", "time-limit" };

        /// <summary>The options that name files or folders: made absolute against this process' folder.</summary>
        private static readonly string[] Paths = { "script", "bars" };

        /// <summary>The options that name lists of files or folders, separated by ';'.</summary>
        private static readonly string[] PathLists = { "feeds", "libraries" };

        private static readonly Regex InputName = new Regex("^input-[1-9][0-9]*$", RegexOptions.CultureInvariant);

        public static int Run(string[] args)
        {
            var options = Parse(args);
            var known = new HashSet<string>(Paths.Concat(PathLists).Concat(PassedOn).Concat(new[] { "start", "end", "report-json", "launcher", "keep-run" }),
                StringComparer.Ordinal);
            var unknown = options.Keys.Where(k => !known.Contains(k) && !k.StartsWith("input", StringComparison.Ordinal)).ToList();
            if (unknown.Count > 0)
                throw new UsageException("unknown option(s): " + string.Join(", ", unknown.Select(k => "--" + k)));

            var parameters = HostParameters(options);
            foreach (var key in new[] { "start", "end" }.Where(options.ContainsKey))
                parameters[key] = Day(key, options[key]);
            string report = Path.GetFullPath(options.TryGetValue("report-json", out var r) && r.Length > 0 ? r
                : throw new UsageException("backtest needs --report-json=..."));
            parameters["report-json"] = report;
            bool keep = options.TryGetValue("keep-run", out var keepText) && Flag("keep-run", keepText);
            string launcher = Launcher(options);
            string launcherDir = Path.GetDirectoryName(launcher)!;

            // the run's own folder and configuration: the launcher's config.json with this run's parameters and results folder
            string runDir = Path.Combine(Path.GetDirectoryName(report)!, Path.GetFileNameWithoutExtension(report) + ".lean");
            if (Directory.Exists(runDir))
                Directory.Delete(runDir, recursive: true);
            Directory.CreateDirectory(runDir);
            if (File.Exists(report))
                File.Delete(report);
            var config = LauncherConfig(launcherDir, parameters);
            config["results-destination-folder"] = runDir;
            // the launcher's output goes to the console, which this command keeps in lean.log; Lean's own log file would
            // be shared by every backtest that runs in the launcher's folder at the same time
            config["log-handler"] = "QuantConnect.Logging.ConsoleLogHandler";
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
                object gate = new object();
                void Line(string? line)
                {
                    if (line is null)
                        return;
                    lock (gate)
                        log.WriteLine(line);
                }
                process.OutputDataReceived += (_, e) => Line(e.Data);
                process.ErrorDataReceived += (_, e) => Line(e.Data);
                if (!process.Start())
                    throw new InvalidOperationException($"the Pine launcher {launcher} did not start");
                process.BeginOutputReadLine();
                process.BeginErrorReadLine();
                process.WaitForExit();
                exit = process.ExitCode;
            }

            string window = (parameters.TryGetValue("start", out var s) ? s : "first bar") + ".." + (parameters.TryGetValue("end", out var e) ? e : "last bar");
            string inputs = string.Join(" ", parameters.Where(kv => kv.Key.StartsWith("input-", StringComparison.Ordinal)).Select(kv => kv.Key + "=" + kv.Value));
            if (exit != 0 || !File.Exists(report))
            {
                Console.Error.WriteLine($"[PINELEANHOST] {Path.GetFileName(parameters["script"])} {window} {inputs}: the launcher "
                    + (exit != 0 ? $"exited with {exit}" : "wrote no report") + $" after {clock.Elapsed.TotalSeconds:F0} s; its output: {logPath}");
                foreach (var line in File.ReadLines(logPath).Where(x => x.Contains("[PINEHOST]") || x.Contains("ERROR::")).TakeLast(30))
                    Console.Error.WriteLine("  " + line);
                return exit != 0 ? exit : 1;
            }
            Console.WriteLine($"[PINELEANHOST] {Path.GetFileName(parameters["script"])} {window} {inputs}: {Summary(report)} "
                + $"({clock.Elapsed.TotalSeconds:F0} s) -> {report}");
            if (!keep)
                foreach (var entry in Directory.EnumerateFileSystemEntries(runDir).Where(p => !p.Equals(logPath, StringComparison.OrdinalIgnoreCase)).ToList())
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
            foreach (var arg in args)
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

        /// <summary>A day as the host takes it (yyyy-MM-dd) from DD/MM/YYYY (WfoCore's form) or yyyy-MM-dd.</summary>
        private static string Day(string key, string text)
        {
            var ic = CultureInfo.InvariantCulture;
            if (DateTime.TryParseExact(text, new[] { "dd/MM/yyyy", "yyyy-MM-dd" }, ic, DateTimeStyles.None, out var day))
                return day.ToString("yyyy-MM-dd", ic);
            throw new UsageException($"--{key}={text} is not a day (DD/MM/YYYY or YYYY-MM-DD)");
        }

        /// <summary>
        /// The Lean host's parameters from the options this command shares with the walk-forward: script and bars (absolute,
        /// required, existing), feeds and libraries (absolute), the options passed on as they are and every --input-&lt;N&gt;.
        /// Other options are not looked at (the walk-forward's own are among them).
        /// </summary>
        internal static SortedDictionary<string, string> HostParameters(IReadOnlyDictionary<string, string> options)
        {
            var parameters = new SortedDictionary<string, string>(StringComparer.Ordinal);
            foreach (var key in Paths)
            {
                if (!options.TryGetValue(key, out var value) || value.Length == 0)
                    throw new UsageException($"--{key}=<file> is required");
                string path = Path.GetFullPath(value);
                if (!File.Exists(path))
                    throw new UsageException($"--{key}: {path} does not exist");
                parameters[key] = path;
            }
            foreach (var key in PathLists.Where(options.ContainsKey))
                parameters[key] = string.Join(";", options[key].Split(';', StringSplitOptions.RemoveEmptyEntries | StringSplitOptions.TrimEntries)
                    .Select(Path.GetFullPath));
            foreach (var key in PassedOn.Where(options.ContainsKey))
                parameters[key] = options[key];
            foreach (var kv in options.Where(kv => kv.Key.StartsWith("input", StringComparison.Ordinal)))
            {
                if (!InputName.IsMatch(kv.Key))
                    throw new UsageException($"--{kv.Key}: an input is set as --input-<N>=<value> (N = 1 for the script's first input)");
                parameters[kv.Key] = kv.Value;
            }
            return parameters;
        }

        /// <summary>The launcher's own config.json (comments skipped) with these parameters as Lean's `parameters` and
        /// close-automatically on: a configuration the launcher runs with `--config &lt;file&gt;` from its own folder (the
        /// algorithm and the data folder stay relative to it).</summary>
        internal static JsonObject LauncherConfig(string launcherDir, IReadOnlyDictionary<string, string> parameters)
        {
            string file = Path.Combine(launcherDir, "config.json");
            var config = JsonNode.Parse(File.ReadAllText(file), null,
                new JsonDocumentOptions { CommentHandling = JsonCommentHandling.Skip, AllowTrailingCommas = true }) as JsonObject
                ?? throw new InvalidOperationException($"{file} is not a JSON object");
            var leanParameters = new JsonObject();
            foreach (var kv in parameters)
                leanParameters[kv.Key] = kv.Value;
            config["parameters"] = leanParameters;
            config["close-automatically"] = true;
            return config;
        }

        /// <summary>The Pine launcher a run uses: --launcher, else <see cref="DefaultLauncher"/>; it must exist.</summary>
        internal static string Launcher(IReadOnlyDictionary<string, string> options)
        {
            string launcher = options.TryGetValue("launcher", out var l) ? Path.GetFullPath(l) : DefaultLauncher();
            if (!File.Exists(launcher))
                throw new UsageException($"the Pine launcher {launcher} does not exist: build src/Pine/PineLauncher (in the configuration of this "
                    + "tool) or name it with --launcher=<file>");
            return launcher;
        }

        /// <summary>The Pine launcher of this repository in the configuration this tool was built in:
        /// src/Pine/PineLauncher/bin/&lt;configuration&gt;/QuantroLeanLauncher.Pine.</summary>
        private static string DefaultLauncher()
        {
            var bin = new DirectoryInfo(AppContext.BaseDirectory);
            string configuration = bin.Name;
            for (var dir = bin; dir is not null; dir = dir.Parent)
                if (File.Exists(Path.Combine(dir.FullName, "QuantroLean.sln")))
                    return Path.Combine(dir.FullName, "src", "Pine", "PineLauncher", "bin", configuration,
                        "QuantroLeanLauncher.Pine" + (OperatingSystem.IsWindows() ? ".exe" : ""));
            throw new UsageException($"no QuantroLean.sln above {bin.FullName}: name the Pine launcher with --launcher=<file>");
        }

        /// <summary>The run's figures from its report, for the console line.</summary>
        private static string Summary(string report)
        {
            using var doc = JsonDocument.Parse(File.ReadAllBytes(report));
            var root = doc.RootElement;
            var main = root.GetProperty("main");
            string Num(JsonElement parent, string name) =>
                parent.TryGetProperty(name, out var v) && v.ValueKind == JsonValueKind.Number ? v.GetDouble().ToString("0.####", CultureInfo.InvariantCulture) : "n/a";
            var stats = root.GetProperty("tradeStatistics");
            string ratios = stats.TryGetProperty("equityRatios", out var r)
                ? $"Calmar {Num(r, "calmar")}, Sharpe {Num(r, "sharpeDaily")}, Sortino {Num(r, "sortinoDaily")}, goal fitness {Num(r, "goalFitness")}"
                : "Calmar, Sharpe, Sortino and goal fitness not available (no TdsCommons)";
            return $"{main.GetProperty("totalTrades").GetInt32()} closed trades, net profit {Num(main, "netProfit")} {main.GetProperty("currency").GetString()}, "
                + $"max equity drawdown {Num(root.GetProperty("equity"), "maxEquityDrawdownPercent")} %, {ratios}";
        }
    }
}
