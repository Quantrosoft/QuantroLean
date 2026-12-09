/*
MIT License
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

#if WFOCORE
using System;
using System.Collections.Generic;
using System.IO;
using System.Text;
using System.Text.Json;
using WfoCore;

namespace QuantroLean.Pine.LeanHost
{
    /// <summary>
    /// Each window's chosen set as a file (WfoCore's IWfoConfigWriter): a configuration of the Pine launcher that runs the
    /// script on the whole bars file with that set, `QuantroLeanLauncher.Pine --config &lt;file&gt;` (the last window's file,
    /// the one without a test, is the set to trade). It is the launcher's own config.json with the run's parameters - script,
    /// bars, feeds, libraries and the options passed on, as absolute paths, every optimized input as `input-&lt;N&gt;`, the
    /// other inputs keep the script's defaults - and with `algorithm-location` and `data-folder` made absolute, so it runs
    /// from any folder (Lean writes its results to the current folder). WfoCore writes the provenance sidecar next to it.
    /// </summary>
    public sealed partial class PineWfoHost : IWfoConfigWriter
    {
        public string WriteConfig(IReadOnlyDictionary<string, string> values, string path)
        {
            var parameters = BacktestCommand.HostParameters(_options);
            foreach (var kv in values)
                parameters[kv.Key] = kv.Value;
            string launcherDir = Path.GetDirectoryName(BacktestCommand.Launcher(_options))!;
            var config = BacktestCommand.LauncherConfig(launcherDir, parameters);
            foreach (var key in new[] { "algorithm-location", "data-folder" })
            {
                string value = config[key]?.GetValue<string>()
                    ?? throw new InvalidOperationException($"the launcher's config.json in {launcherDir} has no '{key}'");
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
