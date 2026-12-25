/* MIT License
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
using System.Text.RegularExpressions;
using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.CSharp;
using Microsoft.CodeAnalysis.CSharp.Syntax;
using Microsoft.CodeAnalysis.Text;

namespace QuantroLean.Tools.LeanCorpus
{
    /// <summary>
    /// [OLD-LEAN] An algorithm written for an older Lean, or in a project whose settings bring the usual using directives, does
    /// not compile as it stands. The compiler's errors say where; each rule below puts back what the author's own Lean did, and
    /// nothing is touched in a file that compiles:
    /// <list type="bullet">
    /// <item>a type or LINQ method of the namespaces every Lean project of the web editor and every new .NET project imports:
    /// its using directive ([USUAL-USINGS]);</item>
    /// <item>a quantity was a whole number until 2017: <c>int held = Portfolio[symbol].Quantity</c> takes a cast; a company figure
    /// that is nullable today was 0 when missing;</item>
    /// <item>an argument that no longer fits because an optional parameter came in before it (<c>resolution</c> before
    /// <c>selector</c>, <c>asynchronous</c> before <c>tag</c>): it gets the name of the parameter it was written for;</item>
    /// <item>names: RenkoConsolidator with a selector is ClassicRenkoConsolidator since 2021, ConstantFeeTransactionModel and
    /// Security.TransactionModel are ConstantFeeModel and FeeModel, CompositeIndicator is not generic, <c>new Symbol("SPY")</c> is a
    /// call of Symbol.Create for a US share;</item>
    /// <item>a fee model gave the fee itself until 2018: <c>GetOrderFee(security, order)</c> is the amount of today's answer;</item>
    /// <item>a name of the author's libraries that a later Lean type took (Correlation of MathNet): the author's one.</item>
    /// </list>
    /// Files of the author's repository come under two more rules. [FORK-COPY] A fork of Lean brings its own copies of Lean's types:
    /// they give way to the types this Lean has. [BROKEN-MEMBER] A method that does not compile (a broker's interface, a database)
    /// throws when it is called; the rest of its file stays. A fork's tests, engine, brokerages and tools stay out: no algorithm of Lean
    /// refers to them.
    /// </summary>
    internal static class OldLean
    {
        private static readonly string[] s_usual =
        {
            "System", "System.Collections", "System.Collections.Generic", "System.IO", "System.Linq", "System.Net.Http", "System.Threading",
            "System.Threading.Tasks", "System.Globalization", "System.Drawing",
            "QuantConnect", "QuantConnect.Algorithm", "QuantConnect.Data", "QuantConnect.Data.Market", "QuantConnect.Indicators", "QuantConnect.Orders",
            "QuantConnect.Orders.Fees", "QuantConnect.Orders.Fills", "QuantConnect.Orders.Slippage", "QuantConnect.Orders.TimeInForces",
            "QuantConnect.Securities", "QuantConnect.Securities.Equity", "QuantConnect.Securities.Forex", "QuantConnect.Securities.Future",
            "QuantConnect.Securities.Option", "QuantConnect.Securities.Crypto", "QuantConnect.Securities.CryptoFuture", "QuantConnect.Securities.IndexOption",
            "QuantConnect.Securities.Positions", "QuantConnect.Securities.Volatility", "QuantConnect.Data.Consolidators", "QuantConnect.Data.UniverseSelection",
            "QuantConnect.Data.Fundamental", "QuantConnect.Data.Custom", "QuantConnect.Data.Custom.IconicTypes", "QuantConnect.Data.Shortable",
            "QuantConnect.DataSource", "QuantConnect.Algorithm.Framework", "QuantConnect.Algorithm.Framework.Alphas",
            "QuantConnect.Algorithm.Framework.Portfolio", "QuantConnect.Algorithm.Framework.Portfolio.SignalExports",
            "QuantConnect.Algorithm.Framework.Execution", "QuantConnect.Algorithm.Framework.Risk", "QuantConnect.Algorithm.Framework.Selection",
            "QuantConnect.Brokerages", "QuantConnect.Benchmarks", "QuantConnect.Parameters", "QuantConnect.Scheduling", "QuantConnect.Interfaces",
            "QuantConnect.Notifications", "QuantConnect.Statistics", "QuantConnect.Storage", "QuantConnect.Util", "QuantConnect.Python", "QuantConnect.Api",
        };

        private static readonly HashSet<string> s_linq = new HashSet<string>(typeof(Enumerable).GetMethods().Select(m => m.Name), StringComparer.Ordinal);

        /// <summary>The narrowing an older Lean did not need.</summary>
        private static readonly Dictionary<(string From, string To), string> s_casts = new Dictionary<(string, string), string>
        {
            [("decimal", "int")] = "(int)({0})", [("decimal", "int?")] = "(int)({0})", [("decimal", "long")] = "(long)({0})",
            [("decimal?", "decimal")] = "({0}).GetValueOrDefault()", [("double?", "double")] = "({0}).GetValueOrDefault()",
        };

        /// <summary>The tree with what its errors ask for, or the tree itself when no rule applies. One pass; the caller compiles
        /// and asks again.</summary>
        internal static SyntaxTree Adapt(SyntaxTree tree, CSharpCompilation compilation, ISet<string> said)
        {
            var model = compilation.GetSemanticModel(tree);
            var errors = model.GetDiagnostics().Where(d => d.Severity == DiagnosticSeverity.Error).ToList();
            if (errors.Count == 0)
                return tree;
            var root = (CompilationUnitSyntax)tree.GetRoot();
            var edits = new List<TextChange>();
            var usings = new SortedSet<string>(StringComparer.Ordinal);
            var classic = false;
            void Edit(TextSpan span, string text, string what)
            {
                if (edits.Any(e => e.Span.OverlapsWith(span) || e.Span == span))
                    return;
                edits.Add(new TextChange(span, text));
                said.Add(what);
            }
            foreach (var error in errors)
            {
                var node = root.FindNode(error.Location.SourceSpan, getInnermostNodeForTie: true);
                var quoted = Regex.Matches(error.GetMessage(CultureInfo.InvariantCulture), "'([^']*)'").Select(m => m.Groups[1].Value).ToList();
                switch (error.Id)
                {
                    case "CS0246":
                    case "CS0103":
                        var name = node as SimpleNameSyntax ?? node.DescendantNodesAndSelf().OfType<SimpleNameSyntax>().FirstOrDefault();
                        if (name == null)
                            break;
                        if (name.Identifier.ValueText == "ConstantFeeTransactionModel")
                        {
                            Edit(name.Identifier.Span, "ConstantFeeModel", "ConstantFeeTransactionModel is ConstantFeeModel");
                            break;
                        }
                        var home = Usual(compilation, name.Identifier.ValueText, name.Arity) ??
                                   (name.Ancestors().OfType<AttributeSyntax>().Any() ? Usual(compilation, name.Identifier.ValueText + "Attribute", 0) : null);
                        if (home != null && !Imports(root, home))
                            usings.Add(home);
                        break;
                    case "CS1061" when quoted.Count > 1 && s_linq.Contains(quoted[1]) && !Imports(root, "System.Linq"):
                        usings.Add("System.Linq");
                        break;
                    case "CS1061" when quoted.Count > 1 && quoted[1] is "TransactionModel" or "GetTransactionModel" && node is SimpleNameSyntax member:
                        Edit(member.Identifier.Span, quoted[1].Replace("Transaction", "Fee"), quoted[1] + " is " + quoted[1].Replace("Transaction", "Fee"));
                        break;
                    case "CS1501" when quoted.Count > 0 && quoted[0] == "GetOrderFee" && node.AncestorsAndSelf().OfType<InvocationExpressionSyntax>().FirstOrDefault() is { } asked &&
                                       asked.ArgumentList.Arguments.Count == 2:
                        Edit(new TextSpan(asked.ArgumentList.OpenParenToken.Span.End, 0), "new global::QuantConnect.Orders.Fees.OrderFeeParameters(", "GetOrderFee(security, order) is an amount");
                        Edit(new TextSpan(asked.ArgumentList.CloseParenToken.SpanStart, 0), ")", "GetOrderFee(security, order) is an amount");
                        Edit(new TextSpan(asked.Span.End, 0), ".Value.Amount", "GetOrderFee(security, order) is an amount");
                        break;
                    case "CS0176" when node is MemberAccessExpressionSyntax { Expression: IdentifierNameSyntax hidden } access:
                        // a property of today's algorithm class has the name of the type
                        var shown = Usual(compilation, hidden.Identifier.ValueText, 0);
                        if (shown != null)
                            Edit(hidden.Span, $"global::{shown}.{hidden.Identifier.ValueText}", $"{hidden.Identifier.ValueText} is {shown}.{hidden.Identifier.ValueText}");
                        break;
                    case "CS0234" when node.AncestorsAndSelf().OfType<UsingDirectiveSyntax>().FirstOrDefault() is { Alias: null } lost:
                        Edit(lost.Span, "", $"using {lost.Name} left out: no such namespace here");
                        break;
                    case "CS0029" when quoted.Count > 0 && quoted[0].EndsWith(".ConstantFeeTransactionModel", StringComparison.Ordinal) && node is ObjectCreationExpressionSyntax fee:
                        Edit(fee.Type.Span, "global::QuantConnect.Orders.Fees.ConstantFeeModel", "ConstantFeeTransactionModel is ConstantFeeModel");
                        break;
                    case "CS0308" when node is GenericNameSyntax generic && generic.Identifier.ValueText == "CompositeIndicator":
                        Edit(generic.TypeArgumentList.Span, "", "CompositeIndicator is not generic");
                        break;
                    case "CS0104" when quoted.Count > 2 && quoted.Skip(1).Count(q => q.StartsWith("QuantConnect.", StringComparison.Ordinal)) == 1 && node is IdentifierNameSyntax:
                        var other = quoted.Skip(1).First(q => !q.StartsWith("QuantConnect.", StringComparison.Ordinal));
                        Edit(node.Span, "global::" + other, $"{quoted[0]} is {other}");
                        break;
                    case "CS0117" when quoted.Count > 1 && node.Parent is MemberAccessExpressionSyntax { Expression: IdentifierNameSyntax owner }:
                        var taken = Imported(root).Select(n => compilation.GetTypeByMetadataName(n + "." + owner.Identifier.ValueText))
                            .FirstOrDefault(t => t != null && t.DeclaredAccessibility == Microsoft.CodeAnalysis.Accessibility.Public && t.GetMembers(quoted[1]).Length > 0);
                        if (taken != null)
                            Edit(owner.Span, "global::" + taken.ToDisplayString(), $"{owner.Identifier.ValueText} is {taken.ToDisplayString()}");
                        break;
                    case "CS0266" when quoted.Count > 1 && s_casts.TryGetValue((quoted[0], quoted[1]), out var cast) && Value(node) is { } value:
                        Edit(value.Span, string.Format(CultureInfo.InvariantCulture, cast, value), $"{quoted[0]} to {quoted[1]} as in an older Lean");
                        break;
                    case "CS1503":
                    case "CS1501":
                    case "CS1729":
                    case "CS7036":
                        var misfit = error.Id == "CS1503" ? node.AncestorsAndSelf().OfType<ArgumentSyntax>().FirstOrDefault(a => a.Span.Contains(error.Location.SourceSpan)) : null;
                        var call = misfit != null ? misfit.Parent?.Parent :
                            node.AncestorsAndSelf().FirstOrDefault(n => n is InvocationExpressionSyntax || n is BaseObjectCreationExpressionSyntax || n is StatementSyntax);
                        if (call is ObjectCreationExpressionSyntax made && made.ArgumentList != null)
                        {
                            var type = (made.Type as SimpleNameSyntax ?? (made.Type as QualifiedNameSyntax)?.Right)?.Identifier.ValueText;
                            var given = made.ArgumentList.Arguments;
                            if (type == "RenkoConsolidator" && given.Count > 1)
                            {
                                classic = true;
                                break;
                            }
                            if (type == "Symbol" && (given.Count == 1 || given.Count == 2 && (given[0].ToString() == "new SecurityIdentifier()" ||
                                model.GetTypeInfo(given[0].Expression).Type?.SpecialType == SpecialType.System_String)))
                            {
                                Edit(made.Span, $"global::QuantConnect.Symbol.Create({given.Last()}, global::QuantConnect.SecurityType.Equity, global::QuantConnect.Market.USA)",
                                    "new Symbol(text) is Symbol.Create of a US share");
                                break;
                            }
                        }
                        if (call != null && !(call is StatementSyntax) && Named(call, model) is { Count: > 0 } names)
                        {
                            foreach (var (argument, parameter) in names)
                                Edit(new TextSpan(argument.SpanStart, 0), parameter + ": ", $"{Called(call)}: argument {parameter} by its name");
                            break;
                        }
                        if (error.Id == "CS1503" && quoted.Count > 1 && s_casts.TryGetValue((quoted[^2], quoted[^1]), out var narrow) &&
                            misfit != null)
                            Edit(misfit.Expression.Span, string.Format(CultureInfo.InvariantCulture, narrow, misfit.Expression), $"{quoted[^2]} to {quoted[^1]} as in an older Lean");
                        break;
                }
            }
            if (classic)
                foreach (var use in root.DescendantNodes().OfType<SimpleNameSyntax>().Where(n => n.Identifier.ValueText == "RenkoConsolidator"))
                    Edit(use.Identifier.Span, "ClassicRenkoConsolidator", "RenkoConsolidator is ClassicRenkoConsolidator");
            if (usings.Count > 0)
            {
                // on the line of the first token: the line numbers stay
                Edit(new TextSpan(root.GetFirstToken(includeZeroWidth: true).SpanStart, 0), string.Concat(usings.Select(u => $"using {u}; ")), "usual using directives: " + string.Join(", ", usings));
            }
            if (edits.Count == 0)
                return tree;
            return Changed(tree, edits);
        }

        /// <summary>A file of a Lean fork's tests, engine, launcher, brokerages or tools.</summary>
        internal static bool Engine(string file) => Regex.IsMatch(file, "^(Tests|Engine|Launcher|Brokerages|ToolBox|Report|Research|Optimizer[^/]*|Queues|Messaging)/");

        /// <summary>[OWN-LOG] A log writer of the author's Lean fork, asked for by its name (<c>GetExportedValueByTypeName&lt;ILogHandler&gt;("CustomFileLogHandler")</c>),
        /// is one of this Lean that writes errors only: it takes the author's notes and no part in the trading.</summary>
        internal static SyntaxTree WithLeansLog(SyntaxTree tree, CSharpCompilation lean, ISet<string> said)
        {
            var asked = tree.GetRoot().DescendantNodes().OfType<InvocationExpressionSyntax>()
                .Where(i => i.Expression is MemberAccessExpressionSyntax { Name: GenericNameSyntax { Identifier: { ValueText: "GetExportedValueByTypeName" } } name } &&
                            name.TypeArgumentList.Arguments.ToString() == "ILogHandler" && i.ArgumentList.Arguments.Count > 0 &&
                            i.ArgumentList.Arguments[0].Expression is LiteralExpressionSyntax literal &&
                            lean.GetTypeByMetadataName("QuantConnect.Logging." + literal.Token.ValueText) == null)
                .ToList();
            if (asked.Count == 0)
                return tree;
            foreach (var call in asked)
                said.Add($"log handler {call.ArgumentList.Arguments[0]} of the author's Lean: ConsoleErrorLogHandler");
            return Changed(tree, asked.Select(c => new TextChange(c.Span, "new global::QuantConnect.Logging.ConsoleErrorLogHandler()")));
        }

        /// <summary>[FORK-COPY] The file without the types this Lean has under the same full name.</summary>
        internal static SyntaxTree WithoutLeansOwn(SyntaxTree tree, CSharpCompilation lean, string file, ISet<string> said)
        {
            var copies = new List<MemberDeclarationSyntax>();
            foreach (var type in tree.GetRoot().DescendantNodes(n => n is CompilationUnitSyntax || n is BaseNamespaceDeclarationSyntax).OfType<MemberDeclarationSyntax>())
            {
                var (name, arity) = type switch
                {
                    TypeDeclarationSyntax t => (t.Identifier.ValueText, t.Arity),
                    BaseTypeDeclarationSyntax t => (t.Identifier.ValueText, 0),
                    DelegateDeclarationSyntax t => (t.Identifier.ValueText, t.Arity),
                    _ => (null, 0),
                };
                if (name == null)
                    continue;
                var full = string.Join(".", type.Ancestors().OfType<BaseNamespaceDeclarationSyntax>().Reverse().Select(n => n.Name.ToString()).Append(name)) +
                           (arity > 0 ? "`" + arity.ToString(CultureInfo.InvariantCulture) : "");
                if (full.StartsWith("QuantConnect.", StringComparison.Ordinal) && lean.GetTypeByMetadataName(full) != null)
                    copies.Add(type);
            }
            if (copies.Count == 0)
                return tree;
            said.Add($"{file}: Lean's own {string.Join(", ", copies.Select(c => c is DelegateDeclarationSyntax d ? d.Identifier.ValueText : ((BaseTypeDeclarationSyntax)c).Identifier.ValueText))}");
            return Changed(tree, copies.Select(c => new TextChange(c.Span, "")));
        }

        /// <summary>[BROKEN-MEMBER] The file with the bodies its errors lie in throwing when they are called, or null when an error lies
        /// elsewhere (a base class, the type of a field).</summary>
        internal static SyntaxTree WithoutBrokenMembers(SyntaxTree tree, IReadOnlyList<Diagnostic> errors, string file, ISet<string> said)
        {
            var root = tree.GetRoot();
            var bodies = new Dictionary<TextSpan, (string Text, string Name)>();
            foreach (var error in errors)
            {
                var at = error.Location.SourceSpan;
                var body = root.FindNode(at, getInnermostNodeForTie: true).AncestorsAndSelf().LastOrDefault(n =>
                    n is BlockSyntax && n.Parent is BaseMethodDeclarationSyntax or AccessorDeclarationSyntax ||
                    n is ArrowExpressionClauseSyntax && n.Parent is BaseMethodDeclarationSyntax or AccessorDeclarationSyntax or PropertyDeclarationSyntax);
                if (body == null || !body.Span.Contains(at))
                    return null;
                var name = body.Ancestors().Select(n => n switch
                {
                    MethodDeclarationSyntax m => m.Identifier.ValueText,
                    ConstructorDeclarationSyntax c => c.Identifier.ValueText,
                    PropertyDeclarationSyntax p => p.Identifier.ValueText,
                    _ => null,
                }).FirstOrDefault(n => n != null) ?? "a member";
                var text = $"throw new global::System.NotSupportedException(\"{name} of the author's repository does not compile against this Lean: {error.Id}\")";
                if (body.ToString().Contains(text, StringComparison.Ordinal))
                    return null;
                bodies.TryAdd(body.Span, (body is BlockSyntax ? "{ " + text + "; }" : "=> " + text, name));
            }
            foreach (var (_, name) in bodies.Values)
                said.Add($"{file}: {name} throws when called");
            return Changed(tree, bodies.Select(b => new TextChange(b.Key, b.Value.Text)));
        }

        private static SyntaxTree Changed(SyntaxTree tree, IEnumerable<TextChange> changes) =>
            CSharpSyntaxTree.ParseText(tree.GetText().WithChanges(changes.OrderBy(c => c.Span.Start)), (CSharpParseOptions)tree.Options, tree.FilePath);

        /// <summary>The usual namespace that holds a public type of this name.</summary>
        private static string Usual(CSharpCompilation compilation, string name, int arity)
        {
            var metadata = arity > 0 ? name + "`" + arity.ToString(CultureInfo.InvariantCulture) : name;
            return s_usual.FirstOrDefault(n => compilation.GetTypeByMetadataName(n + "." + metadata) is { DeclaredAccessibility: Microsoft.CodeAnalysis.Accessibility.Public });
        }

        private static IEnumerable<string> Imported(CompilationUnitSyntax root) => root.DescendantNodes(n => n is CompilationUnitSyntax || n is BaseNamespaceDeclarationSyntax)
            .OfType<UsingDirectiveSyntax>().Where(u => u.Alias == null && u.Name != null && u.StaticKeyword.IsKind(SyntaxKind.None)).Select(u => u.Name.ToString()).Distinct();

        private static bool Imports(CompilationUnitSyntax root, string name) => root.Usings.Any(u => u.Alias == null && u.Name?.ToString() == name);

        /// <summary>The expression a CS0266 is about: the right side of <c>shares += quantity</c>, else the expression itself.</summary>
        private static ExpressionSyntax Value(SyntaxNode node)
        {
            var expression = node as ExpressionSyntax ?? node.DescendantNodes().OfType<ExpressionSyntax>().FirstOrDefault();
            return expression is AssignmentExpressionSyntax assignment ? assignment.Right : expression;
        }

        private static string Called(SyntaxNode call) => call switch
        {
            InvocationExpressionSyntax i => (i.Expression as MemberAccessExpressionSyntax)?.Name.Identifier.ValueText ?? i.Expression.ToString(),
            ObjectCreationExpressionSyntax o => o.Type.ToString(),
            _ => "new",
        };

        /// <summary>The arguments that fit one of Lean's overloads once optional parameters before them are passed over, with the
        /// parameters they belong to; the overload with the fewest passed over wins.</summary>
        private static List<(ArgumentSyntax, string)> Named(SyntaxNode call, SemanticModel model)
        {
            var arguments = (call as InvocationExpressionSyntax)?.ArgumentList?.Arguments ?? (call as BaseObjectCreationExpressionSyntax)?.ArgumentList?.Arguments ?? default;
            if (arguments.Count == 0 || arguments.Any(a => a.NameColon != null || !a.RefKindKeyword.IsKind(SyntaxKind.None)))
                return null;
            List<(ArgumentSyntax, string)> best = null;
            var fewest = int.MaxValue;
            foreach (var method in model.GetSymbolInfo(call).CandidateSymbols.OfType<IMethodSymbol>())
            {
                if (method.ContainingNamespace?.ToDisplayString().StartsWith("QuantConnect", StringComparison.Ordinal) != true || method.DeclaringSyntaxReferences.Length > 0)
                    continue;
                var named = new List<(ArgumentSyntax, string)>();
                int skipped = 0, at = 0, i = 0;
                for (; i < arguments.Count && at < method.Parameters.Length; at++)
                {
                    var parameter = method.Parameters[at];
                    if (parameter.IsParams)
                        break;
                    var conversion = model.ClassifyConversion(arguments[i].Expression, parameter.Type);
                    if (conversion.Exists && conversion.IsImplicit)
                    {
                        if (skipped > 0)
                            named.Add((arguments[i], parameter.Name));
                        i++;
                    }
                    else if (parameter.IsOptional)
                    {
                        skipped++;
                    }
                    else
                    {
                        break;
                    }
                }
                if (i < arguments.Count || skipped == 0 || skipped >= fewest || method.Parameters.Skip(at).Any(p => !p.IsOptional))
                    continue;
                fewest = skipped;
                best = named;
            }
            return best;
        }
    }
}
