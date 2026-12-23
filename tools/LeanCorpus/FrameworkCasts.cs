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
using System.Linq;
using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.CSharp;
using Microsoft.CodeAnalysis.CSharp.Syntax;

// [FRAMEWORK-CASTS] A platform that runs its strategies on the .NET Framework (NinjaTrader 7 and 8, MultiCharts .NET)
// gives a cast of a floating-point value to an integer the processor's result: a value outside the integer's range,
// infinity and NaN all become int.MinValue. Since .NET 9 the same cast saturates (infinity = int.MaxValue) and makes
// NaN 0. A strategy that divides its risk by a stop distance of 0 and takes Math.Max(1, (int)size) trades 1 contract on
// the platform and 2147483647 here: the account is gone with the first order. Measured on both runtimes, x64:
//   (int)  +infinity, NaN, 3e9    .NET Framework 4.8 -2147483648             .NET 10 2147483647, 0, 2147483647
//   (long) +infinity, NaN         .NET Framework 4.8 long.MinValue           .NET 10 long.MaxValue, 0
//   (uint) +infinity, 3e9, -3e9   .NET Framework 4.8 0, 3000000000, 1294967296   .NET 10 4294967295, 3000000000, 0
namespace QuantroLean.Sandbox
{
    /// <summary>The casts of the .NET Framework, 64 bit. The first use outside the range is written to the log, once per
    /// source line.</summary>
    public static class FrameworkCast
    {
        private const double TwoTo31 = 2147483648.0;
        private const double TwoTo63 = 9223372036854775808.0;
        private static readonly HashSet<int> s_lines = new HashSet<int>();

        public static int Int32(double value, int line)
        {
            if (value > -TwoTo31 - 1.0 && value < TwoTo31)
                return (int)value;
            Report(value, line);
            return int.MinValue;
        }

        public static long Int64(double value, int line)
        {
            if (value >= -TwoTo63 && value < TwoTo63)
                return (long)value;
            Report(value, line);
            return long.MinValue;
        }

        private static void Report(double value, int line)
        {
            lock (s_lines)
            {
                if (s_lines.Add(line))
                    Console.WriteLine(FormattableString.Invariant(
                        $"[FRAMEWORK-CASTS] line {line}: {value} is outside the integer's range, the platform's cast gives its minimum"));
            }
        }
    }
}

namespace QuantroLean.Tools.LeanCorpus
{
    internal static class FrameworkCasts
    {
        /// <summary>The tree with every unchecked cast of a double or float to an integer type written as a call of
        /// <see cref="QuantroLean.Sandbox.FrameworkCast"/> - the same tree when it has none. Constants (the compiler works
        /// them out), casts in a checked context (they throw on both runtimes) and casts to ulong stay.</summary>
        internal static SyntaxTree Rewrite(SyntaxTree tree, SemanticModel model, out int count)
        {
            var root = tree.GetRoot();
            var targets = new Dictionary<CastExpressionSyntax, string>();
            foreach (var cast in root.DescendantNodes().OfType<CastExpressionSyntax>())
            {
                var from = model.GetTypeInfo(cast.Expression).Type?.SpecialType;
                if (from != SpecialType.System_Double && from != SpecialType.System_Single)
                    continue;
                var call = model.GetTypeInfo(cast).Type?.SpecialType switch
                {
                    SpecialType.System_Int32 => "Int32",
                    SpecialType.System_Int64 => "Int64",
                    // a narrower integer is cut from the 32-bit result, uint from the 64-bit one
                    SpecialType.System_Int16 => "(short)Int32",
                    SpecialType.System_UInt16 => "(ushort)Int32",
                    SpecialType.System_SByte => "(sbyte)Int32",
                    SpecialType.System_Byte => "(byte)Int32",
                    SpecialType.System_Char => "(char)Int32",
                    SpecialType.System_UInt32 => "(uint)Int64",
                    _ => null,
                };
                if (call == null || model.GetConstantValue(cast).HasValue || IsChecked(cast))
                    continue;
                targets[cast] = call;
            }
            count = targets.Count;
            if (count == 0)
                return tree;
            var rewritten = root.ReplaceNodes(targets.Keys, (original, current) =>
            {
                var call = targets[original];
                var cut = call.IndexOf(')') + 1;
                var line = original.GetLocation().GetLineSpan().StartLinePosition.Line + 1;
                ExpressionSyntax made = SyntaxFactory.InvocationExpression(
                    SyntaxFactory.ParseExpression("global::QuantroLean.Sandbox.FrameworkCast." + call.Substring(cut)),
                    SyntaxFactory.ArgumentList(SyntaxFactory.SeparatedList(new[]
                    {
                        SyntaxFactory.Argument(current.Expression),
                        SyntaxFactory.Argument(SyntaxFactory.LiteralExpression(SyntaxKind.NumericLiteralExpression, SyntaxFactory.Literal(line))),
                    })));
                if (cut > 0)
                    made = SyntaxFactory.ParenthesizedExpression(SyntaxFactory.CastExpression(
                        SyntaxFactory.ParseTypeName(call.Substring(1, cut - 2)), made));
                return made.WithTriviaFrom(current);
            });
            return tree.WithRootAndOptions(rewritten, tree.Options);
        }

        private static bool IsChecked(SyntaxNode node)
        {
            for (var n = node.Parent; n != null; n = n.Parent)
            {
                if (n.IsKind(SyntaxKind.CheckedExpression) || n.IsKind(SyntaxKind.CheckedStatement))
                    return true;
                if (n.IsKind(SyntaxKind.UncheckedExpression) || n.IsKind(SyntaxKind.UncheckedStatement))
                    return false;
            }
            return false;
        }
    }
}
