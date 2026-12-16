// MIT License. Copyright (c) Quantrosoft Pte. Ltd.
//
// Permission is hereby granted, free of charge, to any person obtaining a copy
// of this software and associated documentation files (the "Software"), to deal
// in the Software without restriction, including without limitation the rights
// to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
// copies of the Software, and to permit persons to whom the Software is
// furnished to do so, subject to the following conditions:
//
// The above copyright notice and this permission notice shall be included in all
// copies or substantial portions of the Software.
//
// THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
// IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
// FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
// AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
// LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
// OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
// SOFTWARE.

namespace QuantroLean.Mql.Runtime
{
    /// <summary>
    /// The emitter's bool/number conversion helpers. They are imported with <c>using static</c> so both a generated EA
    /// class and its static globals holder (class G, which does not derive from MqlProgram) can call them unqualified:
    /// a global like <c>int found = false;</c> becomes <c>public static int found = I(false);</c> in G.
    /// </summary>
    /// <summary>
    /// MQL's <c>NULL</c> (<c>#define NULL 0</c>) is 0 for a number, the null string for a string and the null pointer
    /// for an object. In a C# call argument the target type is a method parameter, so a value that converts implicitly
    /// to each of those lets one emitted token bind whatever the parameter is: <c>iMA(sym, NULL, ...)</c> picks the int
    /// overload, a string parameter gets null. (A pointer assignment <c>obj = NULL</c> stays plain C# null; only a call
    /// argument that is a bare NULL literal is emitted as MqlNull.Null.)
    /// </summary>
    public sealed class MqlNull
    {
        public static readonly MqlNull Null = new MqlNull();
        private MqlNull() { }
        public static implicit operator int(MqlNull _) => 0;
        public static implicit operator uint(MqlNull _) => 0;
        public static implicit operator long(MqlNull _) => 0;
        public static implicit operator ulong(MqlNull _) => 0;
        public static implicit operator short(MqlNull _) => 0;
        public static implicit operator ushort(MqlNull _) => 0;
        public static implicit operator byte(MqlNull _) => 0;
        public static implicit operator sbyte(MqlNull _) => 0;
        public static implicit operator char(MqlNull _) => '\0';
        public static implicit operator double(MqlNull _) => 0.0;
        public static implicit operator float(MqlNull _) => 0f;
        public static implicit operator bool(MqlNull _) => false;
        public static implicit operator string(MqlNull _) => null;
    }

    /// <summary>
    /// A permissive argument placeholder for a NOT-WIRED built-in stub. MQL converts freely between the numeric types
    /// and treats 0/NULL as the current symbol where a string is wanted, so a stub that ignores its arguments should
    /// accept any of them rather than force the one declared type on the caller. An implicit conversion from each MQL
    /// scalar lets a parameter typed <c>MqlArg</c> bind an int, double, bool, string, enum (emitted as an int) or NULL
    /// argument without the call failing (CS1503). Used only by the stub MQL4 indicator forms; when one is wired to a
    /// real indicator its parameters take their proper types again.
    /// </summary>
    public readonly struct MqlArg
    {
        public static implicit operator MqlArg(int _) => default;
        public static implicit operator MqlArg(uint _) => default;
        public static implicit operator MqlArg(long _) => default;
        public static implicit operator MqlArg(ulong _) => default;
        public static implicit operator MqlArg(short _) => default;
        public static implicit operator MqlArg(ushort _) => default;
        public static implicit operator MqlArg(byte _) => default;
        public static implicit operator MqlArg(sbyte _) => default;
        public static implicit operator MqlArg(double _) => default;
        public static implicit operator MqlArg(float _) => default;
        public static implicit operator MqlArg(bool _) => default;
        public static implicit operator MqlArg(string _) => default;
        public static implicit operator MqlArg(MqlNull _) => default;
    }

    public static class MqlConv
    {
        // Truthiness: a numeric value in a logical context (if/while/for/&&/||/!) is true when non-zero.
        public static bool B(bool value) => value;
        public static bool B(long value) => value != 0;
        public static bool B(int value) => value != 0;
        public static bool B(double value) => value != 0.0;
        public static bool B(object value) => value != null;

        // A bool used as a number (MQL mixes bool with int freely: false==0, true==1, a bool compared with or assigned
        // to an integer). The emitter wraps a bool operand in I(...) when the other side of a comparison is numeric.
        public static int I(bool value) => value ? 1 : 0;
    }
}
