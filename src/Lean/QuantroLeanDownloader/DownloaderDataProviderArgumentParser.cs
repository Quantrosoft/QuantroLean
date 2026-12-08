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

using System.Collections.Generic;
using QuantConnect.Configuration;
using McMaster.Extensions.CommandLineUtils;
using QuantConnect.DownloaderDataProvider.Launcher.Models.Constants;

namespace QuantConnect.DownloaderDataProvider.Launcher;

/// <summary>
/// Declares the downloader's command-line options and parses an argument array into the configuration dictionary the
/// program reads from. The parsing itself is Lean's shared <see cref="ApplicationParser"/>.
/// </summary>
public static class DownloaderDataProviderArgumentParser
{
    private const string ApplicationName = "QuantroLeanDownloader";
    private const string ApplicationDescription = "Downloads historical data for the configured source and writes it into the Lean data folder.";
    private const string ApplicationHelpText = "Pass --data-downloader, --data-type, --tickers, --security-type, --market, --resolution, --start-date and --end-date.";

    private static readonly List<CommandLineOption> Options = new()
    {
        new CommandLineOption(DownloaderCommandArguments.CommandDownloaderDataDownloader, CommandOptionType.SingleValue),
        new CommandLineOption(DownloaderCommandArguments.CommandDataType, CommandOptionType.SingleValue),
        new CommandLineOption(DownloaderCommandArguments.CommandTickers, CommandOptionType.MultipleValue),
        new CommandLineOption(DownloaderCommandArguments.CommandSecurityType, CommandOptionType.SingleValue),
        new CommandLineOption(DownloaderCommandArguments.CommandMarketName, CommandOptionType.SingleValue),
        new CommandLineOption(DownloaderCommandArguments.CommandResolution, CommandOptionType.SingleValue),
        new CommandLineOption(DownloaderCommandArguments.CommandStartDate, CommandOptionType.SingleValue),
        new CommandLineOption(DownloaderCommandArguments.CommandEndDate, CommandOptionType.SingleValue),
    };

    /// <summary>Parses the arguments into a dictionary of option name to value.</summary>
    public static Dictionary<string, object> ParseArguments(string[] args) =>
        ApplicationParser.Parse(ApplicationName, ApplicationDescription, ApplicationHelpText, args, Options);
}
