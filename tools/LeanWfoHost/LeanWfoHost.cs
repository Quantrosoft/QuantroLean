/*
MIT License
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

#if WFOCORE
using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text.Json.Nodes;
using WfoCore;

namespace QuantroLean.Lean.WfoHost
{
    /// <summary>
    /// The Lean side of Quantrosoft's walk-forward engine (WfoCore). A C# or Python Lean algorithm is named by
    /// --algorithm-type-name, --algorithm-language and --algorithm-location (the identity every child gets); its
    /// parameters are the launcher config's own `parameters` (their values are the base configuration) plus the window
    /// as wfo-start / wfo-end. Every pass is a `LeanWfoHost backtest` child, whose report carries the equity drawdown
    /// itself (no print log).
    /// </summary>
    public sealed partial class LeanWfoHost : IWfoHost
    {
        private readonly Dictionary<string, string> _options;
        private readonly DateTime _startUtc = DateTime.UtcNow;
        private string _algoTypeName = "", _algoLanguage = "CSharp", _algoLocation = "";

        public LeanWfoHost(string[] args)
        {
            // every --option (besides the first token, the "wfo" verb); WfoCore passes the non-identity ones to every
            // child as common options, this host reads them for the launcher and the base configuration
            _options = new Dictionary<string, string>(StringComparer.Ordinal);
            foreach (string arg in args.Skip(1).Where(a => a.StartsWith("--", StringComparison.Ordinal) && a.Length >= 3))
            {
                int eq = arg.IndexOf('=');
                _options[eq < 0 ? arg.Substring(2) : arg.Substring(2, eq - 2)] = eq < 0 ? "true" : arg.Substring(eq + 1).Trim();
            }
        }

        /// <summary>A launcher-config parameter value as text, whether the JSON holds a string, a number or a bool
        /// (JsonNode.GetValue&lt;string&gt;() throws on a number, so a numeric default like "fast-period": 10 is read here).</summary>
        internal static string NodeString(JsonNode? n)
        {
            if (n is null)
                return "";
            if (n is System.Text.Json.Nodes.JsonValue v && v.TryGetValue<string>(out string? s))
                return s;
            return n.ToJsonString();
        }

        public string ExePath => Environment.ProcessPath ?? throw new InvalidOperationException("the path of this process is not known");

        public string ToolName => "LeanWfoHost";

        public string Usage => Program.Usage;

        public IReadOnlyCollection<string> IdentityKeys { get; } = new[] { "algorithm-type-name", "algorithm-language", "algorithm-location" };

        public string? ChildPrintLogEnvVar => null;

        public int PositionalCount => 0;

        public WfoHostContext Resolve(IReadOnlyList<string> positionals, IReadOnlyDictionary<string, string?> identityValues)
        {
            // the launcher's config.json is the base: its parameters' values are the base configuration, and its own
            // algorithm identity fills in any of the three the caller did not pass
            string launcher = BacktestCommand.Launcher(_options);
            string launcherDir = Path.GetDirectoryName(launcher)!;
            JsonObject config = BacktestCommand.BaseConfig(launcherDir);

            string Identity(string key, string fallback)
            {
                if (identityValues.TryGetValue(key, out string? v) && !string.IsNullOrWhiteSpace(v))
                    return v.Trim();
                return config[key]?.GetValue<string>() ?? fallback;
            }
            _algoTypeName = Identity("algorithm-type-name", "");
            _algoLanguage = Identity("algorithm-language", "CSharp");
            _algoLocation = Identity("algorithm-location", "");
            if (_algoTypeName.Length == 0)
                throw new WfoUsageException("--algorithm-type-name=<Class> is required (neither given nor in the launcher's config.json)");

            // the identity args placed after every child's "backtest": only the values that were actually given, so a
            // child keeps a launcher-config default the caller did not override
            var identityArgs = new List<string>();
            foreach (string key in IdentityKeys)
                if (identityValues.TryGetValue(key, out string? v) && !string.IsNullOrWhiteSpace(v))
                    identityArgs.Add("--" + key + "=" + v.Trim());

            // the base parameter values: the launcher config's own parameters (an optimized parameter's base value is its
            // launcher-config default; a parameter the config does not list has no base value, so give it one there)
            var baseValues = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
            if (config["parameters"] is JsonObject pars)
                foreach (KeyValuePair<string, JsonNode?> kv in pars)
                    baseValues[kv.Key] = NodeString(kv.Value);

            Console.WriteLine($"[LEANWFOHOST] walk-forward of {_algoTypeName} ({_algoLanguage}, {_algoLocation}); "
                + $"base parameters: {(baseValues.Count == 0 ? "(none in the launcher config)" : string.Join(", ", baseValues.Select(kv => kv.Key + "=" + kv.Value)))}");

            // the base configuration's provenance (WfoCore's out-of-sample rule) is read from the algorithm file itself,
            // so hand WfoCore the absolute path: a relative --algorithm-location is resolved against the launcher folder
            // (a C# .dll sits next to the launcher, a Python .py is given relative to it), as every child resolves it too
            string baseConfig = Path.IsPathRooted(_algoLocation)
                ? _algoLocation
                : Path.GetFullPath(Path.Combine(launcherDir, _algoLocation));

            return new WfoHostContext(
                identityArgs: identityArgs,
                baseParameters: baseValues,
                extraCommonFlags: Array.Empty<string>(),
                algoField: _algoTypeName,
                baseConfigField: baseConfig);
        }
    }
}
#endif
