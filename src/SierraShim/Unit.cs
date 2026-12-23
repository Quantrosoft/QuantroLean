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
using System.IO;
using System.Linq;
using System.Text;
using System.Text.Json;

namespace QuantroLean.SierraShim
{
   /// <summary>One study file as clang's syntax tree (clang++ -fsyntax-only -Xclang -ast-dump=json): its declarations by the
   /// tree's ids, and its types. The bodies stay JSON until <see cref="Compiler"/> needs them.</summary>
   public sealed class Unit
   {
      public readonly Dictionary<string, JsonElement> Functions = new Dictionary<string, JsonElement>();
      public readonly Dictionary<string, JsonElement> Variables = new Dictionary<string, JsonElement>();
      public readonly Dictionary<string, long> Constants = new Dictionary<string, long>();
      public readonly Dictionary<string, Rec> Owner = new Dictionary<string, Rec>();                 // record of a method or field
      public readonly Dictionary<string, JsonElement> FieldDecls = new Dictionary<string, JsonElement>();
      public readonly List<string> Studies = new List<string>();                                     // ids of the exported functions
      private readonly Dictionary<string, JsonElement> _bodies = new Dictionary<string, JsonElement>();   // by mangled name
      private readonly Dictionary<string, List<Rec>> _records = new Dictionary<string, List<Rec>>();
      private readonly Dictionary<string, string> _aliases = new Dictionary<string, string>();
      private readonly HashSet<string> _enums = new HashSet<string>();
      private readonly Dictionary<string, T> _types = new Dictionary<string, T>();
      private readonly JsonDocument _doc;

      public Unit(string path)
      {
         using (var stream = File.OpenRead(path)) _doc = JsonDocument.Parse(stream, new JsonDocumentOptions { MaxDepth = 4096 });
         Walk(_doc.RootElement, "", null);
      }

      public static string Str(JsonElement e, string name) => e.TryGetProperty(name, out var v) && v.ValueKind == JsonValueKind.String ? v.GetString() : null;
      public static bool Flag(JsonElement e, string name) => e.TryGetProperty(name, out var v) && v.ValueKind == JsonValueKind.True;
      public static string Kind(JsonElement e) => Str(e, "kind") ?? "";

      public static JsonElement[] Inner(JsonElement e) =>
         e.TryGetProperty("inner", out var v) && v.ValueKind == JsonValueKind.Array ? v.EnumerateArray().ToArray() : Array.Empty<JsonElement>();

      private void Walk(JsonElement e, string space, Rec inside)
      {
         var kind = Kind(e);
         var id = Str(e, "id");
         var name = Str(e, "name");
         switch (kind)
         {
            case "ClassTemplateDecl":
               // the first record is the pattern, the specializations follow
               foreach (var i in Inner(e))
                  if (Kind(i) == "ClassTemplateSpecializationDecl") Walk(i, space, inside);
               return;
            case "ClassTemplatePartialSpecializationDecl": return;
            case "FunctionTemplateDecl":
            {
               var first = true;
               foreach (var i in Inner(e))
               {
                  if (!Kind(i).StartsWith("CXX", StringComparison.Ordinal) && Kind(i) != "FunctionDecl") continue;
                  if (!first) Walk(i, space, inside);
                  first = false;                                     // the pattern itself
               }
               return;
            }
            case "NamespaceDecl": space += name + "::"; break;
            case "CXXRecordDecl":
            case "ClassTemplateSpecializationDecl":
               if (!Flag(e, "completeDefinition")) return;
               var record = new Rec(this) { Decl = e, Name = name ?? "" };
               if (kind[1] == 'l') record.Name += "<" + string.Join(", ", Inner(e).Where(i => Kind(i) == "TemplateArgument").Select(Argument)) + ">";
               record.Full = space + record.Name;
               if (name != null)
               {
                  var key = Plain(record.Name);
                  if (!_records.TryGetValue(key, out var list)) _records[key] = list = new List<Rec>();
                  list.Add(record);
               }
               inside = record;
               space += name + "::";
               break;
            case "FieldDecl":
               if (inside != null) Owner[id] = inside;
               FieldDecls[id] = e;
               break;
            case "EnumDecl":
               if (name != null) _enums.Add(name);
               long next = 0;
               foreach (var c in Inner(e))
               {
                  if (Kind(c) != "EnumConstantDecl") continue;
                  foreach (var v in Inner(c))
                     if (Value(v) is long value) next = value;
                  Constants[Str(c, "id")] = next++;
               }
               return;
            case "TypedefDecl":
            case "TypeAliasDecl":
               if (name != null && !_aliases.ContainsKey(name)) _aliases[name] = TypeText(e);
               return;
            case "VarDecl":
               Variables[id] = e;
               break;
            case "FunctionDecl":
            case "CXXMethodDecl":
            case "CXXConstructorDecl":
            case "CXXConversionDecl":
            case "CXXDestructorDecl":
               Functions[id] = e;
               if (inside != null) Owner[id] = inside;
               if (Inner(e).Any(i => Kind(i) == "CompoundStmt"))
               {
                  _bodies[Str(e, "mangledName") ?? id] = e;
                  if (kind == "FunctionDecl" && name.StartsWith("scsf_", StringComparison.Ordinal)) Studies.Add(id);
               }
               break;
         }
         if (e.TryGetProperty("inner", out var inner) && inner.ValueKind == JsonValueKind.Array)
            foreach (var i in inner.EnumerateArray())
               if (i.ValueKind == JsonValueKind.Object) Walk(i, space, kind == "CXXRecordDecl" || kind == "ClassTemplateSpecializationDecl" || inside == null ? inside : null);
      }

      private static long? Value(JsonElement e)
      {
         if (Str(e, "value") is string s && long.TryParse(s, out var v)) return v;
         foreach (var i in Inner(e))
            if (Value(i) is long deeper) return deeper;
         return null;
      }

      /// <summary>The declaration that has the function's body, or the one asked for.</summary>
      public JsonElement Body(string id)
      {
         var e = Functions[id];
         return _bodies.TryGetValue(Str(e, "mangledName") ?? id, out var b) ? b : e;
      }

      private string Argument(JsonElement a)
      {
         if (a.TryGetProperty("type", out _)) return TypeText(a);
         return a.TryGetProperty("value", out var v) ? v.ToString() : "";
      }

      // ---- types ----------------------------------------------------------------------------------------------------

      public static string TypeText(JsonElement e)
      {
         if (!e.TryGetProperty("type", out var t)) return "void";
         return Str(t, "desugaredQualType") ?? Str(t, "qualType") ?? "void";
      }

      public T TypeOf(JsonElement e) => Parse(TypeText(e));

      /// <summary>A type's name without the namespaces, the way records are found.</summary>
      private static string Plain(string s)
      {
         var b = new StringBuilder();
         var word = 0;
         for (var i = 0; i < s.Length; i++)
         {
            if (s[i] == ':' && i + 1 < s.Length && s[i + 1] == ':') { b.Length = word; i++; continue; }
            if (s[i] == ' ') continue;
            if (!char.IsLetterOrDigit(s[i]) && s[i] != '_') { b.Append(s[i]); word = b.Length; continue; }
            b.Append(s[i]);
         }
         return b.ToString().Replace("ULL", "");
      }

      public T Parse(string text)
      {
         if (_types.TryGetValue(text, out var known)) return known;
         var t = ParseNew(text.Trim());
         _types[text] = t;
         return t;
      }

      private T ParseNew(string s)
      {
         if (s.StartsWith("(lambda at ", StringComparison.Ordinal) && s.EndsWith(")", StringComparison.Ordinal)) return new T { Kind = K.Lambda, Name = s };
         if (s.StartsWith("const (lambda at ", StringComparison.Ordinal) && s.EndsWith(")", StringComparison.Ordinal)) return new T { Kind = K.Lambda, Name = s };
         foreach (var q in new[] { " const", " volatile", "*const", " __restrict" })
            if (s.EndsWith(q, StringComparison.Ordinal)) return Parse(s.Substring(0, s.Length - q.Length + (q[0] == '*' ? 1 : 0)));
         if (s.EndsWith("&&", StringComparison.Ordinal)) return new T { Kind = K.Ref, To = Parse(s.Substring(0, s.Length - 2)) };
         if (s.EndsWith("&", StringComparison.Ordinal)) return new T { Kind = K.Ref, To = Parse(s.Substring(0, s.Length - 1)) };
         if (s.EndsWith("*", StringComparison.Ordinal)) return new T { Kind = K.Ptr, To = Parse(s.Substring(0, s.Length - 1)) };
         var paren = Outside(s, '(');
         if (paren >= 0)
         {
            var rest = s.Substring(paren);
            var before = s.Substring(0, paren).Trim();
            // "float (&)[5]", "int (*)[3]", "void (*)(int)", "void (int)"
            var close = rest.IndexOf(')');
            var inside = rest.Substring(1, close - 1).Trim();
            if (inside == "&" || inside == "*" || inside == "&&" || inside == "*const")
            {
               var to = Parse(before + rest.Substring(close + 1).Trim());
               return new T { Kind = inside[0] == '&' ? K.Ref : K.Ptr, To = to };
            }
            return new T { Kind = K.Func, Name = s };
         }
         if (s.EndsWith("]", StringComparison.Ordinal))
         {
            var open = Outside(s, '[');
            var close = s.IndexOf(']', open);
            var inside = s.Substring(open + 1, close - open - 1);
            return new T { Kind = K.Array, To = Parse(s.Substring(0, open) + s.Substring(close + 1)), Count = inside.Length == 0 ? 0 : int.Parse(inside) };
         }
         foreach (var q in new[] { "const ", "volatile ", "struct ", "class ", "enum ", "static ", "typename " })
            if (s.StartsWith(q, StringComparison.Ordinal)) return Parse(s.Substring(q.Length));
         switch (s)
         {
            case "void": return T.Void;
            case "bool": case "_Bool": return T.Bool;
            case "char": case "signed char": return new T { Kind = K.Int, Bits = 8, Name = s };
            case "unsigned char": return new T { Kind = K.Int, Bits = 8, Unsigned = true, Name = s };
            case "short": return new T { Kind = K.Int, Bits = 16, Name = s };
            case "unsigned short": case "wchar_t": return new T { Kind = K.Int, Bits = 16, Unsigned = true, Name = s };
            case "int": case "long": return new T { Kind = K.Int, Bits = 32, Name = s };                 // long has 32 bits on Windows
            case "unsigned int": case "unsigned long": return new T { Kind = K.Int, Bits = 32, Unsigned = true, Name = s };
            case "long long": case "__ptrdiff_t": case "__int64": return new T { Kind = K.Int, Bits = 64, Name = s };
            case "unsigned long long": case "__size_t": return new T { Kind = K.Int, Bits = 64, Unsigned = true, Name = s };
            // [FLOAT-AS-DOUBLE] the arrays of a chart and the floats of a study keep double precision, so that a price compares with itself
            case "float": case "double": case "long double": return new T { Kind = K.Float, Bits = 64, Name = s };
            case "std::nullptr_t": case "nullptr_t": return new T { Kind = K.Ptr, To = T.Void, Name = s };
         }
         if (_records.TryGetValue(Plain(s), out var records))
         {
            var r = records.FirstOrDefault(x => x.Full == s) ?? records.FirstOrDefault(x => x.Full.EndsWith("::" + s, StringComparison.Ordinal)) ?? records[0];
            return new T { Kind = K.Rec, Rec = r, Name = r.Full };
         }
         if (s.EndsWith("<>", StringComparison.Ordinal))
         {
            // the header's defaults are left out of the name: int for whole numbers, double for the others
            foreach (var type in new[] { "int", "double" })
               if (_records.ContainsKey(Plain(s.Substring(0, s.Length - 1) + type + ">"))) return Parse(s.Substring(0, s.Length - 1) + type + ">");
         }
         var bare = s.Substring(s.LastIndexOf(':') + 1);
         if (_enums.Contains(bare)) return new T { Kind = K.Int, Bits = 32, Name = s };
         if (_aliases.TryGetValue(bare, out var alias) && alias != s) return Parse(alias);
         if (s.StartsWith("(unnamed enum", StringComparison.Ordinal) || s.Contains("(unnamed", StringComparison.Ordinal) || s.Contains("(anonymous", StringComparison.Ordinal))
            return new T { Kind = K.Int, Bits = 32, Name = s };
         return new T { Kind = K.Unknown, Name = s };
      }

      private static int Outside(string s, char what)
      {
         var depth = 0;
         for (var i = 0; i < s.Length; i++)
         {
            if (s[i] == '<') depth++;
            else if (s[i] == '>') depth--;
            else if (s[i] == what && depth == 0) return i;
         }
         return -1;
      }

      public T Record(string name) =>
         Parse(name) is { Kind: K.Rec } t ? t : throw new InvalidOperationException($"[SIERRA] the header has no type {name}");

      internal int Layout(Rec r)
      {
         var size = 0;
         var plain = true;
         if (r.Decl.TryGetProperty("bases", out var bases))
            foreach (var b in bases.EnumerateArray())
            {
               var t = TypeOf(b);
               if (t.Kind != K.Rec) throw new SierraException("unsupported", $"base {t} of {r.Name}");
               r.Bases.Add((t.Rec, size));
               size += t.Rec.Size;
               plain &= t.Rec.Plain;
            }
         foreach (var i in Inner(r.Decl))
         {
            var kind = Kind(i);
            if (kind == "FieldDecl")
            {
               var t = TypeOf(i);
               var n = t.Size;
               if (t.Kind == K.Unknown) throw new SierraException("unsupported", $"type {t} of {r.Name}.{Str(i, "name")}");
               var (id, name) = (Str(i, "id"), Str(i, "name") ?? "");
               r.Fields.Add((id, name, t, size));
               r.ById[id] = (t, size);
               r.ByName[name] = (t, size);
               size += n;
               var e = t;
               while (e.Kind == K.Array) e = e.To;
               if (e.Kind == K.Rec) plain &= e.Rec.Plain;
            }
            // the author's own way of copying, not one the compiler makes
            else if ((kind == "CXXConstructorDecl" || kind == "CXXMethodDecl" && Str(i, "name") == "operator=") && !Flag(i, "isImplicit")
                     && Str(i, "explicitlyDefaulted") == null && Str(i, "explicitlyDeleted") == null)
            {
               var p = Inner(i).Where(x => Kind(x) == "ParmVarDecl").ToArray();
               if (p.Length != 1 || TypeOf(p[0]) is not { Kind: K.Ref, To: { Kind: K.Rec } } t || t.To.Rec != r) continue;
               if (kind == "CXXConstructorDecl") r.CopyCtor = Str(i, "id"); else r.CopyAssign = Str(i, "id");
               plain = false;
            }
         }
         r.Plain = plain;
         return size;
      }
   }
}
