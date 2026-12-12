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

using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text;
using QuantroLean.Pine.Builtins;
using QuantroLean.Pine.Syntax;

namespace QuantroLean.Pine.Binding
{
    /// <summary>The source of a library found for an `import user/library/version`.</summary>
    public sealed class PineLibrarySource
    {
        public required string Text { get; init; }
        public required string FileName { get; init; }
        /// <summary>True when the source is known to be exactly the imported version; false for a source whose
        /// version is unknown (a collected copy), which a caller has to allow explicitly.</summary>
        public bool ExactVersion { get; init; }
    }

    /// <summary>Finds the source of an imported library.</summary>
    public interface IPineLibraryResolver
    {
        /// <summary>The source of user/library at the version, or null when there is none.</summary>
        PineLibrarySource? Resolve(string user, string library, int version);
    }

    /// <summary>
    /// Libraries in folders: <c>&lt;root&gt;/&lt;user&gt;/&lt;library&gt;/&lt;version&gt;.pine</c> or
    /// <c>&lt;root&gt;/&lt;user&gt;/&lt;library&gt;/v&lt;version&gt;.pine</c> (the layout of the pynecore-strategies
    /// corpus' <c>assets/lib</c>) is exactly that version. With <see cref="AllowUnversioned"/> a source of unknown version, <c>&lt;root&gt;/&lt;user&gt;/&lt;library&gt;.pine</c>
    /// (what <c>tools/PineCorpus</c> collects: the library as it was published when it was collected), stands in for any
    /// version, marked as not exact. User and library names compare case-insensitively, as TradingView's do.
    /// </summary>
    public sealed class PineLibraryFolder : IPineLibraryResolver
    {
        private readonly IReadOnlyList<string> _roots;

        public PineLibraryFolder(IEnumerable<string> roots, bool allowUnversioned = false)
        {
            _roots = roots.ToList();
            AllowUnversioned = allowUnversioned;
        }

        public bool AllowUnversioned { get; }

        public PineLibrarySource? Resolve(string user, string library, int version)
        {
            string number = version.ToString(System.Globalization.CultureInfo.InvariantCulture);
            foreach (var root in _roots)
            {
                foreach (var name in new[] { number + ".pine", "v" + number + ".pine" })
                {
                    string exact = Path.Combine(root, user, library, name);
                    if (File.Exists(exact))
                        return new PineLibrarySource { Text = File.ReadAllText(exact, Encoding.UTF8), FileName = exact, ExactVersion = true };
                }
            }
            if (!AllowUnversioned)
                return null;
            foreach (var root in _roots)
            {
                string any = Path.Combine(root, user, library + ".pine");
                if (File.Exists(any))
                    return new PineLibrarySource { Text = File.ReadAllText(any, Encoding.UTF8), FileName = any, ExactVersion = false };
            }
            return null;
        }
    }

    /// <summary>
    /// Links the libraries a script imports into one syntax tree: each library's exported components (functions,
    /// methods, types, enums, constants) and the top-level declarations they use are copied in under a prefix made of
    /// its user, name and version, so declarations of different libraries and of the script never collide, and every
    /// `alias.name` of the importing code becomes the prefixed name. The rest of a library (the code that shows how to
    /// use it: plots, drawings, orders, its other globals) is left out, as on TradingView: "Scripts that import the
    /// library can access only the exported components. All other code, such as the code that demonstrates how to use
    /// the library's functions, is available only to the library itself" (TradingView, Pine Script v6 User Manual,
    /// Concepts / Libraries, read 09.12.2026). The imports of a script are linked before its other statements, so an
    /// alias is known wherever it is used. A library imported twice (by the script and by another library) is copied once, so values of its
    /// types pass between them. Exported methods keep their names: they are called on values (`p.area()`), and
    /// `alias.method(p)` becomes `method(p)`. The copies remember their library's file (<see cref="SyntaxNode.SourceFile"/>),
    /// so a finding in library code points into the library, and the library's version is recorded for that file
    /// (<see cref="ScriptNode.LibraryVersions"/>): the binder and the code generator apply the rules of each library's
    /// own version to its code, as TradingView compiles a library on its own.
    /// <para>
    /// Refused: a library outside v5 and v6 (library() exists from v5), import cycles, and a library that is not
    /// found. A library source of unknown version is used
    /// only when the resolver allows it, and is reported as a warning: the run then rests on a version that is not
    /// verified to be the imported one.
    /// </para>
    /// </summary>
    public static class ImportLinker
    {
        /// <summary>The script with its imports linked in; the script itself when it imports nothing.</summary>
        public static ScriptNode Link(ScriptNode script, IPineLibraryResolver? resolver, List<PineDiagnostic> diagnostics,
            BuiltinCatalog? catalog = null)
        {
            if (!script.Statements.Any(s => s is ImportStatement))
                return script;
            var linker = new Linker(script, resolver, diagnostics, catalog ?? BuiltinCatalog.Default);
            var result = new ScriptNode { FileName = script.FileName, Version = script.Version, UpgradedFrom = script.UpgradedFrom, Line = script.Line, Column = script.Column };
            linker.LinkScript(script, null, null, result.Statements);
            foreach (var (file, version) in linker.Versions)
                result.LibraryVersions[file] = version;
            foreach (var (linked, builtin) in linker.BuiltinNames)
                result.LibraryBuiltinNames[linked] = builtin;
            return result;
        }

        /// <summary>The names a linked library declares at its top level and exports, with its prefix.</summary>
        private sealed class Library
        {
            public required string Key { get; init; }
            public required string Prefix { get; init; }
            public HashSet<string> Functions { get; } = new HashSet<string>(StringComparer.Ordinal);
            public HashSet<string> Methods { get; } = new HashSet<string>(StringComparer.Ordinal);
            public HashSet<string> Types { get; } = new HashSet<string>(StringComparer.Ordinal);
            public HashSet<string> Values { get; } = new HashSet<string>(StringComparer.Ordinal);
            public HashSet<string> Exported { get; } = new HashSet<string>(StringComparer.Ordinal);
        }

        private sealed class Linker
        {
            private const int MaxDepth = 16;
            private readonly ScriptNode _main;
            private readonly IPineLibraryResolver? _resolver;
            private readonly List<PineDiagnostic> _diagnostics;
            private readonly Dictionary<string, Library?> _linked = new Dictionary<string, Library?>(StringComparer.OrdinalIgnoreCase);
            // the libraries being linked, with whether their source is exactly the imported version
            private readonly Dictionary<string, bool> _inProgress = new Dictionary<string, bool>(StringComparer.OrdinalIgnoreCase);
            // the methods each imported library exports, read before it is linked (null: no source, or it does not parse)
            private readonly Dictionary<string, HashSet<string>?> _exportedMethods = new Dictionary<string, HashSet<string>?>(StringComparer.OrdinalIgnoreCase);
            private readonly BuiltinCatalog _catalog;

            /// <summary>The version of every linked library, by its file.</summary>
            public Dictionary<string, int> Versions { get; } = new Dictionary<string, int>(StringComparer.Ordinal);

            /// <summary>The built-in named like a linked library's own function, by that function's linked name.</summary>
            public Dictionary<string, string> BuiltinNames { get; } = new Dictionary<string, string>(StringComparer.Ordinal);

            public Linker(ScriptNode main, IPineLibraryResolver? resolver, List<PineDiagnostic> diagnostics, BuiltinCatalog catalog)
            {
                _main = main;
                _resolver = resolver;
                _diagnostics = diagnostics;
                _catalog = catalog;
            }

            private void Report(SyntaxNode node, DiagnosticSeverity severity, string message) =>
                _diagnostics.Add(new PineDiagnostic
                {
                    File = node.SourceFile ?? _main.FileName, Line = node.Line, Column = node.Column, Severity = severity, Message = message,
                });

            /// <summary>Copies the statements of a script (the main one, or a library under its prefix) into output.
            /// All imports are linked where the first one stands, each bringing in its library on its first import; of
            /// a library only what its importers can reach is copied (<see cref="Reachable"/>), and only the imports
            /// that part uses are linked: by their alias, or by calling a method they export (TradingView compiled the
            /// published library Trendoscope/Zigzag/10, which imports `Trendoscope/arrays/2` without an alias and
            /// only calls its method `flush()`). A statement above the first import that already uses an import's alias moves
            /// the linking up to it: TradingView compiled published scripts that do this (functions calling
            /// `ROI.MsgDoLongMKT()` above `import HPotter/RouterOrdersIron/1 as ROI`), so an alias is known in the
            /// whole script.</summary>
            public void LinkScript(ScriptNode script, Library? own, string? file, List<Statement> output)
            {
                var aliases = new Dictionary<string, Library>(StringComparer.Ordinal);
                var rewriter = new LinkRewriter(aliases, own, file, _catalog);
                HashSet<string>? used = null, usedMembers = null;
                var keep = own is null ? null : Reachable(script, out used, out usedMembers);
                var imports = script.Statements.OfType<ImportStatement>().ToList();
                Statement? linkAt = imports.FirstOrDefault();
                if (linkAt is not null)
                {
                    var aliasNames = new HashSet<string>(imports.Select(i => i.Alias ?? i.Library), StringComparer.Ordinal);
                    var collector = new NameCollector();
                    foreach (var statement in script.Statements.TakeWhile(s => s is not ImportStatement))
                    {
                        if (keep is not null && !keep.Contains(statement))
                            continue;
                        collector.Names.Clear();
                        collector.Qualifiers.Clear();
                        collector.Statement(statement);
                        if (collector.Names.Overlaps(aliasNames) || collector.Qualifiers.Overlaps(aliasNames))
                        {
                            linkAt = statement;
                            break;
                        }
                    }
                }
                foreach (var statement in script.Statements)
                {
                    if (ReferenceEquals(statement, linkAt))
                    {
                        foreach (var i in imports)
                        {
                            string alias = i.Alias ?? i.Library;
                            if (used is not null && !used.Contains(alias)
                                && !(usedMembers!.Count > 0 && ExportedMethods(i)?.Overlaps(usedMembers) == true))
                                continue;
                            var library = Import(i, file, output);
                            if (library is null)
                            {
                                output.Add(rewriter.Statement(i));
                                continue;
                            }
                            aliases[alias] = library;
                        }
                    }
                    if (statement is ImportStatement)
                        continue;
                    if (keep is not null && !keep.Contains(statement))
                        continue;
                    output.Add(rewriter.Statement(statement));
                }
            }

            /// <summary>
            /// The top-level statements of a library its importers can reach: the exported declarations and, through
            /// their bodies, parameter defaults, field defaults and initializers, every top-level function, method,
            /// type, enum and variable they use, transitively. A method is reached by any `.name` of its name (it is
            /// called on values); a `.name` reaches nothing else (`strategy.exit()` does not reach a global `exit`). The `library()` declaration, the demonstration code and the globals only it uses
            /// stay out. <paramref name="used"/> gets every name the reachable part refers to and the first name of each
            /// dotted path it calls (also a local one, see <see cref="NameCollector.Qualifiers"/>), and
            /// <paramref name="usedMembers"/> every `.name` in it (a method of an import, maybe), so only the imports it
            /// needs are linked.
            /// </summary>
            private static HashSet<Statement> Reachable(ScriptNode library, out HashSet<string> used, out HashSet<string> usedMembers)
            {
                var declarations = new Dictionary<string, List<Statement>>(StringComparer.Ordinal);
                var work = new Stack<Statement>();
                void Declares(string name, Statement s, bool exported)
                {
                    if (!declarations.TryGetValue(name, out var list))
                        declarations[name] = list = new List<Statement>();
                    list.Add(s);
                    if (exported)
                        work.Push(s);
                }
                foreach (var statement in library.Statements)
                {
                    switch (statement)
                    {
                        case FunctionDefinition f: Declares(f.Name, f, f.IsExport); break;
                        case TypeDefinition t: Declares(t.Name, t, t.IsExport); break;
                        case EnumDefinition e: Declares(e.Name, e, e.IsExport); break;
                        case VariableDeclaration v:
                            foreach (var name in v.Names.Where(n => n != Discard))
                                Declares(name, v, v.IsExport);
                            break;
                    }
                }
                var keep = new HashSet<Statement>(ReferenceEqualityComparer.Instance);
                used = new HashSet<string>(StringComparer.Ordinal);
                usedMembers = new HashSet<string>(StringComparer.Ordinal);
                var collector = new NameCollector();
                while (work.Count > 0)
                {
                    var statement = work.Pop();
                    if (!keep.Add(statement))
                        continue;
                    collector.Names.Clear();
                    collector.Members.Clear();
                    collector.Qualifiers.Clear();
                    collector.Statement(statement);
                    used.UnionWith(collector.Qualifiers);
                    foreach (var name in collector.Names)
                    {
                        used.Add(name);
                        if (declarations.TryGetValue(name, out var list))
                            foreach (var s in list)
                                if (!keep.Contains(s))
                                    work.Push(s);
                    }
                    usedMembers.UnionWith(collector.Members);
                    foreach (var name in collector.Members)
                        if (declarations.TryGetValue(name, out var list))
                            foreach (var s in list)
                                if (s is FunctionDefinition { IsMethod: true } && !keep.Contains(s))
                                    work.Push(s);
                }
                return keep;
            }

            /// <summary>The methods the imported library exports, read from its source without linking it; null when
            /// there is no source or it does not parse (linking it reports that where it is needed).</summary>
            private HashSet<string>? ExportedMethods(ImportStatement i)
            {
                string key = $"{i.User}/{i.Library}/{i.Version}";
                if (_exportedMethods.TryGetValue(key, out var known))
                    return known;
                HashSet<string>? methods = null;
                var source = _resolver?.Resolve(i.User, i.Library, i.Version);
                if (source is not null)
                {
                    try
                    {
                        methods = new HashSet<string>(Parser.Parse(source.Text, source.FileName).Statements.OfType<FunctionDefinition>()
                            .Where(f => f.IsMethod && f.IsExport).Select(f => f.Name), StringComparer.Ordinal);
                    }
                    catch (PineSyntaxException)
                    {
                    }
                }
                _exportedMethods[key] = methods;
                return methods;
            }

            private static bool IsLibraryDeclaration(Statement s) =>
                s is ExpressionStatement { Expression: CallExpression { Callee: NameExpression { Name: "library" } } };

            private Library? Import(ImportStatement i, string? file, List<Statement> output)
            {
                string key = $"{i.User}/{i.Library}/{i.Version}";
                if (_linked.TryGetValue(key, out var done))
                    return done;
                var at = new ImportStatement { User = i.User, Library = i.Library, Version = i.Version, Line = i.Line, Column = i.Column, SourceFile = file };
                if (_inProgress.ContainsKey(key) || _inProgress.Count >= MaxDepth)
                {
                    // Published versions cannot import each other in a circle (a library imports versions published
                    // before it); a circle through sources of unknown version is a mix of versions, not the script's.
                    bool exact = _inProgress.Values.All(e => e);
                    Report(at, exact ? DiagnosticSeverity.Error : DiagnosticSeverity.Unsupported,
                        exact ? $"the library {key} imports itself (an import cycle)"
                              : $"the library {key} imports itself through library sources of unknown version (a mix of versions)");
                    return null;
                }
                var source = _resolver?.Resolve(i.User, i.Library, i.Version);
                if (source is null)
                {
                    Report(at, DiagnosticSeverity.Unsupported, $"the library {key} was not found (no source of it was given)");
                    _linked[key] = null;
                    return null;
                }
                ScriptNode syntax;
                try
                {
                    syntax = Parser.Parse(source.Text, source.FileName);
                }
                catch (PineSyntaxException e)
                {
                    _diagnostics.Add(new PineDiagnostic { File = source.FileName, Line = e.Line, Column = e.Column, Severity = DiagnosticSeverity.Error, Message = e.Detail });
                    _linked[key] = null;
                    return null;
                }
                if (!syntax.Statements.Any(IsLibraryDeclaration))
                {
                    Report(at, DiagnosticSeverity.Error, $"the source of {key} ({source.FileName}) is not a library");
                    _linked[key] = null;
                    return null;
                }
                if (syntax.Version is not (5 or 6))
                {
                    Report(at, DiagnosticSeverity.Unsupported,
                        $"the library {key} is Pine v{syntax.Version ?? 1} (libraries exist from v5; v5 and v6 are supported)");
                    _linked[key] = null;
                    return null;
                }
                Versions[source.FileName] = syntax.Version.Value;
                if (!source.ExactVersion)
                    Report(at, DiagnosticSeverity.Warning, $"the library {key} is taken from {source.FileName}, whose version is not known to be {i.Version}");

                var library = new Library { Key = key, Prefix = $"lib_{Clean(i.User)}_{Clean(i.Library)}_{i.Version}__" };
                foreach (var statement in syntax.Statements)
                {
                    switch (statement)
                    {
                        case FunctionDefinition { IsMethod: true } m:
                            library.Methods.Add(m.Name);
                            if (m.IsExport)
                                library.Exported.Add(m.Name);
                            break;
                        case FunctionDefinition f:
                            library.Functions.Add(f.Name);
                            if (f.IsExport)
                                library.Exported.Add(f.Name);
                            if (_catalog.HasFunction(f.Name))
                                BuiltinNames[library.Prefix + f.Name] = f.Name;
                            break;
                        case TypeDefinition t:
                            library.Types.Add(t.Name);
                            if (t.IsExport)
                                library.Exported.Add(t.Name);
                            break;
                        case EnumDefinition e:
                            library.Types.Add(e.Name);
                            if (e.IsExport)
                                library.Exported.Add(e.Name);
                            break;
                        case VariableDeclaration v:
                            foreach (var name in v.Names.Where(n => n != Discard))
                            {
                                library.Values.Add(name);
                                if (v.IsExport)
                                    library.Exported.Add(name);
                            }
                            break;
                    }
                }
                // A name the library declares as a method and as a function (`method subtract(Vector2 a, Vector2 b)`
                // and `subtract(float a, Vector2 b)`) is one overload set, called either way: it keeps its name too.
                library.Functions.RemoveWhere(library.Methods.Contains);
                _inProgress.Add(key, source.ExactVersion);
                LinkScript(syntax, library, source.FileName, output);
                _inProgress.Remove(key);
                _linked[key] = library;
                return library;
            }

            /// <summary>The discard of a tuple declaration (`[_, b] = f()`), declared any number of times.</summary>
            internal const string Discard = "_";

            private static string Clean(string name)
            {
                var sb = new StringBuilder(name.Length);
                foreach (char ch in name)
                    sb.Append(char.IsAsciiLetterOrDigit(ch) ? ch : '_');
                return sb.ToString();
            }
        }

        /// <summary>Collects the global names a statement refers to (values, callees, type names and the alias of
        /// `alias.Type`, and every `.member` name, which may be a method); the copy it makes is thrown away.</summary>
        private sealed class NameCollector : SyntaxRewriter
        {
            public HashSet<string> Names { get; } = new HashSet<string>(StringComparer.Ordinal);

            /// <summary>The names after a dot (`x.name`, `x.name()`): they reach a method of that name only.</summary>
            public HashSet<string> Members { get; } = new HashSet<string>(StringComparer.Ordinal);

            protected override string TypeName(string name)
            {
                int dot = name.IndexOf('.');
                Names.Add(dot > 0 ? name.Substring(0, dot) : name);
                return name;
            }

            protected override Expression Name(NameExpression n)
            {
                if (!IsLocal(n.Name))
                    Names.Add(n.Name);
                return base.Name(n);
            }

            /// <summary>The first name of every called dotted path (`a.f()`, `a.T.new()`), also a local one: the linker
            /// calls an imported library's function through its alias where a local variable has the alias's name.</summary>
            public HashSet<string> Qualifiers { get; } = new HashSet<string>(StringComparer.Ordinal);

            protected override Expression Callee(Expression callee)
            {
                // a called name is a function, also where a local variable has its name (Pine has no function
                // values): a published library declares `__(int _len, string _str)` and calls `__(t.ws, __.sws)`
                // beside a local `var __ = brackets.new(' ')`
                if (callee is NameExpression n)
                    Names.Add(n.Name);
                var root = callee;
                while (root is MemberAccessExpression m)
                    root = m.Target;
                if (root is NameExpression q && !ReferenceEquals(q, callee))
                    Qualifiers.Add(q.Name);
                return base.Callee(callee);
            }

            protected override Expression Member(MemberAccessExpression m)
            {
                Members.Add(m.Member);
                return base.Member(m);
            }
        }

        /// <summary>Copies one script's statements: the names of its own library (under the prefix) and the
        /// `alias.name` of the libraries it imports.</summary>
        private sealed class LinkRewriter : SyntaxRewriter
        {
            private readonly Dictionary<string, Library> _aliases;
            private readonly Library? _own;
            private readonly BuiltinCatalog _catalog;

            public LinkRewriter(Dictionary<string, Library> aliases, Library? own, string? file, BuiltinCatalog catalog)
            {
                _aliases = aliases;
                _own = own;
                _catalog = catalog;
                SourceFile = file;
            }

            protected override string DeclaredName(string name, bool topLevel) =>
                topLevel && _own is not null && name != Linker.Discard && (_own.Functions.Contains(name) || _own.Types.Contains(name) || _own.Values.Contains(name))
                    ? _own.Prefix + name
                    : name;

            protected override string TypeName(string name)
            {
                int dot = name.IndexOf('.');
                if (dot > 0 && _aliases.TryGetValue(name.Substring(0, dot), out var library))
                {
                    string member = name.Substring(dot + 1);
                    if (library.Types.Contains(member) && library.Exported.Contains(member))
                        return library.Prefix + member;
                    return name; // the binder reports the unknown type
                }
                return _own is not null && _own.Types.Contains(name) ? _own.Prefix + name : name;
            }

            protected override Expression Name(NameExpression n)
            {
                if (_own is not null && !IsLocal(n.Name) && (_own.Values.Contains(n.Name) || _own.Types.Contains(n.Name)))
                    return At(new NameExpression { Name = _own.Prefix + n.Name }, n);
                return base.Name(n);
            }

            // As in the binder, a type's constructor wins over a variable of the same name, also over a local one:
            // published libraries declare `__tableStyle(_printer printer, tableStyle tableStyle=na)` and call
            // `tableStyle.new()` in it, and a method with the parameter `float val` calls `val.new(floatValue = val)`.
            protected override Expression Call(CallExpression c)
            {
                if (c.Callee is MemberAccessExpression { Target: NameExpression type } m && _own is not null && IsLocal(type.Name)
                    && _own.Types.Contains(type.Name) && (m.Member == "new" || m.Member == "copy" && c.Arguments.Count == 1))
                    return Constructor(c, m, At(new NameExpression { Name = _own.Prefix + type.Name }, type));
                // So does an imported type's: a published script imports `reees/Pattern/1 as p`, and its method with
                // the parameter `xabcd_harmonic p` writes `p.point.new()`.
                if (c.Callee is MemberAccessExpression { Target: MemberAccessExpression { Target: NameExpression { Name: var alias } } qualified } m2
                    && _aliases.TryGetValue(alias, out var library) && library.Types.Contains(qualified.Member) && library.Exported.Contains(qualified.Member)
                    && (m2.Member == "new" || m2.Member == "copy" && c.Arguments.Count == 1))
                    return Constructor(c, m2, At(new NameExpression { Name = library.Prefix + qualified.Member }, qualified));
                return base.Call(c);
            }

            private Expression Constructor(CallExpression c, MemberAccessExpression m, NameExpression type)
            {
                var callee = At(new MemberAccessExpression { Target = type, Member = m.Member }, m);
                var call = At(new CallExpression { Callee = callee, TypeArguments = c.TypeArguments.Select(Type).ToList() }, c);
                foreach (var a in c.Arguments)
                    call.Arguments.Add(At(new Argument { Name = a.Name, Value = Expression(a.Value) }, a));
                return call;
            }

            protected override Expression Callee(Expression callee)
            {
                if (callee is NameExpression n && _own is not null && _own.Functions.Contains(n.Name))
                    return At(new NameExpression { Name = _own.Prefix + n.Name }, n);
                if (callee is MemberAccessExpression m && m.Target is NameExpression { Name: var alias }
                    && _aliases.TryGetValue(alias, out var library) && library.Exported.Contains(m.Member))
                {
                    // `alias.method(object, ...)` calls an exported method by its bare name, like `object.method(...)`
                    if (library.Methods.Contains(m.Member))
                    {
                        if (!IsLocal(alias))
                            return At(new NameExpression { Name = m.Member }, m);
                    }
                    // An exported function is called through its alias also where a local variable has the alias's
                    // name: a published library imports `RicardoSantos/MathOperator/1 as op` and its function with
                    // the parameter `string op` calls `op.add(left, right)` after `switch op`.
                    else if (library.Functions.Contains(m.Member))
                        return At(new NameExpression { Name = library.Prefix + m.Member }, m);
                }
                return base.Callee(callee);
            }

            protected override Expression Member(MemberAccessExpression m)
            {
                if (m.Target is NameExpression { Name: var alias } && !IsLocal(alias) && _aliases.TryGetValue(alias, out var library))
                {
                    string member = m.Member;
                    // a name the library does not export stays as written: the alias may also be a built-in namespace
                    // (`import TradingView/ta/7` has the alias `ta`), else the binder reports the unknown name
                    if (!library.Exported.Contains(member))
                        return base.Member(m);
                    // Not called, the name is the library's type or value, also where an exported method has the same
                    // name: a published library exports `type log` and `method log(log this, ...)`, and its users
                    // write `logger.log.new()`.
                    bool method = library.Methods.Contains(member) && !library.Types.Contains(member) && !library.Values.Contains(member);
                    return At(new NameExpression { Name = method ? member : library.Prefix + member }, m);
                }
                // As in the binder, a built-in wins over a variable named like its namespace: a library with a top-level
                // `str = input.timeframe(...)` or `line line = na` still calls `str.tostring()` and reads `line.style_solid`.
                if (m.Target is NameExpression { Name: var root } target && !IsLocal(root) && _own is not null && _own.Values.Contains(root)
                    && (_catalog.TryGetVariable(root + "." + m.Member, out _) || _catalog.HasFunction(root + "." + m.Member)))
                    return At(new MemberAccessExpression { Target = At(new NameExpression { Name = root }, target), Member = m.Member }, m);
                return base.Member(m);
            }
        }
    }
}
