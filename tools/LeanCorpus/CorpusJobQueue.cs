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
using QuantConnect.Configuration;
using QuantConnect.Interfaces;
using QuantConnect.Packets;
using QuantConnect.Queues;

namespace QuantroLean.Tools.LeanCorpus
{
    /// <summary>
    /// Lean's own job queue, with the corpus test period: a backtest job gets <c>corpus-period-start</c> and
    /// <c>corpus-period-end</c> (yyyy-MM-dd) as its period, which Lean's backtesting setup handler applies after the
    /// algorithm's Initialize - in place of the dates the algorithm set, for which the corpus has no bars.
    /// </summary>
    public sealed class CorpusJobQueue : IJobQueueHandler
    {
        private readonly JobQueue _inner = new JobQueue();

        public void Initialize(IApi api, IMessagingHandler messagingHandler) => _inner.Initialize(api, messagingHandler);

        public AlgorithmNodePacket NextJob(out string algorithmPath)
        {
            var job = _inner.NextJob(out algorithmPath);
            if (job is BacktestNodePacket backtest)
            {
                var start = Config.Get("corpus-period-start");
                var end = Config.Get("corpus-period-end");
                if (start.Length > 0)
                    backtest.PeriodStart = DateTime.ParseExact(start, "yyyy-MM-dd", CultureInfo.InvariantCulture);
                if (end.Length > 0)
                    backtest.PeriodFinish = DateTime.ParseExact(end, "yyyy-MM-dd", CultureInfo.InvariantCulture);
            }
            return job;
        }

        public void AcknowledgeJob(AlgorithmNodePacket job) => _inner.AcknowledgeJob(job);
    }
}
