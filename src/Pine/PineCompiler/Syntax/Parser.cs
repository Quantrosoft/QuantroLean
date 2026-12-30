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

namespace QuantroLean.Pine.Syntax
{
    /// <summary>
    /// Recursive-descent parser for Pine Script, versions 1 to 6. It builds the syntax tree from the lexer's tokens and
    /// stops at the first error with file, line and column. Precedence (lowest first): `?:`, `or`, `and`, `== !=`,
    /// `&lt; &lt;= &gt; &gt;=`, `+ -`, `* / %`, unary `+ - not`, `[]` history, then member access, calls and type
    /// arguments. Keywords are recognised by position, so `type`, `method`, `enum`, `import`, `export`, `once`, the
    /// qualifiers and the type names stay usable as names elsewhere, as on TradingView; `switch` is a name where no
    /// subject or line end follows it (scripts from before the structure existed declare `switch = input(...)`), and
    /// `var` / `varip` are names in v1 to v3 scripts, which predate them.
    /// Statements may share a line separated by commas, also in one-line bodies, with a trailing comma tolerated; a
    /// `for` loop variable may carry a type (`for int i = 0 to 9`).
    /// </summary>
    public sealed class Parser
    {
        /// <summary>Words that are never a plain name in an expression.</summary>
        private static readonly HashSet<string> HardKeywords = new HashSet<string>(StringComparer.Ordinal)
        {
            "if", "else", "for", "while", "switch", "and", "or", "not", "var", "varip", "true", "false", "break", "continue",
        };

        private static readonly HashSet<string> QualifierWords = new HashSet<string>(StringComparer.Ordinal)
        {
            "const", "input", "simple", "series",
        };

        private readonly IReadOnlyList<Token> _tokens;
        private readonly string _file;
        private readonly int? _version;
        private int _i;

        private Parser(IReadOnlyList<Token> tokens, string file, int? version)
        {
            _tokens = tokens;
            _file = file;
            _version = version;
        }

        /// <summary>Parses a whole script; throws <see cref="PineSyntaxException"/> at the first error.</summary>
        public static ScriptNode Parse(string text, string file)
        {
            var lexed = Lexer.Lex(text, file);
            return new Parser(lexed.Tokens, file, lexed.Version).ParseScript();
        }

        private Token Current => _tokens[_i];

        private Token Peek(int offset) => _tokens[Math.Min(_i + offset, _tokens.Count - 1)];

        private Token Advance()
        {
            var token = _tokens[_i];
            if (_i < _tokens.Count - 1)
                _i++;
            return token;
        }

        private bool Match(TokenKind kind)
        {
            if (Current.Kind != kind)
                return false;
            Advance();
            return true;
        }

        private bool MatchWord(string word)
        {
            if (!Current.IsWord(word))
                return false;
            Advance();
            return true;
        }

        private Token Expect(TokenKind kind, string what)
        {
            if (Current.Kind != kind)
                throw Error(Current, $"expected {what}, found {Describe(Current)}");
            return Advance();
        }

        private Token ExpectWord(string word)
        {
            if (!Current.IsWord(word))
                throw Error(Current, $"expected '{word}', found {Describe(Current)}");
            return Advance();
        }

        private PineSyntaxException Error(Token at, string detail) => new PineSyntaxException(_file, at.Line, at.Column, detail);

        private static string Describe(Token token) => token.Kind switch
        {
            TokenKind.NewLine => "end of line",
            TokenKind.Indent => "an indented block",
            TokenKind.Dedent => "end of block",
            TokenKind.EndOfFile => "end of file",
            TokenKind.StringLiteral => "a string",
            _ => $"'{token.Text}'",
        };

        private bool IsName(Token token) => token.Kind == TokenKind.Identifier && !IsHardKeyword(token.Text);

        /// <summary>A word that is never a plain name in this script's version. `var` and `varip` came with Pine v4
        /// (OpenPineScript's grammar adds them in its v4 lexer, `grammar/common/README.md`): v1 to v3 scripts, and a
        /// script without a version line (v1), name variables `var` (`var = variance(zscore, p1)`).</summary>
        private bool IsHardKeyword(string word) =>
            HardKeywords.Contains(word) && !(word is "var" or "varip" && (_version ?? 1) <= 3);

        /// <summary>The current token can be declared as a name: a plain name, or `switch` where it is not the keyword
        /// (scripts from before the switch structure use it as a variable name: `switch = input(false, ...)`).</summary>
        private bool IsNameHere() => IsName(Current) || (Current.IsWord("switch") && !IsSwitchStart());

        /// <summary>`switch` is the keyword when a subject or the end of the line follows; followed by `=`, `:=`, `?`, an
        /// operator or a closing bracket it is a plain name, as in scripts written before the structure existed.</summary>
        private bool IsSwitchStart()
        {
            var next = Peek(1);
            switch (next.Kind)
            {
                case TokenKind.NewLine:
                case TokenKind.IntLiteral:
                case TokenKind.FloatLiteral:
                case TokenKind.StringLiteral:
                case TokenKind.ColorLiteral:
                case TokenKind.LParen:
                    return true;
                case TokenKind.Identifier:
                    return !(next.IsWord("and") || next.IsWord("or") || next.IsWord("to") || next.IsWord("by") || next.IsWord("in")
                             || next.IsWord("else"));
                default:
                    return false;
            }
        }

        private static TypeQualifier ParseQualifierWord(string word) => word switch
        {
            "const" => TypeQualifier.Const,
            "input" => TypeQualifier.Input,
            "simple" => TypeQualifier.Simple,
            _ => TypeQualifier.Series,
        };

        // ----------------------------------------------------------------------------------------------------------
        // Script and statements
        // ----------------------------------------------------------------------------------------------------------

        private ScriptNode ParseScript()
        {
            var script = new ScriptNode { FileName = _file, Version = _version, Line = 1, Column = 1 };
            while (Current.Kind != TokenKind.EndOfFile)
            {
                if (Current.Kind == TokenKind.NewLine)
                {
                    Advance();
                    continue;
                }
                if (Current.Kind == TokenKind.Indent)
                    throw Error(Current, "unexpected indentation");
                if (Current.Kind == TokenKind.Dedent)
                    throw Error(Current, "unexpected end of block");
                ParseStatementsOnLine(script.Statements);
                EndStatement();
            }
            return script;
        }

        /// <summary>One statement, or several on one line separated by commas, as Pine allows
        /// (`fast = 12, slow = 26`; `printTable(txt) => var table t = table.new(...), table.cell(t, 0, 0, txt)`). A
        /// trailing comma before the line break is accepted, as TradingView accepts it (seen in published scripts).</summary>
        private void ParseStatementsOnLine(List<Statement> into)
        {
            into.Add(ParseStatement());
            while (Current.Kind == TokenKind.Comma)
            {
                Advance();
                if (Current.Kind == TokenKind.NewLine || Current.Kind == TokenKind.EndOfFile || Current.Kind == TokenKind.Dedent)
                    break;
                into.Add(ParseStatement());
            }
        }

        /// <summary>After a statement: consumes its NewLine, or accepts that a block (Dedent) just closed it.</summary>
        private void EndStatement()
        {
            if (_i > 0 && _tokens[_i - 1].Kind == TokenKind.Dedent)
                return;
            switch (Current.Kind)
            {
                case TokenKind.NewLine:
                    Advance();
                    return;
                case TokenKind.EndOfFile:
                case TokenKind.Dedent:
                    return;
                default:
                    throw Error(Current, $"unexpected {Describe(Current)} after the statement");
            }
        }

        private Statement ParseStatement()
        {
            var start = Current;
            var statement = ParseStatementCore();
            statement.Line = start.Line;
            statement.Column = start.Column;
            statement.Annotations = start.Annotations;
            return statement;
        }

        private Statement ParseStatementCore()
        {
            var t = Current;
            if (t.Kind == TokenKind.Identifier)
            {
                if (t.Text == "import" && IsImportStart())
                    return ParseImport();
                if (t.Text == "export" && Peek(1).Kind == TokenKind.Identifier)
                {
                    Advance();
                    var exported = TryParseDeclarationOrDefinition(isExport: true);
                    if (exported == null)
                        throw Error(Current, "expected a function, method, type, enum or variable declaration after 'export'");
                    return exported;
                }
                if (t.Text == "break")
                {
                    Advance();
                    return new BreakStatement();
                }
                if (t.Text == "continue")
                {
                    Advance();
                    return new ContinueStatement();
                }
                var declaration = TryParseDeclarationOrDefinition(isExport: false);
                if (declaration != null)
                    return declaration;
            }
            if (t.Kind == TokenKind.LBracket && IsTupleDeclaration(_i))
                return ParseTupleDeclaration(DeclarationMode.None, isExport: false);

            var expression = ParseExpression();
            if (Current.Kind == TokenKind.Define)
            {
                Advance();
                var value = ParseExpression();
                return new Reassignment { Target = expression, Value = value };
            }
            if (TryCompoundOperator(Current.Kind, out var op))
            {
                Advance();
                var value = ParseExpression();
                return new CompoundAssignment { Target = expression, Operator = op, Value = value };
            }
            if (Current.Kind == TokenKind.Assign)
                throw Error(Current, "'=' declares a new variable and needs a plain name on its left; ':=' assigns to an existing one");
            return new ExpressionStatement { Expression = expression };
        }

        private static bool TryCompoundOperator(TokenKind kind, out CompoundOperator op)
        {
            switch (kind)
            {
                case TokenKind.PlusAssign: op = CompoundOperator.Add; return true;
                case TokenKind.MinusAssign: op = CompoundOperator.Subtract; return true;
                case TokenKind.StarAssign: op = CompoundOperator.Multiply; return true;
                case TokenKind.SlashAssign: op = CompoundOperator.Divide; return true;
                case TokenKind.PercentAssign: op = CompoundOperator.Modulo; return true;
                default: op = default; return false;
            }
        }

        /// <summary>Type, enum, function or method definition, or a variable declaration (with or without `var`,
        /// qualifier and type). Returns null, with the position restored, when the statement is none of these.</summary>
        private Statement? TryParseDeclarationOrDefinition(bool isExport)
        {
            var t = Current;
            if (t.Kind != TokenKind.Identifier)
                return null;
            if (t.Text == "type" && Peek(1).Kind == TokenKind.Identifier && Peek(2).Kind == TokenKind.NewLine)
                return ParseTypeDefinition(isExport);
            if (t.Text == "enum" && Peek(1).Kind == TokenKind.Identifier && Peek(2).Kind == TokenKind.NewLine)
                return ParseEnumDefinition(isExport);
            if (t.Text == "method" && Peek(1).Kind == TokenKind.Identifier && Peek(2).Kind == TokenKind.LParen && IsFunctionHeader(_i + 1))
            {
                Advance();
                return ParseFunctionDefinition(isExport, isMethod: true);
            }
            if (Peek(1).Kind == TokenKind.LParen && IsFunctionHeader(_i))
                return ParseFunctionDefinition(isExport, isMethod: false);

            int mark = _i;
            var mode = DeclarationMode.None;
            if ((t.Text == "var" || t.Text == "varip") && (Peek(1).Kind == TokenKind.Identifier || Peek(1).Kind == TokenKind.LBracket))
            {
                mode = t.Text == "var" ? DeclarationMode.Var : DeclarationMode.Varip;
                Advance();
            }
            if (Current.Kind == TokenKind.LBracket)
            {
                if (IsTupleDeclaration(_i))
                    return ParseTupleDeclaration(mode, isExport);
                _i = mark;
                return null;
            }
            var declaration = TryParseVariableDeclaration(mode, isExport);
            if (declaration != null)
                return declaration;
            if (mode != DeclarationMode.None || isExport)
                throw Error(Current, "expected a variable declaration");
            _i = mark;
            return null;
        }

        /// <summary>`[qualifier] [type] name = expr`; null with the position restored when the tokens are not that.</summary>
        private VariableDeclaration? TryParseVariableDeclaration(DeclarationMode mode, bool isExport)
        {
            int mark = _i;
            var qualifier = TypeQualifier.None;
            if (Current.Kind == TokenKind.Identifier && QualifierWords.Contains(Current.Text) && Peek(1).Kind == TokenKind.Identifier)
            {
                qualifier = ParseQualifierWord(Current.Text);
                Advance();
            }
            int afterQualifier = _i;
            var type = TryParseTypeReference();
            if (type != null && IsNameHere() && Peek(1).Kind == TokenKind.Assign)
            {
                var name = Advance().Text;
                Advance();
                var declaration = new VariableDeclaration
                {
                    Mode = mode, Qualifier = qualifier, Type = type, IsExport = isExport, Initializer = ParseExpression(),
                };
                declaration.Names.Add(name);
                return declaration;
            }
            _i = afterQualifier;
            if (IsNameHere() && Peek(1).Kind == TokenKind.Assign)
            {
                var name = Advance().Text;
                Advance();
                var declaration = new VariableDeclaration
                {
                    Mode = mode, Qualifier = qualifier, Type = null, IsExport = isExport, Initializer = ParseExpression(),
                };
                declaration.Names.Add(name);
                return declaration;
            }
            _i = mark;
            return null;
        }

        /// <summary>`[a, b] = expr`.</summary>
        private VariableDeclaration ParseTupleDeclaration(DeclarationMode mode, bool isExport)
        {
            Expect(TokenKind.LBracket, "'['");
            var names = new List<string>();
            do
            {
                names.Add(Expect(TokenKind.Identifier, "a name").Text);
            }
            while (Match(TokenKind.Comma));
            Expect(TokenKind.RBracket, "']'");
            Expect(TokenKind.Assign, "'='");
            var declaration = new VariableDeclaration { Mode = mode, IsExport = isExport, IsTuple = true, Initializer = ParseExpression() };
            declaration.Names.AddRange(names);
            return declaration;
        }

        /// <summary>True when the tokens from <paramref name="i"/> are `[ name (, name)* ] =`.</summary>
        private bool IsTupleDeclaration(int i)
        {
            int j = i + 1;
            if (Peek(j - _i).Kind != TokenKind.Identifier)
                return false;
            j++;
            while (Peek(j - _i).Kind == TokenKind.Comma)
            {
                j++;
                if (Peek(j - _i).Kind != TokenKind.Identifier)
                    return false;
                j++;
            }
            return Peek(j - _i).Kind == TokenKind.RBracket && Peek(j - _i + 1).Kind == TokenKind.Assign;
        }

        /// <summary>True when the tokens from <paramref name="i"/> are `name ( ... ) =>` with balanced brackets.</summary>
        private bool IsFunctionHeader(int i)
        {
            int j = i + 2;
            int depth = 1;
            while (depth > 0)
            {
                var kind = Peek(j - _i).Kind;
                if (kind == TokenKind.LParen || kind == TokenKind.LBracket)
                    depth++;
                else if (kind == TokenKind.RParen || kind == TokenKind.RBracket)
                    depth--;
                else if (kind == TokenKind.NewLine || kind == TokenKind.EndOfFile)
                    return false;
                j++;
            }
            return Peek(j - _i).Kind == TokenKind.Arrow;
        }

        /// <summary>True when the tokens are `import user/...`, where the user name may contain `-` and digits.</summary>
        private bool IsImportStart()
        {
            int j = 1;
            if (Peek(j).Kind != TokenKind.Identifier)
                return false;
            j++;
            while (Peek(j).Kind == TokenKind.Minus && (Peek(j + 1).Kind == TokenKind.Identifier || Peek(j + 1).Kind == TokenKind.IntLiteral))
                j += 2;
            return Peek(j).Kind == TokenKind.Slash;
        }

        private FunctionDefinition ParseFunctionDefinition(bool isExport, bool isMethod)
        {
            var name = Expect(TokenKind.Identifier, "a function name");
            Expect(TokenKind.LParen, "'('");
            var parameters = new List<Parameter>();
            while (Current.Kind != TokenKind.RParen)
            {
                parameters.Add(ParseParameter());
                if (!Match(TokenKind.Comma))
                    break;
            }
            Expect(TokenKind.RParen, "')'");
            Expect(TokenKind.Arrow, "'=>'");
            var body = Current.Kind == TokenKind.NewLine ? ParseBlock() : SingleStatementBlock();
            return new FunctionDefinition { IsExport = isExport, IsMethod = isMethod, Name = name.Text, Parameters = parameters, Body = body };
        }

        private Parameter ParseParameter()
        {
            var start = Current;
            var qualifier = TypeQualifier.None;
            if (Current.Kind == TokenKind.Identifier && QualifierWords.Contains(Current.Text) && Peek(1).Kind == TokenKind.Identifier)
            {
                qualifier = ParseQualifierWord(Current.Text);
                Advance();
            }
            int mark = _i;
            var type = TryParseTypeReference();
            string name;
            if (type != null && IsName(Current))
            {
                name = Advance().Text;
            }
            else
            {
                _i = mark;
                type = null;
                name = Expect(TokenKind.Identifier, "a parameter name").Text;
                // A dotted name (`is_newbar(timeframe.period) =>`): a published script (corpus PineScripts-Permissive)
                // declares one; the binder decides what it names.
                while (Current.Kind == TokenKind.Dot && Peek(1).Kind == TokenKind.Identifier)
                {
                    Advance();
                    name += "." + Advance().Text;
                }
            }
            Expression? defaultValue = null;
            if (Match(TokenKind.Assign))
                defaultValue = ParseExpression();
            return new Parameter { Qualifier = qualifier, Type = type, Name = name, Default = defaultValue, Line = start.Line, Column = start.Column };
        }

        /// <summary>A type as written: dotted name, optional `&lt;type, ...&gt;` and optional `[]`.</summary>
        private TypeReference? TryParseTypeReference()
        {
            if (!IsName(Current))
                return null;
            var start = Current;
            string name = Advance().Text;
            while (Current.Kind == TokenKind.Dot && Peek(1).Kind == TokenKind.Identifier)
            {
                Advance();
                name += "." + Advance().Text;
            }
            var type = new TypeReference { Name = name, Line = start.Line, Column = start.Column };
            if (Current.Kind == TokenKind.Less)
            {
                int mark = _i;
                if (!TryParseTypeArguments(type.TypeArguments))
                {
                    _i = mark;
                    type.TypeArguments.Clear();
                }
            }
            if (Current.Kind == TokenKind.LBracket && Peek(1).Kind == TokenKind.RBracket)
            {
                Advance();
                Advance();
                type.IsArray = true;
            }
            return type;
        }

        /// <summary>At `&lt;`: parses `&lt;type (, type)* &gt;`; false (position not restored) when the tokens are not that.</summary>
        private bool TryParseTypeArguments(List<TypeReference> into)
        {
            Advance();
            while (true)
            {
                var argument = TryParseTypeReference();
                if (argument == null)
                    return false;
                into.Add(argument);
                if (Match(TokenKind.Comma))
                    continue;
                break;
            }
            return Match(TokenKind.Greater);
        }

        private TypeDefinition ParseTypeDefinition(bool isExport)
        {
            Advance();
            var name = Expect(TokenKind.Identifier, "the type name");
            Expect(TokenKind.NewLine, "end of line after the type name");
            if (Current.Kind != TokenKind.Indent)
                throw Error(Current, "expected the indented fields of the type");
            Advance();
            var definition = new TypeDefinition { IsExport = isExport, Name = name.Text };
            while (Current.Kind != TokenKind.Dedent && Current.Kind != TokenKind.EndOfFile)
            {
                if (Current.Kind == TokenKind.NewLine)
                {
                    Advance();
                    continue;
                }
                var start = Current;
                bool isVarip = false;
                if (Current.IsWord("varip") && Peek(1).Kind == TokenKind.Identifier)
                {
                    isVarip = true;
                    Advance();
                }
                int mark = _i;
                var type = TryParseTypeReference();
                string fieldName;
                if (type != null && IsName(Current))
                {
                    fieldName = Advance().Text;
                }
                else
                {
                    _i = mark;
                    type = null;
                    fieldName = Expect(TokenKind.Identifier, "a field name").Text;
                }
                Expression? defaultValue = null;
                if (Match(TokenKind.Assign))
                    defaultValue = ParseExpression();
                definition.Fields.Add(new TypeField { IsVarip = isVarip, Type = type, Name = fieldName, Default = defaultValue, Line = start.Line, Column = start.Column });
                if (Current.Kind == TokenKind.NewLine)
                    Advance();
                else if (Current.Kind != TokenKind.Dedent)
                    throw Error(Current, $"unexpected {Describe(Current)} after the field");
            }
            Expect(TokenKind.Dedent, "end of the type definition");
            return definition;
        }

        private EnumDefinition ParseEnumDefinition(bool isExport)
        {
            Advance();
            var name = Expect(TokenKind.Identifier, "the enum name");
            Expect(TokenKind.NewLine, "end of line after the enum name");
            if (Current.Kind != TokenKind.Indent)
                throw Error(Current, "expected the indented members of the enum");
            Advance();
            var definition = new EnumDefinition { IsExport = isExport, Name = name.Text };
            while (Current.Kind != TokenKind.Dedent && Current.Kind != TokenKind.EndOfFile)
            {
                if (Current.Kind == TokenKind.NewLine)
                {
                    Advance();
                    continue;
                }
                var member = Expect(TokenKind.Identifier, "an enum member name");
                Expression? title = null;
                if (Match(TokenKind.Assign))
                    title = ParseExpression();
                definition.Members.Add(new EnumMember { Name = member.Text, Title = title, Line = member.Line, Column = member.Column });
                if (Current.Kind == TokenKind.NewLine)
                    Advance();
                else if (Current.Kind != TokenKind.Dedent)
                    throw Error(Current, $"unexpected {Describe(Current)} after the enum member");
            }
            Expect(TokenKind.Dedent, "end of the enum definition");
            return definition;
        }

        private ImportStatement ParseImport()
        {
            Advance();
            string user = ParseImportPart();
            Expect(TokenKind.Slash, "'/' in the import path");
            string library = ParseImportPart();
            Expect(TokenKind.Slash, "'/' in the import path");
            var version = Expect(TokenKind.IntLiteral, "the library version");
            string? alias = null;
            if (MatchWord("as"))
                alias = Expect(TokenKind.Identifier, "the alias").Text;
            return new ImportStatement
            {
                User = user, Library = library, Version = int.Parse(version.Text, CultureInfo.InvariantCulture), Alias = alias,
            };
        }

        private string ParseImportPart()
        {
            string part = Expect(TokenKind.Identifier, "a name in the import path").Text;
            while (Current.Kind == TokenKind.Minus && (Peek(1).Kind == TokenKind.Identifier || Peek(1).Kind == TokenKind.IntLiteral))
            {
                Advance();
                part += "-" + Advance().Text;
            }
            return part;
        }

        /// <summary>NewLine, Indent, statements, Dedent.</summary>
        private Block ParseBlock()
        {
            Expect(TokenKind.NewLine, "end of line before the indented block");
            if (Current.Kind != TokenKind.Indent)
                throw Error(Current, "expected an indented block (four spaces or a tab)");
            Advance();
            var block = new Block { Line = Current.Line, Column = Current.Column };
            while (Current.Kind != TokenKind.Dedent && Current.Kind != TokenKind.EndOfFile)
            {
                if (Current.Kind == TokenKind.NewLine)
                {
                    Advance();
                    continue;
                }
                if (Current.Kind == TokenKind.Indent)
                    throw Error(Current, "unexpected indentation");
                ParseStatementsOnLine(block.Statements);
                EndStatement();
            }
            Expect(TokenKind.Dedent, "end of block");
            return block;
        }

        /// <summary>The statements of a one-line body (`f(x) => x * 2`, `1 => "one"`, `2 => a := 1, b := 2`).</summary>
        private Block SingleStatementBlock()
        {
            var block = new Block { Line = Current.Line, Column = Current.Column };
            ParseStatementsOnLine(block.Statements);
            return block;
        }

        // ----------------------------------------------------------------------------------------------------------
        // Expressions
        // ----------------------------------------------------------------------------------------------------------

        private Expression ParseExpression()
        {
            if (Current.Kind == TokenKind.Identifier)
            {
                switch (Current.Text)
                {
                    case "if": return ParseIf();
                    case "for": return ParseFor();
                    case "while": return ParseWhile();
                    case "switch" when IsSwitchStart(): return ParseSwitch();
                    case "once" when IsOnceStart(): return ParseOnce();
                }
            }
            return ParseTernary();
        }

        private Expression ParseTernary()
        {
            var condition = ParseOr();
            if (Current.Kind != TokenKind.Question)
                return condition;
            Advance();
            var whenTrue = ParseTernary();
            Expect(TokenKind.Colon, "':' of the conditional operator");
            var whenFalse = ParseTernary();
            return new ConditionalExpression { Condition = condition, WhenTrue = whenTrue, WhenFalse = whenFalse, Line = condition.Line, Column = condition.Column };
        }

        private Expression ParseOr()
        {
            var left = ParseAnd();
            while (Current.IsWord("or"))
            {
                Advance();
                left = Binary(left, BinaryOperator.Or, ParseAnd());
            }
            return left;
        }

        private Expression ParseAnd()
        {
            var left = ParseEquality();
            while (Current.IsWord("and"))
            {
                Advance();
                left = Binary(left, BinaryOperator.And, ParseEquality());
            }
            return left;
        }

        private Expression ParseEquality()
        {
            var left = ParseComparison();
            while (true)
            {
                BinaryOperator op;
                switch (Current.Kind)
                {
                    case TokenKind.Equal: op = BinaryOperator.Equal; break;
                    case TokenKind.NotEqual: op = BinaryOperator.NotEqual; break;
                    default: return left;
                }
                Advance();
                left = Binary(left, op, ParseComparison());
            }
        }

        private Expression ParseComparison()
        {
            var left = ParseAdditive();
            while (true)
            {
                BinaryOperator op;
                switch (Current.Kind)
                {
                    case TokenKind.Less: op = BinaryOperator.Less; break;
                    case TokenKind.LessEqual: op = BinaryOperator.LessEqual; break;
                    case TokenKind.Greater: op = BinaryOperator.Greater; break;
                    case TokenKind.GreaterEqual: op = BinaryOperator.GreaterEqual; break;
                    default: return left;
                }
                Advance();
                left = Binary(left, op, ParseAdditive());
            }
        }

        private Expression ParseAdditive()
        {
            var left = ParseMultiplicative();
            while (true)
            {
                BinaryOperator op;
                switch (Current.Kind)
                {
                    case TokenKind.Plus: op = BinaryOperator.Add; break;
                    case TokenKind.Minus: op = BinaryOperator.Subtract; break;
                    default: return left;
                }
                Advance();
                left = Binary(left, op, ParseMultiplicative());
            }
        }

        private Expression ParseMultiplicative()
        {
            var left = ParseUnary();
            while (true)
            {
                BinaryOperator op;
                switch (Current.Kind)
                {
                    case TokenKind.Star: op = BinaryOperator.Multiply; break;
                    case TokenKind.Slash: op = BinaryOperator.Divide; break;
                    case TokenKind.Percent: op = BinaryOperator.Modulo; break;
                    default: return left;
                }
                Advance();
                left = Binary(left, op, ParseUnary());
            }
        }

        private static BinaryExpression Binary(Expression left, BinaryOperator op, Expression right) =>
            new BinaryExpression { Left = left, Operator = op, Right = right, Line = left.Line, Column = left.Column };

        private Expression ParseUnary()
        {
            var t = Current;
            if (t.IsWord("not"))
            {
                Advance();
                return new UnaryExpression { Operator = UnaryOperator.Not, Operand = ParseUnary(), Line = t.Line, Column = t.Column };
            }
            if (t.Kind == TokenKind.Minus)
            {
                Advance();
                return new UnaryExpression { Operator = UnaryOperator.Minus, Operand = ParseUnary(), Line = t.Line, Column = t.Column };
            }
            if (t.Kind == TokenKind.Plus)
            {
                Advance();
                return new UnaryExpression { Operator = UnaryOperator.Plus, Operand = ParseUnary(), Line = t.Line, Column = t.Column };
            }
            return ParsePostfix();
        }

        /// <summary>Member access, calls, type arguments and `[]` history after a primary expression.</summary>
        private Expression ParsePostfix()
        {
            var expression = ParsePrimary();
            while (true)
            {
                if (Current.Kind == TokenKind.Dot && Peek(1).Kind == TokenKind.Identifier)
                {
                    Advance();
                    var member = Advance();
                    expression = new MemberAccessExpression { Target = expression, Member = member.Text, Line = expression.Line, Column = expression.Column };
                }
                else if (Current.Kind == TokenKind.LParen)
                {
                    Advance();
                    var call = new CallExpression { Callee = expression, Line = expression.Line, Column = expression.Column };
                    ParseArguments(call.Arguments);
                    expression = call;
                }
                else if (Current.Kind == TokenKind.LBracket)
                {
                    Advance();
                    var offset = ParseTernary();
                    Expect(TokenKind.RBracket, "']'");
                    expression = new HistoryExpression { Target = expression, Offset = offset, Line = expression.Line, Column = expression.Column };
                }
                else if (Current.Kind == TokenKind.Less && TryParseGenericCall(expression, out var generic))
                {
                    expression = generic;
                }
                else
                {
                    return expression;
                }
            }
        }

        /// <summary>At `&lt;` after a callee: `&lt;type, ...&gt;(args)`; false with the position restored when the `&lt;`
        /// is a comparison.</summary>
        private bool TryParseGenericCall(Expression callee, out Expression result)
        {
            int mark = _i;
            var typeArguments = new List<TypeReference>();
            if (TryParseTypeArguments(typeArguments) && Current.Kind == TokenKind.LParen)
            {
                Advance();
                var call = new CallExpression { Callee = callee, TypeArguments = typeArguments, Line = callee.Line, Column = callee.Column };
                ParseArguments(call.Arguments);
                result = call;
                return true;
            }
            _i = mark;
            result = callee;
            return false;
        }

        /// <summary>After `(`: positional and named arguments up to and including `)`.</summary>
        private void ParseArguments(List<Argument> into)
        {
            while (Current.Kind != TokenKind.RParen)
            {
                var start = Current;
                string? name = null;
                if (Current.Kind == TokenKind.Identifier && Peek(1).Kind == TokenKind.Assign)
                {
                    name = Advance().Text;
                    Advance();
                }
                var value = ParseExpression();
                into.Add(new Argument { Name = name, Value = value, Line = start.Line, Column = start.Column });
                if (!Match(TokenKind.Comma))
                    break;
            }
            Expect(TokenKind.RParen, "')'");
        }

        private Expression ParsePrimary()
        {
            var t = Current;
            switch (t.Kind)
            {
                case TokenKind.IntLiteral:
                    Advance();
                    return new LiteralExpression { Kind = LiteralKind.Int, Text = t.Text, Line = t.Line, Column = t.Column };
                case TokenKind.FloatLiteral:
                    Advance();
                    return new LiteralExpression { Kind = LiteralKind.Float, Text = t.Text, Line = t.Line, Column = t.Column };
                case TokenKind.StringLiteral:
                    Advance();
                    return new LiteralExpression { Kind = LiteralKind.String, Text = t.Text, Line = t.Line, Column = t.Column };
                case TokenKind.ColorLiteral:
                    Advance();
                    return new LiteralExpression { Kind = LiteralKind.Color, Text = t.Text, Line = t.Line, Column = t.Column };
                case TokenKind.Identifier:
                    if (t.Text == "true" || t.Text == "false")
                    {
                        Advance();
                        return new LiteralExpression { Kind = LiteralKind.Bool, Text = t.Text, Line = t.Line, Column = t.Column };
                    }
                    if (IsHardKeyword(t.Text) && !(t.Text == "switch" && !IsSwitchStart()))
                        throw Error(t, $"unexpected keyword '{t.Text}'");
                    Advance();
                    return new NameExpression { Name = t.Text, Line = t.Line, Column = t.Column };
                case TokenKind.LParen:
                {
                    Advance();
                    var inner = ParseExpression();
                    Expect(TokenKind.RParen, "')'");
                    return inner;
                }
                case TokenKind.LBracket:
                {
                    Advance();
                    var tuple = new TupleExpression { Line = t.Line, Column = t.Column };
                    while (Current.Kind != TokenKind.RBracket)
                    {
                        tuple.Elements.Add(ParseExpression());
                        if (!Match(TokenKind.Comma))
                            break;
                    }
                    Expect(TokenKind.RBracket, "']'");
                    return tuple;
                }
                default:
                    throw Error(t, $"expected an expression, found {Describe(t)}");
            }
        }

        // ----------------------------------------------------------------------------------------------------------
        // Control structures (expressions in Pine)
        // ----------------------------------------------------------------------------------------------------------

        private IfExpression ParseIf(bool elseIf = false)
        {
            var start = Advance();
            var condition = ParseTernary();
            var then = ParseBlock();
            Block? otherwise = null;
            if (Current.IsWord("else"))
            {
                Advance();
                if (Current.IsWord("if"))
                {
                    var nested = ParseIf(elseIf: true);
                    otherwise = new Block { Line = nested.Line, Column = nested.Column };
                    otherwise.Statements.Add(new ExpressionStatement { Expression = nested, Line = nested.Line, Column = nested.Column });
                }
                else
                {
                    otherwise = ParseBlock();
                }
            }
            return new IfExpression { Condition = condition, Then = then, Else = otherwise, ElseIf = elseIf, Line = start.Line, Column = start.Column };
        }

        private Expression ParseFor()
        {
            var start = Advance();
            if (Current.Kind == TokenKind.LBracket)
            {
                Advance();
                var targets = new List<string>();
                do
                {
                    targets.Add(Expect(TokenKind.Identifier, "a loop variable").Text);
                }
                while (Match(TokenKind.Comma));
                Expect(TokenKind.RBracket, "']'");
                ExpectWord("in");
                var iterable = ParseTernary();
                var loop = new ForInExpression { Iterable = iterable, Body = ParseBlock(), Line = start.Line, Column = start.Column };
                loop.Targets.AddRange(targets);
                return loop;
            }
            // `for var j = a to b`: a published script (corpus PineScripts-Permissive) writes the counter with `var`.
            var counterMode = DeclarationMode.None;
            if ((Current.IsWord("var") || Current.IsWord("varip")) && Peek(1).Kind == TokenKind.Identifier)
                counterMode = Advance().Text == "var" ? DeclarationMode.Var : DeclarationMode.Varip;
            var counterType = TryParseLoopVariableType();
            var counter = Expect(TokenKind.Identifier, "the loop variable");
            if (Current.IsWord("in"))
            {
                Advance();
                var iterable = ParseTernary();
                var loop = new ForInExpression
                {
                    CounterMode = counterMode, CounterType = counterType, Iterable = iterable, Body = ParseBlock(),
                    Line = start.Line, Column = start.Column,
                };
                loop.Targets.Add(counter.Text);
                return loop;
            }
            Expect(TokenKind.Assign, "'=' of the for loop");
            var from = ParseTernary();
            ExpectWord("to");
            var to = ParseTernary();
            Expression? step = null;
            if (MatchWord("by"))
                step = ParseTernary();
            var body = ParseBlock();
            return new ForToExpression
            {
                CounterMode = counterMode, CounterType = counterType, Counter = counter.Text, From = from, To = to, Step = step,
                Body = body,
                Line = start.Line, Column = start.Column,
            };
        }

        /// <summary>An optional type before the loop variable (`for int i = 0 to 9`, `for float v in values`), which
        /// TradingView accepts; null, with the position restored, when the loop variable follows `for` directly.</summary>
        private TypeReference? TryParseLoopVariableType()
        {
            int mark = _i;
            var type = TryParseTypeReference();
            if (type != null && Current.Kind == TokenKind.Identifier && (Peek(1).Kind == TokenKind.Assign || Peek(1).IsWord("in")))
                return type;
            _i = mark;
            return null;
        }

        private WhileExpression ParseWhile()
        {
            var start = Advance();
            var condition = ParseTernary();
            var body = ParseBlock();
            return new WhileExpression { Condition = condition, Body = body, Line = start.Line, Column = start.Column };
        }

        private SwitchExpression ParseSwitch()
        {
            var start = Advance();
            Expression? subject = null;
            if (Current.Kind != TokenKind.NewLine)
                subject = ParseTernary();
            Expect(TokenKind.NewLine, "end of line after 'switch'");
            if (Current.Kind != TokenKind.Indent)
                throw Error(Current, "expected the indented cases of the switch");
            Advance();
            var result = new SwitchExpression { Subject = subject, Line = start.Line, Column = start.Column };
            while (Current.Kind != TokenKind.Dedent && Current.Kind != TokenKind.EndOfFile)
            {
                if (Current.Kind == TokenKind.NewLine)
                {
                    Advance();
                    continue;
                }
                var caseStart = Current;
                Expression? pattern = null;
                if (Current.Kind != TokenKind.Arrow)
                    pattern = ParseTernary();
                Expect(TokenKind.Arrow, "'=>' of the switch case");
                Block body;
                if (Current.Kind == TokenKind.NewLine)
                {
                    body = ParseBlock();
                }
                else
                {
                    body = SingleStatementBlock();
                    EndStatement();
                }
                result.Cases.Add(new SwitchCase { Pattern = pattern, Body = body, Line = caseStart.Line, Column = caseStart.Column });
            }
            Expect(TokenKind.Dedent, "end of the switch");
            return result;
        }

        /// <summary>`once` is a keyword only in version 6 and only where a block follows: `once` + end of line,
        /// `once cond`, or `once (cond)` whose closing parenthesis is followed by end of line and an indented block.</summary>
        private bool IsOnceStart()
        {
            if ((_version ?? 6) < 6)
                return false;
            var next = Peek(1);
            if (next.Kind == TokenKind.NewLine || (next.Kind == TokenKind.Identifier && !next.IsWord("and") && !next.IsWord("or")))
                return true;
            if (next.Kind != TokenKind.LParen)
                return false;
            int j = 2;
            int depth = 1;
            while (depth > 0)
            {
                var kind = Peek(j).Kind;
                if (kind == TokenKind.LParen || kind == TokenKind.LBracket)
                    depth++;
                else if (kind == TokenKind.RParen || kind == TokenKind.RBracket)
                    depth--;
                else if (kind == TokenKind.NewLine || kind == TokenKind.EndOfFile)
                    return false;
                j++;
            }
            return Peek(j).Kind == TokenKind.NewLine && Peek(j + 1).Kind == TokenKind.Indent;
        }

        private OnceExpression ParseOnce()
        {
            var start = Advance();
            Expression? condition = null;
            if (Current.Kind != TokenKind.NewLine)
                condition = ParseTernary();
            var body = ParseBlock();
            return new OnceExpression { Condition = condition, Body = body, Line = start.Line, Column = start.Column };
        }
    }
}
