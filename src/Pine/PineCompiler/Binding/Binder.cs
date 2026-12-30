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
using System.Linq;
using QuantroLean.Pine.Builtins;
using QuantroLean.Pine.Syntax;

namespace QuantroLean.Pine.Binding
{
    /// <summary>
    /// Binds a parsed Pine v5/v6 script: resolves every name (variables, parameters, loop counters, built-ins, user
    /// functions and methods, user types and enums), gives every expression its type and qualifier, and checks every
    /// call against the built-in catalog or the user function it reaches. Statements are bound top-down as TradingView
    /// reads them: a name is visible after its declaration, a function body sees the globals declared before the
    /// function. User functions are bound once per combination of argument types (see <see cref="FunctionInstance"/>).
    /// <para>
    /// A reassignment (`:=` or a compound assignment) gives a variable the strongest qualifier of the value assigned
    /// and of the conditions the assignment depends on (the enclosing `if`, `switch` and loop heads), from that point
    /// on: the reads before it keep the old qualifier, as a variable without `var` starts every bar from its
    /// declaration (published: `methodvalue = input.float(29)`, then `if method == 'ATR'` /
    /// `methodvalue := ta.atr(math.round(methodvalue))`, where ta.atr takes a simple length). A `var` / `varip`
    /// variable keeps its value into the next bar, so its qualifier rises from the declaration on; a reassignment
    /// inside a loop reaches the next iteration, so the qualifier rises from the start of the loop body, but not
    /// before the loop (published: `ticker = ticker.new(...)` passed to request.security, later
    /// `for i ...` / `ticker := array.get(tickers, i)`). Since such a reassignment can come after reads, the script is
    /// bound again until no such qualifier rises (at most <see cref="MaxPasses"/> times). Constant values under
    /// constant conditions keep a `var` simple (published: `var int hma1 = 10`, `if t_type == "Scalping"` /
    /// `hma1 := 10`, then `ta.hma(close, hma1)`). Diagnostics do not stop the binder: an erroneous expression gets the
    /// type `any`, which is accepted everywhere, so one mistake is reported once.
    /// </para>
    /// </summary>
    public sealed class Binder
    {
        private const int MaxDiagnostics = 100;
        private const int MaxPasses = 8;

        private readonly ScriptNode _script;
        private readonly BuiltinCatalog _catalog;
        /// <summary>Qualifier raises found by earlier passes, keyed by where they apply (a `var` declaration, or the
        /// loop a reassignment reaches round to), the declaration and the name.</summary>
        private readonly IReadOnlyDictionary<(SyntaxNode, SyntaxNode, string), Qualifier> _reassigned;
        private readonly Dictionary<(SyntaxNode, SyntaxNode, string), Qualifier> _reassignedFound;
        private readonly List<PineDiagnostic> _diagnostics = new List<PineDiagnostic>();
        private readonly HashSet<string> _reported = new HashSet<string>(StringComparer.Ordinal);
        private readonly Dictionary<string, List<UserFunction>> _functions = new Dictionary<string, List<UserFunction>>(StringComparer.Ordinal);
        private readonly Dictionary<string, List<UserFunction>> _methods = new Dictionary<string, List<UserFunction>>(StringComparer.Ordinal);
        private readonly Dictionary<string, UserType> _types = new Dictionary<string, UserType>(StringComparer.Ordinal);
        private readonly Dictionary<string, EnumType> _enums = new Dictionary<string, EnumType>(StringComparer.Ordinal);
        private readonly HashSet<string> _libraries = new HashSet<string>(StringComparer.Ordinal);
        private readonly HashSet<CallExpression> _footprintCalls = new HashSet<CallExpression>();
        private readonly List<FunctionInstance> _instances = new List<FunctionInstance>();
        private readonly BindingTable _globalTable = new BindingTable();
        private readonly Scope _global = new Scope(null);
        private Scope _scope;
        private BindingTable _table;
        private int _version;
        private bool _dynamicRequests;
        private int _globalOrder;
        private int _functionOrder;
        /// <summary>The loops around the statement being bound, within its function.</summary>
        private List<SyntaxNode> _loops = new List<SyntaxNode>();
        private FunctionInstance? _currentInstance;
        private bool _qualifierRaised;
        /// <summary>v1-v3: the types earlier passes found assigned to a variable declared `x = na` without a type,
        /// and the ones this pass finds (see <see cref="NaDeclaration"/>).</summary>
        private readonly IReadOnlyDictionary<VariableDeclaration, PineType> _naTypes;
        private readonly Dictionary<VariableDeclaration, PineType> _naTypesFound;
        /// <summary>The `x = na` declarations of this pass whose type comes from their assignments.</summary>
        private readonly List<VariableDeclaration> _naDeclared = new List<VariableDeclaration>();
        /// <summary>The strongest qualifier of the conditions the current statement depends on.</summary>
        private Qualifier _context = Qualifier.Const;

        private Binder(ScriptNode script, BuiltinCatalog catalog, Dictionary<(SyntaxNode, SyntaxNode, string), Qualifier> reassigned,
            Dictionary<VariableDeclaration, PineType> naTypes)
        {
            _script = script;
            _catalog = catalog;
            _reassigned = reassigned;
            _reassignedFound = new Dictionary<(SyntaxNode, SyntaxNode, string), Qualifier>(reassigned);
            _naTypes = naTypes;
            _naTypesFound = new Dictionary<VariableDeclaration, PineType>(naTypes);
            _scope = _global;
            _table = _globalTable;
        }

        /// <summary>Binds a script against the given catalog (the built-in one when null); the libraries it imports
        /// come from <paramref name="libraries"/> (none when null: every import is reported as not found).</summary>
        public static BoundScript Bind(ScriptNode script, BuiltinCatalog? catalog = null, IPineLibraryResolver? libraries = null)
        {
            catalog ??= BuiltinCatalog.Default;
            // v1 to v4 scripts (no `//@version` is v1) are rewritten into v5 first, the libraries of v5 and v6 scripts
            // linked in; what either cannot carry over is reported with the script
            var upgrade = new List<PineDiagnostic>();
            ScriptRules.Check(script, upgrade);
            bool upgraded = (script.Version ?? 1) <= 4;
            if (upgraded)
                script = LegacyUpgrader.Upgrade(script, upgrade, name => catalog.TryGetVariable(name, out _));
            else
                script = ImportLinker.Link(script, libraries, upgrade, catalog);
            var reassigned = new Dictionary<(SyntaxNode, SyntaxNode, string), Qualifier>();
            var naTypes = new Dictionary<VariableDeclaration, PineType>();
            for (int pass = 1; ; pass++)
            {
                var binder = new Binder(script, catalog, reassigned, naTypes);
                binder._diagnostics.AddRange(upgrade);
                binder.Run();
                bool naTyped = binder._naTypesFound.Count != naTypes.Count
                    || binder._naTypesFound.Any(e => !naTypes.TryGetValue(e.Key, out var before) || !before.Equals(e.Value));
                if (!binder._qualifierRaised && !naTyped || pass == MaxPasses)
                {
                    foreach (var d in binder._naDeclared)
                        if (!binder._naTypesFound.ContainsKey(d))
                            binder.Report(d, DiagnosticSeverity.Unsupported,
                                $"'{d.Names[0]}' = na is never assigned a value of a known type (Pine v{script.UpgradedFrom} took the type of `x = na` from a later assignment)");
                    UnverifiedLibraries(binder._diagnostics, upgrade);
                    if (upgraded)
                        AfterUnsupportedUpgrade(binder._diagnostics, upgrade);
                    return binder.Result();
                }
                reassigned = binder._reassignedFound;
                naTypes = binder._naTypesFound;
            }
        }

        /// <summary>
        /// A script linked with a library source of unknown version (the linker's warning) may meet a library that is
        /// not the one it was published with: a later version may have renamed, retyped or dropped what the script
        /// uses. An error in such a script is therefore reported as unsupported, with its text, not as an error of the
        /// script or of the binder.
        /// </summary>
        private static void UnverifiedLibraries(List<PineDiagnostic> diagnostics, List<PineDiagnostic> linked)
        {
            if (!linked.Any(d => d.Severity == DiagnosticSeverity.Warning))
                return;
            for (int i = 0; i < diagnostics.Count; i++)
            {
                var d = diagnostics[i];
                if (d.Severity == DiagnosticSeverity.Error)
                    diagnostics[i] = new PineDiagnostic
                    {
                        File = d.File, Line = d.Line, Column = d.Column, Severity = DiagnosticSeverity.Unsupported,
                        Message = d.Message + " (with a library source of unknown version)",
                    };
            }
        }

        /// <summary>
        /// A v1-v4 script whose rewrite left something out (the upgrader's unsupported finding: a v2 self-referenced
        /// variable, a v4 display int, ...) is bound as a tree that is not the script; an error there (the
        /// self-referenced variable is then undeclared) is reported as unsupported, with its text.
        /// </summary>
        private static void AfterUnsupportedUpgrade(List<PineDiagnostic> diagnostics, List<PineDiagnostic> upgrade)
        {
            if (!upgrade.Any(d => d.Severity == DiagnosticSeverity.Unsupported))
                return;
            for (int i = 0; i < diagnostics.Count; i++)
            {
                var d = diagnostics[i];
                if (d.Severity == DiagnosticSeverity.Error)
                    diagnostics[i] = new PineDiagnostic
                    {
                        File = d.File, Line = d.Line, Column = d.Column, Severity = DiagnosticSeverity.Unsupported,
                        Message = d.Message + " (after a construct the upgrade could not carry over)",
                    };
            }
        }

        /// <summary>The result of the last pass, with the state layouts and the inputs manifest
        /// (<see cref="StateAnalyzer"/>) of a script in a supported version.</summary>
        private BoundScript Result()
        {
            bool supported = _version is >= 5 and <= 6;
            var analysis = supported ? StateAnalyzer.Analyze(_script, _globalTable, _instances) : null;
            var requests = supported ? RequestFlow.Analyze(_script, _globalTable, _instances, analysis!.Reassigned, _version == 5 && _dynamicRequests) : null;
            if (analysis is not null && _script.UpgradedFrom is null)
                ConstantIfs(analysis.Reassigned);
            foreach (var (node, severity, message) in analysis?.Findings ?? Array.Empty<(SyntaxNode, DiagnosticSeverity, string)>())
                Report(node, severity, message);
            return new BoundScript
            {
                Syntax = _script,
                Version = _version,
                Diagnostics = _diagnostics,
                Global = _globalTable,
                Instances = _instances,
                Types = _types,
                Enums = _enums,
                GlobalState = analysis?.Global ?? StateLayout.Empty,
                Inputs = analysis?.Inputs ?? Array.Empty<PineInput>(),
                Requests = requests,
                SortFields = analysis?.SortFields ?? new Dictionary<(CallExpression, BindingTable), UserField>(),
                Reassigned = analysis?.Reassigned ?? new HashSet<VariableSymbol>(),
            };
        }

        /// <summary>True when the script's request.*() calls are dynamic: in v6 unless the declaration says
        /// `dynamic_requests = false`, in v5 only when it says `dynamic_requests = true` (reference: the
        /// `dynamic_requests` parameter of indicator(), strategy() and library(); TradingView's v5 documentation
        /// example `indicator("'series' arguments demo", dynamic_requests = true)` passes a series symbol to
        /// request.security()). In v5 anything else than `false` and 0 makes them dynamic, `dynamic_requests = not true`, a
        /// constant that is false and `na` included (measured, helenananaa/pine-compat-runtime, MIT, docs/evidence, "constant
        /// bool" 34).</summary>
        private bool DynamicRequests()
        {
            foreach (var statement in _script.Statements)
            {
                if (statement is not ExpressionStatement { Expression: CallExpression { Callee: NameExpression { Name: "indicator" or "strategy" or "library" } } call })
                    continue;
                // The last one when it is given twice by name (the generator takes the last value for a v5
                // strategy() and refuses any other declaration whose two values differ).
                var value = call.Arguments.LastOrDefault(a => a.Name == "dynamic_requests")?.Value;
                if (value is LiteralExpression { Kind: LiteralKind.Bool or LiteralKind.Int } literal)
                    return literal.Text is not ("false" or "0");
                if (value is not null)
                    return true;
                break;
            }
            return _version >= 6;
        }

        private void Run()
        {
            _version = _script.Version ?? 1;
            if (_version < 5 || _version > 6)
            {
                Report(_script, DiagnosticSeverity.Unsupported, $"Pine v{_version} is not supported (v1 to v6 are)");
                return;
            }
            _dynamicRequests = DynamicRequests();
            // Linked library code follows its own version's rules (ScriptNode.LibraryVersions); so do the bodies of
            // its functions, bound per call (Instantiate).
            int scriptVersion = _version;
            foreach (var statement in _script.Statements)
            {
                _version = _script.VersionOf(statement);
                BindStatement(statement, valueUsed: false);
            }
            _version = scriptVersion;
            CheckOverloads();
            // A function no call reaches is not bound: its body is checked per call, as an instance. TradingView
            // compiled published libraries whose uncalled exported functions pass a float where the reference takes
            // an int (`export oda(float val)` calls `ta.atr(val)`, `export iadx(float len = 21, float smooth = 21)`
            // calls `ta.rma(DX, smooth)`) or an unqualified parameter where a simple one is needed. It does check such
            // bodies for something: a string key given an int, a missing argument, an unknown function and a global declared
            // later are refused there (measured, helenananaa/pine-compat-runtime, "body-boundary" and "body-contrast" 46), but
            // a call of an unknown `error()`, plot() and a method that does not use its object pass (measured,
            // Tealstreet/tealscript-oracle). Until the rule behind it is known, every uncalled body is taken.
        }

        /// <summary>A function the script declares more than once reads no global variable but a constant, called or not. TradingView:
        /// "Cannot use global variable ... in the local scope of overloaded function ..." (measured in v6 on a series float,
        /// Tealstreet/tealscript-oracle). Published libraries read `var` variables that begin with a literal there; no published
        /// overload reads an input or a series, which a third of the other functions do. A library's method of the same name does
        /// not make it an overload.</summary>
        private void CheckOverloads()
        {
            foreach (var overloads in _script.Statements.OfType<FunctionDefinition>().Where(f => f.SourceFile is null).GroupBy(f => f.Name, StringComparer.Ordinal).Where(g => g.Count() > 1))
                foreach (var function in overloads.Select(f => _functions[f.Name].First(u => u.Definition == f)))
                {
                    var nodes = SyntaxWalk.Descendants(function.Definition.Body).ToList();
                    var own = function.Definition.Parameters.Select(p => p.Name).Concat(nodes.SelectMany(n => n switch
                    {
                        VariableDeclaration d => d.Names,
                        ForToExpression f => new List<string> { f.Counter },
                        ForInExpression f => f.Targets,
                        _ => new List<string>(),
                    })).ToHashSet(StringComparer.Ordinal);
                    var called = nodes.OfType<CallExpression>().Select(c => c.Callee).ToHashSet();
                    foreach (var name in nodes.OfType<NameExpression>().Where(n => !own.Contains(n.Name) && !called.Contains(n)))
                        if (_global.Symbols.TryGetValue(name.Name, out var symbol) && symbol.DeclarationOrder <= function.VisibleGlobals
                            && symbol.Qualifier != Qualifier.Const && symbol.Declaration is not VariableDeclaration { Initializer: LiteralExpression })
                            Error(name, $"the overloaded function '{function.Name}' cannot use the global variable '{name.Name}'");
                }
        }

        // ---------------------------------------------------------------------------------------------------------
        // Diagnostics

        private void Report(SyntaxNode node, DiagnosticSeverity severity, string message)
        {
            // A function bound for several argument types reports a mistake in its body once.
            if (_diagnostics.Count >= MaxDiagnostics || !_reported.Add($"{node.SourceFile}|{node.Line},{node.Column},{message}"))
                return;
            _diagnostics.Add(new PineDiagnostic
            {
                File = node.SourceFile ?? _script.FileName,
                Line = node.Line,
                Column = node.Column,
                Severity = severity,
                Message = message,
            });
        }

        private ExpressionInfo Error(SyntaxNode node, string message)
        {
            Report(node, DiagnosticSeverity.Error, message);
            return ExpressionInfo.Any;
        }

        // ---------------------------------------------------------------------------------------------------------
        // Statements

        private ExpressionInfo? BindBlock(Block block, bool valueUsed)
        {
            var saved = _scope;
            _scope = new Scope(saved);
            ExpressionInfo? last = null;
            for (int i = 0; i < block.Statements.Count; i++)
                last = BindStatement(block.Statements[i], valueUsed && i == block.Statements.Count - 1);
            _scope = saved;
            return last;
        }

        private ExpressionInfo? BindStatement(Statement statement, bool valueUsed)
        {
            switch (statement)
            {
                case VariableDeclaration d:
                    return BindDeclaration(d);
                case Reassignment r:
                    return BindReassignment(r.Target, r.Value, null, r);
                case CompoundAssignment c:
                    return BindReassignment(c.Target, c.Value, c.Operator, c);
                case FunctionDefinition f:
                    DefineFunction(f);
                    return null;
                case TypeDefinition t:
                    DefineType(t);
                    return null;
                case EnumDefinition e:
                    DefineEnum(e);
                    return null;
                case ImportStatement i:
                    // an import the ImportLinker could not link (it reported why): its alias stays a known name, so its
                    // uses are not reported once more
                    _libraries.Add(i.Alias ?? i.Library);
                    return null;
                case ExpressionStatement e:
                    if (!valueUsed)
                        _statementCalls.Add(e.Expression);
                    return BindExpression(e.Expression, valueUsed);
                case BreakStatement:
                case ContinueStatement:
                    if (_loops.Count == 0)
                        Error(statement, $"'{(statement is BreakStatement ? "break" : "continue")}' outside a loop");
                    return null;
                default:
                    Error(statement, $"statement {statement.GetType().Name} is not supported");
                    return null;
            }
        }

        private void Declare(string name, PineType type, Qualifier qualifier, SymbolKind kind, DeclarationMode mode, SyntaxNode declaration)
        {
            if (name == "_")
                return;
            if (_scope.Symbols.ContainsKey(name))
            {
                Error(declaration, $"'{name}' is already declared in this scope");
                return;
            }
            bool isGlobal = ReferenceEquals(_scope, _global);
            var symbol = _scope.Symbols[name] = new VariableSymbol
            {
                Name = name,
                Kind = kind,
                Mode = mode,
                Type = type,
                Qualifier = qualifier,
                IsGlobal = isGlobal,
                LoopDepth = _loops.Count,
                DeclarationOrder = isGlobal ? ++_globalOrder : 0,
                Declaration = declaration,
            };
            _table.Declare(declaration, symbol);
        }

        private ExpressionInfo BindDeclaration(VariableDeclaration d)
        {
            if (d.Type is not null && d.Initializer is IfExpression typed)
                _typedBools.Add(typed);
            var init = BindExpression(d.Initializer);
            if (d.IsTuple)
            {
                // A tuple declaration may take the first values of a longer tuple: published scripts write
                // `[tmpValAlternative] = f()` with f returning two values, and 16 names for 22 values.
                if (init.Type.Kind == TypeKind.Tuple && init.Type.Elements.Count >= d.Names.Count)
                {
                    for (int i = 0; i < d.Names.Count; i++)
                    {
                        var element = init.Type.Elements[i];
                        var q = Reassigned(d, d.Names[i], element.Qualifier ?? init.Qualifier);
                        Declare(d.Names[i], element.Type, q, SymbolKind.Variable, d.Mode, d);
                    }
                }
                else
                {
                    if (init.Type.Kind != TypeKind.Any)
                        Error(d, $"a tuple declaration of {d.Names.Count} names needs a tuple of at least {d.Names.Count} values, not {init.Type}");
                    foreach (var name in d.Names)
                        Declare(name, PineType.Any, Qualifier.Series, SymbolKind.Variable, d.Mode, d);
                }
                return init;
            }

            string variable = d.Names[0];
            PineType? declared = d.Type is null ? null : ResolveType(d.Type);
            PineType type = declared ?? init.Type;
            if (init.Type.Kind == TypeKind.Void)
            {
                Error(d, $"'{variable}' cannot be assigned the result of a function that returns nothing");
                type = declared ?? PineType.Any;
            }
            else if (declared is not null && (!Accepts(declared, init.Type, null) || Widens(declared, init.Type)))
                Error(d, $"cannot assign a value of type {init.Type} to '{variable}' of type {declared}");
            else if (declared is null && init.Type.Kind == TypeKind.Na && d.Initializer is not NameExpression)
                // Only a bare `x = na` needs a type keyword: a published script declares `___blank = c ? na : na`. Its
                // type is unknown, so `any`.
                type = PineType.Any;
            else if (declared is null && init.Type.Kind == TypeKind.Na && _script.UpgradedFrom is <= 3)
                type = NaDeclaration(d);
            else if (declared is null && init.Type.Kind == TypeKind.Na)
            {
                Error(d, $"'{variable}' = na needs a type keyword (`float {variable} = na`)");
                type = PineType.Any;
            }

            // A value of type `any` (an imported library's result, or an expression already reported) has no known
            // qualifier; when a declared type makes the variable concrete it takes the weakest one rather than cause
            // a second error (published: `string futuresOnlyTicker = cot.COTTickerid(...)` passed as the symbol of
            // request.security, which takes a simple string).
            Qualifier qualifier = init.Type.Kind == TypeKind.Any && declared is not null ? Qualifier.Const : init.Qualifier;
            if (d.Qualifier != TypeQualifier.None)
            {
                var written = ToQualifier(d.Qualifier);
                // `const` on a built-in object or a collection keeps the variable from being reassigned; the value may be
                // a series one and its contents may change (User Manual v5, "Type system": `const label myVar =
                // label.new(bar_index, close)`; measured in v6 with array, matrix, map, line, polyline and table;
                // published: jason5480/string_utils/6, line 265). An object of a user-defined type is refused, as there.
                if (init.Type.Kind != TypeKind.Any && init.Qualifier > written && !IsObjectId(type))
                    Error(d, $"'{variable}' is declared {Name(written)} but its value is {Name(init.Qualifier)}");
                qualifier = written;
            }
            else
                qualifier = Reassigned(d, variable, qualifier);
            // `v4` is a namespace of the catalog alone, for the scripts the upgrade rewrites
            if (_script.UpgradedFrom is null && variable != "v4" && _catalog.IsNamespace(variable) && type is { Kind: TypeKind.Udt } or { Kind: TypeKind.Named, Name: "footprint" })
                Error(d, $"an object cannot be named '{variable}' as a namespace of built-ins is");
            if (_version >= 6 && d.Mode == DeclarationMode.Varip && IsCollection(type) && type.Arguments.Any(a => a.Kind == TypeKind.Enum))
                Error(d, $"'{variable}' cannot be varip: a collection of an enum");
            Declare(variable, type, qualifier, SymbolKind.Variable, d.Mode, d);
            return new ExpressionInfo(type, qualifier);
        }

        /// <summary>
        /// v1-v3: a variable declared `x = na` without a type (v3 had no type keywords) takes the type of the values
        /// assigned to it later (`:=`), the common type when they differ. TradingView's migration guide to v3
        /// ("Self-referenced variables are removed"): after `s = 0.0` / `s := nz(s[1]) + close` "the initial value
        /// gives the Pine compiler the information about the variable type", and "In some cases you may initialize
        /// that mutable variable (like s) with a na value. But in complex cases that won't work." The v3
        /// documentation's own examples declare `max = na` and assign it later. Until an assignment is bound the
        /// variable reads as na (an earlier pass's finding gives the next pass the type); one that never gets a value
        /// of a known type is reported as unsupported at the end. The upgrade of a v1/v2 self- or forward-referenced
        /// variable writes the same `x = na` (see LegacyUpgrader).
        /// </summary>
        private PineType NaDeclaration(VariableDeclaration d)
        {
            _naDeclared.Add(d);
            return _naTypes.TryGetValue(d, out var type) ? type : PineType.Na;
        }

        /// <summary>Records the type of a value assigned to a variable declared by <see cref="NaDeclaration"/>; true
        /// when the variable is such a one and its type is not known yet (then any value is accepted).</summary>
        private bool NaAssignment(VariableSymbol symbol, PineType assigned)
        {
            if (symbol.Declaration is not VariableDeclaration d || !_naDeclared.Contains(d))
                return false;
            if (assigned.Kind is not (TypeKind.Na or TypeKind.Any or TypeKind.Void))
            {
                var type = _naTypesFound.TryGetValue(d, out var before) ? CommonType(before, assigned) ?? before : assigned;
                _naTypesFound[d] = type;
            }
            return symbol.Type.Kind == TypeKind.Na;
        }

        /// <summary>The qualifier of a declared variable: its initial value's, raised by what an earlier pass found
        /// assigned to it.</summary>
        private Qualifier Reassigned(SyntaxNode declaration, string name, Qualifier initial) =>
            _reassigned.TryGetValue((declaration, declaration, name), out var raised) ? Max(initial, raised) : initial;

        /// <summary>Records what a reassignment gives a variable declared by a <see cref="VariableDeclaration"/>: the
        /// reads after it see the raised qualifier; a raise of a `var` / `varip` variable asks for another pass that
        /// applies it from the declaration on, one in a loop the declaration is outside of for a pass that applies it
        /// from the start of that loop's body.</summary>
        private void RecordReassignment(VariableSymbol symbol, Qualifier assigned, SyntaxNode node)
        {
            if (symbol.Declaration is not VariableDeclaration declaration)
                return;
            var q = Max(assigned, _context);
            if (q <= symbol.Qualifier)
                return;
            if (declaration.Qualifier != TypeQualifier.None)
            {
                Error(node, $"'{symbol.Name}' is declared {Name(symbol.Qualifier)} but is assigned a {Name(q)} value");
                return;
            }
            symbol.Qualifier = q;
            SyntaxNode? at = declaration.Mode != DeclarationMode.None ? declaration
                : _loops.Count > symbol.LoopDepth ? _loops[symbol.LoopDepth] : null;
            if (at is null)
                return;
            var key = (at, (SyntaxNode)declaration, symbol.Name);
            if (!_reassignedFound.TryGetValue(key, out var found) || found < q)
            {
                _reassignedFound[key] = q;
                _qualifierRaised = true;
            }
        }

        private ExpressionInfo BindReassignment(Expression target, Expression valueExpression, CompoundOperator? op, Statement statement)
        {
            var value = BindExpression(valueExpression);
            ExpressionInfo targetInfo;
            if (target is NameExpression n)
            {
                var symbol = _scope.Lookup(n.Name);
                if (symbol is null)
                {
                    targetInfo = _catalog.TryGetVariable(n.Name, out _) || n.Name == "na"
                        ? Error(n, $"the built-in variable '{n.Name}' cannot be modified")
                        : Error(n, $"undeclared identifier '{n.Name}'");
                    Record(n, targetInfo);
                    return value;
                }
                if (symbol.IsGlobal && _currentInstance is not null)
                    Error(n, $"cannot modify the global variable '{n.Name}' in a function");
                // User Manual v5, "Type system": "Reassignment and compound assignments are not allowed on `const`
                // variables"; measured in v6 on arrays, matrices, maps, lines, polylines and chart points ("A variable
                // declared with the "const" type form cannot be modified.").
                else if (symbol.Declaration is VariableDeclaration { Qualifier: TypeQualifier.Const })
                    Error(n, $"'{n.Name}' is declared const and cannot be modified");
                targetInfo = new ExpressionInfo(symbol.Type, symbol.Qualifier, symbol);
                Record(n, targetInfo);
            }
            else if (target is MemberAccessExpression m)
            {
                // A built-in variable or constant (`color.red := color.blue`) is not a variable the script declared;
                // User Manual v6, "Variable declarations": `:=` reassigns declared variables only.
                if (DottedPath(m) is { } dotted && _scope.Lookup(Root(dotted)) is null && _catalog.TryGetVariable(dotted, out _))
                {
                    targetInfo = Error(m, $"the built-in variable '{dotted}' cannot be modified");
                    Record(m, targetInfo);
                    return value;
                }
                targetInfo = BindExpression(m);
                if (_version >= 6 && m.Target is NameExpression owner && _scope.Lookup(owner.Name)?.Declaration is VariableDeclaration { Qualifier: TypeQualifier.Const })
                    Error(m, $"'{owner.Name}' is declared const and cannot be modified");
            }
            else
            {
                Error(target, "the left side of an assignment must be a variable or a field");
                return value;
            }

            var assigned = value;
            if (op is not null)
                assigned = BinaryResult(statement, ToBinary(op.Value), targetInfo, value);
            bool naTyped = targetInfo.Target is VariableSymbol naSymbol && NaAssignment(naSymbol, assigned.Type);
            if (assigned.Type.Kind == TypeKind.Void)
                Error(statement, "cannot assign the result of a function that returns nothing");
            else if (!naTyped && (!Accepts(targetInfo.Type, assigned.Type, null) || Widens(targetInfo.Type, assigned.Type)))
                Error(statement, $"cannot assign a value of type {assigned.Type} to a variable of type {targetInfo.Type}");
            if (targetInfo.Target is VariableSymbol variable)
                RecordReassignment(variable, assigned.Qualifier, statement);
            // The value of a reassignment is the variable's (a function ending in `x := na` returns x's type).
            return new ExpressionInfo(targetInfo.Type.Kind == TypeKind.Any ? assigned.Type : targetInfo.Type, Max(targetInfo.Qualifier, assigned.Qualifier), targetInfo.Target);
        }

        private static BinaryOperator ToBinary(CompoundOperator op) => op switch
        {
            CompoundOperator.Add => BinaryOperator.Add,
            CompoundOperator.Subtract => BinaryOperator.Subtract,
            CompoundOperator.Multiply => BinaryOperator.Multiply,
            CompoundOperator.Divide => BinaryOperator.Divide,
            _ => BinaryOperator.Modulo,
        };

        private void DefineFunction(FunctionDefinition f)
        {
            if (!ReferenceEquals(_scope, _global))
                Error(f, $"the function '{f.Name}' must be declared in the global scope");
            var parameterTypes = new List<PineType?>();
            foreach (var p in f.Parameters)
            {
                parameterTypes.Add(p.Type is null ? null : ResolveType(p.Type));
                if (p.Default is not null)
                    BindExpression(p.Default);
            }
            var function = new UserFunction { Definition = f, ParameterTypes = parameterTypes, VisibleGlobals = _globalOrder, Order = ++_functionOrder };
            if (f.IsMethod)
            {
                if (f.Parameters.Count == 0 || parameterTypes[0] is null)
                    Error(f, $"the method '{f.Name}' needs a typed first parameter");
                Add(_methods, f.Name, function);
            }
            Add(_functions, f.Name, function);
        }

        private static void Add(Dictionary<string, List<UserFunction>> table, string name, UserFunction function)
        {
            if (!table.TryGetValue(name, out var list))
                table[name] = list = new List<UserFunction>();
            list.Insert(0, function);
        }

        private void DefineType(TypeDefinition t)
        {
            if (_types.ContainsKey(t.Name) || _enums.ContainsKey(t.Name))
            {
                Error(t, $"the type '{t.Name}' is already declared");
                return;
            }
            var type = new UserType { Name = t.Name };
            _types[t.Name] = type;
            foreach (var field in t.Fields)
            {
                PineType fieldType = PineType.Any;
                var value = field.Default is null ? null : BindExpression(field.Default);
                if (field.Type is not null)
                    fieldType = ResolveType(field.Type);
                // A field without a type keyword has its default's type: published scripts declare `active = false`
                // and `ACTION_BUY = "buy"` in a type.
                else if (value is not null && value.Type.Kind is not (TypeKind.Na or TypeKind.Void))
                    fieldType = value.Type;
                else
                    Error(field, $"the field '{field.Name}' of '{t.Name}' needs a type");
                if (value is not null && !Accepts(fieldType, value.Type, null))
                    Error(field, $"the default of '{t.Name}.{field.Name}' has type {value.Type}, not {fieldType}");
                // TradingView's CE10186 at the second occurrence (pine-tools regression test INV097, probed on
                // TradingView).
                if (type.Field(field.Name) is not null)
                {
                    Error(field, $"Duplicated field: '{field.Name}'.");
                    continue;
                }
                type.Fields.Add(new UserField { Name = field.Name, Type = fieldType, HasDefault = field.Default is not null, IsVarip = field.IsVarip });
            }
        }

        private void DefineEnum(EnumDefinition e)
        {
            if (_types.ContainsKey(e.Name) || _enums.ContainsKey(e.Name))
            {
                Error(e, $"the type '{e.Name}' is already declared");
                return;
            }
            var type = new EnumType { Name = e.Name };
            foreach (var member in e.Members)
            {
                if (type.Members.Contains(member.Name))
                    Error(member, $"'{member.Name}' is already a member of '{e.Name}'");
                type.Members.Add(member.Name);
                if (member.Title is not null)
                {
                    var title = BindExpression(member.Title);
                    if (!Accepts(PineType.String, title.Type, null) || title.Qualifier != Qualifier.Const && title.Type.Kind != TypeKind.Any)
                        Error(member, $"the title of '{e.Name}.{member.Name}' must be a const string");
                }
            }
            _enums[e.Name] = type;
        }

        // ---------------------------------------------------------------------------------------------------------
        // Types written in the script

        private PineType ResolveType(TypeReference r)
        {
            PineType type;
            var primitive = PineType.Primitive(r.Name);
            if (primitive is not null && primitive.Kind != TypeKind.Any && primitive.Kind != TypeKind.Na && primitive.Kind != TypeKind.Void)
                type = primitive;
            else if (r.Name == "array" && r.TypeArguments.Count == 1)
                type = PineType.ArrayOf(ResolveType(r.TypeArguments[0]));
            else if (r.Name == "matrix" && r.TypeArguments.Count == 1)
                type = PineType.MatrixOf(ResolveType(r.TypeArguments[0]));
            else if (r.Name == "map" && r.TypeArguments.Count == 2)
                type = PineType.MapOf(ResolveType(r.TypeArguments[0]), ResolveType(r.TypeArguments[1]));
            else if (_types.TryGetValue(r.Name, out var udt))
                type = PineType.Of(udt);
            else if (_enums.TryGetValue(r.Name, out var enumType))
                type = PineType.Of(enumType);
            else if (_catalog.IsType(r.Name) && !(_script.UpgradedFrom is null && r.Name is "hline" or "plot") && (r.Name != "footprint" || _version >= 6))
                type = PineType.Named(r.Name);
            else if (r.Name.Contains('.') && _libraries.Contains(r.Name.Substring(0, r.Name.IndexOf('.'))))
                type = PineType.Any;
            else
            {
                Error(r, $"unknown type '{r}'");
                type = PineType.Any;
            }
            return r.IsArray ? PineType.ArrayOf(type) : type;
        }

        private static Qualifier ToQualifier(TypeQualifier q) => q switch
        {
            TypeQualifier.Const => Qualifier.Const,
            TypeQualifier.Input => Qualifier.Input,
            TypeQualifier.Simple => Qualifier.Simple,
            _ => Qualifier.Series,
        };

        private static string Name(Qualifier q) => q.ToString().ToLowerInvariant();

        private static Qualifier Max(Qualifier a, Qualifier b) => a > b ? a : b;

        // ---------------------------------------------------------------------------------------------------------
        // Expressions

        private void Record(Expression expression, ExpressionInfo info) => _table.Set(expression, info);

        private ExpressionInfo BindExpression(Expression expression, bool valueUsed = true)
        {
            var info = expression switch
            {
                LiteralExpression l => new ExpressionInfo(l.Kind switch
                {
                    LiteralKind.Int => PineType.Int,
                    LiteralKind.Float => PineType.Float,
                    LiteralKind.String => PineType.String,
                    LiteralKind.Bool => PineType.Bool,
                    _ => PineType.Color,
                }, Qualifier.Const),
                NameExpression n => BindName(n),
                MemberAccessExpression m => BindMember(m),
                HistoryExpression h => BindHistory(h),
                UnaryExpression u => BindUnary(u),
                BinaryExpression b => BinaryResult(b, b.Operator, BindExpression(b.Left), BindExpression(b.Right)),
                ConditionalExpression c => BindConditional(c),
                CallExpression c => BindCall(c),
                TupleExpression t => BindTuple(t),
                IfExpression i => BindIf(i, valueUsed),
                ForToExpression f => BindForTo(f, valueUsed),
                ForInExpression f => BindForIn(f, valueUsed),
                WhileExpression w => BindWhile(w, valueUsed),
                SwitchExpression s => BindSwitch(s, valueUsed),
                OnceExpression o => BindOnce(o, valueUsed),
                _ => Error(expression, $"expression {expression.GetType().Name} is not supported"),
            };
            Record(expression, info);
            return info;
        }

        private ExpressionInfo BindName(NameExpression n)
        {
            var symbol = _scope.Lookup(n.Name);
            if (symbol is not null)
                return new ExpressionInfo(symbol.Type, symbol.Qualifier, symbol);
            if (n.Name == "na")
                return new ExpressionInfo(PineType.Na, Qualifier.Const);
            if (_catalog.TryGetVariable(n.Name, out var builtin))
                return new ExpressionInfo(builtin.Type, builtin.Qualifier ?? Qualifier.Series, n.Name);
            if (_libraries.Contains(n.Name))
                return ExpressionInfo.Any;
            if (_global.Symbols.ContainsKey(n.Name))
                return Error(n, $"'{n.Name}' is declared after the function that uses it");
            if (_types.ContainsKey(n.Name) || _enums.ContainsKey(n.Name) || _catalog.IsNamespace(n.Name))
                return Error(n, $"'{n.Name}' is a type or namespace, not a value");
            if (_functions.ContainsKey(n.Name) || _catalog.HasFunction(n.Name))
                return Error(n, $"the function '{n.Name}' is used without a call");
            if (_script.UpgradedFrom is int from)
            {
                // A v1-v4 name that is neither declared nor known to the upgrade: a built-in of that version the
                // upgrade does not carry over (`updatetime` in a published v4 script is not in TradingView's v4
                // reference manual, read 09.12.2026), not something to guess.
                Report(n, DiagnosticSeverity.Unsupported, $"'{n.Name}' is neither declared nor a Pine v{from} built-in the upgrade knows");
                return ExpressionInfo.Any;
            }
            return Error(n, $"undeclared identifier '{n.Name}'");
        }

        private static string? DottedPath(Expression e) => e switch
        {
            NameExpression n => n.Name,
            MemberAccessExpression m => DottedPath(m.Target) is string t ? t + "." + m.Member : null,
            _ => null,
        };

        private static string Root(string path) => path.IndexOf('.') is int dot && dot > 0 ? path.Substring(0, dot) : path;

        /// <summary>True when the dotted path starts at a declared name (a variable or parameter), not at a built-in
        /// namespace, a type or a library.</summary>
        private bool StartsAtValue(string path) => _scope.Lookup(Root(path)) is not null;

        private ExpressionInfo BindMember(MemberAccessExpression m)
        {
            string? path = DottedPath(m);
            // The field of an object wins over a built-in of the same path: `f(Font size) => size.normal` reads the field
            // (measured, tealscript-oracle v7, udf-size-shadow-v6).
            if (m.Target is NameExpression holder && _scope.Lookup(holder.Name)?.Type is { Kind: TypeKind.Udt } held && held.Udt!.Field(m.Member) is not null)
                return MemberOf(BindExpression(m.Target), m);
            // A built-in wins over a variable of the same name as its namespace: published scripts declare `size`,
            // `color`, `timeframe` or `extend` and still read `size.tiny`, `color.black`, `timeframe.period`.
            if (path is not null && path.Contains('.') && _catalog.TryGetVariable(path, out var shadowed) && !_libraries.Contains(Root(path)))
                return new ExpressionInfo(shadowed.Type, shadowed.Qualifier ?? Qualifier.Series, path);
            if (path is not null && !StartsAtValue(path))
            {
                string root = Root(path);
                if (_libraries.Contains(root))
                    return ExpressionInfo.Any;
                if (_enums.TryGetValue(root, out var enumType) && m.Target is NameExpression)
                {
                    if (!enumType.Members.Contains(m.Member))
                        return Error(m, $"'{m.Member}' is not a member of the enum '{root}'");
                    return new ExpressionInfo(PineType.Of(enumType), Qualifier.Const, enumType);
                }
                if (_catalog.TryGetVariable(path, out var builtin))
                    return new ExpressionInfo(builtin.Type, builtin.Qualifier ?? Qualifier.Series, path);
                if (_catalog.HasFunction(path))
                    return Error(m, $"the function '{path}' is used without a call");
                if (_catalog.IsNamespace(path) || _types.ContainsKey(path))
                    return Error(m, $"'{path}' is a namespace or type, not a value");
                if (!_catalog.TryGetVariable(root, out _) && root != "na")
                    return Error(m, $"unknown built-in '{path}'");
            }
            var target = BindExpression(m.Target);
            return MemberOf(target, m);
        }

        private ExpressionInfo MemberOf(ExpressionInfo target, MemberAccessExpression m)
        {
            var type = target.Type;
            switch (type.Kind)
            {
                case TypeKind.Any:
                    return ExpressionInfo.Any;
                case TypeKind.Udt:
                    var field = type.Udt!.Field(m.Member);
                    if (field is null)
                        return Error(m, $"'{type.Name}' has no field '{m.Member}'");
                    return new ExpressionInfo(field.Type, Qualifier.Series, field);
                case TypeKind.Named when type.Name == "chart.point":
                    return m.Member switch
                    {
                        "index" or "time" => new ExpressionInfo(PineType.Int, Qualifier.Series),
                        "price" => new ExpressionInfo(PineType.Float, Qualifier.Series),
                        _ => Error(m, $"chart.point has no field '{m.Member}'"),
                    };
                default:
                    return Error(m, $"a value of type {type} has no member '{m.Member}'");
            }
        }

        private ExpressionInfo BindHistory(HistoryExpression h)
        {
            var target = BindExpression(h.Target);
            var offset = BindExpression(h.Offset);
            // A float offset is taken: 39 published v5 scripts index with a float variable (`close[shfBr]` with
            // `shfBr = cond ? lngVN1 : 0`), and so does a v6 script TradingView compiles (`close[init]` with
            // `init = bar_index - bear_potential.get(1) + 1` of an array.new_float(), pynecore-strategies
            // change_in_state_of_delivery_cisd_algoalpha_DNxCFCO1.pine:114). The runtime truncates it (TaMath.Len).
            bool floatOffset = offset.Type.Kind == TypeKind.Float;
            if (offset.Type.Kind != TypeKind.Int && offset.Type.Kind != TypeKind.Any && !floatOffset)
                Error(h.Offset, $"the history offset must be an int, not {offset.Type}");
            if (target.Type.Kind == TypeKind.Void || target.Type.Kind == TypeKind.Tuple)
                return Error(h, $"the history operator [] cannot be applied to {target.Type}");
            return new ExpressionInfo(target.Type, Qualifier.Series, target.Target);
        }

        private bool IsCondition(PineType type) =>
            type.Kind == TypeKind.Bool || type.Kind == TypeKind.Any || type.Kind == TypeKind.Na || _version <= 5 && type.IsNumeric;

        private void CheckCondition(ExpressionInfo info, SyntaxNode node)
        {
            if (!IsCondition(info.Type))
                Error(node, $"a value of type {info.Type} cannot be used as a condition");
        }

        private ExpressionInfo BindUnary(UnaryExpression u)
        {
            var operand = BindExpression(u.Operand);
            var t = operand.Type;
            if (t.Kind == TypeKind.Any)
                return new ExpressionInfo(u.Operator == UnaryOperator.Not ? PineType.Bool : PineType.Any, operand.Qualifier);
            if (u.Operator == UnaryOperator.Not)
            {
                CheckCondition(operand, u);
                return new ExpressionInfo(PineType.Bool, operand.Qualifier);
            }
            // A unary + on a string is the string: published scripts write `"text " + + str.tostring(x)`.
            if (u.Operator != UnaryOperator.Minus && t.Kind == TypeKind.String)
                return new ExpressionInfo(t, operand.Qualifier);
            if (!t.IsNumeric && t.Kind != TypeKind.Na)
                return Error(u, $"the operator {(u.Operator == UnaryOperator.Minus ? "-" : "+")} needs a number, not {t}");
            return new ExpressionInfo(t, operand.Qualifier);
        }

        private static bool IsDisplay(PineType t) => t.Kind == TypeKind.Named && (t.Name == "plot_display" || t.Name == "plot_simple_display");

        private ExpressionInfo BinaryResult(SyntaxNode node, BinaryOperator op, ExpressionInfo left, ExpressionInfo right)
        {
            var q = Max(left.Qualifier, right.Qualifier);
            PineType l = left.Type, r = right.Type;
            bool comparison = op is BinaryOperator.Equal or BinaryOperator.NotEqual or BinaryOperator.Less or BinaryOperator.LessEqual
                or BinaryOperator.Greater or BinaryOperator.GreaterEqual;
            bool logical = op is BinaryOperator.And or BinaryOperator.Or;
            if (l.Kind == TypeKind.Any || r.Kind == TypeKind.Any)
                return new ExpressionInfo(comparison || logical ? PineType.Bool : PineType.Any, q);
            if (l.Kind == TypeKind.Void || r.Kind == TypeKind.Void)
                return Error(node, "an operand returns nothing");
            if (logical)
            {
                if (!IsCondition(l) || !IsCondition(r))
                    return Error(node, $"'{(op == BinaryOperator.And ? "and" : "or")}' needs bool operands, not {l} and {r}");
                return new ExpressionInfo(PineType.Bool, q);
            }
            if (op is BinaryOperator.Equal or BinaryOperator.NotEqual)
            {
                if (CommonType(l, r) is null)
                    return Error(node, $"cannot compare {l} with {r}");
                // measured on TradingView (helenananaa/pine-compat-runtime, MIT, docs/evidence, "array" 42 and "point" 41)
                if (_script.UpgradedFrom is null && (IsCollection(l) || IsCollection(r)
                    || l is { Kind: TypeKind.Named, Name: "chart.point" or "box" or "table" or "polyline" or "linefill" } && r.Kind == TypeKind.Named))
                    return Error(node, $"{l} and {r} cannot be compared");
                return new ExpressionInfo(PineType.Bool, q);
            }
            if (comparison)
            {
                bool ok = (l.IsNumeric || l.Kind == TypeKind.Na) && (r.IsNumeric || r.Kind == TypeKind.Na)
                    || l.Kind == TypeKind.String && r.Kind == TypeKind.String;
                if (!ok)
                    return Error(node, $"cannot order {l} and {r}");
                return new ExpressionInfo(PineType.Bool, q);
            }
            if (op == BinaryOperator.Add && (l.Kind == TypeKind.String || r.Kind == TypeKind.String))
            {
                if ((l.Kind == TypeKind.String || l.Kind == TypeKind.Na) && (r.Kind == TypeKind.String || r.Kind == TypeKind.Na))
                    return new ExpressionInfo(PineType.String, q);
                return Error(node, $"cannot add {l} and {r} (str.tostring converts a number)");
            }
            if ((op == BinaryOperator.Add || op == BinaryOperator.Subtract) && IsDisplay(l) && IsDisplay(r))
                return new ExpressionInfo(PineType.Named("plot_display"), q);
            // reference v6, label.new text_formatting: "Formatting options support addition. For example,
            // text.format_bold + text.format_italic will make the text both bold and italicized" (read 09.12.2026); `-` takes
            // a style away (measured on TradingView by PyneSys, PyneCore t11_viz test_016)
            if ((op == BinaryOperator.Add || op == BinaryOperator.Subtract) && l is { Kind: TypeKind.Named, Name: "text_format" } && r is { Kind: TypeKind.Named, Name: "text_format" })
                return new ExpressionInfo(l, q);
            bool numeric = (l.IsNumeric || l.Kind == TypeKind.Na) && (r.IsNumeric || r.Kind == TypeKind.Na);
            // v1/v2 converted a bool operand of arithmetic to a number: migration guide to v3, "Math operations with
            // booleans are forbidden": "Booleans were implicitly converted to numbers (true values to 1.0 and false
            // to 0.0)" (the code generator converts a bool operand the same way).
            if (!numeric && _script.UpgradedFrom is <= 2
                && (l.IsNumeric || l.Kind is TypeKind.Na or TypeKind.Bool) && (r.IsNumeric || r.Kind is TypeKind.Na or TypeKind.Bool))
                return new ExpressionInfo(PineType.Float, q);
            if (!numeric)
                return Error(node, $"the operator {Symbol(op)} needs numbers, not {l} and {r}");
            PineType result;
            if (l.Kind == TypeKind.Na && r.Kind == TypeKind.Na)
                result = PineType.Na;
            else if (l.Kind == TypeKind.Float || r.Kind == TypeKind.Float)
                result = PineType.Float;
            else
                // int / int is an "int" in every version: published v5 scripts assign `len / 2` to int variables and
                // pass it as a length, and so do v6 scripts TradingView compiles (pynecore-strategies' bit-exact corpus:
                // `int s = timeInMs / 1000`, `int midIdx = (startIdx + endIdx) / 2`, `ta.wma(src, len / 2)`). Its value
                // keeps the fractional remainder (migration guide to v6, "Fractional division of constants"), except
                // for two const ints up to v5 (the code generator truncates those); where a whole number is needed (a
                // length, a history offset, an array index) the runtime truncates it, as TradingView does (TaMath.Len).
                result = PineType.Int;
            return new ExpressionInfo(result, q);
        }

        private static string Symbol(BinaryOperator op) => op switch
        {
            BinaryOperator.Add => "+",
            BinaryOperator.Subtract => "-",
            BinaryOperator.Multiply => "*",
            BinaryOperator.Divide => "/",
            BinaryOperator.Modulo => "%",
            _ => op.ToString(),
        };

        /// <summary>The type two values have together (branches, `?:`, `==`): na takes the other's type, int widens to
        /// float; null when they have none.</summary>
        private PineType? CommonType(PineType a, PineType b)
        {
            if (a.Equals(b))
                return a;
            if (a.Kind == TypeKind.Any || b.Kind == TypeKind.Any)
                return PineType.Any;
            if (a.Kind == TypeKind.Na)
                return b;
            if (b.Kind == TypeKind.Na)
                return a;
            if (a.IsNumeric && b.IsNumeric)
                return PineType.Float;
            // v5 casts numbers to bool implicitly; published v5 scripts mix bool and int branches (`c ? flag : 0`)
            // and compare bools with ints (`isBullish[1] == 0`).
            if (_version <= 5 && (a.Kind == TypeKind.Bool && b.IsNumeric || b.Kind == TypeKind.Bool && a.IsNumeric))
                return PineType.Bool;
            if (a.Kind == TypeKind.Named && b.Kind == TypeKind.Named)
            {
                if (_catalog.IsSubtype(a.Name, b.Name))
                    return b;
                if (_catalog.IsSubtype(b.Name, a.Name))
                    return a;
            }
            // Tuples element by element: a function returns `[float(na), float(na)]` in one branch and
            // `[gradient, intercept]` or `[0, 0]` in another (published scripts).
            if (a.Kind == TypeKind.Tuple && b.Kind == TypeKind.Tuple && a.Elements.Count == b.Elements.Count)
            {
                var elements = new List<QualifiedType>();
                for (int i = 0; i < a.Elements.Count; i++)
                {
                    var common = CommonType(a.Elements[i].Type, b.Elements[i].Type);
                    if (common is null)
                        return null;
                    var qa = a.Elements[i].Qualifier;
                    var qb = b.Elements[i].Qualifier;
                    elements.Add(new QualifiedType(qa is null ? qb : qb is null ? qa : Max(qa.Value, qb.Value), common));
                }
                return PineType.TupleOf(elements);
            }
            // Containers element by element: an element type `any` (unknown) takes the other's, int widens to float
            // (published scripts: `cond ? matrix.row(m, i) : array.new_int()`, `array.get(c ? floats : ints, i)`).
            if (a.Kind == b.Kind && a.Kind is TypeKind.Array or TypeKind.Matrix or TypeKind.Map)
            {
                var arguments = new List<PineType>();
                for (int i = 0; i < a.Arguments.Count; i++)
                {
                    PineType x = a.Arguments[i], y = b.Arguments[i];
                    var common = x.Kind == TypeKind.Any ? y : y.Kind == TypeKind.Any ? x : CommonType(x, y);
                    if (common is null)
                        return null;
                    arguments.Add(common);
                }
                return a.Kind switch
                {
                    TypeKind.Array => PineType.ArrayOf(arguments[0]),
                    TypeKind.Matrix => PineType.MatrixOf(arguments[0]),
                    _ => PineType.MapOf(arguments[0], arguments[1]),
                };
            }
            return null;
        }

        private ExpressionInfo BindConditional(ConditionalExpression c)
        {
            var condition = BindExpression(c.Condition);
            CheckCondition(condition, c.Condition);
            var whenTrue = BindExpression(c.WhenTrue);
            var whenFalse = BindExpression(c.WhenFalse);
            var type = CommonType(whenTrue.Type, whenFalse.Type);
            // `cond ? floats : ints` is the float collection, `cond ? ints : floats` an error (measured on TradingView by
            // PyneSys, PyneCore t40_type_inference test_117).
            if (IsCollection(whenTrue.Type) && whenTrue.Type.Kind == whenFalse.Type.Kind
                && whenTrue.Type.Arguments.Zip(whenFalse.Type.Arguments).Any(p => p.First.Kind == TypeKind.Int && p.Second.Kind == TypeKind.Float))
                type = null;
            if (type is null)
                return Error(c, $"the branches of ?: have different types, {whenTrue.Type} and {whenFalse.Type}");
            if (type.Kind == TypeKind.Tuple && _script.UpgradedFrom is null)
                return Error(c, "?: cannot give a tuple; an if or a switch can");
            return new ExpressionInfo(type, Max(condition.Qualifier, Max(whenTrue.Qualifier, whenFalse.Qualifier)));
        }

        private ExpressionInfo BindTuple(TupleExpression t)
        {
            var elements = t.Elements.Select(e => BindExpression(e)).ToList();
            var q = elements.Count == 0 ? Qualifier.Const : elements.Max(e => e.Qualifier);
            return new ExpressionInfo(PineType.TupleOf(elements.Select(e => e.QualifiedType).ToList()), q);
        }

        // ---------------------------------------------------------------------------------------------------------
        // Control structures: their value is the value of the last statement of the branch taken

        /// <summary>The value of several branches; incompatible types are an error only where the value is used.</summary>
        private ExpressionInfo BranchValue(SyntaxNode node, Qualifier condition, IReadOnlyList<ExpressionInfo?> branches, bool valueUsed)
        {
            PineType? type = null;
            var q = condition;
            foreach (var branch in branches)
            {
                var t = branch?.Type ?? PineType.Void;
                if (branch is not null)
                    q = Max(q, branch.Qualifier);
                if (type is null)
                {
                    type = t;
                    continue;
                }
                var common = t.Kind == TypeKind.Void || type.Kind == TypeKind.Void ? (t.Equals(type) ? t : null) : CommonType(type, t);
                if (common is null)
                {
                    if (valueUsed)
                        return Error(node, $"the branches return different types, {type} and {t}");
                    return new ExpressionInfo(PineType.Void, q);
                }
                type = common;
            }
            return new ExpressionInfo(type ?? PineType.Void, q);
        }

        private ExpressionInfo BindIf(IfExpression i, bool valueUsed)
        {
            var condition = BindExpression(i.Condition);
            CheckCondition(condition, i.Condition);
            var saved = _context;
            _context = Max(saved, condition.Qualifier);
            var branches = new List<ExpressionInfo?> { BindBlock(i.Then, valueUsed) };
            if (i.Else is not null)
                branches.Add(BindBlock(i.Else, valueUsed));
            _context = saved;
            var value = BranchValue(i, condition.Qualifier, branches, valueUsed);
            if ((valueUsed || _returned.Contains(i)) && condition.Qualifier == Qualifier.Const && value.Type.Kind == TypeKind.Bool)
                _constantIfs.Add((i, _table, !valueUsed, branches[0]?.Qualifier == Qualifier.Const, i.Else is not null && branches[1]?.Qualifier == Qualifier.Const));
            return value;
        }

        /// <summary>
        /// Refuses a bool that an `if` with a constant condition gives and that TradingView does not treat as the bool it is
        /// (measured, helenananaa/pine-compat-runtime, MIT, docs/evidence, "constant bool" 32 and 34): in v6 `a = if false` with
        /// `true` below and no else counts as true in `a ? 1 : 0` and is not equal to false, in v5 so does a constant chosen by a
        /// constant condition (`a = if true` with `false` below), and `p == q` of two of them changes when the script also asks
        /// `na(p)`. A condition or, in v5, a value that is no constant is not affected, nor is a v5 variable declared as `bool`.
        /// </summary>
        private void ConstantIfs(IReadOnlySet<VariableSymbol> reassigned)
        {
            foreach (var (i, table, returned, thenConst, elseConst) in _constantIfs)
            {
                // a variable that is assigned again is a series on TradingView, whatever it is assigned
                if (SyntaxWalk.Descendants(i.Condition).Any(n => n is NameExpression name && table[name]?.Target is VariableSymbol v && reassigned.Contains(v)))
                    continue;
                bool? chosen = ConstantFolder.TryFold(i.Condition, table, _globalTable, reassigned, out object? c) && c is bool b ? b : null;
                bool refused = _script.VersionOf(i) >= 6 ? i.Else is null && chosen != true
                    : !_typedBools.Contains(i) && (chosen != false && thenConst || chosen != true && elseConst);
                if (refused && (!returned || _calledForValue.Contains(table)))
                    Report(i, DiagnosticSeverity.Unsupported, "a bool chosen by an `if` with a constant condition (TradingView gives it a value that is neither true nor false)");
            }
        }

        private readonly List<(IfExpression If, BindingTable Table, bool Returned, bool ThenConst, bool ElseConst)> _constantIfs = new List<(IfExpression, BindingTable, bool, bool, bool)>();
        private readonly HashSet<IfExpression> _typedBools = new HashSet<IfExpression>(ReferenceEqualityComparer.Instance);
        private readonly HashSet<IfExpression> _returned = new HashSet<IfExpression>(ReferenceEqualityComparer.Instance);

        /// <summary>The tables of the function instances a call takes the value of. A call that is a statement does not, nor
        /// does one that ends another function's body (measured: `nested() => fp(false)` gives a plain false).</summary>
        private readonly HashSet<BindingTable> _calledForValue = new HashSet<BindingTable>(ReferenceEqualityComparer.Instance);
        private readonly HashSet<Expression> _statementCalls = new HashSet<Expression>(ReferenceEqualityComparer.Instance);

        /// <summary>Notes the `if` whose value a function returns, and those whose value that one takes.</summary>
        private void NoteReturned(Block? body)
        {
            if (body?.Statements.LastOrDefault() is not ExpressionStatement { Expression: IfExpression i })
                return;
            _returned.Add(i);
            NoteReturned(i.Then);
            NoteReturned(i.Else);
        }

        /// <summary>Binds a loop body; `head` is the strongest qualifier of what decides how often it runs. The
        /// variables a later statement of the body raises (found by an earlier pass) are raised from its start.</summary>
        private ExpressionInfo BindLoopBody(SyntaxNode loop, Block body, bool valueUsed, Qualifier head)
        {
            foreach (var ((at, declaration, name), raised) in _reassigned)
                if (ReferenceEquals(at, loop) && _scope.Lookup(name) is { } symbol && ReferenceEquals(symbol.Declaration, declaration))
                    symbol.Qualifier = Max(symbol.Qualifier, raised);
            var saved = _context;
            _context = Max(saved, head);
            _loops.Add(loop);
            var value = BindBlock(body, valueUsed);
            _loops.RemoveAt(_loops.Count - 1);
            _context = saved;
            return value is null ? new ExpressionInfo(PineType.Void, Qualifier.Series) : new ExpressionInfo(value.Type, Qualifier.Series, value.Target);
        }

        private ExpressionInfo BindForTo(ForToExpression f, bool valueUsed)
        {
            var from = BindExpression(f.From);
            var to = BindExpression(f.To);
            var step = f.Step is null ? null : BindExpression(f.Step);
            foreach (var bound in new[] { from, to, step })
                if (bound is not null && !bound.Type.IsNumeric && bound.Type.Kind != TypeKind.Any && bound.Type.Kind != TypeKind.Na)
                    Error(f, $"the bounds of a for loop must be numbers, not {bound.Type}");
            // The counter is int unless the start or the step is a float; a float end does not make it one. Measured
            // on the published corpus: with the end counted too, 36 scripts more fail on `src[k]` in
            // `for k = 0 to period - 1` (period float) and 6 on an int argument (`array.get(y, i)` in
            // `for i = 1 to length - 1`, a `table.cell` column).
            bool isFloat = from.Type.Kind == TypeKind.Float || step?.Type.Kind == TypeKind.Float;
            var counterType = f.CounterType is null ? (isFloat ? PineType.Float : PineType.Int) : ResolveType(f.CounterType);
            var saved = _scope;
            _scope = new Scope(saved);
            Declare(f.Counter, counterType, Qualifier.Series, SymbolKind.LoopCounter, f.CounterMode, f);
            var value = BindLoopBody(f, f.Body, valueUsed, Max(from.Qualifier, Max(to.Qualifier, step?.Qualifier ?? Qualifier.Const)));
            _scope = saved;
            return value;
        }

        private ExpressionInfo BindForIn(ForInExpression f, bool valueUsed)
        {
            var iterable = BindExpression(f.Iterable);
            var t = iterable.Type;
            var targets = new List<PineType>();
            switch (t.Kind)
            {
                case TypeKind.Array:
                    if (f.Targets.Count == 2)
                        targets.Add(PineType.Int);
                    targets.Add(t.Arguments[0]);
                    break;
                case TypeKind.Matrix:
                    if (f.Targets.Count == 2)
                        targets.Add(PineType.Int);
                    targets.Add(PineType.ArrayOf(t.Arguments[0]));
                    break;
                case TypeKind.Map:
                    targets.Add(t.Arguments[0]);
                    targets.Add(t.Arguments[1]);
                    break;
                case TypeKind.Any:
                    targets.AddRange(f.Targets.Select(_ => PineType.Any));
                    break;
                default:
                    Error(f.Iterable, $"a for...in loop needs an array, a matrix or a map, not {t}");
                    targets.AddRange(f.Targets.Select(_ => PineType.Any));
                    break;
            }
            if (targets.Count != f.Targets.Count)
            {
                Error(f, $"a for...in loop over {t} needs {targets.Count} loop variable(s)");
                targets = f.Targets.Select(_ => PineType.Any).ToList();
            }
            var saved = _scope;
            _scope = new Scope(saved);
            for (int i = 0; i < f.Targets.Count; i++)
            {
                var type = i == f.Targets.Count - 1 && f.CounterType is not null ? ResolveType(f.CounterType) : targets[i];
                Declare(f.Targets[i], type, Qualifier.Series, SymbolKind.LoopCounter, f.CounterMode, f);
            }
            var value = BindLoopBody(f, f.Body, valueUsed, iterable.Qualifier);
            _scope = saved;
            return value;
        }

        private ExpressionInfo BindWhile(WhileExpression w, bool valueUsed)
        {
            var condition = BindExpression(w.Condition);
            CheckCondition(condition, w.Condition);
            return BindLoopBody(w, w.Body, valueUsed, condition.Qualifier);
        }

        private ExpressionInfo BindSwitch(SwitchExpression s, bool valueUsed)
        {
            var subject = s.Subject is null ? null : BindExpression(s.Subject);
            var q = subject?.Qualifier ?? Qualifier.Const;
            var branches = new List<ExpressionInfo?>();
            foreach (var c in s.Cases)
            {
                if (c.Pattern is not null)
                {
                    var pattern = BindExpression(c.Pattern);
                    q = Max(q, pattern.Qualifier);
                    if (subject is not null)
                    {
                        if (CommonType(subject.Type, pattern.Type) is null)
                            Error(c.Pattern, $"a case of type {pattern.Type} cannot match a switch on {subject.Type}");
                    }
                    else
                        CheckCondition(pattern, c.Pattern);
                }
                var savedContext = _context;
                _context = Max(savedContext, q);
                branches.Add(BindBlock(c.Body, valueUsed));
                _context = savedContext;
            }
            return BranchValue(s, q, branches, valueUsed);
        }

        private ExpressionInfo BindOnce(OnceExpression o, bool valueUsed)
        {
            if (o.Condition is not null)
                CheckCondition(BindExpression(o.Condition), o.Condition);
            var value = BindBlock(o.Body, valueUsed);
            return value is null ? new ExpressionInfo(PineType.Void, Qualifier.Series) : new ExpressionInfo(value.Type, Qualifier.Series);
        }

        // ---------------------------------------------------------------------------------------------------------
        // Calls

        private sealed record BoundArgument(string? Name, ExpressionInfo Info, SyntaxNode Node);

        private ExpressionInfo BindCall(CallExpression c)
        {
            // The upgraded calls of older scripts were checked as written (LegacyUpgrader).
            if (_version >= 5 && c.Misplaced is { } misplaced)
                Error(misplaced, CallExpression.MisplacedMessage);
            var typeArguments = c.TypeArguments.Select(ResolveType).ToList();
            var args = c.Arguments.Select(a => new BoundArgument(a.Name, BindExpression(a.Value), a)).ToList();
            switch (c.Callee)
            {
                case NameExpression n:
                {
                    // User functions overload a built-in of the same name without hiding it: a published script
                    // declares `nz(string _src, string _replacement)` and still calls `nz(this.execution, _autoplay)`
                    // with bools. So does a linked library's function, known by its linked name (ScriptNode.
                    // LibraryBuiltinNames): a published library declares that `nz` and calls the built-in with bools.
                    string builtinName = _script.LibraryBuiltinNames.TryGetValue(n.Name, out var hidden) ? hidden : n.Name;
                    bool builtinToo = _catalog.HasFunction(builtinName);
                    if (_functions.TryGetValue(n.Name, out var user) && Visible(user) is { Count: > 0 } visible
                        && CallUser(c, n.Name, visible, args, report: !builtinToo) is { } called)
                        return called;
                    if (builtinToo)
                        return CallBuiltin(c, builtinName, args, typeArguments)!;
                    if (_libraries.Contains(n.Name))
                        return ExpressionInfo.Any;
                    if (_types.ContainsKey(n.Name))
                        return Error(c, $"'{n.Name}' is a type; its constructor is {n.Name}.new()");
                    return Error(c, $"could not find function '{n.Name}'");
                }
                case MemberAccessExpression m:
                {
                    string? path = DottedPath(m);
                    // As for variables, a built-in function wins over a variable named like its namespace
                    // (`str.split(str, " - ")` with a string variable `str`).
                    if (path is not null && _catalog.HasFunction(path) && !_libraries.Contains(Root(path)) && !_types.ContainsKey(Root(path)))
                        return CallBuiltin(c, path, args, typeArguments)!;
                    // So does a library function over a variable named like the library's alias: a published script
                    // imports `TradingPortfolio/1 as portfolio`, declares `var float[] portfolio = portfolio.init()`
                    // and calls `portfolio.set_balance(portfolio, ...)`.
                    if (path is not null && _libraries.Contains(Root(path)))
                        return ExpressionInfo.Any;
                    // A user type's constructor wins over a variable of the same name: a published script keeps a
                    // `var lab = array.new<lab>()` and calls `lab.unshift(lab.new(...))`.
                    if (m.Target is NameExpression typeName && _types.TryGetValue(typeName.Name, out var named)
                        && (m.Member == "new" || m.Member == "copy" && args.Count == 1))
                        return CallTypeMember(c, named, m.Member, args);
                    if (path is not null && !StartsAtValue(path))
                    {
                        string root = Root(path);
                        if (_libraries.Contains(root))
                            return ExpressionInfo.Any;
                        if (_types.TryGetValue(root, out var udt) && m.Target is NameExpression)
                            return CallTypeMember(c, udt, m.Member, args);
                        if (_types.ContainsKey(path) || _enums.ContainsKey(root))
                            return Error(c, $"'{path}' is not a function");
                        if (_catalog.IsNamespace(Root(path)) && !_catalog.TryGetVariable(DottedPath(m.Target)!, out _))
                            return Error(c, $"could not find function '{path}'");
                    }
                    var receiver = BindExpression(m.Target);
                    var withReceiver = new List<BoundArgument> { new BoundArgument(null, receiver, m.Target) };
                    withReceiver.AddRange(args);
                    string? ns = receiver.Type.Kind == TypeKind.Any ? null : MethodNamespace(receiver.Type);
                    bool builtinMethod = ns is not null && _catalog.IsMethod(ns + "." + m.Member);
                    if (_methods.TryGetValue(m.Member, out var methods))
                    {
                        if (m.Target is NameExpression { Name: "box" or "color" or "label" or "line" or "linefill" or "table" } holder)
                            return Error(c, $"a method cannot be called on '{holder.Name}', which also names a namespace");
                        var applicable = Visible(methods).Where(f => f.ParameterTypes.Count > 0 && f.ParameterTypes[0] is PineType t0 && Accepts(t0, receiver.Type, null)).ToList();
                        // A user method that does not take these arguments leaves the call to the built-in method of
                        // the same name (a published script declares `method push(array<ZigzagObject> arr, val,
                        // maxItems)` and calls `this.drawings.push(obj)`), and on a receiver of unknown type (an
                        // imported library's object: `zigZag.update()`) to that type's own method.
                        bool fallback = builtinMethod || receiver.Type.Kind == TypeKind.Any;
                        if (applicable.Count > 0 && CallUser(c, m.Member, applicable, withReceiver, report: !fallback) is { } user)
                            return user;
                    }
                    if (receiver.Type.Kind == TypeKind.Any)
                        return ExpressionInfo.Any;
                    // Every object of a user type has the method copy() (published: `sr.state.copy()`).
                    if (receiver.Type.Kind == TypeKind.Udt && m.Member == "copy" && args.Count == 0)
                        return new ExpressionInfo(receiver.Type, Qualifier.Series, receiver.Type.Udt);
                    // An imported library may export the method, also one named like a built-in method with other
                    // parameters (`x.float().equal(0)`, `_closeDv.dvs()`, and `positiveStDevs.push(stdevSrc,
                    // stdevLength)` with HeWhoMustNotBeNamed/arraymethods imported, in published scripts); its
                    // signature is unknown until imports are supported.
                    if (builtinMethod && CallBuiltin(c, ns + "." + m.Member, withReceiver, typeArguments, report: _libraries.Count == 0) is { } builtin)
                        return builtin;
                    if (_libraries.Count > 0)
                        return ExpressionInfo.Any;
                    return Error(c, $"could not find method '{m.Member}' for a value of type {receiver.Type}");
                }
                default:
                    BindExpression(c.Callee);
                    return Error(c, "only functions can be called");
            }
        }

        /// <summary>The user functions a call in the current body can reach: all at global level, inside a function
        /// only those declared before it (so never itself).</summary>
        private List<UserFunction> Visible(List<UserFunction> functions) =>
            _currentInstance is null ? functions : functions.Where(f => f.Order < _currentInstance.Function.Order).ToList();

        private static string? MethodNamespace(PineType t) => t.Kind switch
        {
            TypeKind.Array => "array",
            TypeKind.Matrix => "matrix",
            TypeKind.Map => "map",
            TypeKind.Named => t.Name,
            _ => null,
        };

        /// <summary>`T.new(...)` (fields in order, all optional), `T.copy(object)`, or a method called on the type.</summary>
        private ExpressionInfo CallTypeMember(CallExpression c, UserType udt, string member, List<BoundArgument> args)
        {
            var type = PineType.Of(udt);
            if (member == "new")
            {
                int position = 0;
                foreach (var arg in args)
                {
                    UserField? field;
                    if (arg.Name is null)
                        field = position < udt.Fields.Count ? udt.Fields[position++] : null;
                    else
                        field = udt.Field(arg.Name);
                    if (field is null)
                        return Error(arg.Node, arg.Name is null ? $"{udt.Name}.new() has {udt.Fields.Count} fields" : $"'{udt.Name}' has no field '{arg.Name}'");
                    if (!Accepts(field.Type, arg.Info.Type, null))
                        return Error(arg.Node, $"the field '{udt.Name}.{field.Name}' has type {field.Type}, not {arg.Info.Type}");
                }
                return new ExpressionInfo(type, Qualifier.Series, udt);
            }
            if (member == "copy")
            {
                if (args.Count != 1 || !Accepts(type, args[0].Info.Type, null))
                    return Error(c, $"{udt.Name}.copy() takes one {udt.Name}");
                return new ExpressionInfo(type, Qualifier.Series, udt);
            }
            if (_methods.TryGetValue(member, out var methods) && Visible(methods) is { Count: > 0 } visibleMethods)
                return CallUser(c, member, visibleMethods, args)!;
            return Error(c, $"'{udt.Name}' has no function '{member}'");
        }

        // --- built-in calls --------------------------------------------------------------------------------------

        /// <summary>What TradingView does not take in a call although the catalog's parameters fit; null when nothing is wrong.
        /// Measured, Tealstreet/tealscript-oracle: the first two in v5, the source in both versions, na() of a bool in v6.</summary>
        private string? Refused(CallExpression c, string name, List<BoundArgument> args)
        {
            if (!ReferenceEquals(_scope, _global) && s_globalCalls.Contains(name))
                return $"{name}() cannot be called in a local block";
            if (name == "input")
            {
                // minval, maxval, step, options, confirm and type are parameters of input() up to v4; v6 takes a seventh value
                if (args.Count > (_version >= 6 ? 7 : 6) || args.Any(a => a.Name is "minval" or "maxval" or "step" or "options" or "confirm" or "type"))
                    return "input() takes defval, title, tooltip, inline, group and display; input.int(), input.float() and the others take more";
                if (args.Count > 0 && args[0].Info is { Qualifier: Qualifier.Series, Type.Kind: not TypeKind.Any } && args[0].Info.Target is not string)
                    return "the default of input() must be a constant or a built-in source";
            }
            if (_version >= 6 && name is "na" && args.Count == 1 && args[0].Info.Type.Kind == TypeKind.Bool)
                return "a bool is never na in v6";
            return null;
        }

        // User Manual v6, "Conditional structures": "not callable from within the local blocks"; "Cannot use ... in local scope"
        // there for plot() and strategy.risk.* (folknor/pine-tools, investigations INV035 and INV054) and alertcondition().
        private static readonly HashSet<string> s_globalCalls = new HashSet<string>(StringComparer.Ordinal)
        {
            "alertcondition", "barcolor", "bgcolor", "fill", "hline", "plot", "plotarrow", "plotbar", "plotcandle", "plotchar", "plotshape",
            "strategy.risk.allow_entry_in", "strategy.risk.max_cons_loss_days", "strategy.risk.max_drawdown",
            "strategy.risk.max_intraday_filled_orders", "strategy.risk.max_intraday_loss", "strategy.risk.max_position_size",
        };

        /// <summary>Calls the cheapest overload that takes the arguments; when none does, reports it (or, with
        /// `report: false`, returns null).</summary>
        private ExpressionInfo? CallBuiltin(CallExpression c, string name, List<BoundArgument> args, List<PineType> typeArguments, bool report = true)
        {
            var overloads = _catalog.Functions(name, _version, _dynamicRequests);
            if (overloads.Count == 0 || name == "request.footprint" && _version < 6)
                return Error(c, $"'{name}' does not exist in Pine v{_version}");
            if (_script.UpgradedFrom is null && Refused(c, name, args) is { } message)
                return Error(c, message);
            if (name == "str.tostring" && args.Count > 0 && args[0].Info.Type is { Kind: TypeKind.Named or TypeKind.Color } given)
                return Error(c, $"str.tostring() does not take a {given}");
            ExpressionInfo? best = null;
            int bestCost = int.MaxValue;
            string? reason = null;
            foreach (var overload in overloads)
            {
                var result = TryMatch(overload, args, typeArguments, out int cost, out string? why);
                if (result is null)
                {
                    reason ??= why;
                    continue;
                }
                if (cost < bestCost)
                {
                    best = result;
                    bestCost = cost;
                }
            }
            if (best is null)
            {
                if (!report)
                    return null;
                string shown = string.Join(", ", args.Select(a => (a.Name is null ? "" : a.Name + "=") + a.Info));
                return Error(c, overloads.Count == 1
                    ? $"cannot call '{name}' with ({shown}): {reason}"
                    : $"no overload of '{name}' takes ({shown}); first mismatch: {reason}");
            }
            // reference v6, request.footprint() (read 10.12.2026): "A single script cannot include more than one
            // request.footprint() call." Counted by call site, as a function body is bound once per instance.
            if (name == "request.footprint" && _footprintCalls.Add(c) && _footprintCalls.Count > 1)
                return Error(c, "a script cannot include more than one request.footprint() call");
            return best;
        }

        private ExpressionInfo? TryMatch(CatalogFunction f, List<BoundArgument> args, List<PineType> typeArguments, out int cost, out string? reason)
        {
            cost = 0;
            reason = null;
            var bindings = new Dictionary<string, PineType>(StringComparer.Ordinal);
            if (typeArguments.Count > 0)
            {
                if (typeArguments.Count != f.TypeParameters.Count)
                {
                    reason = $"'{f.Name}' takes {f.TypeParameters.Count} type argument(s)";
                    return null;
                }
                for (int i = 0; i < typeArguments.Count; i++)
                    bindings[f.TypeParameters[i]] = typeArguments[i];
            }

            var parameters = f.Parameters;
            var assigned = new List<BoundArgument>?[parameters.Count];
            int next = 0;
            foreach (var arg in args)
            {
                int index;
                if (arg.Name is null)
                {
                    if (next >= parameters.Count)
                    {
                        reason = $"too many arguments ({parameters.Count} parameters)";
                        return null;
                    }
                    index = next;
                    if (!parameters[next].Variadic)
                        next++;
                }
                else
                {
                    index = -1;
                    for (int i = 0; i < parameters.Count; i++)
                        if (parameters[i].Name == arg.Name)
                            index = i;
                    if (index < 0)
                    {
                        reason = $"no parameter named '{arg.Name}'";
                        return null;
                    }
                    // v5: a named argument given twice is accepted, as TradingView accepts it (published strategies pass
                    // default_qty_type twice); both values are checked.
                }
                if (_version >= 6 && assigned[index] is not null && !parameters[index].Variadic)
                {
                    reason = $"'{parameters[index].Name}' is given twice";
                    return null;
                }
                (assigned[index] ??= new List<BoundArgument>()).Add(arg);
            }
            for (int i = 0; i < parameters.Count; i++)
                // A function of variadic parameters alone takes one at least: array.from() stops with "Wrong number of args: 0"
                // (measured, Tealstreet tealscript-oracle v5).
                if (assigned[i] is null && !parameters[i].Optional && (!parameters[i].Variadic || i == 0))
                {
                    reason = $"the argument '{parameters[i].Name}' is missing";
                    return null;
                }

            var resultQualifier = Qualifier.Const;
            bool anyFloat = false;
            for (int i = 0; i < parameters.Count; i++)
            {
                if (assigned[i] is null)
                    continue;
                var p = parameters[i];
                foreach (var arg in assigned[i]!)
                {
                    var a = arg.Info;
                    if (!Accepts(p.Type.Type, a.Type, bindings, ref cost))
                    {
                        reason = $"'{p.Name}' expects {p.Type.Type}, got {a.Type}";
                        return null;
                    }
                    if (a.Type.Kind != TypeKind.Any && p.Type.Qualifier is Qualifier expected && a.Qualifier > expected)
                    {
                        reason = $"'{p.Name}' expects {Name(expected)} {p.Type.Type}, got {Name(a.Qualifier)} {a.Type}";
                        return null;
                    }
                    resultQualifier = Max(resultQualifier, a.Qualifier);
                    if (ContainsFloat(a.Type))
                        anyFloat = true;
                }
            }

            foreach (string t in f.ObjectParameters)
                if (bindings.TryGetValue(t, out var element) && element.Kind is not (TypeKind.Udt or TypeKind.Any or TypeKind.Na))
                {
                    reason = $"'{parameters[0].Name}' expects elements of a user-defined type, got {element}";
                    return null;
                }

            var type = Substitute(f.Return.Type, bindings, anyFloat);
            // v1-v3: `nz(s1[1])` of an `s1 = na` variable whose type is not known yet is na, so that the `?:` around
            // it takes the other branch's type and the assignment gives the variable its type (see NaDeclaration).
            if (_script.UpgradedFrom is <= 3 && f.Return.Type.Kind == TypeKind.TypeParameter && !bindings.ContainsKey(f.Return.Type.Name)
                && Enumerable.Range(0, parameters.Count).Any(i => parameters[i].Type.Type.Equals(f.Return.Type)
                    && assigned[i] is { } given && given.Any(a => a.Info.Type.Kind == TypeKind.Na)))
                type = PineType.Na;
            var qualifier = f.Return.Qualifier ?? resultQualifier;
            if ((f.Name == "input" || f.Name == "input.enum") && assigned[0] is { } defval)
            {
                var d = defval[0].Info;
                type = d.Type.Kind == TypeKind.Na ? PineType.Any : d.Type;
                qualifier = d.Qualifier == Qualifier.Series ? Qualifier.Series : Qualifier.Input;
            }
            // request.security_lower_tf of a tuple returns a tuple of arrays, one per element (reference); of an
            // expression of unknown type (an imported library's function) it may be either.
            if (f.Name == "request.security_lower_tf" && type.Kind == TypeKind.Array && type.Arguments[0].Kind == TypeKind.Any)
                type = PineType.Any;
            if (type.Kind == TypeKind.Array && type.Arguments[0].Kind == TypeKind.Tuple)
                type = PineType.TupleOf(type.Arguments[0].Elements.Select(e => new QualifiedType(Qualifier.Series, PineType.ArrayOf(e.Type))).ToList());
            if (type.Kind == TypeKind.Tuple && qualifier == Qualifier.Series)
                type = PineType.TupleOf(type.Elements.Select(e => new QualifiedType(Qualifier.Series, e.Type)).ToList());
            return new ExpressionInfo(type, qualifier, f);
        }

        private static bool ContainsFloat(PineType t) =>
            t.Kind == TypeKind.Float || t.Arguments.Any(ContainsFloat) || t.Elements.Any(e => ContainsFloat(e.Type));

        /// <summary>Replaces type parameters by their bindings (unbound: any); a union result becomes int or float.</summary>
        private static PineType Substitute(PineType t, Dictionary<string, PineType> bindings, bool anyFloat)
        {
            switch (t.Kind)
            {
                case TypeKind.TypeParameter:
                    return bindings.TryGetValue(t.Name, out var bound) && bound.Kind != TypeKind.Na ? bound : PineType.Any;
                case TypeKind.Array:
                    return PineType.ArrayOf(Substitute(t.Arguments[0], bindings, anyFloat));
                case TypeKind.Matrix:
                    return PineType.MatrixOf(Substitute(t.Arguments[0], bindings, anyFloat));
                case TypeKind.Map:
                    return PineType.MapOf(Substitute(t.Arguments[0], bindings, anyFloat), Substitute(t.Arguments[1], bindings, anyFloat));
                case TypeKind.Tuple:
                    return PineType.TupleOf(t.Elements.Select(e => new QualifiedType(e.Qualifier, Substitute(e.Type, bindings, anyFloat))).ToList());
                case TypeKind.Union:
                    if (t.Arguments.All(a => a.IsNumeric))
                        return anyFloat ? PineType.Float : PineType.Int;
                    return PineType.Any;
                default:
                    return t;
            }
        }

        // --- type compatibility ----------------------------------------------------------------------------------

        private bool Accepts(PineType expected, PineType actual, Dictionary<string, PineType>? bindings)
        {
            int cost = 0;
            return Accepts(expected, actual, bindings, ref cost);
        }

        /// <summary>True when a value of type `actual` may be passed or assigned where `expected` is required: equal
        /// types, int where float is expected, na anywhere, `any` on either side, a numeric value as a bool in v5,
        /// a named subtype; type parameters bind on first use. `cost` counts the conversions.</summary>
        private bool Accepts(PineType expected, PineType actual, Dictionary<string, PineType>? bindings, ref int cost)
        {
            if (actual.Kind == TypeKind.Any || expected.Kind == TypeKind.Any)
            {
                cost++;
                return true;
            }
            if (actual.Kind == TypeKind.Na)
                return expected.Kind != TypeKind.Void;
            switch (expected.Kind)
            {
                case TypeKind.TypeParameter:
                    if (bindings is null)
                        return true;
                    if (!bindings.TryGetValue(expected.Name, out var bound) || bound.Kind == TypeKind.Na)
                    {
                        bindings[expected.Name] = actual;
                        return true;
                    }
                    if (Accepts(bound, actual, null, ref cost))
                        return true;
                    if (bound.Kind == TypeKind.Int && actual.Kind == TypeKind.Float)
                    {
                        bindings[expected.Name] = PineType.Float;
                        return true;
                    }
                    return false;
                case TypeKind.Union:
                    foreach (var alternative in expected.Arguments)
                    {
                        int c = 0;
                        if (Accepts(alternative, actual, bindings, ref c))
                        {
                            cost += c;
                            return true;
                        }
                    }
                    return false;
                case TypeKind.Float:
                    if (actual.Kind == TypeKind.Int)
                    {
                        cost++;
                        return true;
                    }
                    return actual.Kind == TypeKind.Float;
                case TypeKind.Bool:
                    // A number taken as a bool costs more than an int taken as a float: TradingView's v5 release notes
                    // overload `mult(float x1, float x2)` and `mult(bool x1, bool x2)` and plot `mult(7, 4)` as a
                    // number, the float overload.
                    if (_version <= 5 && actual.IsNumeric)
                    {
                        cost += 2;
                        return true;
                    }
                    return actual.Kind == TypeKind.Bool;
                case TypeKind.Array:
                case TypeKind.Matrix:
                case TypeKind.Map:
                    if (actual.Kind != expected.Kind)
                        return false;
                    for (int i = 0; i < expected.Arguments.Count; i++)
                        if (!AcceptsElement(expected.Arguments[i], actual.Arguments[i], bindings, ref cost))
                            return false;
                    return true;
                case TypeKind.Named:
                    return actual.Kind == TypeKind.Named && _catalog.IsSubtype(actual.Name, expected.Name);
                case TypeKind.Tuple:
                    if (actual.Kind != TypeKind.Tuple || actual.Elements.Count != expected.Elements.Count)
                        return false;
                    for (int i = 0; i < expected.Elements.Count; i++)
                        if (!Accepts(expected.Elements[i].Type, actual.Elements[i].Type, bindings, ref cost))
                            return false;
                    return true;
                default:
                    return expected.Equals(actual);
            }
        }

        /// <summary>Element types of arrays, matrices and maps must match, except that an array of int is accepted
        /// where an array of float is expected (6 published scripts pass `array<int>` to a `float[]` parameter of their
        /// own functions), and in v5 numbers as bools; a type parameter binds, a union takes any of its members.</summary>
        private bool AcceptsElement(PineType expected, PineType actual, Dictionary<string, PineType>? bindings, ref int cost)
        {
            if (expected.Kind == TypeKind.Any || actual.Kind == TypeKind.Any)
                return true;
            if (expected.Kind == TypeKind.Float && actual.Kind == TypeKind.Int)
            {
                cost++;
                return true;
            }
            // v5 takes numbers as bools here too: a published script passes `array.new_float(7)` to an `array<bool>`
            // field of its type's constructor.
            if (_version <= 5 && expected.Kind == TypeKind.Bool && actual.IsNumeric)
            {
                cost += 2;
                return true;
            }
            if (expected.Kind == TypeKind.TypeParameter)
            {
                if (bindings is null)
                    return true;
                if (!bindings.TryGetValue(expected.Name, out var bound) || bound.Kind == TypeKind.Na)
                {
                    bindings[expected.Name] = actual;
                    return true;
                }
                // `matrix.add_row(floatMatrix, i, array.from(1, 2, 3))` in a published script: int elements widen too.
                return bound.Equals(actual) || bound.Kind == TypeKind.Float && actual.Kind == TypeKind.Int;
            }
            if (expected.Kind == TypeKind.Union)
            {
                foreach (var alternative in expected.Arguments)
                    if (AcceptsElement(alternative, actual, bindings, ref cost))
                        return true;
                return false;
            }
            if (expected.Kind is TypeKind.Array or TypeKind.Matrix or TypeKind.Map)
                return Accepts(expected, actual, bindings, ref cost);
            if (expected.Kind == TypeKind.Named)
                return actual.Kind == TypeKind.Named && _catalog.IsSubtype(actual.Name, expected.Name);
            return expected.Equals(actual);
        }

        // --- user function calls ---------------------------------------------------------------------------------

        /// <summary>Calls the candidate that takes the arguments with the fewest conversions (the latest declared
        /// on a tie, but the first declared when an argument is a bare `na`: PyneSys measured on TradingView that `f(na)`
        /// answers from whichever of `f(float)` and `f(int)` comes first, PyneCore t12_dispatch test_073); when none does, reports it (or, with `report: false`, returns null for the caller to try
        /// something else). A published library overloads `history(int src, ...)`, `history(float src, ...)` and
        /// `history(bool src, ...)` and calls it with `volume`: the float overload, not the bool one v5 would also
        /// accept.</summary>
        private ExpressionInfo? CallUser(CallExpression c, string name, List<UserFunction> candidates, List<BoundArgument> args, bool report = true)
        {
            string? reason = null;
            UserFunction? best = null;
            List<QualifiedType>? bestParameters = null;
            int bestCost = int.MaxValue;
            foreach (var function in candidates)
            {
                var parameters = function.Definition.Parameters;
                var assigned = new BoundArgument?[parameters.Count];
                int next = 0;
                bool ok = true;
                foreach (var arg in args)
                {
                    int index = arg.Name is null ? next++ : parameters.FindIndex(p => p.Name == arg.Name);
                    if (index < 0 || index >= parameters.Count || assigned[index] is not null)
                    {
                        reason = arg.Name is null ? $"'{name}' takes {parameters.Count} argument(s)" : $"'{name}' has no parameter '{arg.Name}'";
                        ok = false;
                        break;
                    }
                    assigned[index] = arg;
                }
                if (!ok)
                    continue;
                var instanceParameters = new List<QualifiedType>();
                int cost = 0;
                for (int i = 0; i < parameters.Count && ok; i++)
                {
                    var declared = function.ParameterTypes[i];
                    var p = parameters[i];
                    ExpressionInfo? value = assigned[i]?.Info;
                    if (value is null)
                    {
                        if (p.Default is null)
                        {
                            reason = $"the argument '{p.Name}' of '{name}' is missing";
                            ok = false;
                            break;
                        }
                        value = _globalTable[p.Default] ?? ExpressionInfo.Any;
                    }
                    if (declared is not null && !Accepts(declared, value.Type, null, ref cost))
                    {
                        reason = $"'{p.Name}' of '{name}' expects {declared}, got {value.Type}";
                        ok = false;
                        break;
                    }
                    // measured there, "parameter" 35: `f(bool x)` called with na, in v6
                    if (_script.VersionOf(function.Definition) >= 6 && declared?.Kind == TypeKind.Bool && value.Type.Kind == TypeKind.Na)
                    {
                        reason = $"'{p.Name}' of '{name}' expects bool, got na";
                        ok = false;
                        break;
                    }
                    var written = p.Qualifier == TypeQualifier.None ? (Qualifier?)null : ToQualifier(p.Qualifier);
                    // The qualifier keyword of an array, matrix or map parameter does not limit the argument: a
                    // published script passes `d = matrix.new<float>(5, 5, close[1])` to `simple matrix<float>`; a label is
                    // passed to `const label` (measured there, "parameter" 35).
                    if (written is Qualifier w && value.Type.Kind != TypeKind.Any && !IsObjectId(value.Type) && value.Qualifier > w)
                    {
                        reason = $"'{p.Name}' of '{name}' expects {Name(w)}, got {Name(value.Qualifier)}";
                        ok = false;
                        break;
                    }
                    // Overloads that differ in qualifiers only: the tightest wins (a published library declares
                    // `extract_first_symbol(simple string symbol, ...)` and `(series string symbol, ...)`, and passes
                    // the simple result on to a `simple string` parameter).
                    if (written is Qualifier tight && value.Type.Kind != TypeKind.Any && !IsObjectId(value.Type))
                        cost += (int)tight - (int)value.Qualifier;
                    var type = declared ?? (value.Type.Kind == TypeKind.Na ? PineType.Any : value.Type);
                    instanceParameters.Add(new QualifiedType(written ?? value.Qualifier, type));
                }
                // The candidates come latest declared first.
                if (!ok || cost > bestCost || cost == bestCost && !args.Any(a => a.Info.Type.Kind == TypeKind.Na))
                    continue;
                best = function;
                bestParameters = instanceParameters;
                bestCost = cost;
            }
            if (best is null)
                return report ? Error(c, reason ?? $"cannot call '{name}'") : null;
            var instance = Instantiate(best, bestParameters!);
            if (instance is null)
                return Error(c, $"'{name}' calls itself; Pine functions cannot be recursive");
            if (!_statementCalls.Contains(c))
                _calledForValue.Add(instance.Table);
            return new ExpressionInfo(instance.Result.Type, instance.Result.Qualifier ?? Qualifier.Series, instance);
        }

        /// <summary>v6: a collection of floats does not take one of ints (measured, Tealstreet/tealscript-oracle: `:=` of arrays and
        /// maps, the declaration of a matrix); v5 takes it.</summary>
        private bool Widens(PineType to, PineType from) => _version >= 6 && IsCollection(to) && to.Kind == from.Kind
            && to.Arguments.Zip(from.Arguments).Any(a => a.First.Kind == TypeKind.Float && a.Second.Kind == TypeKind.Int);

        private static bool IsObjectId(PineType t) => t.Kind == TypeKind.Named || IsCollection(t);

        private static bool IsCollection(PineType t) => t.Kind is TypeKind.Array or TypeKind.Matrix or TypeKind.Map;

        /// <summary>The instance of a user function for the given parameter types, bound on first use; null when the
        /// function is being bound (a recursive call).</summary>
        private FunctionInstance? Instantiate(UserFunction function, List<QualifiedType> parameters)
        {
            string key = string.Join(",", parameters);
            var existing = function.Instances.FirstOrDefault(i => i.Key == key);
            if (existing is not null)
                return existing.IsBinding ? null : existing;

            // a library's method has passed where the library was published
            if (function.Definition is { IsMethod: true, SourceFile: null } method && !ScriptRules.UsesReceiver(method))
                Error(method, ScriptRules.UnusedReceiver(method));
            var instance = new FunctionInstance { Function = function, Parameters = parameters };
            function.Instances.Add(instance);
            _instances.Add(instance);

            var savedScope = _scope;
            var savedTable = _table;
            var savedLoops = _loops;
            var savedContext = _context;
            var savedInstance = _currentInstance;
            int savedVersion = _version;
            _version = _script.VersionOf(function.Definition);
            _scope = new Scope(_global, isFunction: true, visibleGlobals: function.VisibleGlobals);
            _table = instance.Table;
            _loops = new List<SyntaxNode>();
            _context = Qualifier.Const;
            _currentInstance = instance;
            instance.IsBinding = true;
            try
            {
                var definition = function.Definition;
                for (int i = 0; i < definition.Parameters.Count; i++)
                    Declare(definition.Parameters[i].Name, parameters[i].Type, parameters[i].Qualifier ?? Qualifier.Series, SymbolKind.Parameter, DeclarationMode.None, definition.Parameters[i]);
                NoteReturned(definition.Body);
                var value = BindBlock(definition.Body, valueUsed: false);
                instance.Result = value is null ? new QualifiedType(Qualifier.Series, PineType.Void) : value.QualifiedType;
            }
            finally
            {
                instance.IsBinding = false;
                _scope = savedScope;
                _table = savedTable;
                _loops = savedLoops;
                _context = savedContext;
                _currentInstance = savedInstance;
                _version = savedVersion;
            }
            return instance;
        }
    }
}
