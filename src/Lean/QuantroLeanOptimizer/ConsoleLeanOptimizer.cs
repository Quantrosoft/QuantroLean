/* MIT License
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
using System.Collections.Concurrent;
using System.Diagnostics;
using System.IO;
using System.Linq;
using QuantConnect.Configuration;
using QuantConnect.Optimizer.Parameters;
using QuantConnect.Util;
using Log = QuantConnect.Logging.Log;

namespace QuantConnect.Optimizer.Launcher
{
    /// <summary>
    /// Runs the optimization on the local machine: each parameter set is a separate Lean process writing its own
    /// results into its own folder, and the result JSON is read back when the process exits.
    /// </summary>
    public class ConsoleLeanOptimizer : LeanOptimizer
    {
        private readonly string _leanLocation;
        private readonly string _rootResultDirectory;
        private readonly string _extraLeanArguments;
        private readonly ConcurrentDictionary<string, Process> _processes = new();

        /// <summary>Reads the locations and the fixed Lean arguments shared by every backtest of this run.</summary>
        public ConsoleLeanOptimizer(OptimizationNodePacket nodePacket) : base(nodePacket)
        {
            // absolute: every backtest's Lean process runs in the launcher's folder, where a relative path would name
            // another folder than the one this optimizer reads the results from
            _rootResultDirectory = Path.GetFullPath(Config.Get("results-destination-folder",
                Path.Combine(Directory.GetCurrentDirectory(), $"opt-{nodePacket.OptimizationId}")));
            Directory.CreateDirectory(_rootResultDirectory);

            _leanLocation = Config.Get("lean-binaries-location",
                Path.Combine(Directory.GetCurrentDirectory(), "../../../Launcher/bin/Debug/QuantConnect.Lean.Launcher.dll"));

            var closeAutomatically = Config.GetBool("optimizer-close-automatically", true);
            var arguments = $"--close-automatically {closeAutomatically}";
            arguments = AppendIfSet(arguments, "algorithm-type-name");
            arguments = AppendIfSet(arguments, "algorithm-language");
            arguments = AppendIfSet(arguments, "algorithm-location");
            _extraLeanArguments = arguments;
        }

        private static string AppendIfSet(string arguments, string key)
        {
            var value = Config.Get(key);
            return string.IsNullOrEmpty(value) ? arguments : $"{arguments} --{key} \"{value}\"";
        }

        /// <summary>Starts a Lean process for one parameter set and returns the backtest id it writes under.</summary>
        protected override string RunLean(ParameterSet parameterSet, string backtestName)
        {
            var backtestId = Guid.NewGuid().ToString();

            // every backtest gets its own folder so the processes do not fight over log.txt and the result files
            var resultDirectory = Path.Combine(_rootResultDirectory, backtestId);
            Directory.CreateDirectory(resultDirectory);

            var arguments = $"--results-destination-folder \"{resultDirectory}\" --algorithm-id \"{backtestId}\" " +
                $"--optimization-id \"{NodePacket.OptimizationId}\" --parameters {parameterSet} " +
                $"--backtest-name \"{backtestName}\" {_extraLeanArguments}";

            var process = new Process
            {
                StartInfo = CreateLeanStartInfo(_leanLocation, arguments),
                EnableRaisingEvents = true,
            };
            _processes[backtestId] = process;

            process.Exited += (_, _) =>
            {
                if (Disposed)
                {
                    return;
                }

                _processes.TryRemove(backtestId, out var finished);
                var resultJson = Path.Combine(_rootResultDirectory, backtestId, $"{backtestId}.json");
                NewResult(File.Exists(resultJson) ? File.ReadAllText(resultJson) : null, backtestId);
                finished.DisposeSafely();
            };

            process.Start();
            return backtestId;
        }

        /// <summary>
        /// Builds the start info for a Lean run. An assembly (<c>.dll</c>) is launched through the dotnet host because
        /// the native apphost only runs on the architecture it was built for; the window is minimized.
        /// </summary>
        internal static ProcessStartInfo CreateLeanStartInfo(string leanLocation, string arguments)
        {
            if (leanLocation.EndsWith(".dll", StringComparison.OrdinalIgnoreCase))
            {
                return new ProcessStartInfo
                {
                    FileName = "dotnet",
                    Arguments = $"\"{leanLocation}\" {arguments}",
                    WorkingDirectory = Directory.GetParent(leanLocation).FullName,
                    WindowStyle = ProcessWindowStyle.Minimized,
                };
            }

            return new ProcessStartInfo
            {
                FileName = leanLocation,
                Arguments = arguments,
                WorkingDirectory = Directory.GetParent(leanLocation).FullName,
                WindowStyle = ProcessWindowStyle.Minimized,
            };
        }

        /// <summary>Kills the Lean process of a backtest that is being aborted.</summary>
        protected override void AbortLean(string backtestId)
        {
            if (_processes.TryRemove(backtestId, out var process))
            {
                process.Kill();
                process.DisposeSafely();
            }
        }

        /// <summary>Logs the running estimate, the runtime statistics and the best parameter set so far.</summary>
        protected override void SendUpdate()
        {
            if (Status == OptimizationStatus.Completed || Status == OptimizationStatus.Aborted)
            {
                // the end handler already logs a summary
                return;
            }

            var stats = string.Join(", ", GetRuntimeStatistics().Select(pair => $"{pair.Key}:{pair.Value}"));
            var message = $"{nameof(ConsoleLeanOptimizer)}.SendUpdate(): {GetCurrentEstimate()} {stats}";

            var best = Strategy.Solution;
            if (best != null)
            {
                message += $". Best id:'{best.BacktestId}'. {OptimizationTarget}. Parameters ({best.ParameterSet})";
            }
            Log.Trace(message);
        }
    }
}
