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
using System.Linq;

namespace QuantroLean.Pine.Syntax
{
    /// <summary>Walks the syntax tree.</summary>
    internal static class SyntaxWalk
    {
        /// <summary>The nodes directly below a node, in the order of the source.</summary>
        internal static IEnumerable<SyntaxNode> Children(SyntaxNode node)
        {
            switch (node)
            {
                case ScriptNode s: return s.Statements;
                case Block b: return b.Statements;
                case VariableDeclaration d: return new SyntaxNode[] { d.Initializer };
                case Reassignment r: return new SyntaxNode[] { r.Target, r.Value };
                case CompoundAssignment c: return new SyntaxNode[] { c.Target, c.Value };
                case ExpressionStatement e: return new SyntaxNode[] { e.Expression };
                case BinaryExpression b: return new SyntaxNode[] { b.Left, b.Right };
                case UnaryExpression u: return new SyntaxNode[] { u.Operand };
                case ConditionalExpression c: return new SyntaxNode[] { c.Condition, c.WhenTrue, c.WhenFalse };
                case MemberAccessExpression m: return new SyntaxNode[] { m.Target };
                case HistoryExpression h: return new SyntaxNode[] { h.Target, h.Offset };
                case CallExpression c: return new SyntaxNode[] { c.Callee }.Concat(c.Arguments.Select(a => a.Value));
                case TupleExpression t: return t.Elements;
                case IfExpression i: return i.Else is null ? new SyntaxNode[] { i.Condition, i.Then } : new SyntaxNode[] { i.Condition, i.Then, i.Else };
                case ForToExpression f: return f.Step is null ? new SyntaxNode[] { f.From, f.To, f.Body } : new SyntaxNode[] { f.From, f.To, f.Step, f.Body };
                case ForInExpression f: return new SyntaxNode[] { f.Iterable, f.Body };
                case WhileExpression w: return new SyntaxNode[] { w.Condition, w.Body };
                case SwitchExpression s: return (s.Subject is null ? Array.Empty<SyntaxNode>() : new SyntaxNode[] { s.Subject })
                    .Concat(s.Cases.SelectMany(c => c.Pattern is null ? new SyntaxNode[] { c.Body } : new SyntaxNode[] { c.Pattern, c.Body }));
                case OnceExpression o: return o.Condition is null ? new SyntaxNode[] { o.Body } : new SyntaxNode[] { o.Condition, o.Body };
                default: return Array.Empty<SyntaxNode>();
            }
        }

        /// <summary>The node and every node below it.</summary>
        internal static IEnumerable<SyntaxNode> Descendants(SyntaxNode node) =>
            new[] { node }.Concat(Children(node).SelectMany(Descendants));
    }
}
