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
using System.Globalization;

namespace QuantroLean.SierraShim
{
   /// <summary>An input of a study as its settings window shows it.</summary>
   public sealed class StudyInput
   {
      public int index { get; init; }
      public string name { get; init; }
      public string kind { get; init; }
      public string value { get; init; }
   }

   /// <summary>One study function and its interface object: the fields the platform fills before a call and reads after it.</summary>
   public sealed class Study
   {
      private static readonly string[] s_kinds =
      {
         "", "int", "float", "yes_no", "input_data", "moving_average", "date", "time", "date_time", "color", "choice", "period", "sound", "study", "chart",
         "study_subgraph", "chart_study", "chart_study_subgraph", "text",
      };

      public readonly Machine Machine;
      public readonly Fn Function;
      public readonly Ptr Sc;
      private readonly Rec _type;

      public Study(Machine machine, string id)
      {
         Machine = machine;
         Function = machine.Compiler.Function(id);
         Sc = machine.Make("s_sc");
         _type = machine.Unit.Record("s_sc").Rec;
      }

      public void Call()
      {
         try { Machine.Study(Function, Sc); }
         catch (Exception e) { throw SierraException.Of(e); }
      }

      /// <summary>The call that sets a study up: its name, inputs and trading settings.</summary>
      public void Defaults()
      {
         Int("SetDefaults", 1);
         Call();
         Int("SetDefaults", 0);
      }

      public Seg Memory => Sc.S;
      public int At(string field) => _type.At(field);
      public long Int(string field) => Memory.V[At(field)];
      public void Int(string field, long value) => Memory.V[At(field)] = value;
      public double Number(string field) => Memory.Double(At(field));
      public void Number(string field, double value) => Memory.Double(At(field), value);
      public string Text(string field) => (string)Memory.Ref(At(field)) ?? "";
      public void Text(string field, string value) => Memory.SetRef(At(field), value);

      private int InputAt(int i, string field)
      {
         var array = Machine.Unit.Record("SCInput").Rec;
         return At("Input") + i * array.Size + array.At(field);
      }

      public List<StudyInput> Inputs()
      {
         var found = new List<StudyInput>();
         for (var i = 0; i < 128; i++)
         {
            var kind = (int)Memory.V[InputAt(i, "qs_kind")];
            if (kind == 0) continue;
            var v = Memory.Double(InputAt(i, "qs_v"));
            var value = kind == 18 ? (string)Memory.Ref(InputAt(i, "qs_s")) ?? "" : v.ToString("R", CultureInfo.InvariantCulture);
            if (kind is 15 or 17) value += ":" + Memory.Double(InputAt(i, "qs_v2")).ToString("R", CultureInfo.InvariantCulture);
            if (kind is 16 or 17) value = Memory.Double(InputAt(i, "qs_v3")).ToString("R", CultureInfo.InvariantCulture) + "/" + value;
            found.Add(new StudyInput { index = i, name = (string)Memory.Ref(InputAt(i, "Name")) ?? "", kind = s_kinds[kind], value = value });
         }
         return found;
      }

      /// <summary>What the user would type into the settings window, written as Inputs() gives it (a study's subgraph is
      /// "chart/study:subgraph"); the input's own kind stays.</summary>
      public void Input(int i, string value)
      {
         var kind = Memory.V[InputAt(i, "qs_kind")];
         if (kind == 18) { Memory.SetRef(InputAt(i, "qs_s"), value); return; }
         void Put(string field, string number) => Memory.Double(InputAt(i, field), double.Parse(number, NumberStyles.Float, CultureInfo.InvariantCulture));
         if (kind is 16 or 17 && value.Split('/') is { Length: 2 } chart) { Put("qs_v3", chart[0]); value = chart[1]; }
         if (kind is 15 or 17 && value.Split(':') is { Length: 2 } study) { Put("qs_v2", study[1]); value = study[0]; }
         Put("qs_v", value);
      }
   }
}
