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

namespace QuantroLean.Mql.Syntax
{
    /// <summary>
    /// Token kinds of MQL4/MQL5. Every word (keyword, type name or identifier) is an <see cref="Identifier"/>: the
    /// parser decides by text whether a word is a keyword. MQL's keywords are reserved, but keeping them as identifiers
    /// in the lexer keeps the two dialects' keyword sets (MQL4 adds `start`/`init`/`deinit`, MQL5 adds OOP keywords) out
    /// of the lexer and matches the Pine engine's shape.
    /// A preprocessor line (`#property`, `#include`, `#define`, `#import`, `#ifdef`, ...) is one
    /// <see cref="PreprocessorLine"/> token carrying the whole logical line after the `#`; the parser splits it.
    /// </summary>
    public enum TokenKind
    {
        EndOfFile,
        PreprocessorLine,

        Identifier,
        IntLiteral,        // 123, 0x1F
        FloatLiteral,      // 1.5, .5, 1e5, 1.2e-3
        StringLiteral,     // "text" with escapes
        CharLiteral,       // 'A', '\n' (a 16-bit ushort in MQL)
        ColorLiteral,      // C'255,128,0'
        DateTimeLiteral,   // D'2024.01.02 12:30:00'

        LParen,            // (
        RParen,            // )
        LBracket,          // [
        RBracket,          // ]
        LBrace,            // {
        RBrace,            // }
        Comma,             // ,
        Dot,               // .
        Semicolon,         // ;
        Colon,             // :
        Scope,             // ::
        Question,          // ?

        Assign,            // =
        PlusAssign,        // +=
        MinusAssign,       // -=
        StarAssign,        // *=
        SlashAssign,       // /=
        PercentAssign,     // %=
        AmpAssign,         // &=
        PipeAssign,        // |=
        CaretAssign,       // ^=
        ShlAssign,         // <<=
        ShrAssign,         // >>=

        Plus,              // +
        Minus,             // -
        Star,              // *
        Slash,             // /
        Percent,           // %
        Increment,         // ++
        Decrement,         // --

        Equal,             // ==
        NotEqual,          // !=
        Less,              // <
        LessEqual,         // <=
        Greater,           // >
        GreaterEqual,      // >=

        AndAnd,            // &&
        OrOr,              // ||
        Not,               // !

        Amp,               // &
        Pipe,              // |
        Caret,             // ^
        Tilde,             // ~
        Shl,               // <<
        Shr,               // >>
    }

    /// <summary>One token with its source position (1-based line and column of its first character).</summary>
    public sealed class Token
    {
        public TokenKind Kind { get; }

        /// <summary>The lexeme; for string/char literals the unescaped value, for a preprocessor line the text after
        /// the `#`, for structural tokens the punctuation.</summary>
        public string Text { get; }

        public int Line { get; }
        public int Column { get; }

        public Token(TokenKind kind, string text, int line, int column)
        {
            Kind = kind;
            Text = text;
            Line = line;
            Column = column;
        }

        public bool IsWord(string word) => Kind == TokenKind.Identifier && Text == word;

        public override string ToString() => Kind switch
        {
            TokenKind.EndOfFile => "<end of file>",
            TokenKind.PreprocessorLine => "#" + Text,
            TokenKind.StringLiteral => "\"" + Text + "\"",
            TokenKind.CharLiteral => "'" + Text + "'",
            _ => Text,
        };
    }
}
