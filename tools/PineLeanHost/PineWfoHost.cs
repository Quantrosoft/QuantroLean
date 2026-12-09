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
using System.Globalization;
using System.IO;
using System.Linq;
using System.Text;
using QuantroLean.Pine.Binding;
using QuantroLean.Pine.CodeGen;
using WfoCore;

namespace QuantroLean.Pine.LeanHost
{
    /// <summary>
    /// The Pine side of Quantrosoft's walk-forward engine (WfoCore). The strategy is named by --script and --bars (the
    /// identity every child gets), its parameters are the script's inputs as input-&lt;N&gt; (N = 1 for the first input in
    /// source order) and their base values are the defaults the compiler folds from the script. Every pass is a
    /// `PineLeanHost backtest` child, whose report carries the equity drawdown itself (no print log).
    /// </summary>
    public sealed partial class PineWfoHost : IWfoHost
    {
        private readonly Dictionary<string, string> _options;
        private readonly DateTime _startUtc = DateTime.UtcNow;
        private string _script = "", _bars = "";

        public PineWfoHost(string[] args)
        {
            // the options this host reads itself besides the identity (libraries for the inputs manifest); WfoCore
            // passes them on to every child as common options as well
            _options = new Dictionary<string, string>(StringComparer.Ordinal);
            foreach (var arg in args.Skip(1).Where(a => a.StartsWith("--", StringComparison.Ordinal)))
            {
                int eq = arg.IndexOf('=');
                _options[eq < 0 ? arg.Substring(2) : arg.Substring(2, eq - 2)] = eq < 0 ? "true" : arg.Substring(eq + 1).Trim();
            }
        }

        public string ExePath => Environment.ProcessPath ?? throw new InvalidOperationException("the path of this process is not known");

        public string ToolName => "PineLeanHost";

        public string Usage => Program.Usage;

        public IReadOnlyCollection<string> IdentityKeys { get; } = new[] { "script", "bars" };

        public string? ChildPrintLogEnvVar => null;

        public int PositionalCount => 0;

        public WfoHostContext Resolve(IReadOnlyList<string> positionals, IReadOnlyDictionary<string, string?> identityValues)
        {
            string Path_(string key)
            {
                if (!identityValues.TryGetValue(key, out var value) || string.IsNullOrWhiteSpace(value))
                    throw new WfoUsageException($"--{key}=<file> is required");
                string path = Path.GetFullPath(value);
                if (!File.Exists(path))
                    throw new WfoUsageException($"--{key}: {path} does not exist");
                return path;
            }
            string script = Path_("script"), bars = Path_("bars");
            (_script, _bars) = (script, bars);

            // the inputs manifest: one base value per input, the default the compiler folds from the script
            var roots = _options.TryGetValue("libraries", out var l)
                ? l.Split(';', StringSplitOptions.RemoveEmptyEntries | StringSplitOptions.TrimEntries).Select(Path.GetFullPath).ToList()
                : new List<string>();
            bool anyVersion = _options.TryGetValue("any-library-version", out var a) && bool.TryParse(a, out bool any) && any;
            var compiled = PineScriptCompiler.Compile(File.ReadAllText(script, Encoding.UTF8), script,
                libraries: roots.Count > 0 ? new PineLibraryFolder(roots, anyVersion) : null);
            if (!compiled.Success || compiled.Bound is null)
                throw new WfoUsageException($"{script} does not compile: "
                    + string.Join(" | ", compiled.Diagnostics.Where(d => d.Severity != DiagnosticSeverity.Warning).Take(5)));
            var baseValues = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
            foreach (var input in compiled.Bound.Inputs)
            {
                string name = $"input-{input.Index + 1}";
                baseValues[name] = input.Default switch
                {
                    null => input.DefaultText,
                    bool b => b ? "true" : "false",
                    IFormattable f => f.ToString(null, CultureInfo.InvariantCulture),
                    var other => other.ToString() ?? input.DefaultText,
                };
                Console.WriteLine($"[PINELEANHOST] {name} '{input.Key}' ({input.Function}) base {baseValues[name]}"
                    + (input.MinValue is double min ? $", min {min.ToString(CultureInfo.InvariantCulture)}" : "")
                    + (input.MaxValue is double max ? $", max {max.ToString(CultureInfo.InvariantCulture)}" : "")
                    + (input.Step is double step ? $", step {step.ToString(CultureInfo.InvariantCulture)}" : ""));
            }
            compiled.Unload();

            return new WfoHostContext(
                identityArgs: new[] { "--script=" + script, "--bars=" + bars },
                baseParameters: baseValues,
                extraCommonFlags: Array.Empty<string>(),
                algoField: Path.GetFileNameWithoutExtension(script),
                baseConfigField: script);
        }
    }
}
#endif
