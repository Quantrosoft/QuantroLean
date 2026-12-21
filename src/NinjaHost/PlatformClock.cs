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
using System.Reflection;

namespace QuantroLean.NinjaHost
{
   /// <summary>[PLATFORM-TIME-ZONE] The time zone the platform shows its bar times in. NinjaTrader's Time[] is wall time
   /// of the zone set in its options (by default the PC's), and a strategy that trades "9:30" was written on a platform
   /// set to its author's zone. On a PC in another zone the same strategy trades other hours.
   ///
   /// The zone is set for this process only, in the runtime's cache of the local zone: strategies read it over several
   /// ways (Time[], TimeZoneInfo.Local, DateTime.ToLocalTime, GeneralOptions.TimeZoneInfo) and all have to agree.
   /// DateTime.Now is not covered (the runtime takes it from the operating system). One backtest process runs one
   /// strategy, so nothing else sees the change.</summary>
   internal static class PlatformClock
   {
      /// <summary>Makes <paramref name="zoneId"/> (a Windows or IANA id) the process's local zone. Throws when the runtime
      /// does not take it: a run on the wrong clock is worse than none.</summary>
      public static void Use(string zoneId)
      {
         var zone = TimeZoneInfo.FindSystemTimeZoneById(zoneId);
         // A copy: the runtime treats its local zone object as "local time", and the object FindSystemTimeZoneById
         // returns is the one a strategy gets for the same id.
         var local = TimeZoneInfo.CreateCustomTimeZone(zone.Id, zone.BaseUtcOffset, zone.DisplayName, zone.StandardName,
            zone.DaylightName, zone.GetAdjustmentRules(), !zone.SupportsDaylightSavingTime);

         const BindingFlags Hidden = BindingFlags.NonPublic | BindingFlags.Static | BindingFlags.Instance;
         var cache = typeof(TimeZoneInfo).GetField("s_cachedData", Hidden)?.GetValue(null);
         var field = cache?.GetType().GetField("_localTimeZone", Hidden);
         if (field == null)
            throw new NotSupportedException("[PLATFORM-TIME-ZONE] this .NET runtime (" + Environment.Version
               + ") keeps its local time zone elsewhere; the platform's zone cannot be set. No fallback.");
         field.SetValue(cache, local);

         foreach (var month in new[] { 1, 7 })
         {
            var utc = new DateTime(2026, month, 15, 12, 0, 0, DateTimeKind.Utc);
            var want = TimeZoneInfo.ConvertTimeFromUtc(utc, zone);
            if (utc.ToLocalTime() != want || TimeZoneInfo.ConvertTimeFromUtc(utc, TimeZoneInfo.Local) != want
                || DateTime.SpecifyKind(want, DateTimeKind.Local).ToUniversalTime() != utc)
               throw new InvalidOperationException("[PLATFORM-TIME-ZONE] '" + zoneId + "' is set but " + utc.ToString("u")
                  + " still converts to " + utc.ToLocalTime().ToString("s") + ", not " + want.ToString("s") + ".");
         }
      }
   }
}
