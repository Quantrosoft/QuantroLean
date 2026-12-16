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
    /// An MQL syntax error. The front end stops at the first one and names the file, the line and the column
    /// (1-based), so that an unsupported or malformed construct is never skipped silently. Same shape as the Pine
    /// engine's diagnostic: <c>file(line,column): error: detail</c>.
    /// </summary>
    public sealed class MqlSyntaxException : Exception
    {
        public string File { get; }
        public int Line { get; }
        public int Column { get; }
        public string Detail { get; }

        public MqlSyntaxException(string file, int line, int column, string detail)
            : base($"{file}({line},{column}): error: {detail}")
        {
            File = file;
            Line = line;
            Column = column;
            Detail = detail;
        }
    }
}
