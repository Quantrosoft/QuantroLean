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
using System.Globalization;
using System.Linq;
using System.Text;
using QuantroLean.Pine.Syntax;

namespace QuantroLean.Pine.Binding
{
    /// <summary>
    /// Folds constant expressions to values for the inputs manifest and the history lookbacks: int literals to long,
    /// float literals to double, bool, string, a color literal to its text; unary and binary operators on them; `?:`
    /// with a constant condition; the constants of `math`; and a const variable that is never reassigned, through its
    /// initializer. What it cannot fold exactly (a call such as `timestamp()`, an int division with a remainder that
    /// gives an int, `%` of a negative number) it leaves unfolded rather than guess.
    /// </summary>
    public static class ConstantFolder
    {
        private const int MaxDepth = 32;

        /// <summary>
        /// The value a constant float has in the running script: TradingView computes a constant expression in full
        /// when it compiles and writes the result into the script with 16 decimal places, once; below 0.001 it stays
        /// exact. `2.0 / 15` is 0.1333333333333333 and the same quotient of two inputs 0.13333333333333333. Measured on
        /// TradingView: exports bcaf8c8a1915, 4905cbfd5045 and 812c72d1d0aa of Tealstreet/tealscript-oracle; the limit
        /// 0.001 and the tie (decided on the double's exact value, half to even when the digits are exact) by PyneSys
        /// (PyneCore transformers/const_fold.py).
        /// </summary>
        public static double Embed(double value)
        {
            double magnitude = Math.Abs(value);
            if (magnitude == 0)
                return 0;
            // From 1 on the 17 digits of a double are at most 16 places.
            if (magnitude < 1e-3 || magnitude >= 1)
                return value;
            string text = magnitude.ToString("R", CultureInfo.InvariantCulture);
            const int places = 16;
            if (text.Length - 2 <= places)
                return value;
            decimal scaled = decimal.Parse(text, CultureInfo.InvariantCulture) * 1e16m;
            decimal units = Math.Truncate(scaled), rest = scaled - units;
            // All digits of a double from 0.001 on are within 70 places.
            int exact = string.CompareOrdinal(magnitude.ToString("F70", CultureInfo.InvariantCulture), text.PadRight(72, '0'));
            if (rest > 0.5m || rest == 0.5m && (exact > 0 || exact == 0 && units % 2 != 0))
                units++;
            double rounded = double.Parse((units / 1e16m).ToString(CultureInfo.InvariantCulture), CultureInfo.InvariantCulture);
            return value < 0 ? -rounded : rounded;
        }

        private static readonly Dictionary<string, double> s_math = new Dictionary<string, double>(StringComparer.Ordinal)
        {
            ["math.pi"] = 3.1415926535897932,
            ["math.phi"] = 1.6180339887498948,
            ["math.rphi"] = 0.6180339887498948,
            ["math.e"] = 2.7182818284590452,
        };

        /// <summary>Folds <paramref name="e"/>; <paramref name="value"/> is null for `na`.</summary>
        public static bool TryFold(Expression e, BindingTable table, BindingTable globalTable, IReadOnlySet<VariableSymbol> reassigned, out object? value) =>
            Fold(e, table, globalTable, reassigned, 0, out value);

        private static bool Fold(Expression e, BindingTable table, BindingTable globalTable, IReadOnlySet<VariableSymbol> reassigned, int depth, out object? value)
        {
            value = null;
            if (depth > MaxDepth)
                return false;
            switch (e)
            {
                case LiteralExpression l:
                    switch (l.Kind)
                    {
                        case LiteralKind.Int:
                            if (!long.TryParse(l.Text, NumberStyles.None, CultureInfo.InvariantCulture, out long i))
                                return false;
                            value = i;
                            return true;
                        case LiteralKind.Float:
                            if (!double.TryParse(l.Text, NumberStyles.Float, CultureInfo.InvariantCulture, out double d))
                                return false;
                            value = d;
                            return true;
                        case LiteralKind.Bool:
                            value = l.Text == "true";
                            return true;
                        default:
                            value = l.Text;
                            return true;
                    }
                case NameExpression n:
                {
                    if (n.Name == "na" && table[n]?.Type.Kind == TypeKind.Na)
                        return true;
                    var info = table[n];
                    if (info?.Target is not VariableSymbol symbol || info.Qualifier != Qualifier.Const || reassigned.Contains(symbol)
                        || symbol.Kind != SymbolKind.Variable || symbol.Declaration is not VariableDeclaration { IsTuple: false } declaration)
                        return false;
                    return Fold(declaration.Initializer, symbol.IsGlobal ? globalTable : table, globalTable, reassigned, depth + 1, out value);
                }
                case MemberAccessExpression when table[e]?.Target is string builtin && s_math.TryGetValue(builtin, out double constant):
                    value = constant;
                    return true;
                case UnaryExpression u:
                {
                    if (!Fold(u.Operand, table, globalTable, reassigned, depth + 1, out var operand))
                        return false;
                    switch (u.Operator, operand)
                    {
                        case (UnaryOperator.Minus, long i): value = -i; return true;
                        case (UnaryOperator.Minus, double d): value = -d; return true;
                        case (UnaryOperator.Plus, long or double): value = operand; return true;
                        case (UnaryOperator.Not, bool b): value = !b; return true;
                        default: return false;
                    }
                }
                case BinaryExpression b:
                {
                    if (!Fold(b.Left, table, globalTable, reassigned, depth + 1, out var left)
                        || !Fold(b.Right, table, globalTable, reassigned, depth + 1, out var right))
                        return false;
                    // The quotient of two ints is a float in v6.
                    if (b.Operator == BinaryOperator.Divide && table[b]?.Type.Kind == TypeKind.Float
                        && left is long dividend && right is long divisor && divisor != 0 && dividend % divisor != 0)
                    {
                        value = (double)dividend / divisor;
                        return true;
                    }
                    return Binary(b.Operator, left, right, out value);
                }
                case ConditionalExpression c:
                {
                    if (!Fold(c.Condition, table, globalTable, reassigned, depth + 1, out var condition) || condition is not bool chosen)
                        return false;
                    return Fold(chosen ? c.WhenTrue : c.WhenFalse, table, globalTable, reassigned, depth + 1, out value);
                }
                case CallExpression call when table[call]?.Target is Builtins.CatalogFunction f && f.Name is "math.sqrt" or "math.abs" or "math.max" or "math.min" or "math.pow":
                {
                    var arguments = new List<double>();
                    bool allInt = true;
                    foreach (var argument in call.Arguments)
                    {
                        if (argument.Name is not null || !Fold(argument.Value, table, globalTable, reassigned, depth + 1, out var a) || a is not (long or double))
                            return false;
                        allInt &= a is long;
                        arguments.Add(Convert.ToDouble(a, CultureInfo.InvariantCulture));
                    }
                    // The pure math functions with an exact IEEE result (a published script declares
                    // `PHI = +(1 + math.sqrt(5)) / 2` and uses it in input.float defaults).
                    double? result = (f.Name, arguments.Count) switch
                    {
                        ("math.sqrt", 1) => Math.Sqrt(arguments[0]),
                        ("math.abs", 1) => Math.Abs(arguments[0]),
                        ("math.pow", 2) => Math.Pow(arguments[0], arguments[1]),
                        ("math.max", >= 2) => arguments.Max(),
                        ("math.min", >= 2) => arguments.Min(),
                        _ => null,
                    };
                    if (result is null)
                        return false;
                    value = allInt && f.Name is "math.abs" or "math.max" or "math.min" ? (object)(long)result.Value : result.Value;
                    return true;
                }
                default:
                    return false;
            }
        }

        private static bool Binary(BinaryOperator op, object? left, object? right, out object? value)
        {
            value = null;
            switch (left, right)
            {
                case (long a, long b):
                    switch (op)
                    {
                        case BinaryOperator.Add: value = a + b; return true;
                        case BinaryOperator.Subtract: value = a - b; return true;
                        case BinaryOperator.Multiply: value = a * b; return true;
                        // An int division is folded only when it has no remainder, a modulo only of non-negative
                        // numbers: how TradingView rounds the other cases is not measured here.
                        case BinaryOperator.Divide when b != 0 && a % b == 0: value = a / b; return true;
                        case BinaryOperator.Modulo when b > 0 && a >= 0: value = a % b; return true;
                        default: return Compare(op, a.CompareTo(b), out value);
                    }
                case (long or double, long or double):
                {
                    double a = Convert.ToDouble(left, CultureInfo.InvariantCulture), b = Convert.ToDouble(right, CultureInfo.InvariantCulture);
                    switch (op)
                    {
                        case BinaryOperator.Add: value = a + b; return true;
                        case BinaryOperator.Subtract: value = a - b; return true;
                        case BinaryOperator.Multiply: value = a * b; return true;
                        case BinaryOperator.Divide when b != 0: value = a / b; return true;
                        case BinaryOperator.Modulo when b > 0 && a >= 0: value = a % b; return true;
                        default: return Compare(op, a.CompareTo(b), out value);
                    }
                }
                case (string a, string b):
                    if (op == BinaryOperator.Add)
                    {
                        value = a + b;
                        return true;
                    }
                    if (op is BinaryOperator.Equal or BinaryOperator.NotEqual)
                    {
                        value = (a == b) == (op == BinaryOperator.Equal);
                        return true;
                    }
                    return false;
                case (bool a, bool b):
                    switch (op)
                    {
                        case BinaryOperator.And: value = a && b; return true;
                        case BinaryOperator.Or: value = a || b; return true;
                        case BinaryOperator.Equal: value = a == b; return true;
                        case BinaryOperator.NotEqual: value = a != b; return true;
                        default: return false;
                    }
                default:
                    return false;
            }
        }

        private static bool Compare(BinaryOperator op, int comparison, out object? value)
        {
            value = op switch
            {
                BinaryOperator.Equal => comparison == 0,
                BinaryOperator.NotEqual => comparison != 0,
                BinaryOperator.Less => comparison < 0,
                BinaryOperator.LessEqual => comparison <= 0,
                BinaryOperator.Greater => comparison > 0,
                BinaryOperator.GreaterEqual => comparison >= 0,
                _ => null,
            };
            return value is not null;
        }

        // ---------------------------------------------------------------------------------------------------------
        // Source text

        /// <summary>An expression as Pine source text on one line (blocks are shown as `...`), for the manifest and
        /// for messages.</summary>
        public static string Text(Expression e)
        {
            var sb = new StringBuilder();
            Append(sb, e);
            return sb.ToString();
        }

        private static void Append(StringBuilder sb, Expression e)
        {
            switch (e)
            {
                case LiteralExpression { Kind: LiteralKind.String } l:
                    sb.Append('"');
                    foreach (char ch in l.Text)
                        sb.Append(ch switch
                        {
                            '"' => "\\\"",
                            '\\' => "\\\\",
                            '\n' => "\\n",
                            '\t' => "\\t",
                            _ => ch.ToString(),
                        });
                    sb.Append('"');
                    break;
                case LiteralExpression l:
                    sb.Append(l.Text);
                    break;
                case NameExpression n:
                    sb.Append(n.Name);
                    break;
                case MemberAccessExpression m:
                    Wrapped(sb, m.Target, simpleOnly: true);
                    sb.Append('.').Append(m.Member);
                    break;
                case HistoryExpression h:
                    Wrapped(sb, h.Target, simpleOnly: true);
                    sb.Append('[');
                    Append(sb, h.Offset);
                    sb.Append(']');
                    break;
                case UnaryExpression u:
                    sb.Append(u.Operator switch { UnaryOperator.Not => "not ", UnaryOperator.Minus => "-", _ => "+" });
                    Wrapped(sb, u.Operand, simpleOnly: false);
                    break;
                case BinaryExpression b:
                    Wrapped(sb, b.Left, simpleOnly: false);
                    sb.Append(' ').Append(Symbol(b.Operator)).Append(' ');
                    Wrapped(sb, b.Right, simpleOnly: false);
                    break;
                case ConditionalExpression c:
                    Wrapped(sb, c.Condition, simpleOnly: false);
                    sb.Append(" ? ");
                    Wrapped(sb, c.WhenTrue, simpleOnly: false);
                    sb.Append(" : ");
                    Wrapped(sb, c.WhenFalse, simpleOnly: false);
                    break;
                case CallExpression c:
                    Wrapped(sb, c.Callee, simpleOnly: true);
                    if (c.TypeArguments.Count > 0)
                        sb.Append('<').Append(string.Join(", ", c.TypeArguments.Select(TypeText))).Append('>');
                    sb.Append('(');
                    for (int i = 0; i < c.Arguments.Count; i++)
                    {
                        if (i > 0)
                            sb.Append(", ");
                        if (c.Arguments[i].Name is string name)
                            sb.Append(name).Append(" = ");
                        Append(sb, c.Arguments[i].Value);
                    }
                    sb.Append(')');
                    break;
                case TupleExpression t:
                    sb.Append('[');
                    for (int i = 0; i < t.Elements.Count; i++)
                    {
                        if (i > 0)
                            sb.Append(", ");
                        Append(sb, t.Elements[i]);
                    }
                    sb.Append(']');
                    break;
                default:
                    sb.Append("...");
                    break;
            }
        }

        /// <summary>Appends a sub-expression, in parentheses when it is an operator expression (and, with
        /// <paramref name="simpleOnly"/>, anything but a name, member, call, history read or literal).</summary>
        private static void Wrapped(StringBuilder sb, Expression e, bool simpleOnly)
        {
            bool wrap = e is BinaryExpression or ConditionalExpression || simpleOnly && e is UnaryExpression;
            if (wrap)
                sb.Append('(');
            Append(sb, e);
            if (wrap)
                sb.Append(')');
        }

        private static string TypeText(TypeReference t) =>
            t.Name + (t.TypeArguments.Count > 0 ? "<" + string.Join(", ", t.TypeArguments.Select(TypeText)) + ">" : "") + (t.IsArray ? "[]" : "");

        private static string Symbol(BinaryOperator op) => op switch
        {
            BinaryOperator.Or => "or",
            BinaryOperator.And => "and",
            BinaryOperator.Equal => "==",
            BinaryOperator.NotEqual => "!=",
            BinaryOperator.Less => "<",
            BinaryOperator.LessEqual => "<=",
            BinaryOperator.Greater => ">",
            BinaryOperator.GreaterEqual => ">=",
            BinaryOperator.Add => "+",
            BinaryOperator.Subtract => "-",
            BinaryOperator.Multiply => "*",
            BinaryOperator.Divide => "/",
            BinaryOperator.Modulo => "%",
            _ => op.ToString(),
        };
    }
}
