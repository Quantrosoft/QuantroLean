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
using System.Text;

namespace QuantroLean.Mql.Syntax
{
    /// <summary>
    /// Hand-written lexer for MQL4/MQL5. MQL is a C-style language: statements end with <c>;</c> and blocks are
    /// <c>{ }</c>, so there is no indentation structure to track (unlike Pine). Line breaks are white space inside
    /// code; a preprocessor directive (a line whose first non-blank character is <c>#</c>) is one
    /// <see cref="TokenKind.PreprocessorLine"/> token, with its logical line continued over a trailing backslash.
    /// <c>\r</c> is ignored, so CRLF files lex like LF files.
    /// </summary>
    public sealed class Lexer
    {
        private readonly string _text;
        private readonly string _file;
        private readonly List<Token> _tokens = new List<Token>();
        private int _pos;
        private int _line = 1;
        private int _lineStart;      // index of the first character of the current line
        private bool _atLineStart = true;   // only white space seen since the last newline

        private Lexer(string text, string file)
        {
            _text = text;
            _file = file;
        }

        public static IReadOnlyList<Token> Lex(string text, string file)
        {
            var lexer = new Lexer(text, file);
            lexer.Run();
            return lexer._tokens;
        }

        private char Cur => _pos < _text.Length ? _text[_pos] : '\0';
        private char Peek(int n = 1) => _pos + n < _text.Length ? _text[_pos + n] : '\0';
        private int Column => _pos - _lineStart + 1;

        private void NewLine()
        {
            _line++;
            _lineStart = _pos + 1;
            _atLineStart = true;
        }

        private void Add(TokenKind kind, string text, int line, int column) =>
            _tokens.Add(new Token(kind, text, line, column));

        private void Run()
        {
            while (_pos < _text.Length)
            {
                char c = Cur;

                if (c == '\r') { _pos++; continue; }
                if (c == '\n') { NewLine(); _pos++; continue; }
                if (c == ' ' || c == '\t') { _pos++; continue; }

                // Comments.
                if (c == '/' && Peek() == '/') { SkipLineComment(); continue; }
                if (c == '/' && Peek() == '*') { SkipBlockComment(); continue; }

                // Preprocessor directive: '#' as the first non-blank character of a line.
                if (c == '#' && _atLineStart) { LexPreprocessor(); continue; }

                _atLineStart = false;

                if (c == 'C' && Peek() == '\'') { LexDelimited(TokenKind.ColorLiteral); continue; }
                if (c == 'D' && Peek() == '\'') { LexDelimited(TokenKind.DateTimeLiteral); continue; }

                if (IsIdentStart(c)) { LexIdentifier(); continue; }
                if (char.IsDigit(c) || (c == '.' && char.IsDigit(Peek()))) { LexNumber(); continue; }
                if (c == '"') { LexString(); continue; }
                if (c == '\'') { LexChar(); continue; }

                LexOperator();
            }

            Add(TokenKind.EndOfFile, "", _line, Column);
        }

        private void SkipLineComment()
        {
            while (_pos < _text.Length && Cur != '\n') _pos++;
        }

        private void SkipBlockComment()
        {
            int line = _line, column = Column;
            _pos += 2; // skip /*
            while (_pos < _text.Length && !(Cur == '*' && Peek() == '/'))
            {
                if (Cur == '\n') NewLine();
                _pos++;
            }
            if (_pos >= _text.Length)
                throw new MqlSyntaxException(_file, line, column, "unterminated /* */ comment");
            _pos += 2; // skip */
        }

        private void LexPreprocessor()
        {
            int line = _line, column = Column;
            _pos++; // skip '#'
            var sb = new StringBuilder();
            while (_pos < _text.Length)
            {
                char c = Cur;
                if (c == '\n') break;
                if (c == '\r') { _pos++; continue; }
                // A backslash at the end of the line continues the directive onto the next line.
                if (c == '\\' && (Peek() == '\n' || (Peek() == '\r' && Peek(2) == '\n')))
                {
                    sb.Append(' ');
                    _pos++;                         // skip backslash
                    if (Cur == '\r') _pos++;        // skip CR
                    if (Cur == '\n') { NewLine(); _pos++; }
                    continue;
                }
                // A line comment ends the directive text.
                if (c == '/' && Peek() == '/') { SkipLineComment(); break; }
                sb.Append(c);
                _pos++;
            }
            Add(TokenKind.PreprocessorLine, sb.ToString().Trim(), line, column);
        }

        private static bool IsIdentStart(char c) => char.IsLetter(c) || c == '_';
        private static bool IsIdentPart(char c) => char.IsLetterOrDigit(c) || c == '_';

        private void LexIdentifier()
        {
            int line = _line, column = Column, start = _pos;
            while (_pos < _text.Length && IsIdentPart(Cur)) _pos++;
            Add(TokenKind.Identifier, _text.Substring(start, _pos - start), line, column);
        }

        private void LexNumber()
        {
            int line = _line, column = Column, start = _pos;

            // Hexadecimal integer.
            if (Cur == '0' && (Peek() == 'x' || Peek() == 'X'))
            {
                _pos += 2;
                while (_pos < _text.Length && Uri.IsHexDigit(Cur)) _pos++;
                Add(TokenKind.IntLiteral, _text.Substring(start, _pos - start), line, column);
                return;
            }

            bool isFloat = false;
            while (_pos < _text.Length && char.IsDigit(Cur)) _pos++;
            if (Cur == '.')
            {
                isFloat = true;
                _pos++;
                while (_pos < _text.Length && char.IsDigit(Cur)) _pos++;
            }
            if (Cur == 'e' || Cur == 'E')
            {
                isFloat = true;
                _pos++;
                if (Cur == '+' || Cur == '-') _pos++;
                while (_pos < _text.Length && char.IsDigit(Cur)) _pos++;
            }
            // A float suffix (f/F) is accepted and dropped; MQL has no such suffix, but be lenient.
            if (Cur == 'f' || Cur == 'F') { isFloat = true; _pos++; }

            Add(isFloat ? TokenKind.FloatLiteral : TokenKind.IntLiteral,
                _text.Substring(start, _pos - start), line, column);
        }

        private void LexString()
        {
            int line = _line, column = Column;
            _pos++; // skip opening "
            var sb = new StringBuilder();
            while (_pos < _text.Length && Cur != '"')
            {
                if (Cur == '\n')
                    throw new MqlSyntaxException(_file, line, column, "unterminated string literal");
                if (Cur == '\\') { sb.Append(ReadEscape()); continue; }
                sb.Append(Cur);
                _pos++;
            }
            if (_pos >= _text.Length)
                throw new MqlSyntaxException(_file, line, column, "unterminated string literal");
            _pos++; // skip closing "
            Add(TokenKind.StringLiteral, sb.ToString(), line, column);
        }

        private void LexChar()
        {
            int line = _line, column = Column;
            _pos++; // skip opening '
            var sb = new StringBuilder();
            while (_pos < _text.Length && Cur != '\'')
            {
                if (Cur == '\n')
                    throw new MqlSyntaxException(_file, line, column, "unterminated character literal");
                if (Cur == '\\') { sb.Append(ReadEscape()); continue; }
                sb.Append(Cur);
                _pos++;
            }
            if (_pos >= _text.Length)
                throw new MqlSyntaxException(_file, line, column, "unterminated character literal");
            _pos++; // skip closing '
            Add(TokenKind.CharLiteral, sb.ToString(), line, column);
        }

        // Reads one escape sequence starting at the backslash and returns the character(s) it stands for.
        private string ReadEscape()
        {
            int line = _line, column = Column;
            _pos++; // skip backslash
            if (_pos >= _text.Length)
                throw new MqlSyntaxException(_file, line, column, "unterminated escape sequence");
            char c = Cur;
            _pos++;
            switch (c)
            {
                case 'n': return "\n";
                case 't': return "\t";
                case 'r': return "\r";
                case '0': return "\0";
                case '\\': return "\\";
                case '"': return "\"";
                case '\'': return "'";
                case 'x':
                {
                    // \xhh..: hexadecimal character code.
                    var hex = new StringBuilder();
                    while (_pos < _text.Length && Uri.IsHexDigit(Cur)) { hex.Append(Cur); _pos++; }
                    if (hex.Length == 0)
                        throw new MqlSyntaxException(_file, line, column, "expected hexadecimal digits after \\x");
                    return ((char)Convert.ToInt32(hex.ToString(), 16)).ToString();
                }
                default:
                    // An unknown escape leaves the character itself (lenient; measure against MT5 before use).
                    return c.ToString();
            }
        }

        // C'...' and D'...': the content between the quotes, kept verbatim for the binder to interpret.
        private void LexDelimited(TokenKind kind)
        {
            int line = _line, column = Column;
            _pos += 2; // skip the C/D and the opening '
            var sb = new StringBuilder();
            while (_pos < _text.Length && Cur != '\'')
            {
                if (Cur == '\n')
                    throw new MqlSyntaxException(_file, line, column, "unterminated literal");
                sb.Append(Cur);
                _pos++;
            }
            if (_pos >= _text.Length)
                throw new MqlSyntaxException(_file, line, column, "unterminated literal");
            _pos++; // skip closing '
            Add(kind, sb.ToString(), line, column);
        }

        private void LexOperator()
        {
            int line = _line, column = Column;

            bool Match3(char a, char b, char c) => Cur == a && Peek() == b && Peek(2) == c;
            bool Match2(char a, char b) => Cur == a && Peek() == b;

            // Three-character operators.
            if (Match3('<', '<', '=')) { Emit(TokenKind.ShlAssign, "<<=", 3); return; }
            if (Match3('>', '>', '=')) { Emit(TokenKind.ShrAssign, ">>=", 3); return; }

            // Two-character operators.
            if (Match2('=', '=')) { Emit(TokenKind.Equal, "==", 2); return; }
            if (Match2('!', '=')) { Emit(TokenKind.NotEqual, "!=", 2); return; }
            if (Match2('<', '=')) { Emit(TokenKind.LessEqual, "<=", 2); return; }
            if (Match2('>', '=')) { Emit(TokenKind.GreaterEqual, ">=", 2); return; }
            if (Match2('<', '<')) { Emit(TokenKind.Shl, "<<", 2); return; }
            if (Match2('>', '>')) { Emit(TokenKind.Shr, ">>", 2); return; }
            if (Match2('&', '&')) { Emit(TokenKind.AndAnd, "&&", 2); return; }
            if (Match2('|', '|')) { Emit(TokenKind.OrOr, "||", 2); return; }
            if (Match2('+', '+')) { Emit(TokenKind.Increment, "++", 2); return; }
            if (Match2('-', '-')) { Emit(TokenKind.Decrement, "--", 2); return; }
            if (Match2('+', '=')) { Emit(TokenKind.PlusAssign, "+=", 2); return; }
            if (Match2('-', '=')) { Emit(TokenKind.MinusAssign, "-=", 2); return; }
            if (Match2('*', '=')) { Emit(TokenKind.StarAssign, "*=", 2); return; }
            if (Match2('/', '=')) { Emit(TokenKind.SlashAssign, "/=", 2); return; }
            if (Match2('%', '=')) { Emit(TokenKind.PercentAssign, "%=", 2); return; }
            if (Match2('&', '=')) { Emit(TokenKind.AmpAssign, "&=", 2); return; }
            if (Match2('|', '=')) { Emit(TokenKind.PipeAssign, "|=", 2); return; }
            if (Match2('^', '=')) { Emit(TokenKind.CaretAssign, "^=", 2); return; }
            if (Match2(':', ':')) { Emit(TokenKind.Scope, "::", 2); return; }

            // One-character operators and punctuation.
            char ch = Cur;
            TokenKind kind = ch switch
            {
                '(' => TokenKind.LParen,
                ')' => TokenKind.RParen,
                '[' => TokenKind.LBracket,
                ']' => TokenKind.RBracket,
                '{' => TokenKind.LBrace,
                '}' => TokenKind.RBrace,
                ',' => TokenKind.Comma,
                '.' => TokenKind.Dot,
                ';' => TokenKind.Semicolon,
                ':' => TokenKind.Colon,
                '?' => TokenKind.Question,
                '=' => TokenKind.Assign,
                '+' => TokenKind.Plus,
                '-' => TokenKind.Minus,
                '*' => TokenKind.Star,
                '/' => TokenKind.Slash,
                '%' => TokenKind.Percent,
                '<' => TokenKind.Less,
                '>' => TokenKind.Greater,
                '!' => TokenKind.Not,
                '&' => TokenKind.Amp,
                '|' => TokenKind.Pipe,
                '^' => TokenKind.Caret,
                '~' => TokenKind.Tilde,
                _ => throw new MqlSyntaxException(_file, line, column, $"unexpected character '{ch}'"),
            };
            Emit(kind, ch.ToString(), 1);
        }

        private void Emit(TokenKind kind, string text, int length)
        {
            int line = _line, column = Column;
            Add(kind, text, line, column);
            _pos += length;
        }
    }
}
