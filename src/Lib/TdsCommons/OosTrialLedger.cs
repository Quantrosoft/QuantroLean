// MIT License
//
// Copyright (c) 2026 Quantrosoft Pte. Ltd.
//
// Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated
// documentation files (the "Software"), to deal in the Software without restriction, including without limitation the
// rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and to permit
// persons to whom the Software is furnished to do so, subject to the following conditions:
//
// The above copyright notice and this permission notice shall be included in all copies or substantial portions of the
// Software.
//
// THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE
// WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR
// COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR
// OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.
using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Security.Cryptography;
using System.Text;

namespace TdsCommons
{
    /// <summary>
    /// [OOS-GUARD] One row of the trial ledger, format 1 (count every trial a choice was made from).
    /// Plain fields; <see cref="ToJsonLine"/> writes the row as one JSON line (BCL only, so .NET Framework, .NET and Python through
    /// pythonnet share it). <see cref="OosTrialLedger"/> holds everything every engine and Python must do the same way: the row text,
    /// appending it to the run's file, reading a bot's folder (strict, fail loud), the parameter hash, the procedure id and N and V.
    /// </summary>
    public sealed class OosTrialRow
    {
        /// <summary>"set" (one parameter set on one window) or "procedure" (a procedure's stitched out-of-sample path).</summary>
        public string Level = "set";
        public string Bot = "";
        /// <summary>UTC start yyyyMMddTHHmmssZ + "_" + process id (<see cref="OosTrialLedger.RunId"/>).</summary>
        public string RunId = "";
        /// <summary>The bot's code: repository -> commit (the config sidecar's bot.tuple), or {"algoSha256": ...} without one.</summary>
        public IDictionary<string, string> Tuple = new Dictionary<string, string>();
        public string ConfigSha256 = "";
        public string Engine = "";
        public string DataMode = "";
        public string[] Symbols = new string[0];
        public string DataSource = "";
        public string ProcedureText = "";
        /// <summary><see cref="OosTrialLedger.ProcedureId"/> of <see cref="ProcedureText"/>.</summary>
        public string ProcedureId = "";
        public int WindowIndex;
        /// <summary>"is", "oos" (one window's test) or "stitched" (level procedure, index -1).</summary>
        public string WindowPart = "is";
        public DateTime WindowFromUtc;
        public DateTime WindowToUtc;
        public string ParamsHash = "";
        /// <summary>The engine's fitness of the trial; null when it is not rankable (QuantroFitness minimum trades).</summary>
        public double? Fitness;
        /// <summary>Per-period (daily) Sharpe ratio, CoFu.SharpeMoments of the window's daily equity P&amp;L; null below 3 periods.</summary>
        public double? SharpeDaily;
        public int Periods;
        public int Trades;
        public DateTime WrittenUtc;

        /// <summary>The row as one JSON object (no line break), keys and order of the OOS-guard spec; times as ISO UTC with Z, doubles
        /// round-trip, NaN / infinite as null.</summary>
        public string ToJsonLine()
        {
            var sb = new StringBuilder(512);
            sb.Append("{\"format\": ").Append(OosTrialLedger.Format.ToString(CultureInfo.InvariantCulture));
            sb.Append(", \"level\": ").Append(Js(Level));
            sb.Append(", \"bot\": ").Append(Js(Bot));
            sb.Append(", \"runId\": ").Append(Js(RunId));
            sb.Append(", \"tuple\": {");
            bool first = true;
            foreach (var kv in Tuple.OrderBy(k => k.Key, StringComparer.Ordinal))
            {
                sb.Append(first ? "" : ", ").Append(Js(kv.Key)).Append(": ").Append(Js(kv.Value));
                first = false;
            }
            sb.Append("}");
            sb.Append(", \"configSha256\": ").Append(Js(ConfigSha256));
            sb.Append(", \"engine\": ").Append(Js(Engine));
            sb.Append(", \"dataMode\": ").Append(Js(DataMode));
            sb.Append(", \"symbols\": [").Append(string.Join(", ", Symbols.Select(Js))).Append("]");
            sb.Append(", \"dataSource\": ").Append(Js(DataSource));
            sb.Append(", \"procedure\": {\"id\": ").Append(Js(ProcedureId)).Append(", \"text\": ").Append(Js(ProcedureText)).Append("}");
            sb.Append(", \"window\": {\"index\": ").Append(WindowIndex.ToString(CultureInfo.InvariantCulture))
              .Append(", \"part\": ").Append(Js(WindowPart))
              .Append(", \"fromUtc\": ").Append(Js(OosTrialLedger.Iso(WindowFromUtc)))
              .Append(", \"toUtc\": ").Append(Js(OosTrialLedger.Iso(WindowToUtc))).Append("}");
            sb.Append(", \"paramsHash\": ").Append(Js(ParamsHash));
            sb.Append(", \"fitness\": ").Append(Num(Fitness));
            sb.Append(", \"sharpeDaily\": ").Append(Num(SharpeDaily));
            sb.Append(", \"periods\": ").Append(Periods.ToString(CultureInfo.InvariantCulture));
            sb.Append(", \"trades\": ").Append(Trades.ToString(CultureInfo.InvariantCulture));
            sb.Append(", \"writtenUtc\": ").Append(Js(OosTrialLedger.Iso(WrittenUtc)));
            sb.Append("}");
            return sb.ToString();
        }

        private static string Num(double? v)
        {
            if (!v.HasValue || double.IsNaN(v.Value) || double.IsInfinity(v.Value))
                return "null";
            return v.Value.ToString("R", CultureInfo.InvariantCulture);
        }

        /// <summary>A JSON string literal (RFC 8259 escapes).</summary>
        public static string Js(string s)
        {
            if (s == null)
                return "null";
            var sb = new StringBuilder(s.Length + 2);
            sb.Append('"');
            foreach (char c in s)
            {
                switch (c)
                {
                    case '"': sb.Append("\\\""); break;
                    case '\\': sb.Append("\\\\"); break;
                    case '\n': sb.Append("\\n"); break;
                    case '\r': sb.Append("\\r"); break;
                    case '\t': sb.Append("\\t"); break;
                    case '\b': sb.Append("\\b"); break;
                    case '\f': sb.Append("\\f"); break;
                    default:
                        if (c < 0x20)
                            sb.Append("\\u").Append(((int)c).ToString("x4", CultureInfo.InvariantCulture));
                        else
                            sb.Append(c);
                        break;
                }
            }
            sb.Append('"');
            return sb.ToString();
        }
    }

    /// <summary>
    /// [OOS-GUARD R4 ] What every engine and Python compute the same way for the trial ledger (the OOS-guard spec R4): folder and
    /// run id, the parameter hash, the procedure id, and N and V for the Deflated Sharpe (CoFu.ExpectedMaxSharpe / DeflatedSharpe).
    /// </summary>
    public static class OosTrialLedger
    {
        /// <summary>The ledger row format this class writes.</summary>
        public const int Format = 1;

        /// <summary>The ledger folder of a bot: the local app-data folder;bot&gt;. A bot name that is no plain
        /// file name (empty, path separators, invalid characters) is refused.</summary>
        public static string Folder(string bot)
        {
            if (string.IsNullOrWhiteSpace(bot) || bot.IndexOfAny(Path.GetInvalidFileNameChars()) >= 0 || bot == "." || bot == "..")
                throw new ArgumentException("[OOS-GUARD] the bot name \"" + bot + "\" is no plain folder name");
            string local = Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
            return Path.Combine(local, "Quantrosoft", "OosGuard", "trials", bot);
        }

        /// <summary>yyyyMMddTHHmmssZ of the UTC start + "_" + the process id; one file per run: &lt;runId&gt;.jsonl. Only a time of kind
        /// Utc is taken (a Local or Unspecified one would be relabelled - an internal review).</summary>
        public static string RunId(DateTime startUtc, int processId)
            => RequireUtc(startUtc, "the run's start").ToString("yyyyMMdd'T'HHmmss'Z'", CultureInfo.InvariantCulture) + "_" + processId.ToString(CultureInfo.InvariantCulture);

        /// <summary>ISO 8601 UTC with Z (seconds, plus fraction only when present); only a time of kind Utc.</summary>
        public static string Iso(DateTime utc)
        {
            DateTime t = RequireUtc(utc, "a ledger time");
            return t.Ticks % TimeSpan.TicksPerSecond == 0
                ? t.ToString("yyyy-MM-dd'T'HH:mm:ss'Z'", CultureInfo.InvariantCulture)
                : t.ToString("yyyy-MM-dd'T'HH:mm:ss.fffffff'Z'", CultureInfo.InvariantCulture);
        }

        private static DateTime RequireUtc(DateTime t, string what)
        {
            if (t.Kind != DateTimeKind.Utc)
                throw new ArgumentException("[OOS-GUARD] " + what + " " + t.ToString("o", CultureInfo.InvariantCulture) + " is of kind " + t.Kind
                    + ", not Utc - the ledger takes UTC instants only");
            return t;
        }

        /// <summary>SHA-256 of the bytes, lower-case hex.</summary>
        public static string Sha256Hex(byte[] bytes)
        {
            using (var sha = SHA256.Create())
                return string.Concat(sha.ComputeHash(bytes).Select(b => b.ToString("x2", CultureInfo.InvariantCulture)));
        }

        /// <summary>paramsHash: SHA-256 of the UTF-8 lines "&lt;name&gt;=&lt;value&gt;\n", sorted by name (ordinal), each value exactly as
        /// the engine hands it to the bot (the invariant string of the cbotset / template). Level "procedure": no parameters = the
        /// hash of the empty string. A name given twice is refused.</summary>
        public static string ParamsHash(IEnumerable<KeyValuePair<string, string>> parameters)
        {
            var list = (parameters ?? Enumerable.Empty<KeyValuePair<string, string>>()).ToList();
            var names = new HashSet<string>(StringComparer.Ordinal);
            foreach (var kv in list)
                if (!names.Add(kv.Key))
                    throw new ArgumentException("[OOS-GUARD] parameter \"" + kv.Key + "\" given twice");
            var sb = new StringBuilder();
            foreach (var kv in list.OrderBy(k => k.Key, StringComparer.Ordinal))
                sb.Append(kv.Key).Append('=').Append(kv.Value ?? "").Append('\n');
            return Sha256Hex(new UTF8Encoding(false).GetBytes(sb.ToString()));
        }

        /// <summary>procedure.id: SHA-256 of the UTF-8 bytes of the procedure text (same text = same procedure).</summary>
        public static string ProcedureId(string procedureText)
            => Sha256Hex(new UTF8Encoding(false).GetBytes(procedureText ?? ""));

        private static bool SameSymbols(string[] a, IEnumerable<string> b)
        {
            var x = new HashSet<string>(a ?? new string[0], StringComparer.Ordinal);
            return x.SetEquals(b ?? Enumerable.Empty<string>());
        }

        /// <summary>The latest row (writtenUtc, then runId) per key - one Sharpe per distinct trial.</summary>
        private static List<OosTrialRow> LatestPer(IEnumerable<OosTrialRow> rows, Func<OosTrialRow, string> key)
            => rows.GroupBy(key, StringComparer.Ordinal)
                   .Select(g => g.OrderBy(r => r.WrittenUtc).ThenBy(r => r.RunId, StringComparer.Ordinal).Last())
                   .ToList();

        /// <summary>
        /// N and V for a set chosen on a window (a fixed set, an optimize pick; the OOS-guard spec "Counting N and the Sharpe variance"):
        /// N = the distinct paramsHash among the bot's "set" rows with the same symbols (as a set) whose window overlaps [fromUtc,
        /// toUtc); V = CoFu.TrialSharpeVariance of their sharpeDaily, one value per distinct paramsHash (its latest row).
        /// </summary>
        public static (int N, double V) CountSets(IEnumerable<OosTrialRow> rows, IEnumerable<string> symbols, DateTime fromUtc, DateTime toUtc)
        {
            var symbolList = (symbols ?? Enumerable.Empty<string>()).ToList();
            var match = rows.Where(r => r.Level == "set" && SameSymbols(r.Symbols, symbolList)
                                        && r.WindowFromUtc < toUtc && fromUtc < r.WindowToUtc).ToList();
            var latest = LatestPer(match, r => r.ParamsHash);
            return (latest.Count, CoFu.TrialSharpeVariance(latest.Select(r => r.SharpeDaily ?? double.NaN).ToList()));
        }

        /// <summary>The file of one run: Folder(bot)\&lt;runId&gt;.jsonl.</summary>
        public static string FilePath(string bot, string runId)
        {
            if (string.IsNullOrWhiteSpace(runId) || runId.IndexOfAny(Path.GetInvalidFileNameChars()) >= 0)
                throw new ArgumentException("[OOS-GUARD] the run id \"" + runId + "\" is no plain file name");
            return Path.Combine(Folder(bot), runId + ".jsonl");
        }

        /// <summary>Appends one row to the run's own file (single writer per file, no locking) and flushes it to the disk, so a run
        /// that dies keeps the rows it wrote (the OOS-guard spec "File and row").</summary>
        public static void Append(OosTrialRow row)
        {
            string path = FilePath(row.Bot, row.RunId);
            Directory.CreateDirectory(Path.GetDirectoryName(path));
            byte[] line = new UTF8Encoding(false).GetBytes(row.ToJsonLine() + "\n");
            using (var fs = new FileStream(path, FileMode.Append, FileAccess.Write, FileShare.Read))
            {
                fs.Write(line, 0, line.Length);
                fs.Flush(true);
            }
        }

        /// <summary>Every row of a bot: the union of all *.jsonl files of its folder (none = empty). A line that is no JSON object of
        /// format 1 with every field of the right type stops the reader with the file, the line number and the field
        /// (a malformed row is the writer's error, never skipped). Files: the number of files read.
        public static List<OosTrialRow> ReadBot(string bot, out int files)
        {
            var rows = new List<OosTrialRow>();
            files = 0;
            string folder = Folder(bot);
            if (!Directory.Exists(folder))
                return rows;
            foreach (string file in Directory.GetFiles(folder, "*.jsonl").OrderBy(f => f, StringComparer.Ordinal))
            {
                files++;
                string text = File.ReadAllText(file, Encoding.UTF8);
                string[] lines = text.Split('\n');
                for (int i = 0; i < lines.Length; i++)
                {
                    string line = lines[i].TrimEnd('\r');
                    if (line.Trim().Length == 0)
                        continue;
                    string where = file + ":" + (i + 1);
                    if (i == lines.Length - 1)
                        throw new InvalidDataException("[OOS-GUARD] " + where + ": the last line has no line end - the run that wrote it died while"
                            + " writing; remove or complete that line");
                    OosTrialRow row = ParseRow(line, where);
                    if (!string.Equals(row.Bot, bot, StringComparison.Ordinal))
                        throw new InvalidDataException("[OOS-GUARD] " + where + ": bot \"" + row.Bot + "\" in the folder of bot \"" + bot + "\"");
                    rows.Add(row);
                }
            }
            return rows;
        }

        /// <summary>One JSON line -> a row, validated (format 1, every field present and typed).</summary>
        public static OosTrialRow ParseRow(string line, string where)
        {
            object parsed;
            try
            {
                parsed = new MiniJson(line).ParseDocument();
            }
            catch (FormatException ex)
            {
                throw new InvalidDataException("[OOS-GUARD] " + where + ": no JSON - " + ex.Message);
            }
            if (!(parsed is Dictionary<string, object> o))
                throw new InvalidDataException("[OOS-GUARD] " + where + ": not a JSON object");
            if (Integer(o, "format", where) != Format)
                throw new InvalidDataException("[OOS-GUARD] " + where + ": format is not " + Format);
            var row = new OosTrialRow
            {
                Level = Str(o, "level", where),
                Bot = Str(o, "bot", where),
                RunId = Str(o, "runId", where),
                ConfigSha256 = Str(o, "configSha256", where),
                Engine = Str(o, "engine", where),
                DataMode = Str(o, "dataMode", where),
                DataSource = Str(o, "dataSource", where),
                ParamsHash = Str(o, "paramsHash", where),
                Fitness = NumberOrNull(o, "fitness", where),
                SharpeDaily = NumberOrNull(o, "sharpeDaily", where),
                Periods = Integer(o, "periods", where),
                Trades = Integer(o, "trades", where),
                WrittenUtc = Utc(Str(o, "writtenUtc", where), "writtenUtc", where),
            };
            if (row.Level != "set" && row.Level != "procedure")
                throw new InvalidDataException("[OOS-GUARD] " + where + ": level \"" + row.Level + "\" is neither set nor procedure");
            var tuple = Obj(o, "tuple", where);
            foreach (var kv in tuple)
                row.Tuple[kv.Key] = kv.Value as string ?? throw new InvalidDataException("[OOS-GUARD] " + where + ": tuple." + kv.Key + " is no string");
            if (!o.TryGetValue("symbols", out object sym) || !(sym is List<object> symbols) || symbols.Count == 0 || symbols.Any(s => !(s is string)))
                throw new InvalidDataException("[OOS-GUARD] " + where + ": symbols is missing, empty or holds a non-string");
            row.Symbols = symbols.Cast<string>().ToArray();
            var procedure = Obj(o, "procedure", where);
            row.ProcedureId = Str(procedure, "id", where + " procedure");
            row.ProcedureText = Str(procedure, "text", where + " procedure");
            var window = Obj(o, "window", where);
            row.WindowIndex = Integer(window, "index", where + " window");
            row.WindowPart = Str(window, "part", where + " window");
            row.WindowFromUtc = Utc(Str(window, "fromUtc", where + " window"), "window.fromUtc", where);
            row.WindowToUtc = Utc(Str(window, "toUtc", where + " window"), "window.toUtc", where);
            // [OOS-GUARD] an internal review: the row must agree with itself (the OOS-guard spec "File and row")
            if (row.ProcedureId != ProcedureId(row.ProcedureText))
                throw new InvalidDataException("[OOS-GUARD] " + where + ": procedure.id " + row.ProcedureId + " is not the SHA-256 of procedure.text");
            if (row.WindowPart != "is" && row.WindowPart != "oos" && row.WindowPart != "stitched")
                throw new InvalidDataException("[OOS-GUARD] " + where + ": window.part \"" + row.WindowPart + "\" is not is, oos or stitched");
            bool stitched = row.WindowPart == "stitched";
            if (stitched != (row.WindowIndex == -1) || stitched != (row.Level == "procedure"))
                throw new InvalidDataException("[OOS-GUARD] " + where + ": level " + row.Level + ", window.part " + row.WindowPart + " and window.index "
                    + row.WindowIndex + " disagree (procedure = stitched = index -1)");
            if (row.Level == "procedure" && row.ParamsHash != EmptyParamsHash)
                throw new InvalidDataException("[OOS-GUARD] " + where + ": a procedure row's paramsHash must be the hash of no parameters");
            if (row.WindowToUtc <= row.WindowFromUtc)
                throw new InvalidDataException("[OOS-GUARD] " + where + ": window.toUtc is not after window.fromUtc");
            return row;
        }

        /// <summary>The paramsHash of no parameters (level "procedure"): SHA-256 of the empty string.</summary>
        public static readonly string EmptyParamsHash = Sha256Hex(new byte[0]);

        private static int Integer(Dictionary<string, object> o, string key, string where)
        {
            double d = Number(o, key, where);
            if (d != Math.Floor(d) || d < int.MinValue || d > int.MaxValue)
                throw new InvalidDataException("[OOS-GUARD] " + where + ": " + key + " " + d.ToString("R", CultureInfo.InvariantCulture) + " is no integer");
            return (int)d;
        }

        private static string Str(Dictionary<string, object> o, string key, string where)
        {
            if (!o.TryGetValue(key, out object v) || !(v is string s))
                throw new InvalidDataException("[OOS-GUARD] " + where + ": " + key + " is missing or no string");
            return s;
        }

        private static double Number(Dictionary<string, object> o, string key, string where)
        {
            if (!o.TryGetValue(key, out object v) || !(v is double d))
                throw new InvalidDataException("[OOS-GUARD] " + where + ": " + key + " is missing or no number");
            return d;
        }

        private static double? NumberOrNull(Dictionary<string, object> o, string key, string where)
        {
            if (!o.TryGetValue(key, out object v))
                throw new InvalidDataException("[OOS-GUARD] " + where + ": " + key + " is missing");
            if (v == null)
                return null;
            if (!(v is double d))
                throw new InvalidDataException("[OOS-GUARD] " + where + ": " + key + " is no number");
            return d;
        }

        private static Dictionary<string, object> Obj(Dictionary<string, object> o, string key, string where)
        {
            if (!o.TryGetValue(key, out object v) || !(v is Dictionary<string, object> d))
                throw new InvalidDataException("[OOS-GUARD] " + where + ": " + key + " is missing or no object");
            return d;
        }

        private static DateTime Utc(string s, string key, string where)
        {
            if (!s.EndsWith("Z", StringComparison.Ordinal)
                || !DateTime.TryParse(s, CultureInfo.InvariantCulture, DateTimeStyles.RoundtripKind, out DateTime t) || t.Kind != DateTimeKind.Utc)
                throw new InvalidDataException("[OOS-GUARD] " + where + ": " + key + " \"" + s + "\" is no UTC time with Z");
            return t;
        }

        /// <summary>A small strict JSON reader (RFC 8259) for the ledger lines: objects -&gt; Dictionary&lt;string, object&gt;, arrays -&gt;
        /// List&lt;object&gt;, numbers -&gt; double, true / false, null, strings. Trailing content is an error.</summary>
        private sealed class MiniJson
        {
            private readonly string _s;
            private int _i;

            public MiniJson(string s)
            {
                _s = s;
            }

            public object ParseDocument()
            {
                object v = Value();
                Ws();
                if (_i != _s.Length)
                    throw new FormatException("trailing content at " + _i);
                return v;
            }

            private void Ws()
            {
                while (_i < _s.Length && (_s[_i] == ' ' || _s[_i] == '\t' || _s[_i] == '\r' || _s[_i] == '\n'))
                    _i++;
            }

            private object Value()
            {
                Ws();
                if (_i >= _s.Length)
                    throw new FormatException("unexpected end");
                char c = _s[_i];
                if (c == '{')
                    return Object();
                if (c == '[')
                    return Array();
                if (c == '"')
                    return String();
                if (Lit("true"))
                    return true;
                if (Lit("false"))
                    return false;
                if (Lit("null"))
                    return null;
                return Num();
            }

            private bool Lit(string word)
            {
                if (string.CompareOrdinal(_s, _i, word, 0, word.Length) == 0)
                {
                    _i += word.Length;
                    return true;
                }
                return false;
            }

            private Dictionary<string, object> Object()
            {
                var d = new Dictionary<string, object>(StringComparer.Ordinal);
                _i++;
                Ws();
                if (_i < _s.Length && _s[_i] == '}')
                {
                    _i++;
                    return d;
                }
                while (true)
                {
                    Ws();
                    if (_i >= _s.Length || _s[_i] != '"')
                        throw new FormatException("key expected at " + _i);
                    string key = String();
                    Ws();
                    if (_i >= _s.Length || _s[_i] != ':')
                        throw new FormatException("':' expected at " + _i);
                    _i++;
                    if (d.ContainsKey(key))
                        throw new FormatException("key \"" + key + "\" twice");
                    d[key] = Value();
                    Ws();
                    if (_i < _s.Length && _s[_i] == ',')
                    {
                        _i++;
                        continue;
                    }
                    if (_i < _s.Length && _s[_i] == '}')
                    {
                        _i++;
                        return d;
                    }
                    throw new FormatException("',' or '}' expected at " + _i);
                }
            }

            private List<object> Array()
            {
                var l = new List<object>();
                _i++;
                Ws();
                if (_i < _s.Length && _s[_i] == ']')
                {
                    _i++;
                    return l;
                }
                while (true)
                {
                    l.Add(Value());
                    Ws();
                    if (_i < _s.Length && _s[_i] == ',')
                    {
                        _i++;
                        continue;
                    }
                    if (_i < _s.Length && _s[_i] == ']')
                    {
                        _i++;
                        return l;
                    }
                    throw new FormatException("',' or ']' expected at " + _i);
                }
            }

            private string String()
            {
                var sb = new StringBuilder();
                _i++;
                while (true)
                {
                    if (_i >= _s.Length)
                        throw new FormatException("unterminated string");
                    char c = _s[_i++];
                    if (c == '"')
                        return sb.ToString();
                    if (c != '\\')
                    {
                        if (c < 0x20)
                            throw new FormatException("control character in a string at " + (_i - 1));
                        sb.Append(c);
                        continue;
                    }
                    if (_i >= _s.Length)
                        throw new FormatException("unterminated escape");
                    char e = _s[_i++];
                    switch (e)
                    {
                        case '"': sb.Append('"'); break;
                        case '\\': sb.Append('\\'); break;
                        case '/': sb.Append('/'); break;
                        case 'b': sb.Append('\b'); break;
                        case 'f': sb.Append('\f'); break;
                        case 'n': sb.Append('\n'); break;
                        case 'r': sb.Append('\r'); break;
                        case 't': sb.Append('\t'); break;
                        case 'u':
                            // exactly four hex digits, nothing else (an internal review)
                            if (_i + 4 > _s.Length)
                                throw new FormatException("short \\u escape");
                            int code = 0;
                            for (int k = 0; k < 4; k++)
                            {
                                char h = _s[_i + k];
                                int v = h >= '0' && h <= '9' ? h - '0' : h >= 'a' && h <= 'f' ? h - 'a' + 10 : h >= 'A' && h <= 'F' ? h - 'A' + 10 : -1;
                                if (v < 0)
                                    throw new FormatException("bad \\u escape at " + (_i - 2));
                                code = code * 16 + v;
                            }
                            sb.Append((char)code);
                            _i += 4;
                            break;
                        default:
                            throw new FormatException("bad escape \\" + e);
                    }
                }
            }

            // RFC 8259 number: -? (0 | [1-9][0-9]*) (. [0-9]+)? ([eE] [+-]? [0-9]+)? (an internal review: no "+120", no "0120")
            private double Num()
            {
                int start = _i;
                if (_i < _s.Length && _s[_i] == '-')
                    _i++;
                if (_i < _s.Length && _s[_i] == '0')
                    _i++;
                else if (_i < _s.Length && _s[_i] >= '1' && _s[_i] <= '9')
                    Digits();
                else
                    throw new FormatException("value expected at " + start);
                if (_i < _s.Length && _s[_i] == '.')
                {
                    _i++;
                    if (Digits() == 0)
                        throw new FormatException("digit expected after '.' at " + _i);
                }
                if (_i < _s.Length && (_s[_i] == 'e' || _s[_i] == 'E'))
                {
                    _i++;
                    if (_i < _s.Length && (_s[_i] == '+' || _s[_i] == '-'))
                        _i++;
                    if (Digits() == 0)
                        throw new FormatException("digit expected in the exponent at " + _i);
                }
                if (!double.TryParse(_s.Substring(start, _i - start), NumberStyles.Float, CultureInfo.InvariantCulture, out double d)
                    || double.IsInfinity(d))
                    throw new FormatException("number out of range at " + start);
                return d;
            }

            private int Digits()
            {
                int n = 0;
                while (_i < _s.Length && _s[_i] >= '0' && _s[_i] <= '9')
                {
                    _i++;
                    n++;
                }
                return n;
            }
        }

        /// <summary>
        /// N and V for a WFO's stitched out-of-sample path: N = the distinct procedure.id among the bot's "procedure" rows with the
        /// same symbols (as a set), whatever their period or tuple; V = CoFu.TrialSharpeVariance of their sharpeDaily, one value per
        /// distinct procedure (its latest row). The reported procedure counts itself (its row is written before the count).
        /// </summary>
        public static (int N, double V) CountProcedures(IEnumerable<OosTrialRow> rows, IEnumerable<string> symbols)
        {
            var symbolList = (symbols ?? Enumerable.Empty<string>()).ToList();
            var match = rows.Where(r => r.Level == "procedure" && SameSymbols(r.Symbols, symbolList)).ToList();
            var latest = LatestPer(match, r => r.ProcedureId);
            return (latest.Count, CoFu.TrialSharpeVariance(latest.Select(r => r.SharpeDaily ?? double.NaN).ToList()));
        }
    }
}
