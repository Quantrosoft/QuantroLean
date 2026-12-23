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
// C++ as the studies write it. Each test returns 0, or the number of the check that failed. Built by clang as a program
// (with NATIVE defined) and interpreted by the shim, both must say the same: the expected values are C++'s, not the shim's.
#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <vector>
#define CHECK(n, x) if (!(x)) return n;

int test_integers()
{
   int a = 7, b = -2;
   CHECK(1, a / b == -3)
   CHECK(2, a % b == 1)
   CHECK(3, -7 / 2 == -3)
   CHECK(4, -7 % 2 == -1)
   unsigned int u = 1;
   u -= 2;
   CHECK(5, u == 4294967295u)
   int big = 2147483647;
   unsigned int w = (unsigned int)big + 1u;
   CHECK(6, (int)w == -2147483647 - 1)
   CHECK(7, (a << 3) == 56 && (b >> 1) == -1 && (a & 3) == 3 && (a | 8) == 15 && (a ^ 2) == 5 && ~a == -8)
   short s = (short)70000;
   CHECK(8, s == 4464)
   unsigned char c = (unsigned char)300;
   CHECK(9, c == 44)
   long long l = 3000000000LL * 3;
   CHECK(10, l == 9000000000LL && (int)l == 410065408)
   int x = 5;
   CHECK(11, x++ == 5 && x == 6 && ++x == 7 && x-- == 7 && --x == 5)
   x += 3; x *= 2; x -= 1; x /= 4; x %= 2; x <<= 4; x |= 1; x &= 17; x ^= 1;
   CHECK(12, x == 16)
   CHECK(13, (a > 3 ? 10 : 20) == 10 && (true + true) == 2 && !a == false)
   int i = 3;
   i = i * 2.6;
   CHECK(14, i == 7)
   i /= 0.5;
   CHECK(15, i == 14)
   return 0;
}

int test_numbers()
{
   double d = 7.0 / 2;
   CHECK(1, d == 3.5)
   CHECK(2, (int)-3.9 == -3 && (int)3.9 == 3)
   CHECK(3, std::abs(-4) == 4 && std::fabs(-4.5) == 4.5 && std::abs(-4.5) == 4.5)
   CHECK(4, std::max(3, 4) == 4 && std::min(3.5, 4.5) == 3.5)
   CHECK(5, std::floor(-2.5) == -3 && std::ceil(-2.5) == -2 && std::round(2.5) == 3 && std::round(-2.5) == -3)
   CHECK(6, std::fabs(std::sqrt(2.0) * std::sqrt(2.0) - 2.0) < 1e-12 && std::pow(2.0, 10) == 1024)
   CHECK(7, std::fmod(7.5, 2.0) == 1.5 && std::isnan(std::sqrt(-1.0)))
   int n = 0;
   n += 2.9;
   CHECK(8, n == 2)
   float f = 0.5f;
   f *= 3;
   CHECK(9, f == 1.5f)
   CHECK(10, 1 / 2 * 2.0 == 0 && 1 / 2.0 * 2 == 1)
   CHECK(11, 5 / 2 + 5 % 2 * 1.5 == 3.5)
   return 0;
}

struct Level
{
   int Index = -1;
   double Price = 0;
   bool Active = false;
   Level() {}
   Level(int i, double p) : Index(i), Price(p), Active(true) {}
   double Gap(double to) const { return to - Price; }
   Level& Move(double by) { Price += by; return *this; }
   static int Count() { return 42; }
};

struct Base { int A; Base() : A(1) {} int Twice() const { return A * 2; } };
struct Derived : public Base { int B; Derived() : B(5) { A = 7; } int Both() const { return Twice() + B; } };
struct Pair { int x; double y; int more[3]; };
struct Owner { Level One; Level Many[2]; Pair P; };

class Counter
{
   int _n;
public:
   Counter(int n = 3) : _n(n) {}
   Counter(const Counter& o) : _n(o._n + 100) {}
   Counter& operator=(const Counter& o) { _n = o._n + 1000; return *this; }
   Counter operator+(int k) const { Counter r(_n + k); return r; }
   bool operator<(const Counter& o) const { return _n < o._n; }
   int operator()(int k) const { return _n * k; }
   int operator[](int k) const { return _n + k; }
   operator bool() const { return _n != 0; }
   int N() const { return _n; }
};

int test_objects()
{
   Level a(3, 100.5), b;
   CHECK(1, a.Index == 3 && a.Active && b.Index == -1 && !b.Active)
   b = a;
   b.Move(1).Move(2);
   CHECK(2, a.Price == 100.5 && b.Price == 103.5 && b.Gap(104) == 0.5 && Level::Count() == 42)
   Level* p = &a;
   p->Price = 9;
   (*p).Index++;
   CHECK(3, a.Price == 9 && a.Index == 4)
   Level& r = b;
   r = Level(8, 8);
   CHECK(4, b.Index == 8 && b.Price == 8)
   Derived d;
   Base& up = d;
   up.A = 10;
   CHECK(5, d.Both() == 25 && static_cast<Base*>(&d)->Twice() == 20)
   Pair q = { 1, 2.5, { 3, 4 } };
   Pair z = {};
   CHECK(6, q.x == 1 && q.y == 2.5 && q.more[1] == 4 && q.more[2] == 0 && z.y == 0 && z.more[0] == 0)
   Owner o{};
   o.Many[1] = Level(5, 5.5);
   o.P = q;
   Owner copy = o;
   copy.Many[1].Price = 1;
   copy.P.more[0] = 77;
   CHECK(7, o.Many[1].Price == 5.5 && copy.Many[1].Index == 5 && o.P.more[0] == 3 && o.One.Index == -1)
   Counter c, e(5);
   Counter f = e;
   CHECK(8, c.N() == 3 && f.N() == 105)
   c = e;
   CHECK(9, c.N() == 1005 && (e + 2).N() == 7 && e < c && e(4) == 20 && e[1] == 6)
   if (Counter g = Counter(0)) return 10;
   Level* heap = new Level(1, 2);
   Level* list = new Level[3];
   list[2].Price = 6;
   (list + 1)->Price = 5;
   CHECK(11, heap->Price == 2 && list[0].Index == -1 && list[1].Price == 5 && (&list[2] - list) == 2)
   delete heap;
   delete[] list;
   return 0;
}

static int s_global = 11;
const double TABLE[] = { 1.5, 2.5, 3.5 };
enum Side { NONE, LONG_SIDE = 5, SHORT_SIDE };
enum class Mode { Off, On };

int Calls() { static int n = 10; return ++n; }
int Default(int a, int b = 4) { return a * b; }
void Out(int& a, double* b) { a = 3; *b = 4.5; }
template <class T> T Largest(T a, T b) { return a > b ? a : b; }
int Fib(int n) { return n < 2 ? n : Fib(n - 1) + Fib(n - 2); }
double Sum(const double* v, int n) { double s = 0; while (n-- > 0) s += *v++; return s; }
int Kind(int k)
{
   int r = 0;
   switch (k)
   {
      case 1:
      case 2: r = 12; break;
      case 3: r = 1;
      case 4: r += 30; break;
      case LONG_SIDE: return 55;
      default: r = -1;
   }
   return r;
}

int test_functions()
{
   Calls();
   CHECK(1, Calls() == 12)
   CHECK(2, Default(3) == 12 && Default(3, 5) == 15)
   int a = 0;
   double b = 0;
   Out(a, &b);
   CHECK(3, a == 3 && b == 4.5)
   CHECK(4, Largest(3, 9) == 9 && Largest(2.5, 1.5) == 2.5)
   CHECK(5, Fib(15) == 610)
   CHECK(6, Sum(TABLE, 3) == 7.5 && sizeof(TABLE) / sizeof(TABLE[0]) == 3)
   CHECK(7, Kind(1) == 12 && Kind(2) == 12 && Kind(3) == 31 && Kind(4) == 30 && Kind(5) == 55 && Kind(9) == -1)
   s_global += 1;
   CHECK(8, s_global == 12 && SHORT_SIDE == 6)
   Mode m = Mode::On;
   CHECK(9, m == Mode::On && static_cast<int>(m) == 1)
   int n = 0;
   for (int i = 0, k = 10; i < k; i++, k--) { if (i == 2) continue; if (i == 4) break; n += i * 10 + k; }
   CHECK(10, n == 40 + 10 + 9 + 7)
   int t = 0;
   do { t += 2; } while (t < 5);
   CHECK(11, t == 6)
   int (*f)(int) = Kind;
   CHECK(12, f(2) == 12)
   int base = 5;
   auto add = [&](int k) { base += k; return base; };
   auto twice = [base](int k) -> int { return base * k; };
   CHECK(13, twice(2) == 10 && add(3) == 8 && base == 8)
   int grid[2][3] = { { 1, 2, 3 }, { 4, 5, 6 } };
   CHECK(14, grid[1][2] == 6 && grid[0][1] == 2)
   return 0;
}

int test_text()
{
   char b[64];
   sprintf(b, "%d|%5.2f|%-6s|%05d|%x|%c|%%|%+d", 42, 3.14159, "ab", 42, 255, 'z', 7);
   CHECK(1, strcmp(b, "42| 3.14|ab    |00042|ff|z|%|+7") == 0)
   snprintf(b, sizeof(b), "%g %g %g %.3g %e", 0.5, 100000.0, 1e-7, 1234.5, 12345.678);
   CHECK(2, strcmp(b, "0.5 100000 1e-07 1.23e+03 1.234568e+04") == 0)
   snprintf(b, sizeof(b), "%g %g %s", 1000000.0, 0.0001, "x");
   CHECK(3, strcmp(b, "1e+06 0.0001 x") == 0)
   CHECK(4, strlen("hello") == 5 && strstr("hello", "ll") != nullptr && strchr("hello", 'q') == nullptr)
   CHECK(5, atoi(" 17x") == 17 && atof("2.5e1z") == 25.0 && atoi("x") == 0)
   std::string s = "abc";
   s += "def";
   s = s + "-" + std::to_string(5);
   CHECK(6, s == "abcdef-5" && s.size() == 8 && s.substr(1, 3) == "bcd" && s.find("def") == 3 && s.find("q") == std::string::npos)
   std::string t = s;
   t[0] = 'X';
   CHECK(7, s[0] == 'a' && t.c_str()[0] == 'X' && !t.empty())
   return 0;
}

int test_vectors()
{
   std::vector<double> v;
   for (int i = 0; i < 20; i++) v.push_back((i * 7) % 10);
   CHECK(1, v.size() == 20 && v[3] == 1 && v.back() == 3 && v.front() == 0)
   std::sort(v.begin(), v.end());
   CHECK(2, v[0] == 0 && v[1] == 0 && v[19] == 9)
   v.erase(v.begin());
   v.pop_back();
   CHECK(3, v.size() == 18 && *std::max_element(v.begin(), v.end()) == 9)
   std::vector<Level> l;
   l.push_back(Level(1, 3));
   l.push_back(Level(2, 1));
   l.push_back(Level(3, 2));
   std::sort(l.begin(), l.end(), [](const Level& a, const Level& b) { return a.Price < b.Price; });
   CHECK(4, l[0].Index == 2 && l[1].Index == 3 && l[2].Index == 1)
   double sum = 0;
   for (const auto& x : l) sum += x.Price * x.Index;
   CHECK(5, sum == 2 + 6 + 3)
   std::vector<Level> copy = l;
   copy[0].Index = 99;
   CHECK(6, l[0].Index == 2)
   std::vector<int> n(4, 7);
   n.resize(6);
   CHECK(7, n[3] == 7 && n[5] == 0)
   n.clear();
   CHECK(8, n.empty())
   std::vector<int> q = { 5, 6, 7 };
   q.insert(q.begin(), 4);
   CHECK(9, q.size() == 4 && q[0] == 4 && q[3] == 7)
   return 0;
}

#ifdef NATIVE
#define TEST(f) { int r = f(); if (r) printf(#f ": check %d failed\n", r); else printf(#f ": ok\n"); }
int main() { TEST(test_integers) TEST(test_numbers) TEST(test_objects) TEST(test_functions) TEST(test_text) TEST(test_vectors) }
#endif
