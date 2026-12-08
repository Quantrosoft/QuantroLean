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
using System.Text;
using System.Threading;
using QuantConnect.Configuration;
using QuantConnect.Lean.Engine;
using QuantConnect.Logging;
using QuantConnect.Packets;
using QuantConnect.Python;
using QuantConnect.Util;

namespace QuantConnect.Lean.Launcher
{
    /// <summary>
    /// Entry point of the Lean engine: reads the configuration and the command line, pulls the next job from the job
    /// queue, runs the algorithm on the engine and shuts everything down cleanly. The process exit code is 0 only when
    /// the algorithm completed; any other state exits non-zero.
    /// </summary>
    public class Program
    {
        private static LeanEngineSystemHandlers _systemHandlers;
        private static LeanEngineAlgorithmHandlers _algorithmHandlers;
        private static AlgorithmNodePacket _job;
        private static AlgorithmManager _algorithmManager;

        public static void Main(string[] args)
        {
            if (OS.IsWindows)
            {
                Console.OutputEncoding = Encoding.UTF8;
            }

            // The first arguments, if any, override the configuration. An empty parse result means only --help or
            // --version was requested (and already printed), so there is nothing to run.
            if (args.Length > 0)
            {
                var cliArguments = LeanArgumentParser.ParseArguments(args);
                if (cliArguments.Count == 0)
                {
                    return;
                }
                Config.MergeCommandLineArgumentsWithConfiguration(cliArguments);
            }

            Thread.CurrentThread.Name = "Algorithm Analysis Thread";

            Initializer.Start();
            _systemHandlers = Initializer.GetSystemHandlers();

            _job = _systemHandlers.JobQueue.NextJob(out var assemblyPath);
            _algorithmHandlers = Initializer.GetAlgorithmHandlers();

            if (_job == null)
            {
                Log.Error("QuantroLeanLauncher: the job queue returned no job; nothing to run.");
                Exit(1);
                return;
            }

            PythonInitializer.ActivatePythonVirtualEnvironment(_job.PythonVirtualEnvironment);

            // A redelivered job is a leftover from a node that collapsed; do not run it again, just report and drop it.
            if (_job.Redelivered)
            {
                const string message = "QuantroLeanLauncher: the algorithm node collapsed on an earlier delivery of this job; it will not be reprocessed.";
                Log.Error($"{message} Job version {_job.Version}, deployed version {Globals.Version}.");
                _systemHandlers.Api.SetAlgorithmStatus(_job.AlgorithmId, AlgorithmStatus.RuntimeError, message);
                _systemHandlers.Notify.SetAuthentication(_job);
                _systemHandlers.Notify.Send(new RuntimeErrorPacket(_job.UserId, _job.AlgorithmId, message));
                _systemHandlers.JobQueue.AcknowledgeJob(_job);
                Exit(1);
                return;
            }

            try
            {
                Console.CancelKeyPress += OnCancelKeyPress;

                _algorithmManager = new AlgorithmManager(Globals.LiveMode, _job);
                _systemHandlers.LeanManager.Initialize(_systemHandlers, _algorithmHandlers, _job, _algorithmManager);
                OS.Initialize();

                var engine = new Engine.Engine(_systemHandlers, _algorithmHandlers, Globals.LiveMode);
                engine.Run(_job, _algorithmManager, assemblyPath, WorkerThread.Instance);
            }
            finally
            {
                var state = _algorithmManager?.State ?? AlgorithmStatus.DeployError;
                Exit(state == AlgorithmStatus.Completed ? 0 : 1);
            }
        }

        /// <summary>Lets Ctrl+C stop the algorithm gracefully instead of killing the process.</summary>
        private static void OnCancelKeyPress(object sender, ConsoleCancelEventArgs args)
        {
            args.Cancel = true;
            _algorithmManager?.SetStatus(AlgorithmStatus.Stopped);
            Log.Trace("QuantroLeanLauncher: cancelled, shutting down.");
        }

        /// <summary>Acknowledges the job, disposes every handler, shuts down Python and exits with the given code.</summary>
        public static void Exit(int exitCode)
        {
            if (_job != null)
            {
                _systemHandlers.JobQueue.AcknowledgeJob(_job);
                Log.Trace($"QuantroLeanLauncher: job {_job.AlgorithmId} removed from the queue.");
            }

            _systemHandlers.DisposeSafely();
            _algorithmHandlers.DisposeSafely();
            OS.Dispose();

            try
            {
                new Isolator().ExecuteWithTimeLimit(TimeSpan.FromSeconds(10), PythonInitializer.Shutdown, -1);
            }
            catch (Exception ex)
            {
                Log.Error(ex, "QuantroLeanLauncher: failed to shut down Python.");
            }

            Log.Trace("QuantroLeanLauncher: exiting.");
            Log.LogHandler.DisposeSafely();
            Environment.Exit(exitCode);
        }
    }
}
