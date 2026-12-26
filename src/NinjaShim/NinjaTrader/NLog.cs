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

// [LOGGING-LIBRARY] The names of the logging library NLog that strategies of the corpus write their protocols with. Written from the
// way its public interface is used; nothing is written anywhere: no logger is enabled, a configuration is not read.

using System;
using System.Collections.Generic;

namespace NLog
{
   public sealed class LogLevel : IComparable
   {
      private readonly int _ordinal;
      private LogLevel(string name, int ordinal) { Name = name; _ordinal = ordinal; }
      public static readonly LogLevel Trace = new LogLevel("Trace", 0), Debug = new LogLevel("Debug", 1), Info = new LogLevel("Info", 2),
         Warn = new LogLevel("Warn", 3), Error = new LogLevel("Error", 4), Fatal = new LogLevel("Fatal", 5), Off = new LogLevel("Off", 6);
      public string Name { get; }
      public int Ordinal => _ordinal;
      public int CompareTo(object other) => _ordinal.CompareTo(((LogLevel)other)._ordinal);
      public override string ToString() => Name;
   }

   public class LogEventInfo
   {
      public LogEventInfo() { }
      public LogEventInfo(LogLevel level, string loggerName, string message) { Level = level; LoggerName = loggerName; Message = message; }
      public LogEventInfo(LogLevel level, string loggerName, IFormatProvider provider, string message, object[] parameters)
         : this(level, loggerName, message) => Parameters = parameters;
      public LogEventInfo(LogLevel level, string loggerName, IFormatProvider provider, string message, object[] parameters, Exception exception)
         : this(level, loggerName, provider, message, parameters) => Exception = exception;
      public static LogEventInfo Create(LogLevel level, string loggerName, string message) => new LogEventInfo(level, loggerName, message);
      public LogLevel Level { get; set; }
      public string LoggerName { get; set; }
      public string Message { get; set; }
      public object[] Parameters { get; set; }
      public Exception Exception { get; set; }
      public DateTime TimeStamp { get; set; }
      public IDictionary<object, object> Properties { get; } = new Dictionary<object, object>();
   }

   public interface ILogger
   {
      string Name { get; }
      bool IsEnabled(LogLevel level);
      void Log(LogEventInfo entry);
   }

   public class Logger : ILogger
   {
      internal Logger(string name) { Name = name; }
      public string Name { get; }
      public bool IsEnabled(LogLevel level) => false;
      public bool IsTraceEnabled => false;
      public bool IsDebugEnabled => false;
      public bool IsInfoEnabled => false;
      public bool IsWarnEnabled => false;
      public bool IsErrorEnabled => false;
      public Logger WithProperty(string key, object value) => this;
      public void SetProperty(string key, object value) { }
      public void Log(LogEventInfo entry) { }
      public void Log(LogLevel level, string message, params object[] args) { }
      public void Log(LogLevel level, Exception exception, string message, params object[] args) { }
      public void Trace(object value) { }
      public void Trace(string message, params object[] args) { }
      public void Debug(object value) { }
      public void Debug(string message, params object[] args) { }
      public void Info(object value) { }
      public void Info(string message, params object[] args) { }
      public void Warn(object value) { }
      public void Warn(string message, params object[] args) { }
      public void Warn(Exception exception, string message = "", params object[] args) { }
      public void Error(object value) { }
      public void Error(string message, params object[] args) { }
      public void Error(Exception exception, string message = "", params object[] args) { }
      public void Fatal(object value) { }
      public void Fatal(string message, params object[] args) { }
      public void Fatal(Exception exception, string message = "", params object[] args) { }
   }

   public static class LogManager
   {
      public static Config.LoggingConfiguration Configuration { get; set; }
      public static Logger GetLogger(string name) => new Logger(name);
      public static Logger GetCurrentClassLogger() => new Logger("");
      public static Logger CreateNullLogger() => new Logger("");
      public static void ReconfigExistingLoggers() { }
      public static void Flush() { }
      public static void Shutdown() { }
   }

   public static class GlobalDiagnosticsContext
   {
      private static readonly Dictionary<string, object> Held = new Dictionary<string, object>();
      public static void Set(string item, object value) => Held[item] = value;
      public static string Get(string item) => Held.TryGetValue(item, out var v) ? v?.ToString() ?? "" : "";
      public static void Clear() => Held.Clear();
   }
}

namespace NLog.Config
{
   public class LoggingConfiguration
   {
      public IDictionary<string, object> Variables { get; } = new Dictionary<string, object>();
      public void AddRule(LogLevel from, LogLevel to, Targets.Target target, string loggerNamePattern = "*") { }
      public void AddTarget(string name, Targets.Target target) { }
   }

   public class XmlLoggingConfiguration : LoggingConfiguration
   {
      public XmlLoggingConfiguration(string fileName) { }
   }
}

namespace NLog.Targets
{
   public abstract class Target
   {
      public string Name { get; set; }
   }

   public class FileTarget : Target
   {
      public FileTarget() { }
      public FileTarget(string name) { Name = name; }
      public object FileName { get; set; }
      public object Layout { get; set; }
      public bool KeepFileOpen { get; set; }
      public bool DeleteOldFileOnStartup { get; set; }
   }
}
