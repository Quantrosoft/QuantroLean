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
using System.Diagnostics;
using System.Runtime.InteropServices;

namespace QuantroLean.Pine.Runtime
{
    /// <summary>The CPU time the calling thread has used so far (user and kernel): GetThreadTimes on Windows,
    /// clock_gettime(CLOCK_THREAD_CPUTIME_ID) on Linux and macOS; elsewhere, or when the call fails, the time since the
    /// process started on a monotonic clock. The time limit of a run (<see cref="PineContext.Deadline"/>) counts it, so
    /// that time spent waiting for a processor does not count. The CPU time itself still grows when the machine is busy:
    /// two published scripts that took 19.3 s and 13.7 s alone used more than 30 s in a run test beside other work on
    /// 10.12.2026, so a script near the limit can still change its class with the load.</summary>
    public static class ThreadCpu
    {
        private static readonly Stopwatch Clock = Stopwatch.StartNew();

        public static TimeSpan Now()
        {
            try
            {
                if (OperatingSystem.IsWindows())
                {
                    if (GetThreadTimes(GetCurrentThread(), out _, out _, out long kernel, out long user))
                        return TimeSpan.FromTicks(kernel + user);
                }
                else if (OperatingSystem.IsLinux() || OperatingSystem.IsMacOS())
                {
                    // CLOCK_THREAD_CPUTIME_ID: 3 on Linux, 16 on macOS (their time.h).
                    if (ClockGetTime(OperatingSystem.IsLinux() ? 3 : 16, out var ts) == 0)
                        return TimeSpan.FromTicks(ts.Seconds * TimeSpan.TicksPerSecond + ts.Nanoseconds / 100);
                }
            }
            catch (DllNotFoundException)
            {
            }
            catch (EntryPointNotFoundException)
            {
            }
            return Clock.Elapsed;
        }

        [DllImport("kernel32.dll")]
        private static extern IntPtr GetCurrentThread();

        // FILETIME values are 100-nanosecond units, the unit of TimeSpan ticks.
        [DllImport("kernel32.dll", SetLastError = true)]
        [return: MarshalAs(UnmanagedType.Bool)]
        private static extern bool GetThreadTimes(IntPtr thread, out long creation, out long exit, out long kernel, out long user);

        [StructLayout(LayoutKind.Sequential)]
        private struct TimeSpec
        {
            public long Seconds;
            public long Nanoseconds;
        }

        [DllImport("libc", EntryPoint = "clock_gettime")]
        private static extern int ClockGetTime(int clock, out TimeSpec time);
    }
}
