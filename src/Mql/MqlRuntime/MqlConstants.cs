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
        public const uint UINT_MAX = 4294967295;
        public const long LONG_MAX = 9223372036854775807L;
        public const long LONG_MIN = -9223372036854775808L;
        public const ulong ULONG_MAX = 18446744073709551615UL;
        public const short SHORT_MAX = 32767;
        public const short SHORT_MIN = -32768;
        public const int CHAR_MAX = 127;
        public const int CHAR_MIN = -128;
        public const int UCHAR_MAX = 255;
        public const int USHORT_MAX = 65535;
        public const float FLT_MAX = float.MaxValue;
        public const float FLT_MIN = 1.175494351e-38f;

        // MetaTrader's math constants (fmath.mqh): M_PI and friends.
        public const double M_PI = 3.14159265358979323846;
        public const double M_PI_2 = 1.57079632679489661923;
        public const double M_PI_4 = 0.785398163397448309616;
        public const double M_1_PI = 0.318309886183790671538;
        public const double M_2_PI = 0.636619772367581343076;
        public const double M_E = 2.71828182845904523536;
        public const double M_LOG2E = 1.44269504088896340736;
        public const double M_LOG10E = 0.434294481903251827651;
        public const double M_LN2 = 0.693147180559945309417;
        public const double M_LN10 = 2.30258509299404568402;
        public const double M_SQRT2 = 1.41421356237309504880;
        public const double M_SQRT1_2 = 0.707106781186547524401;
    }
}
