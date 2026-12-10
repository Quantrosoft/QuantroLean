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
using QuantConnect.Util;
using QuantConnect.Configuration;
using QuantConnect.Securities;
using QuantConnect.DownloaderDataProvider.Launcher.Models.Constants;

namespace QuantConnect.DownloaderDataProvider.Launcher.Models;

/// <summary>
/// A download of market data (trade, quote or open interest) for a set of symbols at a chosen resolution. The tick
/// type and resolution are read from the configuration on top of the common settings of the base class.
/// </summary>
public sealed class DataDownloadConfig : BaseDataDownloadConfig
{
    /// <summary>The data type Lean stores for this resolution and tick type.</summary>
    public override Type DataType => LeanData.GetDataType(Resolution, TickType);

    /// <summary>Reads the tick type and resolution from the configuration, in addition to the base settings.</summary>
    public DataDownloadConfig()
    {
        TickType = ParseEnum<TickType>(Config.Get(DownloaderCommandArguments.CommandDataType));
        Resolution = ParseEnum<Resolution>(Config.Get(DownloaderCommandArguments.CommandResolution));
    }

    /// <summary>Builds the configuration from explicit values.</summary>
    public DataDownloadConfig(TickType tickType, SecurityType securityType, Resolution resolution,
        DateTime startDate, DateTime endDate, string marketName, List<Symbol> symbols)
        : base(tickType, securityType, resolution, startDate, endDate, marketName, symbols)
    {
    }
}
