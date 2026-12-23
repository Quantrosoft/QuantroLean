/* MIT License
Copyright (c) 2026 Quantrosoft Pte. Ltd.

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

namespace QuantroLean.SierraShim
{
   /// <summary>What stopped a study: Kind is syntax, runtime, unsupported, refused or data.</summary>
   public sealed class SierraException : Exception
   {
      public string Kind { get; }
      public SierraException(string kind, string message) : base($"[SIERRA][{kind.ToUpperInvariant()}] {message}") { Kind = kind; }

      /// <summary>[ERROR-PLACE] Called on the way out of the statements an error passes; the first is where it happened. Never
      /// catches it.</summary>
      internal static bool At(Exception e, S statement)
      {
         if (statement != null && !e.Data.Contains("at")) e.Data["at"] = $" [{statement.In} @{statement.Offset}]";
         return false;
      }

      /// <summary>The error of a call of the study with its place: function and byte offset in its file.</summary>
      internal static SierraException Of(Exception e)
      {
         var (kind, message) = e is SierraException s ? (s.Kind, s.Message.Substring(s.Message.IndexOf("] ", StringComparison.Ordinal) + 2))
            : ("runtime", e is IndexOutOfRangeException or ArgumentOutOfRangeException ? "an index outside of its array" : e is NullReferenceException ? "a null pointer"
               : e.GetType().Name + ": " + e.Message);
         return new SierraException(kind, message + (e.Data["at"] as string ?? ""));
      }
   }

   /// <summary>A piece of the study's memory. Every scalar takes one slot, whatever its size in C++: V holds an integer or the
   /// bits of a double, or the offset of a pointer whose segment is in R. sizeof counts slots.</summary>
   public sealed class Seg
   {
      public long[] V;
      public object[] R;
      public int Length;
      public object Tag;                                             // the function a function pointer points to

      public Seg(int n) { V = new long[n]; Length = n; }

      public object Ref(int o) => R == null ? null : R[o];

      public void SetRef(int o, object value)
      {
         if (R == null)
         {
            if (value == null) return;
            R = new object[V.Length];
         }
         R[o] = value;
      }

      public double Double(int o) => BitConverter.Int64BitsToDouble(V[o]);
      public void Double(int o, double value) => V[o] = BitConverter.DoubleToInt64Bits(value);

      public void Zero(int o, int n)
      {
         Array.Clear(V, o, n);
         if (R != null) Array.Clear(R, o, n);
      }

      public void CopyFrom(Seg s, int from, int o, int n)
      {
         Array.Copy(s.V, from, V, o, n);
         if (s.R != null)
         {
            R ??= new object[V.Length];
            Array.Copy(s.R, from, R, o, n);
         }
         else if (R != null) Array.Clear(R, o, n);
      }

      /// <summary>The arrays of a chart grow with its bars: Length says how many there are, and an array takes the room for
      /// them when it is used. A study has 840 arrays and uses a few.</summary>
      public void Reserve()
      {
         Array.Resize(ref V, Length + Length / 2 + 16);
         if (R != null) Array.Resize(ref R, V.Length);
      }
   }

   public readonly struct Ptr
   {
      public readonly Seg S;
      public readonly int O;
      public Ptr(Seg s, int o) { S = s; O = o; }
      public Seg Safe => S ?? throw new SierraException("runtime", "access through a null pointer");
   }

   public enum K { Unknown, Void, Bool, Int, Float, Ptr, Ref, Rec, Array, Func, Lambda }

   public sealed class T
   {
      public K Kind;
      public int Bits;
      public bool Unsigned;
      public T To;                                                   // what a pointer, reference or array is made of
      public int Count;
      public Rec Rec;
      public string Name;

      public int Size => Kind switch { K.Rec => Rec.Size, K.Array => Count * To.Size, K.Void => 0, _ => 1 };
      public bool Whole => Kind == K.Rec || Kind == K.Array || Kind == K.Lambda;
      public override string ToString() => Name ?? Kind + (To == null ? "" : " of " + To);

      public static readonly T Void = new T { Kind = K.Void, Name = "void" };
      public static readonly T Bool = new T { Kind = K.Bool, Bits = 1, Unsigned = true, Name = "bool" };
      public static readonly T Double = new T { Kind = K.Float, Bits = 64, Name = "double" };
      public static readonly T Int = new T { Kind = K.Int, Bits = 32, Name = "int" };

      /// <summary>An integer as a variable of this type keeps it.</summary>
      public long Fit(long v)
      {
         if (Kind == K.Bool) return v != 0 ? 1 : 0;
         switch (Bits)
         {
            case 32: return Unsigned ? (uint)v : (int)v;
            case 8: return Unsigned ? (byte)v : (sbyte)v;
            case 16: return Unsigned ? (ushort)v : (short)v;
            default: return v;
         }
      }

      /// <summary>[FLOAT-TO-INT] a value outside the range gives the smallest integer, as the processor does it.</summary>
      public long FromDouble(double d)
      {
         if (Kind == K.Bool) return d != 0 ? 1 : 0;
         if (Bits == 64 && Unsigned && d >= 9.2233720368547758E18) return (long)(ulong)d;
         if (Bits < 32 || (Bits == 32 && !Unsigned)) return Fit(d > -2147483649.0 && d < 2147483648.0 ? (int)d : int.MinValue);
         return Fit(d >= -9.2233720368547758E18 && d < 9.2233720368547758E18 ? (long)d : long.MinValue);
      }

      public double ToDouble(long v) => Bits == 64 && Unsigned ? (ulong)v : v;
   }

   /// <summary>A class or struct: where its fields lie, and how it is copied.</summary>
   public sealed class Rec
   {
      public string Name, Full;
      public System.Text.Json.JsonElement Decl;
      public readonly List<(Rec Rec, int Offset)> Bases = new List<(Rec, int)>();
      public readonly List<(string Id, string Name, T Type, int Offset)> Fields = new List<(string, string, T, int)>();
      public readonly Dictionary<string, (T Type, int Offset)> ById = new Dictionary<string, (T, int)>();
      public readonly Dictionary<string, (T Type, int Offset)> ByName = new Dictionary<string, (T, int)>();
      public string CopyCtor, CopyAssign;                            // ids of the author's own, null = member by member
      public bool Plain;                                             // a copy of the slots is a copy of the object
      private readonly Unit _unit;
      private int _size = -1;

      public Rec(Unit unit) { _unit = unit; }

      public int Size
      {
         get
         {
            if (_size < 0) _size = _unit.Layout(this);
            return _size;
         }
      }

      public int At(string field)
      {
         _ = Size;
         if (ByName.TryGetValue(field, out var f)) return f.Offset;
         foreach (var b in Bases)
            if (b.Rec.Size >= 0 && b.Rec.ByName.TryGetValue(field, out f)) return b.Offset + f.Offset;
         throw new InvalidOperationException($"[SIERRA] {Name} has no field {field}");
      }

      public int BaseOffset(string name)
      {
         _ = Size;
         foreach (var b in Bases)
         {
            if (b.Rec.Name == name || b.Rec.Full == name) return b.Offset;
            var deeper = b.Rec.BaseOffset(name);
            if (deeper >= 0) return b.Offset + deeper;
         }
         return -1;
      }
   }
}
