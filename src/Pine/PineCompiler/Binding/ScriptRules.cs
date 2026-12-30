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

using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using QuantroLean.Pine.Syntax;

namespace QuantroLean.Pine.Binding
{
    /// <summary>
    /// [SCRIPT RULES] What TradingView does not compile although each part of it could be read: names it keeps for later, a
    /// parameter that is assigned, an exported method that does not use what it is called on, `x == na` in v6, the keyword `const` or
    /// `method` where it does not belong, a default value that is calculated, a tuple declared from `[a, b]` or with `var`, two
    /// functions with the same parameters, a literal out of its range. Checked on the script as it is written, before a v1-v4 script
    /// is rewritten and before the libraries are linked in; a library is published, so it has passed. Measured on TradingView in
    /// October 2026 (helenananaa/pine-compat-runtime, MIT, docs/evidence, "reserved" 33, "parameter" 35, "missing string" and
    /// "literal na" 37, "method" 38, "body" 46; Tealstreet/tealscript-oracle for the exported methods and from the default values
    /// on). A v5 method whose first parameter is only read into something nobody reads does not compile there either; that is not
    /// checked, nor is a wrapped line that is indented by a multiple of four (see the lexer).
    /// </summary>
    internal static class ScriptRules
    {
        // Free as the variable of a `for ... in` and, all but `in`, as a name of a tuple; free everywhere up to v4.
        private static readonly HashSet<string> s_reserved = new HashSet<string>(StringComparer.Ordinal)
        {
            "catch", "class", "do", "ellipse", "in", "is", "polygon", "range", "return", "struct", "text", "throw", "try",
        };

        private const string TupleValues = "the values of a tuple declaration come from a function, an `if` or a `switch`, not from `[...]`";

        // v6: the number a parameter takes when it is written as a literal: the function, the parameter, its place, the limits. A
        // value that is not one is an error when the script runs (`bars_back` of -501 and 5001) or none (the transparency of
        // color.new). v5 took more: a published script calls max_bars_back(close, 9999).
        private static readonly (string Function, string Parameter, int Index, double Low, double High)[] s_limits =
        {
            ("color.new", "transp", 1, 0, 100),
            ("indicator", "max_lines_count", -1, 1, 500),
            ("indicator", "max_polylines_count", -1, 1, 100),
            ("max_bars_back", "num", 1, 0, 5000),
            ("table.cell", "text_size", -1, 0, double.PositiveInfinity),
            ("table.cell_set_text_size", "text_size", 3, 0, double.PositiveInfinity),
            ("time", "bars_back", -1, -500, 5000),
        };

        /// <summary>False for a method that does not name its first parameter. TradingView does not compile a script that exports
        /// or calls one; one that is neither exported nor called compiles.</summary>
        public static bool UsesReceiver(FunctionDefinition method) => method.Parameters.Count == 0
            || SyntaxWalk.Descendants(method.Body).Any(n => n is NameExpression name && name.Name == method.Parameters[0].Name);

        public static string UnusedReceiver(FunctionDefinition method) =>
            $"the method '{method.Name}' does not use its first parameter '{method.Parameters[0].Name}'";

        /// <summary>A literal, also with a sign, or a name: what a parameter can have as its default value.</summary>
        private static bool IsPlain(Expression e) => e is LiteralExpression or NameExpression || Path(e) is not null
            || e is UnaryExpression { Operator: UnaryOperator.Minus or UnaryOperator.Plus, Operand: LiteralExpression };

        private static List<string>? Types(FunctionDefinition f, int version)
        {
            var parameters = version == 5 ? f.Parameters.Where(p => p.Default is null).ToList() : f.Parameters;
            return parameters.Count == 0 || parameters.Any(p => p.Type is null) ? null : parameters.Select(p => p.Qualifier + " " + p.Type).ToList();
        }

        private static string? Path(Expression e) => e switch
        {
            NameExpression n => n.Name,
            MemberAccessExpression m => Path(m.Target) is { } target ? target + "." + m.Member : null,
            _ => null,
        };

        private static Expression? Given(CallExpression c, string parameter, int index) =>
            c.Arguments.FirstOrDefault(a => a.Name == parameter)?.Value ?? c.Arguments.Where(a => a.Name is null).ElementAtOrDefault(index)?.Value;

        private static double? Number(Expression e) => e switch
        {
            LiteralExpression { Kind: LiteralKind.Int or LiteralKind.Float } n
                when double.TryParse(n.Text, NumberStyles.Float, CultureInfo.InvariantCulture, out double value) => value,
            UnaryExpression { Operator: UnaryOperator.Minus } u => -Number(u.Operand),
            _ => null,
        };

        public static void Check(ScriptNode script, List<PineDiagnostic> output)
        {
            int version = script.Version ?? 1;
            void Error(SyntaxNode node, string message) => output.Add(new PineDiagnostic
            {
                File = node.SourceFile ?? script.FileName, Line = node.Line, Column = node.Column, Severity = DiagnosticSeverity.Error, Message = message,
            });
            void Name(SyntaxNode node, string? name)
            {
                if (name is not null && s_reserved.Contains(name))
                    Error(node, $"'{name}' is a reserved word and cannot be a name");
            }

            if (version == 4)
                foreach (var d in script.Statements.SelectMany(SyntaxWalk.Descendants).OfType<VariableDeclaration>().Where(d => d.Initializer is TupleExpression))
                    Error(d, TupleValues);
            var functions = new Dictionary<string, List<List<string>>>(StringComparer.Ordinal);
            foreach (var statement in script.Statements)
                if (statement is FunctionDefinition f)
                {
                    if (version <= 4)
                    {
                        if (f.IsMethod)
                            Error(f, $"'method' is not a keyword of Pine v{version}");
                        if (f.Parameters.FirstOrDefault(p => p.Qualifier == TypeQualifier.Const) is { } constant)
                            Error(constant, $"'const' is not a keyword of Pine v{version}");
                        continue;
                    }
                    Name(f, f.Name);
                    foreach (var p in f.Parameters)
                    {
                        Name(p, p.Name);
                        if (f.IsExport && p.Qualifier == TypeQualifier.Const)
                            Error(p, $"the parameter '{p.Name}' of an exported function cannot be const");
                    }
                    foreach (var p in f.Parameters)
                        if (p.Default is not null && !IsPlain(p.Default))
                            Error(p, $"the default value of '{p.Name}' must be a literal or a built-in variable");
                    // Two of them cannot be told apart by a call; in v5 what a call may leave out does not count.
                    var types = Types(f, version);
                    if (types is not null && functions.TryGetValue(f.Name, out var others) && others.Any(o => o.SequenceEqual(types)))
                        Error(f, $"'{f.Name}' is declared twice with the same parameter types");
                    else if (types is not null)
                        (functions.TryGetValue(f.Name, out others) ? others : functions[f.Name] = new List<List<string>>()).Add(types);
                    var body = SyntaxWalk.Descendants(f.Body).ToList();
                    if (f.IsMethod && f.IsExport && !UsesReceiver(f))
                        Error(f, UnusedReceiver(f));
                    // a name declared again in the body is another variable
                    var declared = body.OfType<VariableDeclaration>().SelectMany(d => d.Names).Concat(body.OfType<ForToExpression>().Select(l => l.Counter))
                        .Concat(body.OfType<ForInExpression>().SelectMany(l => l.Targets)).ToHashSet(StringComparer.Ordinal);
                    foreach (var node in body)
                        if ((node is Reassignment r ? r.Target : node is CompoundAssignment c ? c.Target : null) is NameExpression target
                            && f.Parameters.Any(p => p.Name == target.Name) && !declared.Contains(target.Name))
                            Error(node, $"the parameter '{target.Name}' cannot be assigned");
                    Nodes(body);
                }
                else if (version >= 5)
                    switch (statement)
                    {
                        case TypeDefinition t:
                            Name(t, t.Name);
                            foreach (var field in t.Fields)
                                Name(field, field.Name);
                            break;
                        case ImportStatement i:
                            Name(i, i.Alias ?? i.Library);
                            break;
                        default:
                            Nodes(SyntaxWalk.Descendants(statement));
                            break;
                    }

            void Nodes(IEnumerable<SyntaxNode> nodes)
            {
                foreach (var node in nodes)
                    switch (node)
                    {
                        case VariableDeclaration { IsTuple: false } d:
                            Name(d, d.Names[0]);
                            if (version >= 6 && d.Qualifier == TypeQualifier.Const && d.Initializer is NameExpression { Name: "na" })
                                Error(d, $"the constant '{d.Names[0]}' cannot be na");
                            break;
                        case VariableDeclaration { Mode: not DeclarationMode.None } d:
                            Error(d, "a tuple cannot be declared var or varip");
                            break;
                        case VariableDeclaration { Initializer: TupleExpression } d:
                            Error(d, TupleValues);
                            break;
                        case VariableDeclaration d when d.Names.Contains("in"):
                            Name(d, "in");
                            break;
                        case ForToExpression l:
                            Name(l, l.Counter);
                            break;
                        case ForInExpression l when l.Targets.Contains("in"):
                            Name(l, "in");
                            break;
                        case BinaryExpression { Operator: BinaryOperator.Equal or BinaryOperator.NotEqual } b
                            when version >= 6 && (b.Left is NameExpression { Name: "na" } || b.Right is NameExpression { Name: "na" }):
                            Error(b, "a value cannot be compared with na; the function na() tells whether it is");
                            break;
                        case BinaryExpression { Operator: BinaryOperator.Divide } b when version == 5 && Number(b.Right) == 0:
                            Error(b, "division by zero");
                            break;
                        case CallExpression c when version >= 6 && Path(c.Callee) is { } function:
                            foreach (var limit in s_limits)
                                if (limit.Function == function && Given(c, limit.Parameter, limit.Index) is { } value && Number(value) is double number
                                    && (number < limit.Low || number > limit.High))
                                    Error(value, $"'{limit.Parameter}' of {function}() is out of its range, {limit.Low} to {limit.High}");
                            // v5 takes them twice in strategy() (published)
                            if (c.Arguments.Where(a => a.Name is not null).GroupBy(a => a.Name).FirstOrDefault(g => g.Count() > 1) is { } twice)
                                Error(twice.Last(), $"the parameter '{twice.Key}' is given twice");
                            break;
                    }
            }
        }
    }
}
