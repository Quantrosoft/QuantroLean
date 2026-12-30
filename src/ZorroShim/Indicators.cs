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

namespace QuantroLean.ZorroShim
{
   /// <summary>Indicators, filters and statistics, written from their published definitions (the platform's manual names
   /// the author of each; the filters are John Ehlers' from his books and papers). Element 0 of a series is the newest.
   /// In the initial run every indicator returns 0 and asks for its history. [UNSTABLE-PERIOD] The recursive ones (EMA,
   /// RSI, ATR, ADX, MACD) start UnstablePeriod bars before their period at every call, seeded with a plain average, so
   /// their value does not depend on the length of the run.</summary>
   public abstract partial class ZorroScript
   {
      public double rRealUpperBand, rRealMiddleBand, rRealLowerBand, rMACD, rMACDSignal, rMACDHist, rSlowK, rSlowD, rFastK, rFastD, rMin, rMax, rMean, rSlope, rDominantPeriod, rDominantPhase, rAroonUp, rAroonDown, rSignal;
      public double rMomentum;                                     // predict(): the slope at the predicted bar
      public int rMinIdx, rMaxIdx;

      private int Z_U => Math.Max(0, UnstablePeriod);

      // ------------------------------------------------------------------------------------------- crossings
      public bool crossOver(Ptr<double> a, Ptr<double> b) => Z_Need(2) && a[0] > b[0] && a[1] <= b[1];
      public bool crossOver(Ptr<double> a, double b) => Z_Need(2) && a[0] > b && a[1] <= b;
      public bool crossUnder(Ptr<double> a, Ptr<double> b) => Z_Need(2) && a[0] < b[0] && a[1] >= b[1];
      public bool crossUnder(Ptr<double> a, double b) => Z_Need(2) && a[0] < b && a[1] >= b;
      public bool rising(Ptr<double> d) => Z_Need(2) && d[0] > d[1];
      public bool falling(Ptr<double> d) => Z_Need(2) && d[0] < d[1];
      public bool peak(Ptr<double> d) => Z_Need(3) && d[2] <= d[1] && d[1] > d[0];
      public bool valley(Ptr<double> d) => Z_Need(3) && d[2] >= d[1] && d[1] < d[0];

      // ------------------------------------------------------------------------------------------- statistics
      public double Sum(Ptr<double> d, int n) { if (!Z_Need(n)) return 0; double s = 0; for (var i = 0; i < n; i++) s += d[i]; return s; }
      public double SumSq(Ptr<double> d, int n) { if (!Z_Need(n)) return 0; double s = 0; for (var i = 0; i < n; i++) s += d[i] * d[i]; return s; }
      public double SumUp(Ptr<double> d, int n) { if (!Z_Need(n)) return 0; double s = 0; for (var i = 1; i < n; i++) s += Math.Max(0, d[i - 1] - d[i]); return s; }
      public double SumDn(Ptr<double> d, int n) { if (!Z_Need(n)) return 0; double s = 0; for (var i = 1; i < n; i++) s += Math.Max(0, d[i] - d[i - 1]); return s; }
      public double NumUp(Ptr<double> d, int n, double threshold = 0) { if (!Z_Need(n)) return 0; var c = 0; for (var i = 1; i < n; i++) if (d[i - 1] - d[i] > threshold) c++; return c; }
      public double NumDn(Ptr<double> d, int n, double threshold = 0) { if (!Z_Need(n)) return 0; var c = 0; for (var i = 1; i < n; i++) if (d[i] - d[i - 1] > threshold) c++; return c; }
      public double NumAbove(Ptr<double> d, int n, double threshold) { if (!Z_Need(n)) return 0; var c = 0; for (var i = 0; i < n; i++) if (d[i] > threshold) c++; return c; }
      public double NumRiseFall(Ptr<double> d, int n)
      {
         if (!Z_Need(n)) return 0;
         var c = 1;
         if (d[0] > d[1]) { while (c < n - 1 && d[c] > d[c + 1]) c++; return c; }
         while (c < n - 1 && d[c] < d[c + 1]) c++;
         return -c;
      }
      public int MaxIndex(Ptr<double> d, int n) { if (!Z_Need(n)) return 0; var k = 0; for (var i = 1; i < n; i++) if (d[i] > d[k]) k = i; return k; }
      public int MinIndex(Ptr<double> d, int n) { if (!Z_Need(n)) return 0; var k = 0; for (var i = 1; i < n; i++) if (d[i] < d[k]) k = i; return k; }
      public double MaxVal(Ptr<double> d, int n) => Z_Need(n) ? d[MaxIndex(d, n)] : 0;
      public double MinVal(Ptr<double> d, int n) => Z_Need(n) ? d[MinIndex(d, n)] : 0;
      public double MinMax(Ptr<double> d, int n) { rMin = MinVal(d, n); rMax = MaxVal(d, n); return rMin; }
      /// <summary>highest less lowest of n values, smoothed over the last n bars with an exponential average so that the recent ones weigh more</summary>
      public double Amplitude(Ptr<double> d, int n)
      {
         if (n < 1 || !Z_Need(2 * n)) return 0;
         double e = 0;
         for (var i = n - 1; i >= 0; i--) { var r = MaxVal(d + i, n) - MinVal(d + i, n); e = i == n - 1 ? r : e + 2.0 / (n + 1) * (r - e); }
         return e;
      }
      public double StdDev(Ptr<double> d, int n) => Math.Sqrt(Variance(d, n));
      public double Variance(Ptr<double> d, int n) { if (!Z_Need(n) || n < 1) return 0; double s = 0, q = 0; for (var i = 0; i < n; i++) s += d[i]; s /= n; for (var i = 0; i < n; i++) q += (d[i] - s) * (d[i] - s); return q / n; }
      public double Moment(Ptr<double> d, int n, int kind)
      {
         if (!Z_Need(n) || n < 2) return 0;
         double m = 0, v = 0, s = 0, k = 0;
         for (var i = 0; i < n; i++) m += d[i];
         m /= n;
         rMean = m;
         if (kind == 1) return m;
         for (var i = 0; i < n; i++) v += (d[i] - m) * (d[i] - m);
         v /= kind >= 8 ? n : n - 1;
         switch (kind & 7)
         {
            case 0: return Math.Sqrt(v);
            case 1: return m;
            case 2: return v;
         }
         if (v <= 0) return 0;
         var dev = Math.Sqrt(v);
         for (var i = 0; i < n; i++) { var z = (d[i] - m) / dev; s += z * z * z; k += z * z * z * z; }
         return (kind & 7) == 3 ? s / n : k / n - 3;
      }
      private double[] Z_Sorted(Ptr<double> d, int n) { var a = new double[n]; for (var i = 0; i < n; i++) a[i] = d[i]; Array.Sort(a); return a; }
      public double Median(Ptr<double> d, int n) => Percentile(d, n, 50);
      public double Percentile(Ptr<double> d, int n, double percent)
      {
         if (!Z_Need(n) || n < 1) return 0;
         var a = Z_Sorted(d, n);
         var x = Math.Max(0, Math.Min(100, percent)) / 100 * (n - 1);
         var i = (int)x;
         return i + 1 < n ? a[i] + (x - i) * (a[i + 1] - a[i]) : a[n - 1];
      }
      public double PercentRank(Ptr<double> d, int n, double value) { if (!Z_Need(n)) return 0; var c = 0; for (var i = 0; i < n; i++) if (d[i] <= value) c++; return 100.0 * c / n; }
      public double Correlation(Ptr<double> a, Ptr<double> b, int n)
      {
         if (!Z_Need(n)) return 0;
         double ma = 0, mb = 0, ab = 0, aa = 0, bb = 0;
         for (var i = 0; i < n; i++) { ma += a[i]; mb += b[i]; }
         ma /= n; mb /= n;
         for (var i = 0; i < n; i++) { ab += (a[i] - ma) * (b[i] - mb); aa += (a[i] - ma) * (a[i] - ma); bb += (b[i] - mb) * (b[i] - mb); }
         return aa * bb > 0 ? ab / Math.Sqrt(aa * bb) : 0;
      }
      public double Covariance(Ptr<double> a, Ptr<double> b, int n)
      {
         if (!Z_Need(n)) return 0;
         double ma = 0, mb = 0, ab = 0;
         for (var i = 0; i < n; i++) { ma += a[i]; mb += b[i]; }
         ma /= n; mb /= n;
         for (var i = 0; i < n; i++) ab += (a[i] - ma) * (b[i] - mb);
         return ab / n;
      }
      /// <summary>Rank correlation of the data with a steadily rising series.</summary>
      public double Spearman(Ptr<double> d, int n)
      {
         if (!Z_Need(n) || n < 2) return 0;
         var index = new int[n];
         var key = new double[n];
         for (var i = 0; i < n; i++) { index[i] = i; key[i] = d[n - 1 - i]; }     // oldest first
         Array.Sort(key, index);
         double s = 0;
         for (var r = 0; r < n;)
         {
            var e = r;
            while (e + 1 < n && key[e + 1] == key[r]) e++;
            var rank = (r + e) / 2.0;
            for (var k = r; k <= e; k++) s += (rank - index[k]) * (rank - index[k]);
            r = e + 1;
         }
         return 1 - 6 * s / (n * ((double)n * n - 1));
      }
      public double CTI(Ptr<double> d, int n) => Spearman(d, n);

      private readonly double[] Z_Poly = new double[8];
      /// <summary>The polynomial of the given order (1..7) with the least squares through d[0..n-1] over the offset into the
      /// series; the weight falls or rises evenly by its ratio from the first to the last value (0 and 1: equal weights).
      /// Returns the correlation of the values with the polynomial.</summary>
      public double polyfit(Ptr<double> coeff, Ptr<double> d, int n, int order, double weight = 1)
      {
         if (!Z_Need(n)) return 0;
         order = Math.Max(1, Math.Min(Math.Min(7, n - 1), order));
         int m = order + 1;
         double scale = Math.Max(1, n - 1), mean = 0, all = 0;
         var a = new double[m, m + 1];
         var w = new double[n];
         for (var i = 0; i < n; i++)
         {
            w[i] = weight > 0 && weight != 1 ? Math.Pow(weight, i / scale) : 1;
            mean += w[i] * d[i]; all += w[i];
         }
         mean /= all;
         for (var i = 0; i < n; i++)
         {
            var x = new double[m];
            x[0] = 1;
            for (var k = 1; k < m; k++) x[k] = x[k - 1] * i / scale;
            for (var r = 0; r < m; r++)
            {
               for (var c = 0; c < m; c++) a[r, c] += w[i] * x[r] * x[c];
               a[r, m] += w[i] * x[r] * (d[i] - mean);
            }
         }
         for (var c = 0; c < m; c++)       // Gauss-Jordan with the largest pivot
         {
            var best = c;
            for (var r = c + 1; r < m; r++) if (Math.Abs(a[r, c]) > Math.Abs(a[best, c])) best = r;
            if (Math.Abs(a[best, c]) < 1e-14) return 0;
            for (var k = c; k <= m; k++) (a[c, k], a[best, k]) = (a[best, k], a[c, k]);
            for (var r = 0; r < m; r++)
            {
               if (r == c) continue;
               var f = a[r, c] / a[c, c];
               for (var k = c; k <= m; k++) a[r, k] -= f * a[c, k];
            }
         }
         Array.Clear(Z_Poly, 0, Z_Poly.Length);
         for (var k = 0; k < m; k++) Z_Poly[k] = a[k, m] / a[k, k] / Math.Pow(scale, k);
         Z_Poly[0] += mean;
         if (!coeff.IsNull) for (var k = 0; k < Z_Poly.Length; k++) coeff[k] = Z_Poly[k];
         double rest = 0, total = 0;
         for (var i = 0; i < n; i++)
         {
            var e = d[i] - polynom(default, i);
            rest += w[i] * e * e; total += w[i] * (d[i] - mean) * (d[i] - mean);
         }
         return total > 0 ? Math.Sqrt(Math.Max(0, 1 - rest / total)) : 0;
      }
      public double polynom(Ptr<double> coeff, int offset)
      {
         double y = 0;
         for (var k = Z_Poly.Length - 1; k >= 0; k--) y = y * offset + (coeff.IsNull ? Z_Poly[k] : coeff[k]);
         return y;
      }

      private (double B, double M) Z_Line(Ptr<double> d, int n)
      {
         double sx = 0, sy = 0, sxy = 0, sxx = 0;
         for (var x = 0; x < n; x++) { var y = d[n - 1 - x]; sx += x; sy += y; sxy += x * y; sxx += (double)x * x; }
         var q = n * sxx - sx * sx;
         var m = q == 0 ? 0 : (n * sxy - sx * sy) / q;
         return ((sy - m * sx) / n, m);
      }
      public double LinearReg(Ptr<double> d, int n) { if (!Z_Need(n)) return 0; var (b, m) = Z_Line(d, n); return b + m * (n - 1); }
      public double LinearRegSlope(Ptr<double> d, int n) => Z_Need(n) ? Z_Line(d, n).M : 0;
      public double LinearRegIntercept(Ptr<double> d, int n) => Z_Need(n) ? Z_Line(d, n).B : 0;
      public double LinearRegAngle(Ptr<double> d, int n) => Z_Need(n) ? Math.Atan(Z_Line(d, n).M) * 180 / Math.PI : 0;
      public double LinearRegPredict(Ptr<double> d, int n, int offset) { if (!Z_Need(n)) return 0; var (b, m) = Z_Line(d, n); return b + m * (n - offset - 1); }
      public double TSF(Ptr<double> d, int n) { if (!Z_Need(n)) return 0; var (b, m) = Z_Line(d, n); return b + m * n; }
      public double LSMA(Ptr<double> d, int n, int offset = 0) => LinearRegPredict(d, n, offset);
      public double R2(Ptr<double> d, int n)
      {
         if (!Z_Need(n) || n < 3) return 0;
         double m = 0, res = 0, tot = 0;
         for (var i = 0; i < n; i++) m += d[i];
         m /= n;
         var slope = (d[0] - d[n - 1]) / (n - 1);
         for (var i = 0; i < n; i++) { var line = d[0] - slope * i; res += (d[i] - line) * (d[i] - line); tot += (d[i] - m) * (d[i] - m); }
         return tot > 0 ? 1 - res / tot : 0;
      }
      public double FractalDimension(Ptr<double> d, int n)
      {
         if (!Z_Need(2 * n)) return 0;
         var h = Math.Max(1, n / 2);
         var n1 = (MaxVal(d, h) - MinVal(d, h)) / h;
         var n2 = (MaxVal(d + h, h) - MinVal(d + h, h)) / h;
         var n3 = (MaxVal(d, 2 * h) - MinVal(d, 2 * h)) / (2 * h);
         return n1 + n2 <= 0 || n3 <= 0 ? 1 : (Math.Log(n1 + n2) - Math.Log(n3)) / Math.Log(2);
      }
      public double Hurst(Ptr<double> d, int n)
      {
         var dim = FractalDimension(d, n);
         var s = Z_Series(dim, 2);
         return !Z_Need(2 * n) ? 0 : Math.Max(0, Math.Min(1, 2 - (s[0] + s[1]) / 2));
      }
      /// <summary>Entropy (bit) of the patterns of n binary rises/falls.</summary>
      public double ShannonEntropy(Ptr<double> d, int length, int size)
      {
         if (!Z_Need(length)) return 0;
         size = Math.Max(2, Math.Min(8, size));
         var hist = new int[1 << size];
         var total = 0;
         for (var i = 0; i + size < length; i++)
         {
            var p = 0;
            for (var k = 0; k < size; k++) p = p * 2 + (d[i + k] > d[i + k + 1] ? 1 : 0);
            hist[p]++; total++;
         }
         double e = 0;
         foreach (var c in hist) if (c > 0) { var q = (double)c / total; e -= q * Math.Log2(q); }
         return e;
      }

      // ------------------------------------------------------------------------------------------- normalization
      public double center(double v, int n) { var s = Z_Series(v, 0); return Z_Need(n) ? v - Median(s, n) : 0; }
      private double Z_Quartiles(Ptr<double> s, int n) => Percentile(s, n, 75) - Percentile(s, n, 25);
      public double compress(double v, int n) { var s = Z_Series(v, 0); if (!Z_Need(n)) return 0; var q = Z_Quartiles(s, n); return q > 0 ? 200 * cdf(0.25 * v / q) - 100 : 0; }
      public double scale(double v, int n) { var s = Z_Series(v, 0); if (!Z_Need(n)) return 0; var q = Z_Quartiles(s, n); return q > 0 ? 200 * cdf(0.5 * (v - Median(s, n)) / q) - 100 : 0; }
      public double normalize(double v, int n) { var s = Z_Series(v, 0); if (!Z_Need(n)) return 0; double lo = MinVal(s, n), hi = MaxVal(s, n); return hi > lo ? 200 * (v - lo) / (hi - lo) - 100 : 0; }
      public double Normalize(Ptr<double> d, int n) { if (!Z_Need(n)) return 0; double lo = MinVal(d, n), hi = MaxVal(d, n); return hi > lo ? 2 * (d[0] - lo) / (hi - lo) - 1 : 0; }
      public double zscore(double v, int n) { var s = Z_Series(v, 0); if (!Z_Need(n)) return 0; var q = StdDev(s, n); return q > 0 ? (v - SMA(s, n)) / q : 0; }
      public double Fisher(Ptr<double> d) { if (!Z_Need(1)) return 0; var x = Math.Max(-0.998, Math.Min(0.998, d[0])); return 0.5 * Math.Log((1 + x) / (1 - x)); }
      public double Fisher(Ptr<double> d, int n) => FisherN(d, n);
      public double FisherInv(Ptr<double> d) => Z_Need(1) ? Math.Tanh(d[0]) : 0;
      public double FisherN(Ptr<double> d, int n) { var x = Z_Need(n) ? Normalize(d, n) : 0; var s = Z_Series(x, 1); return Fisher(s); }
      public double MMI(Ptr<double> d, int n)
      {
         if (!Z_Need(n) || n < 2) return 0;
         var m = Median(d, n);
         var c = 0;
         // steps that go on from the side of the median they started at: the newer value is d[i - 1]
         for (var i = 1; i < n; i++)
            if ((d[i] > m && d[i] > d[i - 1]) || (d[i] < m && d[i] < d[i - 1])) c++;
         return 100.0 * c / (n - 1);
      }

      // ------------------------------------------------------------------------------------------- moving averages
      public double SMA(Ptr<double> d, int n) => n > 0 ? Sum(d, n) / n : 0;
      public double WMA(Ptr<double> d, int n) { if (!Z_Need(n)) return 0; double s = 0; for (var i = 0; i < n; i++) s += d[i] * (n - i); return s / (n * (n + 1) / 2.0); }
      public double EMA(Ptr<double> d, int n)
      {
         if (!Z_Need(n + Z_U)) return 0;
         double e = 0;
         for (var i = 0; i < n; i++) e += d[Z_U + i];
         e /= n;
         var a = 2.0 / (n + 1);
         for (var i = Z_U - 1; i >= 0; i--) e += a * (d[i] - e);
         return e;
      }
      public double EMA(double v, int n) { var s = Z_Series(v, 2); if (Z_Is(INITRUN)) return 0; s[0] = s[1] + 2.0 / (n + 1) * (v - s[1]); return s[0]; }
      public double EMA(double v, double alpha) { var s = Z_Series(v, 2); if (Z_Is(INITRUN)) return 0; s[0] = s[1] + alpha * (v - s[1]); return s[0]; }
      private Ptr<double> Z_Map(int n, Func<int, double> f) { var p = new Ptr<double>(n); for (var i = 0; i < n; i++) p.A[i] = f(i); return p; }
      public double DEMA(Ptr<double> d, int n) { if (!Z_Need(2 * (n + Z_U))) return 0; var e = Z_Map(n + Z_U, i => EMA(d + i, n)); return 2 * e[0] - EMA(e, n); }
      public double TEMA(Ptr<double> d, int n)
      {
         if (!Z_Need(3 * (n + Z_U))) return 0;
         var w = n + Z_U;
         var e = Z_Map(2 * w, i => EMA(d + i, n));
         var f = Z_Map(w, i => EMA(e + i, n));
         return 3 * e[0] - 3 * f[0] + EMA(f, n);
      }
      public double Trima(Ptr<double> d, int n) { if (!Z_Need(n)) return 0; double s = 0, w = 0; for (var i = 0; i < n; i++) { var k = Math.Min(i + 1, n - i); s += k * d[i]; w += k; } return s / w; }
      public double HMA(Ptr<double> d, int n)
      {
         var r = Math.Max(1, (int)Math.Sqrt(n));
         if (!Z_Need(n + r)) return 0;
         return WMA(Z_Map(r, i => 2 * WMA(d + i, Math.Max(1, n / 2)) - WMA(d + i, n)), r);
      }
      public double KAMA(Ptr<double> d, int n)
      {
         if (!Z_Need(n + Z_U + 1)) return 0;
         var k = d[Z_U];
         for (var i = Z_U - 1; i >= 0; i--)
         {
            double move = Math.Abs(d[i] - d[i + n]), noise = 0;
            for (var j = 0; j < n; j++) noise += Math.Abs(d[i + j] - d[i + j + 1]);
            var c = (noise > 0 ? move / noise : 1) * (2.0 / 3 - 2.0 / 31) + 2.0 / 31;
            k += c * c * (d[i] - k);
         }
         return k;
      }
      public double ALMA(Ptr<double> d, int n, double sigma = 6, double offset = 0.85)
      {
         if (!Z_Need(n)) return 0;
         double m = offset * (n - 1), s = n / sigma, w = 0, t = 0;
         for (var i = 0; i < n; i++) { var g = Math.Exp(-(i - m) * (i - m) / (2 * s * s)); w += g; t += g * d[n - 1 - i]; }
         return t / w;
      }
      /// <summary>Ehlers and Way's zero lag average: an EMA with the error correction gain that fits the data best.</summary>
      public double ZMA(Ptr<double> d, int n)
      {
         var e = Z_Series(Z_Is(INITRUN) ? 0 : d[0], 2);
         var z = Z_Series(Z_Is(INITRUN) ? 0 : d[0], 2);
         if (!Z_Need(1)) return 0;
         var a = 2.0 / (n + 1);
         e[0] = a * d[0] + (1 - a) * e[1];
         double best = double.MaxValue, value = e[0];
         for (var g = -50; g <= 50; g++)
         {
            var x = a * (e[0] + g / 10.0 * (d[0] - z[1])) + (1 - a) * z[1];
            if (Math.Abs(d[0] - x) < best) { best = Math.Abs(d[0] - x); value = x; }
         }
         return z[0] = value;
      }
      public double MovingAverage(Ptr<double> d, int n, int type)
      {
         switch (type)
         {
            case MAType_SMA: return SMA(d, n);
            case MAType_EMA: return EMA(d, n);
            case MAType_WMA: return WMA(d, n);
            case MAType_DEMA: return DEMA(d, n);
            case MAType_TEMA: return TEMA(d, n);
            case MAType_TRIMA: return Trima(d, n);
            case MAType_KAMA: return KAMA(d, n);
            case MAType_HMA: return HMA(d, n);
            case MAType_Median: return Median(d, n);
            default: throw new ZorroScriptException($"moving average type {type} is not in the shim");
         }
      }
      private int Z_MaNeed(int n, int type) => type == MAType_SMA || type == MAType_WMA || type == MAType_TRIMA || type == MAType_Median ? n : type == MAType_TEMA ? 3 * (n + Z_U) : type == MAType_DEMA ? 2 * (n + Z_U) : n + Z_U + 1;

      // ------------------------------------------------------------------------------------------- indicators on a series
      public double ROC(Ptr<double> d, int n) => Z_Need(n + 1) && d[n] != 0 ? (d[0] / d[n] - 1) * 100 : 0;
      public double ROCP(Ptr<double> d, int n) => Z_Need(n + 1) && d[n] != 0 ? d[0] / d[n] - 1 : 0;
      public double ROCR(Ptr<double> d, int n) => Z_Need(n + 1) && d[n] != 0 ? d[0] / d[n] : 0;
      public double ROCR100(Ptr<double> d, int n) => 100 * ROCR(d, n);
      public double ROCL(Ptr<double> d, int n) => Z_Need(n + 1) && d[n] > 0 && d[0] > 0 ? Math.Log(d[0] / d[n]) : 0;
      public double Mom(Ptr<double> d, int n) => Z_Need(n + 1) ? d[0] - d[n] : 0;
      public double diff(Ptr<double> d) => Z_Need(2) ? d[0] - d[1] : 0;
      public double diff(double v) { var s = Z_Series(v, 2); return Z_Need(2) ? s[0] - s[1] : 0; }
      public double RET(int n) => Z_Need(n + 1) && priceC(n) != 0 ? priceC(0) / priceC(n) - 1 : 0;
      public double DPO(Ptr<double> d, int n) => Z_Need(n + n / 2 + 1) ? d[0] - SMA(d + (n / 2 + 1), n) : 0;
      public double RSI(Ptr<double> d, int n)
      {
         if (!Z_Need(n + Z_U + 1)) return 0;
         double up = 0, dn = 0;
         for (var i = Z_U; i < Z_U + n; i++) { var x = d[i] - d[i + 1]; if (x > 0) up += x; else dn -= x; }
         up /= n; dn /= n;
         for (var i = Z_U - 1; i >= 0; i--)
         {
            var x = d[i] - d[i + 1];
            up = (up * (n - 1) + Math.Max(0, x)) / n;
            dn = (dn * (n - 1) + Math.Max(0, -x)) / n;
         }
         return up + dn > 0 ? 100 * up / (up + dn) : 0;
      }
      public double RSIS(Ptr<double> d, int n)
      {
         if (!Z_Need(n + 1)) return 0;
         double up = 0, dn = 0;
         for (var i = 0; i < n; i++) { var x = d[i] - d[i + 1]; if (x > 0) up += x; else dn -= x; }
         return up + dn > 0 ? 100 * up / (up + dn) : 0;
      }
      public double CMO(Ptr<double> d, int n)
      {
         if (!Z_Need(n + 1)) return 0;
         double up = 0, dn = 0;
         for (var i = 0; i < n; i++) { var x = d[i] - d[i + 1]; if (x > 0) up += x; else dn -= x; }
         return up + dn > 0 ? 100 * (up - dn) / (up + dn) : 0;
      }
      public double MACD(Ptr<double> d, int fast, int slow, int signal)
      {
         rMACD = rMACDSignal = rMACDHist = 0;
         var w = signal + Z_U;
         if (!Z_Need(w + Math.Max(fast, slow) + Z_U)) return 0;
         var m = Z_Map(w, i => EMA(d + i, fast) - EMA(d + i, slow));
         rMACD = m[0];
         rMACDSignal = EMA(m, signal);
         rMACDHist = rMACD - rMACDSignal;
         return rMACD;
      }
      public double MACDFix(Ptr<double> d, int signal) => MACD(d, 12, 26, signal);
      public double BBands(Ptr<double> d, int n, double up = 2, double down = 2, int type = 0)
      {
         rRealUpperBand = rRealMiddleBand = rRealLowerBand = 0;
         if (!Z_Need(Z_MaNeed(n, type))) return 0;
         rRealMiddleBand = MovingAverage(d, n, type);
         var s = StdDev(d, n);
         rRealUpperBand = rRealMiddleBand + up * s;
         rRealLowerBand = rRealMiddleBand - down * s;
         return rRealMiddleBand;
      }
      public double BBOsc(Ptr<double> d, int n, double dev, int type = 0) { BBands(d, n, dev, dev, type); return Z_Need(n) && rRealUpperBand > rRealLowerBand ? 100 * (d[0] - rRealLowerBand) / (rRealUpperBand - rRealLowerBand) : 0; }
      public double FractalHigh(Ptr<double> d, int n) => Z_Need(n) && MaxIndex(d, n) == (n - 1) / 2 ? d[(n - 1) / 2] : 0;
      public double FractalLow(Ptr<double> d, int n) => Z_Need(n) && MinIndex(d, n) == (n - 1) / 2 ? d[(n - 1) / 2] : 0;
      public double ER(Ptr<double> d, int n) { if (!Z_Need(n + 1)) return 0; double s = 0; for (var i = 0; i < n; i++) s += Math.Abs(d[i] - d[i + 1]); return s > 0 ? Math.Abs(d[0] - d[n]) / s : 0; }
      public double ProfitFactor(Ptr<double> d, int n) { if (!Z_Need(n)) return 0; var dn = SumDn(d, n); return dn > 0 ? Math.Min(10, SumUp(d, n) / dn) : 10; }
      public double Sharpe(Ptr<double> d, int n) { if (!Z_Need(n)) return 0; var s = Math.Sqrt(Moment(d, n, 2)); return s > 0 ? Math.Sqrt(252.0 * 1440 / (Z_BarMinutes * Math.Max(1, TimeFrame))) * SMA(d, n) / s : 0; }
      public double Volatility(Ptr<double> d, int n)
      {
         if (!Z_Need(n + 1)) return 0;
         var r = Z_Map(n, i => d[i] > 0 && d[i + 1] > 0 ? Math.Log(d[i] / d[i + 1]) : 0);
         return Math.Sqrt(Moment(r, n, 2) * 252 * MinutesPerDay / (Math.Min(MinutesPerDay, Z_BarMinutes * Math.Max(1, TimeFrame))));
      }

      // ------------------------------------------------------------------------------------------- indicators on the asset
      public double HH(int n, int offset = 0) { if (!Z_Need(n + offset)) return 0; var h = double.MinValue; for (var i = offset; i < offset + n; i++) { var x = priceH(i); if (x > h) { h = x; rMaxIdx = i; } } return h; }
      public double LL(int n, int offset = 0) { if (!Z_Need(n + offset)) return 0; var l = double.MaxValue; for (var i = offset; i < offset + n; i++) { var x = priceL(i); if (x < l) { l = x; rMinIdx = i; } } return l; }
      public double DChannel(int n) { rRealUpperBand = HH(n); rRealLowerBand = LL(n); return rRealUpperBand; }
      public double TrueRange(int offset = 0) => Z_Need(offset + 2) ? Math.Max(priceH(offset), priceC(offset + 1)) - Math.Min(priceL(offset), priceC(offset + 1)) : 0;
      public double MedPrice(int offset = 0) => (priceH(offset) + priceL(offset)) / 2;
      public double TypPrice(int offset = 0) => (priceH(offset) + priceL(offset) + priceC(offset)) / 3;
      public double AvgPrice(int offset = 0) => (priceO(offset) + priceH(offset) + priceL(offset) + priceC(offset)) / 4;
      public double CenterPrice(int offset = 0) => (priceH(offset) + priceL(offset)) / 2;
      public double ATR(int n)
      {
         if (!Z_Need(n + Z_U + 1)) return 0;
         double a = 0;
         for (var i = Z_U; i < Z_U + n; i++) a += TrueRange(i);
         a /= n;
         for (var i = Z_U - 1; i >= 0; i--) a = (a * (n - 1) + TrueRange(i)) / n;
         return a;
      }
      public double ATR(Ptr<double> o, Ptr<double> h, Ptr<double> l, Ptr<double> c, int n)
      {
         if (!Z_Need(n + Z_U + 1)) return 0;
         double Tr(int i) => Math.Max(h[i], c[i + 1]) - Math.Min(l[i], c[i + 1]);
         double a = 0;
         for (var i = Z_U; i < Z_U + n; i++) a += Tr(i);
         a /= n;
         for (var i = Z_U - 1; i >= 0; i--) a = (a * (n - 1) + Tr(i)) / n;
         return a;
      }
      public double ATRS(int n) { if (!Z_Need(n + 1)) return 0; double a = 0; for (var i = 0; i < n; i++) a += TrueRange(i); return a / n; }
      public double NATR(int n) { var a = ATR(n); return Z_Need(1) && priceC(0) != 0 ? 100 * a / priceC(0) : 0; }
      private (double Plus, double Minus, double Adx) Z_Directional(int n, bool adx)
      {
         double p = 0, m = 0, tr = 0;
         var k = (adx ? 2 * n - 1 : n) + Z_U - 1;
         void Raw(int i, out double dp, out double dm, out double t)
         {
            double up = priceH(i) - priceH(i + 1), dn = priceL(i + 1) - priceL(i);
            dp = up > 0 && up > dn ? up : 0;
            dm = dn > 0 && dn > up ? dn : 0;
            t = Math.Max(priceH(i), priceC(i + 1)) - Math.Min(priceL(i), priceC(i + 1));
         }
         for (var j = 0; j < n - 1; j++, k--) { Raw(k, out var a, out var b, out var t); p += a; m += b; tr += t; }
         double Next() { Raw(k--, out var a, out var b, out var t); p += a - p / n; m += b - m / n; tr += t - tr / n; return p + m > 0 ? 100 * Math.Abs(p - m) / (p + m) : 0; }
         double x = 0;
         if (adx)
         {
            for (var j = 0; j < n; j++) x += Next();
            x /= n;
            while (k >= 0) x = (x * (n - 1) + Next()) / n;
         }
         else while (k >= 0) Next();
         return (tr > 0 ? 100 * p / tr : 0, tr > 0 ? 100 * m / tr : 0, x);
      }
      public double ADX(int n) => Z_Need(2 * n + Z_U) ? Z_Directional(n, true).Adx : 0;
      public double PlusDI(int n) => Z_Need(n + Z_U + 1) ? Z_Directional(n, false).Plus : 0;
      public double MinusDI(int n) => Z_Need(n + Z_U + 1) ? Z_Directional(n, false).Minus : 0;
      public double DX(int n) { if (!Z_Need(n + Z_U + 1)) return 0; var (p, m, _) = Z_Directional(n, false); return p + m > 0 ? 100 * Math.Abs(p - m) / (p + m) : 0; }
      public double CCI(int n)
      {
         if (!Z_Need(n)) return 0;
         double m = 0, s = 0;
         for (var i = 0; i < n; i++) m += TypPrice(i);
         m /= n;
         for (var i = 0; i < n; i++) s += Math.Abs(TypPrice(i) - m);
         return s > 0 ? (TypPrice(0) - m) / (0.015 * s / n) : 0;
      }
      public double WillR(int n) { if (!Z_Need(n)) return 0; double h = HH(n), l = LL(n); return h > l ? -100 * (h - priceC(0)) / (h - l) : 0; }
      public double Aroon(int n)
      {
         rAroonUp = rAroonDown = 0;
         if (!Z_Need(n + 1)) return 0;
         HH(n + 1); LL(n + 1);
         rAroonUp = 100.0 * (n - rMaxIdx) / n;
         rAroonDown = 100.0 * (n - rMinIdx) / n;
         return rAroonUp;
      }
      public double AroonOsc(int n) { Aroon(n); return rAroonUp - rAroonDown; }
      private double Z_FastK(int offset, int n) { double h = HH(n, offset), l = LL(n, offset); return h > l ? 100 * (priceC(offset) - l) / (h - l) : 0; }
      public double Stoch(int fastK, int slowK, int slowKType, int slowD, int slowDType)
      {
         rSlowK = rSlowD = 0;
         int a = Z_MaNeed(slowK, slowKType), b = Z_MaNeed(slowD, slowDType);
         if (!Z_Need(fastK + a + b)) return 0;
         var f = Z_Map(a + b, i => Z_FastK(i, fastK));
         var s = Z_Map(b, i => MovingAverage(f + i, slowK, slowKType));
         rSlowK = s[0];
         rSlowD = MovingAverage(s, slowD, slowDType);
         return rSlowK;
      }
      public double StochF(int fastK, int fastD, int type)
      {
         rFastK = rFastD = 0;
         var b = Z_MaNeed(fastD, type);
         if (!Z_Need(fastK + b)) return 0;
         var f = Z_Map(b, i => Z_FastK(i, fastK));
         rFastK = f[0];
         rFastD = MovingAverage(f, fastD, type);
         return rFastK;
      }
      public double UltOsc(int a, int b, int c)
      {
         if (!Z_Need(Math.Max(a, Math.Max(b, c)) + 1)) return 0;
         double Avg(int n) { double bp = 0, tr = 0; for (var i = 0; i < n; i++) { bp += priceC(i) - Math.Min(priceL(i), priceC(i + 1)); tr += TrueRange(i); } return tr > 0 ? bp / tr : 0; }
         return 100 * (4 * Avg(a) + 2 * Avg(b) + Avg(c)) / 7;
      }
      public double SAR(double step, double min, double max)
      {
         // state: stop, extreme, acceleration, direction, bars
         var s = Z_Series(0, -5);
         if (!Z_Need(3)) return 0;
         if (s[4] == 0)
         {
            var up = priceC(0) >= priceC(1);
            s[0] = up ? Math.Min(priceL(0), priceL(1)) : Math.Max(priceH(0), priceH(1));
            s[1] = up ? priceH(0) : priceL(0);
            s[2] = min; s[3] = up ? 1 : -1; s[4] = 1;
            return s[0];
         }
         if (!Z_FrameEnds()) return s[0];
         var x = s[0] + s[2] * (s[1] - s[0]);
         if (s[3] > 0)
         {
            x = Math.Min(x, Math.Min(priceL(1), priceL(2)));
            if (priceL(0) < x) { s[3] = -1; x = s[1]; s[1] = priceL(0); s[2] = min; }
            else if (priceH(0) > s[1]) { s[1] = priceH(0); s[2] = Math.Min(max, s[2] + step); }
         }
         else
         {
            x = Math.Max(x, Math.Max(priceH(1), priceH(2)));
            if (priceH(0) > x) { s[3] = 1; x = s[1]; s[1] = priceH(0); s[2] = min; }
            else if (priceL(0) < s[1]) { s[1] = priceL(0); s[2] = Math.Min(max, s[2] + step); }
         }
         return s[0] = x;
      }
      private double Z_Peaks(Ptr<double> d, int n, bool high)
      {
         rSlope = 0;
         if (!Z_Need(n)) return 0;
         int a = -1, b = -1;
         for (var i = 1; i < n - 1; i++)
         {
            if (high ? !(d[i] > d[i - 1] && d[i] >= d[i + 1]) : !(d[i] < d[i - 1] && d[i] <= d[i + 1])) continue;
            bool Better(int x, int y) => y < 0 || (high ? d[x] > d[y] : d[x] < d[y]);
            if (Better(i, a)) { b = a; a = i; } else if (Better(i, b)) b = i;
         }
         if (a < 0) return 0;
         if (b < 0) return d[a];
         rSlope = (d[a] - d[b]) / (b - a);
         return (d[a] + d[b]) / 2;
      }
      public double Resistance(Ptr<double> d, int n) => Z_Peaks(d, n, true);
      public double Support(Ptr<double> d, int n) => Z_Peaks(d, n, false);

      // ------------------------------------------------------------------------------------------- filters
      /// <summary>A series for a filter's own values; it starts with the given value.</summary>
      private bool Z_Filter(Ptr<double> d, int n, bool fromData, out Ptr<double> f)
      {
         var run = !Z_Is(INITRUN) && !Z_Probing;
         f = Z_Series(run && fromData ? d[0] : 0, 3);
         Z_Need(n);
         return run;
      }
      public double LowPass(Ptr<double> d, int period)
      {
         if (!Z_Filter(d, 3, true, out var f)) return 0;
         var a = 2.0 / (1 + period);
         return f[0] = (a - a * a / 4) * d[0] + a * a / 2 * d[1] - (a - 0.75 * a * a) * d[2] + 2 * (1 - a) * f[1] - (1 - a) * (1 - a) * f[2];
      }
      /// <summary>With a buffer of 5: its first three elements are the filter's values, the others the last two inputs.</summary>
      public double LowPass(Ptr<double> buffer, double value, int period)
      {
         if (Z_Is(INITRUN) || Z_Probing) return 0;
         if (buffer.IsNull) return LowPass(Z_Series(value, 3), period);
         if (buffer[0] == 0 && buffer[1] == 0 && buffer[3] == 0) for (var i = 0; i < 5; i++) buffer[i] = value;
         var a = 2.0 / (1 + period);
         buffer[2] = buffer[1];
         buffer[1] = buffer[0];
         buffer[0] = (a - a * a / 4) * value + a * a / 2 * buffer[3] - (a - 0.75 * a * a) * buffer[4] + 2 * (1 - a) * buffer[1] - (1 - a) * (1 - a) * buffer[2];
         buffer[4] = buffer[3];
         buffer[3] = value;
         return buffer[0];
      }
      public double HighPass(Ptr<double> d, int period)
      {
         if (!Z_Filter(d, 7, false, out var f)) return 0;
         var a = 2.0 / (1 + period);
         return f[0] = (1 - a / 2) * (1 - a / 2) * (d[0] - 2 * d[1] + d[2]) + 2 * (1 - a) * f[1] - (1 - a) * (1 - a) * f[2];
      }
      private static double Z_PoleAlpha(double period, double k) { var w = k * 2 * Math.PI / period; return (Math.Cos(w) + Math.Sin(w) - 1) / Math.Cos(w); }
      public double HighPass1(Ptr<double> d, int period)
      {
         if (!Z_Filter(d, 8, false, out var f)) return 0;
         var a = Z_PoleAlpha(period, 1);
         return f[0] = (1 - a / 2) * (d[0] - d[1]) + (1 - a) * f[1];
      }
      public double HighPass2(Ptr<double> d, int period)
      {
         if (!Z_Filter(d, 3, false, out var f)) return 0;
         var a = Z_PoleAlpha(period, 0.707);
         return f[0] = (1 - a / 2) * (1 - a / 2) * (d[0] - 2 * d[1] + d[2]) + 2 * (1 - a) * f[1] - (1 - a) * (1 - a) * f[2];
      }
      public double HighPass3(Ptr<double> d, int period)
      {
         if (!Z_Filter(d, 3, false, out var f)) return 0;
         var e = Math.Exp(-1.414 * Math.PI / period);
         double c2 = 2 * e * Math.Cos(1.414 * Math.PI / period), c3 = -e * e;
         return f[0] = (1 + c2 - c3) / 4 * (d[0] - 2 * d[1] + d[2]) + c2 * f[1] + c3 * f[2];
      }
      public double BandPass(Ptr<double> d, int period, double delta)
      {
         if (!Z_Filter(d, 3, false, out var f)) return 0;
         double beta = Math.Cos(2 * Math.PI / period), gamma = 1 / Math.Cos(4 * Math.PI * delta / period);
         var a = gamma - Math.Sqrt(gamma * gamma - 1);
         return f[0] = 0.5 * (1 - a) * (d[0] - d[2]) + beta * (1 + a) * f[1] - a * f[2];
      }
      public double Smooth(Ptr<double> d, int period)
      {
         if (!Z_Filter(d, 2, true, out var f)) return 0;
         var e = Math.Exp(-1.414 * Math.PI / period);
         double c2 = 2 * e * Math.Cos(1.414 * Math.PI / period), c3 = -e * e;
         return f[0] = (1 - c2 - c3) * (d[0] + d[1]) / 2 + c2 * f[1] + c3 * f[2];
      }
      public double Butterworth(Ptr<double> d, int period)
      {
         var run = !Z_Is(INITRUN) && !Z_Probing;
         var f = Z_Series(run ? d[0] : 0, 4);
         if (!run) return 0;
         var a = Math.Exp(-Math.PI / period);
         double b = 2 * a * Math.Cos(1.738 * Math.PI / period), c = a * a;
         double k2 = b + c, k3 = -(c + b * c), k4 = c * c;
         return f[0] = (1 - k2 - k3 - k4) * d[0] + k2 * f[1] + k3 * f[2] + k4 * f[3];
      }
      public double Laguerre(Ptr<double> d, double alpha)
      {
         var run = !Z_Is(INITRUN) && !Z_Probing;
         var v = run ? d[0] : 0;
         Ptr<double> l0 = Z_Series(v, 2), l1 = Z_Series(v, 2), l2 = Z_Series(v, 2), l3 = Z_Series(v, 2);
         if (!run) return 0;
         if (alpha > 1) alpha = 2.0 / (alpha + 1);
         var g = 1 - alpha;
         l0[0] = alpha * v + g * l0[1];
         l1[0] = -g * l0[0] + l0[1] + g * l1[1];
         l2[0] = -g * l1[0] + l1[1] + g * l2[1];
         l3[0] = -g * l2[0] + l2[1] + g * l3[1];
         return (l0[0] + 2 * l1[0] + 2 * l2[0] + l3[0]) / 6;
      }
      public double Roof(Ptr<double> d, int low, int high) => Smooth(Z_Series(HighPass2(d, high), 2), low);
      public double Decycle(Ptr<double> d, int period) { var h = HighPass2(d, period); return Z_Need(3) ? d[0] - h : 0; }
      public double AGC(Ptr<double> d, double alpha)
      {
         var run = !Z_Is(INITRUN) && !Z_Probing;
         var f = Z_Series(run ? Math.Abs(d[0]) : 0, 2);
         if (!run) return 0;
         if (alpha > 1) alpha = Math.Pow(10, -1.5 / 20 / alpha);     // time for 1.5 dB
         f[0] = Math.Max(Math.Abs(d[0]), f[1] * alpha);
         return f[0] > 0 ? d[0] / f[0] : 0;
      }
      /// <summary>[PREDICT] The bar offset (0 = the next bar, -n = none) at which the regression line of the last n values, or
      /// with PARABOLIC the parabola, crosses zero upwards (CROSSOVER) or turns (PEAK, VALLEY). The threshold is the smallest
      /// movement per bar, larger for a loose fit: divided by the correlation of the line with the data.</summary>
      public int predict(int type, Ptr<double> d, int n, double threshold = 0)
      {
         var turn = (type & (int)(PEAK | VALLEY)) != 0;
         if (!Z_Need(n + 1) || n < 3) return -n;
         var y = new double[n];
         for (var i = 0; i < n; i++) y[i] = !turn ? d[i] : (type & (int)PEAK) != 0 ? d[i + 1] - d[i] : d[i] - d[i + 1];
         double sx = 0, sy = 0, sxx = 0, sxy = 0, syy = 0, sx3 = 0, sx4 = 0, sx2y = 0;
         for (var i = 0; i < n; i++)
         {
            double x = -i;
            sx += x; sy += y[i]; sxx += x * x; sxy += x * y[i]; syy += y[i] * y[i];
            sx3 += x * x * x; sx4 += x * x * x * x; sx2y += x * x * y[i];
         }
         double vx = n * sxx - sx * sx, vy = n * syy - sy * sy, slope = (n * sxy - sx * sy) / vx, now = (sy - slope * sx) / n, curve = 0;
         var fit = vy > 0 ? Math.Abs(n * sxy - sx * sy) / Math.Sqrt(vx * vy) : 0;
         if ((type & PARABOLIC) != 0)
         {
            // normal equations of now + slope x + curve x^2
            double a = n * sxx - sx * sx, b = n * sx3 - sx * sxx, c = n * sx4 - sxx * sxx, p = n * sxy - sx * sy, q = n * sx2y - sxx * sy;
            var det = a * c - b * b;
            if (det != 0) { slope = (p * c - q * b) / det; curve = (a * q - b * p) / det; now = (sy - slope * sx - curve * sxx) / n; }
         }
         if (now >= 0 || fit <= 0) return -n;
         for (var k = 1; k <= n; k++)
         {
            if (now + slope * k + curve * k * k < 0) continue;
            rMomentum = slope + curve * (2 * k - 1);
            return rMomentum > 0 && rMomentum >= threshold / fit ? 1 - k : -n;
         }
         return -n;
      }

      /// <summary>State of Ehlers' correlation cycle: the angle of the correlation with a cosine and a negative sine of the
      /// period, not allowed to turn back; 1 / -1 while it moves by less than the threshold (degrees) a bar.</summary>
      public double CCYState(Ptr<double> d, int n, double threshold)
      {
         var run = !Z_Is(INITRUN) && !Z_Probing;
         var a = Z_Series(0, 2);
         if (!Z_Need(n) || !run) return 0;
         double With(Func<double, double> curve)
         {
            double x = 0, y = 0, xx = 0, xy = 0, yy = 0;
            for (var i = 0; i < n; i++) { var c = curve(2 * Math.PI * i / n); x += d[i]; y += c; xx += d[i] * d[i]; xy += d[i] * c; yy += c * c; }
            double vx = n * xx - x * x, vy = n * yy - y * y;
            return vx > 0 && vy > 0 ? (n * xy - x * y) / Math.Sqrt(vx * vy) : 0;
         }
         double re = With(Math.Cos), im = With(v => -Math.Sin(v));
         if (im != 0) a[0] = 90 + 180 / Math.PI * Math.Atan(re / im);
         if (im > 0) a[0] -= 180;
         if (a[1] - a[0] < 270 && a[0] < a[1]) a[0] = a[1];
         return Math.Abs(a[0] - a[1]) < threshold ? a[0] < 0 ? -1 : 1 : 0;
      }

      // candle patterns, 100 bullish, -100 bearish, 0 none; "short" and "near" are measured on the ten (five) candles before
      private double Z_AvgRange(int n) { double s = 0; for (var i = 1; i <= n; i++) s += priceH(i) - priceL(i); return s / n; }
      private double Z_AvgBody(int n) { double s = 0; for (var i = 1; i <= n; i++) s += Math.Abs(priceC(i) - priceO(i)); return s / n; }
      public int CDLEngulfing()
      {
         if (!Z_Need(2)) return 0;
         double o = priceO(0), c = priceC(0), o1 = priceO(1), c1 = priceC(1);
         return c > o && c1 < o1 && c > o1 && o < c1 ? 100 : c < o && c1 > o1 && o > c1 && c < o1 ? -100 : 0;
      }
      public int CDLDoji() => Z_Need(11) && Math.Abs(priceC(0) - priceO(0)) <= 0.1 * Z_AvgRange(10) ? 100 : 0;
      public int CDLHammer()
      {
         if (!Z_Need(11)) return 0;
         double o = priceO(0), c = priceC(0), body = Math.Abs(c - o), low = Math.Min(o, c), high = Math.Max(o, c);
         return body < Z_AvgBody(10) && low - priceL(0) > body && priceH(0) - high < 0.1 * Z_AvgRange(10) && low <= priceL(1) + 0.2 * Z_AvgRange(5) ? 100 : 0;
      }
      public int CDLShootingStar()
      {
         if (!Z_Need(11)) return 0;
         double o = priceO(0), c = priceC(0), body = Math.Abs(c - o), low = Math.Min(o, c), high = Math.Max(o, c);
         return body < Z_AvgBody(10) && priceH(0) - high > body && low - priceL(0) < 0.1 * Z_AvgRange(10) && low > Math.Max(priceO(1), priceC(1)) ? -100 : 0;
      }

      public double StochEhlers(Ptr<double> d, int n, int low, int high)
      {
         var r = Z_Series(Roof(d, low, high), n);
         var run = !Z_Is(INITRUN) && !Z_Probing;
         double x = 0;
         if (Z_Need(n)) { double lo = MinVal(r, n), hi = MaxVal(r, n); x = hi > lo ? (r[0] - lo) / (hi - lo) : 0; }
         var s = Smooth(Z_Series(x, 2), low);
         return run ? s : 0;
      }
      public double UO(Ptr<double> d, int cutoff)
      {
         var run = !Z_Is(INITRUN) && !Z_Probing;
         var w = Z_Series(run ? (d[0] - d[2]) / 2 : 0, 2);
         return AGC(Z_Series(Smooth(w, cutoff), 1), 0.991);
      }
      public double FIR3(Ptr<double> d) => Z_Need(3) ? (d[0] + 2 * d[1] + d[2]) / 4 : 0;
      public double FIR4(Ptr<double> d) => Z_Need(4) ? (d[0] + 2 * d[1] + 2 * d[2] + d[3]) / 6 : 0;
      public double FIR6(Ptr<double> d) => Z_Need(6) ? (d[0] + 2 * d[1] + 3 * d[2] + 3 * d[3] + 2 * d[4] + d[5]) / 12 : 0;

      /// <summary>Ehlers' dominant cycle: phase change of the cycle component (his Hilbert transformer on the highpass
      /// filtered data), median of five, smoothed. [EHLERS-CYCLE] The platform's own filter constants are not published.</summary>
      public double DominantPeriod(Ptr<double> d, int period)
      {
         var run = !Z_Is(INITRUN) && !Z_Probing;
         var c = Z_Series(HighPass(d, period), 7);
         Ptr<double> q = Z_Series(0, 2), i = Z_Series(0, 2), p = Z_Series(0, 5), inst = Z_Series(period, 2), dc = Z_Series(period, 2);
         Z_Need(100);
         if (!run) return 0;
         q[0] = (0.0962 * c[0] + 0.5769 * c[2] - 0.5769 * c[4] - 0.0962 * c[6]) * (0.5 + 0.08 * inst[1]);
         i[0] = c[3];
         var delta = q[0] != 0 && q[1] != 0 ? (i[0] / q[0] - i[1] / q[1]) / (1 + i[0] * i[1] / (q[0] * q[1])) : 0;
         p[0] = Math.Max(0.1, Math.Min(1.1, double.IsNaN(delta) ? 0.1 : delta));
         var m = new[] { p[0], p[1], p[2], p[3], p[4] };
         Array.Sort(m);
         var cycle = m[2] == 0 ? 15 : 2 * Math.PI / m[2] + 0.5;
         inst[0] = 0.33 * cycle + 0.67 * inst[1];
         dc[0] = 0.15 * inst[0] + 0.85 * dc[1];
         return rDominantPeriod = Math.Max(10, Math.Min(60, dc[0]));
      }
      public double DominantPhase(Ptr<double> d, int period)
      {
         var n = (int)Math.Round(DominantPeriod(d, period));
         var c = Z_Series(HighPass(d, period), 61);
         if (Z_Is(INITRUN) || Z_Probing) return 0;
         double re = 0, im = 0;
         for (var k = 0; k < n; k++) { re += Math.Sin(2 * Math.PI * k / n) * c[k]; im += Math.Cos(2 * Math.PI * k / n) * c[k]; }
         var ph = Math.Abs(im) > 1e-12 ? Math.Atan(re / im) : Math.PI / 2 * Math.Sign(re);
         ph += Math.PI / 2;
         if (im < 0) ph += Math.PI;
         return rDominantPhase = (ph % (2 * Math.PI) + 2 * Math.PI) % (2 * Math.PI);
      }
   }
}
