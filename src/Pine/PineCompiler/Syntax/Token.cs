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

namespace QuantroLean.Pine.Syntax
{
    /// <summary>
    /// Token kinds. Every word (identifier or keyword) is an <see cref="Identifier"/>: the parser decides by text and
    /// position whether a word is a keyword, because most Pine keywords are contextual (`type`, `method`, `enum`,
    /// `import`, `export`, `once`, `series`, `input`, `to`, `by`, `in`, `as` are ordinary names elsewhere, as in
    /// `syminfo.type` or `plot(series = close)`).
    /// NewLine, Indent and Dedent carry the line structure (see <see cref="Lexer"/>).
    /// </summary>
    public enum TokenKind
    {
        EndOfFile,
        NewLine,
        Indent,
        Dedent,

        Identifier,
        IntLiteral,
        FloatLiteral,
        StringLiteral,
        ColorLiteral,

        LParen,         // (
        RParen,         // )
        LBracket,       // [
        RBracket,       // ]
        Comma,          // ,
        Dot,            // .
        Assign,         // =
        Define,         // :=
        Arrow,          // =>
        Question,       // ?
        Colon,          // :

        Plus,           // +
        Minus,          // -
        Star,           // *
        Slash,          // /
        Percent,        // %
        PlusAssign,     // +=
        MinusAssign,    // -=
        StarAssign,     // *=
        SlashAssign,    // /=
        PercentAssign,  // %=

        Equal,          // ==
        NotEqual,       // !=
        Less,           // <
        LessEqual,      // <=
        Greater,        // >
        GreaterEqual,   // >=
    }

    /// <summary>One token with its source position (1-based line and column of its first character).</summary>
    public sealed class Token
    {
        public TokenKind Kind { get; }

        /// <summary>The lexeme; for string literals the unescaped value, for structural tokens empty.</summary>
        public string Text { get; }

        public int Line { get; }
        public int Column { get; }

        /// <summary>`//@...` comment lines directly before this token, without the `//@` (e.g. `variable A note`).</summary>
        public IReadOnlyList<string> Annotations { get; internal set; } = Array.Empty<string>();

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
            TokenKind.NewLine => "<newline>",
            TokenKind.Indent => "<indent>",
            TokenKind.Dedent => "<dedent>",
            TokenKind.EndOfFile => "<end of file>",
            TokenKind.StringLiteral => "\"" + Text + "\"",
            _ => Text,
        };
    }
}
