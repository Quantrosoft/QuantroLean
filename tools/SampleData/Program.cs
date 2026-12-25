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
using System.IO;
using System.Linq;
using System.Net.Http;
using System.Security.Cryptography;
using System.Text;
using System.Text.Encodings.Web;
using System.Text.Json;
using System.Text.Json.Nodes;

namespace QuantroLean.Tools.SampleData
{
   /// <summary>Puts the data the examples of this repository run on into a Lean data folder. None of it is part of the
   /// repository; this tool takes it from Lean, bit-exact: every file is checked against its size and SHA-256 at Lean
   /// commit <see cref="LeanCommit"/>, the commit the Lean NuGet packages of Directory.Packages.props were built from.
   /// Text files are compared with LF line ends (git may check them out with CRLF).
   ///
   /// Three of the files - the market-hours database in both of its formats and the symbol-properties database - are
   /// Lean's base plus QuantroLean's own Dukascopy rows. The tool fetches Lean's base (SHA-256 checked), then merges in
   /// the Dukascopy overlay shipped next to this tool (data-overlay/, which is this repository's own MIT content), and
   /// writes the result.
   ///
   /// Usage:
   ///   SampleData --to &lt;data folder&gt; --from &lt;Data folder of a Lean clone&gt;   copy from a local Lean clone
   ///   SampleData --to &lt;data folder&gt; --download                           download from github.com/QuantConnect/Lean
   /// A plain file already in the target with the right content is kept; one with other content stops the tool
   /// (exit 2) without touching it. The three merged files are always (re)written from Lean's base and the overlay.</summary>
   internal static class Program
   {
      private const string LeanCommit = "78ec670f01303b9c2d6724b06af1033e3ceabbb3";

      // Bit-exact Lean files: fetched and checked against size and SHA-256, then written unchanged.
      private static readonly (string Path, long Size, string Sha256)[] Files =
      {
         // SmaCrossoverAlgorithm (C#, Python): SPY minute bars 2013-10-04 to 2013-10-11
         ("equity/usa/minute/spy/20131004_trade.zip", 7694, "d9a7fb035d3455b5d47e4e4c18f19384ca9b43d03925739cb3f0393ababa0954"),
         ("equity/usa/minute/spy/20131004_quote.zip", 11970, "3ca617ce36c17dc1581748d69e7afd697df51d164bbb1fc8681f097dde8c5f05"),
         ("equity/usa/minute/spy/20131007_trade.zip", 8791, "42a51db3d3b07cb5421189b92bf831d996b9369e2211b5bea54e6af2dcfcd173"),
         ("equity/usa/minute/spy/20131007_quote.zip", 12919, "79bedca5cdc5fd6f48b66f8f8cfb1832dfb9ac98f69a246824b3c64a311eb3b3"),
         ("equity/usa/minute/spy/20131008_trade.zip", 9549, "3632ac059d585b702a6c01851dbcb8c21c7d599d84ab1b8bcae8e3e3578c8bd0"),
         ("equity/usa/minute/spy/20131008_quote.zip", 14020, "8c9b18c67a3cb3109186898603f52781b4c3c2bacdaa6a439d27765fb1233c89"),
         ("equity/usa/minute/spy/20131009_trade.zip", 9224, "72d7d50c7eb24084a205c0c25a3f56b372675527addfe8d05f90c64aeb7943e8"),
         ("equity/usa/minute/spy/20131009_quote.zip", 13649, "74c5f5aa899c1ff2b37e736585595bc30244d7a8262c3fbdcb989ec054d61494"),
         ("equity/usa/minute/spy/20131010_trade.zip", 10054, "deb8c6873ebfe5071e13c255c47bde76b7b086a70ce29a8832a8fc0cd089b1de"),
         ("equity/usa/minute/spy/20131010_quote.zip", 14224, "7a07dbd4f6372a66dfe27b5ab1f270594e464ca7a8ceef1d0a53c45813f6289a"),
         ("equity/usa/minute/spy/20131011_trade.zip", 8356, "28dbc224a97d8273f9aac4316a8cae2e8dda01ec7fcd3c3a38f9ed746d315e83"),
         ("equity/usa/minute/spy/20131011_quote.zip", 12613, "d9c42e80df2ab1acd503bf20e950b6f2f8a67461619ab78d0bdee74be97c6445"),
         ("equity/usa/factor_files/spy.csv", 2649, "ad53e292de2e7076ff36721e1dcffd1db0d04fe6813b59aeece8620fb0d4cec1"),
         // NinjaScript example (SmaCrossoverStrategy): SPY ticks 2013-10-07, trades and quotes
         ("equity/usa/tick/spy/20131007_trade.zip", 905882, "1d966532ad3e9d4fcf835d4dec182f06cff970937ca97b4fcae8bac65e85688e"),
         ("equity/usa/tick/spy/20131007_quote.zip", 6671973, "e3186f734f51b27fbe75632c54bc6d30e00ff742d4dd15949a86d40e0bab62fc"),
         // security identifier database
         ("symbol-properties/security-database.csv", 158, "f44be6a97ccd3ea4e89574b3982f053f0a0dac418c0096447805058be755dd66"),
      };

      private enum Merge { CsvAppend, JsonEntries, JsonVersion2 }

      // The closed days of the overlay's market are only around the new year. Lean logs an ERROR when a calendar ends, 45
      // days before its last date unless the calendar sets its own notice; -303 is what Lean's file uses for such a market
      // (cfd-oanda): 303 days after the last date, in November, when the next dates are about to be published.
      private const int CalendarNoticeDays = -303;

      // Lean base + QuantroLean Dukascopy overlay: the base is fetched and SHA-256 checked, the overlay is merged in.
      private static readonly (string Path, long BaseSize, string BaseSha256, string Overlay, Merge Kind)[] Merged =
      {
         ("symbol-properties/symbol-properties-database.csv", 713032,
            "f7c70706eedf9b0334c2ee5d5d58190345dab80a1fc9b7412cca5c846c8a04fc", "symbol-properties-dukascopy.csv", Merge.CsvAppend),
         // the file Lean reads; it takes the version 1 file below only when this one is missing, with an ERROR line per run
         ("market-hours/market-hours.json", 352660,
            "b41746f884f6728734048e038c8fe9ef5f1c7ebf33a38c613cfa34783f3ab5c8", "market-hours-dukascopy.json", Merge.JsonVersion2),
         // the same database in its version 1 format, which the tools in tools/BotCorpus read
         ("market-hours/market-hours-database.json", 3397796,
            "7d205c2c7024386d4ec80afcbb4d3ead74ecc89a9205378a3cc01547c119eaa2", "market-hours-dukascopy.json", Merge.JsonEntries),
      };

      private static HttpClient _http;
      private static bool _download;
      private static string _from;

      private static int Main(string[] args)
      {
         string to = null;
         for (int i = 0; i < args.Length; i++)
         {
            switch (args[i])
            {
               case "--to" when i + 1 < args.Length: to = args[++i]; break;
               case "--from" when i + 1 < args.Length: _from = args[++i]; break;
               case "--download": _download = true; break;
               default:
                  return Usage($"unknown argument '{args[i]}'");
            }
         }
         if (to == null) return Usage("--to is missing");
         if ((_from == null) == !_download) return Usage("give exactly one of --from <folder> and --download");
         if (_from != null && !Directory.Exists(_from)) return Usage($"--from folder '{_from}' does not exist");

         using (_http = _download ? new HttpClient { Timeout = TimeSpan.FromMinutes(5) } : null)
         {
            int fetched = 0, kept = 0;
            try
            {
               foreach (var (path, size, sha256) in Files)
               {
                  var state = WritePlain(to, path, size, sha256);
                  if (state < 0) return -state;
                  fetched += state;
                  kept += 1 - state;
               }

               foreach (var m in Merged)
               {
                  var state = WriteMerged(to, m.Path, m.BaseSize, m.BaseSha256, m.Overlay, m.Kind);
                  if (state < 0) return -state;
                  fetched += state;
               }
            }
            catch (Exception ex)
            {
               Console.Error.WriteLine("ERROR " + ex.Message);
               return 3;
            }

            Console.WriteLine($"{fetched} file(s) fetched/merged, {kept} already present; Lean commit {LeanCommit}.");
            return 0;
         }
      }

      /// <summary>Fetches a bit-exact Lean file. Returns 1 if written, 0 if an equal file was already there, or a
      /// negative exit code on error.</summary>
      private static int WritePlain(string to, string path, long size, string sha256)
      {
         var target = Path.Combine(to, path.Replace('/', Path.DirectorySeparatorChar));
         if (File.Exists(target))
         {
            var have = Hash(Content(File.ReadAllBytes(target), path));
            if (have != sha256)
            {
               Console.Error.WriteLine($"ERROR {target} exists with other content (SHA-256 {have}, Lean has {sha256}). "
                                       + "Not touched - move it away and run again.");
               return -2;
            }
            Console.WriteLine($"ok    {path}");
            return 0;
         }

         var data = Content(Get(path, out var source), path);
         var got = Hash(data);
         if (data.LongLength != size || got != sha256)
         {
            Console.Error.WriteLine($"ERROR {source}: {data.LongLength} bytes, SHA-256 {got}; Lean commit {LeanCommit} has "
                                    + $"{size} bytes, SHA-256 {sha256}. Nothing written.");
            return -3;
         }
         WriteFile(target, data);
         Console.WriteLine($"got   {path} ({size} bytes)");
         return 1;
      }

      /// <summary>Fetches Lean's base of a database, checks it, merges the Dukascopy overlay and writes the result.
      /// Returns 1 on success or a negative exit code on error.</summary>
      private static int WriteMerged(string to, string path, long baseSize, string baseSha, string overlayFile, Merge kind)
      {
         var baseData = Content(Get(path, out var source), path);
         var got = Hash(baseData);
         if (baseData.LongLength != baseSize || got != baseSha)
         {
            Console.Error.WriteLine($"ERROR {source}: {baseData.LongLength} bytes, SHA-256 {got}; Lean commit {LeanCommit} "
                                    + $"has {baseSize} bytes, SHA-256 {baseSha}. Nothing written.");
            return -3;
         }

         var overlayPath = Path.Combine(AppContext.BaseDirectory, "data-overlay", overlayFile);
         if (!File.Exists(overlayPath))
         {
            Console.Error.WriteLine($"ERROR overlay '{overlayPath}' not found (it ships next to this tool). Nothing written.");
            return -4;
         }

         var merged = kind switch
         {
            Merge.CsvAppend => MergeCsv(baseData, File.ReadAllBytes(overlayPath)),
            Merge.JsonEntries => MergeJsonEntries(baseData, File.ReadAllText(overlayPath, Encoding.UTF8)),
            _ => MergeJsonVersion2(baseData, File.ReadAllText(overlayPath, Encoding.UTF8)),
         };

         var target = Path.Combine(to, path.Replace('/', Path.DirectorySeparatorChar));
         WriteFile(target, merged);
         Console.WriteLine($"merged {path} (Lean base {baseSize} bytes + {overlayFile})");
         return 1;
      }

      /// <summary>Appends the overlay rows to Lean's base CSV, both with LF line ends and a single trailing newline.</summary>
      private static byte[] MergeCsv(byte[] baseData, byte[] overlay)
      {
         var baseText = Encoding.UTF8.GetString(baseData).TrimEnd('\n');
         var overlayText = Encoding.UTF8.GetString(Content(overlay, ".csv")).Trim('\n');
         return Encoding.UTF8.GetBytes(baseText + "\n" + overlayText + "\n");
      }

      /// <summary>Adds the overlay's entries to the "entries" object of Lean's market-hours database in its version 1
      /// format (market-hours-database.json).</summary>
      private static byte[] MergeJsonEntries(byte[] baseData, string overlayJson)
      {
         var root = JsonNode.Parse(Encoding.UTF8.GetString(baseData)).AsObject();
         var entries = root["entries"].AsObject();
         var overlay = JsonNode.Parse(overlayJson).AsObject();
         foreach (var kv in overlay)
         {
            entries[kv.Key] = kv.Value?.DeepClone();
         }
         return ToBytes(root);
      }

      /// <summary>Adds the overlay's entries to the version 2 format of Lean's market-hours database (market-hours.json):
      /// an entry there names a calendar (its closed days, early closes and late opens) and a schedule (its week). The
      /// overlay itself stays in the version 1 notation, so it is written once for both files. A date with an early close
      /// and a later late open pauses in between, a holiday is closed whatever else is set, as Lean reads version 1.</summary>
      private static byte[] MergeJsonVersion2(byte[] baseData, string overlayJson)
      {
         var root = JsonNode.Parse(Encoding.UTF8.GetString(baseData)).AsObject();
         var database = root["2"]?.AsObject()
                        ?? throw new InvalidDataException("market-hours.json has no version 2 of the database.");
         foreach (var kv in JsonNode.Parse(overlayJson).AsObject())
         {
            // "<security type>-<market>-<ticker>", "[*]" for every ticker without an entry of its own
            var key = kv.Key.ToLowerInvariant().Split('-', 3);
            var entry = kv.Value.AsObject();
            var ticker = key[2] == "[*]" ? "*" : key[2];
            var name = ticker == "*" ? $"{key[0]}-{key[1]}" : $"{key[0]}-{key[1]}-{ticker}";

            string Day(string date) => DateTime.ParseExact(date, "M/d/yyyy", CultureInfo.InvariantCulture)
                                               .ToString("yyyyMMdd", CultureInfo.InvariantCulture);
            JsonArray Dates(IEnumerable<string> days) => new(days.Order().Select(x => (JsonNode)x).ToArray());
            var closed = entry["holidays"].AsArray().Select(x => Day((string)x)).ToHashSet();
            var closes = entry["earlyCloses"].AsObject().ToDictionary(x => Day(x.Key), x => (string)x.Value);
            var opens = entry["lateOpens"].AsObject().ToDictionary(x => Day(x.Key), x => (string)x.Value);
            var hours = new JsonArray();
            foreach (var dates in closes.Keys.Union(opens.Keys).Where(x => !closed.Contains(x))
                                        .GroupBy(x => (Close: closes.GetValueOrDefault(x), Open: opens.GetValueOrDefault(x)))
                                        .OrderBy(x => x.Key))
            {
               var times = new JsonObject();
               if (dates.Key.Close != null) times["close"] = dates.Key.Close;
               if (dates.Key.Open != null) times["open"] = dates.Key.Open;
               times["dates"] = Dates(dates);
               hours.Add(times);
            }

            var week = new JsonObject();
            foreach (var day in Enum.GetNames<DayOfWeek>().Select(x => x.ToLowerInvariant()))
            {
               if (entry[day].AsArray().Count > 0) week[day] = entry[day].DeepClone();
            }
            database["calendars"].AsObject().Add(name, new JsonObject
            {
               ["noticeDays"] = CalendarNoticeDays,
               ["timeZone"] = (string)entry["exchangeTimeZone"],
               ["days"] = new JsonObject { ["closed"] = Dates(closed) },
               ["hours"] = hours,
            });
            database["schedules"].AsObject().Add(name, new JsonArray(week));
            database["entries"][key[0]].AsArray().Add(new JsonObject
            {
               ["market"] = key[1],
               ["tickers"] = new JsonArray(ticker),
               ["dataTimeZone"] = (string)entry["dataTimeZone"],
               ["exchangeTimeZone"] = (string)entry["exchangeTimeZone"],
               ["calendars"] = new JsonArray(name),
               ["schedule"] = name,
            });
         }
         return ToBytes(root);
      }

      private static byte[] ToBytes(JsonNode root)
      {
         var options = new JsonSerializerOptions { WriteIndented = true, Encoder = JavaScriptEncoder.UnsafeRelaxedJsonEscaping };
         return Encoding.UTF8.GetBytes(root.ToJsonString(options) + "\n");
      }

      /// <summary>Downloads the Lean file or reads it from the --from folder; returns its raw bytes.</summary>
      private static byte[] Get(string path, out string source)
      {
         if (_download)
         {
            source = $"https://raw.githubusercontent.com/QuantConnect/Lean/{LeanCommit}/Data/{path}";
            return _http.GetByteArrayAsync(source).GetAwaiter().GetResult();
         }
         source = Path.Combine(_from, path.Replace('/', Path.DirectorySeparatorChar));
         if (!File.Exists(source))
         {
            throw new FileNotFoundException($"{source} does not exist in the Lean data folder.");
         }
         return File.ReadAllBytes(source);
      }

      private static void WriteFile(string target, byte[] data)
      {
         Directory.CreateDirectory(Path.GetDirectoryName(target));
         var tmp = target + ".tmp";
         File.WriteAllBytes(tmp, data);
         File.Move(tmp, target, overwrite: true);
      }

      /// <summary>The bytes to hash/write: text files with LF line ends, everything else unchanged.</summary>
      private static byte[] Content(byte[] data, string path)
      {
         foreach (var ext in new[] { ".csv", ".json", ".md", ".txt" })
         {
            if (path.EndsWith(ext, StringComparison.OrdinalIgnoreCase))
            {
               return Encoding.UTF8.GetBytes(Encoding.UTF8.GetString(data).Replace("\r\n", "\n"));
            }
         }
         return data;
      }

      private static string Hash(byte[] data) => Convert.ToHexString(SHA256.HashData(data)).ToLowerInvariant();

      private static int Usage(string error)
      {
         Console.Error.WriteLine("ERROR " + error);
         Console.Error.WriteLine("usage: SampleData --to <data folder> (--from <Data folder of a Lean clone> | --download)");
         return 1;
      }
   }
}
