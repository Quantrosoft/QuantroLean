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
using System.Linq;
using System.Collections.Generic;
using QuantConnect.Util;
using QuantConnect.Data;
using QuantConnect.Packets;
using QuantConnect.Logging;
using QuantConnect.Brokerages;
using QuantConnect.Interfaces;
using QuantConnect.Securities;
using QuantConnect.Configuration;

namespace QuantConnect.DownloaderDataProvider.Launcher.Models
{
    /// <summary>
    /// An <see cref="IDataDownloader"/> that pulls history from a Lean brokerage. The brokerage is created from the
    /// name in the configuration (<c>data-downloader-brokerage</c>); the live-node job it is given carries only that
    /// name and the local deployment target, no API credentials, because a history pull needs nothing more.
    /// </summary>
    public class BrokerageDataDownloader : IDataDownloader, IDisposable
    {
        private readonly IBrokerage _brokerage;
        private readonly MarketHoursDatabase _marketHours = MarketHoursDatabase.FromDataFolder();

        /// <summary>Creates the configured brokerage and prepares it for history requests.</summary>
        public BrokerageDataDownloader()
        {
            var job = new LiveNodePacket
            {
                Brokerage = Config.Get("data-downloader-brokerage"),
                DeploymentTarget = DeploymentTarget.LocalPlatform,
            };

            try
            {
                var factory = Composer.Instance.Single<IBrokerageFactory>(f => f.BrokerageType.MatchesTypeName(job.Brokerage));
                job.BrokerageData = factory.BrokerageData;
            }
            catch (InvalidOperationException error)
            {
                throw new InvalidOperationException($"{nameof(BrokerageDataDownloader)}: could not resolve the brokerage data for '{job.Brokerage}'.", error);
            }

            _brokerage = Composer.Instance.GetExportedValueByTypeName<IBrokerage>(job.Brokerage);
            _brokerage.Message += (_, e) =>
            {
                if (e.Type == BrokerageMessageType.Error)
                {
                    Log.Error(e.Message);
                }
                else
                {
                    Log.Trace(e.Message);
                }
            };
            ((IDataQueueHandler)_brokerage).SetJob(job);
        }

        /// <summary>
        /// Returns the history for the requested symbol, type, resolution and UTC time range. A canonical symbol
        /// (an option or future chain) is expanded to its contracts first; the brokerage must support that lookup.
        /// </summary>
        public IEnumerable<BaseData> Get(DataDownloaderGetParameters parameters)
        {
            var symbol = parameters.Symbol;
            var resolution = parameters.Resolution;
            var tickType = parameters.TickType;
            var dataType = LeanData.GetDataType(resolution, tickType);
            var exchangeHours = _marketHours.GetExchangeHours(symbol.ID.Market, symbol, symbol.SecurityType);
            var dataTimeZone = _marketHours.GetDataTimeZone(symbol.ID.Market, symbol, symbol.SecurityType);

            var contracts = symbol.IsCanonical() ? ExpandChain(symbol) : new[] { symbol };

            foreach (var contract in contracts)
            {
                var request = new Data.HistoryRequest(parameters.StartUtc, parameters.EndUtc, dataType, contract, resolution,
                    exchangeHours, dataTimeZone, resolution,
                    // hour and daily bars are regular-session only, to line up with Lean's own history
                    resolution != Resolution.Hour && resolution != Resolution.Daily, false,
                    DataNormalizationMode.Raw, tickType);

                var history = _brokerage.GetHistory(request);
                if (history == null)
                {
                    Log.Trace($"{nameof(BrokerageDataDownloader)}: the brokerage does not serve history for {contract}; skipping it.");
                    continue;
                }

                foreach (var point in history)
                {
                    yield return point;
                }
            }
        }

        /// <summary>Expands a canonical symbol to the contract symbols the brokerage knows, including expired ones.</summary>
        private IEnumerable<Symbol> ExpandChain(Symbol canonical)
        {
            if (_brokerage is IDataQueueUniverseProvider universe)
            {
                return universe.LookupSymbols(canonical, includeExpired: true);
            }

            throw new InvalidOperationException($"{nameof(BrokerageDataDownloader)}: the brokerage cannot list the contracts of {canonical}.");
        }

        public void Dispose() => _brokerage.DisposeSafely();
    }
}
