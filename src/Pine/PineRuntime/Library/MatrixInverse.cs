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
    /// [MATRIX-INVERSE] The inverse and the pseudo-inverse of a matrix of numbers, to the last digit as TradingView gives them
    /// (measured by PyneSys: 29 matrices from 1x1 to 100x60, PyneCore t08_matrix test_007). matrix.inv() goes through the LU
    /// decomposition with partial pivoting; a pivot under 1e-11 or a product of the pivots that is 0 makes the matrix
    /// singular. matrix.pinv() is that inverse for a square matrix that is not singular, A' (A A')^-1 for a matrix A with
    /// more columns than rows whose A A' is not singular, and goes through the singular values for any other one. The algorithms are the classic ones of LINPACK (public domain), the singular values with the
    /// public domain implementation of NIST's JAMA as the model.
    /// </summary>
    internal static class MatrixInverse
    {
        private const double Epsilon = 1.0 / (1L << 52);
        private const double SmallestPivot = 1e-11;
        /// <summary>The square root of the smallest normal double: a singular value up to it always counts as 0.</summary>
        private static readonly double s_smallestValue = Math.Pow(2, -511);
        private static readonly double s_tiny = Math.Pow(2, -966);

        private static double[][] Copy(double[][] m) => m.Select(r => (double[])r.Clone()).ToArray();

        private static double[][] Zeros(int rows, int columns) => Enumerable.Range(0, rows).Select(_ => new double[columns]).ToArray();

        private static double[][] Transpose(double[][] m, int columns) =>
            Enumerable.Range(0, columns).Select(c => m.Select(r => r[c]).ToArray()).ToArray();

        private static double[][] Product(double[][] a, double[][] b)
        {
            var m = Zeros(a.Length, b[0].Length);
            for (int r = 0; r < a.Length; r++)
                for (int c = 0; c < b[0].Length; c++)
                    for (int k = 0; k < b.Length; k++)
                        m[r][c] += a[r][k] * b[k][c];
            return m;
        }

        /// <summary>The inverse of a square matrix, null of a singular one.</summary>
        public static double[][]? Invert(double[][] matrix)
        {
            int n = matrix.Length;
            var a = Copy(matrix);
            var x = Zeros(n, n);
            for (int i = 0; i < n; i++)
                x[i][i] = 1;
            double product = 1;
            for (int c = 0; c < n; c++)
            {
                int p = c;
                for (int r = c + 1; r < n; r++)
                    if (Math.Abs(a[r][c]) > Math.Abs(a[p][c]))
                        p = r;
                if (Math.Abs(a[p][c]) < SmallestPivot)
                    return null;
                (a[p], a[c]) = (a[c], a[p]);
                (x[p], x[c]) = (x[c], x[p]);
                product *= a[c][c];
                for (int r = c + 1; r < n; r++)
                {
                    double f = a[r][c] /= a[c][c];
                    for (int k = c + 1; k < n; k++)
                        a[r][k] -= f * a[c][k];
                }
            }
            if (product == 0)    // also when it only fell below the smallest double
                return null;
            for (int c = 0; c < n; c++)
                for (int r = c + 1; r < n; r++)
                    for (int k = 0; k < n; k++)
                        x[r][k] -= x[c][k] * a[r][c];
            for (int c = n - 1; c >= 0; c--)
            {
                for (int k = 0; k < n; k++)
                    x[c][k] /= a[c][c];
                for (int r = 0; r < c; r++)
                    for (int k = 0; k < n; k++)
                        x[r][k] -= x[c][k] * a[r][c];
            }
            return x;
        }

        /// <summary>The Moore-Penrose pseudo-inverse of any matrix.</summary>
        public static double[][] PseudoInvert(double[][] matrix, int columns)
        {
            int rows = matrix.Length;
            if (rows == columns && Invert(matrix) is { } inverse)
                return inverse;
            bool wide = rows < columns;
            if (wide)
            {
                var transposed = Transpose(matrix, columns);
                if (Invert(Product(matrix, transposed)) is { } right)
                    return Product(transposed, right);
            }
            var (u, s, v) = SingularValues(wide ? Transpose(matrix, columns) : Copy(matrix), Math.Max(rows, columns), Math.Min(rows, columns));
            if (wide)
                (u, v) = (v, u);
            int n = s.Length;
            double zero = Math.Max(Math.Max(rows, columns) * s[0] * Epsilon, s_smallestValue);
            var scaled = Zeros(n, rows);    // the transpose of U, every row divided by its singular value
            for (int k = 0; k < n; k++)
            {
                double f = s[k] > zero ? 1 / s[k] : 0;
                for (int r = 0; r < rows; r++)
                    scaled[k][r] = u[r][k] * f;
            }
            // A V of more than 4096 elements is multiplied in blocks of 52.
            int block = columns * n > 4096 ? 52 : n;
            var result = Zeros(columns, rows);
            for (int r = 0; r < columns; r++)
                for (int c = 0; c < rows; c++)
                    for (int from = 0; from < n; from += block)
                    {
                        double sum = 0;
                        for (int k = from; k < Math.Min(from + block, n); k++)
                            sum += v[r][k] * scaled[k][c];
                        result[r][c] += sum;
                    }
            return result;
        }

        /// <summary>a (m rows, n columns, m at least n) = U S V', the singular values from the largest to the smallest.</summary>
        private static (double[][] u, double[] s, double[][] v) SingularValues(double[][] a, int m, int n)
        {
            var s = new double[n];
            var u = Zeros(m, n);
            var v = Zeros(n, n);
            var e = new double[n];
            var work = new double[m];

            // To the bidiagonal form: the diagonal in s, the one above it in e, the reflections in u and v.
            int columns = Math.Min(m - 1, n), rows = Math.Max(0, n - 2);
            for (int k = 0; k < Math.Max(columns, rows); k++)
            {
                if (k < columns)
                {
                    s[k] = 0;
                    for (int i = k; i < m; i++)
                        s[k] = Length(s[k], a[i][k]);
                    if (s[k] != 0)
                    {
                        if (a[k][k] < 0)
                            s[k] = -s[k];
                        for (int i = k; i < m; i++)
                            a[i][k] /= s[k];
                        a[k][k] += 1;
                    }
                    s[k] = -s[k];
                }
                for (int j = k + 1; j < n; j++)
                {
                    if (k < columns && s[k] != 0)
                    {
                        double t = 0;
                        for (int i = k; i < m; i++)
                            t += a[i][k] * a[i][j];
                        t = -t / a[k][k];
                        for (int i = k; i < m; i++)
                            a[i][j] += t * a[i][k];
                    }
                    e[j] = a[k][j];
                }
                if (k < columns)
                    for (int i = k; i < m; i++)
                        u[i][k] = a[i][k];
                if (k >= rows)
                    continue;
                e[k] = 0;
                for (int i = k + 1; i < n; i++)
                    e[k] = Length(e[k], e[i]);
                if (e[k] != 0)
                {
                    if (e[k + 1] < 0)
                        e[k] = -e[k];
                    for (int i = k + 1; i < n; i++)
                        e[i] /= e[k];
                    e[k + 1] += 1;
                }
                e[k] = -e[k];
                if (k + 1 < m && e[k] != 0)
                {
                    for (int i = k + 1; i < m; i++)
                        work[i] = 0;
                    for (int j = k + 1; j < n; j++)
                        for (int i = k + 1; i < m; i++)
                            work[i] += e[j] * a[i][j];
                    for (int j = k + 1; j < n; j++)
                    {
                        double t = -e[j] / e[k + 1];
                        for (int i = k + 1; i < m; i++)
                            a[i][j] += t * work[i];
                    }
                }
                for (int i = k + 1; i < n; i++)
                    v[i][k] = e[i];
            }
            if (columns < n)
                s[columns] = a[columns][columns];
            if (rows + 1 < n)
                e[rows] = a[rows][n - 1];
            e[n - 1] = 0;

            // U and V from the reflections.
            for (int j = columns; j < n; j++)
            {
                for (int i = 0; i < m; i++)
                    u[i][j] = 0;
                u[j][j] = 1;
            }
            for (int k = columns - 1; k >= 0; k--)
            {
                if (s[k] != 0)
                {
                    Reflect(u, k, k, m, n);
                    for (int i = k; i < m; i++)
                        u[i][k] = -u[i][k];
                    u[k][k] = 1 + u[k][k];
                    for (int i = 0; i < k - 1; i++)
                        u[i][k] = 0;
                }
                else
                {
                    for (int i = 0; i < m; i++)
                        u[i][k] = 0;
                    u[k][k] = 1;
                }
            }
            for (int k = n - 1; k >= 0; k--)
            {
                if (k < rows && e[k] != 0)
                    Reflect(v, k + 1, k, n, n);
                for (int i = 0; i < n; i++)
                    v[i][k] = 0;
                v[k][k] = 1;
            }

            // Implicit QR steps until e is 0.
            for (int p = n, last = n - 1; p > 0;)
            {
                int k = p - 2;
                for (; k >= 0; k--)
                    if (!(Math.Abs(e[k]) > s_tiny + Epsilon * (Math.Abs(s[k]) + Math.Abs(s[k + 1]))))
                    {
                        e[k] = 0;
                        break;
                    }
                int split = p - 1;
                if (k < p - 2)
                {
                    for (; split > k; split--)
                    {
                        double t = (split != p ? Math.Abs(e[split]) : 0) + (split != k + 1 ? Math.Abs(e[split - 1]) : 0);
                        if (Math.Abs(s[split]) <= s_tiny + Epsilon * t)
                        {
                            s[split] = 0;
                            break;
                        }
                    }
                }
                if (k == p - 2)    // s[p - 1] is final
                {
                    k++;
                    if (s[k] <= 0)
                    {
                        s[k] = s[k] < 0 ? -s[k] : 0;
                        for (int i = 0; i <= last; i++)
                            v[i][k] = -v[i][k];
                    }
                    for (; k < last && s[k] < s[k + 1]; k++)
                    {
                        (s[k], s[k + 1]) = (s[k + 1], s[k]);
                        foreach (var x in new[] { v, u })
                            foreach (var row in x)
                                (row[k], row[k + 1]) = (row[k + 1], row[k]);
                    }
                    p--;
                }
                else if (split == k)
                    Step(u, v, s, e, k + 1, p);
                else if (split == p - 1)    // s[p - 1] is 0
                {
                    double f = e[p - 2];
                    e[p - 2] = 0;
                    for (int j = p - 2; j > k; j--)
                    {
                        double t = Length(s[j], f), c = s[j] / t, q = f / t;
                        s[j] = t;
                        if (j != k + 1)
                        {
                            f = -q * e[j - 1];
                            e[j - 1] = c * e[j - 1];
                        }
                        Rotate(v, j, p - 1, c, q);
                    }
                }
                else    // s[split] is 0
                {
                    double f = e[split];
                    e[split] = 0;
                    for (int j = split + 1; j < p; j++)
                    {
                        double t = Length(s[j], f), c = s[j] / t, q = f / t;
                        s[j] = t;
                        f = -q * e[j];
                        e[j] = c * e[j];
                        Rotate(u, j, split, c, q);
                    }
                }
            }
            return (u, s, v);
        }

        private static double Length(double x, double y) => Math.Sqrt(x * x + y * y);

        /// <summary>Applies the reflection stored in column <paramref name="k"/> to the columns after it.</summary>
        private static void Reflect(double[][] x, int top, int k, int rows, int columns)
        {
            for (int j = k + 1; j < columns; j++)
            {
                double t = 0;
                for (int i = top; i < rows; i++)
                    t += x[i][k] * x[i][j];
                t = -t / x[top][k];
                for (int i = top; i < rows; i++)
                    x[i][j] += t * x[i][k];
            }
        }

        private static void Rotate(double[][] x, int j, int k, double c, double q)
        {
            foreach (var row in x)
                (row[j], row[k]) = (c * row[j] + q * row[k], -q * row[j] + c * row[k]);
        }

        /// <summary>One QR step on the values from <paramref name="k"/> to before <paramref name="p"/>, with the shift of the
        /// last 2x2 block.</summary>
        private static void Step(double[][] u, double[][] v, double[] s, double[] e, int k, int p)
        {
            double scale = Math.Max(Math.Max(Math.Max(Math.Max(Math.Abs(s[p - 1]), Math.Abs(s[p - 2])), Math.Abs(e[p - 2])), Math.Abs(s[k])), Math.Abs(e[k]));
            double sp = s[p - 1] / scale, spm = s[p - 2] / scale, epm = e[p - 2] / scale, sk = s[k] / scale, ek = e[k] / scale;
            double b = ((spm + sp) * (spm - sp) + epm * epm) / 2, c = sp * epm * (sp * epm), shift = 0;
            if (b != 0 || c != 0)
            {
                shift = Math.Sqrt(b * b + c);
                if (b < 0)
                    shift = -shift;
                shift = c / (b + shift);
            }
            double f = (sk + sp) * (sk - sp) + shift, g = sk * ek;
            for (int j = k; j < p - 1; j++)
            {
                double t = Length(f, g), cs = f / t, sn = g / t;
                if (j != k)
                    e[j - 1] = t;
                f = cs * s[j] + sn * e[j];
                e[j] = cs * e[j] - sn * s[j];
                g = sn * s[j + 1];
                s[j + 1] = cs * s[j + 1];
                Rotate(v, j, j + 1, cs, sn);
                t = Length(f, g);
                cs = f / t;
                sn = g / t;
                s[j] = t;
                f = cs * e[j] + sn * s[j + 1];
                s[j + 1] = -sn * e[j] + cs * s[j + 1];
                g = sn * e[j + 1];
                e[j + 1] = cs * e[j + 1];
                if (j < u.Length - 1)
                    Rotate(u, j, j + 1, cs, sn);
            }
            e[p - 2] = f;
        }
    }
}
