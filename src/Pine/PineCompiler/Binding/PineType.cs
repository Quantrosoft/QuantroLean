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
using System.Linq;

namespace QuantroLean.Pine.Binding
{
    /// <summary>
    /// Pine's type qualifiers, weakest first: a value known at compile time, from the script's inputs, on the first
    /// bar, or on every bar. A parameter of a qualifier accepts every weaker one.
    /// </summary>
    public enum Qualifier { Const = 0, Input = 1, Simple = 2, Series = 3 }

    public enum TypeKind
    {
        Int, Float, Bool, String, Color, Void,
        /// <summary>The type of the literal `na` before it meets a typed context; assignable to every type.</summary>
        Na,
        /// <summary>A value the catalog cannot describe (an imported library member, a parameter typed `any`); accepted
        /// everywhere and propagated without checks.</summary>
        Any,
        Array, Matrix, Map, Tuple,
        /// <summary>A union of alternatives, in parameter types only (`int|float`); as a result type it means numeric
        /// promotion (int when every numeric argument is int, else float).</summary>
        Union,
        /// <summary>A built-in type with a name: drawings (`line`, `label`, `box`, ...), `chart.point`, and the
        /// argument types of built-in constants (`plot_style`, `strategy_direction`, ...).</summary>
        Named,
        /// <summary>A user-defined type (`type Point`).</summary>
        Udt,
        /// <summary>A user-defined enum (`enum Signal`).</summary>
        Enum,
        /// <summary>A type parameter of a generic catalog signature (`T` in `array.get&lt;T&gt;`).</summary>
        TypeParameter,
    }

    /// <summary>A Pine type. Instances are immutable; equality is structural (UDTs and enums by declaration).</summary>
    public sealed class PineType : IEquatable<PineType>
    {
        public TypeKind Kind { get; }
        /// <summary>The name of a Named, Udt, Enum or TypeParameter type.</summary>
        public string Name { get; }
        /// <summary>Element types: Array/Matrix one, Map two (key, value), Union its alternatives.</summary>
        public IReadOnlyList<PineType> Arguments { get; }
        /// <summary>Tuple elements with their qualifiers.</summary>
        public IReadOnlyList<QualifiedType> Elements { get; }
        public UserType? Udt { get; }
        public EnumType? Enum { get; }

        /// <summary>An array, a matrix or a map.</summary>
        public bool IsCollection => Kind is TypeKind.Array or TypeKind.Matrix or TypeKind.Map;

        private PineType(TypeKind kind, string name, IReadOnlyList<PineType>? arguments = null,
            IReadOnlyList<QualifiedType>? elements = null, UserType? udt = null, EnumType? enumType = null)
        {
            Kind = kind;
            Name = name;
            Arguments = arguments ?? Array.Empty<PineType>();
            Elements = elements ?? Array.Empty<QualifiedType>();
            Udt = udt;
            Enum = enumType;
        }

        public static readonly PineType Int = new PineType(TypeKind.Int, "int");
        public static readonly PineType Float = new PineType(TypeKind.Float, "float");
        public static readonly PineType Bool = new PineType(TypeKind.Bool, "bool");
        public static readonly PineType String = new PineType(TypeKind.String, "string");
        public static readonly PineType Color = new PineType(TypeKind.Color, "color");
        public static readonly PineType Void = new PineType(TypeKind.Void, "void");
        public static readonly PineType Na = new PineType(TypeKind.Na, "na");
        public static readonly PineType Any = new PineType(TypeKind.Any, "any");

        public static PineType ArrayOf(PineType element) => new PineType(TypeKind.Array, "array", new[] { element });
        public static PineType MatrixOf(PineType element) => new PineType(TypeKind.Matrix, "matrix", new[] { element });
        public static PineType MapOf(PineType key, PineType value) => new PineType(TypeKind.Map, "map", new[] { key, value });
        public static PineType TupleOf(IReadOnlyList<QualifiedType> elements) => new PineType(TypeKind.Tuple, "tuple", elements: elements);
        public static PineType Named(string name) => new PineType(TypeKind.Named, name);
        public static PineType TypeParameter(string name) => new PineType(TypeKind.TypeParameter, name);
        public static PineType Of(UserType udt) => new PineType(TypeKind.Udt, udt.Name, udt: udt);
        public static PineType Of(EnumType enumType) => new PineType(TypeKind.Enum, enumType.Name, enumType: enumType);

        /// <summary>A union of the given alternatives; one alternative is that type, `any` absorbs the rest.</summary>
        public static PineType UnionOf(IReadOnlyList<PineType> alternatives)
        {
            var distinct = new List<PineType>();
            foreach (var a in alternatives)
            {
                if (a.Kind == TypeKind.Any)
                    return Any;
                if (!distinct.Contains(a))
                    distinct.Add(a);
            }
            return distinct.Count == 1 ? distinct[0] : new PineType(TypeKind.Union, "union", distinct);
        }

        /// <summary>The primitive or built-in type of a type name as written in a script or the catalog.</summary>
        public static PineType? Primitive(string name) => name switch
        {
            "int" => Int,
            "float" => Float,
            "bool" => Bool,
            "string" => String,
            "color" => Color,
            "void" => Void,
            "na" => Na,
            "any" => Any,
            _ => null,
        };

        public bool IsNumeric => Kind == TypeKind.Int || Kind == TypeKind.Float;

        /// <summary>True when the type or one of its arguments is a type parameter.</summary>
        public bool IsGeneric => Kind == TypeKind.TypeParameter || Arguments.Any(a => a.IsGeneric) || Elements.Any(e => e.Type.IsGeneric);

        public bool Equals(PineType? other)
        {
            if (other is null)
                return false;
            if (ReferenceEquals(this, other))
                return true;
            if (Kind != other.Kind)
                return false;
            switch (Kind)
            {
                case TypeKind.Named:
                case TypeKind.TypeParameter:
                    return Name == other.Name;
                case TypeKind.Udt:
                    return ReferenceEquals(Udt, other.Udt);
                case TypeKind.Enum:
                    return ReferenceEquals(Enum, other.Enum);
                case TypeKind.Array:
                case TypeKind.Matrix:
                case TypeKind.Map:
                case TypeKind.Union:
                    return Arguments.Count == other.Arguments.Count && Arguments.Zip(other.Arguments).All(p => p.First.Equals(p.Second));
                case TypeKind.Tuple:
                    return Elements.Count == other.Elements.Count && Elements.Zip(other.Elements).All(p => p.First.Type.Equals(p.Second.Type));
                default:
                    return true;
            }
        }

        public override bool Equals(object? obj) => Equals(obj as PineType);

        public override int GetHashCode() => HashCode.Combine(Kind, Name, Arguments.Count, Elements.Count);

        public override string ToString() => Kind switch
        {
            TypeKind.Array => $"array<{Arguments[0]}>",
            TypeKind.Matrix => $"matrix<{Arguments[0]}>",
            TypeKind.Map => $"map<{Arguments[0]}, {Arguments[1]}>",
            TypeKind.Union => string.Join("|", Arguments),
            TypeKind.Tuple => "[" + string.Join(", ", Elements) + "]",
            _ => Name,
        };
    }

    /// <summary>A type with its qualifier; a null qualifier in a catalog result means "the strongest qualifier of the
    /// arguments" (a function such as `math.max` returns const for const arguments and series for series ones).</summary>
    public readonly record struct QualifiedType(Qualifier? Qualifier, PineType Type)
    {
        public override string ToString() => Qualifier is null || Type.Kind == TypeKind.Tuple
            ? Type.ToString()
            : Qualifier.Value.ToString().ToLowerInvariant() + " " + Type;
    }

    /// <summary>A field of a user-defined type.</summary>
    public sealed class UserField
    {
        public required string Name { get; init; }
        public required PineType Type { get; init; }
        public bool HasDefault { get; init; }
        public bool IsVarip { get; init; }
    }

    /// <summary>A user-defined type (`type Point` with its fields).</summary>
    public sealed class UserType
    {
        public required string Name { get; init; }
        public List<UserField> Fields { get; } = new List<UserField>();
        public UserField? Field(string name) => Fields.FirstOrDefault(f => f.Name == name);
    }

    /// <summary>A user-defined enum (`enum Signal` with its members and their titles).</summary>
    public sealed class EnumType
    {
        public required string Name { get; init; }
        public List<string> Members { get; } = new List<string>();
    }
}
