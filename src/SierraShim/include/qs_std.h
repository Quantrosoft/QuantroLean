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
// The part of the C and C++ standard library the studies use, small and slow: the interpreter runs the bodies below; a
// function without a body is implemented by the shim. Files live in the shim's memory only [NO-FILES].
#pragma once
typedef unsigned long long size_t;
typedef long long ptrdiff_t;
typedef signed char int8_t;
typedef short int16_t;
typedef int int32_t;
typedef long long int64_t;
typedef unsigned char uint8_t;
typedef unsigned short uint16_t;
typedef unsigned int uint32_t;
typedef unsigned long long uint64_t;
typedef long long __time64_t;
typedef long long time_t;
typedef long long intptr_t;
typedef unsigned long long uintptr_t;
#ifndef NULL
#define NULL 0
#endif
#define FLT_MAX 3.402823466e+38F
#define FLT_MIN 1.175494351e-38F
#define FLT_EPSILON 1.192092896e-07F
#define DBL_MAX 1.7976931348623158e+308
#define DBL_MIN 2.2250738585072014e-308
#define DBL_EPSILON 2.2204460492503131e-16
#define INT_MAX 2147483647
#define INT_MIN (-2147483647 - 1)
#define UINT_MAX 0xffffffffu
#define LLONG_MAX 9223372036854775807LL
#define LLONG_MIN (-9223372036854775807LL - 1)
#define M_PI 3.14159265358979323846

double fabs(double); double sqrt(double); double pow(double, double); double exp(double); double log(double);
double log10(double); double log2(double); double sin(double); double cos(double); double tan(double);
double asin(double); double acos(double); double atan(double); double atan2(double, double); double tanh(double);
double sinh(double); double cosh(double); double floor(double); double ceil(double); double round(double);
double trunc(double); double fmod(double, double); double fmax(double, double); double fmin(double, double);
double copysign(double, double); double hypot(double, double); double cbrt(double); double rint(double); double nearbyint(double);
double expm1(double); double log1p(double);
inline float fabsf(float a) { return (float)fabs(a); }
inline float sqrtf(float a) { return (float)sqrt(a); }
inline float powf(float a, float b) { return (float)pow(a, b); }
inline float expf(float a) { return (float)exp(a); }
inline float logf(float a) { return (float)log(a); }
inline float floorf(float a) { return (float)floor(a); }
inline float ceilf(float a) { return (float)ceil(a); }
inline float roundf(float a) { return (float)round(a); }
inline float fmodf(float a, float b) { return (float)fmod(a, b); }
inline float fmaxf(float a, float b) { return (float)fmax(a, b); }
inline float fminf(float a, float b) { return (float)fmin(a, b); }
inline float tanhf(float a) { return (float)tanh(a); }
inline float sinf(float a) { return (float)sin(a); }
inline float cosf(float a) { return (float)cos(a); }
inline long lround(double a) { return (long)round(a); }
inline long lroundf(float a) { return (long)round(a); }
inline long long llround(double a) { return (long long)round(a); }
inline int abs(int a) { return a < 0 ? -a : a; }
inline long abs(long a) { return a < 0 ? -a : a; }
inline long long abs(long long a) { return a < 0 ? -a : a; }
inline float abs(float a) { return (float)fabs(a); }
inline double abs(double a) { return fabs(a); }
inline long labs(long a) { return a < 0 ? -a : a; }
inline long long llabs(long long a) { return a < 0 ? -a : a; }
bool qs_isnan(double); bool qs_isinf(double); double qs_nan();
inline bool isnan(double a) { return qs_isnan(a); }
inline bool isinf(double a) { return qs_isinf(a); }
inline bool isfinite(double a) { return !qs_isnan(a) && !qs_isinf(a); }
inline int _isnan(double a) { return qs_isnan(a); }
inline int _finite(double a) { return isfinite(a); }
#define NAN ((float)qs_nan())
#define INFINITY ((float)1e999)

int rand(); void srand(unsigned int);
#define RAND_MAX 32767
time_t time(time_t*);
int strcmp(const char*, const char*); int strncmp(const char*, const char*, size_t); size_t strlen(const char*);
int _stricmp(const char*, const char*); int _strnicmp(const char*, const char*, size_t);
const char* strstr(const char*, const char*); const char* strchr(const char*, int); const char* strrchr(const char*, int);
inline char* strstr(char* a, const char* b) { return (char*)strstr((const char*)a, b); }
inline char* strchr(char* a, int c) { return (char*)strchr((const char*)a, c); }
inline char* strrchr(char* a, int c) { return (char*)strrchr((const char*)a, c); }
char* strcpy(char*, const char*); char* strncpy(char*, const char*, size_t); char* strcat(char*, const char*);
int strcpy_s(char*, size_t, const char*); int strncpy_s(char*, size_t, const char*, size_t); int strcat_s(char*, size_t, const char*);
template <size_t N> int strcpy_s(char (&d)[N], const char* s) { return strcpy_s(d, N, s); }
template <size_t N> int strncpy_s(char (&d)[N], const char* s, size_t n) { return strncpy_s(d, N, s, n); }
int atoi(const char*); double atof(const char*); long strtol(const char*, char**, int); double strtod(const char*, char**);
int sprintf(char*, const char*, ...); int snprintf(char*, size_t, const char*, ...); int _snprintf(char*, size_t, const char*, ...);
int sprintf_s(char*, size_t, const char*, ...); int _snprintf_s(char*, size_t, size_t, const char*, ...);
template <size_t N, class... A> int sprintf_s(char (&d)[N], const char* f, A... a) { return sprintf_s((char*)d, N, f, a...); }
int sscanf(const char*, const char*, ...);
int toupper(int); int tolower(int); int isdigit(int); int isalpha(int); int isspace(int); int isalnum(int);
void* memset(void*, int, size_t); void* memcpy(void*, const void*, size_t); void* memmove(void*, const void*, size_t);
#define _TRUNCATE ((size_t)-1)
int printf(const char*, ...);

// ---- files: in memory
struct FILE { int h; };
int qs_open(const char* name, const char* mode); int qs_close(int h); int qs_write(int h, const char* text); int qs_getc(int h); bool qs_eof(int h);
int qs_seek(int h, long long to, int from); long long qs_tell(int h);
int remove(const char*); int rename(const char*, const char*);
inline FILE* fopen(const char* name, const char* mode) { int h = qs_open(name, mode); if (h == 0) return NULL; FILE* f = new FILE; f->h = h; return f; }
inline int fopen_s(FILE** f, const char* name, const char* mode) { *f = fopen(name, mode); return *f == NULL ? 2 : 0; }
inline FILE* _fsopen(const char* name, const char* mode, int) { return fopen(name, mode); }
inline int fclose(FILE* f) { qs_close(f->h); delete f; return 0; }
inline int fflush(FILE*) { return 0; }
inline int fputs(const char* t, FILE* f) { return qs_write(f->h, t); }
int qs_fprintf(int h, const char*, ...);
template <class... A> int fprintf(FILE* f, const char* t, A... a) { return qs_fprintf(f->h, t, a...); }
inline int feof(FILE* f) { return qs_eof(f->h); }
inline int fseek(FILE* f, long to, int from) { return qs_seek(f->h, to, from); }
inline long ftell(FILE* f) { return (long)qs_tell(f->h); }
inline char* fgets(char* to, int n, FILE* f)
{
   int k = 0;
   while (k < n - 1) { int c = qs_getc(f->h); if (c < 0) break; to[k++] = (char)c; if (c == '\n') break; }
   if (k == 0) return NULL;
   to[k] = 0;
   return to;
}
#define SEEK_SET 0
#define SEEK_CUR 1
#define SEEK_END 2
#define _SH_DENYNO 0x40
#define _SH_DENYWR 0x20
typedef __builtin_va_list va_list;
#define va_start(a, b) __builtin_va_start(a, b)
#define va_end(a) __builtin_va_end(a)
#define va_arg(a, t) __builtin_va_arg(a, t)
int vsnprintf(char*, size_t, const char*, va_list); int vsprintf_s(char*, size_t, const char*, va_list); int qs_vfprintf(int, const char*, va_list);
inline int vfprintf(FILE* f, const char* t, va_list a) { return qs_vfprintf(f->h, t, a); }
struct tm { int tm_sec, tm_min, tm_hour, tm_mday, tm_mon, tm_year, tm_wday, tm_yday, tm_isdst; };

template <class T> inline const T& min(const T& a, const T& b) { return b < a ? b : a; }
template <class T> inline const T& max(const T& a, const T& b) { return a < b ? b : a; }

namespace std
{
   using ::min; using ::max; using ::size_t; using ::ptrdiff_t; using ::int64_t; using ::uint64_t; using ::int32_t; using ::uint32_t; using ::uint8_t; using ::time_t;
   using ::fabs; using ::sqrt; using ::pow; using ::exp; using ::log; using ::log10; using ::log2; using ::sin; using ::cos; using ::tan; using ::asin; using ::acos;
   using ::atan; using ::atan2; using ::tanh; using ::sinh; using ::cosh; using ::floor; using ::ceil; using ::round; using ::trunc; using ::fmod; using ::fmax;
   using ::fmin; using ::copysign; using ::hypot; using ::lround; using ::llround; using ::abs; using ::isnan; using ::isinf; using ::isfinite; using ::cbrt;
   using ::strcmp; using ::strncmp; using ::strlen; using ::strstr; using ::strchr; using ::strrchr; using ::strcpy; using ::strncpy; using ::strcat; using ::atoi;
   using ::atof; using ::strtol; using ::strtod; using ::sprintf; using ::snprintf; using ::sscanf; using ::toupper; using ::tolower; using ::isdigit; using ::isalpha;
   using ::isspace; using ::memset; using ::memcpy; using ::memmove; using ::printf; using ::rand; using ::srand; using ::time; using ::FILE; using ::fopen; using ::fclose;
   using ::fflush; using ::fputs; using ::fprintf; using ::feof; using ::fseek; using ::ftell; using ::fgets; using ::vfprintf; using ::vsnprintf; using ::remove; using ::rename;
   using ::va_list; using ::tm;

   typedef decltype(nullptr) nullptr_t;
   struct nothrow_t {};
   extern const nothrow_t nothrow;
   template <class T> struct remove_reference { typedef T type; };
   template <class T> struct remove_reference<T&> { typedef T type; };
   template <class T> struct remove_reference<T&&> { typedef T type; };
   template <class T> typename remove_reference<T>::type&& move(T&& t) { return (typename remove_reference<T>::type&&)t; }
   template <class T> void swap(T& a, T& b) { T t = a; a = b; b = t; }
   template <class T> struct numeric_limits;
#define QS_LIMITS(t, lo, hi, least) \
   template <> struct numeric_limits<t> { static constexpr t max() { return hi; } static constexpr t min() { return least; } static constexpr t lowest() { return lo; } \
      static constexpr t infinity() { return (t)1e999; } static t quiet_NaN() { return (t)qs_nan(); } static constexpr t epsilon() { return (t)DBL_EPSILON; } };
#define QS_ILIMITS(t, lo, hi) \
   template <> struct numeric_limits<t> { static constexpr t max() { return hi; } static constexpr t min() { return lo; } static constexpr t lowest() { return lo; } };
   QS_LIMITS(float, -FLT_MAX, FLT_MAX, FLT_MIN) QS_LIMITS(double, -DBL_MAX, DBL_MAX, DBL_MIN)
   QS_ILIMITS(int, INT_MIN, INT_MAX) QS_ILIMITS(long, INT_MIN, INT_MAX) QS_ILIMITS(long long, LLONG_MIN, LLONG_MAX) QS_ILIMITS(unsigned int, 0, UINT_MAX)
   template <class A, class B> struct pair
   {
      A first; B second;
      pair() : first(), second() {}
      pair(const A& a, const B& b) : first(a), second(b) {}
      bool operator<(const pair& o) const { return first < o.first || (!(o.first < first) && second < o.second); }
   };
   template <class A, class B> pair<A, B> make_pair(A a, B b) { return pair<A, B>(a, b); }
   template <class T> class initializer_list
   {
      const T* p; size_t n;
   public:
      constexpr initializer_list() : p(0), n(0) {}
      size_t size() const { return n; }
      const T* begin() const { return p; }
      const T* end() const { return p + n; }
   };

   template <class T> class vector
   {
      T* p; size_t n; size_t cap;
      void grow(size_t want)
      {
         if (want <= cap) return;
         size_t c = cap * 2 < want ? want : cap * 2;
         T* q = new T[c];
         for (size_t i = 0; i < n; i++) q[i] = p[i];
         delete[] p;
         p = q;
         cap = c;
      }
   public:
      typedef T* iterator; typedef const T* const_iterator; typedef T value_type; typedef size_t size_type;
      vector() : p(0), n(0), cap(0) {}
      explicit vector(size_t k) : p(0), n(0), cap(0) { resize(k); }
      vector(size_t k, const T& v) : p(0), n(0), cap(0) { assign(k, v); }
      vector(const T* a, const T* b) : p(0), n(0), cap(0) { for (; a != b; ++a) push_back(*a); }
      vector(const vector& o) : p(0), n(0), cap(0) { grow(o.n); for (size_t i = 0; i < o.n; i++) p[i] = o.p[i]; n = o.n; }
      vector(initializer_list<T> l) : p(0), n(0), cap(0) { for (const T* i = l.begin(); i != l.end(); ++i) push_back(*i); }
      vector& operator=(const vector& o) { if (this == &o) return *this; n = 0; grow(o.n); for (size_t i = 0; i < o.n; i++) p[i] = o.p[i]; n = o.n; return *this; }
      size_t size() const { return n; }
      size_t capacity() const { return cap; }
      bool empty() const { return n == 0; }
      void reserve(size_t k) { grow(k); }
      void clear() { n = 0; }
      void resize(size_t k) { grow(k); for (size_t i = n; i < k; i++) p[i] = T(); n = k; }
      void resize(size_t k, const T& v) { grow(k); for (size_t i = n; i < k; i++) p[i] = v; n = k; }
      void assign(size_t k, const T& v) { n = 0; resize(k, v); }
      void push_back(const T& v) { T t = v; grow(n + 1); p[n++] = t; }
      template <class... A> T& emplace_back(A... a) { grow(n + 1); p[n] = T(a...); return p[n++]; }
      void pop_back() { n--; }
      T& operator[](size_t i) { return p[i]; }
      const T& operator[](size_t i) const { return p[i]; }
      T& at(size_t i) { return p[i]; }
      T& front() { return p[0]; }
      T& back() { return p[n - 1]; }
      const T& back() const { return p[n - 1]; }
      T* data() { return p; }
      const T* data() const { return p; }
      T* begin() { return p; }
      T* end() { return p + n; }
      const T* begin() const { return p; }
      const T* end() const { return p + n; }
      T* erase(T* i) { for (T* q = i; q + 1 != end(); ++q) *q = *(q + 1); n--; return i; }
      T* erase(T* a, T* b) { T* r = a; while (b != end()) *a++ = *b++; n = a - p; return r; }
      T* insert(T* at, const T& v) { size_t k = at - p; T t = v; grow(n + 1); for (size_t i = n; i > k; i--) p[i] = p[i - 1]; p[k] = t; n++; return p + k; }
   };
   template <class T, size_t N> struct array
   {
      T e[N];
      T& operator[](size_t i) { return e[i]; }
      const T& operator[](size_t i) const { return e[i]; }
      constexpr size_t size() const { return N; }
      void fill(const T& v) { for (size_t i = 0; i < N; i++) e[i] = v; }
      T* begin() { return e; }
      T* end() { return e + N; }
      const T* begin() const { return e; }
      const T* end() const { return e + N; }
      T* data() { return e; }
      const T* data() const { return e; }
   };
   template <class I, class V> I remove(I a, I b, const V& v) { I to = a; for (; a != b; ++a) if (!(*a == v)) *to++ = *a; return to; }
   template <class I, class V> I find(I a, I b, const V& v) { while (a != b && !(*a == v)) ++a; return a; }
   template <class I, class V> void fill(I a, I b, const V& v) { for (; a != b; ++a) *a = v; }
   template <class I, class V> V accumulate(I a, I b, V v) { for (; a != b; ++a) v = v + *a; return v; }
   template <class I> I max_element(I a, I b) { I r = a; for (; a != b; ++a) if (*r < *a) r = a; return r; }
   template <class I> I min_element(I a, I b) { I r = a; for (; a != b; ++a) if (*a < *r) r = a; return r; }
   template <class I, class F> void sort(I a, I b, F less)
   {
      if (a == b) return;
      for (I i = a + 1; i != b; ++i) { auto v = *i; I k = i; while (k != a && less(v, *(k - 1))) { *k = *(k - 1); --k; } *k = v; }
   }
   template <class I> void sort(I a, I b)
   {
      if (a == b) return;
      for (I i = a + 1; i != b; ++i) { auto v = *i; I k = i; while (k != a && v < *(k - 1)) { *k = *(k - 1); --k; } *k = v; }
   }

   class string
   {
      char* p; size_t n; size_t cap;
      void grow(size_t want) { if (want < cap) return; char* q = new char[want + 16]; if (p) strcpy(q, p); delete[] p; p = q; cap = want + 16; }
   public:
      typedef char* iterator;
      static const size_t npos = (size_t)-1;
      string() : p(0), n(0), cap(0) { grow(0); p[0] = 0; }
      string(const char* s) : p(0), n(0), cap(0) { append(s); }
      string(const char* s, size_t k) : p(0), n(0), cap(0) { grow(k); p[0] = 0; for (size_t i = 0; i < k; i++) p[i] = s[i]; p[k] = 0; n = k; }
      string(size_t k, char c) : p(0), n(0), cap(0) { grow(k); for (size_t i = 0; i < k; i++) p[i] = c; p[k] = 0; n = k; }
      string(const string& o) : p(0), n(0), cap(0) { append(o.p); }
      string& operator=(const string& o) { if (this != &o) { n = 0; p[0] = 0; append(o.p); } return *this; }
      string& operator=(const char* s) { n = 0; p[0] = 0; return append(s); }
      string& append(const char* s) { size_t k = strlen(s); grow(n + k); if (n == 0) p[0] = 0; strcat(p, s); n += k; return *this; }
      string& operator+=(const char* s) { return append(s); }
      string& operator+=(const string& s) { return append(s.p); }
      string& operator+=(char c) { char t[2] = { c, 0 }; return append(t); }
      void push_back(char c) { *this += c; }
      const char* c_str() const { return p; }
      const char* data() const { return p; }
      size_t size() const { return n; }
      size_t length() const { return n; }
      bool empty() const { return n == 0; }
      void clear() { n = 0; p[0] = 0; }
      char& operator[](size_t i) { return p[i]; }
      const char& operator[](size_t i) const { return p[i]; }
      char& back() { return p[n - 1]; }
      char* begin() { return p; }
      char* end() { return p + n; }
      const char* begin() const { return p; }
      const char* end() const { return p + n; }
      char* erase(char* a, char* b) { char* r = a; while (b != p + n) *a++ = *b++; *a = 0; n = a - p; return r; }
      string& erase(size_t a, size_t k = npos) { size_t e = k == npos || a + k > n ? n : a + k; erase(p + a, p + e); return *this; }
      size_t find(const char* s, size_t from = 0) const { if (from > n) return npos; const char* f = strstr(p + from, s); return f == 0 ? npos : f - p; }
      size_t find(const string& s, size_t from = 0) const { return find(s.p, from); }
      size_t find(char c, size_t from = 0) const { char t[2] = { c, 0 }; return find(t, from); }
      string substr(size_t a, size_t k = npos) const { size_t e = k == npos || a + k > n ? n : a + k; return string(p + a, e - a); }
      string& replace(size_t a, size_t k, const string& s) { string t(s); return replace(a, k, t.p); }
      string& replace(size_t a, size_t k, const char* s) { string t(p, a); t += s; if (a + k < n) t += p + a + k; return *this = t; }
      int compare(const string& o) const { return strcmp(p, o.p); }
   };
   inline string operator+(const string& a, const string& b) { string r(a); r += b; return r; }
   inline string operator+(const string& a, const char* b) { string r(a); r += b; return r; }
   inline string operator+(const char* a, const string& b) { string r(a); r += b; return r; }
   inline string operator+(const string& a, char b) { string r(a); r += b; return r; }
   inline bool operator==(const string& a, const string& b) { return a.compare(b) == 0; }
   inline bool operator==(const string& a, const char* b) { return strcmp(a.c_str(), b) == 0; }
   inline bool operator!=(const string& a, const string& b) { return a.compare(b) != 0; }
   inline bool operator!=(const string& a, const char* b) { return strcmp(a.c_str(), b) != 0; }
   inline bool operator<(const string& a, const string& b) { return a.compare(b) < 0; }
   inline string qs_text(const char* f, long long v) { char t[40]; snprintf(t, 40, f, v); return string(t); }
   inline string to_string(int v) { return qs_text("%lld", v); }
   inline string to_string(long v) { return qs_text("%lld", v); }
   inline string to_string(long long v) { return qs_text("%lld", v); }
   inline string to_string(unsigned int v) { return qs_text("%lld", v); }
   inline string to_string(unsigned long long v) { return qs_text("%llu", v); }
   inline string to_string(double v) { char t[400]; snprintf(t, 400, "%f", v); return string(t); }
   inline string to_string(float v) { return to_string((double)v); }
   inline int stoi(const string& s) { return atoi(s.c_str()); }
   inline double stod(const string& s) { return atof(s.c_str()); }
   inline float stof(const string& s) { return (float)atof(s.c_str()); }

   template <class C> struct char_traits { static constexpr int eof() { return -1; } };
   class ios
   {
   public:
      typedef char_traits<char> traits_type; typedef int openmode;
      static const int in = 1; static const int out = 2; static const int app = 4; static const int trunc = 8; static const int binary = 16; static const int ate = 32;
   };
   typedef ios ios_base;
   class fstream : public ios
   {
   protected:
      int h; bool bad;
   public:
      fstream() : h(0), bad(false) {}
      fstream(const char* name, int mode = 3) : h(0), bad(false) { open(name, mode); }
      void open(const char* name, int mode = 3) { h = qs_open(name, (mode & app) ? "a" : (mode & out) ? "w" : "r"); bad = h == 0; }
      void open(const string& name, int mode = 3) { open(name.c_str(), mode); }
      bool is_open() const { return h != 0; }
      bool good() const { return h != 0 && !bad; }
      bool fail() const { return h == 0 || bad; }
      bool eof() const { return h != 0 && qs_eof(h); }
      explicit operator bool() const { return !fail(); }
      bool operator!() const { return fail(); }
      void close() { if (h) qs_close(h); h = 0; }
      void flush() {}
      int precision(int k) { return k; }
      int peek() { int c = h ? qs_getc(h) : -1; if (c >= 0) qs_seek(h, -1, 1); return c; }
      int get() { return h ? qs_getc(h) : -1; }
      long long tellg() { return h ? qs_tell(h) : -1; }
      long long tellp() { return h ? qs_tell(h) : -1; }
      void put(const char* t) { if (h) qs_write(h, t); }
      bool line(string& to, char stop)
      {
         to.clear();
         int c = get();
         if (c < 0) { bad = true; return false; }
         while (c >= 0 && c != stop) { to.push_back((char)c); c = get(); }
         return true;
      }
      bool word(string& to)
      {
         to.clear();
         int c = get();
         while (c >= 0 && isspace(c)) c = get();
         if (c < 0) { bad = true; return false; }
         while (c >= 0 && !isspace(c)) { to.push_back((char)c); c = get(); }
         return true;
      }
      fstream& operator<<(const char* t) { put(t); return *this; }
      fstream& operator<<(char c) { char t[2] = { c, 0 }; put(t); return *this; }
      fstream& operator<<(const string& t) { put(t.c_str()); return *this; }
      fstream& operator<<(int v) { put(to_string(v).c_str()); return *this; }
      fstream& operator<<(long v) { put(to_string(v).c_str()); return *this; }
      fstream& operator<<(unsigned int v) { put(to_string(v).c_str()); return *this; }
      fstream& operator<<(long long v) { put(to_string(v).c_str()); return *this; }
      fstream& operator<<(unsigned long long v) { put(to_string(v).c_str()); return *this; }
      fstream& operator<<(double v) { char t[64]; snprintf(t, 64, "%g", v); put(t); return *this; }
      fstream& operator<<(fstream& (*f)(fstream&)) { return f(*this); }
      fstream& operator>>(string& t) { word(t); return *this; }
      fstream& operator>>(int& v) { string t; if (word(t)) v = atoi(t.c_str()); return *this; }
      fstream& operator>>(long long& v) { string t; if (word(t)) v = strtol(t.c_str(), 0, 10); return *this; }
      fstream& operator>>(unsigned long long& v) { string t; if (word(t)) v = strtol(t.c_str(), 0, 10); return *this; }
      fstream& operator>>(double& v) { string t; if (word(t)) v = atof(t.c_str()); return *this; }
      fstream& operator>>(float& v) { string t; if (word(t)) v = (float)atof(t.c_str()); return *this; }
   };
   typedef fstream ostream;
   typedef fstream istream;
   class ofstream : public fstream
   {
   public:
      ofstream() {}
      ofstream(const char* name, int mode = 2) { open(name, mode); }
      ofstream(const string& name, int mode = 2) { open(name, mode); }
      void open(const char* name, int mode = 2) { fstream::open(name, mode | 2); }
      void open(const string& name, int mode = 2) { fstream::open(name.c_str(), mode | 2); }
   };
   class ifstream : public fstream
   {
   public:
      ifstream() {}
      ifstream(const char* name, int mode = 1) { open(name, mode); }
      ifstream(const string& name, int mode = 1) { open(name, mode); }
      void open(const char* name, int = 1) { fstream::open(name, 1); }
      void open(const string& name, int = 1) { fstream::open(name.c_str(), 1); }
   };
   inline fstream& endl(fstream& s) { s.put("\n"); return s; }
   inline fstream& getline(fstream& s, string& to, char stop = '\n') { s.line(to, stop); return s; }
   extern fstream cout; extern fstream cerr;

   // random numbers: any sequence does, the study's own is not reproducible [RANDOM]
   int qs_random();
   class random_device { public: unsigned int operator()() { return (unsigned int)qs_random(); } };
   template <class R> class qs_engine
   {
      unsigned long long s;
   public:
      typedef R result_type;
      qs_engine() : s(5489) {}
      explicit qs_engine(unsigned long long v) : s(v) {}
      void seed(unsigned long long v) { s = v; }
      R operator()() { s = s * 6364136223846793005ULL + 1442695040888963407ULL; return (R)(s >> 16 & 0xffffffffULL); }
   };
   typedef qs_engine<unsigned int> mt19937; typedef qs_engine<unsigned long long> mt19937_64; typedef mt19937 default_random_engine;
   template <class T = int> class uniform_int_distribution
   {
      T a, b;
   public:
      uniform_int_distribution() : a(0), b(2147483647) {}
      uniform_int_distribution(T x, T y) : a(x), b(y) {}
      template <class G> T operator()(G& g) { return a + (T)(g() % (unsigned long long)(b - a + 1)); }
   };
   template <class T = double> class uniform_real_distribution
   {
      T a, b;
   public:
      uniform_real_distribution() : a(0), b(1) {}
      uniform_real_distribution(T x, T y) : a(x), b(y) {}
      template <class G> T operator()(G& g) { return a + (b - a) * (T)((g() & 0xffffffffULL) / 4294967296.0); }
   };
   template <class T> struct hash { size_t operator()(const T& v) const { return (size_t)v; } };
   template <class T> class unique_ptr
   {
      T* p;
   public:
      unique_ptr() : p(0) {}
      explicit unique_ptr(T* q) : p(q) {}
      T* get() const { return p; }
      T* operator->() const { return p; }
      T& operator*() const { return *p; }
      explicit operator bool() const { return p != 0; }
      void reset(T* q = 0) { p = q; }
   };
}
inline void* operator new(size_t, const std::nothrow_t&);
inline void* operator new[](size_t, const std::nothrow_t&);
