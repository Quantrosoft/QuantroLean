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
using System.Globalization;
using System.IO;
using System.Linq;
using System.Text;
using System.Text.Json;
using System.Threading;
using QuantConnect;
using QuantConnect.Configuration;
using QuantConnect.Data.UniverseSelection;
using QuantConnect.Interfaces;
using QuantConnect.Lean.Engine;
using QuantConnect.Logging;
using QuantConnect.Python;
using QuantConnect.Util;

namespace QuantroLean.Tools.LeanCorpus
{
    /// <summary>
    /// <c>LeanCorpus compile ...</c> (see <see cref="CorpusCompiler"/>) and <c>LeanCorpus run --config &lt;lean config&gt; [--corpus &lt;run settings.json&gt;]
    /// [--&lt;key&gt; &lt;value&gt; ...]</c>: one Lean backtest with <see cref="CorpusJobQueue"/> (the corpus test period) and
    /// <see cref="CorpusDataProvider"/> (the corpus bars for any ticker). Exit code 0 = the algorithm completed.
    /// </summary>
    public static class Program
    {
        public static int Main(string[] args)
        {
            if (args.Length > 0 && args[0] == "compile")
                return CorpusCompiler.Run(args.Skip(1).ToArray());
            if (args.Length > 0 && args[0] == "run")
                return RunBacktest(args.Skip(1).ToArray());
            Console.Error.WriteLine("usage: LeanCorpus compile --file <algorithm.cs> --out <algorithm.dll> --report <compile.json> [--deps <folder>]");
            Console.Error.WriteLine("       LeanCorpus run --config <lean config.json> [--<key> <value> ...]");
            return 2;
        }

        internal static string Arg(string[] args, string name)
        {
            for (var i = 0; i < args.Length - 1; i++)
                if (args[i] == name)
                    return args[i + 1];
            return null;
        }

        internal static int RunBacktest(string[] args)
        {
            // [US-CULTURE] a strategy reads and writes its own texts ("01/20/2015", "0.5") as on an English platform, on any machine
            CultureInfo.DefaultThreadCurrentCulture = CultureInfo.CurrentCulture = CultureInfo.GetCultureInfo("en-US");
            if (OS.IsWindows)
                Console.OutputEncoding = Encoding.UTF8;
            var corpusFile = Arg(args, "--corpus");
            var leanArgs = args.ToList();
            var at = leanArgs.IndexOf("--corpus");
            if (at >= 0)
                leanArgs.RemoveRange(at, 2);
            var cli = LeanArgumentParser.ParseArguments(leanArgs.ToArray());
            if (cli.Count == 0)
                return 2;
            Config.MergeCommandLineArgumentsWithConfiguration(cli);
            if (corpusFile != null)
            {
                // the run's own settings (algorithm, folders, corpus period and tickers) over Lean's config.json
                using var doc = JsonDocument.Parse(File.ReadAllText(corpusFile));
                foreach (var item in doc.RootElement.EnumerateObject())
                {
                    if (item.Value.ValueKind == JsonValueKind.True || item.Value.ValueKind == JsonValueKind.False)
                        Config.Set(item.Name, item.Value.GetBoolean());
                    else
                        Config.Set(item.Name, item.Value.ToString());
                }
            }
            Config.Set("job-queue-handler", typeof(CorpusJobQueue).FullName);
            Config.Set("data-provider", typeof(CorpusDataProvider).FullName);
            Config.Set("close-automatically", "true");
            var dataProvider = new CorpusDataProvider();
            Composer.Instance.AddPart<IDataProvider>(dataProvider);
            Composer.Instance.AddPart<IJobQueueHandler>(new CorpusJobQueue());
            Config.Set("fundamental-data-provider", typeof(CorpusFundamentalProvider).FullName);   // [SHARE-LIST]
            var fundamentals = new CorpusFundamentalProvider();
            Composer.Instance.AddPart<IFundamentalDataProvider>(fundamentals);

            Thread.CurrentThread.Name = "Algorithm Analysis Thread";
            Initializer.Start();
            var system = Initializer.GetSystemHandlers();
            var job = system.JobQueue.NextJob(out var assemblyPath);
            var handlers = Initializer.GetAlgorithmHandlers();
            AlgorithmManager manager = null;
            var exitCode = 1;
            try
            {
                if (job == null)
                {
                    Log.Error("LeanCorpus: the job queue returned no job");
                    return 1;
                }
                PythonInitializer.ActivatePythonVirtualEnvironment(job.PythonVirtualEnvironment);
                manager = new AlgorithmManager(Globals.LiveMode, job);
                system.LeanManager.Initialize(system, handlers, job, manager);
                OS.Initialize();
                var engine = new QuantConnect.Lean.Engine.Engine(system, handlers, Globals.LiveMode);
                engine.Run(job, manager, assemblyPath, WorkerThread.Instance);
                exitCode = manager.State == AlgorithmStatus.Completed ? 0 : 1;
            }
            finally
            {
                try
                {
                    dataProvider.WriteLog();
                    fundamentals.WriteLog();
                }
                catch (Exception e)
                {
                    Log.Error(e, "LeanCorpus: the logs of the data providers could not be written");
                }
                if (job != null)
                    system.JobQueue.AcknowledgeJob(job);
                system.DisposeSafely();
                handlers.DisposeSafely();
                OS.Dispose();
                try
                {
                    new Isolator().ExecuteWithTimeLimit(TimeSpan.FromSeconds(10), PythonInitializer.Shutdown, -1);
                }
                catch (Exception e)
                {
                    Log.Error(e, "LeanCorpus: Python did not shut down");
                }
                Log.Trace($"LeanCorpus: exit {exitCode}");
                Log.LogHandler.DisposeSafely();
            }
            Environment.Exit(exitCode);
            return exitCode;
        }
    }
}
