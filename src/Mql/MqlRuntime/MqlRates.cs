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

namespace QuantroLean.Mql.Runtime
{
    /// <summary>MQL's <c>MqlRates</c> bar: one price bar. A value type, like MQL's struct; field names match MQL so the
    /// generated C# reads <c>rt[0].close</c> verbatim.</summary>
    public struct MqlRates
    {
        public long time;          // bar open time (MetaTrader datetime: seconds since 1970 UTC)
        public double open;
        public double high;
        public double low;
        public double close;
        public long tick_volume;   // tick volume
        public int spread;         // spread in points
        public long real_volume;   // trade volume
    }

    /// <summary>MQL's <c>MqlTick</c>: the latest quote. A value type.</summary>
    public struct MqlTick
    {
        public long time;          // last update time (datetime)
        public double bid;
        public double ask;
        public double last;        // last trade price
        public long volume;        // volume for the last price (MQL ulong, carried as long)
        public long time_msc;      // last update time in milliseconds
        public int flags;          // tick flags (MQL uint, carried as int)
        public double volume_real; // volume with greater accuracy
    }

    /// <summary>MQL's <c>MqlDateTime</c>: a broken-down calendar date and time. A value type.</summary>
    public struct MqlDateTime
    {
        public int year;           // year
        public int mon;            // month (1-12)
        public int day;            // day of the month (1-31)
        public int hour;           // hour (0-23)
        public int min;            // minute (0-59)
        public int sec;            // second (0-59)
        public int day_of_week;    // day of the week (0 = Sunday)
        public int day_of_year;    // day of the year (0 = January 1)
    }

    /// <summary>MQL's <c>MqlBookInfo</c>: one order-book (DOM) entry. A value type.</summary>
    public struct MqlBookInfo
    {
        public int type;           // ENUM_BOOK_TYPE
        public double price;
        public long volume;        // volume (MQL long)
        public double volume_real; // volume with greater accuracy
    }

    /// <summary>MQL's <c>MqlCalendarValue</c>: one economic-calendar value. A value type (NOT-WIRED fields).</summary>
    public struct MqlCalendarValue
    {
        public long id;
        public long event_id;
        public long time;          // release time (datetime)
        public long period;        // reporting period (datetime)
        public int revision;
        public long actual_value;
        public long prev_value;
        public long revised_prev_value;
        public long forecast_value;
        public int impact_type;    // ENUM_CALENDAR_EVENT_IMPACT
    }

    /// <summary>MQL's <c>MqlCalendarEvent</c>: one economic-calendar event description. A value type.</summary>
    public struct MqlCalendarEvent
    {
        public long id;
        public int type;           // ENUM_CALENDAR_EVENT_TYPE
        public int sector;
        public int frequency;
        public int time_mode;
        public long country_id;
        public int unit;
        public int importance;     // ENUM_CALENDAR_EVENT_IMPORTANCE
        public int multiplier;
        public uint digits;
        public string source_url;
        public string event_code;
        public string name;
    }
}
