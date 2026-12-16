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

namespace QuantroLean.Mql.Runtime
{
    /// <summary>
    /// The global named constants of MQL4/MQL5 that are plain values (not enum members). The generated C# imports this
    /// with <c>using static</c>, so an EA names them unqualified, the way MQL does. A starter subset grown as the
    /// corpus needs more.
    /// </summary>
    public static class MqlConstants
    {
        // MQL4's mixed-case / uppercase boolean spellings. true/false (lowercase) are C# literals handled by the lexer;
        // True/False are bool aliases, TRUE/FALSE the old integer macros (1/0) MQL4 also accepts.
        public const bool True = true;
        public const bool False = false;
        public const int TRUE = 1;
        public const int FALSE = 0;

        // OnInit return codes (ENUM_INIT_RETCODE).
        public const int INIT_SUCCEEDED = 0;
        public const int INIT_FAILED = -1;
        public const int INIT_PARAMETERS_INCORRECT = 1;
        public const int INIT_AGENT_NOT_SUITABLE = 2;

        // Limit values used as sentinels.
        public const double EMPTY_VALUE = double.MaxValue;   // MQL5: DBL_MAX for an empty indicator buffer value
        public const int WRONG_VALUE = -1;
        public const int INVALID_HANDLE = -1;

        // Common boolean-ish and math limits an EA may reference.
        public const double DBL_MAX = double.MaxValue;
        public const double DBL_MIN = 2.2250738585072014e-308;
        public const double DBL_EPSILON = 2.2204460492503131e-016;
        public const int INT_MAX = 2147483647;
        public const int INT_MIN = -2147483648;
    }
}
