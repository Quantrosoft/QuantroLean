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
using System.Linq;

namespace QuantroLean.Pine.Runtime
{
    /// <summary>
    /// Eigenvalues and eigenvectors of a square matrix of finite numbers, with the classic algorithms of EISPACK (public
    /// domain). A symmetric matrix is made tridiagonal by Householder reflections and solved by the implicit QL method
    /// (imtql2); of the textbook methods tried this one gives TradingView's results to the last digit and with their signs
    /// (measured, Tealstreet/tealscript-oracle, 30.12.2026: a 32x32 matrix and the vectors of two small ones; tred2 with
    /// tql2 misses the last digits). Any other matrix goes through the Hessenberg and the real Schur form (orthes, hqr2),
    /// with the public domain implementation of NIST's JAMA as the model.
    /// </summary>
    internal static class EigenSolver
    {
        private const double Epsilon = 1.0 / (1L << 53);

        /// <summary>Equal to its transpose up to rounding.</summary>
        public static bool IsSymmetric(double[][] a)
        {
            double tolerance = 5 * a.Length * a.Length * Epsilon;
            for (int r = 0; r < a.Length; r++)
                for (int c = r + 1; c < a.Length; c++)
                    if (Math.Abs(a[r][c] - a[c][r]) > Math.Max(Math.Abs(a[r][c]), Math.Abs(a[c][r])) * tolerance)
                        return false;
            return true;
        }

        /// <summary>The eigenvalues in the order of the QL method and the matrix whose columns are their vectors.</summary>
        public static (double[] values, double[][] vectors) Symmetric(double[][] matrix)
        {
            int n = matrix.Length;
            var a = matrix.Select(r => (double[])r.Clone()).ToArray();
            var d = new double[n];
            var e = new double[n];
            var z = Tridiagonal(a, d, e);
            for (int j = 0; j < n; j++)
                for (int round = 0; ; round++)
                {
                    int m = j;
                    while (m < n - 1 && Math.Abs(e[m]) + (Math.Abs(d[m]) + Math.Abs(d[m + 1])) != Math.Abs(d[m]) + Math.Abs(d[m + 1]))
                        m++;
                    if (m == j)
                        break;
                    if (round == 300)
                        throw new PineNotSupportedException("the eigenvalues of a matrix whose calculation does not converge");
                    ShiftedSweep(d, e, z, j, m);
                }
            return (d, z);
        }

        /// <summary>One QL step with the implicit Wilkinson shift on the block j..m.</summary>
        private static void ShiftedSweep(double[] d, double[] e, double[][] z, int j, int m)
        {
            double q = (d[j + 1] - d[j]) / (2 * e[j]);
            double t = Math.Sqrt(1 + q * q);
            q = d[m] - d[j] + e[j] / (q < 0 ? q - t : q + t);
            double u = 0, sin = 1, cos = 1;
            for (int i = m - 1; i >= j; i--)
            {
                double p = sin * e[i], h = cos * e[i];
                if (Math.Abs(p) >= Math.Abs(q))
                {
                    double ratio = q / p, root = Math.Sqrt(ratio * ratio + 1);
                    e[i + 1] = p * root;
                    sin = 1 / root;
                    cos = ratio * sin;
                }
                else
                {
                    double ratio = p / q, root = Math.Sqrt(ratio * ratio + 1);
                    e[i + 1] = q * root;
                    cos = 1 / root;
                    sin = ratio * cos;
                }
                if (e[i + 1] == 0)
                {
                    d[i + 1] -= u;
                    e[m] = 0;
                    return;
                }
                q = d[i + 1] - u;
                t = (d[i] - q) * sin + 2 * cos * h;
                u = sin * t;
                d[i + 1] = q + u;
                q = cos * t - h;
                foreach (var row in z)
                    (row[i], row[i + 1]) = (cos * row[i] - sin * row[i + 1], sin * row[i] + cos * row[i + 1]);
            }
            d[j] -= u;
            e[j] = q;
            e[m] = 0;
        }

        /// <summary>Householder reflections of the rows, from the first one on: the diagonal in d, the entries beside it
        /// in e, and the product of the reflections.</summary>
        private static double[][] Tridiagonal(double[][] a, double[] d, double[] e)
        {
            int n = a.Length;
            for (int k = 0; k < n - 1; k++)
            {
                var h = a[k];
                d[k] = h[k];
                double square = 0;
                for (int j = k + 1; j < n; j++)
                    square += h[j] * h[j];
                e[k] = h[k + 1] > 0 ? -Math.Sqrt(square) : Math.Sqrt(square);
                if (e[k] == 0)
                    continue;
                h[k + 1] -= e[k];
                double beta = -1 / (e[k] * h[k + 1]), gamma = 0;
                var p = new double[n];
                for (int i = k + 1; i < n; i++)
                {
                    double sum = a[i][i] * h[i];
                    for (int j = i + 1; j < n; j++)
                    {
                        sum += a[i][j] * h[j];
                        p[j] += a[i][j] * h[i];
                    }
                    p[i] = beta * (p[i] + sum);
                }
                for (int i = k + 1; i < n; i++)
                    gamma += p[i] * h[i];
                gamma *= beta / 2;
                for (int i = k + 1; i < n; i++)
                    p[i] -= gamma * h[i];
                for (int i = k + 1; i < n; i++)
                    for (int j = i; j < n; j++)
                        a[i][j] -= h[i] * p[j] + p[i] * h[j];
            }
            if (n > 0)
                d[n - 1] = a[n - 1][n - 1];
            var q = new double[n][];
            for (int i = 0; i < n; i++)
            {
                q[i] = new double[n];
                q[i][i] = 1;
            }
            for (int k = n - 1; k >= 1; k--)
            {
                var h = a[k - 1];
                if (h[k] == 0)
                    continue;
                double beta = 1 / e[k - 1], scale = 1 / (e[k - 1] * h[k]);
                q[k][k] = 1 + beta * h[k];
                for (int i = k + 1; i < n; i++)
                    q[i][k] = beta * h[i];
                for (int j = k + 1; j < n; j++)
                {
                    double sum = 0;
                    for (int i = k + 1; i < n; i++)
                        sum += q[i][j] * h[i];
                    sum *= scale;
                    q[k][j] = sum * h[k];
                    for (int i = k + 1; i < n; i++)
                        q[i][j] += sum * h[i];
                }
            }
            return q;
        }

        /// <summary>Of a matrix that is not symmetric: the real parts of the eigenvalues in the order of the Schur form, and
        /// the matrix whose columns are the vectors (of a complex pair its real and imaginary part).</summary>
        public static (double[] values, double[][] vectors) General(double[][] matrix)
        {
            int n = matrix.Length;
            var h = matrix.Select(r => (double[])r.Clone()).ToArray();
            var v = Hessenberg(h);
            var d = new double[n];
            var e = new double[n];
            Schur(h, v, d, e);
            Vectors(h, v, d, e);
            return (d, v);
        }

        private static double[][] Hessenberg(double[][] h)
        {
            int n = h.Length, high = n - 1;
            var ort = new double[n];
            for (int m = 1; m <= high - 1; m++)
            {
                double scale = 0;
                for (int i = m; i <= high; i++)
                    scale += Math.Abs(h[i][m - 1]);
                if (scale == 0)
                    continue;
                double sum = 0;
                for (int i = high; i >= m; i--)
                {
                    ort[i] = h[i][m - 1] / scale;
                    sum += ort[i] * ort[i];
                }
                double g = ort[m] > 0 ? -Math.Sqrt(sum) : Math.Sqrt(sum);
                sum -= ort[m] * g;
                ort[m] -= g;
                for (int j = m; j < n; j++)
                {
                    double f = 0;
                    for (int i = high; i >= m; i--)
                        f += ort[i] * h[i][j];
                    f /= sum;
                    for (int i = m; i <= high; i++)
                        h[i][j] -= f * ort[i];
                }
                for (int i = 0; i <= high; i++)
                {
                    double f = 0;
                    for (int j = high; j >= m; j--)
                        f += ort[j] * h[i][j];
                    f /= sum;
                    for (int j = m; j <= high; j++)
                        h[i][j] -= f * ort[j];
                }
                ort[m] = scale * ort[m];
                h[m][m - 1] = scale * g;
            }
            var v = new double[n][];
            for (int i = 0; i < n; i++)
            {
                v[i] = new double[n];
                v[i][i] = 1;
            }
            for (int m = high - 1; m >= 1; m--)
            {
                if (h[m][m - 1] == 0)
                    continue;
                for (int i = m + 1; i <= high; i++)
                    ort[i] = h[i][m - 1];
                for (int j = m; j <= high; j++)
                {
                    double g = 0;
                    for (int i = m; i <= high; i++)
                        g += ort[i] * v[i][j];
                    g = g / ort[m] / h[m][m - 1];
                    for (int i = m; i <= high; i++)
                        v[i][j] += g * ort[i];
                }
            }
            for (int r = 2; r < n; r++)    // what the reflections left there
                for (int c = 0; c < r - 1; c++)
                    h[r][c] = 0;
            return v;
        }

        private static void Schur(double[][] h, double[][] v, double[] d, double[] e)
        {
            int size = h.Length, n = size - 1, rounds = 0;
            double shift = 0, p = 0, q = 0, r = 0, s = 0, z = 0, norm = 0;
            for (int i = 0; i < size; i++)
                for (int j = Math.Max(i - 1, 0); j < size; j++)
                    norm += Math.Abs(h[i][j]);
            while (n >= 0)
            {
                int l = n;
                for (; l > 0; l--)
                {
                    s = Math.Abs(h[l - 1][l - 1]) + Math.Abs(h[l][l]);
                    if (s == 0)
                        s = norm;
                    if (Math.Abs(h[l][l - 1]) < Epsilon * s)
                        break;
                }
                if (l == n)
                {
                    h[n][n] += shift;
                    n--;
                    rounds = 0;
                    continue;
                }
                double w = h[n][n - 1] * h[n - 1][n], x, y;
                if (l == n - 1)
                {
                    p = (h[n - 1][n - 1] - h[n][n]) / 2;
                    q = p * p + w;
                    z = Math.Sqrt(Math.Abs(q));
                    h[n][n] += shift;
                    h[n - 1][n - 1] += shift;
                    if (q >= 0)
                    {
                        z = p >= 0 ? p + z : p - z;
                        x = h[n][n - 1];
                        s = Math.Abs(x) + Math.Abs(z);
                        p = x / s;
                        q = z / s;
                        r = Math.Sqrt(p * p + q * q);
                        p /= r;
                        q /= r;
                        for (int j = n - 1; j < size; j++)
                        {
                            z = h[n - 1][j];
                            h[n - 1][j] = q * z + p * h[n][j];
                            h[n][j] = q * h[n][j] - p * z;
                        }
                        for (int i = 0; i <= n; i++)
                        {
                            z = h[i][n - 1];
                            h[i][n - 1] = q * z + p * h[i][n];
                            h[i][n] = q * h[i][n] - p * z;
                        }
                        for (int i = 0; i < size; i++)
                        {
                            z = v[i][n - 1];
                            v[i][n - 1] = q * z + p * v[i][n];
                            v[i][n] = q * v[i][n] - p * z;
                        }
                    }
                    n -= 2;
                    rounds = 0;
                    continue;
                }
                x = h[n][n];
                y = h[n - 1][n - 1];
                if (rounds == 10)
                {
                    shift += x;
                    for (int i = 0; i <= n; i++)
                        h[i][i] -= x;
                    s = Math.Abs(h[n][n - 1]) + Math.Abs(h[n - 1][n - 2]);
                    x = y = 0.75 * s;
                    w = -0.4375 * s * s;
                }
                if (rounds == 30)
                {
                    s = (y - x) / 2;
                    s = s * s + w;
                    if (s > 0)
                    {
                        s = y < x ? -Math.Sqrt(s) : Math.Sqrt(s);
                        s = x - w / ((y - x) / 2 + s);
                        for (int i = 0; i <= n; i++)
                            h[i][i] -= s;
                        shift += s;
                        x = y = w = 0.964;
                    }
                }
                if (++rounds == 1000)
                    throw new PineNotSupportedException("the eigenvalues of a matrix whose calculation does not converge");
                int m = n - 2;
                for (; m >= l; m--)
                {
                    z = h[m][m];
                    r = x - z;
                    s = y - z;
                    p = (r * s - w) / h[m + 1][m] + h[m][m + 1];
                    q = h[m + 1][m + 1] - z - r - s;
                    r = h[m + 2][m + 1];
                    if (m == l || Math.Abs(h[m][m - 1]) * (Math.Abs(q) + Math.Abs(r))
                        < Epsilon * (Math.Abs(p) * (Math.Abs(h[m - 1][m - 1]) + Math.Abs(z) + Math.Abs(h[m + 1][m + 1]))))
                        break;
                }
                for (int k = m; k <= n - 1; k++)
                {
                    bool last = k == n - 1;
                    if (k != m)
                    {
                        p = h[k][k - 1];
                        q = h[k + 1][k - 1];
                        r = last ? 0 : h[k + 2][k - 1];
                        x = Math.Abs(p) + Math.Abs(q) + Math.Abs(r);
                        if (x <= Epsilon)
                            continue;
                        p /= x;
                        q /= x;
                        r /= x;
                    }
                    s = Math.Sqrt(p * p + q * q + r * r);
                    if (p < 0)
                        s = -s;
                    if (s == 0)
                        continue;
                    if (k != m)
                        h[k][k - 1] = -s * x;
                    else if (l != m)
                        h[k][k - 1] = -h[k][k - 1];
                    p += s;
                    x = p / s;
                    y = q / s;
                    z = r / s;
                    q /= p;
                    r /= p;
                    for (int j = k; j < size; j++)
                    {
                        p = h[k][j] + q * h[k + 1][j];
                        if (!last)
                        {
                            p += r * h[k + 2][j];
                            h[k + 2][j] -= p * z;
                        }
                        h[k][j] -= p * x;
                        h[k + 1][j] -= p * y;
                    }
                    foreach (var (rows, count) in new[] { (h, Math.Min(n, k + 3) + 1), (v, size) })
                        for (int i = 0; i < count; i++)
                        {
                            p = x * rows[i][k] + y * rows[i][k + 1];
                            if (!last)
                            {
                                p += z * rows[i][k + 2];
                                rows[i][k + 2] -= p * r;
                            }
                            rows[i][k] -= p;
                            rows[i][k + 1] -= p * q;
                        }
                }
                for (int i = m + 2; i <= n; i++)
                {
                    h[i][i - 2] = 0;
                    if (i > m + 2)
                        h[i][i - 3] = 0;
                }
            }
            for (int i = 0; i < size; i++)
                if (i == size - 1 || Math.Abs(h[i + 1][i]) <= 1e-12)
                    d[i] = h[i][i];
                else
                {
                    p = 0.5 * (h[i][i] - h[i + 1][i + 1]);
                    d[i] = d[i + 1] = h[i + 1][i + 1] + p;
                    e[i] = Math.Sqrt(Math.Abs(p * p + h[i + 1][i] * h[i][i + 1]));
                    e[i + 1] = -e[i];
                    i++;
                }
        }

        /// <summary>The vectors from the Schur form, by substitution from the last row; the two columns of a complex pair hold
        /// the real and the imaginary part of its vector.</summary>
        private static void Vectors(double[][] h, double[][] v, double[] d, double[] e)
        {
            int size = h.Length;
            double norm = 0;
            for (int i = 0; i < size; i++)
                for (int j = Math.Max(i - 1, 0); j < size; j++)
                    norm += Math.Abs(h[i][j]);
            if (norm == 0)
                return;
            for (int n = size - 1; n >= 0; n--)
            {
                if (e[n] == 0)
                    RealVector(h, d, e, n, norm);
                else if (e[n] < 0)    // the second of a pair
                    ComplexVector(h, d, e, n, norm);
            }
            for (int j = size - 1; j >= 0; j--)
                for (int i = 0; i < size; i++)
                {
                    double z = 0;
                    for (int k = 0; k <= j; k++)
                        z += v[i][k] * h[k][j];
                    v[i][j] = z;
                }
        }

        private static void RealVector(double[][] h, double[] d, double[] e, int n, double norm)
        {
            double p = d[n], z = 0, s = 0;
            int solved = n;    // the first row whose element is known
            h[n][n] = 1;
            for (int i = n - 1; i >= 0; i--)
            {
                double w = h[i][i] - p, r = 0;
                for (int j = solved; j <= n; j++)
                    r += h[i][j] * h[j][n];
                if (e[i] < 0)    // the second row of a pair is solved with the first one
                {
                    z = w;
                    s = r;
                    continue;
                }
                solved = i;
                if (e[i] == 0)
                    h[i][n] = w != 0 ? -r / w : -r / (Epsilon * norm);
                else
                {
                    double x = h[i][i + 1], y = h[i + 1][i];
                    double u = (x * s - z * r) / ((d[i] - p) * (d[i] - p) + e[i] * e[i]);
                    h[i][n] = u;
                    h[i + 1][n] = Math.Abs(x) > Math.Abs(z) ? (-r - w * u) / x : (-s - y * u) / z;
                }
                double t = Math.Abs(h[i][n]);
                if (Epsilon * t * t > 1)
                    for (int j = i; j <= n; j++)
                        h[j][n] /= t;
            }
        }

        private static void ComplexVector(double[][] h, double[] d, double[] e, int n, double norm)
        {
            double p = d[n], q = e[n], z = 0, r = 0, s = 0;
            int m = n - 1, solved = m;
            if (Math.Abs(h[n][m]) > Math.Abs(h[m][n]))
            {
                h[m][m] = q / h[n][m];
                h[m][n] = -(h[n][n] - p) / h[n][m];
            }
            else
                (h[m][m], h[m][n]) = Quotient(0, -h[m][n], h[m][m] - p, q);
            h[n][m] = 0;
            h[n][n] = 1;
            for (int i = n - 2; i >= 0; i--)
            {
                double ra = 0, sa = 0, w = h[i][i] - p;
                for (int j = solved; j <= n; j++)
                {
                    ra += h[i][j] * h[j][m];
                    sa += h[i][j] * h[j][n];
                }
                if (e[i] < 0)
                {
                    (z, r, s) = (w, ra, sa);
                    continue;
                }
                solved = i;
                if (e[i] == 0)
                    (h[i][m], h[i][n]) = Quotient(-ra, -sa, w, q);
                else
                {
                    double x = h[i][i + 1], y = h[i + 1][i];
                    double vr = (d[i] - p) * (d[i] - p) + e[i] * e[i] - q * q, vi = (d[i] - p) * 2 * q;
                    if (vr == 0 && vi == 0)
                        vr = Epsilon * norm * (Math.Abs(w) + Math.Abs(q) + Math.Abs(x) + Math.Abs(y) + Math.Abs(z));
                    (h[i][m], h[i][n]) = Quotient(x * r - z * ra + q * sa, x * s - z * sa - q * ra, vr, vi);
                    if (Math.Abs(x) > Math.Abs(z) + Math.Abs(q))
                    {
                        h[i + 1][m] = (-ra - w * h[i][m] + q * h[i][n]) / x;
                        h[i + 1][n] = (-sa - w * h[i][n] - q * h[i][m]) / x;
                    }
                    else
                        (h[i + 1][m], h[i + 1][n]) = Quotient(-r - y * h[i][m], -s - y * h[i][n], z, q);
                }
                double t = Math.Max(Math.Abs(h[i][m]), Math.Abs(h[i][n]));
                if (Epsilon * t * t > 1)
                    for (int j = i; j <= n; j++)
                    {
                        h[j][m] /= t;
                        h[j][n] /= t;
                    }
            }
        }

        /// <summary>(ar + ai i) / (br + bi i) without overflow (Smith's method).</summary>
        private static (double re, double im) Quotient(double ar, double ai, double br, double bi)
        {
            if (Math.Abs(br) < Math.Abs(bi))
            {
                double q = br / bi, t = br * q + bi;
                return ((ar * q + ai) / t, (ai * q - ar) / t);
            }
            else
            {
                double q = bi / br, t = bi * q + br;
                return ((ai * q + ar) / t, (ai - ar * q) / t);
            }
        }
    }
}
