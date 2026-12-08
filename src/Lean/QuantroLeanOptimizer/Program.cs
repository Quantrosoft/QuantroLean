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
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Threading;
using Newtonsoft.Json;
using QuantConnect.Configuration;
using QuantConnect.Logging;
using QuantConnect.Optimizer.Objectives;
using QuantConnect.Optimizer.Parameters;
using QuantConnect.Optimizer.Strategies;
using QuantConnect.Util;

namespace QuantConnect.Optimizer.Launcher
{
    /// <summary>
    /// Entry point of the optimizer: builds an optimization job from the configuration, runs the chosen optimizer to
    /// completion (or only estimates the number of backtests) and blocks until it is finished. The optimizer itself
    /// starts one Lean process per parameter set; see <see cref="ConsoleLeanOptimizer"/>.
    /// </summary>
    public class Program
    {
        public static int Main(string[] args)
        {
            if (args.Length > 0)
            {
                var cliArguments = OptimizerArgumentParser.ParseArguments(args);
                if (cliArguments.Count == 0)
                {
                    // only --help or --version was requested and already printed
                    return 0;
                }
                Config.MergeCommandLineArgumentsWithConfiguration(cliArguments);
            }

            using var finished = new ManualResetEvent(false);
            LeanOptimizer optimizer = null;

            try
            {
                Log.DebuggingEnabled = Config.GetBool("debug-mode");
                Log.FilePath = Path.Combine(Config.Get("results-destination-folder"), "log.txt");
                Log.LogHandler = Composer.Instance.GetExportedValueByTypeName<ILogHandler>(Config.Get("log-handler", "CompositeLogHandler"));

                var packet = BuildPacket();

                var optimizerTypeName = Config.Get("optimization-launcher", nameof(ConsoleLeanOptimizer));
                var optimizerType = Composer.Instance.GetExportedTypes<LeanOptimizer>().Single(t => t.Name == optimizerTypeName);
                optimizer = (LeanOptimizer)Activator.CreateInstance(optimizerType, packet);

                if (Config.GetBool("estimate", false))
                {
                    Log.Trace($"QuantroLeanOptimizer: estimated backtests: {optimizer.GetCurrentEstimate()}");
                    optimizer.DisposeSafely();
                    finished.Set();
                }
                else
                {
                    optimizer.Ended += (_, _) =>
                    {
                        optimizer.DisposeSafely();
                        finished.Set();
                    };
                    optimizer.Start();
                }
            }
            catch (Exception e)
            {
                Log.Error(e);
                optimizer?.DisposeSafely();
                return 1;
            }

            finished.WaitOne();
            return 0;
        }

        /// <summary>Reads the optimization settings from the configuration into an <see cref="OptimizationNodePacket"/>.</summary>
        private static OptimizationNodePacket BuildPacket()
        {
            var settingsJson = Config.Get("optimization-strategy-settings",
                "{\"$type\":\"QuantConnect.Optimizer.Strategies.OptimizationStrategySettings, QuantConnect.Optimizer\"}");

            var packet = new OptimizationNodePacket
            {
                OptimizationId = Config.Get("optimization-id", Guid.NewGuid().ToString()),
                OptimizationStrategy = Config.Get("optimization-strategy", "QuantConnect.Optimizer.GridSearchOptimizationStrategy"),
                OptimizationStrategySettings = (OptimizationStrategySettings)JsonConvert.DeserializeObject(
                    settingsJson, new JsonSerializerSettings { TypeNameHandling = TypeNameHandling.All }),
                Criterion = JsonConvert.DeserializeObject<Target>(
                    Config.Get("optimization-criterion", "{\"target\":\"Statistics.TotalProfit\", \"extremum\": \"max\"}")),
                Constraints = JsonConvert.DeserializeObject<List<Constraint>>(Config.Get("constraints", "[]")).AsReadOnly(),
                OptimizationParameters = JsonConvert.DeserializeObject<HashSet<OptimizationParameter>>(Config.Get("parameters", "[]")),
                MaximumConcurrentBacktests = Config.GetInt("maximum-concurrent-backtests", Math.Max(1, Environment.ProcessorCount / 2)),
                Channel = Config.Get("data-channel"),
            };

            var outOfSampleMaxEndDate = Config.Get("out-of-sample-max-end-date");
            if (!string.IsNullOrEmpty(outOfSampleMaxEndDate))
            {
                packet.OutOfSampleMaxEndDate = Time.ParseDate(outOfSampleMaxEndDate);
            }
            packet.OutOfSampleDays = Config.GetInt("out-of-sample-days");

            return packet;
        }
    }
}
