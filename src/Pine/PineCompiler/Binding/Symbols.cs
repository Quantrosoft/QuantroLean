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
using QuantroLean.Pine.Syntax;

namespace QuantroLean.Pine.Binding
{
    public enum DiagnosticSeverity
    {
        /// <summary>The script is wrong: TradingView would not compile it either.</summary>
        Error,
        /// <summary>The script may be right but uses something this compiler does not support yet (a v1-v4 construct
        /// the upgrade cannot carry over, a library that was not found, a construct TradingView's handling of which is not measured).</summary>
        Unsupported,
        /// <summary>The script compiles and runs, but rests on something not verified: a library source whose version
        /// is not known to be the imported one.</summary>
        Warning,
    }

    /// <summary>A finding of the binder with its location; printed as <c>file(line,column): error: message</c>.</summary>
    public sealed class PineDiagnostic
    {
        public required string File { get; init; }
        public int Line { get; init; }
        public int Column { get; init; }
        public DiagnosticSeverity Severity { get; init; }
        public required string Message { get; init; }

        public override string ToString() =>
            $"{File}({Line},{Column}): {Severity switch { DiagnosticSeverity.Error => "error", DiagnosticSeverity.Warning => "warning", _ => "unsupported" }}: {Message}";
    }

    public enum SymbolKind { Variable, Parameter, LoopCounter }

    /// <summary>A declared name: a variable, a function parameter or a loop counter.</summary>
    public sealed class VariableSymbol
    {
        public required string Name { get; init; }
        public SymbolKind Kind { get; init; }
        public DeclarationMode Mode { get; init; }
        public required PineType Type { get; init; }
        /// <summary>The qualifier of the value the variable holds at the point being bound: a reassignment raises it
        /// for the reads after it (see <see cref="Binder"/>).</summary>
        public Qualifier Qualifier { get; internal set; }
        public bool IsGlobal { get; init; }
        /// <summary>How many loops enclose the declaration (within its function).</summary>
        public int LoopDepth { get; init; }
        /// <summary>Position among the global declarations (1-based); a function sees only the globals declared before
        /// it.</summary>
        public int DeclarationOrder { get; init; }
        public required SyntaxNode Declaration { get; init; }

        public override string ToString() => $"{Name}: {Qualifier.ToString().ToLowerInvariant()} {Type}";
    }

    /// <summary>What the binder found for one expression: its type, its qualifier, and what it refers to (a
    /// <see cref="VariableSymbol"/>, a built-in variable name, a <see cref="Builtins.CatalogFunction"/>, a
    /// <see cref="FunctionInstance"/>, or a <see cref="UserType"/> for a constructor call).</summary>
    public sealed class ExpressionInfo
    {
        public PineType Type { get; }
        public Qualifier Qualifier { get; }
        public object? Target { get; }

        public ExpressionInfo(PineType type, Qualifier qualifier, object? target = null)
        {
            Type = type;
            Qualifier = qualifier;
            Target = target;
        }

        public static readonly ExpressionInfo Any = new ExpressionInfo(PineType.Any, Qualifier.Series);

        public QualifiedType QualifiedType => new QualifiedType(Qualifier, Type);

        public override string ToString() => QualifiedType.ToString();
    }

    /// <summary>The expression facts of one body: the global code, or one instance of a user function.</summary>
    public sealed class BindingTable
    {
        private readonly Dictionary<Expression, ExpressionInfo> _infos = new Dictionary<Expression, ExpressionInfo>(ReferenceEqualityComparer.Instance);

        public ExpressionInfo? this[Expression expression] => _infos.GetValueOrDefault(expression);

        internal void Set(Expression expression, ExpressionInfo info) => _infos[expression] = info;

        public int Count => _infos.Count;

        /// <summary>Every bound expression with its facts, in no particular order.</summary>
        public IEnumerable<KeyValuePair<Expression, ExpressionInfo>> All => _infos;

        public int AnyCount => _infos.Values.Count(i => i.Type.Kind == TypeKind.Any);

        private readonly Dictionary<SyntaxNode, List<VariableSymbol>> _declared = new Dictionary<SyntaxNode, List<VariableSymbol>>(ReferenceEqualityComparer.Instance);

        /// <summary>The symbols a declaration (a <see cref="VariableDeclaration"/>, a <see cref="Parameter"/>, a loop)
        /// declared in this body.</summary>
        public IReadOnlyList<VariableSymbol> Declared(SyntaxNode declaration) =>
            _declared.TryGetValue(declaration, out var list) ? list : Array.Empty<VariableSymbol>();

        internal void Declare(SyntaxNode declaration, VariableSymbol symbol)
        {
            if (!_declared.TryGetValue(declaration, out var list))
                _declared[declaration] = list = new List<VariableSymbol>();
            list.Add(symbol);
        }
    }

    /// <summary>A user function or method (`f(x) =>`, `method m(T self) =>`).</summary>
    public sealed class UserFunction
    {
        public required FunctionDefinition Definition { get; init; }
        public string Name => Definition.Name;
        /// <summary>The declared parameter types (null = untyped: the type of the argument).</summary>
        public required IReadOnlyList<PineType?> ParameterTypes { get; init; }
        /// <summary>The global declarations visible in the body: those declared before the function.</summary>
        public int VisibleGlobals { get; init; }
        /// <summary>Position among the user functions (1-based); a body sees only the functions declared before its
        /// own, not itself (a method `get` calling `m.get(k)` reaches the built-in map.get).</summary>
        public int Order { get; init; }
        public List<FunctionInstance> Instances { get; } = new List<FunctionInstance>();
    }

    /// <summary>
    /// A user function bound for one combination of argument types and qualifiers. Pine functions are generic in
    /// their untyped parameters, so a function called with an int and with a float has two instances, each with its
    /// own expression facts and result; the code generator emits one method per instance.
    /// </summary>
    public sealed class FunctionInstance
    {
        public required UserFunction Function { get; init; }
        public required IReadOnlyList<QualifiedType> Parameters { get; init; }
        public QualifiedType Result { get; internal set; } = new QualifiedType(Qualifier.Series, PineType.Any);
        public BindingTable Table { get; } = new BindingTable();
        /// <summary>The state one call site of this instance owns (empty: the instance holds no state, and its calls
        /// own none).</summary>
        public StateLayout State { get; internal set; } = StateLayout.Empty;
        public bool HoldsState => !State.IsEmpty;
        internal bool IsBinding { get; set; }
        internal string Key => string.Join(",", Parameters);
    }

    /// <summary>A block scope; a function scope limits which globals its body sees.</summary>
    internal sealed class Scope
    {
        public Scope? Parent { get; }
        public bool IsFunction { get; }
        public int VisibleGlobals { get; }
        public Dictionary<string, VariableSymbol> Symbols { get; } = new Dictionary<string, VariableSymbol>(StringComparer.Ordinal);

        public Scope(Scope? parent, bool isFunction = false, int visibleGlobals = int.MaxValue)
        {
            Parent = parent;
            IsFunction = isFunction;
            VisibleGlobals = visibleGlobals;
        }

        public VariableSymbol? Lookup(string name)
        {
            int limit = int.MaxValue;
            for (var scope = this; scope != null; scope = scope.Parent)
            {
                if (scope.Symbols.TryGetValue(name, out var symbol))
                    return symbol.IsGlobal && symbol.DeclarationOrder > limit ? null : symbol;
                if (scope.IsFunction)
                    limit = Math.Min(limit, scope.VisibleGlobals);
            }
            return null;
        }
    }

    /// <summary>The binder's result: the syntax tree with the facts of every expression, per body.</summary>
    public sealed class BoundScript
    {
        public required ScriptNode Syntax { get; init; }
        public int Version { get; init; }
        public required IReadOnlyList<PineDiagnostic> Diagnostics { get; init; }
        public required BindingTable Global { get; init; }
        public required IReadOnlyList<FunctionInstance> Instances { get; init; }
        public required IReadOnlyDictionary<string, UserType> Types { get; init; }
        public required IReadOnlyDictionary<string, EnumType> Enums { get; init; }
        /// <summary>The state of the global code (with the history of every global variable and built-in series
        /// read with the history operator); each user function instance has its own (<see
        /// cref="FunctionInstance.State"/>).</summary>
        public StateLayout GlobalState { get; init; } = StateLayout.Empty;
        /// <summary>The script's inputs in source order: the parameters of a run.</summary>
        public IReadOnlyList<PineInput> Inputs { get; init; } = Array.Empty<PineInput>();
        /// <summary>The plan of the requested contexts (<see cref="RequestFlow"/>): per request.security() and
        /// request.security_lower_tf() call site the code its requested context runs; null when it was not analyzed.</summary>
        internal RequestFlow.Result? Requests { get; init; }
        /// <summary>The field each sort or binary search of objects compares, by call and the table of its body.</summary>
        internal IReadOnlyDictionary<(CallExpression, BindingTable), UserField> SortFields { get; init; } = new Dictionary<(CallExpression, BindingTable), UserField>();
        /// <summary>The variables some statement assigns a new value to (`:=`, `+=`, ...).</summary>
        internal IReadOnlySet<VariableSymbol> Reassigned { get; init; } = new HashSet<VariableSymbol>();

        public bool HasErrors => Diagnostics.Any(d => d.Severity == DiagnosticSeverity.Error);
        public bool IsSupported => Diagnostics.All(d => d.Severity != DiagnosticSeverity.Unsupported);

        /// <summary>Bound expressions in the global body and every instance.</summary>
        public int ExpressionCount => Global.Count + Instances.Sum(i => i.Table.Count);

        /// <summary>Bound expressions whose type is `any` (the catalog or an import could not say more).</summary>
        public int AnyCount => Global.AnyCount + Instances.Sum(i => i.Table.AnyCount);

        /// <summary>State slots of the global code and every instance, nested ones included.</summary>
        public int StateSlotCount => GlobalState.TotalCount + Instances.Sum(i => i.State.TotalCount);
    }
}
