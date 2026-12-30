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
using System.Linq;

namespace QuantroLean.Pine.Syntax
{
    /// <summary>
    /// Copies a syntax tree node by node; a derived class overrides the hooks for the names, member accesses, calls and
    /// type references it changes. Every copy keeps the line and column of its original and gets <see cref="SourceFile"/>
    /// when one is set. The rewriter tracks the names declared in the scopes it passes through (parameters, local
    /// variables, loop counters), so a hook can tell a local name from a global one: scope 0 is the script's top level.
    /// </summary>
    public abstract class SyntaxRewriter
    {
        private readonly List<HashSet<string>> _scopes = new List<HashSet<string>> { new HashSet<string>(StringComparer.Ordinal) };

        /// <summary>The file the copied nodes come from, set on every copy; null keeps the originals' files.</summary>
        protected string? SourceFile { get; set; }

        /// <summary>True at the script's top level (no function, block or loop around).</summary>
        protected bool AtTopLevel => _scopes.Count == 1;

        /// <summary>True when <paramref name="name"/> is declared in a scope inside the top level.</summary>
        protected bool IsLocal(string name)
        {
            for (int i = _scopes.Count - 1; i >= 1; i--)
                if (_scopes[i].Contains(name))
                    return true;
            return false;
        }

        private void Declare(string name) => _scopes[^1].Add(name);

        private void Push(IEnumerable<string>? names = null) =>
            _scopes.Add(names is null ? new HashSet<string>(StringComparer.Ordinal) : new HashSet<string>(names, StringComparer.Ordinal));

        private void Pop() => _scopes.RemoveAt(_scopes.Count - 1);

        protected T At<T>(T node, SyntaxNode from) where T : SyntaxNode
        {
            node.Line = from.Line;
            node.Column = from.Column;
            node.SourceFile = SourceFile ?? from.SourceFile;
            return node;
        }

        // --- hooks ----------------------------------------------------------------------------------------------------

        /// <summary>The name a declaration gets in the copy (variables, functions, types, enums, parameters, loop
        /// counters); <paramref name="topLevel"/> tells a top-level declaration from a local one.</summary>
        protected virtual string DeclaredName(string name, bool topLevel) => name;

        /// <summary>The name a type reference gets in the copy (`Point`, `lib.Point`).</summary>
        protected virtual string TypeName(string name) => name;

        /// <summary>The copy of a name used as a value.</summary>
        protected virtual Expression Name(NameExpression n) => At(new NameExpression { Name = n.Name }, n);

        /// <summary>The copy of `target.member` (not as a callee: see <see cref="Call"/>).</summary>
        protected virtual Expression Member(MemberAccessExpression m) =>
            At(new MemberAccessExpression { Target = Expression(m.Target), Member = m.Member }, m);

        /// <summary>The copy of a callee: a name, a member access or any other expression.</summary>
        protected virtual Expression Callee(Expression callee) => callee switch
        {
            NameExpression n => At(new NameExpression { Name = n.Name }, n),
            _ => Expression(callee),
        };

        /// <summary>The copy of a call; by default the callee through <see cref="Callee"/>.</summary>
        protected virtual Expression Call(CallExpression c)
        {
            var call = At(new CallExpression { Callee = Callee(c.Callee), TypeArguments = c.TypeArguments.Select(Type).ToList() }, c);
            foreach (var a in c.Arguments)
                call.Arguments.Add(At(new Argument { Name = a.Name, Value = Expression(a.Value) }, a));
            return call;
        }

        // --- types ----------------------------------------------------------------------------------------------------

        public TypeReference Type(TypeReference t)
        {
            var copy = At(new TypeReference { Name = TypeName(t.Name), IsArray = t.IsArray }, t);
            copy.TypeArguments.AddRange(t.TypeArguments.Select(Type));
            return copy;
        }

        private TypeReference? TypeOrNull(TypeReference? t) => t is null ? null : Type(t);

        // --- statements -----------------------------------------------------------------------------------------------

        public virtual Statement Statement(Statement s)
        {
            Statement r;
            switch (s)
            {
                case VariableDeclaration v:
                {
                    var init = Expression(v.Initializer);
                    bool top = AtTopLevel;
                    var d = new VariableDeclaration
                    {
                        IsExport = v.IsExport, Mode = v.Mode, Qualifier = v.Qualifier, Type = TypeOrNull(v.Type), IsTuple = v.IsTuple,
                        Initializer = init,
                    };
                    foreach (var name in v.Names)
                    {
                        d.Names.Add(DeclaredName(name, top));
                        if (!top)
                            Declare(name);
                    }
                    r = d;
                    break;
                }
                case Reassignment a:
                    r = new Reassignment { Target = Expression(a.Target), Value = Expression(a.Value) };
                    break;
                case CompoundAssignment c:
                    r = new CompoundAssignment { Target = Expression(c.Target), Operator = c.Operator, Value = Expression(c.Value) };
                    break;
                case FunctionDefinition f:
                {
                    bool top = AtTopLevel;
                    var parameters = new List<Parameter>();
                    Push(f.Parameters.Select(p => p.Name));
                    foreach (var p in f.Parameters)
                        parameters.Add(At(new Parameter
                        {
                            Qualifier = p.Qualifier, Type = TypeOrNull(p.Type), Name = DeclaredName(p.Name, false),
                            Default = p.Default is null ? null : Expression(p.Default),
                        }, p));
                    var body = Block(f.Body, newScope: false);
                    Pop();
                    r = new FunctionDefinition
                    {
                        IsExport = f.IsExport, IsMethod = f.IsMethod, Name = f.IsMethod ? f.Name : DeclaredName(f.Name, top),
                        Parameters = parameters, Body = body,
                    };
                    break;
                }
                case TypeDefinition t:
                {
                    var type = new TypeDefinition { IsExport = t.IsExport, Name = DeclaredName(t.Name, AtTopLevel) };
                    foreach (var field in t.Fields)
                        type.Fields.Add(At(new TypeField
                        {
                            IsVarip = field.IsVarip, Type = TypeOrNull(field.Type), Name = field.Name,
                            Default = field.Default is null ? null : Expression(field.Default),
                        }, field));
                    r = type;
                    break;
                }
                case EnumDefinition e:
                {
                    var en = new EnumDefinition { IsExport = e.IsExport, Name = DeclaredName(e.Name, AtTopLevel) };
                    foreach (var member in e.Members)
                        en.Members.Add(At(new EnumMember { Name = member.Name, Title = member.Title is null ? null : Expression(member.Title) }, member));
                    r = en;
                    break;
                }
                case ImportStatement i:
                    r = new ImportStatement { User = i.User, Library = i.Library, Version = i.Version, Alias = i.Alias };
                    break;
                case ExpressionStatement e:
                    r = new ExpressionStatement { Expression = Expression(e.Expression) };
                    break;
                case BreakStatement:
                    r = new BreakStatement();
                    break;
                case ContinueStatement:
                    r = new ContinueStatement();
                    break;
                default:
                    throw new InvalidOperationException($"SyntaxRewriter: unknown statement {s.GetType().Name}");
            }
            r = At(r, s);
            r.Annotations = s.Annotations;
            return r;
        }

        public Block Block(Block b, bool newScope = true)
        {
            if (newScope)
                Push();
            var result = At(new Block(), b);
            foreach (var statement in b.Statements)
                result.Statements.Add(Statement(statement));
            if (newScope)
                Pop();
            return result;
        }

        // --- expressions ----------------------------------------------------------------------------------------------

        public Expression Expression(Expression e)
        {
            switch (e)
            {
                case NameExpression n:
                    return Name(n);
                case MemberAccessExpression m:
                    return Member(m);
                case CallExpression c:
                    return Call(c);
                case LiteralExpression l:
                    return At(new LiteralExpression { Kind = l.Kind, Text = l.Text }, l);
                case BinaryExpression x:
                    return At(new BinaryExpression { Left = Expression(x.Left), Operator = x.Operator, Right = Expression(x.Right) }, x);
                case UnaryExpression x:
                    return At(new UnaryExpression { Operator = x.Operator, Operand = Expression(x.Operand) }, x);
                case ConditionalExpression x:
                    return At(new ConditionalExpression { Condition = Expression(x.Condition), WhenTrue = Expression(x.WhenTrue), WhenFalse = Expression(x.WhenFalse) }, x);
                case HistoryExpression h:
                    return At(new HistoryExpression { Target = Expression(h.Target), Offset = Expression(h.Offset) }, h);
                case TupleExpression t:
                {
                    var tuple = At(new TupleExpression(), t);
                    foreach (var element in t.Elements)
                        tuple.Elements.Add(Expression(element));
                    return tuple;
                }
                case IfExpression i:
                    return At(new IfExpression { Condition = Expression(i.Condition), Then = Block(i.Then), Else = i.Else is null ? null : Block(i.Else), ElseIf = i.ElseIf }, i);
                case ForToExpression f:
                {
                    var from = Expression(f.From);
                    var to = Expression(f.To);
                    var step = f.Step is null ? null : Expression(f.Step);
                    Push(new[] { f.Counter });
                    var loop = new ForToExpression
                    {
                        CounterMode = f.CounterMode, CounterType = TypeOrNull(f.CounterType), Counter = DeclaredName(f.Counter, false),
                        From = from, To = to, Step = step, Body = Block(f.Body, newScope: false),
                    };
                    Pop();
                    return At(loop, f);
                }
                case ForInExpression f:
                {
                    var iterable = Expression(f.Iterable);
                    Push(f.Targets);
                    var loop = new ForInExpression { CounterMode = f.CounterMode, CounterType = TypeOrNull(f.CounterType), Iterable = iterable, Body = Block(f.Body, newScope: false) };
                    loop.Targets.AddRange(f.Targets.Select(t => DeclaredName(t, false)));
                    Pop();
                    return At(loop, f);
                }
                case WhileExpression w:
                    return At(new WhileExpression { Condition = Expression(w.Condition), Body = Block(w.Body) }, w);
                case SwitchExpression s:
                {
                    var sw = At(new SwitchExpression { Subject = s.Subject is null ? null : Expression(s.Subject) }, s);
                    foreach (var c in s.Cases)
                        sw.Cases.Add(At(new SwitchCase { Pattern = c.Pattern is null ? null : Expression(c.Pattern), Body = Block(c.Body) }, c));
                    return sw;
                }
                case OnceExpression o:
                    return At(new OnceExpression { Condition = o.Condition is null ? null : Expression(o.Condition), Body = Block(o.Body) }, o);
                default:
                    throw new InvalidOperationException($"SyntaxRewriter: unknown expression {e.GetType().Name}");
            }
        }
    }
}
