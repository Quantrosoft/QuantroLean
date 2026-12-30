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
using System.IO;
using System.Linq;
using System.Reflection;
using System.Text.RegularExpressions;
using QuantroLean.Pine.Binding;

namespace QuantroLean.Pine.Builtins
{
    /// <summary>A parameter of a built-in signature.</summary>
    public sealed class CatalogParameter
    {
        public required string Name { get; init; }
        public required QualifiedType Type { get; set; }
        public bool Optional { get; set; }
        /// <summary>Takes every remaining positional argument (`math.max(number0, ...number1)`).</summary>
        public bool Variadic { get; init; }

        public override string ToString() => (Variadic ? "..." : "") + Name + (Optional ? "?" : "") + ": " + Type;
    }

    /// <summary>One overload of a built-in function.</summary>
    public sealed class CatalogFunction
    {
        public required string Name { get; init; }
        public IReadOnlyList<string> TypeParameters { get; init; } = Array.Empty<string>();
        /// <summary>The type parameters that stand for a user-defined type only (`&lt;T: object&gt;`).</summary>
        public IReadOnlyList<string> ObjectParameters { get; init; } = Array.Empty<string>();
        public required IReadOnlyList<CatalogParameter> Parameters { get; init; }
        public required QualifiedType Return { get; init; }
        /// <summary>The only script version the overload exists in (`fn@5`), or null for every supported version.</summary>
        public int? Version { get; init; }

        public override string ToString() =>
            Name + (TypeParameters.Count > 0 ? "<" + string.Join(", ", TypeParameters) + ">" : "") +
            "(" + string.Join(", ", Parameters) + ") -> " + Return;
    }

    /// <summary>
    /// The Pine built-ins the binder checks against: functions with their overloads, variables and constants with
    /// their types, the functions that may be called as methods, and the named built-in types. Read from two embedded
    /// text files: <c>builtins.generated.txt</c> (made by tools/PineBuiltinCatalog/make_catalog.py from the MIT-licensed
    /// machine-readable Pine v6 reference) and <c>builtins.manual.txt</c> (written by hand: generic signatures, missing
    /// overloads, corrections). A manual <c>fn</c> entry replaces every generated overload of the same name.
    /// <para>Grammar, one entry per line, <c>#</c> starts a comment line:</para>
    /// <code>
    /// fn[@V] NAME[&lt;T, U&gt;](PARAM, ...) -> QTYPE    an overload; @V = only in script version V; `T: object` = T is
    ///                                                  a user-defined type
    ///   PARAM  = [...]name[?]: QTYPE                    ... = variadic, ? = optional
    /// var NAME: QTYPE                                  a built-in variable (no qualifier = series)
    /// const NAME: TYPE                                 a built-in constant (qualifier const)
    /// method NAME                                      the function NAME may be called as a method of its first argument
    /// type NAME                                        a named built-in type
    /// optional FUNCTION.PARAM                          PARAM of every overload of FUNCTION is optional, and all after it
    /// param@V[+] FUNCTION.PARAM[@N]: QTYPE             in version V (V+ = V and later) every overload of FUNCTION has the
    ///                                                  optional PARAM too, at the end; with @N also an overload with it at
    ///                                                  the 1-based position N
    /// retype[@V[+]] FUNCTION.PARAM: QTYPE              PARAM of every overload of FUNCTION has this type (@V: in version
    ///                                                  V only, @V+: in V and later)
    /// dynamic FUNCTION.PARAM: QTYPE                    with dynamic requests (v6 by default, v5 with
    ///                                                  `dynamic_requests = true`) PARAM of every overload has this type
    /// subtype NAME BASE                                a value of type NAME is accepted where BASE is expected
    /// QTYPE  = [const|input|simple|series] TYPE         no qualifier on a result = the strongest of the arguments
    /// TYPE   = ALT[|ALT]...                             a union (parameters; as a result: numeric promotion)
    /// ALT    = int|float|bool|string|color|void|na|any | array&lt;TYPE&gt; | matrix&lt;TYPE&gt; | map&lt;TYPE, TYPE&gt;
    ///        | [QTYPE, ...] (a tuple) | a type parameter | a named type (line, chart.point, plot_style, ...)
    /// </code>
    /// </summary>
    public sealed class BuiltinCatalog
    {
        private readonly Dictionary<string, List<CatalogFunction>> _functions = new Dictionary<string, List<CatalogFunction>>(StringComparer.Ordinal);
        private readonly Dictionary<string, QualifiedType> _variables = new Dictionary<string, QualifiedType>(StringComparer.Ordinal);
        private readonly HashSet<string> _methods = new HashSet<string>(StringComparer.Ordinal);
        private readonly HashSet<string> _types = new HashSet<string>(StringComparer.Ordinal);
        private readonly HashSet<string> _namespaces = new HashSet<string>(StringComparer.Ordinal);
        private readonly Dictionary<string, string> _subtypes = new Dictionary<string, string>(StringComparer.Ordinal);

        private static readonly Lazy<BuiltinCatalog> s_default = new Lazy<BuiltinCatalog>(LoadEmbedded);

        /// <summary>The catalog built into this assembly.</summary>
        public static BuiltinCatalog Default => s_default.Value;

        public int FunctionCount => _functions.Count;
        public int OverloadCount => _functions.Values.Sum(l => l.Count);
        public int VariableCount => _variables.Count;

        private readonly List<VersionParameter> _versionParameters = new List<VersionParameter>();
        private readonly List<RetypeDirective> _conditionalRetypes = new List<RetypeDirective>();
        private readonly Dictionary<(string, int, bool), IReadOnlyList<CatalogFunction>> _byVersion = new Dictionary<(string, int, bool), IReadOnlyList<CatalogFunction>>();

        /// <summary>The overloads of a function for one script version (empty when there is none), with the parameters
        /// and parameter types of that version, and with `dynamicRequests` those of dynamic request.*() calls.</summary>
        public IReadOnlyList<CatalogFunction> Functions(string name, int version, bool dynamicRequests = false)
        {
            lock (_byVersion)
            {
                if (_byVersion.TryGetValue((name, version, dynamicRequests), out var cached))
                    return cached;
                IReadOnlyList<CatalogFunction> result = Array.Empty<CatalogFunction>();
                if (_functions.TryGetValue(name, out var list))
                {
                    var extra = _versionParameters.Where(p => p.Function == name && (p.Version == version || p.AndLater && version > p.Version)).ToList();
                    var retypes = _conditionalRetypes.Where(r => r.Function == name && r.AppliesTo(version, dynamicRequests))
                        .GroupBy(r => r.Parameter).ToDictionary(g => g.Key, g => g.Last().Type, StringComparer.Ordinal);
                    result = list.Where(f => f.Version is null || f.Version == version)
                        .SelectMany(f => extra.Count == 0 ? new[] { f } : WithVersionParameters(f, extra))
                        .Select(f => retypes.Count == 0 ? f : WithParameterTypes(f, retypes))
                        .ToList();
                }
                _byVersion[(name, version, dynamicRequests)] = result;
                return result;
            }
        }

        /// <summary>The overload with other parameter types (new parameter objects; the overload itself stays as it
        /// is for the versions and request modes the retype does not apply to).</summary>
        private static CatalogFunction WithParameterTypes(CatalogFunction f, Dictionary<string, QualifiedType> retypes) => new CatalogFunction
        {
            Name = f.Name,
            TypeParameters = f.TypeParameters,
            ObjectParameters = f.ObjectParameters,
            Parameters = f.Parameters
                .Select(p => retypes.TryGetValue(p.Name, out var type)
                    ? new CatalogParameter { Name = p.Name, Optional = p.Optional, Variadic = p.Variadic, Type = type }
                    : p)
                .ToList(),
            Return = f.Return,
            Version = f.Version,
        };

        /// <summary>The overload with the version-only parameters: appended at the end (named use), and, when one of
        /// them has a position, a second overload with it there. Published v5 scripts call both
        /// `strategy.close_all(sellAlert, "Sell")` (the old positional `when`) and `strategy.close_all("Exit All")`
        /// (the later signature without it); a bool and a string never match the same overload.</summary>
        private static IEnumerable<CatalogFunction> WithVersionParameters(CatalogFunction f, List<VersionParameter> extra)
        {
            CatalogFunction With(IReadOnlyList<CatalogParameter> parameters) => new CatalogFunction
            {
                Name = f.Name,
                TypeParameters = f.TypeParameters,
                ObjectParameters = f.ObjectParameters,
                Parameters = parameters,
                Return = f.Return,
                Version = f.Version,
            };

            var appended = f.Parameters.ToList();
            appended.AddRange(extra.Select(p => p.Parameter));
            yield return With(appended);
            if (extra.Any(p => p.Position is not null))
            {
                var positioned = f.Parameters.ToList();
                foreach (var p in extra)
                    positioned.Insert(p.Position is int position ? Math.Min(position - 1, positioned.Count) : positioned.Count, p.Parameter);
                yield return With(positioned);
            }
        }

        public bool HasFunction(string name) => _functions.ContainsKey(name);

        public bool TryGetVariable(string name, out QualifiedType type) => _variables.TryGetValue(name, out type);

        /// <summary>True when `name` is the dotted prefix of a built-in (`ta`, `strategy.closedtrades`).</summary>
        public bool IsNamespace(string name) => _namespaces.Contains(name);

        public bool IsMethod(string functionName) => _methods.Contains(functionName);

        public bool IsType(string name) => _types.Contains(name);

        /// <summary>True when a value of the named type `sub` is accepted where `baseName` is expected.</summary>
        public bool IsSubtype(string sub, string baseName)
        {
            for (string? t = sub; t != null; t = _subtypes.GetValueOrDefault(t))
                if (t == baseName)
                    return true;
            return false;
        }

        private static BuiltinCatalog LoadEmbedded()
        {
            var assembly = typeof(BuiltinCatalog).Assembly;
            return Parse(ReadResource(assembly, "builtins.generated.txt"), ReadResource(assembly, "builtins.manual.txt"));
        }

        private static string ReadResource(Assembly assembly, string fileName)
        {
            string? name = assembly.GetManifestResourceNames().FirstOrDefault(n => n.EndsWith("." + fileName, StringComparison.Ordinal));
            if (name is null)
                throw new InvalidOperationException($"embedded resource {fileName} is missing from {assembly.GetName().Name}");
            using var stream = assembly.GetManifestResourceStream(name)!;
            using var reader = new StreamReader(stream);
            return reader.ReadToEnd();
        }

        /// <summary>Builds a catalog from the generated and the manual text; a malformed line throws with its number.</summary>
        public static BuiltinCatalog Parse(string generated, string manual)
        {
            var catalog = new BuiltinCatalog();
            var manualEntries = ReadEntries(manual, "builtins.manual.txt");
            var replaced = new HashSet<string>(manualEntries.OfType<CatalogFunction>().Select(f => f.Name), StringComparer.Ordinal);
            foreach (var entry in ReadEntries(generated, "builtins.generated.txt"))
            {
                if (entry is CatalogFunction f && replaced.Contains(f.Name))
                    continue;
                catalog.Add(entry);
            }
            foreach (var entry in manualEntries)
                catalog.Add(entry);
            foreach (var entry in manualEntries.OfType<RetypeDirective>().Where(r => !r.IsConditional))
                catalog.ApplyRetype(entry);
            foreach (var entry in manualEntries.OfType<OptionalDirective>())
                catalog.ApplyOptional(entry);
            foreach (var entry in manualEntries.OfType<VersionParameter>())
            {
                if (!catalog._functions.ContainsKey(entry.Function))
                    throw new FormatException($"builtins.manual.txt: param@{entry.Version} names unknown function {entry.Function}");
                catalog._versionParameters.Add(entry);
            }
            foreach (var entry in manualEntries.OfType<RetypeDirective>().Where(r => r.IsConditional))
            {
                if (!catalog._functions.TryGetValue(entry.Function, out var overloads))
                    throw new FormatException($"builtins.manual.txt line {entry.LineNumber}: {entry.Keyword} names unknown function {entry.Function}");
                if (!overloads.Any(f => f.Parameters.Any(p => p.Name == entry.Parameter))
                    && !catalog._versionParameters.Any(v => v.Function == entry.Function && v.Parameter.Name == entry.Parameter))
                    throw new FormatException($"builtins.manual.txt line {entry.LineNumber}: {entry.Function} has no parameter {entry.Parameter}");
                catalog._conditionalRetypes.Add(entry);
            }
            foreach (var name in catalog._functions.Keys.Concat(catalog._variables.Keys).ToList())
                for (int dot = name.IndexOf('.'); dot > 0; dot = name.IndexOf('.', dot + 1))
                    catalog._namespaces.Add(name.Substring(0, dot));
            return catalog;
        }

        private sealed record VariableEntry(string Name, QualifiedType Type);
        private sealed record MethodEntry(string Name);
        private sealed record TypeEntry(string Name);
        private sealed record OptionalDirective(string Function, string Parameter, int LineNumber);
        private sealed record SubtypeEntry(string Name, string Base);
        private sealed record VersionParameter(string Function, int Version, bool AndLater, int? Position, CatalogParameter Parameter);
        /// <summary>`retype` (every version), `retype@V[+]` (a version) or `dynamic` (dynamic requests).</summary>
        private sealed record RetypeDirective(string Function, string Parameter, QualifiedType Type, int LineNumber,
            int? Version = null, bool AndLater = false, bool Dynamic = false)
        {
            public bool IsConditional => Version is not null || Dynamic;
            public string Keyword => Dynamic ? "dynamic" : "retype";
            public bool AppliesTo(int version, bool dynamicRequests) =>
                (Version is null || Version == version || AndLater && version > Version) && (!Dynamic || dynamicRequests);
        }

        private static readonly Regex s_versionParameter = new Regex(@"^param@(\d+)(\+?)\s+([A-Za-z_][\w.]*)\.([A-Za-z_]\w*)(?:@(\d+))?\s*:\s*(.+)$", RegexOptions.Compiled);
        private static readonly Regex s_retype = new Regex(@"^retype(?:@(\d+)(\+?))?\s+([A-Za-z_][\w.]*)\.([A-Za-z_]\w*)\s*:\s*(.+)$", RegexOptions.Compiled);
        private static readonly Regex s_dynamic = new Regex(@"^dynamic\s+([A-Za-z_][\w.]*)\.([A-Za-z_]\w*)\s*:\s*(.+)$", RegexOptions.Compiled);

        private void Add(object entry)
        {
            switch (entry)
            {
                case CatalogFunction f:
                    if (!_functions.TryGetValue(f.Name, out var list))
                        _functions[f.Name] = list = new List<CatalogFunction>();
                    list.Add(f);
                    break;
                case VariableEntry v:
                    _variables[v.Name] = v.Type;
                    break;
                case MethodEntry m:
                    _methods.Add(m.Name);
                    break;
                case TypeEntry t:
                    _types.Add(t.Name);
                    break;
                case SubtypeEntry s:
                    _subtypes[s.Name] = s.Base;
                    break;
            }
        }

        private void ApplyRetype(RetypeDirective d)
        {
            if (!_functions.TryGetValue(d.Function, out var list))
                throw new FormatException($"builtins.manual.txt line {d.LineNumber}: retype names unknown function {d.Function}");
            var targets = list.SelectMany(f => f.Parameters).Where(p => p.Name == d.Parameter).ToList();
            if (targets.Count == 0)
                throw new FormatException($"builtins.manual.txt line {d.LineNumber}: {d.Function} has no parameter {d.Parameter}");
            foreach (var p in targets)
                p.Type = d.Type;
        }

        private void ApplyOptional(OptionalDirective d)
        {
            if (!_functions.TryGetValue(d.Function, out var list))
                throw new FormatException($"builtins.manual.txt line {d.LineNumber}: optional names unknown function {d.Function}");
            bool found = false;
            foreach (var f in list)
            {
                int index = f.Parameters.ToList().FindIndex(p => p.Name == d.Parameter);
                if (index < 0)
                    continue;
                found = true;
                for (int i = index; i < f.Parameters.Count; i++)
                    f.Parameters[i].Optional = true;
            }
            if (!found)
                throw new FormatException($"builtins.manual.txt line {d.LineNumber}: {d.Function} has no parameter {d.Parameter}");
        }

        private static readonly Regex s_fn = new Regex(@"^fn(?:@(\d+))?\s+([A-Za-z_][\w.]*)\s*(?:<([^>]*)>)?\s*\((.*)\)\s*->\s*(.+)$", RegexOptions.Compiled);
        private static readonly Regex s_param = new Regex(@"^(\.\.\.)?([A-Za-z_]\w*)(\?)?\s*:\s*(.+)$", RegexOptions.Compiled);
        private static readonly Regex s_named = new Regex(@"^(var|const)\s+([A-Za-z_][\w.]*)\s*:\s*(.+)$", RegexOptions.Compiled);

        private static List<object> ReadEntries(string text, string source)
        {
            var entries = new List<object>();
            string[] lines = text.Replace("\r", "").Split('\n');
            for (int i = 0; i < lines.Length; i++)
            {
                string line = lines[i].Trim();
                if (line.Length == 0 || line[0] == '#')
                    continue;
                try
                {
                    entries.Add(ReadEntry(line, i + 1));
                }
                catch (FormatException e)
                {
                    throw new FormatException($"{source} line {i + 1}: {e.Message}: {line}");
                }
            }
            return entries;
        }

        private static object ReadEntry(string line, int lineNumber)
        {
            if (line.StartsWith("fn", StringComparison.Ordinal))
            {
                var m = s_fn.Match(line);
                if (!m.Success)
                    throw new FormatException("malformed fn entry");
                var constraints = m.Groups[3].Success
                    ? m.Groups[3].Value.Split(',').Select(s => s.Split(':', 2)).Select(s => (Name: s[0].Trim(), Kind: s.Length > 1 ? s[1].Trim() : ""))
                        .Where(t => t.Name.Length > 0).ToList()
                    : new List<(string Name, string Kind)>();
                if (constraints.Any(t => t.Kind is not ("" or "object")))
                    throw new FormatException("a type parameter is `T` or `T: object`");
                var typeParameters = constraints.Select(t => t.Name).ToArray();
                var parameters = new List<CatalogParameter>();
                foreach (string p in SplitTop(m.Groups[4].Value, ','))
                {
                    if (p.Length == 0)
                        continue;
                    var pm = s_param.Match(p);
                    if (!pm.Success)
                        throw new FormatException($"malformed parameter '{p}'");
                    parameters.Add(new CatalogParameter
                    {
                        Name = pm.Groups[2].Value,
                        Variadic = pm.Groups[1].Success,
                        Optional = pm.Groups[3].Success,
                        Type = ParseQualifiedType(pm.Groups[4].Value, typeParameters),
                    });
                }
                return new CatalogFunction
                {
                    Name = m.Groups[2].Value,
                    TypeParameters = typeParameters,
                    ObjectParameters = constraints.Where(t => t.Kind == "object").Select(t => t.Name).ToArray(),
                    Parameters = parameters,
                    Return = ParseQualifiedType(m.Groups[5].Value, typeParameters, isResult: true),
                    Version = m.Groups[1].Success ? int.Parse(m.Groups[1].Value) : null,
                };
            }
            var versionParameter = s_versionParameter.Match(line);
            if (versionParameter.Success)
                return new VersionParameter(
                    versionParameter.Groups[3].Value,
                    int.Parse(versionParameter.Groups[1].Value),
                    versionParameter.Groups[2].Value == "+",
                    versionParameter.Groups[5].Success ? int.Parse(versionParameter.Groups[5].Value) : null,
                    new CatalogParameter
                    {
                        Name = versionParameter.Groups[4].Value,
                        Optional = true,
                        Type = ParseQualifiedType(versionParameter.Groups[6].Value, Array.Empty<string>()),
                    });
            var retype = s_retype.Match(line);
            if (retype.Success)
                return new RetypeDirective(retype.Groups[3].Value, retype.Groups[4].Value,
                    ParseQualifiedType(retype.Groups[5].Value, Array.Empty<string>()), lineNumber,
                    retype.Groups[1].Success ? int.Parse(retype.Groups[1].Value) : null, retype.Groups[2].Value == "+");
            var dynamicParameter = s_dynamic.Match(line);
            if (dynamicParameter.Success)
                return new RetypeDirective(dynamicParameter.Groups[1].Value, dynamicParameter.Groups[2].Value,
                    ParseQualifiedType(dynamicParameter.Groups[3].Value, Array.Empty<string>()), lineNumber, Dynamic: true);
            var named = s_named.Match(line);
            if (named.Success)
            {
                var type = ParseQualifiedType(named.Groups[3].Value, Array.Empty<string>());
                var qualifier = named.Groups[1].Value == "const" ? Qualifier.Const : type.Qualifier ?? Qualifier.Series;
                return new VariableEntry(named.Groups[2].Value, new QualifiedType(qualifier, type.Type));
            }
            string[] words = line.Split(' ', StringSplitOptions.RemoveEmptyEntries);
            if (words.Length == 2 && words[0] == "method")
                return new MethodEntry(words[1]);
            if (words.Length == 2 && words[0] == "type")
                return new TypeEntry(words[1]);
            if (words.Length == 3 && words[0] == "subtype")
                return new SubtypeEntry(words[1], words[2]);
            if (words.Length == 2 && words[0] == "optional")
            {
                int dot = words[1].LastIndexOf('.');
                if (dot <= 0)
                    throw new FormatException("optional needs FUNCTION.PARAM");
                return new OptionalDirective(words[1].Substring(0, dot), words[1].Substring(dot + 1), lineNumber);
            }
            throw new FormatException("unknown entry");
        }

        /// <summary>Splits at `separator` outside &lt;&gt;, [] and ().</summary>
        internal static List<string> SplitTop(string text, char separator)
        {
            var parts = new List<string>();
            int depth = 0;
            int start = 0;
            for (int i = 0; i < text.Length; i++)
            {
                char c = text[i];
                if (c == '<' || c == '[' || c == '(')
                    depth++;
                else if (c == '>' || c == ']' || c == ')')
                    depth--;
                else if (c == separator && depth == 0)
                {
                    parts.Add(text.Substring(start, i - start).Trim());
                    start = i + 1;
                }
            }
            parts.Add(text.Substring(start).Trim());
            return parts;
        }

        private static readonly string[] s_qualifiers = { "const", "input", "simple", "series" };

        /// <summary>`[qualifier] type`; a result without qualifier gets null ("follows its arguments"), a parameter
        /// without qualifier accepts every qualifier (series).</summary>
        internal static QualifiedType ParseQualifiedType(string text, IReadOnlyList<string> typeParameters, bool isResult = false)
        {
            string t = text.Trim();
            Qualifier? qualifier = null;
            int space = t.IndexOf(' ');
            if (space > 0 && !t.StartsWith("[", StringComparison.Ordinal))
            {
                string first = t.Substring(0, space);
                int index = Array.IndexOf(s_qualifiers, first);
                if (index >= 0)
                {
                    qualifier = (Qualifier)index;
                    t = t.Substring(space + 1).Trim();
                }
            }
            var type = ParseType(t, typeParameters);
            if (qualifier is null && !isResult)
                qualifier = Qualifier.Series;
            return new QualifiedType(qualifier, type);
        }

        internal static PineType ParseType(string text, IReadOnlyList<string> typeParameters)
        {
            string t = text.Trim();
            var alternatives = SplitTop(t, '|');
            if (alternatives.Count > 1)
                return PineType.UnionOf(alternatives.Select(a => ParseType(a, typeParameters)).ToList());
            if (t.StartsWith("[", StringComparison.Ordinal) && t.EndsWith("]", StringComparison.Ordinal))
                return PineType.TupleOf(SplitTop(t.Substring(1, t.Length - 2), ',').Select(e => ParseQualifiedType(e, typeParameters)).ToList());
            int lt = t.IndexOf('<');
            if (lt > 0 && t.EndsWith(">", StringComparison.Ordinal))
            {
                string head = t.Substring(0, lt);
                var args = SplitTop(t.Substring(lt + 1, t.Length - lt - 2), ',').Select(a => ParseType(a, typeParameters)).ToList();
                return head switch
                {
                    "array" when args.Count == 1 => PineType.ArrayOf(args[0]),
                    "matrix" when args.Count == 1 => PineType.MatrixOf(args[0]),
                    "map" when args.Count == 2 => PineType.MapOf(args[0], args[1]),
                    _ => throw new FormatException($"unknown generic type '{t}'"),
                };
            }
            if (!Regex.IsMatch(t, @"^[A-Za-z_][\w.]*$"))
                throw new FormatException($"malformed type '{t}'");
            if (typeParameters.Contains(t))
                return PineType.TypeParameter(t);
            return PineType.Primitive(t) ?? PineType.Named(t);
        }
    }
}
