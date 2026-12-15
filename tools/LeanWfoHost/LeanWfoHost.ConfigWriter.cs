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
using System.Text;
using System.Text.Json;
using System.Text.Json.Nodes;
using WfoCore;

namespace QuantroLean.Lean.WfoHost
{
    /// <summary>
    /// Each window's chosen set as a file (WfoCore's IWfoConfigWriter): a QuantroLeanLauncher configuration that runs the
    /// algorithm with that set, `QuantroLeanLauncher --config &lt;file&gt;` (the last window's file, the one without a test,
    /// is the set to trade). It is the launcher's own config.json with the algorithm identity, the run's Lean parameters
    /// (the base configuration's, overlaid with the fixed options on the command line and the window's optimized values)
    /// and with `algorithm-location` and `data-folder` made absolute. It carries no wfo-start / wfo-end, so the set runs
    /// on the algorithm's own dates. WfoCore writes the provenance sidecar next to it.
    /// </summary>
    public sealed partial class LeanWfoHost : IWfoConfigWriter
    {
        public string WriteConfig(IReadOnlyDictionary<string, string> values, string path)
        {
            string launcher = BacktestCommand.Launcher(_options);
            string launcherDir = Path.GetDirectoryName(launcher)!;
            JsonObject config = BacktestCommand.BaseConfig(launcherDir);

            if (_algoTypeName.Length > 0) config["algorithm-type-name"] = _algoTypeName;
            if (_algoLanguage.Length > 0) config["algorithm-language"] = _algoLanguage;
            if (_algoLocation.Length > 0) config["algorithm-location"] = _algoLocation;

            // parameters: the base configuration's, overlaid with the fixed command-line options (not this host's own)
            // and the window's optimized values; start/end are host-reserved, so the live set carries no backtest window
            var parameters = new JsonObject();
            if (config["parameters"] is JsonObject basePars)
                foreach (KeyValuePair<string, JsonNode?> kv in basePars)
                    parameters[kv.Key] = NodeString(kv.Value);
            foreach (KeyValuePair<string, string> kv in _options.Where(kv => !BacktestCommand.Reserved.Contains(kv.Key)))
                parameters[kv.Key] = kv.Value;
            foreach (KeyValuePair<string, string> kv in values)
                parameters[kv.Key] = kv.Value;
            config["parameters"] = parameters;
            config["close-automatically"] = true;

            foreach (string key in new[] { "algorithm-location", "data-folder" })
            {
                if (config[key]?.GetValue<string>() is not string value || value.Length == 0)
                    continue;
                string full = Path.GetFullPath(Path.Combine(launcherDir, value));
                config[key] = key == "data-folder" ? full.TrimEnd(Path.DirectorySeparatorChar) + Path.DirectorySeparatorChar : full;
            }

            string file = path + ".json";
            File.WriteAllText(file + ".tmp", config.ToJsonString(new JsonSerializerOptions { WriteIndented = true }), new UTF8Encoding(false));
            File.Move(file + ".tmp", file, overwrite: true);
            return file;
        }
    }
}
#endif
