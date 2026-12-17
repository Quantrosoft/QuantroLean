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
using System.Threading;
using System.Windows.Threading;

namespace QuantroLean.NinjaShim.Hosting
{
   /// <summary>[SCRIPT-DISPATCHER] The user-interface thread a script's <c>Dispatcher</c> belongs to: one STA thread per
   /// process running a WPF dispatcher, as the platform's scripts get the dispatcher of its user-interface thread.
   /// Measured on a replay of the platform: the dispatcher is set from DataLoaded to Terminated, CheckAccess() is false on
   /// the script's thread, Invoke runs the action before it returns, and InvokeAsync / BeginInvoke run their actions on
   /// the user-interface thread after the bar update that posted them (the ones posted on bar 10 had run when bar 11
   /// began; all 101 actions of the run ran). The thread here runs posted actions at once; after every call into a
   /// script the runtime waits until the actions posted meanwhile have run (Drain), so that a run gives the same result
   /// every time: they are done before the next event.
   /// An exception in such an action goes to the error sink of the script that touched the dispatcher last and does not
   /// stop the thread.</summary>
   public static class ShimUiThread
   {
      private static readonly object Gate = new object();
      private static Dispatcher _dispatcher;
      private static long _postedCount;   // operations posted to the thread so far (Invoke included)
      private static long _drainedCount;  // _postedCount after the last Drain's own operation

      /// <summary>Receives an exception thrown by an action on the user-interface thread.</summary>
      public static Action<Exception> ErrorSink { get; set; }

      /// <summary>The dispatcher of the user-interface thread (started on first use).</summary>
      public static Dispatcher Dispatcher
      {
         get
         {
            var d = Volatile.Read(ref _dispatcher);
            if (d != null) return d;
            lock (Gate)
            {
               if (_dispatcher != null) return _dispatcher;
               using var ready = new ManualResetEventSlim(false);
               Dispatcher created = null;
               var thread = new Thread(() =>
               {
                  created = Dispatcher.CurrentDispatcher;
                  created.Hooks.OperationPosted += (s, e) => Interlocked.Increment(ref _postedCount);
                  created.UnhandledException += (s, e) =>
                  {
                     ErrorSink?.Invoke(e.Exception);
                     e.Handled = true;
                  };
                  ready.Set();
                  Dispatcher.Run();
               })
               {
                  IsBackground = true,
                  Name = "ShimUiThread",
               };
               thread.SetApartmentState(ApartmentState.STA);
               thread.Start();
               ready.Wait();
               Volatile.Write(ref _dispatcher, created);
               return created;
            }
         }
      }

      /// <summary>Wait until the actions posted to the user-interface thread since the last call have run (and the ones
      /// they posted in turn): an empty action at the lowest priority runs after all of them. A counter read only when
      /// nothing was posted. Called by the runtime after every call into a script.</summary>
      public static void Drain()
      {
         var d = Volatile.Read(ref _dispatcher);
         if (d == null || d.CheckAccess()) return;
         for (int round = 0; round < 100; round++)
         {
            long posted = Interlocked.Read(ref _postedCount);
            if (posted == Interlocked.Read(ref _drainedCount)) return;
            d.Invoke(() => { }, DispatcherPriority.SystemIdle);
            Interlocked.Exchange(ref _drainedCount, posted + 1);   // + 1: this empty action
         }
      }
   }
}
