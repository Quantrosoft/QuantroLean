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
   /// <summary>A function's activation: its slots, its object and what it returns.</summary>
   public sealed class F
   {
      public Seg S;
      public Ptr This;
      public double RD;
      public long RL;
      public Ptr RP;
      public Seg RS;                                                 // where a returned object goes
      public int RO;
      public F Parent;                                               // of a lambda: the function it was written in
      public V[] More;                                               // the arguments of a ... function beyond the named ones
      public T[] MoreTypes;
   }

   /// <summary>A value on its way into or out of a function of the shim.</summary>
   public struct V
   {
      public long L;
      public Seg S;
      public double D { get => BitConverter.Int64BitsToDouble(L); set => L = BitConverter.DoubleToInt64Bits(value); }
      public Ptr P => new Ptr(S, (int)L);
      public static implicit operator V(double d) { var v = default(V); v.D = d; return v; }
      public static implicit operator V(long l) => new V { L = l };
      public static implicit operator V(int l) => new V { L = l };
      public static implicit operator V(bool b) => new V { L = b ? 1 : 0 };
      public static implicit operator V(Ptr p) => new V { L = p.O, S = p.S };
   }

   /// <summary>An expression. Its type says which of the results it has: D for a floating number, L for an integer, P for a
   /// pointer and - when it names an object (an lvalue) - for the object's address, Into for a class or array value.</summary>
   public abstract class X
   {
      public T Type;
      public virtual double D(F f) => throw Wrong("a number");
      public virtual long L(F f) => throw Wrong("an integer");
      public virtual Ptr P(F f) => throw Wrong("an address");
      public virtual void Into(F f, Seg s, int o) => throw Wrong("an object");
      private Exception Wrong(string what) => new InvalidOperationException($"[SIERRA] {GetType().Name} of type {Type} is not {what}");

      public void Store(F f, Seg s, int o)
      {
         switch (Type.Kind)
         {
            case K.Float: s.V[o] = BitConverter.DoubleToInt64Bits(D(f)); break;
            case K.Int: case K.Bool: s.V[o] = L(f); break;
            case K.Ptr: case K.Ref: case K.Func: Keep(P(f), s, o); break;
            case K.Void: Run(f); break;
            default: Into(f, s, o); break;
         }
      }

      public static void Keep(Ptr p, Seg s, int o)
      {
         s.V[o] = p.O;
         s.SetRef(o, p.S);
      }

      /// <summary>For its effect only.</summary>
      public virtual void Run(F f)
      {
         switch (Type.Kind)
         {
            case K.Float: D(f); break;
            case K.Int: case K.Bool: L(f); break;
            case K.Ptr: case K.Ref: P(f); break;
            case K.Void: break;
            default: P(f); break;
         }
      }
   }

   // ---- values -------------------------------------------------------------------------------------------------------

   public sealed class Num : X
   {
      private readonly double _d;
      private readonly long _l;
      public Num(double d, T t) { _d = d; Type = t; }
      public Num(long l, T t) { _l = l; Type = t; }
      public override double D(F f) => _d;
      public override long L(F f) => _l;
   }

   public sealed class Fixed : X
   {
      private readonly Ptr _p;
      public Fixed(Ptr p, T t) { _p = p; Type = t; }
      public override Ptr P(F f) => _p;
      public override void Into(F f, Seg s, int o) => s.CopyFrom(_p.S, _p.O, o, Math.Min(Type.Size, _p.S.Length - _p.O));
      public override void Run(F f) { }
   }

   public sealed class Zero : X
   {
      public Zero(T t) { Type = t; }
      public override double D(F f) => 0;
      public override long L(F f) => 0;
      public override Ptr P(F f) => default;
      public override void Into(F f, Seg s, int o) => s.Zero(o, Type.Size);
   }

   // ---- addresses ----------------------------------------------------------------------------------------------------

   public sealed class Local : X
   {
      public readonly int Slot;
      public Local(int slot, T t) { Slot = slot; Type = t; }
      public override Ptr P(F f) => new Ptr(f.S, Slot);
      public override void Run(F f) { }
   }

   /// <summary>What a slot of the frame points to: a reference variable.</summary>
   public sealed class LocalRef : X
   {
      private readonly int _slot;
      public LocalRef(int slot, T t) { _slot = slot; Type = t; }
      public override Ptr P(F f) => new Ptr((Seg)f.S.Ref(_slot), (int)f.S.V[_slot]);
      public override void Run(F f) { }
   }

   /// <summary>A variable of the function around a lambda.</summary>
   public sealed class Outer : X
   {
      private readonly int _depth, _slot;
      private readonly bool _reference;
      public Outer(int depth, int slot, bool reference, T t) { _depth = depth; _slot = slot; _reference = reference; Type = t; }
      public override Ptr P(F f)
      {
         for (var i = 0; i < _depth; i++) f = f.Parent;
         return _reference ? new Ptr((Seg)f.S.Ref(_slot), (int)f.S.V[_slot]) : new Ptr(f.S, _slot);
      }
   }

   public sealed class This : X
   {
      private readonly int _depth;
      public This(int depth, T t) { _depth = depth; Type = t; }
      public override Ptr P(F f)
      {
         for (var i = 0; i < _depth; i++) f = f.Parent;
         return f.This;
      }
   }

   public sealed class Field : X
   {
      private readonly X _of;
      private readonly int _offset;
      public Field(X of, int offset, T t) { _of = of; _offset = offset; Type = t; }
      public override Ptr P(F f)
      {
         var p = _of.P(f);
         if (p.S == null) throw new SierraException("runtime", "member of a null pointer");
         return new Ptr(p.S, p.O + _offset);
      }
   }

   /// <summary>The object a pointer in memory points to: reference fields and references returned through them.</summary>
   public sealed class Follow : X
   {
      private readonly X _at;
      public Follow(X at, T t) { _at = at; Type = t; }
      public override Ptr P(F f)
      {
         var p = _at.P(f);
         return new Ptr((Seg)p.Safe.Ref(p.O), (int)p.S.V[p.O]);
      }
   }

   public sealed class Element : X
   {
      private readonly X _of, _index;
      private readonly int _size;
      public Element(X of, X index, int size, T t) { _of = of; _index = index; _size = size; Type = t; }
      public override Ptr P(F f)
      {
         var p = _of.P(f);
         return new Ptr(p.S, p.O + (int)_index.L(f) * _size);
      }
   }

   /// <summary>[CLAMPED-INDEX] an element of a chart array: an index before the first element means the first, one behind the
   /// last means the last. The array's object keeps its data in slot 0.</summary>
   public sealed class Item : X
   {
      private readonly X _array, _index;
      private readonly int _offset;
      public Item(X array, int offset, X index, T t) { _array = array; _offset = offset; _index = index; Type = t; }
      public override Ptr P(F f)
      {
         var a = _array.P(f);
         return At((Seg)a.Safe.Ref(a.O + _offset), (int)_index.L(f));
      }

      public static Ptr At(Seg data, int i)
      {
         if (data == null || data.Length == 0) return new Ptr(new Seg(1), 0);   // an array that does not exist: zero, writes are lost
         if (i >= data.Length) i = data.Length - 1;
         if (i >= data.V.Length) data.Reserve();
         return new Ptr(data, i < 0 ? 0 : i);
      }
   }

   /// <summary>A value that needs a place, in the frame.</summary>
   public sealed class Placed : X
   {
      private readonly X _value;
      private readonly int _slot;
      public Placed(X value, int slot) { _value = value; _slot = slot; Type = value.Type; }
      public override Ptr P(F f)
      {
         _value.Store(f, f.S, _slot);
         return new Ptr(f.S, _slot);
      }
      public override void Into(F f, Seg s, int o) => _value.Into(f, s, o);
   }

   // ---- reading and changing -------------------------------------------------------------------------------------------

   public sealed class Load : X
   {
      private readonly X _at;
      public Load(X at, T t) { _at = at; Type = t; }
      public override double D(F f)
      {
         var p = _at.P(f);
         if (p.S == null) throw new SierraException("runtime", "read through a null pointer");
         return BitConverter.Int64BitsToDouble(p.S.V[p.O]);
      }
      public override long L(F f)
      {
         var p = _at.P(f);
         if (p.S == null) throw new SierraException("runtime", "read through a null pointer");
         return p.S.V[p.O];
      }
      public override Ptr P(F f)
      {
         var p = _at.P(f);
         return new Ptr((Seg)p.Safe.Ref(p.O), (int)p.S.V[p.O]);
      }
      public override void Into(F f, Seg s, int o)
      {
         var p = _at.P(f);
         s.CopyFrom(p.Safe, p.O, o, Type.Size);
      }
   }

   public sealed class LoadLocal : X
   {
      private readonly int _slot;
      public LoadLocal(int slot, T t) { _slot = slot; Type = t; }
      public override double D(F f) => BitConverter.Int64BitsToDouble(f.S.V[_slot]);
      public override long L(F f) => f.S.V[_slot];
      public override Ptr P(F f) => new Ptr((Seg)f.S.Ref(_slot), (int)f.S.V[_slot]);
   }

   public sealed class Assign : X
   {
      private readonly X _to, _value;
      public Assign(X to, X value) { _to = to; _value = value; Type = to.Type; }
      public override Ptr P(F f)
      {
         Ptr p;
         switch (Type.Kind)
         {
            case K.Float:
               var d = _value.D(f);
               p = _to.P(f);
               p.Safe.V[p.O] = BitConverter.DoubleToInt64Bits(d);
               return p;
            case K.Int:
            case K.Bool:
               var l = _value.L(f);
               p = _to.P(f);
               p.Safe.V[p.O] = l;
               return p;
            case K.Ptr:
               var v = _value.P(f);
               p = _to.P(f);
               Keep(v, p.Safe, p.O);
               return p;
            default:
               p = _to.P(f);
               _value.Into(f, p.Safe, p.O);
               return p;
         }
      }
      public override void Run(F f) => P(f);
   }

   /// <summary>a op= b: computed in the common type of both, kept in a's.</summary>
   public sealed class Change : X
   {
      private readonly X _to, _value;
      private readonly char _op;
      private readonly T _common;
      private readonly int _size;
      public Change(X to, X value, char op, T common) { _to = to; _value = value; _op = op; _common = common; Type = to.Type; _size = Type.Kind == K.Ptr ? Type.To.Size : 0; }
      public override Ptr P(F f)
      {
         if (Type.Kind == K.Ptr)
         {
            var by = (int)_value.L(f) * _size;
            var a = _to.P(f);
            a.Safe.V[a.O] += _op == '+' ? by : -by;
            return a;
         }
         if (_common.Kind == K.Float)
         {
            var b = _value.D(f);
            var p = _to.P(f);
            var a = Type.Kind == K.Float ? p.Safe.Double(p.O) : Type.ToDouble(p.Safe.V[p.O]);
            var r = Calc.Num(_op, a, b);
            p.S.V[p.O] = Type.Kind == K.Float ? BitConverter.DoubleToInt64Bits(r) : Type.FromDouble(r);
            return p;
         }
         var n = _value.L(f);
         var q = _to.P(f);
         q.Safe.V[q.O] = Type.Fit(Calc.Int(_op, _common.Fit(q.S.V[q.O]), n, _common));
         return q;
      }
      public override void Run(F f) => P(f);
   }

   public sealed class Step : X
   {
      private readonly X _to;
      private readonly int _by;
      private readonly bool _after;
      public Step(X to, int by, bool after) { _to = to; _after = after; Type = to.Type; _by = Type.Kind == K.Ptr ? by * Type.To.Size : by; }
      private Ptr Do(F f, out long old)
      {
         var p = _to.P(f);
         old = p.Safe.V[p.O];
         p.S.V[p.O] = Type.Kind == K.Float ? BitConverter.DoubleToInt64Bits(BitConverter.Int64BitsToDouble(old) + _by)
            : Type.Kind == K.Ptr ? old + _by : Type.Fit(old + _by);
         return p;
      }
      public override Ptr P(F f)
      {
         var p = Do(f, out var old);
         return _after ? new Ptr((Seg)p.S.Ref(p.O), (int)old) : p;    // p++ is a value, ++p the variable
      }
      public override double D(F f) { Do(f, out var old); return BitConverter.Int64BitsToDouble(old); }
      public override long L(F f) { Do(f, out var old); return old; }
      public override void Run(F f) => Do(f, out _);
   }

   // ---- arithmetic ----------------------------------------------------------------------------------------------------

   internal static class Calc
   {
      public static double Num(char op, double a, double b)
      {
         switch (op)
         {
            case '+': return a + b;
            case '-': return a - b;
            case '*': return a * b;
            case '/': return a / b;
         }
         throw new InvalidOperationException("[SIERRA] operator " + op);
      }

      public static long Int(char op, long a, long b, T t)
      {
         long r;
         switch (op)
         {
            case '+': r = a + b; break;
            case '-': r = a - b; break;
            case '*': r = a * b; break;
            case '/':
            case '%':
               if (b == 0) throw new SierraException("runtime", "integer division by zero");
               if (t.Bits == 64 && t.Unsigned) r = (long)(op == '/' ? (ulong)a / (ulong)b : (ulong)a % (ulong)b);
               else if (b == -1) r = op == '/' ? -a : 0;
               else r = op == '/' ? a / b : a % b;
               break;
            case '&': r = a & b; break;
            case '|': r = a | b; break;
            case '^': r = a ^ b; break;
            case '<': r = a << (int)b; break;                        // <<
            case '>': r = t.Bits == 64 && t.Unsigned ? (long)((ulong)a >> (int)b) : a >> (int)b; break;
            default: throw new InvalidOperationException("[SIERRA] operator " + op);
         }
         return t.Fit(r);
      }
   }

   public sealed class Math2 : X
   {
      private readonly X _a, _b;
      private readonly char _op;
      public Math2(X a, X b, char op, T t) { _a = a; _b = b; _op = op; Type = t; }
      public override double D(F f)
      {
         var a = _a.D(f);
         var b = _b.D(f);
         switch (_op)
         {
            case '+': return a + b;
            case '-': return a - b;
            case '*': return a * b;
            default: return a / b;
         }
      }
      public override long L(F f)
      {
         var a = _a.L(f);
         var b = _b.L(f);
         if (Type.Bits == 32 && !Type.Unsigned)
            switch (_op)
            {
               case '+': return (int)(a + b);
               case '-': return (int)(a - b);
               case '*': return (int)(a * b);
            }
         return Calc.Int(_op, a, b, Type);
      }
   }

   public sealed class PtrMove : X
   {
      private readonly X _p, _by;
      private readonly int _size;
      public PtrMove(X p, X by, int size) { _p = p; _by = by; _size = size; Type = p.Type; }
      public override Ptr P(F f)
      {
         var p = _p.P(f);
         return new Ptr(p.S, p.O + (int)_by.L(f) * _size);
      }
   }

   public sealed class PtrGap : X
   {
      private readonly X _a, _b;
      private readonly int _size;
      public PtrGap(X a, X b, int size, T t) { _a = a; _b = b; _size = size; Type = t; }
      public override long L(F f)
      {
         var a = _a.P(f);
         var b = _b.P(f);
         return (a.O - b.O) / _size;
      }
   }

   public enum Cmp { Lt, Gt, Le, Ge, Eq, Ne }

   public sealed class Compare : X
   {
      private readonly X _a, _b;
      private readonly Cmp _op;
      private readonly T _of;
      public Compare(X a, X b, Cmp op) { _a = a; _b = b; _op = op; _of = a.Type; Type = T.Bool; }
      public override long L(F f) => Is(f) ? 1 : 0;

      private bool Is(F f)
      {
         if (_of.Kind == K.Float)
         {
            var a = _a.D(f);
            var b = _b.D(f);
            switch (_op)
            {
               case Cmp.Lt: return a < b;
               case Cmp.Gt: return a > b;
               case Cmp.Le: return a <= b;
               case Cmp.Ge: return a >= b;
               case Cmp.Eq: return a == b;
               default: return a != b;
            }
         }
         int c;
         if (_of.Kind == K.Ptr || _of.Kind == K.Ref || _of.Kind == K.Func)
         {
            var a = _a.P(f);
            var b = _b.P(f);
            if (_op == Cmp.Eq) return a.S == b.S && (a.S == null || a.O == b.O);
            if (_op == Cmp.Ne) return a.S != b.S || (a.S != null && a.O != b.O);
            c = a.O.CompareTo(b.O);
         }
         else
         {
            var a = _a.L(f);
            var b = _b.L(f);
            c = _of.Bits == 64 && _of.Unsigned ? ((ulong)a).CompareTo((ulong)b) : a.CompareTo(b);
         }
         switch (_op)
         {
            case Cmp.Lt: return c < 0;
            case Cmp.Gt: return c > 0;
            case Cmp.Le: return c <= 0;
            case Cmp.Ge: return c >= 0;
            case Cmp.Eq: return c == 0;
            default: return c != 0;
         }
      }
   }

   public sealed class Logic : X
   {
      private readonly X _a, _b;
      private readonly bool _and;
      public Logic(X a, X b, bool and) { _a = a; _b = b; _and = and; Type = T.Bool; }
      public override long L(F f) => _and ? (_a.L(f) != 0 && _b.L(f) != 0 ? 1 : 0) : (_a.L(f) != 0 || _b.L(f) != 0 ? 1 : 0);
   }

   public sealed class Unary : X
   {
      private readonly X _a;
      private readonly char _op;
      public Unary(X a, char op, T t) { _a = a; _op = op; Type = t; }
      public override double D(F f) => _op == '-' ? -_a.D(f) : _a.D(f);
      public override long L(F f)
      {
         var a = _a.L(f);
         switch (_op)
         {
            case '-': return Type.Fit(-a);
            case '~': return Type.Fit(~a);
            case '!': return a == 0 ? 1 : 0;
            default: return a;
         }
      }
   }

   public enum To { Same, Int, FromInt, FromDouble, BoolOfInt, BoolOfDouble, BoolOfPtr, Base, PtrToInt }

   public sealed class Cast : X
   {
      private readonly X _a;
      private readonly To _to;
      private readonly T _from;
      private readonly int _offset;
      public Cast(X a, To to, T t, int offset = 0) { _a = a; _to = to; _from = a.Type; _offset = offset; Type = t; }
      public override double D(F f) => _to == To.FromInt ? _from.ToDouble(_a.L(f)) : _a.D(f);
      public override long L(F f)
      {
         switch (_to)
         {
            case To.Int: return Type.Fit(_a.L(f));
            case To.FromDouble: return Type.FromDouble(_a.D(f));
            case To.BoolOfInt: return _a.L(f) != 0 ? 1 : 0;
            case To.BoolOfDouble: return _a.D(f) != 0 ? 1 : 0;
            case To.BoolOfPtr: return _a.P(f).S != null ? 1 : 0;
            case To.PtrToInt: var p = _a.P(f); return p.S == null ? 0 : p.O + 1;
            default: return _a.L(f);
         }
      }
      public override Ptr P(F f)
      {
         var p = _a.P(f);
         return _to == To.Base && p.S != null ? new Ptr(p.S, p.O + _offset) : p;
      }
      public override void Into(F f, Seg s, int o) => _a.Into(f, s, o);
   }

   /// <summary>The value of the first expression when the type is all that changes, or a value whose result nobody wants.</summary>
   public sealed class Drop : X
   {
      private readonly X _a;
      public Drop(X a) { _a = a; Type = T.Void; }
      public override void Run(F f) => _a.Run(f);
   }

   public sealed class Choice : X
   {
      private readonly X _if, _a, _b;
      public Choice(X i, X a, X b, T t) { _if = i; _a = a; _b = b; Type = t; }
      private X Pick(F f) => _if.L(f) != 0 ? _a : _b;
      public override double D(F f) => Pick(f).D(f);
      public override long L(F f) => Pick(f).L(f);
      public override Ptr P(F f) => Pick(f).P(f);
      public override void Into(F f, Seg s, int o) => Pick(f).Into(f, s, o);
      public override void Run(F f) => Pick(f).Run(f);
   }

   public sealed class Comma : X
   {
      private readonly X _a, _b;
      public Comma(X a, X b) { _a = a; _b = b; Type = b.Type; }
      public override double D(F f) { _a.Run(f); return _b.D(f); }
      public override long L(F f) { _a.Run(f); return _b.L(f); }
      public override Ptr P(F f) { _a.Run(f); return _b.P(f); }
      public override void Into(F f, Seg s, int o) { _a.Run(f); _b.Into(f, s, o); }
      public override void Run(F f) { _a.Run(f); _b.Run(f); }
   }

   // ---- objects -------------------------------------------------------------------------------------------------------

   /// <summary>{ a, b, c } for an array or a class without constructors.</summary>
   public sealed class Filled : X
   {
      private readonly (X Value, int Offset, bool Reference)[] _parts;
      public Filled((X, int, bool)[] parts, T t) { _parts = parts; Type = t; }
      public override void Into(F f, Seg s, int o)
      {
         s.Zero(o, Type.Size);
         foreach (var (value, offset, reference) in _parts)
            if (reference) Keep(value.P(f), s, o + offset);
            else value.Store(f, s, o + offset);
      }
      public override double D(F f) => _parts.Length == 0 ? 0 : _parts[0].Value.D(f);
      public override long L(F f) => _parts.Length == 0 ? 0 : _parts[0].Value.L(f);
      public override Ptr P(F f) => _parts.Length == 0 ? default : _parts[0].Value.P(f);
   }

   /// <summary>A constructor's work on Count objects in a row; Fn null = nothing but zeros.</summary>
   public sealed class Build : X
   {
      private readonly Fn _fn;
      private readonly X[] _args;
      private readonly int _count, _size;
      public Build(Fn fn, X[] args, int count, int size, T t) { _fn = fn; _args = args; _count = count; _size = size; Type = t; }
      public override void Into(F f, Seg s, int o)
      {
         s.Zero(o, _count * _size);
         if (_fn == null) return;
         for (var i = 0; i < _count; i++)
         {
            var g = _fn.Rent();
            _fn.Take(f, g, _args);
            g.This = new Ptr(s, o + i * _size);
            _fn.Run(g);
            _fn.Return(g);
         }
      }
   }

   /// <summary>The copy of an object, by its slots or by the author's copy constructors.</summary>
   public sealed class Copy : X
   {
      private readonly X _from;
      private readonly Machine _m;
      private readonly bool _assign;
      private readonly X _to;
      public Copy(Machine m, X from, T t) { _m = m; _from = from; Type = t; }
      public Copy(Machine m, X to, X from) { _m = m; _from = from; _to = to; _assign = true; Type = to.Type.Kind == K.Ptr ? to.Type.To : to.Type; }
      public override void Into(F f, Seg s, int o)
      {
         if (_assign) { var p = P(f); _m.Copy(Type, p.S, p.O, s, o, false); return; }
         var from = _from.P(f);
         _m.Copy(Type, from.Safe, from.O, s, o, false);
      }
      public override Ptr P(F f)
      {
         if (!_assign) return base.P(f);
         var from = _from.P(f);
         var to = _to.P(f);
         _m.Copy(Type, from.Safe, from.O, to.Safe, to.O, true);
         return to;
      }
      public override void Run(F f) => P(f);
   }

   public sealed class New : X
   {
      private readonly X _count, _init;
      private readonly T _of;
      public New(X count, X init, T of, T t) { _count = count; _init = init; _of = of; Type = t; }
      public override Ptr P(F f)
      {
         var n = _count == null ? 1 : _count.L(f);
         if (n < 0 || n * Math.Max(1, _of.Size) > 100_000_000) throw new SierraException("runtime", $"new of {n} elements");
         var size = Math.Max(1, _of.Size);
         var s = new Seg(Math.Max(1, (int)n * size));
         if (_init != null)
            for (var i = 0; i < n; i++)
            {
               _init.Store(f, s, i * size);
               if (_init.Type.Kind == K.Array) break;                // the initializer covers them all
            }
         return new Ptr(s, 0);
      }
   }

   /// <summary>A lambda: the frame it lives in.</summary>
   public sealed class Closure : X
   {
      public Closure(T t) { Type = t; }
      public override void Into(F f, Seg s, int o) => s.SetRef(o, f);
   }

   // ---- calls ---------------------------------------------------------------------------------------------------------

   public sealed class Call : X
   {
      private readonly Fn _fn;
      private readonly X _self;
      private readonly X[] _args;
      private readonly bool _address, _lambda;
      private readonly int _slot;                                    // for an object nobody takes
      public Call(Fn fn, X self, X[] args, T t, bool address, bool lambda, int slot)
      { _fn = fn; _self = self; _args = args; Type = t; _address = address; _lambda = lambda; _slot = slot; }

      private F Enter(F f)
      {
         var g = _fn.Rent();
         _fn.Take(f, g, _args);
         if (_self != null)
         {
            var p = _self.P(f);
            if (_lambda) g.Parent = (F)p.Safe.Ref(p.O);
            else g.This = p;
         }
         return g;
      }

      public override double D(F f)
      {
         var g = Enter(f);
         _fn.Run(g);
         var r = g.RD;
         _fn.Return(g);
         return r;
      }

      public override long L(F f)
      {
         var g = Enter(f);
         _fn.Run(g);
         var r = g.RL;
         _fn.Return(g);
         return r;
      }

      public override Ptr P(F f)
      {
         if (!_address && Type.Whole) { Into(f, f.S, _slot); return new Ptr(f.S, _slot); }
         var g = Enter(f);
         _fn.Run(g);
         var r = g.RP;
         _fn.Return(g);
         return r;
      }

      public override void Into(F f, Seg s, int o)
      {
         var g = Enter(f);
         g.RS = s;
         g.RO = o;
         _fn.Run(g);
         _fn.Return(g);
      }

      public override void Run(F f)
      {
         if (!_address && Type.Whole) { Into(f, f.S, _slot); return; }
         var g = Enter(f);
         _fn.Run(g);
         _fn.Return(g);
      }
   }

   /// <summary>A call through a function pointer.</summary>
   public sealed class CallBy : X
   {
      private readonly X _which;
      private readonly X[] _args;
      private readonly bool _address;
      public CallBy(X which, X[] args, T t, bool address) { _which = which; _args = args; Type = t; _address = address; }
      private F Do(F f, Seg s, int o, out Fn fn)
      {
         var p = _which.P(f);
         fn = p.Safe.Tag as Fn ?? throw new SierraException("runtime", "call through a pointer that is no function");
         var g = fn.Rent();
         fn.Take(f, g, _args);
         (g.RS, g.RO) = (s, o);
         fn.Run(g);
         return g;
      }
      public override double D(F f) { var g = Do(f, null, 0, out var fn); var r = g.RD; fn.Return(g); return r; }
      public override long L(F f) { var g = Do(f, null, 0, out var fn); var r = g.RL; fn.Return(g); return r; }
      public override Ptr P(F f) { var g = Do(f, null, 0, out var fn); var r = g.RP; fn.Return(g); return r; }
      public override void Into(F f, Seg s, int o) { var g = Do(f, s, o, out var fn); fn.Return(g); }
      public override void Run(F f) { var g = Do(f, null, 0, out var fn); fn.Return(g); }
   }

   public delegate V Native(Machine m, NativeCall call, V[] a);

   /// <summary>A function of the shim: declared in the header, without a body.</summary>
   public sealed class NativeCall : X
   {
      public readonly string Name;
      public readonly T[] Types;                                     // of the arguments, for the ... functions
      private readonly Native _fn;
      private readonly X[] _args;
      private readonly Machine _m;
      private readonly bool[] _byAddress;

      public NativeCall(Machine m, string name, Native fn, X[] args, bool[] byAddress, T t)
      {
         (_m, Name, _fn, _args, _byAddress, Type) = (m, name, fn, args, byAddress, t);
         Types = new T[args.Length];
         for (var i = 0; i < args.Length; i++) Types[i] = args[i].Type;
      }

      private V Do(F f)
      {
         if (_fn == null) throw new SierraException("unsupported", "function " + Name);
         var a = new V[_args.Length];
         for (var i = 0; i < a.Length; i++)
         {
            var x = _args[i];
            if (_byAddress[i]) a[i] = x.P(f);
            else
               switch (x.Type.Kind)
               {
                  case K.Float: a[i].D = x.D(f); break;
                  case K.Int: case K.Bool: a[i].L = x.L(f); break;
                  case K.Ptr: a[i] = x.P(f); break;
                  default:
                     var s = new Seg(Math.Max(1, x.Type.Size));
                     x.Into(f, s, 0);
                     a[i] = new Ptr(s, 0);
                     break;
               }
         }
         _m.Frame = f;
         return _fn(_m, this, a);
      }

      public override double D(F f) => Do(f).D;
      public override long L(F f) => Do(f).L;
      public override Ptr P(F f) => Do(f).P;
      public override void Into(F f, Seg s, int o) => throw new SierraException("unsupported", "the object from " + Name);
      public override void Run(F f) => Do(f);
   }

   // ---- statements ----------------------------------------------------------------------------------------------------

   public enum Go { On, Break, Continue, Return }

   public abstract class S
   {
      public string In;                                              // [ERROR-PLACE] the function and the byte offset in its file
      public int Offset;
      public abstract Go Do(F f);
   }

   public sealed class Effect : S
   {
      private readonly X _x;
      public Effect(X x) { _x = x; }
      public override Go Do(F f) { _x.Run(f); return Go.On; }
   }

   public sealed class Many : S
   {
      private readonly S[] _s;
      public Many(S[] s) { _s = s; }
      public override Go Do(F f)
      {
         S at = null;
         try
         {
            foreach (var s in _s)
            {
               at = s;
               var go = s.Do(f);
               if (go != Go.On) return go;
            }
         }
         catch (Exception e) when (SierraException.At(e, at)) { }
         return Go.On;
      }
   }

   /// <summary>A variable comes to life: zero first, so that a run never depends on what lay there before.</summary>
   public sealed class Declare : S
   {
      private readonly int _slot, _size;
      private readonly X _init;
      private readonly bool _reference;
      public Declare(int slot, int size, X init, bool reference) { _slot = slot; _size = size; _init = init; _reference = reference; }
      public override Go Do(F f)
      {
         if (_reference) X.Keep(_init.P(f), f.S, _slot);
         else if (_init != null) _init.Store(f, f.S, _slot);
         else f.S.Zero(_slot, _size);
         return Go.On;
      }
   }

   public sealed class DeclareStatic : S
   {
      private readonly Seg _seg;
      private readonly X _init;
      private readonly bool _reference;
      private bool _done;
      public DeclareStatic(Seg seg, X init, bool reference) { _seg = seg; _init = init; _reference = reference; }
      public override Go Do(F f)
      {
         if (_done) return Go.On;
         _done = true;
         if (_reference) X.Keep(_init.P(f), _seg, 0);
         else _init?.Store(f, _seg, 0);
         return Go.On;
      }
   }

   public sealed class If : S
   {
      private readonly X _if;
      private readonly S _then, _else;
      public If(X i, S then, S other) { _if = i; _then = then; _else = other; }
      public override Go Do(F f) => _if.L(f) != 0 ? _then.Do(f) : _else?.Do(f) ?? Go.On;
   }

   public sealed class Loop : S
   {
      private readonly S _init, _body, _each;
      private readonly X _while, _step;
      private readonly bool _bodyFirst;
      public Loop(S init, X test, X step, S each, S body, bool bodyFirst) { _init = init; _while = test; _step = step; _each = each; _body = body; _bodyFirst = bodyFirst; }
      public override Go Do(F f)
      {
         _init?.Do(f);
         var first = _bodyFirst;
         while (first || _while == null || _while.L(f) != 0)
         {
            first = false;
            _each?.Do(f);
            var go = _body.Do(f);
            if (go == Go.Break) break;
            if (go == Go.Return) return go;
            _step?.Run(f);
         }
         return Go.On;
      }
   }

   public sealed class Switch : S
   {
      private readonly X _on;
      private readonly Dictionary<long, int> _cases;
      private readonly int _default;
      private readonly S[] _s;
      public Switch(X on, Dictionary<long, int> cases, int other, S[] s) { _on = on; _cases = cases; _default = other; _s = s; }
      public override Go Do(F f)
      {
         if (!_cases.TryGetValue(_on.L(f), out var i)) i = _default;
         if (i < 0) return Go.On;
         for (; i < _s.Length; i++)
         {
            var go = _s[i].Do(f);
            if (go == Go.Break) return Go.On;
            if (go != Go.On) return go;
         }
         return Go.On;
      }
   }

   public sealed class Jump : S
   {
      private readonly Go _go;
      public Jump(Go go) { _go = go; }
      public override Go Do(F f) => _go;
   }

   public sealed class Give : S
   {
      private readonly X _x;
      private readonly bool _address;
      public Give(X x, bool address) { _x = x; _address = address; }
      public override Go Do(F f)
      {
         if (_x == null) return Go.Return;
         if (_address) f.RP = _x.P(f);
         else
            switch (_x.Type.Kind)
            {
               case K.Float: f.RD = _x.D(f); break;
               case K.Int: case K.Bool: f.RL = _x.L(f); break;
               case K.Ptr: f.RP = _x.P(f); break;
               case K.Void: _x.Run(f); break;
               default:
                  if (f.RS != null) _x.Into(f, f.RS, f.RO);
                  else _x.Into(f, new Seg(Math.Max(1, _x.Type.Size)), 0);
                  break;
            }
         return Go.Return;
      }
   }
}
