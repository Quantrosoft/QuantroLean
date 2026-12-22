/*
 * MIT License
 * Copyright (c) 2026 Quantrosoft Pte. Ltd.
 *
 * Permission is hereby granted, free of charge, to any person obtaining a copy
 * of this software and associated documentation files (the "Software"), to deal
 * in the Software without restriction, including without limitation the rights
 * to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
 * copies of the Software, and to permit persons to whom the Software is
 * furnished to do so, subject to the following conditions:
 *
 * The above copyright notice and this permission notice shall be included in all
 * copies or substantial portions of the Software.
 *
 * THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
 * IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
 * FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
 * AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
 * LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
 * OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
 * SOFTWARE.
 */

using System;
using System.Collections.Generic;
using System.Linq;
using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.CSharp;
using Microsoft.CodeAnalysis.CSharp.Syntax;

namespace QuantroLean.Tools.NinjaCorpus
{
    /// <summary>
    /// A NinjaTrader 7 source file as the shim's NinjaTrader 7 layer (<c>src/Ninja7Shim</c>) compiles it. The script's own
    /// code stays; the names of NinjaTrader 7's types that NinjaTrader 8 calls otherwise get a using alias
    /// (<c>IOrder</c>, <c>DataSeries</c>, <c>PeriodType</c> ...), and so does each stock indicator that neither the file nor its
    /// repository files declare (<c>SMA</c> is NinjaTrader 8's stock file). A qualified name of such a type
    /// (<c>Data.IDataSeries</c>, <c>Indicator.SMA</c>) becomes the alias; renamed enum members become the new ones
    /// (<c>OrderType.Stop</c>, <c>OrderState.PendingSubmit</c>). Line numbers stay as they are.
    /// </summary>
    internal static class Nt7Source
    {
        private const string Script = "NinjaTrader.NinjaScript.";
        private const string DrawObject = "NinjaTrader.Gui.Chart.DrawObject";

        private static readonly Dictionary<string, string> s_types = new Dictionary<string, string>(StringComparer.Ordinal)
        {
            ["IDataSeries"] = Script + "ISeries<double>",
            ["ITimeSeries"] = Script + "ISeries<System.DateTime>",
            ["DataSeries"] = Script + "Series<double>",
            ["IntSeries"] = Script + "Series<int>",
            ["LongSeries"] = Script + "Series<long>",
            ["FloatSeries"] = Script + "Series<float>",
            ["BoolSeries"] = Script + "Series<bool>",
            ["StringSeries"] = Script + "Series<string>",
            ["DateTimeSeries"] = Script + "Series<System.DateTime>",
            ["ColorSeries"] = Script + "BarColors",
            ["IOrder"] = "NinjaTrader.Cbi.Order",
            ["IExecution"] = "NinjaTrader.Cbi.Execution",
            ["IPosition"] = "NinjaTrader.Cbi.Position",
            ["PeriodType"] = "NinjaTrader.Data.BarsPeriodType",
            ["Period"] = "NinjaTrader.Data.BarsPeriod",
            ["PlotStyle"] = Script + "PlotStyle",
            ["Priority"] = Script + "Priority",
            ["EntryHandling"] = Script + "EntryHandling",
            ["MaximumBarsLookBack"] = Script + "MaximumBarsLookBack",
            ["CalculationMode"] = Script + "Strategies.CalculationMode",
            ["OrderFillResolution"] = Script + "Strategies.OrderFillResolution",
            ["StopTargetHandling"] = Script + "Strategies.StopTargetHandling",
            ["RealtimeErrorHandling"] = Script + "Strategies.RealtimeErrorHandling",
            ["TextPosition"] = Script + "DrawingTools.TextPosition",
            // the type of any indicator, stock ones included; inside the indicators' own namespace the layer's class wins
            ["IndicatorBase"] = Script + "Indicators.Indicator",
        };

        private static readonly string[] s_drawObjects =
        {
            "IAndrewsPitchfork", "IArc", "IArrowDown", "IArrowLine", "IArrowUp", "IDiamond", "IDot", "IDrawObject", "IEllipse",
            "IExtendedLine", "IFibonacciCircle", "IFibonacciExtensions", "IFibonacciRetracements", "IFibonacciTimeExtensions",
            "IGannFan", "IHorizontalLine", "ILine", "IRay", "IRectangle", "IRegion", "IRegressionChannel", "IRiskReward", "IRuler",
            "ISquare", "IText", "ITextFixed", "ITrendChannel", "ITriangle", "ITriangleDown", "ITriangleUp", "IVerticalLine",
        };

        /// <summary>enum type and NinjaTrader 7 member to NinjaTrader 8's member</summary>
        private static readonly Dictionary<(string, string), string> s_members = new Dictionary<(string, string), string>
        {
            [("OrderState", "PendingSubmit")] = "Submitted",
            [("OrderState", "PendingCancel")] = "CancelPending",
            [("OrderState", "PendingChange")] = "ChangePending",
            [("OrderType", "Stop")] = "StopMarket",
            [("Operation", "Insert")] = "Add",
            [("RealtimeErrorHandling", "TakeNoAction")] = "IgnoreAllErrors",
            [("RealtimeErrorHandling", "StopStrategyAndCancelOrdersAndClosePositions")] = "StopCancelClose",
        };

        private static readonly HashSet<string> s_qualifiers = new HashSet<string>(StringComparer.Ordinal)
        {
            "Data", "Cbi", "Strategy", "Indicator", "Gui.Chart", "Gui", "Gui.Design",
        };

        /// <summary>The type names the trees declare at namespace level.</summary>
        public static HashSet<string> Declared(IEnumerable<SyntaxTree> trees) =>
            new HashSet<string>(trees.SelectMany(t => t.GetRoot().DescendantNodes(n => n is CompilationUnitSyntax || n is BaseNamespaceDeclarationSyntax))
                .Select(n => n is BaseTypeDeclarationSyntax type ? type.Identifier.ValueText
                    : n is DelegateDeclarationSyntax d ? d.Identifier.ValueText : null)
                .Where(n => n != null), StringComparer.Ordinal);

        /// <summary>The types of the stock indicators (their namespace is NinjaTrader.NinjaScript.Indicators): name to full
        /// name. The enums they declare outside every namespace (DeviationType, PivotRange ...; NinjaTrader 7 has them in
        /// NinjaTrader.Data) stand with an empty full name: they need no alias, only their qualifier goes.</summary>
        public static Dictionary<string, string> StockTypes(IEnumerable<SyntaxTree> stock)
        {
            var types = new Dictionary<string, string>(StringComparer.Ordinal);
            foreach (var type in stock.SelectMany(t => t.GetRoot().DescendantNodes().OfType<BaseTypeDeclarationSyntax>()))
            {
                if (type.Parent is not BaseNamespaceDeclarationSyntax || !type.Modifiers.Any(SyntaxKind.PublicKeyword)
                    || type.Modifiers.Any(SyntaxKind.PartialKeyword))
                    continue;
                var ns = string.Join(".", type.Ancestors().OfType<BaseNamespaceDeclarationSyntax>().Reverse().Select(n => n.Name.ToString()));
                if (ns == "NinjaTrader.NinjaScript.Indicators")
                    types[type.Identifier.ValueText] = ns + "." + type.Identifier.ValueText;
            }
            foreach (var type in stock.SelectMany(t => t.GetRoot().ChildNodes().OfType<EnumDeclarationSyntax>()))
                types[type.Identifier.ValueText] = "";
            return types;
        }

        /// <summary>The file rewritten; <paramref name="declared"/> are the names it and its repository files declare.</summary>
        public static SyntaxTree Rewrite(SyntaxTree tree, ISet<string> declared, IDictionary<string, string> stock)
        {
            var aliases = new SortedDictionary<string, string>(StringComparer.Ordinal);
            foreach (var pair in stock.Concat(s_drawObjects.Select(d => new KeyValuePair<string, string>(d, DrawObject))).Concat(s_types))
                if (!declared.Contains(pair.Key))
                    aliases[pair.Key] = pair.Value;
            var root = (CompilationUnitSyntax)tree.GetRoot();
            foreach (var own in root.Usings.Where(u => u.Alias != null))
                aliases.Remove(own.Alias.Name.Identifier.ValueText);
            root = (CompilationUnitSyntax)new Renamer(aliases).Visit(root);
            return tree.WithRootAndOptions(WithUsings(root, aliases), tree.Options);
        }

        private static CompilationUnitSyntax WithUsings(CompilationUnitSyntax root, IDictionary<string, string> aliases)
        {
            var added = new List<UsingDirectiveSyntax>();
            if (!root.Usings.Any(u => u.Alias == null && u.Name?.ToString() == "NinjaTrader"))
                added.Add(Using("using NinjaTrader; "));
            added.AddRange(aliases.Where(a => a.Value != "").Select(a => Using($"using {a.Key} = {a.Value}; ")));
            if (root.Usings.Count > 0)
            {
                // behind the last using, before its line end
                var last = root.Usings.Last();
                added[added.Count - 1] = added[added.Count - 1].WithTrailingTrivia(last.GetTrailingTrivia());
                return root.WithUsings(root.Usings.Replace(last, last.WithTrailingTrivia(SyntaxFactory.Space)).AddRange(added));
            }
            var first = root.GetFirstToken(includeZeroWidth: true);
            added[0] = added[0].WithLeadingTrivia(first.LeadingTrivia);
            return root.ReplaceToken(first, first.WithLeadingTrivia()).WithUsings(SyntaxFactory.List(added));
        }

        private static UsingDirectiveSyntax Using(string text) =>
            SyntaxFactory.ParseCompilationUnit(text).Usings[0];

        private sealed class Renamer : CSharpSyntaxRewriter
        {
            private readonly IDictionary<string, string> _aliases;
            public Renamer(IDictionary<string, string> aliases) { _aliases = aliases; }

            public override SyntaxNode VisitUsingDirective(UsingDirectiveSyntax node) => node;

            public override SyntaxNode VisitQualifiedName(QualifiedNameSyntax node) =>
                Alias(node.Left.ToString(), node.Right.Identifier.ValueText)
                    ? SyntaxFactory.IdentifierName(node.Right.Identifier.ValueText).WithTriviaFrom(node)
                    : base.VisitQualifiedName(node);

            public override SyntaxNode VisitMemberAccessExpression(MemberAccessExpressionSyntax node)
            {
                var name = node.Name.Identifier.ValueText;
                if (Alias(node.Expression.ToString(), name))
                    return SyntaxFactory.IdentifierName(name).WithTriviaFrom(node);
                var type = (node.Expression as MemberAccessExpressionSyntax)?.Name.Identifier.ValueText
                           ?? (node.Expression as IdentifierNameSyntax)?.Identifier.ValueText;
                if (type != null && s_members.TryGetValue((type, name), out var renamed))
                    return node.WithName(SyntaxFactory.IdentifierName(renamed).WithTriviaFrom(node.Name));
                return base.VisitMemberAccessExpression(node);
            }

            private bool Alias(string qualifier, string name)
            {
                if (!_aliases.ContainsKey(name))
                    return false;
                foreach (var prefix in new[] { "global::", "NinjaTrader." })
                    if (qualifier.StartsWith(prefix, StringComparison.Ordinal))
                        qualifier = qualifier.Substring(prefix.Length);
                return s_qualifiers.Contains(qualifier);
            }
        }
    }
}
