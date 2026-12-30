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
using System.Text;

namespace QuantroLean.Pine.Syntax
{
    /// <summary>The lexer's result: the tokens and the script's `//@version=N` (null when absent; TradingView treats
    /// a script without the annotation as version 1).</summary>
    public sealed class LexResult
    {
        public IReadOnlyList<Token> Tokens { get; }
        public int? Version { get; }

        public LexResult(IReadOnlyList<Token> tokens, int? version)
        {
            Tokens = tokens;
            Version = version;
        }
    }

    /// <summary>
    /// Hand-written lexer for Pine Script. It turns the text into tokens and the line structure into NewLine, Indent and
    /// Dedent tokens, applying TradingView's rules:
    /// <list type="bullet">
    /// <item>a local block is indented by four spaces or a tab; a tab advances to the next multiple of four columns;</item>
    /// <item>a line whose indentation is not a multiple of four continues the line above (line wrapping);</item>
    /// <item>inside parentheses and square brackets a line break is white space;</item>
    /// <item>a line that follows a line ending in an operator, `=`, `:=`, `.`, `?`, `:`, `and`, `or` or `not`, or
    /// that itself starts with an operator that cannot start a statement (`?`, `:`, `and`, `or`, a comparison, `*`, `/`,
    /// `%`, `.member`), also continues the line above. TradingView accepts such wraps only with an indentation that is
    /// not a multiple of four; accepting them here as well parses a superset of the valid scripts and never changes the
    /// meaning of a valid one;</item>
    /// <item>blank lines and comment-only lines carry no structure; `//@version=N` is read, other `//@` lines are kept
    /// as annotations of the next token.</item>
    /// </list>
    /// `\r` is ignored everywhere, so CRLF files lex like LF files. A NewLine token ends every logical line; Indent and
    /// Dedent tokens open and close blocks at the start of the next logical line, one Dedent per closed level.
    /// </summary>
    public sealed class Lexer
    {
        private readonly string _text;
        private readonly string _file;
        private readonly List<Token> _tokens = new List<Token>();
        private readonly Stack<int> _indents = new Stack<int>();
        private readonly List<string> _pendingAnnotations = new List<string>();
        private int _pos;
        private int _line = 1;
        private int _lineStart;
        private int _depth;          // nesting depth of ( and [
        private bool _lineOpen;      // the current logical line has tokens and no NewLine yet
        private Token? _last;        // the last significant token
        private int? _version;

        private Lexer(string text, string file)
        {
            _text = text;
            _file = file;
            _indents.Push(0);
        }

        public static LexResult Lex(string text, string file)
        {
            var lexer = new Lexer(text, file);
            lexer.Run();
            return new LexResult(lexer._tokens, lexer._version);
        }

        private int Column => _pos - _lineStart + 1;

        private char Peek(int offset) => _pos + offset < _text.Length ? _text[_pos + offset] : '\0';

        private PineSyntaxException Error(string detail) => new PineSyntaxException(_file, _line, Column, detail);

        private void Run()
        {
            if (_pos < _text.Length && _text[_pos] == '﻿')
            {
                _pos++;
                _lineStart = _pos;
            }
            bool lineStart = true;
            while (true)
            {
                if (lineStart)
                {
                    lineStart = false;
                    HandleLineStart();
                }
                if (_pos >= _text.Length)
                    break;
                char c = _text[_pos];
                if (c == '\n')
                {
                    _pos++;
                    _line++;
                    _lineStart = _pos;
                    lineStart = true;
                    continue;
                }
                if (c == ' ' || c == '\t' || c == '\r')
                {
                    _pos++;
                    continue;
                }
                if (c == '/' && Peek(1) == '/')
                {
                    ReadComment();
                    continue;
                }
                LexToken();
            }
            if (_lineOpen)
                EmitNewLine();
            while (_indents.Count > 1)
            {
                _indents.Pop();
                Emit(TokenKind.Dedent, "", _line, Column);
            }
            Emit(TokenKind.EndOfFile, "", _line, Column);
        }

        /// <summary>At the start of a physical line: measures the indentation and decides whether the line continues the
        /// logical line above or starts a new one, emitting NewLine / Indent / Dedent accordingly.</summary>
        private void HandleLineStart()
        {
            int indent = 0;
            int p = _pos;
            while (p < _text.Length)
            {
                char c = _text[p];
                if (c == ' ')
                    indent++;
                else if (c == '\t')
                    indent = (indent / 4 + 1) * 4;
                else if (c != '\r')
                    break;
                p++;
            }
            // Full-width spaces (U+3000) before a comment that has the line for itself: TradingView takes them (measured in
            // v5 and v6, tealscript-oracle v9, fullwidth-prefix); anywhere else they are not measured.
            int comment = p;
            while (comment < _text.Length && _text[comment] is ' ' or '\t' or '\u3000')
                comment++;
            if (comment + 1 < _text.Length && _text[comment] == '/' && _text[comment + 1] == '/')
                p = comment;
            _pos = p;
            if (p >= _text.Length)
                return;                                   // end of file
            char first = _text[p];
            if (first == '\n')
                return;                                   // blank line
            if (first == '/' && Peek(1) == '/')
            {
                ReadComment();                            // comment-only line
                return;
            }
            if (_depth > 0)
                return;                                   // inside ( ) or [ ]: the line continues
            if (_lineOpen)
            {
                bool continues = indent % 4 != 0 || EndsWithContinuation(_last) || StartsWithContinuation(p);
                if (continues)
                    return;
                EmitNewLine();
                _lineOpen = false;
            }
            int top = _indents.Peek();
            if (indent > top)
            {
                _indents.Push(indent);
                Emit(TokenKind.Indent, "", _line, Column);
            }
            else
            {
                while (indent < _indents.Peek())
                {
                    _indents.Pop();
                    Emit(TokenKind.Dedent, "", _line, Column);
                }
                if (indent != _indents.Peek())
                    throw Error("unindent does not match any outer indentation level");
            }
        }

        private static bool EndsWithContinuation(Token? last)
        {
            if (last == null)
                return false;
            switch (last.Kind)
            {
                // not Comma: outside brackets a comma ends a statement of a comma-separated list, and TradingView accepts
                // a trailing one before a line break (seen in published scripts); inside brackets _depth > 0 continues
                case TokenKind.Dot:
                case TokenKind.LParen:
                case TokenKind.LBracket:
                case TokenKind.Assign:
                case TokenKind.Define:
                case TokenKind.Question:
                case TokenKind.Colon:
                case TokenKind.Plus:
                case TokenKind.Minus:
                case TokenKind.Star:
                case TokenKind.Slash:
                case TokenKind.Percent:
                case TokenKind.PlusAssign:
                case TokenKind.MinusAssign:
                case TokenKind.StarAssign:
                case TokenKind.SlashAssign:
                case TokenKind.PercentAssign:
                case TokenKind.Equal:
                case TokenKind.NotEqual:
                case TokenKind.Less:
                case TokenKind.LessEqual:
                case TokenKind.Greater:
                case TokenKind.GreaterEqual:
                    return true;
                case TokenKind.Identifier:
                    return last.Text == "and" || last.Text == "or" || last.Text == "not";
                default:
                    return false;
            }
        }

        /// <summary>True when the text at <paramref name="p"/> starts with an operator that cannot start a statement.</summary>
        private bool StartsWithContinuation(int p)
        {
            char c = _text[p];
            char n = p + 1 < _text.Length ? _text[p + 1] : '\0';
            switch (c)
            {
                case '?': return true;
                case ':': return n != '=';
                case '=': return n == '=';        // "==" continues; "=" and "=>" do not
                case '!': return n == '=';
                case '<':
                case '>':
                case '*':
                case '%': return true;
                case '/': return n != '/';
                case '.': return IsIdentifierStart(n);
                case 'a': return IsWordAt(p, "and");
                case 'o': return IsWordAt(p, "or");
                default: return false;
            }
        }

        private bool IsWordAt(int p, string word)
        {
            if (string.CompareOrdinal(_text, p, word, 0, word.Length) != 0)
                return false;
            int after = p + word.Length;
            return after >= _text.Length || !IsIdentifierPart(_text[after]);
        }

        /// <summary>Reads a `//` comment up to (not including) the line break. `//@version=N` sets the version, other
        /// `//@` lines become annotations of the next token.</summary>
        private void ReadComment()
        {
            int start = _pos;
            while (_pos < _text.Length && _text[_pos] != '\n')
                _pos++;
            string comment = _text.Substring(start + 2, _pos - start - 2).Trim(' ', '\t', '\r');
            if (comment.Length == 0 || comment[0] != '@')
                return;
            string body = comment.Substring(1).Trim();
            if (body.StartsWith("version", StringComparison.Ordinal))
            {
                string rest = body.Substring("version".Length).Trim();
                if (rest.StartsWith("=", StringComparison.Ordinal))
                    rest = rest.Substring(1).Trim();
                if (_version == null && int.TryParse(rest, NumberStyles.None, CultureInfo.InvariantCulture, out int version))
                    _version = version;
                return;
            }
            _pendingAnnotations.Add(body);
        }

        private void EmitNewLine()
        {
            if (_last != null)
                Emit(TokenKind.NewLine, "", _last.Line, _last.Column + Math.Max(1, _last.Text.Length));
            else
                Emit(TokenKind.NewLine, "", _line, Column);
        }

        private Token Emit(TokenKind kind, string text, int line, int column)
        {
            var token = new Token(kind, text, line, column);
            bool structural = kind == TokenKind.NewLine || kind == TokenKind.Indent || kind == TokenKind.Dedent;
            if (!structural && _pendingAnnotations.Count > 0)
            {
                token.Annotations = _pendingAnnotations.ToArray();
                _pendingAnnotations.Clear();
            }
            _tokens.Add(token);
            return token;
        }

        private void LexToken()
        {
            int line = _line;
            int column = Column;
            int start = _pos;
            char c = _text[_pos];
            TokenKind kind;
            string text;
            if (IsIdentifierStart(c))
            {
                while (_pos < _text.Length && IsIdentifierPart(_text[_pos]))
                    _pos++;
                kind = TokenKind.Identifier;
                text = _text.Substring(start, _pos - start);
            }
            else if (IsDigit(c) || (c == '.' && IsDigit(Peek(1))))
            {
                kind = LexNumber();
                text = _text.Substring(start, _pos - start);
            }
            else if (c == '"' || c == '\'')
            {
                kind = TokenKind.StringLiteral;
                text = LexString(c);
            }
            else if (c == '#')
            {
                _pos++;
                while (_pos < _text.Length && IsHexDigit(_text[_pos]))
                    _pos++;
                int digits = _pos - start - 1;
                if (digits != 6 && digits != 8)
                    throw new PineSyntaxException(_file, line, column, "a color literal is #RRGGBB or #RRGGBBAA");
                kind = TokenKind.ColorLiteral;
                text = _text.Substring(start, _pos - start);
            }
            else
            {
                kind = LexOperator(c, out int length);
                text = _text.Substring(start, length);
                _pos += length;
            }
            _last = Emit(kind, text, line, column);
            _lineOpen = true;
        }

        private TokenKind LexNumber()
        {
            bool isFloat = false;
            while (_pos < _text.Length && IsDigit(_text[_pos]))
                _pos++;
            if (_pos < _text.Length && _text[_pos] == '.')
            {
                char next = Peek(1);
                if (IsDigit(next))
                {
                    isFloat = true;
                    _pos++;
                    while (_pos < _text.Length && IsDigit(_text[_pos]))
                        _pos++;
                }
                else if (!IsIdentifierStart(next) && next != '.')
                {
                    isFloat = true;                       // "1." is a float literal
                    _pos++;
                }
            }
            if (_pos < _text.Length && (_text[_pos] == 'e' || _text[_pos] == 'E'))
            {
                int q = _pos + 1;
                if (q < _text.Length && (_text[q] == '+' || _text[q] == '-'))
                    q++;
                if (q < _text.Length && IsDigit(_text[q]))
                {
                    isFloat = true;
                    _pos = q;
                    while (_pos < _text.Length && IsDigit(_text[_pos]))
                        _pos++;
                }
            }
            return isFloat ? TokenKind.FloatLiteral : TokenKind.IntLiteral;
        }

        /// <summary>Reads a string literal in single or double quotes, or a triple-quoted (multiline) literal. User manual,
        /// Concepts / Strings (read 09.12.2026): the backslash is the escape character in Pine strings, `\n` is the
        /// newline and `\t` the tab, a backslash before a quote or a backslash makes it literal, and "If a backslash
        /// applied to a character does not form a supported escape sequence, the character's meaning does not change"
        /// - its example `"\This..."` displays `This` (image Strings-Escape-sequences-2), so the backslash is dropped.
        /// A multiline literal keeps every line break (as U+000A) and every indentation space, takes the same escapes
        /// (`\"` is "optional" there) and ends at the first unescaped triple delimiter.</summary>
        private string LexString(char quote)
        {
            int line = _line;
            int column = Column;
            if (Peek(1) == quote && Peek(2) == quote)
            {
                _pos += 3;
                var text = new StringBuilder();
                while (true)
                {
                    if (_pos >= _text.Length)
                        throw new PineSyntaxException(_file, line, column, "unterminated string literal");
                    char ch = _text[_pos];
                    if (ch == quote && Peek(1) == quote && Peek(2) == quote)
                        break;
                    if (ch == '\\')
                    {
                        LexEscape(text);
                        continue;
                    }
                    if (ch == '\n')
                    {
                        _line++;
                        _lineStart = _pos + 1;
                    }
                    if (ch != '\r')
                        text.Append(ch);
                    _pos++;
                }
                _pos += 3;
                return text.ToString();
            }
            var sb = new StringBuilder();
            _pos++;
            while (true)
            {
                if (_pos >= _text.Length)
                    throw new PineSyntaxException(_file, line, column, "unterminated string literal");
                char c = _text[_pos];
                if (c == '\r')
                {
                    _pos++;
                    continue;
                }
                if (c == '\n')
                {
                    // TradingView wraps a single-line string literal like any other line: it continues on the next line
                    // when that line is indented by one or more spaces. The Pine manual (Concepts / Strings, notice on
                    // line wrapping) specifies the value: the break and the indentation of a wrapped line become one
                    // space, no line terminator is added, and the construct is deprecated. Implemented to that text.
                    // Empty and white-space-only lines inside the literal are skipped until the indented line that
                    // continues it: TradingView's own published scripts have them in wrapped tooltip texts (corpus
                    // PineScripts-Permissive, "Multi-Time Period Charts"), so TradingView accepts them. The manual
                    // does not say what they add to the value; here they fold into the single space of the wrap.
                    int q = _pos + 1;
                    int lastLineStart = q;
                    int linesAdded = 1;
                    int indent;
                    while (true)
                    {
                        indent = 0;
                        while (q < _text.Length && (_text[q] == ' ' || _text[q] == '\t' || _text[q] == '\r'))
                        {
                            if (_text[q] != '\r')
                                indent++;
                            q++;
                        }
                        if (q < _text.Length && _text[q] == '\n')
                        {
                            q++;
                            linesAdded++;
                            lastLineStart = q;
                            continue;
                        }
                        break;
                    }
                    if (indent == 0 || q >= _text.Length)
                        throw new PineSyntaxException(_file, line, column, "unterminated string literal");
                    sb.Append(' ');
                    _line += linesAdded;
                    _lineStart = lastLineStart;
                    _pos = q;
                    continue;
                }
                if (c == quote)
                {
                    _pos++;
                    return sb.ToString();
                }
                if (c == '\\' && _pos + 1 < _text.Length)
                {
                    LexEscape(sb);
                    continue;
                }
                sb.Append(c);
                _pos++;
            }
        }

        /// <summary>The escape at the backslash under `_pos` (see LexString): `\n`, `\t`, otherwise the next character
        /// itself. A backslash before a line break is not described by the manual and is refused.</summary>
        private void LexEscape(StringBuilder sb)
        {
            if (_pos + 1 >= _text.Length)
                throw new PineSyntaxException(_file, _line, Column, "unterminated string literal");
            char e = _text[_pos + 1];
            if (e == '\r' || e == '\n')
                throw new PineSyntaxException(_file, _line, Column, "a backslash before a line break inside a string literal (not described by TradingView's manual)");
            sb.Append(e switch { 'n' => '\n', 't' => '\t', _ => e });
            _pos += 2;
        }

        private TokenKind LexOperator(char c, out int length)
        {
            char n = Peek(1);
            length = 1;
            switch (c)
            {
                case '(': _depth++; return TokenKind.LParen;
                case ')': if (_depth > 0) _depth--; return TokenKind.RParen;
                case '[': _depth++; return TokenKind.LBracket;
                case ']': if (_depth > 0) _depth--; return TokenKind.RBracket;
                case ',': return TokenKind.Comma;
                case '.': return TokenKind.Dot;
                case '?': return TokenKind.Question;
                case ':':
                    if (n == '=') { length = 2; return TokenKind.Define; }
                    return TokenKind.Colon;
                case '=':
                    if (n == '=') { length = 2; return TokenKind.Equal; }
                    if (n == '>') { length = 2; return TokenKind.Arrow; }
                    return TokenKind.Assign;
                case '!':
                    if (n == '=') { length = 2; return TokenKind.NotEqual; }
                    break;
                case '<':
                    if (n == '=') { length = 2; return TokenKind.LessEqual; }
                    return TokenKind.Less;
                case '>':
                    if (n == '=') { length = 2; return TokenKind.GreaterEqual; }
                    return TokenKind.Greater;
                case '+':
                    if (n == '=') { length = 2; return TokenKind.PlusAssign; }
                    return TokenKind.Plus;
                case '-':
                    if (n == '=') { length = 2; return TokenKind.MinusAssign; }
                    return TokenKind.Minus;
                case '*':
                    if (n == '=') { length = 2; return TokenKind.StarAssign; }
                    return TokenKind.Star;
                case '/':
                    if (n == '=') { length = 2; return TokenKind.SlashAssign; }
                    return TokenKind.Slash;
                case '%':
                    if (n == '=') { length = 2; return TokenKind.PercentAssign; }
                    return TokenKind.Percent;
            }
            throw Error($"unexpected character '{c}'");
        }

        private static bool IsIdentifierStart(char c) => c == '_' || (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z');

        private static bool IsIdentifierPart(char c) => IsIdentifierStart(c) || IsDigit(c);

        private static bool IsDigit(char c) => c >= '0' && c <= '9';

        private static bool IsHexDigit(char c) => IsDigit(c) || (c >= 'a' && c <= 'f') || (c >= 'A' && c <= 'F');
    }
}
