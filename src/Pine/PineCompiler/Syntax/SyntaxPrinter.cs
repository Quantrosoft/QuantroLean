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
using System.Text;

namespace QuantroLean.Pine.Syntax
{
    /// <summary>Prints a syntax tree as indented text, one node per line with its source position, for inspection
    /// and for tests that compare trees.</summary>
    public static class SyntaxPrinter
    {
        public static string Print(ScriptNode script)
        {
            var sb = new StringBuilder();
            sb.Append("Script version=").Append(script.Version?.ToString() ?? "none").Append(' ').AppendLine(script.FileName);
            foreach (var statement in script.Statements)
                PrintStatement(sb, statement, 1);
            return sb.ToString();
        }

        private static void Line(StringBuilder sb, int depth, string text, SyntaxNode node) =>
            sb.Append(' ', depth * 2).Append(text).Append(" @").Append(node.Line).Append(',').Append(node.Column).AppendLine();

        private static void PrintBlock(StringBuilder sb, Block block, int depth)
        {
            foreach (var statement in block.Statements)
                PrintStatement(sb, statement, depth);
        }

        private static string Mode(DeclarationMode mode) => mode switch
        {
            DeclarationMode.Var => " var",
            DeclarationMode.Varip => " varip",
            _ => "",
        };

        private static string Qualifier(TypeQualifier qualifier) =>
            qualifier == TypeQualifier.None ? "" : " " + qualifier.ToString().ToLowerInvariant();

        private static string ParameterText(Parameter p) =>
            $"{Qualifier(p.Qualifier).TrimStart()}{(p.Qualifier != TypeQualifier.None ? " " : "")}{(p.Type != null ? p.Type + " " : "")}{p.Name}{(p.Default != null ? " = ..." : "")}";

        private static void PrintStatement(StringBuilder sb, Statement statement, int depth)
        {
            switch (statement)
            {
                case VariableDeclaration v:
                    Line(sb, depth, $"Declare{(v.IsExport ? " export" : "")}{Mode(v.Mode)}{Qualifier(v.Qualifier)}{(v.Type != null ? " " + v.Type : "")} "
                        + (v.IsTuple ? "[" + string.Join(", ", v.Names) + "]" : v.Names[0]), v);
                    PrintExpression(sb, v.Initializer, depth + 1);
                    break;
                case Reassignment r:
                    Line(sb, depth, "Assign", r);
                    PrintExpression(sb, r.Target, depth + 1);
                    PrintExpression(sb, r.Value, depth + 1);
                    break;
                case CompoundAssignment c:
                    Line(sb, depth, $"Compound {c.Operator}", c);
                    PrintExpression(sb, c.Target, depth + 1);
                    PrintExpression(sb, c.Value, depth + 1);
                    break;
                case FunctionDefinition f:
                    Line(sb, depth, $"Function{(f.IsExport ? " export" : "")}{(f.IsMethod ? " method" : "")} {f.Name}({string.Join(", ", f.Parameters.Select(ParameterText))})", f);
                    PrintBlock(sb, f.Body, depth + 1);
                    break;
                case TypeDefinition t:
                    Line(sb, depth, $"Type{(t.IsExport ? " export" : "")} {t.Name}", t);
                    foreach (var field in t.Fields)
                    {
                        Line(sb, depth + 1, $"Field{(field.IsVarip ? " varip" : "")}{(field.Type != null ? " " + field.Type : "")} {field.Name}", field);
                        if (field.Default != null)
                            PrintExpression(sb, field.Default, depth + 2);
                    }
                    break;
                case EnumDefinition e:
                    Line(sb, depth, $"Enum{(e.IsExport ? " export" : "")} {e.Name}", e);
                    foreach (var member in e.Members)
                    {
                        Line(sb, depth + 1, $"Member {member.Name}", member);
                        if (member.Title != null)
                            PrintExpression(sb, member.Title, depth + 2);
                    }
                    break;
                case ImportStatement i:
                    Line(sb, depth, $"Import {i.User}/{i.Library}/{i.Version}{(i.Alias != null ? " as " + i.Alias : "")}", i);
                    break;
                case ExpressionStatement e:
                    PrintExpression(sb, e.Expression, depth);
                    break;
                case BreakStatement b:
                    Line(sb, depth, "Break", b);
                    break;
                case ContinueStatement c:
                    Line(sb, depth, "Continue", c);
                    break;
                default:
                    throw new InvalidOperationException($"unknown statement node {statement.GetType().Name}");
            }
        }

        private static void PrintExpression(StringBuilder sb, Expression expression, int depth)
        {
            switch (expression)
            {
                case LiteralExpression l:
                    Line(sb, depth, l.Kind == LiteralKind.String ? $"String \"{l.Text}\"" : $"{l.Kind} {l.Text}", l);
                    break;
                case NameExpression n:
                    Line(sb, depth, $"Name {n.Name}", n);
                    break;
                case MemberAccessExpression m:
                    Line(sb, depth, $"Member .{m.Member}", m);
                    PrintExpression(sb, m.Target, depth + 1);
                    break;
                case HistoryExpression h:
                    Line(sb, depth, "History", h);
                    PrintExpression(sb, h.Target, depth + 1);
                    PrintExpression(sb, h.Offset, depth + 1);
                    break;
                case CallExpression c:
                    Line(sb, depth, "Call" + (c.TypeArguments.Count > 0 ? "<" + string.Join(", ", c.TypeArguments) + ">" : ""), c);
                    PrintExpression(sb, c.Callee, depth + 1);
                    foreach (var argument in c.Arguments)
                    {
                        Line(sb, depth + 1, argument.Name != null ? $"Arg {argument.Name} =" : "Arg", argument);
                        PrintExpression(sb, argument.Value, depth + 2);
                    }
                    break;
                case BinaryExpression b:
                    Line(sb, depth, $"Binary {b.Operator}", b);
                    PrintExpression(sb, b.Left, depth + 1);
                    PrintExpression(sb, b.Right, depth + 1);
                    break;
                case UnaryExpression u:
                    Line(sb, depth, $"Unary {u.Operator}", u);
                    PrintExpression(sb, u.Operand, depth + 1);
                    break;
                case ConditionalExpression c:
                    Line(sb, depth, "Conditional", c);
                    PrintExpression(sb, c.Condition, depth + 1);
                    PrintExpression(sb, c.WhenTrue, depth + 1);
                    PrintExpression(sb, c.WhenFalse, depth + 1);
                    break;
                case TupleExpression t:
                    Line(sb, depth, "Tuple", t);
                    foreach (var element in t.Elements)
                        PrintExpression(sb, element, depth + 1);
                    break;
                case IfExpression i:
                    Line(sb, depth, "If", i);
                    PrintExpression(sb, i.Condition, depth + 1);
                    Line(sb, depth + 1, "Then", i.Then);
                    PrintBlock(sb, i.Then, depth + 2);
                    if (i.Else != null)
                    {
                        Line(sb, depth + 1, "Else", i.Else);
                        PrintBlock(sb, i.Else, depth + 2);
                    }
                    break;
                case ForToExpression f:
                    Line(sb, depth, $"ForTo{Mode(f.CounterMode)} {(f.CounterType != null ? f.CounterType + " " : "")}{f.Counter}", f);
                    PrintExpression(sb, f.From, depth + 1);
                    PrintExpression(sb, f.To, depth + 1);
                    if (f.Step != null)
                        PrintExpression(sb, f.Step, depth + 1);
                    Line(sb, depth + 1, "Body", f.Body);
                    PrintBlock(sb, f.Body, depth + 2);
                    break;
                case ForInExpression f:
                    Line(sb, depth, $"ForIn{Mode(f.CounterMode)} {(f.CounterType != null ? f.CounterType + " " : "")}[{string.Join(", ", f.Targets)}]", f);
                    PrintExpression(sb, f.Iterable, depth + 1);
                    Line(sb, depth + 1, "Body", f.Body);
                    PrintBlock(sb, f.Body, depth + 2);
                    break;
                case WhileExpression w:
                    Line(sb, depth, "While", w);
                    PrintExpression(sb, w.Condition, depth + 1);
                    Line(sb, depth + 1, "Body", w.Body);
                    PrintBlock(sb, w.Body, depth + 2);
                    break;
                case SwitchExpression s:
                    Line(sb, depth, "Switch", s);
                    if (s.Subject != null)
                        PrintExpression(sb, s.Subject, depth + 1);
                    foreach (var c in s.Cases)
                    {
                        Line(sb, depth + 1, c.Pattern != null ? "Case" : "Default", c);
                        if (c.Pattern != null)
                            PrintExpression(sb, c.Pattern, depth + 2);
                        Line(sb, depth + 2, "Body", c.Body);
                        PrintBlock(sb, c.Body, depth + 3);
                    }
                    break;
                case OnceExpression o:
                    Line(sb, depth, "Once", o);
                    if (o.Condition != null)
                        PrintExpression(sb, o.Condition, depth + 1);
                    Line(sb, depth + 1, "Body", o.Body);
                    PrintBlock(sb, o.Body, depth + 2);
                    break;
                default:
                    throw new InvalidOperationException($"unknown expression node {expression.GetType().Name}");
            }
        }
    }
}
