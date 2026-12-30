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

namespace QuantroLean.Pine.Syntax
{
    // The syntax tree of a Pine script. Statements are the lines of a script or block; `if`, `for`, `while`, `switch`
    // and `once` are expressions (their last statement is their value), as in Pine itself. Every node keeps the 1-based
    // line and column of its first token for diagnostics.

    /// <summary>Base of every node: its start position in the source.</summary>
    public abstract class SyntaxNode
    {
        public int Line { get; set; }
        public int Column { get; set; }
        /// <summary>The file the node was parsed from when it is not the script's own file (the code of an imported
        /// library, see <see cref="Binding.ImportLinker"/>); null for the script's own nodes.</summary>
        public string? SourceFile { get; set; }
    }

    /// <summary>A whole script: its `//@version` (null when the annotation is absent) and its top-level statements.</summary>
    public sealed class ScriptNode : SyntaxNode
    {
        public required string FileName { get; init; }
        public int? Version { get; init; }
        /// <summary>The `//@version` a v1 to v4 script was written in when <see cref="Binding.LegacyUpgrader"/>
        /// rewrote it into this v5 tree; null for a tree as parsed.</summary>
        public int? UpgradedFrom { get; init; }
        public List<Statement> Statements { get; } = new List<Statement>();

        /// <summary>The `//@version` of every library whose code <see cref="Binding.ImportLinker"/> copied in, by the
        /// library's file (the <see cref="SyntaxNode.SourceFile"/> of the copies). A library is published, and so
        /// compiled, on its own in its own version: v6 scripts that TradingView compiles import v5 libraries
        /// (pynecore-strategies, the TradingView-verified scripts importing TradingView/ta/5 and others), so its code
        /// is bound and generated with its own version's rules.</summary>
        public Dictionary<string, int> LibraryVersions { get; } = new Dictionary<string, int>(StringComparer.Ordinal);

        /// <summary>The built-in function a linked library's own function hides only in part, by the name the linker
        /// gave that function (its library prefix and its name): as in a script, a user function named like a built-in
        /// overloads it, and the library's calls with other arguments reach the built-in.</summary>
        public Dictionary<string, string> LibraryBuiltinNames { get; } = new Dictionary<string, string>(StringComparer.Ordinal);

        /// <summary>The Pine version whose rules apply to <paramref name="node"/>: its library's for linked library
        /// code, else the script's.</summary>
        public int VersionOf(SyntaxNode node) =>
            node.SourceFile is { } file && LibraryVersions.TryGetValue(file, out int version) ? version : Version ?? 1;
    }

    /// <summary>An indented block of statements, or the single statement of a one-line body.</summary>
    public sealed class Block : SyntaxNode
    {
        public List<Statement> Statements { get; } = new List<Statement>();
    }

    public abstract class Statement : SyntaxNode
    {
        /// <summary>`//@...` lines written directly above the statement (without the `//@`).</summary>
        public IReadOnlyList<string> Annotations { get; set; } = Array.Empty<string>();
    }

    /// <summary>`var` keeps the value across bars, `varip` also across intrabar updates.</summary>
    public enum DeclarationMode { None, Var, Varip }

    /// <summary>Pine's type qualifiers in declarations and parameters (`const`, `input`, `simple`, `series`).</summary>
    public enum TypeQualifier { None, Const, Input, Simple, Series }

    /// <summary>A type as written: `float`, `array&lt;float&gt;`, `map&lt;string, int&gt;`, `line[]`, `lib.Point`.</summary>
    public sealed class TypeReference : SyntaxNode
    {
        public required string Name { get; init; }
        public List<TypeReference> TypeArguments { get; } = new List<TypeReference>();
        public bool IsArray { get; set; }

        public override string ToString() =>
            Name + (TypeArguments.Count > 0 ? "<" + string.Join(", ", TypeArguments) + ">" : "") + (IsArray ? "[]" : "");
    }

    /// <summary>`[export] [var|varip] [qualifier] [type] name = expr` or the tuple form `[a, b] = expr`.</summary>
    public sealed class VariableDeclaration : Statement
    {
        public bool IsExport { get; init; }
        public DeclarationMode Mode { get; init; }
        public TypeQualifier Qualifier { get; init; }
        public TypeReference? Type { get; init; }
        public List<string> Names { get; } = new List<string>();
        public bool IsTuple { get; init; }
        public required Expression Initializer { get; init; }
    }

    /// <summary>`target := value`.</summary>
    public sealed class Reassignment : Statement
    {
        public required Expression Target { get; init; }
        public required Expression Value { get; init; }
    }

    public enum CompoundOperator { Add, Subtract, Multiply, Divide, Modulo }

    /// <summary>`target += value` and the other compound assignments.</summary>
    public sealed class CompoundAssignment : Statement
    {
        public required Expression Target { get; init; }
        public CompoundOperator Operator { get; init; }
        public required Expression Value { get; init; }
    }

    /// <summary>A parameter of a user function: `[qualifier] [type] name [= default]`.</summary>
    public sealed class Parameter : SyntaxNode
    {
        public TypeQualifier Qualifier { get; init; }
        public TypeReference? Type { get; init; }
        public required string Name { get; init; }
        public Expression? Default { get; init; }
    }

    /// <summary>`[export] [method] name(params) => body`; a one-line body is a block with one statement.</summary>
    public sealed class FunctionDefinition : Statement
    {
        public bool IsExport { get; init; }
        public bool IsMethod { get; init; }
        public required string Name { get; init; }
        public required List<Parameter> Parameters { get; init; }
        public required Block Body { get; init; }
    }

    /// <summary>A field of a user-defined type: `[varip] [type] name [= default]`.</summary>
    public sealed class TypeField : SyntaxNode
    {
        public bool IsVarip { get; init; }
        public TypeReference? Type { get; init; }
        public required string Name { get; init; }
        public Expression? Default { get; init; }
    }

    /// <summary>`[export] type Name` with its indented fields.</summary>
    public sealed class TypeDefinition : Statement
    {
        public bool IsExport { get; init; }
        public required string Name { get; init; }
        public List<TypeField> Fields { get; } = new List<TypeField>();
    }

    /// <summary>A member of an enum: `name [= "title"]`.</summary>
    public sealed class EnumMember : SyntaxNode
    {
        public required string Name { get; init; }
        public Expression? Title { get; init; }
    }

    /// <summary>`[export] enum Name` with its indented members.</summary>
    public sealed class EnumDefinition : Statement
    {
        public bool IsExport { get; init; }
        public required string Name { get; init; }
        public List<EnumMember> Members { get; } = new List<EnumMember>();
    }

    /// <summary>`import user/library/version [as alias]`.</summary>
    public sealed class ImportStatement : Statement
    {
        public required string User { get; init; }
        public required string Library { get; init; }
        public int Version { get; init; }
        public string? Alias { get; init; }
    }

    /// <summary>A statement that is an expression: a call such as `plot(close)`, or a control structure.</summary>
    public sealed class ExpressionStatement : Statement
    {
        public required Expression Expression { get; init; }
    }

    public sealed class BreakStatement : Statement { }

    public sealed class ContinueStatement : Statement { }

    public abstract class Expression : SyntaxNode { }

    public enum BinaryOperator
    {
        Or, And,
        Equal, NotEqual,
        Less, LessEqual, Greater, GreaterEqual,
        Add, Subtract,
        Multiply, Divide, Modulo,
    }

    public sealed class BinaryExpression : Expression
    {
        public required Expression Left { get; init; }
        public BinaryOperator Operator { get; init; }
        public required Expression Right { get; init; }
    }

    public enum UnaryOperator { Not, Plus, Minus }

    public sealed class UnaryExpression : Expression
    {
        public UnaryOperator Operator { get; init; }
        public required Expression Operand { get; init; }
    }

    /// <summary>`condition ? whenTrue : whenFalse`.</summary>
    public sealed class ConditionalExpression : Expression
    {
        public required Expression Condition { get; init; }
        public required Expression WhenTrue { get; init; }
        public required Expression WhenFalse { get; init; }
    }

    public enum LiteralKind { Int, Float, String, Bool, Color }

    /// <summary>A literal; <see cref="Text"/> is the source text, for strings the unescaped value.</summary>
    public sealed class LiteralExpression : Expression
    {
        public LiteralKind Kind { get; init; }
        public required string Text { get; init; }
    }

    /// <summary>A plain name (a variable, a parameter, a built-in such as `close` or `na`, or a namespace).</summary>
    public sealed class NameExpression : Expression
    {
        public required string Name { get; init; }
    }

    /// <summary>`target.member`: namespaces (`ta.sma`), fields of objects, and methods before their call.</summary>
    public sealed class MemberAccessExpression : Expression
    {
        public required Expression Target { get; init; }
        public required string Member { get; init; }
    }

    /// <summary>`target[offset]`: the value of a series `offset` bars back.</summary>
    public sealed class HistoryExpression : Expression
    {
        public required Expression Target { get; init; }
        public required Expression Offset { get; init; }
    }

    /// <summary>An argument of a call, positional or named (`title = "x"`).</summary>
    public sealed class Argument : SyntaxNode
    {
        public string? Name { get; init; }
        public required Expression Value { get; init; }
    }

    /// <summary>`callee(args)` or `callee&lt;T&gt;(args)` (`array.new&lt;float&gt;(0)`).</summary>
    public sealed class CallExpression : Expression
    {
        public required Expression Callee { get; init; }
        public List<TypeReference> TypeArguments { get; init; } = new List<TypeReference>();
        public List<Argument> Arguments { get; } = new List<Argument>();

        /// <summary>The first positional argument after a named one, or null. User manual, "Built-ins": the order of arguments is
        /// free "only if you use [keyword arguments] for all your arguments", only the first ones can be positional.</summary>
        public Argument? Misplaced => Arguments.SkipWhile(a => a.Name is null).FirstOrDefault(a => a.Name is null);

        internal const string MisplacedMessage = "a positional argument after a named one";
    }

    /// <summary>`[a, b]`: a tuple in a return position, a tuple declaration's right side, or an argument.</summary>
    public sealed class TupleExpression : Expression
    {
        public List<Expression> Elements { get; } = new List<Expression>();
    }

    /// <summary>`if cond` block [`else` block]; `else if` is an else block holding one if-expression.</summary>
    public sealed class IfExpression : Expression
    {
        public required Expression Condition { get; init; }
        public required Block Then { get; init; }
        public Block? Else { get; init; }
        /// <summary>Written as `else if`: its condition belongs to the statement the chain begins with.</summary>
        public bool ElseIf { get; init; }
    }

    /// <summary>`for [var] [type] counter = from to to [by step]` block.</summary>
    public sealed class ForToExpression : Expression
    {
        /// <summary>`var` or `varip` written before the counter (`for var j = ...`), else None.</summary>
        public DeclarationMode CounterMode { get; init; }
        /// <summary>The declared type of the counter (`for int i = ...`), or null.</summary>
        public TypeReference? CounterType { get; init; }
        public required string Counter { get; init; }
        public required Expression From { get; init; }
        public required Expression To { get; init; }
        public Expression? Step { get; init; }
        public required Block Body { get; init; }
    }

    /// <summary>`for [var] [type] item in collection` or `for [index, item] in collection` block.</summary>
    public sealed class ForInExpression : Expression
    {
        /// <summary>`var` or `varip` written before the single target, else None.</summary>
        public DeclarationMode CounterMode { get; init; }
        /// <summary>The declared type of the single target (`for float v in values`), or null.</summary>
        public TypeReference? CounterType { get; init; }
        public List<string> Targets { get; } = new List<string>();
        public required Expression Iterable { get; init; }
        public required Block Body { get; init; }
    }

    /// <summary>`while cond` block.</summary>
    public sealed class WhileExpression : Expression
    {
        public required Expression Condition { get; init; }
        public required Block Body { get; init; }
    }

    /// <summary>One case of a switch: `pattern => body` or the default `=> body`.</summary>
    public sealed class SwitchCase : SyntaxNode
    {
        public Expression? Pattern { get; init; }
        public required Block Body { get; init; }
    }

    /// <summary>`switch [subject]` with its cases.</summary>
    public sealed class SwitchExpression : Expression
    {
        public Expression? Subject { get; init; }
        public List<SwitchCase> Cases { get; } = new List<SwitchCase>();
    }

    /// <summary>Pine v6 `once [condition]` block: runs the first time the condition is true.</summary>
    public sealed class OnceExpression : Expression
    {
        public Expression? Condition { get; init; }
        public required Block Body { get; init; }
    }
}
