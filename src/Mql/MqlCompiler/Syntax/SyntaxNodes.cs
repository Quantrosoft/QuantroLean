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

namespace QuantroLean.Mql.Syntax
{
    // The syntax tree of an MQL4/MQL5 source file. MQL is a C-style language: a file is a list of top-level
    // declarations (preprocessor directives, functions, globals, structs/classes, enums); inside a function body are
    // C statements. Every node keeps the 1-based line and column of its first token for diagnostics.

    /// <summary>Base of every node: its start position in the source.</summary>
    public abstract class MqlSyntax
    {
        public int Line { get; set; }
        public int Column { get; set; }
    }

    /// <summary>A whole source file: its declarations and whether it is MQL5 (`.mq5`) or MQL4 (`.mq4`).</summary>
    public sealed class MqlFile : MqlSyntax
    {
        public required string FileName { get; init; }
        public required bool IsMql5 { get; init; }
        public List<Declaration> Declarations { get; } = new List<Declaration>();
    }

    // ---- Types --------------------------------------------------------------------------------------------------

    /// <summary>A type reference: a name (`int`, `double`, a struct/class/enum name) with qualifiers. Array-ness and
    /// reference-ness belong to the declarator / parameter, not the base type.</summary>
    public sealed class TypeRef : MqlSyntax
    {
        public required string Name { get; init; }
        public bool IsConst { get; init; }
        /// <summary>Template arguments of a generic type (MQL5, e.g. <c>CArrayObj</c> has none but user templates do);
        /// empty for a plain type.</summary>
        public List<TypeRef> TypeArguments { get; } = new List<TypeRef>();
    }

    // ---- Declarations -------------------------------------------------------------------------------------------

    public abstract class Declaration : MqlSyntax { }

    /// <summary>A preprocessor directive, kept as its raw text plus a parsed kind for the common ones.</summary>
    public sealed class PreprocessorDecl : Declaration
    {
        public required string Kind { get; init; }     // property, include, define, import, ifdef, ... (lowercased first word)
        public required string Text { get; init; }     // the whole directive after the '#'
    }

    [Flags]
    public enum VarStorage
    {
        None = 0,
        Const = 1,
        Static = 2,
        Input = 4,      // input: an optimizer parameter
        Sinput = 8,     // sinput: an input NOT swept by the optimizer
        Extern = 16,    // extern: the MQL4 form of an input
    }

    /// <summary>One declared name in a variable declaration: its array dimensions (null = scalar; an empty expression
    /// means <c>[]</c> with no size) and its initializer.</summary>
    public sealed class Declarator : MqlSyntax
    {
        public required string Name { get; init; }
        /// <summary>One entry per <c>[...]</c>; the entry is null for an empty <c>[]</c>.</summary>
        public List<Expression?> ArrayDimensions { get; } = new List<Expression?>();
        public Expression? Initializer { get; set; }
        /// <summary>A brace initializer <c>{ 1, 2, 3 }</c> (for arrays/structs); null when absent.</summary>
        public List<Expression>? BraceInitializer { get; set; }
    }

    /// <summary>A variable declaration, at file scope (a global or input) or as a statement.</summary>
    public sealed class VariableDecl : Declaration
    {
        public required TypeRef Type { get; init; }
        public VarStorage Storage { get; init; }
        public List<Declarator> Declarators { get; } = new List<Declarator>();
    }

    /// <summary>A function parameter.</summary>
    public sealed class Parameter : MqlSyntax
    {
        public required TypeRef Type { get; init; }
        public required string Name { get; init; }
        public bool IsReference { get; init; }      // Type &name
        public bool IsConst { get; init; }
        /// <summary>Array dimensions of a parameter (<c>double &amp;buf[]</c>); null for a scalar.</summary>
        public List<Expression?>? ArrayDimensions { get; set; }
        public Expression? DefaultValue { get; set; }
    }

    /// <summary>A function declaration or definition (a prototype has a null <see cref="Body"/>).</summary>
    public sealed class FunctionDecl : Declaration
    {
        public required TypeRef ReturnType { get; init; }
        public required string Name { get; init; }
        /// <summary>The class a method belongs to when it is defined out of line (<c>void CFoo::Bar()</c>); null for a
        /// free function or an in-class definition.</summary>
        public string? QualifierClass { get; set; }
        public List<Parameter> Parameters { get; } = new List<Parameter>();
        public bool IsStatic { get; init; }
        public bool IsVirtual { get; init; }
        public bool IsConst { get; init; }          // a const method
        public BlockStmt? Body { get; set; }
        /// <summary>A constructor's member-initializer list (<c>: m_a(0), m_b(x)</c>): each member name with its single
        /// initializer expression (null for empty parens). Emitted as assignments at the start of the ctor body.</summary>
        public List<(string Name, Expression? Value)> MemberInits { get; } = new();
    }

    public enum AggregateKind { Struct, Class }

    /// <summary>A struct or class declaration (MQL5; MQL4 has structs only).</summary>
    public sealed class AggregateDecl : Declaration
    {
        public required AggregateKind Kind { get; init; }
        public required string Name { get; init; }
        public string? BaseName { get; set; }       // single inheritance
        public List<Declaration> Members { get; } = new List<Declaration>();   // fields (VariableDecl) and methods (FunctionDecl)
        /// <summary>True for a forward declaration (<c>class CFoo;</c>) with no body.</summary>
        public bool IsForward { get; init; }
    }

    /// <summary>One member of an enum: its name and an optional explicit value.</summary>
    public sealed class EnumMember : MqlSyntax
    {
        public required string Name { get; init; }
        public Expression? Value { get; set; }
    }

    public sealed class EnumDecl : Declaration
    {
        public string? Name { get; init; }          // an anonymous enum has none
        public List<EnumMember> Members { get; } = new List<EnumMember>();
    }

    // ---- Statements ---------------------------------------------------------------------------------------------

    public abstract class Statement : MqlSyntax { }

    public sealed class BlockStmt : Statement
    {
        public List<Statement> Statements { get; } = new List<Statement>();
    }

    /// <summary>A local variable declaration statement.</summary>
    public sealed class VarDeclStmt : Statement
    {
        public required VariableDecl Declaration { get; init; }
    }

    public sealed class ExpressionStmt : Statement
    {
        public required Expression Expression { get; init; }
    }

    public sealed class IfStmt : Statement
    {
        public required Expression Condition { get; init; }
        public required Statement Then { get; init; }
        public Statement? Else { get; set; }
    }

    public sealed class ForStmt : Statement
    {
        public Statement? Init { get; set; }        // a declaration or an expression statement, or null
        public Expression? Condition { get; set; }
        public Expression? Step { get; set; }
        public required Statement Body { get; init; }
    }

    public sealed class WhileStmt : Statement
    {
        public required Expression Condition { get; init; }
        public required Statement Body { get; init; }
    }

    public sealed class DoWhileStmt : Statement
    {
        public required Statement Body { get; init; }
        public required Expression Condition { get; init; }
    }

    public sealed class SwitchCase : MqlSyntax
    {
        /// <summary>The case label expression; null for <c>default</c>.</summary>
        public Expression? Label { get; set; }
        public List<Statement> Statements { get; } = new List<Statement>();
    }

    public sealed class SwitchStmt : Statement
    {
        public required Expression Subject { get; init; }
        public List<SwitchCase> Cases { get; } = new List<SwitchCase>();
    }

    public sealed class ReturnStmt : Statement
    {
        public Expression? Value { get; set; }
    }

    public sealed class BreakStmt : Statement { }
    public sealed class ContinueStmt : Statement { }
    public sealed class EmptyStmt : Statement { }

    /// <summary>MQL5 <c>delete ptr;</c>.</summary>
    public sealed class DeleteStmt : Statement
    {
        public required Expression Operand { get; init; }
    }

    // ---- Expressions --------------------------------------------------------------------------------------------

    public abstract class Expression : MqlSyntax { }

    public enum LiteralKind { Int, Float, String, Char, Color, DateTime, Bool, Null }

    public sealed class LiteralExpr : Expression
    {
        public required LiteralKind Kind { get; init; }
        /// <summary>The literal's raw text (for int/float/color/datetime) or decoded value (string/char); for Bool the
        /// text "true"/"false"; for Null the text "NULL".</summary>
        public required string Text { get; init; }
    }

    public sealed class NameExpr : Expression
    {
        public required string Name { get; init; }
    }

    /// <summary>The predefined <c>this</c> (MQL5).</summary>
    public sealed class ThisExpr : Expression { }

    public sealed class UnaryExpr : Expression
    {
        public required TokenKind Op { get; init; }     // Plus, Minus, Not, Tilde, Increment, Decrement, Amp (address-of)
        public required Expression Operand { get; init; }
        public bool IsPostfix { get; init; }            // only for ++ / --
    }

    public sealed class BinaryExpr : Expression
    {
        public required TokenKind Op { get; init; }
        public required Expression Left { get; init; }
        public required Expression Right { get; init; }
    }

    public sealed class AssignExpr : Expression
    {
        public required TokenKind Op { get; init; }     // Assign, PlusAssign, ...
        public required Expression Target { get; init; }
        public required Expression Value { get; init; }
    }

    public sealed class TernaryExpr : Expression
    {
        public required Expression Condition { get; init; }
        public required Expression Then { get; init; }
        public required Expression Else { get; init; }
    }

    public sealed class CallExpr : Expression
    {
        public required Expression Callee { get; init; }
        public List<Expression> Arguments { get; } = new List<Expression>();
    }

    public sealed class IndexExpr : Expression
    {
        public required Expression Target { get; init; }
        public required Expression Index { get; init; }
    }

    public sealed class MemberExpr : Expression
    {
        public required Expression Target { get; init; }
        public required string Name { get; init; }
    }

    /// <summary>A scope-qualified name <c>Class::member</c> (MQL5), also <c>::global</c> for the global scope.</summary>
    public sealed class ScopeExpr : Expression
    {
        public string? Qualifier { get; init; }         // null for a leading ::name
        public required string Name { get; init; }
    }

    /// <summary>A C-style cast <c>(type)expr</c>.</summary>
    public sealed class CastExpr : Expression
    {
        public required TypeRef Type { get; init; }
        public required Expression Operand { get; init; }
    }

    /// <summary>MQL5 <c>new Type</c> / <c>new Type(args)</c>.</summary>
    public sealed class NewExpr : Expression
    {
        public required TypeRef Type { get; init; }
        public List<Expression> Arguments { get; } = new List<Expression>();
    }

    public sealed class SizeofExpr : Expression
    {
        /// <summary>A type operand (<c>sizeof(int)</c>); null when the operand is an expression.</summary>
        public TypeRef? Type { get; set; }
        public Expression? Operand { get; set; }
    }
}
