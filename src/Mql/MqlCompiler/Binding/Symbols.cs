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
using QuantroLean.Mql.Syntax;

namespace QuantroLean.Mql.Binding
{
    public abstract class Symbol
    {
        public required string Name { get; init; }
    }

    public sealed class VariableSymbol : Symbol
    {
        public required MqlType Type { get; init; }
        public VarStorage Storage { get; init; }
        public bool IsParameter { get; init; }
        public bool IsGlobal { get; init; }
        public bool IsInput => (Storage & (VarStorage.Input | VarStorage.Sinput | VarStorage.Extern)) != 0;
    }

    public sealed class FunctionSymbol : Symbol
    {
        public required MqlType ReturnType { get; init; }
        public required IReadOnlyList<VariableSymbol> Parameters { get; init; }
        public FunctionDecl? Declaration { get; init; }
    }

    public enum UserTypeKind { Enum, Struct, Class }

    public sealed class TypeSymbol : Symbol
    {
        public required UserTypeKind Kind { get; init; }
        public string? BaseName { get; set; }
        /// <summary>Fields and methods for a struct/class; enum members for an enum.</summary>
        public Dictionary<string, Symbol> Members { get; } = new Dictionary<string, Symbol>(StringComparer.Ordinal);
        public MqlType Type { get; set; } = MqlType.Unknown;
    }

    /// <summary>A lexical scope: variables and functions visible here, with a parent for outer scopes.</summary>
    public sealed class Scope
    {
        public Scope? Parent { get; }
        private readonly Dictionary<string, Symbol> _symbols = new Dictionary<string, Symbol>(StringComparer.Ordinal);

        public Scope(Scope? parent) { Parent = parent; }

        /// <summary>Declares a symbol; returns false if the name is already declared in THIS scope.</summary>
        public bool Declare(Symbol symbol)
        {
            if (_symbols.ContainsKey(symbol.Name)) return false;
            _symbols[symbol.Name] = symbol;
            return true;
        }

        /// <summary>Replaces (or adds) a symbol in this scope, allowing a prototype to be superseded by a definition.</summary>
        public void Replace(Symbol symbol) => _symbols[symbol.Name] = symbol;

        public Symbol? Lookup(string name)
        {
            for (var scope = this; scope != null; scope = scope.Parent)
                if (scope._symbols.TryGetValue(name, out var s)) return s;
            return null;
        }

        public Symbol? LookupLocal(string name) => _symbols.TryGetValue(name, out var s) ? s : null;
    }
}
