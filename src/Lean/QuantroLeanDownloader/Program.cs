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
using NodaTime;
using QuantConnect.Util;
using QuantConnect.Data;
using QuantConnect.Logging;
using QuantConnect.Interfaces;
using QuantConnect.Securities;
using QuantConnect.Configuration;
using QuantConnect.Data.Market;
using QuantConnect.Data.UniverseSelection;
using DataFeeds = QuantConnect.Lean.Engine.DataFeeds;
using QuantConnect.Lean.Engine.DataFeeds.DataDownloader;
using QuantConnect.DownloaderDataProvider.Launcher.Models;
using QuantConnect.DownloaderDataProvider.Launcher.Models.Constants;

namespace QuantConnect.DownloaderDataProvider.Launcher;

/// <summary>
/// Command-line downloader: reads the download settings, asks the configured source for the data and writes it into
/// the Lean data folder. In addition to Lean's behaviour, downloaded ticks are also aggregated to minute, hour and
/// daily quote bars, and everything is written with UTC as both the data and the exchange time zone.
/// </summary>
public static class Program
{
    private static readonly KeyStringSynchronizer DiskSynchronizer = new();
    private static readonly IDataCacheProvider DataCache = new DiskDataCacheProvider(DiskSynchronizer);
    private static readonly MarketHoursDatabase MarketHours = MarketHoursDatabase.FromDataFolder();
    private static readonly TimeSpan LogInterval = TimeSpan.FromSeconds(5);

    public static void Main(string[] args)
    {
        if (args.Length > 0)
        {
            var parsed = DownloaderDataProviderArgumentParser.ParseArguments(args);
            if (parsed.Count == 0)
            {
                // nothing to merge: only --help or --version was asked for and already printed
                return;
            }
            Config.MergeCommandLineArgumentsWithConfiguration(parsed);
        }

        var selector = BuildSelector();
        try
        {
            var dataType = Config.Get(DownloaderCommandArguments.CommandDataType).ToUpperInvariant();
            switch (dataType)
            {
                case "UNIVERSE":
                {
                    var config = new DataUniverseDownloadConfig();
                    DownloadUniverse(selector.GetDataDownloader(config.DataType), config);
                    break;
                }
                case "TRADE":
                case "QUOTE":
                case "OPENINTEREST":
                {
                    var config = new DataDownloadConfig();
                    Download(selector.GetDataDownloader(config.DataType), config, Globals.DataFolder, DataCache);
                    break;
                }
                default:
                    Log.Error($"QuantroLeanDownloader: unknown data type '{dataType}'. Use UNIVERSE, TRADE, QUOTE or OPENINTEREST.");
                    break;
            }
        }
        finally
        {
            selector.Dispose();
        }
    }

    /// <summary>
    /// Downloads market data for every symbol of the configuration, writes the raw data at its own resolution and
    /// additionally the minute, hour and daily quote bars built from it.
    /// </summary>
    public static void Download(IDataDownloader downloader, BaseDataDownloadConfig config, string dataDirectory,
        IDataCacheProvider dataCacheProvider, bool mapSymbol = true)
    {
        if (downloader == null)
        {
            throw new ArgumentNullException(nameof(downloader), "A data downloader is required.");
        }

        var started = DateTime.UtcNow;
        var done = 0;

        foreach (var symbol in config.Symbols)
        {
            var parameters = new DataDownloaderGetParameters(symbol, config.Resolution, config.StartDate, config.EndDate, config.TickType);
            Log.Trace($"QuantroLeanDownloader: starting {parameters}");

            var data = downloader.Get(parameters);
            if (data == null || !data.Any())
            {
                done++;
                Log.Trace($"QuantroLeanDownloader: nothing returned for {symbol} (the source does not serve this resolution, tick type or asset type).");
                continue;
            }

            // QuantroLean writes every file in UTC; the market-hours lookup only checks that the symbol is known
            MarketHours.GetEntry(symbol.ID.Market, symbol, symbol.SecurityType);
            var writeZone = DateTimeZone.Utc;

            // write the raw data at its own resolution
            var rawWriter = new LeanDataWriter(config.Resolution, symbol, dataDirectory, config.TickType, dataCacheProvider, mapSymbol: mapSymbol);
            var grouped = DataFeeds.DownloaderDataProvider.FilterAndGroupDownloadDataBySymbol(
                data, symbol, config.DataType, writeZone, writeZone, parameters.StartUtc, parameters.EndUtc);

            var lastLog = DateTime.UtcNow;
            var wrote = false;
            foreach (var group in grouped)
            {
                wrote = true;
                rawWriter.Write(group.Select(point =>
                {
                    var now = DateTime.UtcNow;
                    if (now - lastLog >= LogInterval)
                    {
                        lastLog = now;
                        Log.Trace($"QuantroLeanDownloader: downloading {symbol}, please wait...");
                    }
                    return point;
                }));
            }

            // aggregate the ticks to minute, hour and daily quote bars in a single pass and merge them in
            var minute = new QuoteAggregator(symbol, t => t.RoundDown(TimeSpan.FromMinutes(1)));
            var hour = new QuoteAggregator(symbol, t => t.RoundDown(TimeSpan.FromHours(1)));
            var daily = new QuoteAggregator(symbol, t => t.Date);
            foreach (var point in data)
            {
                if (point is Tick tick)
                {
                    minute.Add(tick);
                    hour.Add(tick);
                    daily.Add(tick);
                }
            }

            WriteQuoteBars(Resolution.Minute, symbol, dataDirectory, dataCacheProvider, minute.Finish());
            WriteQuoteBars(Resolution.Hour, symbol, dataDirectory, dataCacheProvider, hour.Finish());
            WriteQuoteBars(Resolution.Daily, symbol, dataDirectory, dataCacheProvider, daily.Finish());

            done++;
            Log.Trace($"QuantroLeanDownloader: {(double)done / config.Symbols.Count * 100:F2}% ({done}/{config.Symbols.Count} symbols)");
            if (!wrote)
            {
                Log.Trace($"QuantroLeanDownloader: no data for {symbol} between {config.StartDate:yyyy-MM-dd} and {config.EndDate:yyyy-MM-dd}.");
            }
        }

        Log.Trace($"QuantroLeanDownloader: all downloads finished in {(DateTime.UtcNow - started).TotalSeconds:F2} s.");
    }

    /// <summary>Downloads the option universe (contract chain) for every underlying of the configuration.</summary>
    private static void DownloadUniverse(IDataDownloader downloader, BaseDataDownloadConfig config)
    {
        foreach (var symbol in config.Symbols)
        {
            var parameters = new DataUniverseDownloaderGetParameters(symbol, config.StartDate, config.EndDate);
            UniverseExtensions.RunUniverseDownloader(downloader, parameters);
        }
    }

    /// <summary>Writes a set of quote bars at the given resolution, merging them into whatever is already stored.</summary>
    private static void WriteQuoteBars(Resolution resolution, Symbol symbol, string dataDirectory,
        IDataCacheProvider dataCacheProvider, List<QuoteBar> bars)
    {
        new LeanDataWriter(resolution, symbol, dataDirectory, TickType.Quote, dataCacheProvider, writePolicy: WritePolicy.Merge)
            .Write(bars);
    }

    /// <summary>Wires up the log handler and the data, map-file and factor-file providers, and returns the selector.</summary>
    public static DataDownloaderSelector BuildSelector()
    {
        Log.DebuggingEnabled = Config.GetBool("debug-mode", false);
        Log.LogHandler = Composer.Instance.GetExportedValueByTypeName<ILogHandler>(Config.Get("log-handler", "ConsoleLogHandler"));

        var dataProvider = Composer.Instance.GetExportedValueByTypeName<IDataProvider>("DefaultDataProvider");
        var mapFileProvider = Composer.Instance.GetExportedValueByTypeName<IMapFileProvider>(Config.Get("map-file-provider", "LocalDiskMapFileProvider"));
        var factorFileProvider = Composer.Instance.GetExportedValueByTypeName<IFactorFileProvider>(Config.Get("factor-file-provider", "LocalDiskFactorFileProvider"));

        mapFileProvider.Initialize(dataProvider);
        factorFileProvider.Initialize(mapFileProvider, dataProvider);

        var downloader = Composer.Instance.GetExportedValueByTypeName<IDataDownloader>(Config.Get(DownloaderCommandArguments.CommandDownloaderDataDownloader));
        return new DataDownloaderSelector(downloader, mapFileProvider, dataProvider, factorFileProvider);
    }

    /// <summary>
    /// Builds quote bars of one period from a stream of ticks: a new bar opens when the bucketed time changes, and the
    /// running bar takes the high, low and close of the bid and ask prices seen within it.
    /// </summary>
    private sealed class QuoteAggregator
    {
        private readonly Symbol _symbol;
        private readonly Func<DateTime, DateTime> _bucket;
        private readonly List<QuoteBar> _bars = new();
        private QuoteBar? _current;

        public QuoteAggregator(Symbol symbol, Func<DateTime, DateTime> bucket)
        {
            _symbol = symbol;
            _bucket = bucket;
        }

        public void Add(Tick tick)
        {
            var time = _bucket(tick.Time);
            if (_current == null || time != _current.Time)
            {
                if (_current != null)
                {
                    _bars.Add(_current);
                }
                _current = new QuoteBar
                {
                    Time = time,
                    Symbol = _symbol,
                    Bid = new Bar(tick.BidPrice, tick.BidPrice, tick.BidPrice, tick.BidPrice),
                    Ask = new Bar(tick.AskPrice, tick.AskPrice, tick.AskPrice, tick.AskPrice),
                    LastBidSize = tick.BidSize,
                    LastAskSize = tick.AskSize,
                };
                return;
            }

            if (tick.BidPrice > 0)
            {
                _current.Bid.High = Math.Max(_current.Bid.High, tick.BidPrice);
                _current.Bid.Low = Math.Min(_current.Bid.Low, tick.BidPrice);
                _current.Bid.Close = tick.BidPrice;
            }
            if (tick.AskPrice > 0)
            {
                _current.Ask.High = Math.Max(_current.Ask.High, tick.AskPrice);
                _current.Ask.Low = Math.Min(_current.Ask.Low, tick.AskPrice);
                _current.Ask.Close = tick.AskPrice;
            }
        }

        public List<QuoteBar> Finish()
        {
            if (_current != null)
            {
                _bars.Add(_current);
                _current = null;
            }
            return _bars;
        }
    }
}
