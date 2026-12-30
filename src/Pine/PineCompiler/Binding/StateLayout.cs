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
using QuantroLean.Pine.Builtins;
using QuantroLean.Pine.Syntax;

namespace QuantroLean.Pine.Binding
{
    /// <summary>What a <see cref="StateSlot"/> keeps from one bar (or one execution) to the next.</summary>
    public enum StateSlotKind
    {
        /// <summary>A call of a built-in that keeps state per call site (see <see cref="StateAnalyzer"/>): every
        /// `ta.*()` function, `math.sum`, `fixnan`, `timeframe.change`, a read of `ta.vwap` or `ta.accdist` in a function
        /// ([OWN-TA-VARIABLE]), and every `request.*()` call, which is a data
        /// request of its own; the slots of a request's `expression` argument are in <see cref="StateSlot.Nested"/>,
        /// as that expression runs in the requested context.</summary>
        BuiltinCall,
        /// <summary>A call of a user function instance that holds state: the call site owns one state record of the
        /// instance (<see cref="FunctionInstance.State"/>), so two calls of `f(x) => ta.sma(x, 10)` keep two
        /// averages.</summary>
        UserCall,
        /// <summary>A variable, parameter or loop counter that keeps values: declared `var` / `varip`
        /// (<see cref="StateSlot.Mode"/>), or read with the history operator (<see cref="StateSlot.Lookback"/>).
        /// It lives in the layout of the body that declares it: a global read in a function is the global's
        /// slot.</summary>
        Variable,
        /// <summary>The history of a value that is not a variable: `(a + b)[1]`, `ta.sma(close, 5)[2]`,
        /// `f(x)[1]`, `obj.field[1]`; the expression's value is kept per execution at that site.</summary>
        ExpressionHistory,
        /// <summary>A built-in series read with the history operator (`close[1]`, `strategy.position_size[1]`):
        /// one slot per name, in the global layout.</summary>
        BuiltinHistory,
        /// <summary>A `once` block: whether it has run.</summary>
        Once,
    }

    /// <summary>One piece of state a script or a user function instance keeps across bars; the code generator
    /// emits one field per slot.</summary>
    public sealed class StateSlot
    {
        /// <summary>Position in its layout (0-based, in source order of first occurrence).</summary>
        public int Index { get; internal set; }
        public StateSlotKind Kind { get; init; }
        /// <summary>The call, the declaration (a <see cref="VariableDeclaration"/>, a <see cref="Parameter"/> or the
        /// loop), the history expression, the `once` block; for a <see cref="StateSlotKind.BuiltinHistory"/> its
        /// first read.</summary>
        public required SyntaxNode Node { get; init; }
        /// <summary>The built-in function or variable, the user function or the variable.</summary>
        public required string Name { get; init; }
        /// <summary>The built-in overload a <see cref="StateSlotKind.BuiltinCall"/> reached.</summary>
        public CatalogFunction? Function { get; init; }
        /// <summary>The user function instance a <see cref="StateSlotKind.UserCall"/> reached.</summary>
        public FunctionInstance? Instance { get; init; }
        /// <summary>The variable of a <see cref="StateSlotKind.Variable"/> slot.</summary>
        public VariableSymbol? Variable { get; init; }
        /// <summary>`var` or `varip`: the value is kept into the next bar (None: the variable starts every bar from
        /// its declaration and the slot keeps its history only).</summary>
        public DeclarationMode Mode { get; init; }
        /// <summary>The longest constant history offset read, or the buffer size `max_bars_back()` asks for (0 = no
        /// history read).</summary>
        public int Lookback { get; internal set; }
        /// <summary>A history offset that is not a constant: the buffer has to hold as many bars as the run
        /// reaches back (TradingView sizes it at run time).</summary>
        public bool DynamicLookback { get; internal set; }
        /// <summary>For a `request.*()` call with an `expression` argument: the state of that expression, which runs
        /// in the requested context.</summary>
        public StateLayout? Nested { get; init; }

        public override string ToString()
        {
            string text = $"#{Index} {Kind} {Name} @{Node.Line},{Node.Column}";
            if (Mode != DeclarationMode.None)
                text += " " + Mode.ToString().ToLowerInvariant();
            if (Lookback > 0 || DynamicLookback)
                text += " lookback=" + (DynamicLookback ? "dynamic" : "") + (DynamicLookback && Lookback > 0 ? ",max " : "") + (Lookback > 0 ? Lookback.ToString() : "");
            return text;
        }
    }

    /// <summary>The state slots of one body: the global code, one user function instance, or the expression of a
    /// `request.*()` call.</summary>
    public sealed class StateLayout
    {
        private readonly List<StateSlot> _slots = new List<StateSlot>();

        public IReadOnlyList<StateSlot> Slots => _slots;

        public bool IsEmpty => _slots.Count == 0;

        /// <summary>The slots of this layout and of every nested one.</summary>
        public int TotalCount => _slots.Sum(s => 1 + (s.Nested?.TotalCount ?? 0));

        internal StateSlot Add(StateSlot slot)
        {
            slot.Index = _slots.Count;
            _slots.Add(slot);
            return slot;
        }

        public static readonly StateLayout Empty = new StateLayout();
    }

    /// <summary>
    /// One `input*()` call of a script: a parameter the host sets before the run and the optimizer and the
    /// walk-forward vary. Defaults, bounds and options are folded from the constant arguments; what the folder cannot
    /// reduce to a value keeps its source text in <see cref="DefaultText"/>.
    /// </summary>
    public sealed class PineInput
    {
        /// <summary>Position among the script's inputs (0-based, source order).</summary>
        public int Index { get; init; }
        /// <summary>The name a host sets the input by: the title, else the variable it is assigned to, else
        /// `input&lt;N&gt;` (N = Index + 1); a name already taken gets ` #2`, ` #3`, ... appended.</summary>
        public required string Key { get; init; }
        /// <summary>The built-in called: `input`, `input.int`, `input.float`, `input.bool`, `input.string`,
        /// `input.source`, `input.color`, `input.enum`, ...</summary>
        public required string Function { get; init; }
        public required PineType Type { get; init; }
        /// <summary>A source input (`input.source()`, or `input()` with a series default such as `close`): the
        /// default is the name of a built-in series.</summary>
        public bool IsSource { get; init; }
        public string? Title { get; init; }
        /// <summary>The variable the input's value is declared as (`len = input.int(14)`), if any.</summary>
        public string? Variable { get; init; }
        /// <summary>The default: a long, double, bool or string (a string for string, symbol, timeframe, session and
        /// text inputs, the color literal or built-in color name for colors, the series name for sources, the member
        /// name for enums); null when it is `na` or not a constant the folder reduces (see
        /// <see cref="DefaultText"/>).</summary>
        public object? Default { get; init; }
        /// <summary>The default as written.</summary>
        public required string DefaultText { get; init; }
        public double? MinValue { get; init; }
        public double? MaxValue { get; init; }
        public double? Step { get; init; }
        /// <summary>The values of `options`, folded like <see cref="Default"/> (an element the folder cannot reduce
        /// keeps its source text).</summary>
        public IReadOnlyList<object?>? Options { get; init; }
        public string? Group { get; init; }
        public string? Inline { get; init; }
        public string? Tooltip { get; init; }
        public bool Confirm { get; init; }
        public required CallExpression Call { get; init; }

        public override string ToString()
        {
            string text = $"#{Index} {Key}: {Function} {Type} default={DefaultText}";
            if (MinValue is not null || MaxValue is not null)
                text += $" range=[{MinValue?.ToString(System.Globalization.CultureInfo.InvariantCulture) ?? ""}..{MaxValue?.ToString(System.Globalization.CultureInfo.InvariantCulture) ?? ""}]";
            if (Step is not null)
                text += " step=" + Step.Value.ToString(System.Globalization.CultureInfo.InvariantCulture);
            if (Options is not null)
                text += " options=[" + string.Join(", ", Options.Select(o => o?.ToString() ?? "na")) + "]";
            return text + $" @{Call.Line},{Call.Column}";
        }
    }
}
