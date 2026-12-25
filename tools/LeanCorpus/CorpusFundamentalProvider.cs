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
using System.Globalization;
using System.IO;
using System.Linq;
using QuantConnect;
using QuantConnect.Configuration;
using QuantConnect.Data.Fundamental;
using QuantConnect.Data.UniverseSelection;

namespace QuantroLean.Tools.LeanCorpus
{
    /// <summary>
    /// [SHARE-LIST] What an algorithm that chooses its shares every day reads about them: the lines of
    /// <c>equity/usa/fundamental/coarse/&lt;day&gt;.csv</c> (tools/BotCorpus/lean_bars.py --share-list), price, volume, dollar volume
    /// and whether the line is a company. Lean's own reader of these files answers "no" to HasFundamentalData for every share,
    /// so that an algorithm that asks for it first, as most of them do, is left without one; the file knows. A folder
    /// without the files answers as Lean does: nothing. Company figures (price/earnings, sector, market value ...) are not in the
    /// corpus: they stay empty (NaN, 0, null), and the names that were asked for go to <c>corpus-fundamental-log</c>.
    /// </summary>
    public sealed class CorpusFundamentalProvider : BaseFundamentalDataProvider
    {
        private const int Days = 8;     // days kept: a selection asks one, a history request walks through them in order
        private readonly Dictionary<DateTime, Dictionary<SecurityIdentifier, CoarseFundamental>> _days =
            new Dictionary<DateTime, Dictionary<SecurityIdentifier, CoarseFundamental>>();
        private readonly Queue<DateTime> _order = new Queue<DateTime>();
        private readonly SortedSet<string> _missing = new SortedSet<string>(StringComparer.Ordinal);
        private readonly object _lock = new object();

        public override T Get<T>(DateTime time, SecurityIdentifier securityIdentifier, FundamentalProperty name)
        {
            lock (_lock)
            {
                var known = name == FundamentalProperty.Price || name == FundamentalProperty.Value || name == FundamentalProperty.Market
                    || name == FundamentalProperty.Volume || name == FundamentalProperty.DollarVolume || name == FundamentalProperty.PriceFactor
                    || name == FundamentalProperty.SplitFactor || name == FundamentalProperty.HasFundamentalData;
                if (!known)
                {
                    _missing.Add(name.ToString());
                    return GetDefault<T>();
                }
                if (!Day(time.Date).TryGetValue(securityIdentifier, out var line))
                    return GetDefault<T>();
                object value;
                switch (name)
                {
                    case FundamentalProperty.Price: value = line.Price; break;
                    case FundamentalProperty.Value: value = line.Value; break;
                    case FundamentalProperty.Market: value = line.Market; break;
                    case FundamentalProperty.Volume: value = line.Volume; break;
                    case FundamentalProperty.DollarVolume: value = line.DollarVolume; break;
                    case FundamentalProperty.PriceFactor: value = line.PriceFactor; break;
                    case FundamentalProperty.SplitFactor: value = line.SplitFactor; break;
                    default: value = line.HasFundamentalData; break;
                }
                return value is T same ? same : (T)Convert.ChangeType(value, typeof(T), CultureInfo.InvariantCulture);
            }
        }

        private Dictionary<SecurityIdentifier, CoarseFundamental> Day(DateTime day)
        {
            if (_days.TryGetValue(day, out var lines))
                return lines;
            lines = new Dictionary<SecurityIdentifier, CoarseFundamental>();
            var path = Path.Combine(Globals.DataFolder, "equity", "usa", "fundamental", "coarse",
                day.ToString("yyyyMMdd", CultureInfo.InvariantCulture) + ".csv");
            using (var stream = DataProvider.Fetch(path))
            {
                if (stream != null)
                {
                    using var reader = new StreamReader(stream);
                    string text;
                    while ((text = reader.ReadLine()) != null)
                    {
                        var line = CoarseFundamentalDataProvider.Read(text, day);
                        if (line == null)
                            throw new InvalidDataException($"{path}: not a line of the share list: {text}");
                        lines[line.Symbol.ID] = line;
                    }
                }
            }
            if (_order.Count == Days)
                _days.Remove(_order.Dequeue());
            _order.Enqueue(day);
            _days[day] = lines;
            return lines;
        }

        /// <summary>Writes the names of the company figures the run asked for and the corpus does not have.</summary>
        public void WriteLog()
        {
            var path = Config.Get("corpus-fundamental-log");
            if (path.Length == 0)
                return;
            lock (_lock)
            {
                if (_missing.Any())
                    File.WriteAllLines(path, _missing);
            }
        }
    }
}
