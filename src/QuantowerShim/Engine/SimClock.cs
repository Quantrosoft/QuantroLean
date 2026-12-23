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
using System.ComponentModel;
using System.Threading;
using System.Threading.Tasks;

namespace QuantroLean.QuantowerShim
{
   /// <summary>What a strategy reads of the program it runs in (AppDomain.CurrentDomain): the platform's, not the run's.</summary>
   public static class SimProgram
   {
      public static string BaseDirectory => "C:\\Quantower\\";
      public static string FriendlyName => "Starter";
   }

   /// <summary>[SIM-CLOCK] The time of the run. The compiler of the corpus tool puts these types in the place of the
   /// computer's clock, timers, stopwatches, delays and threads in a strategy's source, so that "every second", "60
   /// seconds after the entry" and "flat at 15:55" follow the data. Everything runs on the thread of the run: a timer
   /// fires between two ticks, a delay completes at its time.</summary>
   public static class SimClock
   {
      private static readonly PriorityQueue<Action, (long Due, long Order)> s_due = new PriorityQueue<Action, (long, long)>();
      private static long s_order;
      private static long s_sleepsHere;
      private static long s_slept;
      private static long s_ticks = DateTime.UnixEpoch.Ticks;

      /// <summary>The time of the data plus what a handler has slept since [SLEEP-PASSES-TIME].</summary>
      public static long Ticks => s_ticks + s_slept;
      public static DateTime UtcNow => new DateTime(Ticks, DateTimeKind.Utc);
      public static DateTime Now => UtcNow.ToLocalTime();
      public static DateTime Today => Now.Date;
      public static DateTimeOffset OffsetUtcNow => new DateTimeOffset(UtcNow);
      public static DateTimeOffset OffsetNow => new DateTimeOffset(Now);
      public static long TickCount64 => Ticks / TimeSpan.TicksPerMillisecond;
      public static int TickCount => unchecked((int)TickCount64);

      /// <summary>Timers and delays shorter than this fire once per this time (the ticks of a bar path are 20 seconds
      /// apart; a 50 ms poll over a year would only cost time).</summary>
      public static TimeSpan ShortestStep { get; set; } = TimeSpan.FromSeconds(1);

      internal static long Fired { get; private set; }

      internal static void Set(long ticks)
      {
         if (ticks <= s_ticks) return;
         s_slept = Math.Max(0, s_ticks + s_slept - ticks);   // the clock never goes back
         s_ticks = ticks;
         s_sleepsHere = 0;
      }

      /// <summary>Moves the clock to a tick's time; what is due before it runs first, each at its own time.</summary>
      internal static void Advance(long ticks)
      {
         while (s_due.TryPeek(out var action, out var key) && key.Due <= ticks)
         {
            s_due.Dequeue();
            Set(key.Due);
            Fired++;
            action();
            QtEngine.Active.Drain();
         }
         Set(ticks);
      }

      internal static void Schedule(long due, Action action) => s_due.Enqueue(action, (Math.Max(due, s_ticks), s_order++));

      /// <summary>[DAILY-START] timers and delays of a strategy instance that is gone.</summary>
      internal static void DropTimers() => s_due.Clear();

      internal static long Step(TimeSpan wanted) => Math.Max(wanted.Ticks, ShortestStep.Ticks);

      /// <summary>[SLEEP-PASSES-TIME] A wait inside a handler: the platform's other threads would deliver the pending
      /// events meanwhile, so they are delivered here, and the clock the strategy reads moves by the wait - a loop
      /// "until the history is there, at most 5 seconds" ends after its 5 seconds. No tick arrives meanwhile: a loop
      /// that waits for one without a limit of its own ends with an exception.</summary>
      public static void Sleep(int milliseconds)
      {
         if (++s_sleepsHere > 100000)
            throw new InvalidOperationException("[SIM-CLOCK] a loop waits for something that cannot happen while a handler of the strategy runs.");
         s_slept += Math.Max(0, milliseconds) * TimeSpan.TicksPerMillisecond;
         QtEngine.Active.Drain();
      }
      public static void Sleep(TimeSpan time) => Sleep((int)Math.Min(time.TotalMilliseconds, int.MaxValue));
   }

   /// <summary>System.Threading.Timer on the run's time.</summary>
   public sealed class SimThreadingTimer : IDisposable, IAsyncDisposable
   {
      private readonly TimerCallback _callback;
      private readonly object _state;
      private int _version;

      public SimThreadingTimer(TimerCallback callback) { _callback = callback; _state = this; }
      public SimThreadingTimer(TimerCallback callback, object state, int dueTime, int period) : this(callback, state, (long)dueTime, period) { }
      public SimThreadingTimer(TimerCallback callback, object state, uint dueTime, uint period) : this(callback, state, (long)dueTime, period) { }
      public SimThreadingTimer(TimerCallback callback, object state, TimeSpan dueTime, TimeSpan period)
         : this(callback, state, (long)dueTime.TotalMilliseconds, (long)period.TotalMilliseconds) { }
      public SimThreadingTimer(TimerCallback callback, object state, long dueTime, long period)
      {
         _callback = callback;
         _state = state;
         Change(dueTime, period);
      }

      public bool Change(int dueTime, int period) => Change((long)dueTime, period);
      public bool Change(uint dueTime, uint period) => Change((long)dueTime, period);
      public bool Change(TimeSpan dueTime, TimeSpan period) => Change((long)dueTime.TotalMilliseconds, (long)period.TotalMilliseconds);
      public bool Change(long dueTime, long period)
      {
         var version = ++_version;
         if (dueTime >= 0)
            Next(SimClock.Ticks + dueTime * TimeSpan.TicksPerMillisecond, period, version);
         return true;
      }

      private void Next(long due, long period, int version) => SimClock.Schedule(due, () =>
      {
         if (version != _version) return;
         if (period > 0)
            Next(due + SimClock.Step(TimeSpan.FromMilliseconds(period)), period, version);
         QtEngine.Active.Invoke("Timer", _callback, c => c(_state));
      });

      public void Dispose() => _version++;
      public bool Dispose(WaitHandle notifyObject) { _version++; return true; }
      public ValueTask DisposeAsync() { _version++; return ValueTask.CompletedTask; }
   }

   /// <summary>System.Timers.Timer on the run's time.</summary>
   public class SimTimersTimer : IDisposable
   {
      private int _version;
      private bool _enabled;
      private double _interval = 100;

      public SimTimersTimer() { }
      public SimTimersTimer(double interval) { _interval = interval; }
      public SimTimersTimer(TimeSpan interval) { _interval = interval.TotalMilliseconds; }

      public event System.Timers.ElapsedEventHandler Elapsed;
      public event EventHandler Disposed;
      public bool AutoReset { get; set; } = true;
      public ISynchronizeInvoke SynchronizingObject { get; set; }
      public double Interval { get => _interval; set { _interval = value; if (_enabled) Restart(); } }
      public bool Enabled { get => _enabled; set { if (value) Start(); else Stop(); } }
      public void Start() { if (_enabled) return; _enabled = true; Restart(); }
      public void Stop() { _enabled = false; _version++; }
      public void Close() => Stop();
      public void Dispose() { Stop(); Disposed?.Invoke(this, EventArgs.Empty); }

      private void Restart()
      {
         var version = ++_version;
         Next(SimClock.Ticks + SimClock.Step(TimeSpan.FromMilliseconds(_interval)), version);
      }

      private void Next(long due, int version) => SimClock.Schedule(due, () =>
      {
         if (version != _version || !_enabled) return;
         if (AutoReset) Next(due + SimClock.Step(TimeSpan.FromMilliseconds(_interval)), version);
         else _enabled = false;
         var args = new System.Timers.ElapsedEventArgs(SimClock.Now);
         QtEngine.Active.Invoke("Timer.Elapsed", Elapsed, h => h(this, args));
      });
   }

   /// <summary>System.Diagnostics.Stopwatch on the run's time.</summary>
   public class SimStopwatch
   {
      public static readonly long Frequency = TimeSpan.TicksPerSecond;
      public static readonly bool IsHighResolution = true;
      private long _start, _sum;
      public bool IsRunning { get; private set; }
      public static SimStopwatch StartNew() { var watch = new SimStopwatch(); watch.Start(); return watch; }
      public static long GetTimestamp() => SimClock.Ticks;
      public static TimeSpan GetElapsedTime(long startingTimestamp) => new TimeSpan(SimClock.Ticks - startingTimestamp);
      public static TimeSpan GetElapsedTime(long startingTimestamp, long endingTimestamp) => new TimeSpan(endingTimestamp - startingTimestamp);
      public void Start() { if (IsRunning) return; IsRunning = true; _start = SimClock.Ticks; }
      public void Stop() { if (!IsRunning) return; IsRunning = false; _sum += SimClock.Ticks - _start; }
      public void Reset() { IsRunning = false; _sum = 0; }
      public void Restart() { Reset(); Start(); }
      public long ElapsedTicks => _sum + (IsRunning ? SimClock.Ticks - _start : 0);
      public long ElapsedMilliseconds => ElapsedTicks / TimeSpan.TicksPerMillisecond;
      public TimeSpan Elapsed => new TimeSpan(ElapsedTicks);
   }

   /// <summary>Task.Run runs at once, on the thread of the run; Task.Delay completes at its time.</summary>
   public static class SimTask
   {
      public static Task Run(Action action)
      {
         try { action(); return Task.CompletedTask; }
         catch (Exception e) { QtEngine.Active.Failed("Task.Run", e); return Task.FromException(e); }
      }
      public static Task Run(Action action, CancellationToken token) => token.IsCancellationRequested ? Task.FromCanceled(token) : Run(action);
      public static Task Run(Func<Task> function) => Watch(Start(function));
      public static Task Run(Func<Task> function, CancellationToken token) => token.IsCancellationRequested ? Task.FromCanceled(token) : Run(function);
      public static Task<T> Run<T>(Func<T> function)
      {
         try { return Task.FromResult(function()); }
         catch (Exception e) { QtEngine.Active.Failed("Task.Run", e); return Task.FromException<T>(e); }
      }
      public static Task<T> Run<T>(Func<T> function, CancellationToken token) => token.IsCancellationRequested ? Task.FromCanceled<T>(token) : Run(function);
      public static Task<T> Run<T>(Func<Task<T>> function)
      {
         try { var task = function(); Watch(task); return task; }
         catch (Exception e) { QtEngine.Active.Failed("Task.Run", e); return Task.FromException<T>(e); }
      }
      public static Task<T> Run<T>(Func<Task<T>> function, CancellationToken token) => token.IsCancellationRequested ? Task.FromCanceled<T>(token) : Run(function);

      private static Task Start(Func<Task> function)
      {
         try { return function(); }
         catch (Exception e) { return Task.FromException(e); }
      }

      private static Task Watch(Task task)
      {
         task.ContinueWith(t => QtEngine.Active.Failed("Task", t.Exception.InnerException ?? t.Exception), CancellationToken.None,
            TaskContinuationOptions.OnlyOnFaulted | TaskContinuationOptions.ExecuteSynchronously, TaskScheduler.Default);
         return task;
      }

      public static Task Delay(int milliseconds) => Delay(TimeSpan.FromMilliseconds(milliseconds), CancellationToken.None);
      public static Task Delay(int milliseconds, CancellationToken token) => Delay(TimeSpan.FromMilliseconds(milliseconds), token);
      public static Task Delay(TimeSpan time) => Delay(time, CancellationToken.None);
      public static Task Delay(TimeSpan time, CancellationToken token)
      {
         if (token.IsCancellationRequested) return Task.FromCanceled(token);
         if (time == TimeSpan.Zero) return Task.CompletedTask;
         var source = new TaskCompletionSource();
         if (time > TimeSpan.Zero)
            SimClock.Schedule(SimClock.Ticks + SimClock.Step(time), () => source.TrySetResult());
         if (token.CanBeCanceled)
            token.Register(() => source.TrySetCanceled(token));
         return source.Task;
      }
   }

   /// <summary>[NO-THREADS] A thread of the strategy's own does not run (a run has one thread, on the data's time); each
   /// Start is counted and named in the host's end line.</summary>
   public class SimThread
   {
      public SimThread(ThreadStart start) { }
      public SimThread(ParameterizedThreadStart start) { }
      public SimThread(ThreadStart start, int maxStackSize) { }
      public string Name { get; set; }
      public bool IsBackground { get; set; }
      public bool IsAlive => false;
      public int ManagedThreadId => 1;
      public ThreadPriority Priority { get; set; }
      public void DisableComObjectEagerCleanup() { }
      public static SimThread CurrentThread { get; } = new SimThread((ThreadStart)null) { Name = "run" };
      public void Start() => QtEngine.Active.ThreadsNotRun++;
      public void Start(object parameter) => QtEngine.Active.ThreadsNotRun++;
      public void Join() { }
      public bool Join(int milliseconds) => true;
      public bool Join(TimeSpan time) => true;
      public void Interrupt() { }
      public static void Sleep(int milliseconds) => SimClock.Sleep(milliseconds);
      public static void Sleep(TimeSpan time) => SimClock.Sleep(time);
      public static bool Yield() { SimClock.Sleep(0); return true; }
      public static void SpinWait(int iterations) { }
      public static void MemoryBarrier() { }
   }
}
