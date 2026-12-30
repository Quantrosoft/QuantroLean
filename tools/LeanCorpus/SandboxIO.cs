/*
MIT License

Copyright (c) 2026 Quantrosoft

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
using System.Linq;
using System.Text;

// [SANDBOX-IO] The file system a corpus strategy sees: the corpus compilers rewrite its uses of System.IO.File,
// Directory, FileInfo, DirectoryInfo, StreamWriter, StreamReader, FileStream and FileSystemWatcher to these types
// (CorpusCompiler.SandboxIO). Every path a strategy passes is taken below one folder of the run (Root): drive, root and
// ".." cannot leave it, a path already inside it stays. A file the strategy did not write there does not exist, as on a
// machine where it never ran. Members these types do not have stay compile errors of the strategy (a gap to fill here),
// never a way around the refusal scan, which runs on the rewritten code.
namespace QuantroLean.Sandbox.IO
{
   public static class SandboxPaths
   {
      private static string s_root;

      /// <summary>QL_SANDBOX_DIR, else the folder "sandbox_fs" in the process's working directory (the run folder).</summary>
      public static string Root
      {
         get
         {
            if (s_root == null)
            {
               var root = Environment.GetEnvironmentVariable("QL_SANDBOX_DIR");
               if (string.IsNullOrEmpty(root))
                  root = System.IO.Path.Combine(Environment.CurrentDirectory, "sandbox_fs");
               root = System.IO.Path.GetFullPath(root).TrimEnd('\\', '/');
               System.IO.Directory.CreateDirectory(root);
               s_root = root;
            }
            return s_root;
         }
      }

      /// <summary>The path below Root a strategy's path stands for.</summary>
      public static string Map(string path)
      {
         if (path == null)
            throw new ArgumentNullException(nameof(path));
         if (path.Length == 0)
            throw new ArgumentException("The path is empty.", nameof(path));
         var root = Root;
         var p = path.Replace('/', '\\');
         if (System.IO.Path.IsPathRooted(p))
         {
            var full = System.IO.Path.GetFullPath(p);
            if (Inside(full, root))
               return full;
            p = full.Substring(System.IO.Path.GetPathRoot(full).Length);
         }
         var mapped = System.IO.Path.GetFullPath(System.IO.Path.Combine(root, p));
         return Inside(mapped, root) ? mapped : System.IO.Path.Combine(root, System.IO.Path.GetFileName(p.TrimEnd('\\')));
      }

      /// <summary>A search pattern matches names in one folder: one with a folder part or ".." could list another folder.</summary>
      public static string Pattern(string searchPattern)
      {
         if (searchPattern == null)
            throw new ArgumentNullException(nameof(searchPattern));
         if (searchPattern.IndexOfAny(new[] { '\\', '/', ':' }) >= 0 || searchPattern.Contains(".."))
            throw new ArgumentException("A search pattern may not contain a folder part or \"..\".", nameof(searchPattern));
         return searchPattern;
      }

      private static bool Inside(string full, string root) =>
         full.Equals(root, StringComparison.OrdinalIgnoreCase) ||
         full.StartsWith(root + "\\", StringComparison.OrdinalIgnoreCase);
   }

   public static class File
   {
      private static string M(string p) => SandboxPaths.Map(p);
      private static void Parent(string mapped) => System.IO.Directory.CreateDirectory(System.IO.Path.GetDirectoryName(mapped));

      public static bool Exists(string path) => path != null && path.Length > 0 && System.IO.File.Exists(M(path));
      public static void WriteAllText(string path, string contents) { var m = M(path); Parent(m); System.IO.File.WriteAllText(m, contents); }
      public static void WriteAllText(string path, string contents, Encoding encoding) { var m = M(path); Parent(m); System.IO.File.WriteAllText(m, contents, encoding); }
      public static void AppendAllText(string path, string contents) { var m = M(path); Parent(m); System.IO.File.AppendAllText(m, contents); }
      public static void AppendAllText(string path, string contents, Encoding encoding) { var m = M(path); Parent(m); System.IO.File.AppendAllText(m, contents, encoding); }
      public static void WriteAllLines(string path, IEnumerable<string> contents) { var m = M(path); Parent(m); System.IO.File.WriteAllLines(m, contents); }
      public static void WriteAllLines(string path, string[] contents) { var m = M(path); Parent(m); System.IO.File.WriteAllLines(m, contents); }
      public static void WriteAllLines(string path, IEnumerable<string> contents, Encoding encoding) { var m = M(path); Parent(m); System.IO.File.WriteAllLines(m, contents, encoding); }
      public static void AppendAllLines(string path, IEnumerable<string> contents) { var m = M(path); Parent(m); System.IO.File.AppendAllLines(m, contents); }
      public static void WriteAllBytes(string path, byte[] bytes) { var m = M(path); Parent(m); System.IO.File.WriteAllBytes(m, bytes); }
      public static string ReadAllText(string path) => System.IO.File.ReadAllText(M(path));
      public static string ReadAllText(string path, Encoding encoding) => System.IO.File.ReadAllText(M(path), encoding);
      public static string[] ReadAllLines(string path) => System.IO.File.ReadAllLines(M(path));
      public static string[] ReadAllLines(string path, Encoding encoding) => System.IO.File.ReadAllLines(M(path), encoding);
      public static IEnumerable<string> ReadLines(string path) => System.IO.File.ReadLines(M(path));
      public static byte[] ReadAllBytes(string path) => System.IO.File.ReadAllBytes(M(path));
      public static void Delete(string path) => System.IO.File.Delete(M(path));
      public static void Move(string sourceFileName, string destFileName) { var d = M(destFileName); Parent(d); System.IO.File.Move(M(sourceFileName), d); }
      public static void Move(string sourceFileName, string destFileName, bool overwrite) { var d = M(destFileName); Parent(d); System.IO.File.Move(M(sourceFileName), d, overwrite); }
      public static void Copy(string sourceFileName, string destFileName) { var d = M(destFileName); Parent(d); System.IO.File.Copy(M(sourceFileName), d); }
      public static void Copy(string sourceFileName, string destFileName, bool overwrite) { var d = M(destFileName); Parent(d); System.IO.File.Copy(M(sourceFileName), d, overwrite); }
      public static void Replace(string sourceFileName, string destinationFileName, string destinationBackupFileName) =>
         System.IO.File.Replace(M(sourceFileName), M(destinationFileName), destinationBackupFileName == null ? null : M(destinationBackupFileName));
      public static void Replace(string sourceFileName, string destinationFileName, string destinationBackupFileName, bool ignoreMetadataErrors) =>
         System.IO.File.Replace(M(sourceFileName), M(destinationFileName), destinationBackupFileName == null ? null : M(destinationBackupFileName), ignoreMetadataErrors);
      public static DateTime GetLastWriteTimeUtc(string path) => System.IO.File.GetLastWriteTimeUtc(M(path));
      public static DateTime GetLastWriteTime(string path) => System.IO.File.GetLastWriteTime(M(path));
      public static DateTime GetCreationTime(string path) => System.IO.File.GetCreationTime(M(path));
      public static System.IO.FileAttributes GetAttributes(string path) => System.IO.File.GetAttributes(M(path));
      public static StreamWriter AppendText(string path) => new StreamWriter(path, true);
      public static StreamWriter CreateText(string path) => new StreamWriter(path, false);
      public static StreamReader OpenText(string path) => new StreamReader(path);
      public static FileStream Create(string path) => new FileStream(path, System.IO.FileMode.Create, System.IO.FileAccess.ReadWrite);
      public static FileStream OpenRead(string path) => new FileStream(path, System.IO.FileMode.Open, System.IO.FileAccess.Read, System.IO.FileShare.Read);
      public static FileStream OpenWrite(string path) => new FileStream(path, System.IO.FileMode.OpenOrCreate, System.IO.FileAccess.Write);
      public static FileStream Open(string path, System.IO.FileMode mode) => new FileStream(path, mode);
      public static FileStream Open(string path, System.IO.FileMode mode, System.IO.FileAccess access) => new FileStream(path, mode, access);
      public static FileStream Open(string path, System.IO.FileMode mode, System.IO.FileAccess access, System.IO.FileShare share) =>
         new FileStream(path, mode, access, share);
   }

   public static class Directory
   {
      private static string M(string p) => SandboxPaths.Map(p);

      public static bool Exists(string path) => path != null && path.Length > 0 && System.IO.Directory.Exists(M(path));
      public static DirectoryInfo CreateDirectory(string path) { var m = M(path); System.IO.Directory.CreateDirectory(m); return new DirectoryInfo(m); }
      public static void Delete(string path) => System.IO.Directory.Delete(M(path));
      public static void Delete(string path, bool recursive) => System.IO.Directory.Delete(M(path), recursive);
      public static string[] GetFiles(string path) => System.IO.Directory.GetFiles(M(path));
      public static string[] GetFiles(string path, string searchPattern) => System.IO.Directory.GetFiles(M(path), SandboxPaths.Pattern(searchPattern));
      public static string[] GetFiles(string path, string searchPattern, System.IO.SearchOption searchOption) =>
         System.IO.Directory.GetFiles(M(path), SandboxPaths.Pattern(searchPattern), searchOption);
      public static IEnumerable<string> EnumerateFiles(string path) => System.IO.Directory.EnumerateFiles(M(path));
      public static IEnumerable<string> EnumerateFiles(string path, string searchPattern) => System.IO.Directory.EnumerateFiles(M(path), SandboxPaths.Pattern(searchPattern));
      public static string[] GetDirectories(string path) => System.IO.Directory.GetDirectories(M(path));
      public static string GetCurrentDirectory() => SandboxPaths.Root;
      public static DateTime GetLastWriteTime(string path) => System.IO.Directory.GetLastWriteTime(M(path));
   }

   /// <summary>System.IO.FileInfo is sealed: this one carries the mapped path.</summary>
   public sealed class FileInfo
   {
      private readonly System.IO.FileInfo _info;
      public FileInfo(string fileName) { _info = new System.IO.FileInfo(SandboxPaths.Map(fileName)); }
      public string FullName => _info.FullName;
      public string Name => _info.Name;
      public string Extension => _info.Extension;
      public string DirectoryName => _info.DirectoryName;
      public DirectoryInfo Directory => new DirectoryInfo(_info.DirectoryName);
      public bool Exists => _info.Exists;
      public long Length => _info.Length;
      public DateTime LastWriteTime => _info.LastWriteTime;
      public DateTime LastWriteTimeUtc => _info.LastWriteTimeUtc;
      public DateTime CreationTime => _info.CreationTime;
      public bool IsReadOnly => _info.IsReadOnly;
      public void Refresh() => _info.Refresh();
      public void Delete() => _info.Delete();
      public StreamWriter CreateText() => new StreamWriter(_info.FullName, false);
      public StreamWriter AppendText() => new StreamWriter(_info.FullName, true);
      public StreamReader OpenText() => new StreamReader(_info.FullName);
      public FileStream Create() => new FileStream(_info.FullName, System.IO.FileMode.Create, System.IO.FileAccess.ReadWrite);
      public FileStream OpenRead() => new FileStream(_info.FullName, System.IO.FileMode.Open, System.IO.FileAccess.Read, System.IO.FileShare.Read);
      public void MoveTo(string destFileName) => _info.MoveTo(SandboxPaths.Map(destFileName));
      public FileInfo CopyTo(string destFileName, bool overwrite = false) => new FileInfo(_info.CopyTo(SandboxPaths.Map(destFileName), overwrite).FullName);
      public override string ToString() => _info.ToString();
   }

   /// <summary>System.IO.DirectoryInfo is sealed: this one carries the mapped path.</summary>
   public sealed class DirectoryInfo
   {
      private readonly System.IO.DirectoryInfo _info;
      public DirectoryInfo(string path) { _info = new System.IO.DirectoryInfo(SandboxPaths.Map(path)); }
      public string FullName => _info.FullName;
      public string Name => _info.Name;
      public bool Exists => _info.Exists;
      public DateTime LastWriteTime => _info.LastWriteTime;
      public DateTime CreationTime => _info.CreationTime;
      public DirectoryInfo Parent => _info.Parent == null ? null : new DirectoryInfo(_info.Parent.FullName);
      public void Create() => _info.Create();
      private DirectoryInfo Created() { _info.Create(); return this; }
      public void Refresh() => _info.Refresh();
      public void Delete() => _info.Delete();
      public void Delete(bool recursive) => _info.Delete(recursive);
      public FileInfo[] GetFiles() => _info.GetFiles().Select(f => new FileInfo(f.FullName)).ToArray();
      public FileInfo[] GetFiles(string searchPattern) => _info.GetFiles(SandboxPaths.Pattern(searchPattern)).Select(f => new FileInfo(f.FullName)).ToArray();
      public DirectoryInfo[] GetDirectories() => _info.GetDirectories().Select(d => new DirectoryInfo(d.FullName)).ToArray();
      public DirectoryInfo CreateSubdirectory(string path) => new DirectoryInfo(System.IO.Path.Combine(_info.FullName, path)).Created();
      public override string ToString() => _info.ToString();
   }

   public class StreamWriter : System.IO.StreamWriter
   {
      private static string Open(string path) { var m = SandboxPaths.Map(path); System.IO.Directory.CreateDirectory(System.IO.Path.GetDirectoryName(m)); return m; }
      public StreamWriter(string path) : base(Open(path)) { }
      public StreamWriter(string path, bool append) : base(Open(path), append) { }
      public StreamWriter(string path, bool append, Encoding encoding) : base(Open(path), append, encoding) { }
      public StreamWriter(string path, bool append, Encoding encoding, int bufferSize) : base(Open(path), append, encoding, bufferSize) { }
      public StreamWriter(System.IO.Stream stream) : base(stream) { }
      public StreamWriter(System.IO.Stream stream, Encoding encoding) : base(stream, encoding) { }
      public StreamWriter(System.IO.Stream stream, Encoding encoding, int bufferSize) : base(stream, encoding, bufferSize) { }
      public StreamWriter(System.IO.Stream stream, Encoding encoding, int bufferSize, bool leaveOpen) : base(stream, encoding, bufferSize, leaveOpen) { }
   }

   public class StreamReader : System.IO.StreamReader
   {
      public StreamReader(string path) : base(SandboxPaths.Map(path)) { }
      public StreamReader(string path, bool detectEncodingFromByteOrderMarks) : base(SandboxPaths.Map(path), detectEncodingFromByteOrderMarks) { }
      public StreamReader(string path, Encoding encoding) : base(SandboxPaths.Map(path), encoding) { }
      public StreamReader(string path, Encoding encoding, bool detectEncodingFromByteOrderMarks) : base(SandboxPaths.Map(path), encoding, detectEncodingFromByteOrderMarks) { }
      public StreamReader(System.IO.Stream stream) : base(stream) { }
      public StreamReader(System.IO.Stream stream, Encoding encoding) : base(stream, encoding) { }
      public StreamReader(System.IO.Stream stream, Encoding encoding, bool detectEncodingFromByteOrderMarks) : base(stream, encoding, detectEncodingFromByteOrderMarks) { }
      public StreamReader(System.IO.Stream stream, bool detectEncodingFromByteOrderMarks) : base(stream, detectEncodingFromByteOrderMarks) { }
      public StreamReader(System.IO.Stream stream, Encoding encoding = null, bool detectEncodingFromByteOrderMarks = true, int bufferSize = -1, bool leaveOpen = false)
         : base(stream, encoding, detectEncodingFromByteOrderMarks, bufferSize, leaveOpen) { }
   }

   public class FileStream : System.IO.FileStream
   {
      private static string Open(string path, System.IO.FileMode mode)
      {
         var m = SandboxPaths.Map(path);
         if (mode != System.IO.FileMode.Open && mode != System.IO.FileMode.Truncate)
            System.IO.Directory.CreateDirectory(System.IO.Path.GetDirectoryName(m));
         return m;
      }
      public FileStream(string path, System.IO.FileMode mode) : base(Open(path, mode), mode) { }
      public FileStream(string path, System.IO.FileMode mode, System.IO.FileAccess access) : base(Open(path, mode), mode, access) { }
      public FileStream(string path, System.IO.FileMode mode, System.IO.FileAccess access, System.IO.FileShare share)
         : base(Open(path, mode), mode, access, share) { }
      public FileStream(string path, System.IO.FileMode mode, System.IO.FileAccess access, System.IO.FileShare share, int bufferSize)
         : base(Open(path, mode), mode, access, share, bufferSize) { }
      public FileStream(string path, System.IO.FileMode mode, System.IO.FileAccess access, System.IO.FileShare share, int bufferSize, bool useAsync)
         : base(Open(path, mode), mode, access, share, bufferSize, useAsync) { }
      public FileStream(string path, System.IO.FileMode mode, System.IO.FileAccess access, System.IO.FileShare share, int bufferSize, System.IO.FileOptions options)
         : base(Open(path, mode), mode, access, share, bufferSize, options) { }
   }

   /// <summary>[NO-PROGRAMS] The process of the run as a strategy sees it: a number and a name of its own. There are no other
   /// processes, and a program to start is not found.</summary>
   public class Process : IDisposable
   {
      private readonly DateTime _start = DateTime.Now;
      public static Process GetCurrentProcess() => new Process();
      public static Process[] GetProcesses() => new[] { new Process() };
      public static Process[] GetProcessesByName(string name) => Array.Empty<Process>();
      public static Process Start(string fileName) => throw new System.ComponentModel.Win32Exception(2);
      public static Process Start(string fileName, string arguments) => throw new System.ComponentModel.Win32Exception(2);
      public int Id => 1;
      public string ProcessName => "strategy";
      public DateTime StartTime => _start;
      public bool HasExited => false;
      public long WorkingSet64 => 0;
      public long PrivateMemorySize64 => 0;
      public TimeSpan TotalProcessorTime => TimeSpan.Zero;
      public void Refresh() { }
      public void Dispose() { }
   }

   /// <summary>Watches a folder of the sandbox: nothing outside the run writes there, so it raises no events.</summary>
   public class FileSystemWatcher : IDisposable
   {
      public FileSystemWatcher() { }
      public FileSystemWatcher(string path) { Path = path; }
      public FileSystemWatcher(string path, string filter) { Path = path; Filter = filter; }
      public string Path { get; set; }
      public string Filter { get; set; } = "*.*";
      public System.IO.NotifyFilters NotifyFilter { get; set; } =
         System.IO.NotifyFilters.LastWrite | System.IO.NotifyFilters.FileName | System.IO.NotifyFilters.DirectoryName;
      public bool IncludeSubdirectories { get; set; }
      public bool EnableRaisingEvents { get; set; }
      public int InternalBufferSize { get; set; } = 8192;
#pragma warning disable CS0067 // never raised: no other writer in the sandbox
      public event System.IO.FileSystemEventHandler Changed;
      public event System.IO.FileSystemEventHandler Created;
      public event System.IO.FileSystemEventHandler Deleted;
      public event System.IO.RenamedEventHandler Renamed;
      public event System.IO.ErrorEventHandler Error;
#pragma warning restore CS0067
      public void Dispose() { EnableRaisingEvents = false; }
   }
}
