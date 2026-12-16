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
using System.Collections.Generic;
using System.IO;
using System.Linq;
using QuantConnect;
using QuantConnect.Configuration;
using QuantConnect.Lean.Engine.DataFeeds;

namespace QuantroLean.Tools.LeanCorpus
{
    /// <summary>
    /// Lean's file data provider that serves the corpus bars for any ticker of a security type. A price file
    /// (<c>&lt;type&gt;/&lt;market&gt;/&lt;resolution&gt;/&lt;ticker&gt;/&lt;day&gt;_&lt;kind&gt;.zip</c>, or for hour and daily
    /// <c>&lt;type&gt;/&lt;market&gt;/&lt;resolution&gt;/&lt;ticker&gt;[_&lt;kind&gt;].zip</c>) that is not in the data folder is
    /// read from the type's corpus ticker instead: <c>corpus-map-equity</c>, <c>corpus-map-forex</c>,
    /// <c>corpus-map-crypto</c>, <c>corpus-map-cfd</c> = "&lt;market&gt;/&lt;ticker&gt;" (for example "usa/spy"). Stable coins
    /// quoted in a fiat currency (USDT/USD ...) are not redirected: a corpus price for them would be wrong, not missing.
    /// Every redirected ticker is listed in <c>corpus-redirect-log</c> (one "type market ticker -> market ticker" line).
    /// Map files, factor files, fundamentals and other data are not redirected.
    /// </summary>
    public sealed class CorpusDataProvider : DefaultDataProvider
    {
        private static readonly HashSet<string> s_resolutions =
            new HashSet<string>(StringComparer.OrdinalIgnoreCase) { "tick", "second", "minute", "hour", "daily" };
        private static readonly string[] s_stableCoins = { "usdt", "usdc", "busd", "tusd", "dai", "usdp", "fdusd", "pax" };
        private static readonly string[] s_fiat = { "usd", "eur", "gbp", "jpy", "chf", "aud", "cad", "nzd" };

        private readonly Dictionary<string, string[]> _map = new Dictionary<string, string[]>(StringComparer.OrdinalIgnoreCase);
        private readonly SortedSet<string> _redirected = new SortedSet<string>(StringComparer.Ordinal);
        private readonly object _lock = new object();

        public CorpusDataProvider()
        {
            foreach (var type in new[] { "equity", "forex", "crypto", "cfd" })
            {
                var value = Config.Get("corpus-map-" + type);
                var parts = value.Split('/');
                if (parts.Length == 2 && parts[0].Length > 0 && parts[1].Length > 0)
                    _map[type] = new[] { parts[0].ToLowerInvariant(), parts[1].ToLowerInvariant() };
            }
        }

        public override Stream Fetch(string key)
        {
            var redirected = Redirect(key);
            return base.Fetch(redirected ?? key);
        }

        /// <summary>The corpus file that stands in for <paramref name="key"/>, or null to read it as it is.</summary>
        private string Redirect(string key)
        {
            if (string.IsNullOrEmpty(key) || File.Exists(key))
                return null;
            var full = Path.GetFullPath(key);
            var root = Path.GetFullPath(Globals.DataFolder);
            if (!full.StartsWith(root, StringComparison.OrdinalIgnoreCase))
                return null;
            var parts = full.Substring(root.Length).Split(new[] { '/', '\\' }, StringSplitOptions.RemoveEmptyEntries);
            // type, market, resolution, then either ticker/file or file
            if (parts.Length < 4 || !_map.TryGetValue(parts[0], out var target) || !s_resolutions.Contains(parts[2]))
                return null;
            string ticker, rebuilt;
            if (parts.Length == 5)
            {
                ticker = parts[3];
                if (IsStableCoinPair(parts[0], ticker))
                    return null;
                rebuilt = Path.Combine(root, parts[0], target[0], parts[2], target[1], parts[4]);
            }
            else if (parts.Length == 4)
            {
                var file = parts[3];
                var cut = file.IndexOfAny(new[] { '_', '.' });
                if (cut <= 0)
                    return null;
                ticker = file.Substring(0, cut);
                if (IsStableCoinPair(parts[0], ticker))
                    return null;
                rebuilt = Path.Combine(root, parts[0], target[0], parts[2], target[1] + file.Substring(cut));
            }
            else
            {
                return null;
            }
            if (!File.Exists(rebuilt))
                return null;
            lock (_lock)
                _redirected.Add($"{parts[0]} {parts[1]} {ticker} -> {target[0]} {target[1]}");
            return rebuilt;
        }

        private static bool IsStableCoinPair(string type, string ticker)
        {
            if (!type.Equals("crypto", StringComparison.OrdinalIgnoreCase))
                return false;
            var t = ticker.ToLowerInvariant();
            foreach (var coin in s_stableCoins)
                foreach (var fiat in s_fiat.Concat(s_stableCoins))
                    if (coin != fiat && (t == coin + fiat || t == fiat + coin))
                        return true;
            return false;
        }

        /// <summary>Writes the redirected tickers to <c>corpus-redirect-log</c>.</summary>
        public void WriteLog()
        {
            var path = Config.Get("corpus-redirect-log");
            if (path.Length == 0)
                return;
            lock (_lock)
                File.WriteAllLines(path, _redirected);
        }
    }
}
