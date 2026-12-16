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

namespace QuantroLean.Mql.Binding
{
    public enum MqlTypeKind
    {
        Void,
        Bool,
        // Integer family, in widening order (used for the usual arithmetic conversions).
        Char, UChar, Short, UShort, Int, UInt, Long, ULong,
        // datetime and color are integer-based in MQL but kept distinct for formatting and semantics.
        Datetime, Color,
        // Floating family.
        Float, Double,
        String,
        Enum,
        Struct,
        Class,
        Array,
        Pointer,
        /// <summary>A type the binder could not resolve (an unknown built-in's result, or a type from an #include that
        /// was not linked). Accepted everywhere so one unknown does not cascade into many errors.</summary>
        Unknown,
    }

    /// <summary>
    /// A resolved MQL type. Primitive types are shared singletons; arrays, pointers and named types (enum, struct,
    /// class) are created as needed. Pine's qualifier lattice has no MQL counterpart; what matters here for code
    /// generation is the C# type and MQL's integer-vs-floating distinction (integer division truncates).
    /// </summary>
    public sealed class MqlType
    {
        public MqlTypeKind Kind { get; }
        /// <summary>The declared name for Enum/Struct/Class; null otherwise.</summary>
        public string? Name { get; }
        /// <summary>The element type for Array and Pointer; null otherwise.</summary>
        public MqlType? Element { get; }
        /// <summary>Number of array dimensions (1 for <c>[]</c>, 2 for <c>[][]</c>); 0 for a non-array.</summary>
        public int Rank { get; }

        private MqlType(MqlTypeKind kind, string? name = null, MqlType? element = null, int rank = 0)
        {
            Kind = kind;
            Name = name;
            Element = element;
            Rank = rank;
        }

        public static readonly MqlType Void = new MqlType(MqlTypeKind.Void);
        public static readonly MqlType Bool = new MqlType(MqlTypeKind.Bool);
        public static readonly MqlType Char = new MqlType(MqlTypeKind.Char);
        public static readonly MqlType UChar = new MqlType(MqlTypeKind.UChar);
        public static readonly MqlType Short = new MqlType(MqlTypeKind.Short);
        public static readonly MqlType UShort = new MqlType(MqlTypeKind.UShort);
        public static readonly MqlType Int = new MqlType(MqlTypeKind.Int);
        public static readonly MqlType UInt = new MqlType(MqlTypeKind.UInt);
        public static readonly MqlType Long = new MqlType(MqlTypeKind.Long);
        public static readonly MqlType ULong = new MqlType(MqlTypeKind.ULong);
        public static readonly MqlType Datetime = new MqlType(MqlTypeKind.Datetime);
        public static readonly MqlType Color = new MqlType(MqlTypeKind.Color);
        public static readonly MqlType Float = new MqlType(MqlTypeKind.Float);
        public static readonly MqlType Double = new MqlType(MqlTypeKind.Double);
        public static readonly MqlType String = new MqlType(MqlTypeKind.String);
        public static readonly MqlType Unknown = new MqlType(MqlTypeKind.Unknown);

        public static MqlType MakeEnum(string name) => new MqlType(MqlTypeKind.Enum, name);
        public static MqlType MakeStruct(string name) => new MqlType(MqlTypeKind.Struct, name);
        public static MqlType MakeClass(string name) => new MqlType(MqlTypeKind.Class, name);
        public static MqlType MakeArray(MqlType element, int rank) => new MqlType(MqlTypeKind.Array, element: element, rank: rank);
        public static MqlType MakePointer(MqlType element) => new MqlType(MqlTypeKind.Pointer, element: element);

        public bool IsInteger => Kind is MqlTypeKind.Char or MqlTypeKind.UChar or MqlTypeKind.Short or MqlTypeKind.UShort
            or MqlTypeKind.Int or MqlTypeKind.UInt or MqlTypeKind.Long or MqlTypeKind.ULong
            or MqlTypeKind.Datetime or MqlTypeKind.Color or MqlTypeKind.Enum;
        public bool IsFloating => Kind is MqlTypeKind.Float or MqlTypeKind.Double;
        public bool IsNumeric => IsInteger || IsFloating || Kind == MqlTypeKind.Bool;
        public bool IsUnknown => Kind == MqlTypeKind.Unknown;

        /// <summary>The rank of the integer family for the usual arithmetic conversions (higher wins); -1 for a
        /// non-integer.</summary>
        public int IntegerRank => Kind switch
        {
            MqlTypeKind.Bool => 0,
            MqlTypeKind.Char => 1,
            MqlTypeKind.UChar => 1,
            MqlTypeKind.Short => 2,
            MqlTypeKind.UShort => 2,
            MqlTypeKind.Int => 3,
            MqlTypeKind.Enum => 3,
            MqlTypeKind.Color => 3,
            MqlTypeKind.UInt => 4,
            MqlTypeKind.Long => 5,
            MqlTypeKind.Datetime => 5,
            MqlTypeKind.ULong => 6,
            _ => -1,
        };

        public override string ToString() => Kind switch
        {
            MqlTypeKind.Array => $"{Element}[{new string(',', Math.Max(0, Rank - 1))}]",
            MqlTypeKind.Pointer => $"{Element}*",
            MqlTypeKind.Enum or MqlTypeKind.Struct or MqlTypeKind.Class => Name ?? Kind.ToString(),
            _ => Kind.ToString().ToLowerInvariant(),
        };
    }
}
