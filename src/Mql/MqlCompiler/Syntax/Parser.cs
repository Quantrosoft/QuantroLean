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
    /// <summary>
    /// Hand-written recursive-descent parser for MQL4/MQL5, with precedence climbing for binary operators. It accepts
    /// the C-style surface of both dialects: preprocessor directives, global/input variables, functions, structs,
    /// classes (MQL5), enums, and C statements and expressions. The declaration/expression ambiguity of C is resolved
    /// with a set of known type names (the primitive types plus every struct/class/enum the file declares); a word
    /// followed by another word, or by <c>*</c>/<c>&amp;</c>/<c>&lt;</c> then a word, in statement position also starts
    /// a declaration. A construct it does not accept stops the parse with the file, line and column.
    /// </summary>
    public sealed class Parser
    {
        private readonly IReadOnlyList<Token> _tokens;
        private readonly string _file;
        private int _pos;
        private readonly HashSet<string> _typeNames = new HashSet<string>(StringComparer.Ordinal);

        private static readonly HashSet<string> Primitives = new HashSet<string>(StringComparer.Ordinal)
        {
            "void", "bool", "char", "uchar", "short", "ushort", "int", "uint",
            "long", "ulong", "float", "double", "string", "color", "datetime",
        };

        private static readonly HashSet<string> StorageWords = new HashSet<string>(StringComparer.Ordinal)
        {
            "const", "static", "input", "sinput", "extern",
        };

        private Parser(IReadOnlyList<Token> tokens, string file)
        {
            _tokens = tokens;
            _file = file;
            foreach (var p in Primitives) _typeNames.Add(p);
        }

        public static MqlFile Parse(string text, string file)
        {
            var tokens = Lexer.Lex(text, file);
            var parser = new Parser(tokens, file);
            bool isMql5 = file.EndsWith(".mq5", StringComparison.OrdinalIgnoreCase)
                          || file.EndsWith(".mqh", StringComparison.OrdinalIgnoreCase);
            return parser.ParseFile(file, isMql5);
        }

        // ---- Token cursor ---------------------------------------------------------------------------------------

        private Token Cur => _tokens[_pos];
        private Token Peek(int n = 1) => _pos + n < _tokens.Count ? _tokens[_pos + n] : _tokens[_tokens.Count - 1];
        private bool At(TokenKind kind) => Cur.Kind == kind;
        private bool AtWord(string word) => Cur.IsWord(word);

        private Token Advance() { var t = Cur; if (Cur.Kind != TokenKind.EndOfFile) _pos++; return t; }

        private bool Accept(TokenKind kind) { if (At(kind)) { _pos++; return true; } return false; }
        private bool AcceptWord(string word) { if (AtWord(word)) { _pos++; return true; } return false; }

        private Token Expect(TokenKind kind, string what)
        {
            if (!At(kind)) throw Error($"expected {what} but found {Cur}");
            return Advance();
        }

        private string ExpectIdentifier(string what)
        {
            if (!At(TokenKind.Identifier)) throw Error($"expected {what} but found {Cur}");
            return Advance().Text;
        }

        private MqlSyntaxException Error(string detail) =>
            new MqlSyntaxException(_file, Cur.Line, Cur.Column, detail);

        private T Pos<T>(T node, Token at) where T : MqlSyntax { node.Line = at.Line; node.Column = at.Column; return node; }

        // ---- File -----------------------------------------------------------------------------------------------

        private MqlFile ParseFile(string file, bool isMql5)
        {
            var result = new MqlFile { FileName = file, IsMql5 = isMql5 };
            result.Line = 1; result.Column = 1;
            while (!At(TokenKind.EndOfFile))
            {
                var decl = ParseTopLevelDeclaration();
                if (decl != null) result.Declarations.Add(decl);
            }
            return result;
        }

        private Declaration? ParseTopLevelDeclaration()
        {
            if (At(TokenKind.PreprocessorLine)) return ParsePreprocessor();
            if (Accept(TokenKind.Semicolon)) return null;      // a stray ';' at file scope
            if (AtWord("enum")) return ParseEnum();
            if (AtWord("struct") || AtWord("class")) return ParseAggregate();
            if (AtWord("template")) throw Error("templates are not supported yet");
            if (AtWord("typedef")) throw Error("typedef (function pointers) is not supported yet");
            return ParseFunctionOrVariable(memberContext: false);
        }

        private PreprocessorDecl ParsePreprocessor()
        {
            var tok = Advance();
            string text = tok.Text;
            int sp = 0;
            while (sp < text.Length && !char.IsWhiteSpace(text[sp])) sp++;
            string kind = text.Substring(0, sp).ToLowerInvariant();
            return Pos(new PreprocessorDecl { Kind = kind, Text = text }, tok);
        }

        // ---- Enums ----------------------------------------------------------------------------------------------

        private EnumDecl ParseEnum()
        {
            var at = Advance(); // 'enum'
            string? name = At(TokenKind.Identifier) ? Advance().Text : null;
            if (name != null) _typeNames.Add(name);
            var decl = Pos(new EnumDecl { Name = name }, at);
            Expect(TokenKind.LBrace, "'{'");
            while (!At(TokenKind.RBrace) && !At(TokenKind.EndOfFile))
            {
                var mtok = Cur;
                string mname = ExpectIdentifier("an enum member name");
                var member = Pos(new EnumMember { Name = mname }, mtok);
                if (Accept(TokenKind.Assign)) member.Value = ParseConditional();
                decl.Members.Add(member);
                if (!Accept(TokenKind.Comma)) break;
            }
            Expect(TokenKind.RBrace, "'}'");
            Accept(TokenKind.Semicolon);
            return decl;
        }

        // ---- Structs and classes --------------------------------------------------------------------------------

        private AggregateDecl ParseAggregate()
        {
            var at = Advance(); // 'struct' or 'class'
            var kind = at.Text == "class" ? AggregateKind.Class : AggregateKind.Struct;
            string name = ExpectIdentifier("a type name");
            _typeNames.Add(name);

            // Forward declaration: `class CFoo;`.
            if (Accept(TokenKind.Semicolon))
                return Pos(new AggregateDecl { Kind = kind, Name = name, IsForward = true }, at);

            var decl = Pos(new AggregateDecl { Kind = kind, Name = name }, at);
            if (Accept(TokenKind.Colon))
            {
                // Base class, optionally with an access specifier.
                if (AtWord("public") || AtWord("private") || AtWord("protected")) Advance();
                decl.BaseName = ExpectIdentifier("a base type name");
            }
            Expect(TokenKind.LBrace, "'{'");
            while (!At(TokenKind.RBrace) && !At(TokenKind.EndOfFile))
            {
                // Access specifiers inside the body.
                if ((AtWord("public") || AtWord("private") || AtWord("protected")) && Peek().Kind == TokenKind.Colon)
                {
                    Advance(); Advance();
                    continue;
                }
                if (Accept(TokenKind.Semicolon)) continue;
                var member = ParseFunctionOrVariable(memberContext: true);
                if (member != null) decl.Members.Add(member);
            }
            Expect(TokenKind.RBrace, "'}'");
            Accept(TokenKind.Semicolon);
            return decl;
        }

        // ---- Functions and variables ----------------------------------------------------------------------------

        // Reads the leading storage/qualifier words, then a type, then one or more declarators (a variable) or a
        // function signature. Shared by file scope and class-member scope.
        private Declaration? ParseFunctionOrVariable(bool memberContext)
        {
            var at = Cur;
            var storage = VarStorage.None;
            bool isStatic = false, isVirtual = false;

            while (true)
            {
                if (AcceptWord("const")) { storage |= VarStorage.Const; continue; }
                if (AcceptWord("static")) { storage |= VarStorage.Static; isStatic = true; continue; }
                if (AcceptWord("input")) { storage |= VarStorage.Input; continue; }
                if (AcceptWord("sinput")) { storage |= VarStorage.Sinput; continue; }
                if (AcceptWord("extern")) { storage |= VarStorage.Extern; continue; }
                if (memberContext && AcceptWord("virtual")) { isVirtual = true; continue; }
                break;
            }

            // `input group "text"` / `sinput group "text"` (MQL5) only labels the inputs that follow in the terminal
            // dialog; it declares nothing. Consume it and produce no declaration.
            if ((storage & (VarStorage.Input | VarStorage.Sinput)) != 0 && AtWord("group"))
            {
                Advance();   // group
                Expect(TokenKind.StringLiteral, "a group label string");
                Accept(TokenKind.Semicolon);
                return null;
            }

            // Resolve the name. Constructors and destructors have no return type; they occur in-class (`Name(...)`,
            // `~Name(...)`) and out of line (`Class::Name(...)`, `Class::~Name(...)`). A normal method may also be
            // out of line (`Type Class::Method(...)`).
            TypeRef type;
            string name;
            string? qualifierClass = null;

            if (memberContext && At(TokenKind.Tilde))
            {
                // in-class destructor
                type = Pos(new TypeRef { Name = "void" }, at);
                Advance(); // ~
                name = "~" + ExpectIdentifier("a destructor name");
            }
            else if (memberContext && At(TokenKind.Identifier) && Peek().Kind == TokenKind.LParen)
            {
                // in-class constructor (a name directly followed by '(')
                type = Pos(new TypeRef { Name = "void" }, at);
                name = Advance().Text;
            }
            else
            {
                type = ParseType();
                Accept(TokenKind.Star);   // object-pointer return type or declarator: `Type *name` / `Type *Func()`
                if (At(TokenKind.Scope))
                {
                    // out-of-line constructor/destructor: the "type" is actually the class qualifier (no return type)
                    qualifierClass = type.Name;
                    type = Pos(new TypeRef { Name = "void" }, at);
                    Advance(); // ::
                    if (Accept(TokenKind.Tilde)) name = "~" + ExpectIdentifier("a destructor name");
                    else name = ExpectIdentifier("a constructor name");
                }
                else if (At(TokenKind.Identifier) && Peek().Kind == TokenKind.Scope)
                {
                    // out-of-line method with a return type: Type Class::Method
                    qualifierClass = Advance().Text;
                    Expect(TokenKind.Scope, "'::'");
                    if (Accept(TokenKind.Tilde)) name = "~" + ExpectIdentifier("a destructor name");
                    else name = ExpectIdentifier("a method name");
                }
                else
                {
                    name = ExpectIdentifier("a declared name");
                }
            }

            // Function?
            if (At(TokenKind.LParen))
            {
                var fn = Pos(new FunctionDecl
                {
                    ReturnType = type,
                    Name = name,
                    IsStatic = isStatic,
                    IsVirtual = isVirtual,
                }, at);
                fn.QualifierClass = qualifierClass;
                ParseParameterList(fn.Parameters);
                // Method qualifiers after the parameter list, in any order: `const`, and the MQL5/C++ virtual
                // specifiers `override` / `final`. None affects codegen (the body is emitted the same way), so just
                // consume them; without this an `override` method ended parsing with "expected '{' but found override".
                while (AcceptWord("const") || AcceptWord("override") || AcceptWord("final")) { }
                // Pure virtual: `= 0;` or `= NULL;`
                if (Accept(TokenKind.Assign)) { ParseConditional(); }
                // Constructor member-initializer list: `: m_a(0), m_b{1}`.
                if (At(TokenKind.Colon)) ParseMemberInitList(fn);
                if (Accept(TokenKind.Semicolon)) return fn;             // prototype
                fn.Body = ParseBlock();
                return fn;
            }

            // Otherwise a variable declaration (one or more declarators).
            var varDecl = Pos(new VariableDecl { Type = type, Storage = storage }, at);
            varDecl.Declarators.Add(ParseDeclaratorFrom(name, at));
            while (Accept(TokenKind.Comma))
                varDecl.Declarators.Add(ParseDeclarator());
            Expect(TokenKind.Semicolon, "';'");
            return varDecl;
        }

        // A constructor member-initializer list `: m_a(0), m_b{1}` after the parameter list. Each `member(expr)` is
        // recorded on the constructor so code generation emits `member = expr;` at the start of the body (MQL runs the
        // list before the body). The common form has one argument; extra arguments (a member object's ctor) are parsed
        // and dropped - a scalar member is what every example needs.
        private void ParseMemberInitList(FunctionDecl fn)
        {
            Expect(TokenKind.Colon, "':'");
            do
            {
                string member = ExpectIdentifier("a member name in the initializer list");
                Expression? value = null;
                if (At(TokenKind.LParen))
                {
                    Advance();
                    if (!At(TokenKind.RParen))
                    {
                        value = ParseAssignment();
                        while (Accept(TokenKind.Comma)) ParseAssignment();
                    }
                    Expect(TokenKind.RParen, "')'");
                }
                else if (At(TokenKind.LBrace))
                {
                    ParseBraceInitializer();
                }
                fn.MemberInits.Add((member, value));
            }
            while (Accept(TokenKind.Comma));
        }

        private void ParseParameterList(List<Parameter> into)
        {
            Expect(TokenKind.LParen, "'('");
            if (At(TokenKind.RParen)) { Advance(); return; }
            // `(void)` means no parameters.
            if (AtWord("void") && Peek().Kind == TokenKind.RParen) { Advance(); Advance(); return; }
            do
            {
                var at = Cur;
                bool isConst = AcceptWord("const");
                var type = ParseType();
                bool isRef = Accept(TokenKind.Amp);
                Accept(TokenKind.Star);   // object-pointer parameter `Type *name`: a class is a reference in C# anyway
                string pname = At(TokenKind.Identifier) ? Advance().Text : "";
                var param = Pos(new Parameter { Type = type, Name = pname, IsReference = isRef, IsConst = isConst }, at);
                if (At(TokenKind.LBracket))
                {
                    param.ArrayDimensions = new List<Expression?>();
                    while (Accept(TokenKind.LBracket))
                    {
                        param.ArrayDimensions.Add(At(TokenKind.RBracket) ? null : ParseConditional());
                        Expect(TokenKind.RBracket, "']'");
                    }
                }
                if (Accept(TokenKind.Assign)) param.DefaultValue = ParseConditional();
                into.Add(param);
            }
            while (Accept(TokenKind.Comma));
            Expect(TokenKind.RParen, "')'");
        }

        private Declarator ParseDeclarator()
        {
            var at = Cur;
            Accept(TokenKind.Star);  // object-pointer declarator: Type *name
            string name = ExpectIdentifier("a declared name");
            return ParseDeclaratorFrom(name, at);
        }

        private Declarator ParseDeclaratorFrom(string name, Token at)
        {
            var d = Pos(new Declarator { Name = name }, at);
            while (Accept(TokenKind.LBracket))
            {
                d.ArrayDimensions.Add(At(TokenKind.RBracket) ? null : ParseConditional());
                Expect(TokenKind.RBracket, "']'");
            }
            if (Accept(TokenKind.Assign))
            {
                if (At(TokenKind.LBrace)) d.BraceInitializer = ParseBraceInitializer();
                else d.Initializer = ParseAssignment();
            }
            else if (At(TokenKind.LBrace))
            {
                d.BraceInitializer = ParseBraceInitializer();   // C++-style `int a[] {1,2}`
            }
            else if (At(TokenKind.LParen))
            {
                // Constructor-call initializer `CFoo x(args)`: kept as a call for codegen.
                Advance();
                var ctor = new List<Expression>();
                if (!At(TokenKind.RParen))
                    do { ctor.Add(ParseAssignment()); } while (Accept(TokenKind.Comma));
                Expect(TokenKind.RParen, "')'");
                d.BraceInitializer = ctor;
            }
            return d;
        }

        private List<Expression> ParseBraceInitializer()
        {
            Expect(TokenKind.LBrace, "'{'");
            var items = new List<Expression>();
            if (!At(TokenKind.RBrace))
            {
                do
                {
                    if (At(TokenKind.RBrace)) break;   // trailing comma
                    // Nested brace initializers are flattened into a call-like list for now.
                    if (At(TokenKind.LBrace))
                    {
                        var inner = ParseBraceInitializer();
                        foreach (var e in inner) items.Add(e);
                    }
                    else items.Add(ParseAssignment());
                }
                while (Accept(TokenKind.Comma));
            }
            Expect(TokenKind.RBrace, "'}'");
            return items;
        }

        // ---- Types ----------------------------------------------------------------------------------------------

        private TypeRef ParseType()
        {
            var at = Cur;
            bool isConst = AcceptWord("const");
            if (!At(TokenKind.Identifier)) throw Error($"expected a type name but found {Cur}");
            string name = Advance().Text;
            // 'unsigned'/'signed' modifiers are not MQL, but tolerate a following base type word.
            var type = Pos(new TypeRef { Name = name, IsConst = isConst }, at);
            // Object-pointer marker: the '*' after a type name (e.g. `CFoo *ptr`). It is consumed by the declarator
            // (ParseDeclarator) at statement scope; here, swallow a '*' that directly follows a type in a cast/new.
            return type;
        }

        private bool LooksLikeType(Token t) =>
            t.Kind == TokenKind.Identifier
            && (_typeNames.Contains(t.Text)
                // MQL's built-in enum types follow the ENUM_* convention and appear as cast targets
                // (e.g. (ENUM_ACCOUNT_MARGIN_MODE)AccountInfoInteger(...)); they are never declared in the file.
                || t.Text.StartsWith("ENUM_", StringComparison.Ordinal));

        // Does the current position start a declaration (in statement or member context)?
        private bool LooksLikeDeclaration()
        {
            var t = Cur;
            if (t.Kind != TokenKind.Identifier) return false;
            if (StorageWords.Contains(t.Text)) return true;
            if (t.IsWord("const") || t.IsWord("static")) return true;
            // A known type name followed by a name, or by * / & / < then a name.
            if (_typeNames.Contains(t.Text))
            {
                var n = Peek();
                if (n.Kind == TokenKind.Identifier) return true;
                if (n.Kind == TokenKind.Star || n.Kind == TokenKind.Amp) return Peek(2).Kind == TokenKind.Identifier;
                if (n.Kind == TokenKind.Less) return true;   // generic type
                return false;
            }
            // Two identifiers in a row: `MyType name` even when MyType was not seen as a type.
            if (Peek().Kind == TokenKind.Identifier) return true;
            if ((Peek().Kind == TokenKind.Star || Peek().Kind == TokenKind.Amp)
                && Peek(2).Kind == TokenKind.Identifier)
                return true;
            return false;
        }

        // ---- Statements -----------------------------------------------------------------------------------------

        private BlockStmt ParseBlock()
        {
            var at = Expect(TokenKind.LBrace, "'{'");
            var block = Pos(new BlockStmt(), at);
            while (!At(TokenKind.RBrace) && !At(TokenKind.EndOfFile))
                block.Statements.Add(ParseStatement());
            Expect(TokenKind.RBrace, "'}'");
            return block;
        }

        private Statement ParseStatement()
        {
            var at = Cur;

            if (At(TokenKind.LBrace)) return ParseBlock();
            if (Accept(TokenKind.Semicolon)) return Pos(new EmptyStmt(), at);

            if (AtWord("if")) return ParseIf();
            if (AtWord("for")) return ParseFor();
            if (AtWord("while")) return ParseWhile();
            if (AtWord("do")) return ParseDoWhile();
            if (AtWord("switch")) return ParseSwitch();
            if (AtWord("return")) return ParseReturn();
            if (AtWord("break")) { Advance(); Expect(TokenKind.Semicolon, "';'"); return Pos(new BreakStmt(), at); }
            if (AtWord("continue")) { Advance(); Expect(TokenKind.Semicolon, "';'"); return Pos(new ContinueStmt(), at); }
            if (AtWord("delete"))
            {
                Advance();
                var operand = ParseExpression();
                Expect(TokenKind.Semicolon, "';'");
                return Pos(new DeleteStmt { Operand = operand }, at);
            }

            if (LooksLikeDeclaration())
            {
                var decl = ParseLocalVariable();
                return Pos(new VarDeclStmt { Declaration = decl }, at);
            }

            var expr = ParseExpression();
            Expect(TokenKind.Semicolon, "';'");
            return Pos(new ExpressionStmt { Expression = expr }, at);
        }

        private VariableDecl ParseLocalVariable()
        {
            var at = Cur;
            var storage = VarStorage.None;
            while (true)
            {
                if (AcceptWord("const")) { storage |= VarStorage.Const; continue; }
                if (AcceptWord("static")) { storage |= VarStorage.Static; continue; }
                break;
            }
            var type = ParseType();
            var decl = Pos(new VariableDecl { Type = type, Storage = storage }, at);
            decl.Declarators.Add(ParseDeclarator());
            while (Accept(TokenKind.Comma))
                decl.Declarators.Add(ParseDeclarator());
            Expect(TokenKind.Semicolon, "';'");
            return decl;
        }

        private IfStmt ParseIf()
        {
            var at = Advance(); // if
            Expect(TokenKind.LParen, "'('");
            var cond = ParseExpression();
            Expect(TokenKind.RParen, "')'");
            var then = ParseStatement();
            var node = Pos(new IfStmt { Condition = cond, Then = then }, at);
            if (AcceptWord("else")) node.Else = ParseStatement();
            return node;
        }

        private ForStmt ParseFor()
        {
            var at = Advance(); // for
            Expect(TokenKind.LParen, "'('");
            Statement? init = null;
            if (!At(TokenKind.Semicolon))
            {
                if (LooksLikeDeclaration()) init = new VarDeclStmt { Declaration = ParseForInitDeclaration() };
                else { var e = ParseExpression(); Expect(TokenKind.Semicolon, "';'"); init = new ExpressionStmt { Expression = e }; }
            }
            else Advance(); // the ';'
            Expression? cond = At(TokenKind.Semicolon) ? null : ParseExpression();
            Expect(TokenKind.Semicolon, "';'");
            Expression? step = At(TokenKind.RParen) ? null : ParseExpression();
            Expect(TokenKind.RParen, "')'");
            var body = ParseStatement();
            return Pos(new ForStmt { Init = init, Condition = cond, Step = step, Body = body }, at);
        }

        private VariableDecl ParseForInitDeclaration()
        {
            var at = Cur;
            var type = ParseType();
            var decl = Pos(new VariableDecl { Type = type, Storage = VarStorage.None }, at);
            decl.Declarators.Add(ParseDeclarator());
            while (Accept(TokenKind.Comma)) decl.Declarators.Add(ParseDeclarator());
            Expect(TokenKind.Semicolon, "';'");
            return decl;
        }

        private WhileStmt ParseWhile()
        {
            var at = Advance(); // while
            Expect(TokenKind.LParen, "'('");
            var cond = ParseExpression();
            Expect(TokenKind.RParen, "')'");
            var body = ParseStatement();
            return Pos(new WhileStmt { Condition = cond, Body = body }, at);
        }

        private DoWhileStmt ParseDoWhile()
        {
            var at = Advance(); // do
            var body = ParseStatement();
            if (!AcceptWord("while")) throw Error($"expected 'while' but found {Cur}");
            Expect(TokenKind.LParen, "'('");
            var cond = ParseExpression();
            Expect(TokenKind.RParen, "')'");
            Expect(TokenKind.Semicolon, "';'");
            return Pos(new DoWhileStmt { Body = body, Condition = cond }, at);
        }

        private SwitchStmt ParseSwitch()
        {
            var at = Advance(); // switch
            Expect(TokenKind.LParen, "'('");
            var subject = ParseExpression();
            Expect(TokenKind.RParen, "')'");
            var node = Pos(new SwitchStmt { Subject = subject }, at);
            Expect(TokenKind.LBrace, "'{'");
            SwitchCase? current = null;
            while (!At(TokenKind.RBrace) && !At(TokenKind.EndOfFile))
            {
                if (AtWord("case"))
                {
                    var ct = Advance();
                    var label = ParseConditional();
                    Expect(TokenKind.Colon, "':'");
                    current = Pos(new SwitchCase { Label = label }, ct);
                    node.Cases.Add(current);
                }
                else if (AtWord("default"))
                {
                    var ct = Advance();
                    Expect(TokenKind.Colon, "':'");
                    current = Pos(new SwitchCase { Label = null }, ct);
                    node.Cases.Add(current);
                }
                else
                {
                    if (current == null) throw Error("a statement before the first 'case' in a switch");
                    current.Statements.Add(ParseStatement());
                }
            }
            Expect(TokenKind.RBrace, "'}'");
            return node;
        }

        private ReturnStmt ParseReturn()
        {
            var at = Advance(); // return
            var node = Pos(new ReturnStmt(), at);
            if (!At(TokenKind.Semicolon)) node.Value = ParseExpression();
            Expect(TokenKind.Semicolon, "';'");
            return node;
        }

        // ---- Expressions ----------------------------------------------------------------------------------------

        // The comma operator (lowest precedence): `a, b` evaluates both and yields b. It is a real operator only here;
        // in argument lists, declarators and initializer lists the comma is a separator (those use ParseAssignment).
        private Expression ParseExpression()
        {
            var expr = ParseAssignment();
            while (At(TokenKind.Comma))
            {
                var opTok = Advance();
                var right = ParseAssignment();
                expr = Pos(new BinaryExpr { Op = TokenKind.Comma, Left = expr, Right = right }, opTok);
            }
            return expr;
        }

        private static bool IsAssignOp(TokenKind k) => k switch
        {
            TokenKind.Assign or TokenKind.PlusAssign or TokenKind.MinusAssign or TokenKind.StarAssign
            or TokenKind.SlashAssign or TokenKind.PercentAssign or TokenKind.AmpAssign or TokenKind.PipeAssign
            or TokenKind.CaretAssign or TokenKind.ShlAssign or TokenKind.ShrAssign => true,
            _ => false,
        };

        private Expression ParseAssignment()
        {
            var left = ParseConditional();
            if (IsAssignOp(Cur.Kind))
            {
                var opTok = Advance();
                var value = ParseAssignment();   // right-associative
                return Pos(new AssignExpr { Op = opTok.Kind, Target = left, Value = value }, opTok);
            }
            return left;
        }

        private Expression ParseConditional()
        {
            var cond = ParseBinary(0);
            if (At(TokenKind.Question))
            {
                var at = Advance();
                var then = ParseAssignment();
                Expect(TokenKind.Colon, "':'");
                var els = ParseAssignment();
                return Pos(new TernaryExpr { Condition = cond, Then = then, Else = els }, at);
            }
            return cond;
        }

        // Binary-operator precedence (higher binds tighter).
        private static int Precedence(TokenKind k) => k switch
        {
            TokenKind.OrOr => 1,
            TokenKind.AndAnd => 2,
            TokenKind.Pipe => 3,
            TokenKind.Caret => 4,
            TokenKind.Amp => 5,
            TokenKind.Equal or TokenKind.NotEqual => 6,
            TokenKind.Less or TokenKind.LessEqual or TokenKind.Greater or TokenKind.GreaterEqual => 7,
            TokenKind.Shl or TokenKind.Shr => 8,
            TokenKind.Plus or TokenKind.Minus => 9,
            TokenKind.Star or TokenKind.Slash or TokenKind.Percent => 10,
            _ => 0,
        };

        private Expression ParseBinary(int minPrec)
        {
            var left = ParseUnary();
            while (true)
            {
                int prec = Precedence(Cur.Kind);
                if (prec == 0 || prec < minPrec) break;
                var opTok = Advance();
                var right = ParseBinary(prec + 1);   // left-associative
                left = Pos(new BinaryExpr { Op = opTok.Kind, Left = left, Right = right }, opTok);
            }
            return left;
        }

        private Expression ParseUnary()
        {
            var t = Cur;
            switch (t.Kind)
            {
                case TokenKind.Plus:
                case TokenKind.Minus:
                case TokenKind.Not:
                case TokenKind.Tilde:
                case TokenKind.Amp:
                case TokenKind.Star:   // dereference (rare in MQL, but accept it)
                {
                    Advance();
                    var operand = ParseUnary();
                    return Pos(new UnaryExpr { Op = t.Kind, Operand = operand }, t);
                }
                case TokenKind.Increment:
                case TokenKind.Decrement:
                {
                    Advance();
                    var operand = ParseUnary();
                    return Pos(new UnaryExpr { Op = t.Kind, Operand = operand, IsPostfix = false }, t);
                }
            }

            if (AtWord("sizeof"))
            {
                var at = Advance();
                Expect(TokenKind.LParen, "'('");
                var node = Pos(new SizeofExpr(), at);
                if (LooksLikeType(Cur) && (Peek().Kind == TokenKind.RParen || Peek().Kind == TokenKind.Star))
                {
                    node.Type = ParseType();
                    Accept(TokenKind.Star);
                }
                else node.Operand = ParseExpression();
                Expect(TokenKind.RParen, "')'");
                return node;
            }

            if (AtWord("new"))
            {
                var at = Advance();
                var type = ParseType();
                Accept(TokenKind.Star);
                var node = Pos(new NewExpr { Type = type }, at);
                if (Accept(TokenKind.LParen))
                {
                    if (!At(TokenKind.RParen))
                        do { node.Arguments.Add(ParseAssignment()); } while (Accept(TokenKind.Comma));
                    Expect(TokenKind.RParen, "')'");
                }
                return node;
            }

            return ParsePostfix();
        }

        private Expression ParsePostfix()
        {
            var expr = ParsePrimary();
            while (true)
            {
                var t = Cur;
                if (Accept(TokenKind.Dot))
                {
                    string name = ExpectIdentifier("a member name");
                    expr = Pos(new MemberExpr { Target = expr, Name = name }, t);
                }
                else if (Accept(TokenKind.LBracket))
                {
                    var index = ParseExpression();
                    Expect(TokenKind.RBracket, "']'");
                    expr = Pos(new IndexExpr { Target = expr, Index = index }, t);
                }
                else if (At(TokenKind.LParen))
                {
                    expr = ParseCallArgs(expr, t);
                }
                else if (At(TokenKind.Increment) || At(TokenKind.Decrement))
                {
                    Advance();
                    expr = Pos(new UnaryExpr { Op = t.Kind, Operand = expr, IsPostfix = true }, t);
                }
                else break;
            }
            return expr;
        }

        private CallExpr ParseCallArgs(Expression callee, Token at)
        {
            Expect(TokenKind.LParen, "'('");
            var call = Pos(new CallExpr { Callee = callee }, at);
            if (!At(TokenKind.RParen))
                do { call.Arguments.Add(ParseAssignment()); } while (Accept(TokenKind.Comma));
            Expect(TokenKind.RParen, "')'");
            return call;
        }

        private Expression ParsePrimary()
        {
            var t = Cur;
            switch (t.Kind)
            {
                case TokenKind.IntLiteral: Advance(); return Pos(new LiteralExpr { Kind = LiteralKind.Int, Text = t.Text }, t);
                case TokenKind.FloatLiteral: Advance(); return Pos(new LiteralExpr { Kind = LiteralKind.Float, Text = t.Text }, t);
                case TokenKind.StringLiteral: return ParseStringConcat();
                case TokenKind.CharLiteral: Advance(); return Pos(new LiteralExpr { Kind = LiteralKind.Char, Text = t.Text }, t);
                case TokenKind.ColorLiteral: Advance(); return Pos(new LiteralExpr { Kind = LiteralKind.Color, Text = t.Text }, t);
                case TokenKind.DateTimeLiteral: Advance(); return Pos(new LiteralExpr { Kind = LiteralKind.DateTime, Text = t.Text }, t);

                case TokenKind.LParen:
                {
                    // A C-style cast `(type)expr` or a parenthesised expression.
                    if (IsCastAhead())
                    {
                        Advance(); // (
                        var type = ParseType();
                        Accept(TokenKind.Star);   // (CFoo*)
                        Accept(TokenKind.Amp);    // (long&) reference cast
                        Expect(TokenKind.RParen, "')'");
                        var operand = ParseUnary();
                        return Pos(new CastExpr { Type = type, Operand = operand }, t);
                    }
                    Advance(); // (
                    var inner = ParseExpression();
                    Expect(TokenKind.RParen, "')'");
                    return inner;
                }

                case TokenKind.Scope:
                {
                    // Leading ::name (global scope).
                    Advance();
                    string name = ExpectIdentifier("a name after '::'");
                    return Pos(new ScopeExpr { Qualifier = null, Name = name }, t);
                }

                case TokenKind.Identifier:
                {
                    if (t.IsWord("true") || t.IsWord("false"))
                    { Advance(); return Pos(new LiteralExpr { Kind = LiteralKind.Bool, Text = t.Text }, t); }
                    if (t.IsWord("NULL"))
                    { Advance(); return Pos(new LiteralExpr { Kind = LiteralKind.Null, Text = "NULL" }, t); }
                    if (t.IsWord("this"))
                    { Advance(); return Pos(new ThisExpr(), t); }

                    Advance();
                    // Class::member
                    if (At(TokenKind.Scope))
                    {
                        Advance();
                        string member = ExpectIdentifier("a name after '::'");
                        return Pos(new ScopeExpr { Qualifier = t.Text, Name = member }, t);
                    }
                    return Pos(new NameExpr { Name = t.Text }, t);
                }
            }
            throw Error($"expected an expression but found {Cur}");
        }

        // A string literal (possibly several adjacent, which MQL concatenates).
        private Expression ParseStringConcat()
        {
            var t = Cur;
            var sb = new System.Text.StringBuilder();
            while (At(TokenKind.StringLiteral)) sb.Append(Advance().Text);
            return Pos(new LiteralExpr { Kind = LiteralKind.String, Text = sb.ToString() }, t);
        }

        // Is the '(' at the cursor the start of a cast `(type)` rather than a grouped expression? A known type
        // (primitive, ENUM_*, or one the file declared) inside `( )` is always a cast. For an unknown single
        // identifier - a type that comes from an #include, e.g. a user enum `(EnMathFunction)x` - it is a cast only
        // when the `)` is directly followed by an expression start with no operator between, since `(x)y` is only
        // valid as a cast; `(x)+y` stays an addition.
        private bool IsCastAhead()
        {
            if (!At(TokenKind.LParen)) return false;
            int save = _pos;
            try
            {
                _pos++; // (
                if (AtWord("const")) _pos++;
                if (Cur.Kind != TokenKind.Identifier) return false;
                bool known = LooksLikeType(Cur);
                _pos++; // the type name
                if (At(TokenKind.Star)) _pos++;     // (CFoo*)
                if (At(TokenKind.Amp)) _pos++;      // (long&) reference cast
                if (At(TokenKind.Less))             // a generic type argument list
                {
                    int depth = 0;
                    while (!At(TokenKind.EndOfFile))
                    {
                        if (At(TokenKind.Less)) depth++;
                        else if (At(TokenKind.Greater)) { depth--; if (depth == 0) { _pos++; break; } }
                        _pos++;
                    }
                }
                if (!At(TokenKind.RParen)) return false;
                _pos++; // )
                if (known) return true;
                return Cur.Kind is TokenKind.Identifier or TokenKind.IntLiteral or TokenKind.FloatLiteral
                    or TokenKind.StringLiteral or TokenKind.CharLiteral or TokenKind.ColorLiteral
                    or TokenKind.DateTimeLiteral or TokenKind.LParen;
            }
            finally { _pos = save; }
        }
    }
}
