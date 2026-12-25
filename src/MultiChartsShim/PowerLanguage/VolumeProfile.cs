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
using System.Linq;
using QuantroLean.MultiChartsShim;

// The volume profile of the chart as a study reads it: one profile per session, from the volume traded at each price of the run's
// ticks. A session's profile grows with its bars and never holds a later one; the value area is 70 % of the volume around the price
// with the most. Volume at a price higher than the trade before counts as traded at the ask, at a lower one as traded at the bid.
namespace PowerLanguage.VolumeProfile
{
   public delegate void TProfilesChanged(bool full);

   public sealed class Price
   {
      public Price(double value) { Dbl = value; }
      public double Dbl { get; }
      public override string ToString() => Dbl.ToString(System.Globalization.CultureInfo.InvariantCulture);
   }

   /// <summary>The first and the last bar of a profile, counted from 0.</summary>
   public struct BarsRange
   {
      public BarsRange(int first, int second) { First = first; Second = second; }
      public int First { get; }
      public int Second { get; }
   }

   public interface ILevel
   {
      Price Price { get; }
      double TotalValue { get; }
      double AskTradedValue { get; }
      double BidTradedValue { get; }
   }

   public interface IProfile
   {
      bool Empty { get; }
      BarsRange BarsInterval { get; }
      ILevel POC { get; }
      IList<ILevel> VA { get; }
      IList<ILevel> Values { get; }
      Price POCForBar(int bar);
      Price HighVAForBar(int bar);
      Price LowVAForBar(int bar);
   }

   public interface IProfilesCollection
   {
      bool Visible { get; }
      IList<IProfile> Items { get; }
      IProfile ItemForBar(int bar);
      event TProfilesChanged EChanged;
   }

   internal sealed class McLevel : ILevel
   {
      public Price Price { get; set; }
      public double TotalValue { get; set; }
      public double AskTradedValue { get; set; }
      public double BidTradedValue { get; set; }
   }

   internal sealed class McProfile : IProfile
   {
      private const double ValueArea = 0.7;
      private readonly double _tick;
      private int _low;                                    // the price step of row 0
      private readonly List<double[]> _rows = new List<double[]>();   // per price step: all, at the ask, at the bid
      private double _total;
      private readonly List<(double Poc, double High, double Low)> _asOf = new List<(double, double, double)>();   // per bar of the profile

      public McProfile(int first, double tick) { First = first; _tick = tick; }
      public int First { get; }
      public int Last => First + _asOf.Count - 1;

      internal void Trade(double price, double volume, int side)
      {
         var step = (int)Math.Round(price / _tick);
         if (_rows.Count == 0)
            _low = step;
         for (; step < _low; _low--)
            _rows.Insert(0, new double[3]);
         while (step >= _low + _rows.Count)
            _rows.Add(new double[3]);
         var row = _rows[step - _low];
         row[0] += volume;
         row[side > 0 ? 1 : 2] += volume;
         _total += volume;
      }

      /// <summary>The bar's trades are in: its point of control and value area are kept.</summary>
      internal void EndBar()
      {
         if (_total <= 0)
         {
            _asOf.Add((double.NaN, double.NaN, double.NaN));
            return;
         }
         var (poc, low, high) = Area();
         _asOf.Add((At(poc), At(high), At(low)));
      }

      private double At(int row) => Math.Round((_low + row) * _tick, 8);

      private (int Poc, int Low, int High) Area()
      {
         var poc = 0;
         for (var i = 1; i < _rows.Count; i++)
            if (_rows[i][0] > _rows[poc][0])
               poc = i;
         int low = poc, high = poc;
         var inside = _rows[poc][0];
         double Pair(int from) => Volume(from) + Volume(from + 1);
         while (inside < ValueArea * _total)
         {
            var up = high + 1 < _rows.Count ? Pair(high + 1) : -1;
            var down = low > 0 ? Pair(low - 2) : -1;
            if (up < 0 && down < 0)
               break;
            if (up >= down)
            {
               inside += up;
               high = Math.Min(high + 2, _rows.Count - 1);
            }
            else
            {
               inside += down;
               low = Math.Max(low - 2, 0);
            }
         }
         return (poc, low, high);
      }

      private double Volume(int row) => row < 0 || row >= _rows.Count ? 0 : _rows[row][0];
      private ILevel Level(int row) => new McLevel { Price = new Price(At(row)), TotalValue = _rows[row][0], AskTradedValue = _rows[row][1], BidTradedValue = _rows[row][2] };
      private IList<ILevel> Levels(int low, int high) => Enumerable.Range(low, high - low + 1).Where(i => _rows[i][0] > 0).Select(Level).ToList();

      public bool Empty => _total <= 0;
      public BarsRange BarsInterval => new BarsRange(First, Last);
      public ILevel POC => Empty ? null : Level(Area().Poc);
      public IList<ILevel> Values => Empty ? new List<ILevel>() : Levels(0, _rows.Count - 1);
      public IList<ILevel> VA
      {
         get
         {
            if (Empty)
               return new List<ILevel>();
            var (_, low, high) = Area();
            return Levels(low, high);
         }
      }

      private Price Of(int bar, Func<(double Poc, double High, double Low), double> which)
      {
         if (bar < First || bar > Last)
            throw new ArgumentOutOfRangeException(nameof(bar), "[MCSHIM] bar " + bar + " is not one of the profile's (" + First + " to " + Last + ").");
         var x = which(_asOf[bar - First]);
         return double.IsNaN(x) ? null : new Price(x);
      }

      public Price POCForBar(int bar) => Of(bar, x => x.Poc);
      public Price HighVAForBar(int bar) => Of(bar, x => x.High);
      public Price LowVAForBar(int bar) => Of(bar, x => x.Low);
   }

   internal sealed class McProfiles : IProfilesCollection
   {
      private readonly List<IProfile> _items = new List<IProfile>();
      private readonly double _tick;
      private bool _ended = true;
      private int _side = 1;
      private double _last = double.NaN;

      public McProfiles(double tick) { _tick = tick; }

      /// <summary>A bar of data 1 has closed: `prices` and `volumes` are its trades.</summary>
      internal void Add(int index, IEnumerable<(double Price, double Volume)> trades, bool lastInSession)
      {
         var added = _ended;
         if (added)
            _items.Add(new McProfile(index, _tick));
         var profile = (McProfile)_items[_items.Count - 1];
         foreach (var (price, volume) in trades)
         {
            if (price > _last) _side = 1;
            else if (price < _last) _side = -1;
            _last = price;
            profile.Trade(price, volume, _side);
         }
         profile.EndBar();
         _ended = lastInSession;
         if (added)
            EChanged?.Invoke(false);
      }

      public bool Visible => true;
      public IList<IProfile> Items => _items;
      /// <summary>Raised when a session's profile is new, not for each bar it grows by.</summary>
      public event TProfilesChanged EChanged;

      public IProfile ItemForBar(int bar)
      {
         int low = 0, high = _items.Count - 1;
         while (low <= high)
         {
            var mid = (low + high) / 2;
            var range = _items[mid].BarsInterval;
            if (bar < range.First) high = mid - 1;
            else if (bar > range.Second) low = mid + 1;
            else return _items[mid];
         }
         throw new ArgumentOutOfRangeException(nameof(bar), "[MCSHIM] no volume profile holds bar " + bar + ".");
      }
   }

   /// <summary>The profile of a further data series: not shown on the run's chart.</summary>
   internal sealed class McNoProfiles : IProfilesCollection
   {
      public bool Visible => false;
      public IList<IProfile> Items { get; } = new List<IProfile>();
      public IProfile ItemForBar(int bar) => throw new ArgumentOutOfRangeException(nameof(bar), "[MCSHIM] this data series shows no volume profile.");
      public event TProfilesChanged EChanged { add { } remove { } }
   }
}
