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
using System.Globalization;
using System.Linq;
using QuantConnect.Brokerages;
using QuantConnect.Configuration;
using QuantConnect.Logging;
using QuantConnect.Securities;
using QuantConnect.DownloaderDataProvider.Launcher.Models.Constants;

namespace QuantConnect.DownloaderDataProvider.Launcher.Models;

/// <summary>
/// Common download settings shared by the concrete download configurations. One constructor reads the settings from
/// the configuration (the values the command-line parser stored), the other takes them directly for programmatic use.
/// Derived classes supply the <see cref="DataType"/> that matches their resolution and tick type.
/// </summary>
public abstract class BaseDataDownloadConfig
{
    /// <summary>First day to download, inclusive.</summary>
    public DateTime StartDate { get; set; }

    /// <summary>Last day to download, inclusive.</summary>
    public DateTime EndDate { get; set; }

    /// <summary>The resolution of the data to download.</summary>
    public Resolution Resolution { get; protected set; }

    /// <summary>The market the symbols belong to (lower-case Lean market name).</summary>
    public string MarketName { get; protected set; }

    /// <summary>The security type of the symbols.</summary>
    public SecurityType SecurityType { get; set; }

    /// <summary>The tick type (trade, quote or open interest) to download.</summary>
    public TickType TickType { get; protected set; }

    /// <summary>The concrete data type that matches <see cref="Resolution"/> and <see cref="TickType"/>.</summary>
    public abstract Type DataType { get; }

    /// <summary>The symbols to download, built from the tickers in the configuration.</summary>
    public IReadOnlyCollection<Symbol> Symbols { get; protected set; } = Array.Empty<Symbol>();

    /// <summary>
    /// Reads the common settings (dates, security type, market, tickers) from the configuration. The market defaults
    /// to the default market of the security type when it is not given, and an unsupported market is rejected.
    /// </summary>
    protected BaseDataDownloadConfig()
    {
        StartDate = ParseDate(Config.Get(DownloaderCommandArguments.CommandStartDate));
        EndDate = ParseDate(Config.Get(DownloaderCommandArguments.CommandEndDate));
        SecurityType = ParseEnum<SecurityType>(Config.Get(DownloaderCommandArguments.CommandSecurityType));

        MarketName = Config.Get(DownloaderCommandArguments.CommandMarketName).ToLower(CultureInfo.InvariantCulture);
        if (string.IsNullOrEmpty(MarketName))
        {
            MarketName = DefaultBrokerageModel.DefaultMarketMap[SecurityType];
            Log.Trace($"{nameof(BaseDataDownloadConfig)}: no market given, using the default '{MarketName}' for {SecurityType}.");
        }

        if (!Market.SupportedMarkets().Contains(MarketName))
        {
            throw new ArgumentException($"Market '{MarketName}' is not supported. Supported markets: {string.Join(", ", Market.SupportedMarkets())}.");
        }

        var tickers = Config.GetValue<Dictionary<string, string>>(DownloaderCommandArguments.CommandTickers);
        Symbols = BuildSymbols(tickers, SecurityType, MarketName);
    }

    /// <summary>Builds the configuration from explicit values instead of the configuration file.</summary>
    protected BaseDataDownloadConfig(TickType tickType, SecurityType securityType, Resolution resolution,
        DateTime startDate, DateTime endDate, string marketName, List<Symbol> symbols)
    {
        TickType = tickType;
        SecurityType = securityType;
        Resolution = resolution;
        StartDate = startDate;
        EndDate = endDate;
        MarketName = marketName;
        Symbols = symbols;
    }

    /// <summary>Turns the ticker keys into Lean symbols of the given security type and market.</summary>
    private static IReadOnlyCollection<Symbol> BuildSymbols(Dictionary<string, string> tickers, SecurityType securityType, string market)
    {
        if (tickers == null || tickers.Count == 0)
        {
            throw new ArgumentException($"{nameof(BaseDataDownloadConfig)}: no tickers were given to download.");
        }

        return tickers.Keys.Select(ticker => ToSymbol(ticker, securityType, market)).ToList();
    }

    /// <summary>
    /// Parses a user ticker into a symbol. Falls back to a plain symbol when the ticker is not in one of the
    /// recognised representations (for example a bare equity ticker).
    /// </summary>
    private static Symbol ToSymbol(string ticker, SecurityType securityType, string market)
    {
        try
        {
            var parsed = SymbolRepresentation.ParseTickerFromUserInput(ticker, securityType, market);
            if (parsed != null)
            {
                return parsed;
            }
        }
        catch (Exception ex)
        {
            Log.Debug($"{nameof(BaseDataDownloadConfig)}: could not parse ticker '{ticker}' ({ex.Message}); using a plain symbol.");
        }

        return Symbol.Create(ticker, securityType, market);
    }

    /// <summary>Parses an eight-character yyyyMMdd date.</summary>
    protected static DateTime ParseDate(string date) =>
        DateTime.ParseExact(date, DateFormat.EightCharacter, CultureInfo.InvariantCulture);

    /// <summary>Parses a string into the enum <typeparamref name="TEnum"/>, listing the valid values on failure.</summary>
    protected static TEnum ParseEnum<TEnum>(string value) where TEnum : struct, Enum
    {
        if (!Enum.TryParse(value, ignoreCase: true, out TEnum result) || !Enum.IsDefined(result))
        {
            throw new ArgumentException($"'{value}' is not a valid {typeof(TEnum).Name}. Valid values: {string.Join(", ", Enum.GetNames<TEnum>())}.");
        }

        return result;
    }
}
