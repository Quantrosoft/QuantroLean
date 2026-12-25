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
// The interface a Sierra Chart custom study (ACSIL) is written against, written anew from the platform's public
// documentation. clang reads it only to build the syntax tree (-fsyntax-only); QuantroLean's SierraShim interprets that
// tree. A function without a body here (names qs_...) is implemented by the shim. The values of the constants are our
// own wherever the documentation gives only the name.
#pragma once
#define QUANTROLEAN_SIERRA_SHIM 1

#include "qs_std.h"
#define TRUE 1
#define FALSE 0
#define MAX_PATH 260

typedef int BOOL;
typedef unsigned int UINT;
typedef unsigned long DWORD;
typedef unsigned long COLORREF;
typedef void* HWND;
typedef void* HMODULE;
typedef float t_ChartArrayDataType;
typedef double t_OrderQuantity32_64;
typedef unsigned int t_MarketDataQuantity;
#define RGB(r, g, b) ((COLORREF)((r) | ((g) << 8) | ((b) << 16)))
#define GetRValue(c) ((unsigned char)(c))
#define GetGValue(c) ((unsigned char)((c) >> 8))
#define GetBValue(c) ((unsigned char)((c) >> 16))

// ---- SCString -------------------------------------------------------------------------------------------------------
class SCString;
void qs_str_set(SCString&, const char*);
void qs_str_format(SCString&, bool append, const char* f, ...);
const char* qs_str_chars(const SCString&); int qs_str_len(const SCString&);
void qs_str_add(SCString&, const char*); int qs_str_cmp(const SCString&, const char*, bool noCase);
void qs_str_left(SCString& to, const SCString& from, int start, int count); int qs_str_find(const SCString&, const char*, int from);
void qs_str_case(SCString&, bool upper);
// a copy of the slot is a copy of the text: the text itself never changes, it is replaced
class SCString
{
   void* s;
public:
   SCString() { qs_str_set(*this, ""); }
   SCString(const char* t) { qs_str_set(*this, t); }
   SCString& operator=(const char* t) { qs_str_set(*this, t); return *this; }
   const char* GetChars() const { return qs_str_chars(*this); }
   operator const char*() const { return qs_str_chars(*this); }
   int GetLength() const { return qs_str_len(*this); }
   bool IsEmpty() const { return qs_str_len(*this) == 0; }
   void Clear() { qs_str_set(*this, ""); }
   template <class... A> SCString& Format(const char* f, A... a) { qs_str_format(*this, false, f, a...); return *this; }
   template <class... A> SCString& AppendFormat(const char* f, A... a) { qs_str_format(*this, true, f, a...); return *this; }
   SCString& Append(const char* t) { qs_str_add(*this, t); return *this; }
   SCString& operator+=(const char* t) { qs_str_add(*this, t); return *this; }
   SCString& operator+=(const SCString& t) { qs_str_add(*this, t.GetChars()); return *this; }
   SCString operator+(const char* t) const { SCString r(*this); r += t; return r; }
   SCString operator+(const SCString& t) const { SCString r(*this); r += t; return r; }
   bool operator==(const SCString& o) const { return qs_str_cmp(*this, o.GetChars(), false) == 0; }
   bool operator==(const char* o) const { return qs_str_cmp(*this, o, false) == 0; }
   bool operator!=(const SCString& o) const { return qs_str_cmp(*this, o.GetChars(), false) != 0; }
   bool operator!=(const char* o) const { return qs_str_cmp(*this, o, false) != 0; }
   bool operator<(const SCString& o) const { return qs_str_cmp(*this, o.GetChars(), false) < 0; }
   int Compare(const char* o, int = 0) const { return qs_str_cmp(*this, o, false); }
   int CompareNoCase(const char* o, int = 0) const { return qs_str_cmp(*this, o, true); }
   SCString Left(int n) const { SCString r; qs_str_left(r, *this, 0, n); return r; }
   SCString Right(int n) const { SCString r; qs_str_left(r, *this, GetLength() - n, n); return r; }
   SCString GetSubString(int n, int from = 0) const { SCString r; qs_str_left(r, *this, from, n); return r; }
   int IndexOf(char c, int from = 0) const { char t[2] = { c, 0 }; return qs_str_find(*this, t, from); }
   int FindSubString(const char* t, int from = 0) const { return qs_str_find(*this, t, from); }
   void ToUpper() { qs_str_case(*this, true); }
   void ToLower() { qs_str_case(*this, false); }
};
inline SCString operator+(const char* a, const SCString& b) { SCString r(a); r += b; return r; }

// ---- SCDateTime: microseconds since 30.12.1899 -----------------------------------------------------------------------
#define SECONDS_PER_MINUTE 60
#define SECONDS_PER_HOUR 3600
#define SECONDS_PER_DAY 86400
#define MINUTES_PER_HOUR 60
#define MINUTES_PER_DAY 1440
#define HOURS_PER_DAY 24
#define DAYS_PER_WEEK 7
#define SUNDAY 0
#define MONDAY 1
#define TUESDAY 2
#define WEDNESDAY 3
#define THURSDAY 4
#define FRIDAY 5
#define SATURDAY 6
void qs_ymd(int date, int& year, int& month, int& day);
int qs_date(int year, int month, int day);
inline int HMS_TIME(int h, int m, int s) { return h * 3600 + m * 60 + s; }
inline int HMS_TIME(int h, int m) { return h * 3600 + m * 60; }
inline int YMD_DATE(int y, int m, int d) { return qs_date(y, m, d); }
class SCDateTime
{
public:
   long long qs_t;
   SCDateTime() : qs_t(0) {}
   SCDateTime(double days) : qs_t((long long)round(days * 86400000000.0)) {}
   SCDateTime(int date, int seconds) : qs_t(date * 86400000000LL + seconds * 1000000LL) {}
   SCDateTime(int h, int m, int s, int ms) : qs_t((h * 3600 + m * 60 + s) * 1000000LL + ms * 1000LL) {}
   SCDateTime(int y, int mo, int d, int h, int mi, int s) : qs_t(qs_date(y, mo, d) * 86400000000LL + (h * 3600 + mi * 60 + s) * 1000000LL) {}
   static SCDateTime qs_from(long long t) { SCDateTime r; r.qs_t = t; return r; }
   SCDateTime& operator=(double days) { qs_t = (long long)round(days * 86400000000.0); return *this; }
   double GetAsDouble() const { return qs_t / 86400000000.0; }
   operator double() const { return qs_t / 86400000000.0; }
   long long GetInternalDateTime() const { return qs_t; }
   int GetDate() const { return (int)(qs_t / 86400000000LL); }
   int GetTime() const { return (int)(qs_t % 86400000000LL / 1000000LL); }
   int GetTimeInSeconds() const { return GetTime(); }
   int GetTimeInSecondsWithoutMilliseconds() const { return GetTime(); }
   int GetTimeInMilliseconds() const { return (int)(qs_t % 86400000000LL / 1000LL); }
   int GetYear() const { int y, m, d; qs_ymd(GetDate(), y, m, d); return y; }
   int GetMonth() const { int y, m, d; qs_ymd(GetDate(), y, m, d); return m; }
   int GetDay() const { int y, m, d; qs_ymd(GetDate(), y, m, d); return d; }
   int GetHour() const { return GetTime() / 3600; }
   int GetMinute() const { return GetTime() / 60 % 60; }
   int GetSecond() const { return GetTime() % 60; }
   int GetMillisecond() const { return (int)(qs_t / 1000LL % 1000LL); }
   int GetMicrosecond() const { return (int)(qs_t % 1000000LL); }
   int GetDayOfWeek() const { return (GetDate() + 6) % 7; }
   void GetDateYMD(int& y, int& m, int& d) const { qs_ymd(GetDate(), y, m, d); }
   void GetTimeHMS(int& h, int& m, int& s) const { h = GetHour(); m = GetMinute(); s = GetSecond(); }
   void GetDateTimeYMDHMS(int& y, int& mo, int& d, int& h, int& m, int& s) const { GetDateYMD(y, mo, d); GetTimeHMS(h, m, s); }
   void GetDateTimeYMDHMS_MS(int& y, int& mo, int& d, int& h, int& m, int& s, int& ms) const { GetDateTimeYMDHMS(y, mo, d, h, m, s); ms = GetMillisecond(); }
   SCDateTime& SetDateTime(const SCDateTime& o) { qs_t = o.qs_t; return *this; }
   SCDateTime& SetDateTime(int date, int seconds) { qs_t = date * 86400000000LL + seconds * 1000000LL; return *this; }
   SCDateTime& SetDateTimeYMDHMS(int y, int mo, int d, int h, int m, int s) { return SetDateTime(qs_date(y, mo, d), h * 3600 + m * 60 + s); }
   SCDateTime& SetDate(int date) { qs_t = date * 86400000000LL + qs_t % 86400000000LL; return *this; }
   SCDateTime& SetDateYMD(int y, int m, int d) { return SetDate(qs_date(y, m, d)); }
   SCDateTime& SetTime(int seconds) { qs_t = qs_t / 86400000000LL * 86400000000LL + seconds * 1000000LL; return *this; }
   SCDateTime& SetTimeHMS(int h, int m, int s) { return SetTime(h * 3600 + m * 60 + s); }
   void Clear() { qs_t = 0; }
   bool IsUnset() const { return qs_t == 0; }
   bool IsDateSet() const { return GetDate() != 0; }
   bool IsWeekend() const { int w = GetDayOfWeek(); return w == 0 || w == 6; }
   bool IsSameTimeToSecond(const SCDateTime& o) const { return qs_t / 1000000LL == o.qs_t / 1000000LL; }
   bool IsSameTimeToMinute(const SCDateTime& o) const { return qs_t / 60000000LL == o.qs_t / 60000000LL; }
   SCDateTime& AddDays(int n) { qs_t += n * 86400000000LL; return *this; }
   SCDateTime& AddHours(int n) { qs_t += n * 3600000000LL; return *this; }
   SCDateTime& AddMinutes(int n) { qs_t += n * 60000000LL; return *this; }
   SCDateTime& AddSeconds(int n) { qs_t += n * 1000000LL; return *this; }
   SCDateTime& AddMilliseconds(int n) { qs_t += n * 1000LL; return *this; }
   SCDateTime& SubtractDays(int n) { return AddDays(-n); }
   SCDateTime& SubtractHours(int n) { return AddHours(-n); }
   SCDateTime& SubtractMinutes(int n) { return AddMinutes(-n); }
   SCDateTime& SubtractSeconds(int n) { return AddSeconds(-n); }
   time_t ToUNIXTime() const { return qs_t / 1000000LL - 25569LL * 86400; }
   long long ToUNIXTimeInMicroseconds() const { return qs_t - 25569LL * 86400000000LL; }
   long long ToUNIXTimeInMilliseconds() const { return qs_t / 1000LL - 25569LL * 86400000; }
   SCDateTime& operator+=(const SCDateTime& o) { qs_t += o.qs_t; return *this; }
   SCDateTime& operator-=(const SCDateTime& o) { qs_t -= o.qs_t; return *this; }
};
typedef SCDateTime SCDateTimeMS;
inline SCDateTime operator+(const SCDateTime& a, const SCDateTime& b) { return SCDateTime::qs_from(a.qs_t + b.qs_t); }
inline SCDateTime operator-(const SCDateTime& a, const SCDateTime& b) { return SCDateTime::qs_from(a.qs_t - b.qs_t); }
inline SCDateTime operator+(const SCDateTime& a, double b) { return a + SCDateTime(b); }
inline SCDateTime operator-(const SCDateTime& a, double b) { return a - SCDateTime(b); }
inline SCDateTime operator+(const SCDateTime& a, int b) { return a + SCDateTime((double)b); }
inline SCDateTime operator-(const SCDateTime& a, int b) { return a - SCDateTime((double)b); }
inline SCDateTime operator*(int n, const SCDateTime& a) { return SCDateTime::qs_from(a.qs_t * n); }
inline SCDateTime operator*(const SCDateTime& a, int n) { return SCDateTime::qs_from(a.qs_t * n); }
inline SCDateTime operator*(double n, const SCDateTime& a) { return SCDateTime::qs_from((long long)round(a.qs_t * n)); }
inline SCDateTime operator*(const SCDateTime& a, double n) { return SCDateTime::qs_from((long long)round(a.qs_t * n)); }
inline bool operator==(const SCDateTime& a, const SCDateTime& b) { return a.qs_t == b.qs_t; }
inline bool operator!=(const SCDateTime& a, const SCDateTime& b) { return a.qs_t != b.qs_t; }
inline bool operator<(const SCDateTime& a, const SCDateTime& b) { return a.qs_t < b.qs_t; }
inline bool operator<=(const SCDateTime& a, const SCDateTime& b) { return a.qs_t <= b.qs_t; }
inline bool operator>(const SCDateTime& a, const SCDateTime& b) { return a.qs_t > b.qs_t; }
inline bool operator>=(const SCDateTime& a, const SCDateTime& b) { return a.qs_t >= b.qs_t; }
#define QS_MIXED(op) \
   inline bool operator op(const SCDateTime& a, double b) { return a op SCDateTime(b); } \
   inline bool operator op(double a, const SCDateTime& b) { return SCDateTime(a) op b; } \
   inline bool operator op(const SCDateTime& a, int b) { return a op SCDateTime((double)b); } \
   inline bool operator op(int a, const SCDateTime& b) { return SCDateTime((double)a) op b; }
QS_MIXED(==) QS_MIXED(!=) QS_MIXED(<) QS_MIXED(<=) QS_MIXED(>) QS_MIXED(>=)
#undef QS_MIXED
#define DAYS SCDateTime(1, 0)
#define HOURS SCDateTime(0, 3600)
#define MINUTES SCDateTime(0, 60)
#define SECONDS SCDateTime(0, 1)
#define MILLISECONDS SCDateTime::qs_from(1000)
#define MICROSECONDS SCDateTime::qs_from(1)
#define TIME_TO_HMS(t, h, m, s) ((h) = (t) / 3600, (m) = (t) / 60 % 60, (s) = (t) % 60)
#define DATE_TO_YMD(date, y, m, d) qs_ymd((date), (y), (m), (d))
#define DATETIME_TO_YMDHMS(dt, y, mo, d, h, m, s) (SCDateTime(dt).GetDateTimeYMDHMS((y), (mo), (d), (h), (m), (s)))
#define COMBINE_DATE_TIME(d, t) SCDateTime((d), (t))
#define SECONDS_TO_TIME(s) (s)
inline int DAY_OF_WEEK(const SCDateTime& d) { return d.GetDayOfWeek(); }
enum { FLAG_DT_YEAR = 1, FLAG_DT_MONTH = 2, FLAG_DT_DAY = 4, FLAG_DT_HOUR = 8, FLAG_DT_MINUTE = 16, FLAG_DT_SECOND = 32,
       FLAG_DT_PLUS_WITH_TIME = 64, FLAG_DT_NO_ZERO_PADDING_FOR_DATE = 128, FLAG_DT_HIDE_SECONDS_IF_ZERO = 256, FLAG_DT_NO_HOUR_PADDING = 512,
       FLAG_DT_MILLISECOND = 1024, FLAG_DT_COMPACT_DATE = 2048, FLAG_DT_MICROSECOND = 4096, FLAG_DT_COMPLETE_DATE = 7, FLAG_DT_COMPLETE_TIME = 56,
       FLAG_DT_COMPLETE_DATETIME = 63, FLAG_DT_COMPLETE_DATETIME_MS = 63 + 1024, FLAG_DT_COMPLETE_DATETIME_US = 63 + 1024 + 4096 };

// ---- arrays ---------------------------------------------------------------------------------------------------------
float& qs_at(void* const& h, int i); int qs_size(void* const& h);
class SCFloatArray
{
public:
   void* h;
   SCFloatArray() : h(0) {}
   float& operator[](int i) { return qs_at(h, i); }
   const float& operator[](int i) const { return qs_at(h, i); }
   float& ElementAt(int i) { return qs_at(h, i); }
   int GetArraySize() const { return qs_size(h); }
};
typedef SCFloatArray& SCFloatArrayRef;
SCDateTime& qs_time_at(void* const& h, int i);
class SCDateTimeArray
{
public:
   void* h;
   SCDateTimeArray() : h(0) {}
   SCDateTime& operator[](int i) { return qs_time_at(h, i); }
   const SCDateTime& operator[](int i) const { return qs_time_at(h, i); }
   SCDateTime& ElementAt(int i) { return qs_time_at(h, i); }
   int DateAt(int i) const { return qs_time_at(h, i).GetDate(); }
   int TimeAt(int i) const { return qs_time_at(h, i).GetTime(); }
   int GetArraySize() const { return qs_size(h); }
};
typedef SCDateTimeArray& SCDateTimeArrayRef;
unsigned int& qs_color_at(void* const& h, int i);
class SCColorArray
{
public:
   void* h;
   SCColorArray() : h(0) {}
   unsigned int& operator[](int i) { return qs_color_at(h, i); }
   int GetArraySize() const { return qs_size(h); }
};
typedef SCColorArray& SCColorArrayRef;
enum { SC_OPEN = 0, SC_HIGH = 1, SC_LOW = 2, SC_LAST = 3, SC_CLOSE = 3, SC_VOLUME = 4, SC_NUM_TRADES = 5, SC_OPEN_INTEREST = 5, SC_OHLC = 6,
       SC_OHLC_AVG = 6, SC_HLC = 7, SC_HLC_AVG = 7, SC_HL = 8, SC_HL_AVG = 8, SC_BIDVOL = 9, SC_ASKVOL = 10, SC_UPVOL = 11, SC_DOWNVOL = 12,
       SC_BIDNT = 13, SC_ASKNT = 14, SC_BIDASKDIFFHIGH = 15, SC_BIDASKDIFFLOW = 16, SC_ASKBIDDIFFHIGH = 15, SC_ASKBIDDIFFLOW = 16,
       SC_ASKBIDNTDIFFHIGH = 17, SC_ASKBIDNTDIFFLOW = 18, SC_RENKO_OPEN = 21, SC_RENKO_CLOSE = 22 };
class SCBaseData
{
public:
   SCFloatArray a[24];
   SCFloatArrayRef operator[](int i) { return a[i]; }
   int GetArraySize() const { return qs_size(a[3].h); }
};
typedef SCBaseData& SCBaseDataRef;
typedef SCBaseData SCGraphData;
typedef SCBaseData& SCGraphDataRef;

// ---- subgraphs and inputs -------------------------------------------------------------------------------------------
enum SubgraphDrawStyles { DRAWSTYLE_LINE, DRAWSTYLE_BAR, DRAWSTYLE_POINT, DRAWSTYLE_DASH, DRAWSTYLE_HIDDEN, DRAWSTYLE_IGNORE, DRAWSTYLE_STAIR,
   DRAWSTYLE_SQUARE, DRAWSTYLE_STAR, DRAWSTYLE_PLUS, DRAWSTYLE_ARROW_UP, DRAWSTYLE_ARROW_DOWN, DRAWSTYLE_ARROW_LEFT, DRAWSTYLE_ARROW_RIGHT,
   DRAWSTYLE_FILL_TOP, DRAWSTYLE_FILL_BOTTOM, DRAWSTYLE_FILL_TOP_TRANSPARENT, DRAWSTYLE_FILL_BOTTOM_TRANSPARENT, DRAWSTYLE_FILLRECTTOP,
   DRAWSTYLE_FILLRECTBOTTOM, DRAWSTYLE_FILLRECTTOP_TRANSPARENT, DRAWSTYLE_FILLRECTBOTTOM_TRANSPARENT, DRAWSTYLE_COLOR_BAR, DRAWSTYLE_BOX_TOP,
   DRAWSTYLE_BOX_BOTTOM, DRAWSTYLE_COLOR_BAR_HOLLOW, DRAWSTYLE_COLOR_BAR_CANDLE_FILL, DRAWSTYLE_CUSTOM_TEXT, DRAWSTYLE_BAR_TOP,
   DRAWSTYLE_BAR_BOTTOM, DRAWSTYLE_LINE_SKIP_ZEROS, DRAWSTYLE_TRANSPARENT_FILL_TOP, DRAWSTYLE_TRANSPARENT_FILL_BOTTOM, DRAWSTYLE_TEXT,
   DRAWSTYLE_POINT_ON_LOW, DRAWSTYLE_POINT_ON_HIGH, DRAWSTYLE_TRIANGLE_UP, DRAWSTYLE_TRIANGLE_DOWN, DRAWSTYLE_DIAMOND, DRAWSTYLE_LEFT_PRICE_BAR_DASH,
   DRAWSTYLE_RIGHT_PRICE_BAR_DASH, DRAWSTYLE_X, DRAWSTYLE_CUSTOM_VALUE_AT_Y, DRAWSTYLE_LINE_AT_LAST_BAR_TO_EDGE, DRAWSTYLE_SUBGRAPH_NAME_AND_VALUE_LABELS_ONLY,
   DRAWSTYLE_ARROWUP = DRAWSTYLE_ARROW_UP, DRAWSTYLE_ARROWDOWN = DRAWSTYLE_ARROW_DOWN, DRAWSTYLE_POINTLOW = DRAWSTYLE_POINT_ON_LOW,
   DRAWSTYLE_POINTHIGH = DRAWSTYLE_POINT_ON_HIGH, DRAWSTYLE_TRIANGLEUP = DRAWSTYLE_TRIANGLE_UP, DRAWSTYLE_TRIANGLEDOWN = DRAWSTYLE_TRIANGLE_DOWN };
enum SubgraphLineStyles { LINESTYLE_UNSET = -1, LINESTYLE_SOLID, LINESTYLE_DASH, LINESTYLE_DOT, LINESTYLE_DASHDOT, LINESTYLE_DASHDOTDOT, LINESTYLE_ALTERNATE };
enum { SUBGRAPH_EXTRA_ARRAYS = 12, SC_SUBGRAPHS_AVAILABLE = 60, SC_INPUTS_AVAILABLE = 128, MAX_STUDY_LENGTH = 1000000 };
enum { LL_DISPLAY_NAME = 1, LL_NAME_ALIGN_CENTER = 2, LL_NAME_ALIGN_FAR_RIGHT = 4, LL_NAME_ALIGN_ABOVE = 8, LL_NAME_ALIGN_BELOW = 16,
       LL_NAME_ALIGN_RIGHT = 32, LL_NAME_ALIGN_VALUES_SCALE = 64, LL_NAME_ALIGN_LEFT_EDGE = 128, LL_DISPLAY_VALUE = 256, LL_VALUE_ALIGN_CENTER = 512,
       LL_VALUE_ALIGN_FAR_RIGHT = 1024, LL_VALUE_ALIGN_ABOVE = 2048, LL_VALUE_ALIGN_BELOW = 4096, LL_VALUE_ALIGN_RIGHT = 8192,
       LL_VALUE_ALIGN_VALUES_SCALE = 16384, LL_VALUE_ALIGN_LEFT_EDGE = 32768, LL_NAME_ALIGN_LEFT = 65536, LL_VALUE_ALIGN_LEFT = 131072,
       LL_NAME_ALIGN_DOM_LABELS_COLUMN = 262144, LL_VALUE_ALIGN_DOM_LABELS_COLUMN = 524288, LL_NAME_REVERSE_COLORS = 1048576, LL_VALUE_REVERSE_COLORS_INV = 2097152 };
enum { AUTOCOLOR_NONE, AUTOCOLOR_SLOPE, AUTOCOLOR_POSNEG, AUTOCOLOR_BASEGRAPH, SNV_DISPLAY_IN_WINDOWS = 1, SNV_DISPLAY_IN_DATA_LINE = 2 };
class SCExtraArrays { public: SCFloatArray a[SUBGRAPH_EXTRA_ARRAYS]; SCFloatArrayRef operator[](int i) { return a[i]; } };
class SCSubgraph
{
public:
   SCString Name; int PrimaryColor; int SecondaryColor; int SecondaryColorUsed; int DrawStyle; int LineStyle; int LineWidth; int DrawZeros;
   int GraphicalDisplacement; int AutoColoring; int LineLabel; int DisplayNameValueInWindowsFlags; int DisplayNameValueInDataLine; int UseStudySpreadsheetSettings;
   SCString TextDrawStyleText; SCString ShortName; int IncludeInStudySummary; int IncludeInSpreadsheet; int UseTransparentLabelBackground;
   float GradientAngleUnit; float GradientAngleMax;
   SCFloatArray Data; SCColorArray DataColor; SCExtraArrays Arrays;
   SCSubgraph() : PrimaryColor(0), SecondaryColor(0), SecondaryColorUsed(0), DrawStyle(0), LineStyle(0), LineWidth(1), DrawZeros(0),
      GraphicalDisplacement(0), AutoColoring(0), LineLabel(0), DisplayNameValueInWindowsFlags(0), DisplayNameValueInDataLine(1), UseStudySpreadsheetSettings(0),
      IncludeInStudySummary(0), IncludeInSpreadsheet(0), UseTransparentLabelBackground(0), GradientAngleUnit(0), GradientAngleMax(0) {}
   float& operator[](int i) { return Data[i]; }
   operator SCFloatArrayRef() { return Data; }
   int GetArraySize() const { return Data.GetArraySize(); }
};
typedef SCSubgraph& SCSubgraphRef;
class SCSubgraphArray { public: SCSubgraph a[SC_SUBGRAPHS_AVAILABLE]; SCSubgraphRef operator[](int i) { return a[i]; } };

struct s_ChartStudySubgraphValues
{
   int ChartNumber; int StudyID; int SubgraphIndex;
   s_ChartStudySubgraphValues() : ChartNumber(0), StudyID(0), SubgraphIndex(0) {}
   s_ChartStudySubgraphValues(int c, int s, int g) : ChartNumber(c), StudyID(s), SubgraphIndex(g) {}
};
class SCInput;
void qs_choice(const SCString& list, int index, SCString& to);
class SCInput
{
public:
   SCString Name; int DisplayOrder; int qs_kind; double qs_v; double qs_v2; double qs_v3; SCString qs_s; SCString qs_list;
   SCInput() : DisplayOrder(0), qs_kind(0), qs_v(0), qs_v2(0), qs_v3(0) {}
   SCInput& qs_set(int kind, double v) { qs_kind = kind; qs_v = v; return *this; }
   double qs_get() const { return qs_v; }
   SCInput& SetInt(int v) { return qs_set(1, v); }
   int GetInt() const { return (int)qs_get(); }
   SCInput& SetIntLimits(int, int) { return *this; }
   SCInput& SetFloat(float v) { return qs_set(2, v); }
   float GetFloat() const { return (float)qs_get(); }
   SCInput& SetFloatLimits(float, float) { return *this; }
   SCInput& SetDouble(double v) { return qs_set(2, v); }
   double GetDouble() const { return qs_get(); }
   SCInput& SetDoubleLimits(double, double) { return *this; }
   SCInput& SetYesNo(unsigned int v) { return qs_set(3, v != 0); }
   unsigned int GetYesNo() const { return (unsigned int)(qs_get() != 0); }
   bool GetBoolean() const { return qs_get() != 0; }
   #define BooleanValue GetBoolean()   // the field of the platform's own class, read only
   SCInput& SetInputDataIndex(unsigned int v) { return qs_set(4, v); }
   unsigned int GetInputDataIndex() const { return (unsigned int)qs_get(); }
   SCInput& SetMovAvgType(unsigned int v) { return qs_set(5, v); }
   unsigned int GetMovAvgType() const { return (unsigned int)qs_get(); }
   SCInput& SetDate(int v) { return qs_set(6, v); }
   int GetDate() const { return (int)qs_get(); }
   SCInput& SetTime(int v) { return qs_set(7, v); }
   int GetTime() const { return (int)qs_get(); }
   SCInput& SetTimeAsSCDateTime(const SCDateTime& v) { return qs_set(7, v.GetTime()); }
   SCDateTime GetTimeAsSCDateTime() const { return SCDateTime(0, GetTime()); }
   SCInput& SetDateTime(const SCDateTime& v) { return qs_set(8, v.GetAsDouble()); }
   SCDateTime GetDateTime() const { return SCDateTime(qs_get()); }
   SCInput& SetColor(unsigned int v) { return qs_set(9, v); }
   SCInput& SetColor(int r, int g, int b) { return qs_set(9, RGB(r, g, b)); }
   unsigned int GetColor() const { return (unsigned int)qs_get(); }
   SCInput& SetCustomInputStrings(const char* list) { qs_list = list; if (qs_kind != 10) qs_set(10, 0); return *this; }
   SCInput& SetCustomInputIndex(int v) { return qs_set(10, v); }
   unsigned int GetIndex() const { return (unsigned int)qs_get(); }
   SCString GetSelectedCustomString() const { SCString r; qs_choice(qs_list, GetIndex(), r); return r; }
   SCInput& SetTimePeriodType(unsigned int v) { return qs_set(11, v); }
   unsigned int GetTimePeriodType() const { return (unsigned int)qs_get(); }
   SCInput& SetAlertSoundNumber(int v) { return qs_set(12, v); }
   unsigned int GetAlertSoundNumber() const { return (unsigned int)qs_get(); }
   SCInput& SetStudyID(unsigned int v) { return qs_set(13, v); }
   unsigned int GetStudyID() const { return (unsigned int)qs_get(); }
   SCInput& SetChartNumber(int v) { return qs_set(14, v); }
   int GetChartNumber() const { return qs_kind == 14 ? (int)qs_get() : (int)qs_v3; }
   SCInput& SetStudySubgraphValues(int id, int sub) { qs_v2 = sub; return qs_set(15, id); }
   SCInput& SetChartStudyValues(int chart, int id) { qs_v3 = chart; return qs_set(16, id); }
   SCInput& SetChartStudySubgraphValues(int chart, int id, int sub) { qs_v3 = chart; qs_v2 = sub; return qs_set(17, id); }
   unsigned int GetSubgraphIndex() const { return (unsigned int)qs_v2; }
   s_ChartStudySubgraphValues GetChartStudySubgraphValues() const { return s_ChartStudySubgraphValues((int)qs_v3, GetStudyID(), (int)qs_v2); }
   void GetChartStudySubgraphValues(int& chart, int& id, int& sub) const { chart = (int)qs_v3; id = GetStudyID(); sub = (int)qs_v2; }
   void GetChartStudyValues(int& chart, int& id) const { chart = (int)qs_v3; id = GetStudyID(); }
   SCInput& SetString(const char* v) { qs_s = v; return qs_set(18, 0); }
   const char* GetString() { return qs_s.GetChars(); }
   SCInput& SetPathAndFileName(const char* v) { return SetString(v); }
   const char* GetPathAndFileName() { return GetString(); }
   SCInput& SetDescription(const char*) { return *this; }
   SCInput& SetAsInstructions(const char*) { return *this; }
};
typedef SCInput& SCInputRef;
class SCInputArray { public: SCInput a[SC_INPUTS_AVAILABLE]; SCInputRef operator[](int i) { return a[i]; } };

// ---- trading --------------------------------------------------------------------------------------------------------
enum SCOrderTypeEnum { SCT_ORDERTYPE_MARKET, SCT_ORDERTYPE_LIMIT, SCT_ORDERTYPE_STOP, SCT_ORDERTYPE_STOP_LIMIT, SCT_ORDERTYPE_MARKET_IF_TOUCHED,
   SCT_ORDERTYPE_LIMIT_IF_TOUCHED, SCT_ORDERTYPE_LIMIT_CHASE, SCT_ORDERTYPE_LIMIT_TOUCH_CHASE, SCT_ORDERTYPE_TRAILING_STOP, SCT_ORDERTYPE_TRAILING_STOP_LIMIT,
   SCT_ORDERTYPE_TRIGGERED_TRAILING_STOP_3_OFFSETS, SCT_ORDERTYPE_TRIGGERED_TRAILING_STOP_LIMIT_3_OFFSETS, SCT_ORDERTYPE_STEP_TRAILING_STOP,
   SCT_ORDERTYPE_STEP_TRAILING_STOP_LIMIT, SCT_ORDERTYPE_TRIGGERED_STEP_TRAILING_STOP, SCT_ORDERTYPE_TRIGGERED_STEP_TRAILING_STOP_LIMIT,
   SCT_ORDERTYPE_OCO_LIMIT_STOP, SCT_ORDERTYPE_OCO_LIMIT_STOP_LIMIT, SCT_ORDERTYPE_OCO_BUY_STOP_SELL_STOP, SCT_ORDERTYPE_OCO_BUY_STOP_LIMIT_SELL_STOP_LIMIT,
   SCT_ORDERTYPE_OCO_BUY_LIMIT_SELL_LIMIT, SCT_ORDERTYPE_LIMIT_CLOSE, SCT_ORDERTYPE_MARKET_LIMIT, SCT_ORDERTYPE_MARKET_CLOSE, SCT_ORDERTYPE_LIMIT_TOUCH_CHASE_DAY,
   SCT_MARKET = SCT_ORDERTYPE_MARKET, SCT_LIMIT = SCT_ORDERTYPE_LIMIT, SCT_STOP = SCT_ORDERTYPE_STOP, SCT_STOPLIMIT = SCT_ORDERTYPE_STOP_LIMIT };
enum SCTimeInForceEnum { SCT_TIF_UNSET, SCT_TIF_DAY, SCT_TIF_GOOD_TILL_CANCELED, SCT_TIF_GOOD_TILL_DATE_TIME, SCT_TIF_IMMEDIATE_OR_CANCEL,
   SCT_TIF_ALL_OR_NONE, SCT_TIF_FILL_OR_KILL, SCT_TIF_GTC = SCT_TIF_GOOD_TILL_CANCELED };
enum SCOrderStatusCodeEnum { SCT_OSC_UNSPECIFIED, SCT_OSC_ORDERSENT, SCT_OSC_PENDINGOPEN, SCT_OSC_OPEN, SCT_OSC_PENDINGMODIFY, SCT_OSC_PENDINGCANCEL,
   SCT_OSC_FILLED, SCT_OSC_CANCELED, SCT_OSC_ERROR, SCT_OSC_PENDING_CHILD_CLIENT, SCT_OSC_PENDING_CHILD_SERVER };
enum BuySellEnum { BSE_UNDEFINED, BSE_BUY, BSE_SELL };
enum MoveToBreakevenActionTypeEnum { MOVETO_BE_ACTION_TYPE_NONE, MOVETO_BE_ACTION_TYPE_OFFSET_TRIGGERED, MOVETO_BE_ACTION_TYPE_OCO_GROUP_TRIGGERED,
   MOVETO_BE_ACTION_TYPE_TRAIL_TO_BREAKEVEN, MOVETO_BE_ACTION_TYPE_TRAIL_TO_BREAKEVEN_OFFSET_TRIGGERED };
enum OCOGroupEnum { OCO_GROUP_1, OCO_GROUP_2, OCO_GROUP_3, OCO_GROUP_4, OCO_GROUP_5 };
enum { SCTRADING_ORDER_ERROR = -1, SCTRADING_NOT_OCO_ORDER_TYPE = -2, SCTRADING_ATTACHED_ORDER_OFFSET_NOT_SUPPORTED_WITH_MARKET_PARENT = -3,
   SCTRADING_UNSUPPORTED_ATTACHED_ORDER = -4, SCTRADING_SYMBOL_SETTINGS_NOT_FOUND = -5, SCTRADING_NO_STUDY_ID = -6, SCT_SKIPPED_FULL_RECALC = -8999,
   SCT_SKIPPED_ONLY_ONE_TRADE_PER_BAR = -8998, SCT_SKIPPED_INVALID_INDEX_SPECIFIED = -8997, SCT_SKIPPED_TOO_MANY_NEW_BARS_DURING_UPDATE = -8996,
   SCT_SKIPPED_DOWNLOADING_HISTORICAL_DATA = -8995, SCT_SKIPPED_AUTO_TRADING_DISABLED = -8994 };
inline bool IsWorkingOrderStatus(int code)
{ return code == SCT_OSC_ORDERSENT || code == SCT_OSC_PENDINGOPEN || code == SCT_OSC_OPEN || code == SCT_OSC_PENDINGMODIFY || code == SCT_OSC_PENDINGCANCEL
      || code == SCT_OSC_PENDING_CHILD_CLIENT || code == SCT_OSC_PENDING_CHILD_SERVER; }
inline bool IsWorkingOrderStatusIgnorePendingChildren(int code)
{ return IsWorkingOrderStatus(code) && code != SCT_OSC_PENDING_CHILD_CLIENT && code != SCT_OSC_PENDING_CHILD_SERVER; }
struct s_MoveToBreakEven
{
   int Type; int BreakEvenLevelOffsetInTicks; int TriggerOffsetInTicks; int TriggerOCOGroup;
   s_MoveToBreakEven() : Type(0), BreakEvenLevelOffsetInTicks(0), TriggerOffsetInTicks(0), TriggerOCOGroup(0) {}
};
struct s_SCNewOrder
{
   double Price1; double Price2; double OrderQuantity; int OrderType; int TimeInForce; int InternalOrderID; int InternalOrderID2;
   int Target1InternalOrderID; int Target2InternalOrderID; int Target3InternalOrderID; int Target4InternalOrderID; int Target5InternalOrderID;
   int Stop1InternalOrderID; int Stop2InternalOrderID; int Stop3InternalOrderID; int Stop4InternalOrderID; int Stop5InternalOrderID; int StopAllInternalOrderID;
   SCString TextTag; SCString Symbol; SCString TradeAccount; SCString OrderID; SCDateTime GoodTillDateTime;
   double Target1Offset; double Target2Offset; double Target3Offset; double Target4Offset; double Target5Offset;
   double Stop1Offset; double Stop2Offset; double Stop3Offset; double Stop4Offset; double Stop5Offset; double StopAllOffset;
   double Target1Price; double Target2Price; double Target3Price; double Target4Price; double Target5Price;
   double Stop1Price; double Stop2Price; double Stop3Price; double Stop4Price; double Stop5Price; double StopAllPrice;
   double Target1Offset_2; double Target2Offset_2; double Target3Offset_2; double Target4Offset_2; double Target5Offset_2;
   double Stop1Offset_2; double Stop2Offset_2; double Stop3Offset_2; double Stop4Offset_2; double Stop5Offset_2; double StopAllOffset_2;
   double Target1Price_2; double Target2Price_2; double Target3Price_2; double Target4Price_2; double Target5Price_2;
   double Stop1Price_2; double Stop2Price_2; double Stop3Price_2; double Stop4Price_2; double Stop5Price_2; double StopAllPrice_2;
   double OCOGroup1Quantity; double OCOGroup2Quantity; double OCOGroup3Quantity; double OCOGroup4Quantity; double OCOGroup5Quantity;
   int AttachedOrderTarget1Type; int AttachedOrderTarget2Type; int AttachedOrderTarget3Type; int AttachedOrderTarget4Type; int AttachedOrderTarget5Type;
   int AttachedOrderStop1Type; int AttachedOrderStop2Type; int AttachedOrderStop3Type; int AttachedOrderStop4Type; int AttachedOrderStop5Type;
   int AttachedOrderStopAllType;
   double TrailStopStepPriceAmount; double TriggeredTrailStopTriggerPriceOffset; double TriggeredTrailStopTrailPriceOffset;
   s_MoveToBreakEven MoveToBreakEven; int AttachedOrderMaximumChase; double StopLimitOrderLimitOffset; double StopLimitOrderLimitOffsetForAttachedOrders;
   int SubmitAsHeldOrder; int DoNotUseAttachedOrders;
   s_SCNewOrder()
   {
      qs_reset();
      TimeInForce = SCT_TIF_DAY;
      AttachedOrderTarget1Type = AttachedOrderTarget2Type = AttachedOrderTarget3Type = AttachedOrderTarget4Type = AttachedOrderTarget5Type = SCT_ORDERTYPE_LIMIT;
      AttachedOrderStop1Type = AttachedOrderStop2Type = AttachedOrderStop3Type = AttachedOrderStop4Type = AttachedOrderStop5Type = AttachedOrderStopAllType = SCT_ORDERTYPE_STOP;
   }
   void Reset() { *this = s_SCNewOrder(); }
   void qs_reset();
};
struct s_SCPositionData
{
   SCString Symbol; SCString TradeAccount; double PositionQuantity; double PositionQuantityWithAllWorkingOrders; double PositionQuantityWithExitWorkingOrders;
   int WorkingOrdersExist; int NonAttachedWorkingOrdersExist; double AllWorkingBuyOrdersQuantity; double AllWorkingSellOrdersQuantity;
   double AveragePrice; double AllocatedMargin; double OpenProfitLoss; double CumulativeProfitLoss; double DailyProfitLoss; double DailyTotalQuantityFilled;
   double MaximumOpenPositionLoss; double MaximumOpenPositionProfit; double LastTradeProfitLoss; double LastTradeQuantity; double LastFillPrice; double LastFillQuantity;
   SCDateTime LastFillDateTime; SCDateTime LastEntryDateTime; SCDateTime LastExitDateTime; double PriorPositionQuantity; double TotalFilledQuantity;
   double PositionHighDuringPosition; double PositionLowDuringPosition; double PriceHighDuringPosition; double PriceLowDuringPosition;
   int IsSimulated;
   s_SCPositionData() { qs_reset(); }
   void Reset() { *this = s_SCPositionData(); }
   void qs_reset();
};
struct s_SCTradeOrder
{
   int InternalOrderID; int ParentInternalOrderID; int LinkID; int OCOSiblingInternalOrderID; int OrderStatusCode; int BuySell; int OrderTypeAsInt; SCString OrderType;
   SCString Symbol; SCString TradeAccount; SCString TextTag; SCString LastActivityOrderActionSource; SCString OrderActionSource; double Price1; double Price2;
   double OrderQuantity; double FilledQuantity; double AvgFillPrice; double LastFillPrice; double LastFillQuantity; double LastModifyPrice1; double LastModifyQuantity;
   SCDateTime EntryDateTime; SCDateTime LastActivityTime; SCDateTime LastFillDateTime; int IsSimulated; int TimeInForce;
   int TargetChildInternalOrderID; int StopChildInternalOrderID; int EstimatedPositionInQueue;
   s_SCTradeOrder() { qs_reset(); }
   void Reset() { *this = s_SCTradeOrder(); }
   bool IsWorking() const { return OrderStatusCode == SCT_OSC_ORDERSENT || OrderStatusCode == SCT_OSC_PENDINGOPEN || OrderStatusCode == SCT_OSC_OPEN
         || OrderStatusCode == SCT_OSC_PENDINGMODIFY || OrderStatusCode == SCT_OSC_PENDINGCANCEL; }
   bool IsAttachedOrder() const { return ParentInternalOrderID != 0; }
   void qs_reset();
};
struct s_SCOrderFillData
{
   SCString Symbol; SCString TradeAccount; int InternalOrderID; SCDateTime FillDateTime; int BuySell; double Quantity; double FillPrice; double TradePositionQuantity;
   SCString FillExecutionServiceID; int IsSimulated;
   s_SCOrderFillData() { qs_reset(); }
   void qs_reset();
};
struct s_ACSTrade
{
   SCDateTime OpenDateTime; SCDateTime CloseDateTime; int TradeType; double TradeQuantity; double MaxClosedQuantity; double MaxOpenQuantity; double EntryPrice; double ExitPrice;
   double TradeProfitLoss; double MaximumOpenPositionLoss; double MaximumOpenPositionProfit; double FlatToFlatMaximumOpenPositionProfit; double FlatToFlatMaximumOpenPositionLoss;
   double Commission; int IsTradeClosed; SCString Note;
   s_ACSTrade() { qs_reset(); }
   void qs_reset();
};
namespace n_ACSIL
{
   enum TradeStatisticsTypeEnum { STATS_TYPE_ALL_TRADES, STATS_TYPE_SIMULATED_TRADES, STATS_TYPE_NON_SIMULATED_TRADES, STATS_TYPE_DAILY_ALL_TRADES,
      STATS_TYPE_DAILY_SIMULATED_TRADES, STATS_TYPE_DAILY_NON_SIMULATED_TRADES };
   struct s_TradeStatistics
   {
      double ClosedTradesProfitLoss; double ClosedTradesTotalProfit; double ClosedTradesTotalLoss; double ProfitFactor; double EquityPeak; double EquityValley;
      double MaximumRunup; double MaximumDrawdown; int TotalTrades; int TotalWinningTrades; int TotalLosingTrades; double PercentProfitable;
      double AverageTradeProfitLoss; double AverageWinningTrade; double AverageLosingTrade; double TotalQuantity; double TotalCommissions; int LongTrades; int ShortTrades;
      double WinningLongTrades; double WinningShortTrades; double OpenPositionProfitLoss; double MaximumDailyLoss;
      s_TradeStatistics() { qs_reset(); }
      void qs_reset();
   };
   struct s_BarPeriod
   {
      int ChartDataType; int HistoricalChartBarPeriodType; int HistoricalChartDaysPerBar; int IntradayChartBarPeriodType; int IntradayChartBarPeriodParameter1;
      int IntradayChartBarPeriodParameter2; int IntradayChartBarPeriodParameter3; int IntradayChartBarPeriodParameter4; int ACSILCustomChartStudyID;
      s_BarPeriod() : ChartDataType(2), HistoricalChartBarPeriodType(0), HistoricalChartDaysPerBar(1), IntradayChartBarPeriodType(0),
         IntradayChartBarPeriodParameter1(0), IntradayChartBarPeriodParameter2(0), IntradayChartBarPeriodParameter3(0), IntradayChartBarPeriodParameter4(0),
         ACSILCustomChartStudyID(0) {}
      bool AreTimeBars() const { return IntradayChartBarPeriodType == 0; }
   };
   enum ChartReplayModeEnum { REPLAY_MODE_UNSET, REPLAY_MODE_STANDARD, REPLAY_MODE_ACCURATE_TRADING_SYSTEM_BACK_TEST, REPLAY_MODE_CALCULATE_SAME_AS_REAL_TIME,
      REPLAY_MODE_CALCULATE_AT_EVERY_TICK };
   struct s_ChartReplayParameters
   {
      int ChartNumber; float ReplaySpeed; SCDateTime StartDateTime; int SkipEmptyPeriods; ChartReplayModeEnum ReplayMode;
      int ClearExistingTradeSimulationDataForSymbolAndTradeAccount;
      s_ChartReplayParameters() : ChartNumber(0), ReplaySpeed(1), SkipEmptyPeriods(0), ReplayMode(REPLAY_MODE_UNSET),
         ClearExistingTradeSimulationDataForSymbolAndTradeAccount(0) {}
   };
   struct s_MarketOrderData { unsigned long long OrderID; unsigned int OrderQuantity; s_MarketOrderData() : OrderID(0), OrderQuantity(0) {} };
   enum { VWAP_IGNORE_TIME_PERIOD_TYPE_AND_LENGTH_INPUT_INDEX = 40 };
   enum TradingEvaluatorNameEnum { NAME_UNSET };
}
enum { CROSS_FROM_TOP = 1, CROSS_FROM_BOTTOM = -1, NO_CROSS = 0 };
enum { BHCS_BAR_HAS_NOT_CLOSED = 1, BHCS_BAR_HAS_CLOSED = 2, BHCS_SET_DEFAULTS = 3 };
enum { MOVAVGTYPE_EXPONENTIAL, MOVAVGTYPE_LINEARREGRESSION, MOVAVGTYPE_SIMPLE, MOVAVGTYPE_WEIGHTED, MOVAVGTYPE_WILDERS, MOVAVGTYPE_SIMPLE_SKIP_ZEROS,
       MOVAVGTYPE_SMOOTHED, MOVAVGTYPE_NUMBER_OF_AVERAGES };
enum { STD_PREC_LEVEL, LOW_PREC_LEVEL, VERY_LOW_PREC_LEVEL };
enum { VALUEFORMAT_INHERITED = -1, VALUEFORMAT_WHOLE_NUMBER = 0, VALUEFORMAT_2_DECIMAL = 2 };
enum { SCALE_LINEAR, SCALE_LOGARITHMIC, SCALE_AUTO, SCALE_USERDEFINED, SCALE_INDEPENDENT, SCALE_SAMEASREGION, SCALE_CONSTRANGE, SCALE_CONSTRANGECENTER,
       SCALE_ZEROBASED, SCALE_POSITIVE, SCALE_NEGATIVE };
enum OperatorEnum { NOT_EQUAL_OPERATOR, LESS_EQUAL_OPERATOR, GREATER_EQUAL_OPERATOR, CROSS_EQUAL_OPERATOR, CROSS_OPERATOR, EQUAL_OPERATOR, LESS_OPERATOR, GREATER_OPERATOR,
   CROSS_ABOVE_OPERATOR, CROSS_BELOW_OPERATOR };
enum { REPLAY_STOPPED, REPLAY_RUNNING, REPLAY_PAUSED };
enum ServerConnectionStateEnum { SCS_DISCONNECTED, SCS_CONNECTING, SCS_RECONNECTING, SCS_CONNECTED, SCS_CONNECTION_LOST, SCS_DISCONNECTING };
enum { SC_NO, SC_YES };
enum { TIME_PERIOD_LENGTH_UNIT_MINUTES, TIME_PERIOD_LENGTH_UNIT_DAYS, TIME_PERIOD_LENGTH_UNIT_WEEKS, TIME_PERIOD_LENGTH_UNIT_MONTHS, TIME_PERIOD_LENGTH_UNIT_YEARS,
       TIME_PERIOD_LENGTH_UNIT_QUARTERS };
enum { VWAP_TIME_PERIOD_TYPE_INPUT_INDEX = 1, VWAP_TIME_PERIOD_LENGTH_INPUT_INDEX = 2 };
enum IntradayBarPeriodTypeEnum { IBPT_DAYS_MINS_SECS, IBPT_VOLUME_PER_BAR, IBPT_NUM_TRADES_PER_BAR, IBPT_RANGE_IN_TICKS_STANDARD, IBPT_RANGE_IN_TICKS_NEWBAR_ON_RANGEMET,
   IBPT_RANGE_IN_TICKS_TRUE, IBPT_RANGE_IN_TICKS_FILL_GAPS, IBPT_REVERSAL_IN_TICKS, IBPT_RENKO_IN_TICKS, IBPT_DELTA_VOLUME_PER_BAR, IBPT_FLEX_RENKO_IN_TICKS,
   IBPT_RANGE_IN_TICKS_OPEN_EQUAL_CLOSE, IBPT_PRICE_CHANGES_PER_BAR, IBPT_MONTHS_PER_BAR, IBPT_POINT_AND_FIGURE, IBPT_FLEX_RENKO_IN_TICKS_INVERSE_SETTINGS,
   IBPT_ALIGNED_RENKO, IBPT_RANGE_IN_TICKS_NEW_BAR_ON_RANGE_MET_OPEN_EQUALS_PRIOR_CLOSE, IBPT_ACSIL_CUSTOM };
enum IntradayFileLockActionEnum { IFLA_NO_CHANGE, IFLA_LOCK_READ_HOLD, IFLA_RELEASE_AFTER_READ, IFLA_LOCK_READ_RELEASE };
enum TimeZonesEnum { TIMEZONE_NOT_SPECIFIED, TIMEZONE_HONOLULU, TIMEZONE_ANCHORAGE, TIMEZONE_LOS_ANGELES, TIMEZONE_PHOENIX_ARIZONA, TIMEZONE_DENVER, TIMEZONE_CHICAGO,
   TIMEZONE_NEW_YORK, TIMEZONE_HALIFAX, TIMEZONE_UTC, TIMEZONE_LONDON, TIMEZONE_BRUSSELS };

// ---- chart drawings, buttons, keys: nothing is drawn, nobody presses ----------------------------------------------------
enum DrawingTypeEnum { DRAWING_UNKNOWN, DRAWING_LINE, DRAWING_RAY, DRAWING_EXTENDED_LINE, DRAWING_HORIZONTAL_RAY, DRAWING_HORIZONTALLINE, DRAWING_VERTICALLINE, DRAWING_ARROW,
   DRAWING_TEXT, DRAWING_STATIONARY_TEXT, DRAWING_CALCULATOR, DRAWING_RECTANGLEHIGHLIGHT, DRAWING_RECTANGLE_EXT_HIGHLIGHT, DRAWING_MARKER, DRAWING_COLORHIGHLIGHT,
   DRAWING_HORIZONTAL_LINE_NON_EXTENDED };
enum ToolAddMethodEnum { UTAM_NOT_SET, UTAM_ADD_ALWAYS, UTAM_ADD_ONLY_IF_NEW, UTAM_ADD_OR_ADJUST, UTAM_ADJUST };
enum { TOOL_DELETE_CHARTDRAWING = 0, TOOL_DELETE_ALL = -1, CHART_DRAWING_MAX_HORIZONTAL_AXIS_RELATIVE_POSITION = 150, CHART_DRAWING_MAX_VERTICAL_AXIS_RELATIVE_POSITION = 100 };
enum { MARKER_POINT, MARKER_DASH, MARKER_SQUARE, MARKER_STAR, MARKER_PLUS, MARKER_X, MARKER_ARROWUP, MARKER_ARROWDOWN, MARKER_ARROWRIGHT, MARKER_ARROWLEFT,
       MARKER_TRIANGLEUP, MARKER_TRIANGLEDOWN, MARKER_TRIANGLERIGHT, MARKER_TRIANGLELEFT, MARKER_DIAMOND };
enum { DT_LEFT = 0, DT_TOP = 0, DT_CENTER = 1, DT_RIGHT = 2, DT_VCENTER = 4, DT_BOTTOM = 8 };
enum { SC_ACS_BUTTON_OFF, SC_ACS_BUTTON_ON, SC_ACS_TOOL_ON = 1, SC_ACS_TOOL_OFF = 0, SC_ACS_TOOL1 = 1, SC_ACS_TOOL2, SC_ACS_TOOL3, SC_ACS_TOOL4, SC_ACS_TOOL5,
       ACS_BUTTON_1 = 1, ACS_BUTTON_2, ACS_BUTTON_3, ACS_BUTTON_4, ACS_BUTTON_5, ACS_BUTTON_6, ACS_BUTTON_7, ACS_BUTTON_8, ACS_BUTTON_9, ACS_BUTTON_10,
       MAX_ACS_CONTROL_BAR_BUTTONS = 150, MAX_ACS_BUTTONS = 150,
       SC_POINTER_BUTTON_DOWN = 1, SC_POINTER_BUTTON_UP, SC_POINTER_MOVE, ACS_RECEIVE_POINTER_EVENTS_WHEN_ACS_BUTTON_ENABLED = 1, ACS_RECEIVE_POINTER_EVENTS_ALWAYS = 2 };
enum { VK_SHIFT = 0x10, VK_CONTROL = 0x11, VK_MENU = 0x12, VK_RETURN = 0x0D, VK_ESCAPE = 0x1B, VK_SPACE = 0x20, VK_F1 = 0x70, VK_F12 = 0x7B };
inline short GetKeyState(int) { return 0; }
inline short GetAsyncKeyState(int) { return 0; }
#define COLOR_RED RGB(255, 0, 0)
#define COLOR_GREEN RGB(0, 255, 0)
#define COLOR_BLUE RGB(0, 0, 255)
#define COLOR_WHITE RGB(255, 255, 255)
#define COLOR_BLACK RGB(0, 0, 0)
#define COLOR_PURPLE RGB(128, 0, 128)
#define COLOR_PINK RGB(255, 192, 203)
#define COLOR_YELLOW RGB(255, 255, 0)
#define COLOR_GOLD RGB(255, 215, 0)
#define COLOR_BROWN RGB(165, 42, 42)
#define COLOR_CYAN RGB(0, 255, 255)
#define COLOR_GRAY RGB(128, 128, 128)
#define COLOR_MAGENTA RGB(255, 0, 255)
#define COLOR_ORANGE RGB(255, 165, 0)
#define COLOR_AQUAMARINE RGB(127, 255, 212)
#define COLOR_LIME RGB(0, 255, 0)
struct s_UseTool
{
   int ChartNumber; int DrawingType; int LineNumber; SCDateTime BeginDateTime; SCDateTime EndDateTime; SCDateTime ThirdDateTime; int BeginIndex; int EndIndex; double BeginValue;
   double EndValue; double ThirdValue; int Region; unsigned int Color; unsigned int SecondaryColor; int LineWidth; int LineStyle; SCString Text; int TextAlignment; int FontSize;
   SCString FontFace; int FontBold; int FontItalic; unsigned int FontBackColor; int TransparencyLevel; int TransparentLabelBackground; int MarkerType; int MarkerSize; int ArrowHeadSize;
   int UseRelativeVerticalValues; int UseRelativeValue; ToolAddMethodEnum AddMethod; int AddAsUserDrawnDrawing; int AllowSaveToChartbook; int AssociatedStudyID; int DisplayHorizontalLineValue; int DrawUnderneathMainGraph;
   int ReverseTextColor; int LockDrawing; int HideDrawing; int ShowPrice; int ShowPriceDifference; int ShowPercentChange; int ExtendRight; int ExtendLeft; int ShowBeginMark; int ShowEndMark;
   int DrawMidline; int DrawOutlineOnly; int AddToExistingDrawing; int MultiLineLabel; int DrawFontBackColor; int UseToolConfigNum; int IsSelected; int DrawWithinRegion;
   s_UseTool() { qs_reset(); }
   void Clear() { *this = s_UseTool(); }
   void Reset() { *this = s_UseTool(); }
   void ResetMemberVariables() { *this = s_UseTool(); }
   void qs_reset();
};
struct s_MarketDepthEntry { float Price; double Quantity; unsigned int NumOrders; float AdjustedPrice; s_MarketDepthEntry() : Price(0), Quantity(0), NumOrders(0), AdjustedPrice(0) {} };
struct s_VolumeAtPriceV2
{
   int PriceInTicks; unsigned int Volume; unsigned int BidVolume; unsigned int AskVolume; unsigned int NumberOfTrades;
   s_VolumeAtPriceV2() : PriceInTicks(0), Volume(0), BidVolume(0), AskVolume(0), NumberOfTrades(0) {}
};
int qs_vap_size(int bar); bool qs_vap(int bar, int i, int& price, unsigned int& volume, unsigned int& bid, unsigned int& ask, unsigned int& trades);
class c_VAPContainer
{
   s_VolumeAtPriceV2 e;
   bool qs_get(int bar, int i) { return qs_vap(bar, i, e.PriceInTicks, e.Volume, e.BidVolume, e.AskVolume, e.NumberOfTrades); }
public:
   int GetSizeAtBarIndex(int bar) const { return qs_vap_size(bar); }
   int GetNumberOfBars() const { return 0x7fffffff; }
   bool GetVAPElementAtIndex(int bar, int i, const s_VolumeAtPriceV2** p) { bool r = qs_get(bar, i); *p = r ? new s_VolumeAtPriceV2(e) : 0; return r; }
   bool GetVAPElementAtIndex(int bar, int i, s_VolumeAtPriceV2** p) { bool r = qs_get(bar, i); *p = r ? new s_VolumeAtPriceV2(e) : 0; return r; }
   bool GetVAPElementForPriceIfExists(int bar, int price, s_VolumeAtPriceV2** p, unsigned int& at)
   {
      int n = qs_vap_size(bar);
      for (int i = 0; i < n; i++) { if (qs_get(bar, i) && e.PriceInTicks == price) { *p = new s_VolumeAtPriceV2(e); at = i; return true; } }
      return false;
   }
};
struct s_IntradayRecord
{
   SCDateTime DateTime; float Open; float High; float Low; float Close; unsigned int NumTrades; unsigned int TotalVolume; unsigned int BidVolume; unsigned int AskVolume;
   s_IntradayRecord() : Open(0), High(0), Low(0), Close(0), NumTrades(0), TotalVolume(0), BidVolume(0), AskVolume(0) {}
   float GetOpen() const { return Open; }
   float GetHigh() const { return High; }
   float GetLow() const { return Low; }
   float GetClose() const { return Close; }
};

// ---- the study interface --------------------------------------------------------------------------------------------
int& qs_pint(int key); int64_t& qs_pint64(int key); float& qs_pfloat(int key); double& qs_pdouble(int key); SCDateTime& qs_ptime(int key); SCString& qs_pstring(int key);
void*& qs_ppointer(int key); void qs_pclear();
void qs_ma(SCFloatArray& in, SCFloatArray& out, int type, int index, int length);
void qs_stddev(SCFloatArray& in, SCFloatArray& out, int index, int length);
double qs_extreme(SCFloatArray& in, int index, int length, bool highest); double qs_sum(SCFloatArray& in, int index, int length);
int qs_cross(SCFloatArray& a, SCFloatArray& b, int index);
void qs_sar(SCBaseData& in, SCSubgraph& out, int index, double start, double step, double max, bool gap);
void qs_adx(SCBaseData& in, SCSubgraph& out, int index, int length, int smoothing);
void qs_rsi(SCFloatArray& in, SCSubgraph& out, int index, int type, int length);
int qs_order(int action, s_SCNewOrder& order, int index); int qs_flatten(bool cancel); int qs_cancel(int id); int qs_cancel_all(); int qs_modify(s_SCNewOrder& order);
int qs_position(s_SCPositionData& to, int index); int qs_order_by_id(int id, s_SCTradeOrder& to); int qs_order_by_index(int index, s_SCTradeOrder& to);
int qs_fills(); int qs_fill(int i, s_SCOrderFillData& to); int qs_trades(); int qs_trade(int i, s_ACSTrade& to); int qs_statistics(int type, n_ACSIL::s_TradeStatistics& to);
int qs_attached(int parent, int& target, int& stop);
const char* qs_error_text(int code);
int qs_study_array(int chart, int study, int subgraph, SCFloatArray& to); void qs_chart_base(int chart, SCBaseData& to); void qs_chart_times(int chart, SCDateTimeArray& to);
int qs_containing(int chart, long long time); int qs_nearest(int chart, long long time); int qs_first_of_date(int chart, int date); int qs_trading_date(long long time);
long long qs_period_start(long long time, int type, int length, int offset); bool qs_in_session(long long time, int which); int qs_ohlc(long long from, long long to, float& o, float& h, float& l, float& c, float& next);
void qs_log(const char* text); void qs_note(const char* what); void qs_format_value(SCString& to, double value, int format); void qs_format_time(SCString& to, long long time, int flags);
long long qs_convert(long long time, int zone, bool from);
void qs_unsupported(const char* what);
// members of the platform's interface that are called like functions; naming one without a call does nothing
struct qs_flatten_all { int operator()() const { return qs_flatten(true); } };
struct qs_clear_all { void operator()() const { qs_pclear(); } };
struct s_PersistVars
{
   int i1, i2, i3, i4, i5, i6, i7, i8, i9, i10; float f1, f2, f3, f4, f5, f6, f7, f8, f9, f10; double d1, d2, d3, d4, d5;
   int Integers[32]; float Floats[32]; double Doubles[32]; SCDateTime scdt1, scdt2, scdt3; SCDateTime SCDateTimes[32];
   s_PersistVars() { qs_reset(); }
   void qs_reset();
};
struct s_sc
{
   s_PersistVars* PersistVars; s_PersistVars qs_pv; qs_flatten_all FlattenAndCancelAllOrders; qs_clear_all ClearAllPersistentData;
   int SetDefaults; int LastCallToFunction; int Index; int CurrentIndex; int UpdateStartIndex; int ArraySize; int OutArraySize; int AutoLoop; int IsFullRecalculation; int UpdateAlways;
   int DataStartIndex; int CalculationPrecedence; int ChartNumber; int StudyGraphInstanceID; int ProtectStudy; int IsUserAllowedForSCDLLName; int FreeDLL; int GraphRegion; int ValueFormat; int BaseGraphValueFormat;
   int ScaleRangeType; int DrawZeros; int HideStudy; int IndexOfLastVisibleBar; int IndexOfFirstVisibleBar; int AlertOnlyOncePerBar; int DisplayStudyInputValues; int DisplayStudyName; int GraphUsesChartColors;
   int AllowMultipleEntriesInSameDirection; int AllowOnlyOneTradePerBar; int AllowOppositeEntryWithOpposingPositionOrOrders; int AllowEntryWithWorkingOrders; int SupportReversals;
   int SupportAttachedOrdersForTrading; int UseGUIAttachedOrderSetting; int CancelAllOrdersOnEntriesAndReversals; int CancelAllOrdersOnEntries; int CancelAllOrdersOnReversals;
   int CancelAllWorkingOrdersOnExit; int SendOrdersToTradeService; int MaintainTradeStatisticsAndTradesData; double MaximumPositionAllowed; double TradeWindowOrderQuantity;
   int SupportTradingScaleIn; int SupportTradingScaleOut; int GlobalTradeSimulationIsOn; int IsAutoTradingEnabled; int IsAutoTradingOptionEnabledForChart; int TradingIsLocked; int ChartTradeModeEnabled;
   int DownloadingHistoricalData; int ServerConnectionState; int ReplayStatus; int SecondsPerBar; int StartTime1; int EndTime1; int StartTime2; int EndTime2; int UseSecondStartEndTimes; int StartTimeOfDay;
   int MenuEventID; int PointerEventType; int MouseEventType; int KeyboardKeyEventCode; int IsKeyPressed_Alt; int IsKeyPressed_Control; int IsKeyPressed_Shift; int ReceivePointerEvents;
   int ReceiveKeyboardKeyEvents; int SupportKeyboardModifierStates; int ReceiveNotificationsForChangesToOrdersPositionsForAnySymbol; int MaintainVolumeAtPriceData; int MaintainAdditionalChartDataArrays;
   int UsesMarketDepthData; int EarliestUpdateSubgraphDataArrayIndex; int DoNotRedrawChartAfterStudyReturns; int IsCustomChart; int ActiveToolIndex; int NumberOfForwardColumns; int ResetAlertOnNewBar;
   int DrawStudyUnderneathMainPriceGraph; int DisplayAsMainPriceGraph; int StudyVersion; int GraphUsesChartColors_; int FlagToReloadChartData; int NumberOfArrays; int MaintainHistoricalMarketDepthData;
   float TickSize; float CurrencyValuePerTick; float Bid; float Ask; int BidSize; int AskSize; float LastTradePrice; int LastSize; float DailyHigh; float DailyLow; float DailyVolume; float PreviousClose;
   SCString GraphName; SCString GraphShortName; SCString StudyDescription; SCString Symbol; SCString TradeAndCurrentQuoteSymbol; SCString SelectedTradeAccount; SCString TradeWindowConfigFileName; SCString TextInput;
   SCDateTime CurrentSystemDateTime; SCDateTimeMS CurrentSystemDateTimeMS; SCDateTime LatestDateTimeForLastBar; SCDateTime CurrentDateTimeForReplay;
   SCSubgraphArray Subgraph; SCInputArray Input; SCBaseData BaseDataIn; SCBaseData BaseData; SCDateTimeArray BaseDateTimeIn; SCDateTimeArray BaseDataEndDateTime; SCDateTimeArray DateTimeOut;
   SCFloatArray Open; SCFloatArray High; SCFloatArray Low; SCFloatArray Close; SCFloatArray Volume; SCFloatArray OpenInterest; SCFloatArray NumberOfTrades; SCFloatArray OHLCAvg; SCFloatArray HLCAvg;
   SCFloatArray HLAvg; SCFloatArray BidVolume; SCFloatArray AskVolume;
   c_VAPContainer* VolumeAtPriceForBars; c_VAPContainer qs_vaps; s_UseTool qs_tool;
   s_sc() { PersistVars = &qs_pv; VolumeAtPriceForBars = &qs_vaps; IsUserAllowedForSCDLLName = 1; }

   // persistent variables
   int& GetPersistentInt(int k) { return qs_pint(k); }
   int& GetPersistentIntFast(int k) { return qs_pint(k); }
   int64_t& GetPersistentInt64(int k) { return qs_pint64(k); }
   float& GetPersistentFloat(int k) { return qs_pfloat(k); }
   float& GetPersistentFloatFast(int k) { return qs_pfloat(k); }
   double& GetPersistentDouble(int k) { return qs_pdouble(k); }
   double& GetPersistentDoubleFast(int k) { return qs_pdouble(k); }
   SCDateTime& GetPersistentSCDateTime(int k) { return qs_ptime(k); }
   SCDateTime& GetPersistentSCDateTimeFast(int k) { return qs_ptime(k); }
   SCString& GetPersistentSCString(int k) { return qs_pstring(k); }
   void*& GetPersistentPointer(int k) { return qs_ppointer(k); }
   void SetPersistentInt(int k, int v) { qs_pint(k) = v; }
   void SetPersistentInt64(int k, int64_t v) { qs_pint64(k) = v; }
   void SetPersistentFloat(int k, float v) { qs_pfloat(k) = v; }
   void SetPersistentDouble(int k, double v) { qs_pdouble(k) = v; }
   void SetPersistentSCDateTime(int k, const SCDateTime& v) { qs_ptime(k) = v; }
   void SetPersistentSCString(int k, const SCString& v) { qs_pstring(k) = v; }
   void SetPersistentPointer(int k, void* v) { qs_ppointer(k) = v; }

   // study calculations
   SCFloatArrayRef MovingAverage(SCFloatArrayRef in, SCFloatArrayRef out, unsigned int type, int index, int length) { qs_ma(in, out, type, index, length); return out; }
   SCFloatArrayRef MovingAverage(SCFloatArrayRef in, SCFloatArrayRef out, unsigned int type, int length) { return MovingAverage(in, out, type, Index, length); }
   SCFloatArrayRef SimpleMovAvg(SCFloatArrayRef in, SCFloatArrayRef out, int index, int length) { return MovingAverage(in, out, MOVAVGTYPE_SIMPLE, index, length); }
   SCFloatArrayRef SimpleMovAvg(SCFloatArrayRef in, SCFloatArrayRef out, int length) { return MovingAverage(in, out, MOVAVGTYPE_SIMPLE, Index, length); }
   SCFloatArrayRef ExponentialMovAvg(SCFloatArrayRef in, SCFloatArrayRef out, int index, int length) { return MovingAverage(in, out, MOVAVGTYPE_EXPONENTIAL, index, length); }
   SCFloatArrayRef ExponentialMovAvg(SCFloatArrayRef in, SCFloatArrayRef out, int length) { return MovingAverage(in, out, MOVAVGTYPE_EXPONENTIAL, Index, length); }
   SCFloatArrayRef WeightedMovingAverage(SCFloatArrayRef in, SCFloatArrayRef out, int index, int length) { return MovingAverage(in, out, MOVAVGTYPE_WEIGHTED, index, length); }
   SCFloatArrayRef WeightedMovingAverage(SCFloatArrayRef in, SCFloatArrayRef out, int length) { return MovingAverage(in, out, MOVAVGTYPE_WEIGHTED, Index, length); }
   SCFloatArrayRef WildersMovingAverage(SCFloatArrayRef in, SCFloatArrayRef out, int index, int length) { return MovingAverage(in, out, MOVAVGTYPE_WILDERS, index, length); }
   SCFloatArrayRef WildersMovingAverage(SCFloatArrayRef in, SCFloatArrayRef out, int length) { return MovingAverage(in, out, MOVAVGTYPE_WILDERS, Index, length); }
   SCFloatArrayRef SmoothedMovingAverage(SCFloatArrayRef in, SCFloatArrayRef out, int index, int length) { return MovingAverage(in, out, MOVAVGTYPE_SMOOTHED, index, length); }
   SCFloatArrayRef SmoothedMovingAverage(SCFloatArrayRef in, SCFloatArrayRef out, int length) { return MovingAverage(in, out, MOVAVGTYPE_SMOOTHED, Index, length); }
   SCFloatArrayRef LinearRegressionIndicator(SCFloatArrayRef in, SCFloatArrayRef out, int index, int length) { return MovingAverage(in, out, MOVAVGTYPE_LINEARREGRESSION, index, length); }
   SCFloatArrayRef LinearRegressionIndicator(SCFloatArrayRef in, SCFloatArrayRef out, int length) { return MovingAverage(in, out, MOVAVGTYPE_LINEARREGRESSION, Index, length); }
   SCFloatArrayRef StdDeviation(SCFloatArrayRef in, SCFloatArrayRef out, int index, int length) { qs_stddev(in, out, index, length); return out; }
   SCFloatArrayRef StdDeviation(SCFloatArrayRef in, SCFloatArrayRef out, int length) { return StdDeviation(in, out, Index, length); }
   float GetHighest(SCFloatArrayRef in, int index, int length) { return (float)qs_extreme(in, index, length, true); }
   float GetHighest(SCFloatArrayRef in, int length) { return (float)qs_extreme(in, Index, length, true); }
   float GetLowest(SCFloatArrayRef in, int index, int length) { return (float)qs_extreme(in, index, length, false); }
   float GetLowest(SCFloatArrayRef in, int length) { return (float)qs_extreme(in, Index, length, false); }
   SCFloatArrayRef Highest(SCFloatArrayRef in, SCFloatArrayRef out, int index, int length) { out[index] = GetHighest(in, index, length); return out; }
   SCFloatArrayRef Highest(SCFloatArrayRef in, SCFloatArrayRef out, int length) { return Highest(in, out, Index, length); }
   SCFloatArrayRef Lowest(SCFloatArrayRef in, SCFloatArrayRef out, int index, int length) { out[index] = GetLowest(in, index, length); return out; }
   SCFloatArrayRef Lowest(SCFloatArrayRef in, SCFloatArrayRef out, int length) { return Lowest(in, out, Index, length); }
   float GetSummation(SCFloatArrayRef in, int index, int length) { return (float)qs_sum(in, index, length); }
   float GetSummation(SCFloatArrayRef in, int length) { return (float)qs_sum(in, Index, length); }
   SCFloatArrayRef Summation(SCFloatArrayRef in, SCFloatArrayRef out, int index, int length) { out[index] = (float)qs_sum(in, index, length); return out; }
   SCFloatArrayRef Summation(SCFloatArrayRef in, SCFloatArrayRef out, int length) { return Summation(in, out, Index, length); }
   float GetTrueRange(SCBaseDataRef d, int i)
   {
      if (i == 0) return d[SC_HIGH][0] - d[SC_LOW][0];
      return max(d[SC_HIGH][i], d[SC_LAST][i - 1]) - min(d[SC_LOW][i], d[SC_LAST][i - 1]);
   }
   float GetTrueRange(SCBaseDataRef d) { return GetTrueRange(d, Index); }
   SCFloatArrayRef TrueRange(SCBaseDataRef d, SCFloatArrayRef out, int index) { out[index] = GetTrueRange(d, index); return out; }
   SCFloatArrayRef TrueRange(SCBaseDataRef d, SCFloatArrayRef out) { return TrueRange(d, out, Index); }
   SCFloatArrayRef ATR(SCBaseDataRef d, SCFloatArrayRef tr, SCFloatArrayRef out, int index, int length, unsigned int type)
   { TrueRange(d, tr, index); return MovingAverage(tr, out, type, index, length); }
   SCFloatArrayRef ATR(SCBaseDataRef d, SCFloatArrayRef tr, SCFloatArrayRef out, int length, unsigned int type) { return ATR(d, tr, out, Index, length, type); }
   SCFloatArrayRef ATR(SCBaseDataRef d, SCSubgraphRef out, int index, int length, unsigned int type) { return ATR(d, out.Arrays[0], out.Data, index, length, type); }
   SCFloatArrayRef ATR(SCBaseDataRef d, SCSubgraphRef out, int length, unsigned int type) { return ATR(d, out.Arrays[0], out.Data, Index, length, type); }
   SCFloatArrayRef RSI(SCFloatArrayRef in, SCSubgraphRef out, int index, unsigned int type, int length) { qs_rsi(in, out, index, type, length); return out.Data; }
   SCFloatArrayRef RSI(SCFloatArrayRef in, SCSubgraphRef out, unsigned int type, int length) { return RSI(in, out, Index, type, length); }
   SCFloatArrayRef ADX(SCBaseDataRef d, SCSubgraphRef out, int index, int length, int smoothing) { qs_adx(d, out, index, length, smoothing); return out.Data; }
   SCFloatArrayRef ADX(SCBaseDataRef d, SCSubgraphRef out, int length, int smoothing) { return ADX(d, out, Index, length, smoothing); }
   SCFloatArrayRef BollingerBands(SCFloatArrayRef in, SCSubgraphRef out, int index, int length, float multiplier, int type)
   {
      MovingAverage(in, out.Data, type, index, length);
      StdDeviation(in, out.Arrays[3], index, length);
      out.Arrays[0][index] = out.Data[index] + multiplier * out.Arrays[3][index];
      out.Arrays[1][index] = out.Data[index] - multiplier * out.Arrays[3][index];
      return out.Data;
   }
   SCFloatArrayRef BollingerBands(SCFloatArrayRef in, SCSubgraphRef out, int length, float multiplier, int type) { return BollingerBands(in, out, Index, length, multiplier, type); }
   SCFloatArrayRef MACD(SCFloatArrayRef in, SCSubgraphRef out, int index, int fast, int slow, int signal, int type)
   {
      MovingAverage(in, out.Arrays[0], type, index, fast);
      MovingAverage(in, out.Arrays[1], type, index, slow);
      out.Data[index] = out.Arrays[0][index] - out.Arrays[1][index];
      MovingAverage(out.Data, out.Arrays[2], type, index, signal);
      out.Arrays[3][index] = out.Data[index] - out.Arrays[2][index];
      return out.Data;
   }
   SCFloatArrayRef MACD(SCFloatArrayRef in, SCSubgraphRef out, int fast, int slow, int signal, int type) { return MACD(in, out, Index, fast, slow, signal, type); }
   SCFloatArrayRef HullMovingAverage(SCFloatArrayRef in, SCSubgraphRef out, int index, int length)
   {
      WeightedMovingAverage(in, out.Arrays[0], index, length / 2);
      WeightedMovingAverage(in, out.Arrays[1], index, length);
      out.Arrays[2][index] = 2 * out.Arrays[0][index] - out.Arrays[1][index];
      return WeightedMovingAverage(out.Arrays[2], out.Data, index, (int)round(sqrt((double)length)));
   }
   SCFloatArrayRef HullMovingAverage(SCFloatArrayRef in, SCSubgraphRef out, int length) { return HullMovingAverage(in, out, Index, length); }
   SCFloatArrayRef T3MovingAverage(SCFloatArrayRef in, SCSubgraphRef out, float v, int index, int length)
   {
      ExponentialMovAvg(in, out.Arrays[0], index, length);
      for (int k = 1; k < 6; k++) ExponentialMovAvg(out.Arrays[k - 1], out.Arrays[k], index, length);
      float c1 = -v * v * v, c2 = 3 * v * v + 3 * v * v * v, c3 = -6 * v * v - 3 * v - 3 * v * v * v, c4 = 1 + 3 * v + v * v * v + 3 * v * v;
      out.Data[index] = c1 * out.Arrays[5][index] + c2 * out.Arrays[4][index] + c3 * out.Arrays[3][index] + c4 * out.Arrays[2][index];
      return out.Data;
   }
   SCFloatArrayRef T3MovingAverage(SCFloatArrayRef in, SCSubgraphRef out, float v, int length) { return T3MovingAverage(in, out, v, Index, length); }
   SCFloatArrayRef AdaptiveMovAvg(SCFloatArrayRef in, SCFloatArrayRef out, int index, int length, float fast, float slow)
   {
      if (index < length) { out[index] = in[index]; return out; }
      float path = 0;
      for (int k = 0; k < length; k++) path += fabs(in[index - k] - in[index - k - 1]);
      float f = 2 / (fast + 1), s = 2 / (slow + 1), c = (path == 0 ? 0 : fabs(in[index] - in[index - length]) / path) * (f - s) + s;
      out[index] = out[index - 1] + c * c * (in[index] - out[index - 1]);
      return out;
   }
   SCFloatArrayRef AdaptiveMovAvg(SCFloatArrayRef in, SCFloatArrayRef out, int length, float fast, float slow) { return AdaptiveMovAvg(in, out, Index, length, fast, slow); }
   SCFloatArrayRef AwesomeOscillator(SCFloatArrayRef in, SCSubgraphRef out, int index, int l1, int l2)
   {
      SimpleMovAvg(in, out.Arrays[0], index, l1);
      SimpleMovAvg(in, out.Arrays[1], index, l2);
      out.Data[index] = out.Arrays[1][index] - out.Arrays[0][index];
      return out.Data;
   }
   SCFloatArrayRef AwesomeOscillator(SCFloatArrayRef in, SCSubgraphRef out, int l1, int l2) { return AwesomeOscillator(in, out, Index, l1, l2); }
   SCFloatArrayRef Parabolic(SCBaseDataRef d, SCDateTimeArray, SCSubgraphRef out, int index, float start, float step, float most, unsigned int gap, int = 0, int = 0)
   { qs_sar(d, out, index, start, step, most, gap != 0); return out.Data; }
   SCFloatArrayRef Parabolic(SCBaseDataRef d, SCDateTimeArray, SCSubgraphRef out, float start, float step, float most, unsigned int gap)
   { qs_sar(d, out, Index, start, step, most, gap != 0); return out.Data; }
   int CrossOver(SCFloatArrayRef a, SCFloatArrayRef b, int index) { return qs_cross(a, b, index); }
   int CrossOver(SCFloatArrayRef a, SCFloatArrayRef b) { return qs_cross(a, b, Index); }
   float RoundToTickSize(float v, float tick) { return tick == 0 ? v : (float)(round(v / tick) * tick); }
   float RoundToTickSize(float v) { return RoundToTickSize(v, TickSize); }
   float RoundToIncrement(float v, float tick) { return RoundToTickSize(v, tick); }
   unsigned int PriceValueToTicks(float v) { return (unsigned int)round(v / TickSize); }
   float TicksToPriceValue(unsigned int t) { return t * TickSize; }
   int FormattedEvaluateUsingDoubles(double a, int fa, OperatorEnum op, double b, int fb, double pa = 0, double pb = 0)
   {
      double e = pow(10.0, -(double)max(fa, fb)) / 2, d = a - b;
      switch (op)
      {
      case NOT_EQUAL_OPERATOR: return fabs(d) >= e;
      case EQUAL_OPERATOR: return fabs(d) < e;
      case LESS_EQUAL_OPERATOR: return d < e;
      case GREATER_EQUAL_OPERATOR: return d > -e;
      case LESS_OPERATOR: return d < -e;
      case GREATER_OPERATOR: return d > e;
      default: qs_unsupported("FormattedEvaluate with a crossing operator"); return 0;
      }
   }
   int FormattedEvaluate(float a, int fa, OperatorEnum op, float b, int fb, float pa = 0, float pb = 0) { return FormattedEvaluateUsingDoubles(a, fa, op, b, fb, pa, pb); }

   // bars, sessions, other charts and studies
   int GetBarHasClosedStatus(int bar) { return SetDefaults ? BHCS_SET_DEFAULTS : bar < ArraySize - 1 ? BHCS_BAR_HAS_CLOSED : BHCS_BAR_HAS_NOT_CLOSED; }
   int GetBarHasClosedStatus() { return GetBarHasClosedStatus(Index); }
   int GetStudyArrayUsingID(unsigned int study, unsigned int sub, SCFloatArrayRef to) { return qs_study_array(ChartNumber, study, sub, to); }
   int GetStudyArray(int study, int sub, SCFloatArrayRef to) { return qs_study_array(ChartNumber, study, sub, to); }
   void GetStudyArrayFromChartUsingID(const s_ChartStudySubgraphValues& v, SCFloatArrayRef to) { qs_study_array(v.ChartNumber, v.StudyID, v.SubgraphIndex, to); }
   void GetStudyArrayFromChartUsingID(int chart, int study, int sub, SCFloatArrayRef to) { qs_study_array(chart, study, sub, to); }
   void GetStudyArraysFromChartUsingID(int chart, int study, SCGraphDataRef to) { qs_unsupported("the arrays of a study on another chart"); }
   void GetChartBaseData(int chart, SCGraphDataRef to) { qs_chart_base(chart, to); }
   void GetChartArray(int chart, int which, SCFloatArrayRef to) { SCBaseData d; qs_chart_base(chart, d); to = d[which]; }
   void GetChartDateTimeArray(int chart, SCDateTimeArrayRef to) { qs_chart_times(chart, to); }
   int GetContainingIndexForSCDateTime(int chart, const SCDateTime& t) { return qs_containing(chart, t.qs_t); }
   int GetContainingIndexForDateTimeIndex(int chart, int i) { return qs_containing(chart, BaseDateTimeIn[i].qs_t); }
   int GetNearestMatchForSCDateTime(int chart, const SCDateTime& t) { return qs_nearest(chart, t.qs_t); }
   int GetNearestMatchForDateTimeIndex(int chart, int i) { return qs_nearest(chart, BaseDateTimeIn[i].qs_t); }
   int GetFirstIndexForDate(int chart, int date) { return qs_first_of_date(chart, date); }
   int GetTradingDayDate(const SCDateTime& t) { return qs_trading_date(t.qs_t); }
   int GetTradingDayDateForChartNumber(int, const SCDateTime& t) { return qs_trading_date(t.qs_t); }
   SCDateTime GetTradingDayStartDateTimeOfBar(const SCDateTime& t) { return SCDateTime::qs_from(qs_period_start(t.qs_t, TIME_PERIOD_LENGTH_UNIT_DAYS, 1, 0)); }
   SCDateTime GetStartOfPeriodForDateTime(const SCDateTime& t, unsigned int type, int length, int offset, int = 0) { return SCDateTime::qs_from(qs_period_start(t.qs_t, type, length, offset)); }
   int IsDateTimeInSession(const SCDateTime& t) { return qs_in_session(t.qs_t, 0); }
   int IsDateTimeInDaySession(const SCDateTime& t) { return qs_in_session(t.qs_t, 1); }
   int IsDateTimeInEveningSession(const SCDateTime& t) { return qs_in_session(t.qs_t, 2); }
   int GetOHLCOfTimePeriod(const SCDateTime& a, const SCDateTime& b, float& o, float& h, float& l, float& c, float& next) { return qs_ohlc(a.qs_t, b.qs_t, o, h, l, c, next); }
   void GetBarPeriodParameters(n_ACSIL::s_BarPeriod& p) { p.IntradayChartBarPeriodType = IBPT_DAYS_MINS_SECS; p.IntradayChartBarPeriodParameter1 = SecondsPerBar; }
   int GetChartTimeZone(int) { return TIMEZONE_NEW_YORK; }
   SCDateTime ConvertDateTimeFromChartTimeZone(const SCDateTime& t, int zone) { return SCDateTime::qs_from(qs_convert(t.qs_t, zone, true)); }
   SCDateTime ConvertDateTimeToChartTimeZone(const SCDateTime& t, int zone) { return SCDateTime::qs_from(qs_convert(t.qs_t, zone, false)); }
   SCDateTime GetCurrentDateTime() { return CurrentSystemDateTime; }
   SCString GetChartSymbol(int) { return Symbol; }
   SCString GetTradeSymbol() { return Symbol; }
   SCString GetChartName(int) { return Symbol; }
   int ChartIsDownloadingHistoricalData(int) { return 0; }
   int GetReplayStatusFromChart(int) { return ReplayStatus; }
   int GetReplayHasFinishedStatus() { return 0; }
   int StopChartReplay(int) { return 1; }
   int StartChartReplayNew(n_ACSIL::s_ChartReplayParameters&) { return 1; }
   int ReadIntradayFileRecordForBarIndexAndSubIndex(int, int, s_IntradayRecord&, IntradayFileLockActionEnum) { qs_unsupported("the records of the intraday file"); return 0; }
   int GetStudyPersistentIntFromChart(int, int, int) { qs_note("a persistent variable of another study"); return 0; }
   int GetPersistentIntFromChartStudy(int, int, int) { qs_note("a persistent variable of another study"); return 0; }
   float GetStudyPersistentFloatFromChart(int, int, int) { qs_note("a persistent variable of another study"); return 0; }
   double GetStudyPersistentDoubleFromChart(int, int, int) { qs_note("a persistent variable of another study"); return 0; }
   int GetChartStudyInputInt(int, int, int, int& v) { v = 0; qs_note("an input of another study"); return 0; }
   int GetChartStudyInputFloat(int, int, int, double& v) { v = 0; qs_note("an input of another study"); return 0; }
   int SetChartStudyInputInt(int, int, int, int) { return 0; }
   int EvaluateAlertConditionFormulaAsBoolean(int, int = 0) { qs_unsupported("an alert condition formula of the study's settings"); return 0; }
   int GetBidMarketDepthNumberOfLevels() { qs_note("market depth"); return 0; }
   int GetAskMarketDepthNumberOfLevels() { qs_note("market depth"); return 0; }
   int GetBidMarketDepthEntryAtLevel(s_MarketDepthEntry&, int) { return 0; }
   int GetAskMarketDepthEntryAtLevel(s_MarketDepthEntry&, int) { return 0; }
   int GetBidMarketLimitOrdersForPrice(int, int, n_ACSIL::s_MarketOrderData*) { return 0; }
   int GetAskMarketLimitOrdersForPrice(int, int, n_ACSIL::s_MarketOrderData*) { return 0; }

   // orders
   double BuyEntry(s_SCNewOrder& o, int index) { return qs_order(1, o, index); }
   double BuyEntry(s_SCNewOrder& o) { return qs_order(1, o, AutoLoop ? Index : ArraySize - 1); }
   double BuyOrder(s_SCNewOrder& o, int index) { return qs_order(1, o, index); }
   double BuyOrder(s_SCNewOrder& o) { return BuyEntry(o); }
   double SellEntry(s_SCNewOrder& o, int index) { return qs_order(2, o, index); }
   double SellEntry(s_SCNewOrder& o) { return qs_order(2, o, AutoLoop ? Index : ArraySize - 1); }
   double SellOrder(s_SCNewOrder& o, int index) { return qs_order(2, o, index); }
   double SellOrder(s_SCNewOrder& o) { return SellEntry(o); }
   double BuyExit(s_SCNewOrder& o, int index) { return qs_order(3, o, index); }
   double BuyExit(s_SCNewOrder& o) { return qs_order(3, o, AutoLoop ? Index : ArraySize - 1); }
   double SellExit(s_SCNewOrder& o, int index) { return qs_order(4, o, index); }
   double SellExit(s_SCNewOrder& o) { return qs_order(4, o, AutoLoop ? Index : ArraySize - 1); }
   double SubmitOCOOrder(s_SCNewOrder& o, int index) { return qs_order(5, o, index); }
   double SubmitOCOOrder(s_SCNewOrder& o) { return qs_order(5, o, AutoLoop ? Index : ArraySize - 1); }
   int FlattenPosition() { return qs_flatten(false); }
   int CancelOrder(int id) { return qs_cancel(id); }
   int CancelAllOrders() { return qs_cancel_all(); }
   int ModifyOrder(s_SCNewOrder& o) { return qs_modify(o); }
   int GetTradePosition(s_SCPositionData& p) { return qs_position(p, AutoLoop ? Index : ArraySize - 1); }
   int GetTradePositionForSymbolAndAccount(s_SCPositionData& p, const SCString&, const SCString&, int = 0) { return qs_position(p, ArraySize - 1); }
   int GetOrderByOrderID(int id, s_SCTradeOrder& o) { return qs_order_by_id(id, o); }
   int GetOrderByIndex(int i, s_SCTradeOrder& o) { return qs_order_by_index(i, o); }
   int GetOrderFillArraySize() { return qs_fills(); }
   int GetOrderFillEntry(unsigned int i, s_SCOrderFillData& f) { return qs_fill(i, f); }
   int GetTradeListSize() { return qs_trades(); }
   int GetTradeListEntry(unsigned int i, s_ACSTrade& t) { return qs_trade(i, t); }
   int GetTradeStatisticsForSymbolV2(n_ACSIL::TradeStatisticsTypeEnum type, n_ACSIL::s_TradeStatistics& s) { return qs_statistics(type, s); }
   int GetAttachedOrderIDsForParentOrder(int parent, int& target, int& stop) { return qs_attached(parent, target, stop); }
   SCString GetTradingErrorTextMessage(int code) { return SCString(qs_error_text(code)); }
   int SetTradingLockState(int) { return 1; }

   // text, alerts, drawings, buttons
   void AddMessageToLog(const SCString& t, int) { qs_log(t.GetChars()); }
   void AddMessageToTradeServiceLog(const SCString& t, int, int = 0) { qs_log(t.GetChars()); }
   SCString FormatGraphValue(double v, int format) { SCString r; qs_format_value(r, v, format); return r; }
   SCString FormatDateTime(const SCDateTime& t) { SCString r; qs_format_time(r, t.qs_t, FLAG_DT_COMPLETE_DATETIME); return r; }
   SCString FormatDateTimeMS(const SCDateTime& t) { SCString r; qs_format_time(r, t.qs_t, FLAG_DT_COMPLETE_DATETIME_MS); return r; }
   SCString DateTimeToString(const SCDateTime& t, int flags) { SCString r; qs_format_time(r, t.qs_t, flags); return r; }
   SCString DateStringDDMMMYYYY(const SCDateTime& t) { SCString r; qs_format_time(r, t.qs_t, FLAG_DT_COMPLETE_DATE); return r; }
   SCString DataFilesFolder() { return SCString(""); }
   int GetValueFormat() { return ValueFormat < 0 ? BaseGraphValueFormat : ValueFormat; }
   void SetAlert(int, const SCString& = SCString()) {}
   void SetAlert(int, int, const SCString& = SCString()) {}
   void AlertWithMessage(int, const SCString&, int = 0) {}
   void PlaySound(int, const SCString& = SCString(), int = 0) {}
   int UseTool(s_UseTool& t) { if (t.LineNumber <= 0) t.LineNumber = ++qs_tool.LineNumber; return 1; }
   int DeleteACSChartDrawing(int, int, int) { return 1; }
   int DeleteUserDrawnACSDrawing(int, int) { return 1; }
   int ChartDrawingExists(int, int) { return 0; }
   int UserDrawnChartDrawingExists(int, int) { return 0; }
   int GetACSDrawingByLineNumber(int, int, s_UseTool&) { return 0; }
   int GetACSDrawingByIndex(int, int, s_UseTool&, int = 0) { return 0; }
   int GetUserDrawnDrawingByLineNumber(int, int, s_UseTool&) { return 0; }
   int GetUserDrawnChartDrawing(int, int, s_UseTool&, int) { return 0; }
   template <class... A> void AddAndManageSingleTextDrawingForStudy(const A&...) {}
   template <class... A> void AddAndManageSingleTextUserDrawnDrawingForStudy(const A&...) {}
   void SetCustomStudyControlBarButtonEnable(int, int) {}
   void SetCustomStudyControlBarButtonText(int, const char*) {}
   void SetCustomStudyControlBarButtonHoverText(int, const char*) {}
   void SetCustomStudyControlBarButtonColor(int, int) {}
   int AddACSChartShortcutMenuItem(int, const char*) { return ++qs_tool.LineNumber; }
   int RemoveACSChartShortcutMenuItem(int, int) { return 1; }
   int AddACSChartShortcutMenuSeparator(int) { return ++qs_tool.LineNumber; }
   int GetCustomStudyControlBarButtonEnableState(int) { return 0; }
   void RefreshTradeData() {}
   void RecalculateChart(int) {}
};
typedef s_sc& SCStudyInterfaceRef;
typedef s_sc s_StudyInterface;
typedef SCSubgraph s_SCSubgraph_260;
typedef SCInput s_SCInput_145;
typedef s_sc& SCStudyGraphRef;
extern const char* qs_dll_name;
#define SCDLLName(n) const char* qs_dll_name_ = n;
#define SCDLLEXPORT
#define SCSFExport extern "C" void
#define SCDLLCALL
