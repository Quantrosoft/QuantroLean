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

using System;

namespace QuantroLean.Mql.Runtime
{
    /// <summary>
    /// The ambient world for the current EA run. MQL's standard-library classes (CTrade and the rest) are global and
    /// talk to the terminal's current chart; they are not handed an environment, so a run sets this thread-static
    /// before the first event. <see cref="MqlProgram.Attach"/> sets it; a standard-library class reads
    /// <see cref="Current"/>. One EA runs on one thread at a time, so a thread-static is enough.
    /// </summary>
    public static class MqlRuntimeContext
    {
        [ThreadStatic] private static IMqlEnvironment _current;

        public static IMqlEnvironment Current
        {
            get => _current;
            set => _current = value;
        }
    }
}
