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
using QuantConnect.Data.UniverseSelection;

namespace QuantConnect.DownloaderDataProvider.Launcher.Models;

/// <summary>
/// A download of the option universe (the chain of contracts) for a set of underlyings. The resolution is always
/// daily; the data type depends on the security type.
/// </summary>
public sealed class DataUniverseDownloadConfig : BaseDataDownloadConfig
{
    /// <summary>The universe data type for the configured security type.</summary>
    public override Type DataType { get; }

    /// <summary>Reads the base settings, fixes the resolution to daily and picks the universe data type.</summary>
    public DataUniverseDownloadConfig()
    {
        Resolution = Resolution.Daily;
        DataType = UniverseTypeFor(SecurityType);
    }

    /// <summary>Maps a security type to its option-universe data type; throws for types without a universe download.</summary>
    private static Type UniverseTypeFor(SecurityType securityType) => securityType switch
    {
        SecurityType.Option or SecurityType.IndexOption => typeof(OptionUniverse),
        _ => throw new NotImplementedException($"No universe download is implemented for the security type '{securityType}'."),
    };
}
