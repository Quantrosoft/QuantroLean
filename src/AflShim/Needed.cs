/*
MIT License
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
using System.Linq;

namespace QuantroLean.AflShim
{
   /// <summary>[NOT-NEEDED] Which functions that are not there (plug-ins, databases, scripts) does no signal depend on? Many formulas
   /// call them for a title or a drawing only; those run, the call gives Null. A name counts as dependent as soon as anything it is
   /// made of may hold a value of the function: through assignments, the user's own functions and conditions.</summary>
   internal sealed class Needed
   {
      private static readonly HashSet<string> s_signals = new HashSet<string>
      {
         "buy", "sell", "short", "cover", "buyprice", "sellprice", "shortprice", "coverprice", "positionsize", "positionscore", "margindeposit",
         "ticksize", "pointvalue", "roundlotsize", "o", "h", "l", "c", "v", "oi", "avg",
      };

      // what these are given counts for the trades or can come back under a name the text does not show
      private static readonly HashSet<string> s_actions = new HashSet<string>
      {
         "applystop", "setpositionsize", "settradedelays", "setoption", "setbacktestmode", "addtocomposite", "staticvarset", "staticvarsettext",
         "staticvaradd", "varset", "varsettext", "setforeign", "timeframeset", "equity",
      };

      private readonly List<Token> _t;
      private readonly string[] _name;                                        // the token's variable or function, lower case, or null
      private readonly Dictionary<string, List<string>> _functions = new Dictionary<string, List<string>>();
      private readonly string[] _inside;                                      // the user's function a token lies in

      public Needed(List<Token> tokens)
      {
         _t = tokens;
         _name = new string[tokens.Count];
         _inside = new string[tokens.Count];
         for (var i = 0; i < tokens.Count; i++)
            if (tokens[i].Kind == Tok.Name) _name[i] = Parser.Short(tokens[i].Text.ToLowerInvariant());
         for (var i = 0; i + 2 < tokens.Count; i++)
         {
            if (_name[i] != "function" && _name[i] != "procedure" || _name[i + 1] == null || !Is(i + 2, "(")) continue;
            var close = Close(i + 2);
            _functions[_name[i + 1]] = Enumerable.Range(i + 3, Math.Max(0, close - i - 3)).Where(k => _name[k] != null).Select(k => _name[k]).ToList();
            var end = End(close + 1);
            for (var k = close + 1; k <= end && k < tokens.Count; k++) _inside[k] = _name[i + 1];
         }
      }

      private bool Is(int i, string op) => i < _t.Count && _t[i].Kind == Tok.Op && _t[i].Text == op;

      /// <summary>The bracket that closes the one at i.</summary>
      private int Close(int i)
      {
         var depth = 0;
         for (; i < _t.Count; i++)
         {
            if (Is(i, "(") || Is(i, "[") || Is(i, "{")) depth++;
            else if ((Is(i, ")") || Is(i, "]") || Is(i, "}")) && --depth == 0) return i;
         }
         return _t.Count - 1;
      }

      /// <summary>The last token of the statement that starts at i.</summary>
      private int End(int i)
      {
         if (Is(i, "{")) return Close(i);
         for (; i < _t.Count; i++)
         {
            if (Is(i, ";")) return i;
            if (Is(i, "(") || Is(i, "[") || Is(i, "{")) { var block = Is(i, "{"); i = Close(i); if (block) return i; }
         }
         return _t.Count - 1;
      }

      /// <summary>The first token behind the value that starts at i: a semicolon, a comma or a bracket that is not its own.</summary>
      private int Behind(int i)
      {
         for (; i < _t.Count; i++)
         {
            if (Is(i, ";") || Is(i, ",") || Is(i, ")") || Is(i, "]") || Is(i, "}")) return i;
            if (Is(i, "(") || Is(i, "[") || Is(i, "{")) i = Close(i);
         }
         return i;
      }

      private static readonly HashSet<string> s_assign = new HashSet<string> { "=", "+=", "-=", "*=", "/=", "%=", "&=", "|=" };

      /// <summary>Does a signal depend on the function of this name?</summary>
      public bool Signal(string function)
      {
         var held = new HashSet<string> { function };
         bool Any(int from, int to) { for (var k = from; k < to && k < _t.Count; k++) if (_name[k] != null && held.Contains(_name[k])) return true; return false; }
         for (var grown = true; grown;)
         {
            var before = held.Count;
            for (var i = 0; i < _t.Count; i++)
            {
               var name = _name[i];
               if (name == null) continue;
               var next = Is(i + 1, "[") ? Close(i + 1) + 1 : i + 1;
               if (next < _t.Count && _t[next].Kind == Tok.Op && s_assign.Contains(_t[next].Text))
               {
                  if (Any(i + 1, Behind(next + 1))) held.Add(name);
                  continue;
               }
               if (name == "return" && _inside[i] != null && Any(i + 1, End(i + 1))) held.Add(_inside[i]);
               if (!Is(i + 1, "(")) continue;
               var close = Close(i + 1);
               if (name == "if" || name == "while" || name == "for" || name == "switch")
               {
                  if (!Any(i + 2, close)) continue;
                  // what the condition decides
                  var end = End(close + 1);
                  while (end + 1 < _t.Count && _name[end + 1] == "else") end = End(end + 2);
                  for (var k = close + 1; k <= end && k < _t.Count; k++)
                  {
                     if (_name[k] == null) continue;
                     var after = Is(k + 1, "[") ? Close(k + 1) + 1 : k + 1;
                     if (after < _t.Count && _t[after].Kind == Tok.Op && (s_assign.Contains(_t[after].Text) || _t[after].Text == "++" || _t[after].Text == "--")) held.Add(_name[k]);
                     if (s_actions.Contains(_name[k])) return true;
                     if (_name[k] == "return") { if (_inside[k] == null) return true; held.Add(_inside[k]); }
                  }
                  continue;
               }
               if (!Any(i + 2, close)) continue;
               if (s_actions.Contains(name)) return true;
               if (_functions.TryGetValue(name, out var parameters)) held.UnionWith(parameters);
            }
            if (held.Overlaps(s_signals)) return true;
            grown = held.Count > before;
         }
         return false;
      }
   }
}
