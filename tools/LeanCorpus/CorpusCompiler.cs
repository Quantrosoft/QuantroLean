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
using System.Globalization;
using System.IO;
using System.Linq;
using System.Reflection.Metadata;
using System.Reflection.PortableExecutable;
using System.Text.Json;
using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.CSharp;
using Microsoft.CodeAnalysis.CSharp.Syntax;

namespace QuantroLean.Tools.LeanCorpus
{
    /// <summary>
    /// <c>LeanCorpus compile --file &lt;algorithm.cs&gt; --out &lt;algorithm.dll&gt; --report &lt;compile.json&gt; [--deps &lt;folder&gt;]</c>: compiles
    /// one C# file of the corpus with Roslyn against the Lean assemblies of this tool and writes a report: the errors
    /// (id, line, message), the algorithm classes (concrete, derived from QCAlgorithm, with a parameterless
    /// constructor; <c>leaf</c> = no other of them derives from it) and what the file may not use. A corpus file is
    /// untrusted and runs in this process with full rights: its file access is rewritten to the sandbox types of
    /// SandboxIO.cs (every path below the run's sandbox folder, [SANDBOX-IO]), its network classes to those of
    /// SandboxNet.cs (a computer without a network: every request fails, [OFFLINE-NET]), and a file that reaches the
    /// network another way, other processes, native code, the registry or assembly loading is refused before it runs
    /// (<c>refused</c> lists each use with its line). Exit code 0 = compiled and nothing refused.
    /// <c>--deps &lt;folder&gt;</c> [CS-DEPS]: the .cs files of the corpus file's own repository that declare types it uses
    /// (helper classes, enums, signal types) are compiled into the same assembly; one that clashes with another copy of a
    /// type or does not compile stays out (<c>deps_dropped</c>), the others pass the same sandbox and refusal rules
    /// (<c>deps</c>). Only the corpus file's own algorithm classes are listed.
    /// [TYPED-DATA] An algorithm may take its data in a method of its own per collection (<c>OnData(TradeBars data)</c>). Lean called
    /// these methods until April 2024 and calls only <c>OnData(Slice)</c> since: the class gets the calls Lean made (<c>adapted</c>).
    /// [OLD-LEAN] What else an algorithm of an older Lean needs to compile: OldLean.cs.
    /// </summary>
    public static class CorpusCompiler
    {
        /// <summary>Two copies of a type or member (a repository file beside the corpus file's own copy).</summary>
        private static readonly HashSet<string> s_duplicateIds = new HashSet<string>(StringComparer.Ordinal)
        {
            "CS0101", "CS0102", "CS0111", "CS0121", "CS0229", "CS0436",
        };
        private static readonly string[] s_deniedNamespaces =
        {
            "System.Net", "System.Diagnostics.Process", "System.Runtime.InteropServices", "System.Reflection.Emit",
            "System.Runtime.Loader", "Microsoft.Win32", "System.Management", "System.ServiceProcess",
            "System.Security.AccessControl", "System.IO.Pipes", "System.IO.MemoryMappedFiles", "System.Diagnostics.Eventing",
            // the corpus tools themselves are referenced (their sandbox types): their own code is not for a strategy
            "QuantroLean.Tools",
        };
        /// <summary>[SANDBOX-IO] System.IO types a strategy's uses of are rewritten to QuantroLean.Sandbox.IO
        /// (tools/LeanCorpus/SandboxIO.cs: every path below the run's sandbox folder).</summary>
        private static readonly Dictionary<string, string> s_sandboxTypes = new Dictionary<string, string>(StringComparer.Ordinal)
        {
            ["System.IO.File"] = "IO.File", ["System.IO.Directory"] = "IO.Directory", ["System.IO.FileInfo"] = "IO.FileInfo",
            ["System.IO.DirectoryInfo"] = "IO.DirectoryInfo", ["System.IO.StreamWriter"] = "IO.StreamWriter",
            ["System.IO.StreamReader"] = "IO.StreamReader", ["System.IO.FileStream"] = "IO.FileStream",
            ["System.IO.FileSystemWatcher"] = "IO.FileSystemWatcher",
            // [NO-PROGRAMS] a strategy may ask for its own process (its id in a file name); it finds no other and starts none
            ["System.Diagnostics.Process"] = "IO.Process",
            // [OFFLINE-NET] tools/LeanCorpus/SandboxNet.cs: the network classes of a computer without a network
            ["System.Net.Http.HttpClient"] = "Net.HttpClient", ["System.Net.WebClient"] = "Net.WebClient",
            ["System.Net.WebRequest"] = "Net.WebRequest", ["System.Net.HttpWebRequest"] = "Net.HttpWebRequest",
            ["System.Net.Dns"] = "Net.Dns", ["System.Net.HttpListener"] = "Net.HttpListener",
            ["System.Net.Sockets.Socket"] = "Net.Socket", ["System.Net.Sockets.TcpClient"] = "Net.TcpClient",
            ["System.Net.Sockets.TcpListener"] = "Net.TcpListener", ["System.Net.Sockets.UdpClient"] = "Net.UdpClient",
            ["System.Net.WebSockets.ClientWebSocket"] = "Net.ClientWebSocket", ["System.Net.Mail.SmtpClient"] = "Net.SmtpClient",
        };
        private const string SandboxNamespace = "QuantroLean.Sandbox";
        /// <summary>[TYPED-DATA] The collections Lean had a method for, in the order it called them, and the slice's property.</summary>
        private static readonly (string Type, string Property)[] s_typedData =
        {
            ("QuantConnect.Data.Market.SymbolChangedEvents", "SymbolChangedEvents"), ("QuantConnect.Data.Market.Dividends", "Dividends"),
            ("QuantConnect.Data.Market.Splits", "Splits"), ("QuantConnect.Data.Market.Delistings", "Delistings"),
            ("QuantConnect.Data.Market.TradeBars", "Bars"), ("QuantConnect.Data.Market.QuoteBars", "QuoteBars"),
            ("QuantConnect.Data.Market.OptionChains", "OptionChains"), ("QuantConnect.Data.Market.Ticks", "Ticks"),
        };
        /// <summary>[OFFLINE-NET] What of System.Net a strategy may name: addresses, messages, headers, states and errors, which
        /// reach nothing by themselves. Every other type of it that the sandbox does not stand in for is refused.</summary>
        private static readonly HashSet<string> s_netData = new HashSet<string>(StringComparer.Ordinal)
        {
            "System.Net.IPAddress", "System.Net.IPEndPoint", "System.Net.EndPoint", "System.Net.DnsEndPoint", "System.Net.IPHostEntry",
            "System.Net.HttpStatusCode", "System.Net.HttpVersion", "System.Net.WebHeaderCollection", "System.Net.HttpRequestHeader",
            "System.Net.HttpResponseHeader", "System.Net.WebException", "System.Net.WebExceptionStatus", "System.Net.WebResponse",
            "System.Net.HttpWebResponse", "System.Net.SecurityProtocolType", "System.Net.ServicePointManager", "System.Net.ServicePoint",
            "System.Net.NetworkCredential", "System.Net.CredentialCache", "System.Net.ICredentials", "System.Net.ICredentialsByHost",
            "System.Net.IWebProxy", "System.Net.WebProxy", "System.Net.WebUtility", "System.Net.DecompressionMethods",
            "System.Net.CookieContainer", "System.Net.Cookie", "System.Net.CookieCollection", "System.Net.AuthenticationSchemes",
            "System.Net.WebRequestMethods", "System.Net.HttpListenerContext", "System.Net.HttpListenerRequest",
            "System.Net.HttpListenerResponse", "System.Net.HttpListenerException", "System.Net.HttpListenerPrefixCollection",
            "System.Net.DownloadStringCompletedEventArgs", "System.Net.DownloadStringCompletedEventHandler",
            "System.Net.DownloadDataCompletedEventArgs", "System.Net.DownloadDataCompletedEventHandler",
            "System.Net.UploadStringCompletedEventArgs", "System.Net.UploadStringCompletedEventHandler",
            "System.Net.UploadValuesCompletedEventArgs", "System.Net.UploadValuesCompletedEventHandler",
            "System.Net.DownloadProgressChangedEventArgs", "System.Net.DownloadProgressChangedEventHandler",
            "System.Net.Security.SslPolicyErrors", "System.Net.Security.RemoteCertificateValidationCallback",
            "System.Net.Sockets.SocketException", "System.Net.Sockets.SocketError", "System.Net.Sockets.SocketType",
            "System.Net.Sockets.ProtocolType", "System.Net.Sockets.AddressFamily", "System.Net.Sockets.SocketFlags",
            "System.Net.Sockets.SocketShutdown", "System.Net.Sockets.SocketOptionLevel", "System.Net.Sockets.SocketOptionName",
            "System.Net.Sockets.SelectMode", "System.Net.Sockets.LingerOption", "System.Net.Sockets.NetworkStream",
            "System.Net.Sockets.UdpReceiveResult", "System.Net.WebSockets.WebSocket", "System.Net.WebSockets.WebSocketState",
            "System.Net.WebSockets.WebSocketMessageType", "System.Net.WebSockets.WebSocketReceiveResult",
            "System.Net.WebSockets.WebSocketCloseStatus", "System.Net.WebSockets.WebSocketException",
            "System.Net.WebSockets.WebSocketError", "System.Net.Mail.MailMessage", "System.Net.Mail.MailAddress",
            "System.Net.Mail.MailAddressCollection", "System.Net.Mail.MailPriority", "System.Net.Mail.SmtpException",
            "System.Net.Mail.SmtpStatusCode", "System.Net.Mail.SmtpDeliveryMethod", "System.Net.Mail.SmtpDeliveryFormat",
            "System.Net.Mail.SmtpFailedRecipientException", "System.Net.Mail.SendCompletedEventHandler",
            "System.Net.Mail.AttachmentCollection",
        };
        // System.Net.Http is data (messages, headers, contents) but for the client itself
        private static readonly HashSet<string> s_netClients = new HashSet<string>(StringComparer.Ordinal)
        {
            "System.Net.Http.HttpClient", "System.Net.Http.HttpMessageInvoker", "System.Net.Http.WinHttpHandler",
        };
        /// <summary>Types that open an address written as a string: a file that names one of them keeps being refused for its
        /// URLs.</summary>
        /// <summary>[XML-TEXT] Of these the members that open an address; the rest (LoadXml, Parse, the nodes) reads a text the
        /// program already has, and .NET resolves nothing the text names.</summary>
        private static readonly HashSet<string> s_xmlTexts = new HashSet<string>(StringComparer.Ordinal)
        {
            "System.Xml.XmlDocument", "System.Xml.Linq.XDocument", "System.Xml.Linq.XElement",
        };
        private static readonly HashSet<string> s_xmlOpens = new HashSet<string>(StringComparer.Ordinal)
        {
            "Load", "LoadAsync", "XmlResolver", "CreateDocumentType", "ReadNode", "Schemas",
        };

        private static readonly HashSet<string> s_urlReaders = new HashSet<string>(StringComparer.Ordinal)
        {
            "System.Xml.XmlDocument", "System.Xml.XmlReader", "System.Xml.XmlTextReader", "System.Xml.XmlUrlResolver",
            "System.Xml.XPath.XPathDocument", "System.Xml.Linq.XDocument", "System.Xml.Linq.XElement", "System.Xml.Schema.XmlSchema",
            "System.Xml.Schema.XmlSchemaSet", "System.Xml.Xsl.XslCompiledTransform", "System.Data.DataSet", "System.Data.DataTable",
            "System.Media.SoundPlayer", "System.Windows.Media.MediaPlayer", "System.Windows.Media.Imaging.BitmapImage",
            "System.Windows.Media.Imaging.BitmapFrame", "System.Windows.Media.Imaging.BitmapDecoder", "System.Windows.Controls.WebBrowser",
            "System.Windows.Controls.Frame", "System.Windows.Controls.MediaElement", "System.Windows.Markup.XamlReader",
            "System.Windows.Forms.WebBrowser", "System.Windows.Forms.PictureBox", "QuantConnect.Data.SubscriptionDataSource",
        };
        private static readonly HashSet<string> s_deniedTypes = new HashSet<string>(StringComparer.Ordinal)
        {
            "System.IO.File", "System.IO.FileInfo", "System.IO.Directory", "System.IO.DirectoryInfo",
            "System.IO.FileStream", "System.IO.StreamWriter", "System.IO.DriveInfo", "System.IO.FileSystemWatcher",
            "System.IO.FileSystemInfo", "System.AppDomain", "System.Diagnostics.Process", "System.Diagnostics.ProcessStartInfo",
            "QuantConnect.Data.SubscriptionTransportMedium",
        };
        private static readonly HashSet<string> s_deniedMembers = new HashSet<string>(StringComparer.Ordinal)
        {
            "System.Environment.Exit", "System.Environment.FailFast", "System.Environment.SetEnvironmentVariable",
            "System.Reflection.Assembly.Load", "System.Reflection.Assembly.LoadFrom", "System.Reflection.Assembly.LoadFile",
            "System.Reflection.Assembly.UnsafeLoadFrom", "System.Activator.CreateInstanceFrom",
            "QuantConnect.Algorithm.QCAlgorithm.Download", "System.IO.StreamReader..ctor",
            "QuantConnect.Extensions.DownloadData", "QuantConnect.Extensions.DownloadString", "QuantConnect.Extensions.TryDownloadData",
            "QuantConnect.Extensions.DownloadByteArray",
            // the real senders behind a message handler, reachable only from a class derived from one
            "System.Net.Http.HttpClientHandler.SendAsync", "System.Net.Http.HttpClientHandler.Send",
            "System.Net.Http.SocketsHttpHandler.SendAsync", "System.Net.Http.SocketsHttpHandler.Send",
            "System.Net.Http.DelegatingHandler.SendAsync", "System.Net.Http.DelegatingHandler.Send",
            "System.Net.Sockets.NetworkStream..ctor",
        };

        public static int Run(string[] args)
        {
            var file = Program.Arg(args, "--file");
            var output = Program.Arg(args, "--out");
            var reportPath = Program.Arg(args, "--report");
            if (file == null || output == null || reportPath == null)
            {
                Console.Error.WriteLine("usage: LeanCorpus compile --file <algorithm.cs> --out <algorithm.dll> --report <compile.json> [--deps <folder>]");
                return 2;
            }
            var text = File.ReadAllText(file);
            var options = new CSharpParseOptions(LanguageVersion.Latest);
            var tree = CSharpSyntaxTree.ParseText(text, options, path: file);
            var references = References();
            // [CS-DEPS] the .cs files of the corpus file's own repository it uses types of (helper classes, enums,
            // signals); a repository file that clashes with the corpus file or does not compile stays out
            // (deps_dropped), and they pass the same sandbox and refusal rules as the corpus file
            var depsRoot = Program.Arg(args, "--deps");
            var deps = depsRoot != null && Directory.Exists(depsRoot)
                ? Directory.EnumerateFiles(depsRoot, "*.cs", SearchOption.AllDirectories)
                    .OrderBy(p => p, StringComparer.Ordinal)
                    .ToDictionary(p => p, p => CSharpSyntaxTree.ParseText(File.ReadAllText(p), options, path: p),
                        StringComparer.OrdinalIgnoreCase)
                : new Dictionary<string, SyntaxTree>(StringComparer.OrdinalIgnoreCase);
            string DepName(string p) => Path.GetRelativePath(depsRoot ?? "", p).Replace('\\', '/');
            var fit = Fit(tree, deps, false);
            // [OLD-LEAN] a file that does not compile gets what an older Lean or a project's usual using directives gave its author;
            // one that compiles is never touched
            if (Errors(fit.Compilation) > 0)
            {
                var second = Fit(tree, deps, true);
                if (Errors(second.Compilation) < Errors(fit.Compilation))
                    fit = second;
            }
            tree = fit.Tree;
            deps = fit.Deps;
            var compilation = fit.Compilation;
            var depsDropped = fit.Dropped;
            var adapted = fit.Said;

            static int Errors(CSharpCompilation c) => c.GetDiagnostics().Count(d => d.Severity == DiagnosticSeverity.Error);

            (SyntaxTree Tree, Dictionary<string, SyntaxTree> Deps, List<string> Dropped, List<string> Said, CSharpCompilation Compilation) Fit(
                SyntaxTree main, Dictionary<string, SyntaxTree> given, bool old)
            {
                var rest = new Dictionary<string, SyntaxTree>(given, StringComparer.OrdinalIgnoreCase);
                var dropped = new List<string>();
                var said = new List<string>();
                var older = new SortedSet<string>(StringComparer.Ordinal);
                CSharpCompilation Compile(SyntaxTree t) => CSharpCompilation.Create(
                    Path.GetFileNameWithoutExtension(output),
                    rest.Values.Append(t),
                    references,
                    new CSharpCompilationOptions(OutputKind.DynamicallyLinkedLibrary,
                        optimizationLevel: OptimizationLevel.Release, allowUnsafe: false, concurrentBuild: false,
                        nullableContextOptions: NullableContextOptions.Disable));
                if (old)
                {
                    var lean = CSharpCompilation.Create("lean", references: references);
                    var fork = rest.Keys.Any(p => DepName(p).StartsWith("Algorithm.CSharp/", StringComparison.Ordinal) || DepName(p).StartsWith("Common/", StringComparison.Ordinal));
                    foreach (var path in rest.Keys.ToList())
                    {
                        if (fork && OldLean.Engine(DepName(path)))
                        {
                            rest.Remove(path);
                            dropped.Add(DepName(path) + " (part of a Lean fork no algorithm refers to)");
                        }
                        else
                        {
                            rest[path] = OldLean.WithLeansLog(OldLean.WithoutLeansOwn(rest[path], lean, DepName(path), older), lean, older);
                        }
                    }
                    main = OldLean.WithLeansLog(main, lean, older);
                }
                var compilation = Compile(main);
                // two copies of a type: the repository file goes, one per round (the last in order), never the corpus file
                for (var round = 0; round < 6 && rest.Count > 0; round++)
                {
                    var clash = compilation.GetDiagnostics()
                        .Where(d => d.Severity == DiagnosticSeverity.Error && s_duplicateIds.Contains(d.Id))
                        .SelectMany(d => new[] { d.Location }.Concat(d.AdditionalLocations))
                        .Select(l => l.SourceTree?.FilePath)
                        .Where(p => p != null && rest.ContainsKey(p))
                        .Distinct(StringComparer.OrdinalIgnoreCase)
                        .ToList();
                    if (clash.Count == 0)
                        break;
                    var last = clash.OrderBy(p => p, StringComparer.Ordinal).Last();
                    rest.Remove(last);
                    dropped.Add(DepName(last) + " (duplicate type)");
                    compilation = Compile(main);
                }
                // a repository file that does not compile goes (the corpus file then shows what it misses)
                for (var round = 0; round < (old ? 25 : 10); round++)
                {
                    for (var step = 0; old && step < 8; step++)
                    {
                        var changed = OldLean.Adapt(main, compilation, older);
                        var moved = rest.Keys.Select(p => (Path: p, Tree: OldLean.Adapt(rest[p], compilation, older))).Where(x => x.Tree != rest[x.Path]).ToList();
                        if (changed == main && moved.Count == 0)
                            break;
                        main = changed;
                        foreach (var (path, now) in moved)
                            rest[path] = now;
                        compilation = Compile(main);
                    }
                    var bad = compilation.GetDiagnostics()
                        .Where(d => d.Severity == DiagnosticSeverity.Error && d.Location.SourceTree?.FilePath != null &&
                                    rest.ContainsKey(d.Location.SourceTree.FilePath))
                        .GroupBy(d => d.Location.SourceTree.FilePath, StringComparer.OrdinalIgnoreCase)
                        .ToList();
                    if (bad.Count == 0)
                        break;
                    // in the second attempt first the members that fail, then the files
                    var stubs = old ? bad.Select(g => (Path: g.Key, Tree: OldLean.WithoutBrokenMembers(rest[g.Key], g.ToList(), DepName(g.Key), older)))
                        .Where(x => x.Tree != null).ToList() : null;
                    if (stubs != null && stubs.Count > 0)
                    {
                        foreach (var (path, now) in stubs)
                            rest[path] = now;
                    }
                    else
                    {
                        foreach (var group in bad)
                        {
                            rest.Remove(group.Key);
                            var first = group.First();
                            dropped.Add($"{DepName(group.Key)} ({first.Id} {first.GetMessage(CultureInfo.InvariantCulture)})");
                        }
                    }
                    compilation = Compile(main);
                }
                said.AddRange(older.Select(x => "[OLD-LEAN] " + x));
                // Lean's regression tests implement IRegressionAlgorithmDefinition, whose members change between Lean
                // versions; it only describes the test's expected statistics. When the file's copy no longer matches
                // QuantroLean's Lean, the interface is taken off the class list - the algorithm itself is unchanged.
                if (compilation.GetDiagnostics().Any(d => d.Severity == DiagnosticSeverity.Error &&
                                                          d.GetMessage().Contains("IRegressionAlgorithmDefinition", StringComparison.Ordinal)))
                {
                    main = main.WithRootAndOptions(new RegressionInterfaceRemover().Visit(main.GetRoot()), main.Options);
                    compilation = Compile(main);
                    said.Add("IRegressionAlgorithmDefinition taken off the class list (its members differ in this Lean version)");
                }
                return (main, rest, dropped, said, compilation);
            }
            // [SANDBOX-IO] file access goes to the run's sandbox folder (the corpus file's and its repository files')
            foreach (var path in deps.Keys.ToList())
            {
                var rewritten = SandboxIO(deps[path], compilation.GetSemanticModel(deps[path]));
                if (rewritten == deps[path])
                    continue;
                compilation = compilation.ReplaceSyntaxTree(deps[path], rewritten);
                deps[path] = rewritten;
                adapted.Add($"file and network access of {DepName(path)} redirected to the sandbox");
            }
            var sandboxed = SandboxIO(tree, compilation.GetSemanticModel(tree));
            if (sandboxed != tree)
            {
                compilation = compilation.ReplaceSyntaxTree(tree, sandboxed);
                tree = sandboxed;
                adapted.Add("file and network access redirected to the sandbox");
            }
            // [TYPED-DATA] in the corpus file and in a base class among its repository files
            foreach (var path in deps.Keys.ToList())
            {
                var typed = TypedData(deps[path], compilation.GetSemanticModel(deps[path]), adapted);
                compilation = compilation.ReplaceSyntaxTree(deps[path], typed);
                deps[path] = typed;
            }
            var called = TypedData(tree, compilation.GetSemanticModel(tree), adapted);
            compilation = compilation.ReplaceSyntaxTree(tree, called);
            tree = called;
            var model = compilation.GetSemanticModel(tree);
            var refused = Refused(tree, model);
            // the repository files run in the same algorithm: the same refusal rules
            foreach (var path in deps.Keys)
                refused.AddRange(Refused(deps[path], compilation.GetSemanticModel(deps[path])).Select(r => $"{DepName(path)}: {r}"));
            var errors = compilation.GetDiagnostics()
                .Where(d => d.Severity == DiagnosticSeverity.Error)
                .Select(d => new Dictionary<string, object>
                {
                    ["id"] = d.Id,
                    ["line"] = d.Location.GetLineSpan().StartLinePosition.Line + 1,
                    ["message"] = d.GetMessage(CultureInfo.InvariantCulture),
                })
                .ToList();
            var algorithms = Algorithms(compilation, tree);
            var emitted = false;
            if (errors.Count == 0 && refused.Count == 0)
            {
                using (var stream = File.Create(output))
                {
                    var result = compilation.Emit(stream);
                    emitted = result.Success;
                    if (!result.Success)
                        errors.AddRange(result.Diagnostics.Where(d => d.Severity == DiagnosticSeverity.Error).Select(d =>
                            new Dictionary<string, object> { ["id"] = d.Id, ["line"] = 0, ["message"] = d.GetMessage(CultureInfo.InvariantCulture) }));
                }
                if (!emitted)
                    File.Delete(output);
            }
            var report = new Dictionary<string, object>
            {
                ["file"] = file,
                ["compiled"] = emitted,
                ["errors"] = errors.Take(40).ToList(),
                ["error_count"] = errors.Count,
                ["refused"] = refused,
                ["adapted"] = adapted,
                ["algorithms"] = algorithms,
                ["deps"] = deps.Keys.Select(DepName).ToList(),
                ["deps_dropped"] = depsDropped,
            };
            File.WriteAllText(reportPath, JsonSerializer.Serialize(report));
            return emitted ? 0 : 1;
        }

        /// <summary>[TYPED-DATA] The tree with every algorithm class that has public OnData methods for collections calling them from
        /// OnData(Slice), before what that method does itself - the same tree when it has none. The bars of currency pairs are quote
        /// bars, which Lean also handed to OnData(TradeBars) as trade bars while it had that method for them (until November 2020).
        /// </summary>
        internal static SyntaxTree TypedData(SyntaxTree tree, SemanticModel model, List<string> adapted)
        {
            var algorithm = model.Compilation.GetTypeByMetadataName("QuantConnect.Algorithm.QCAlgorithm");
            var slice = model.Compilation.GetTypeByMetadataName("QuantConnect.Data.Slice");
            if (algorithm == null || slice == null)
                return tree;
            bool IsSlice(IMethodSymbol m) => m.Name == "OnData" && m.Parameters.Length == 1 && m.TypeParameters.Length == 0
                                             && SymbolEqualityComparer.Default.Equals(m.Parameters[0].Type, slice);
            var changed = new Dictionary<SyntaxNode, Func<SyntaxNode, SyntaxNode>>();
            foreach (var node in tree.GetRoot().DescendantNodes().OfType<ClassDeclarationSyntax>())
            {
                if (!(model.GetDeclaredSymbol(node) is INamedTypeSymbol type))
                    continue;
                var bases = new List<INamedTypeSymbol>();
                for (var t = type.BaseType; t != null && !SymbolEqualityComparer.Default.Equals(t, algorithm); t = t.BaseType)
                    bases.Add(t);
                if ((bases.Count == 0 ? type.BaseType : bases[bases.Count - 1].BaseType) == null)
                    continue;       // no algorithm
                // an override is called through the base class's method
                var own = type.GetMembers("OnData").OfType<IMethodSymbol>()
                    .Where(m => m.DeclaredAccessibility == Microsoft.CodeAnalysis.Accessibility.Public && !m.IsStatic && !m.IsOverride && m.Parameters.Length == 1).ToList();
                var typed = s_typedData.Where(d => own.Any(m => m.Parameters[0].Type.ToDisplayString() == d.Type)).ToList();
                if (typed.Count == 0)
                    continue;
                var method = type.GetMembers("OnData").OfType<IMethodSymbol>().FirstOrDefault(IsSlice)?.DeclaringSyntaxReferences
                    .Select(r => r.GetSyntax()).OfType<MethodDeclarationSyntax>().FirstOrDefault();
                // the parts of a partial class: the one that has the OnData(Slice), else the first
                if (method != null ? method.Parent != node : type.DeclaringSyntaxReferences[0].GetSyntax() != node)
                    continue;
                var name = method?.ParameterList.Parameters[0].Identifier.ValueText ?? "slice";
                var calls = string.Concat(typed.Select(d => (d.Property != "Bars" ? "" :
                        $"foreach (var __q in {name}.QuoteBars) if (__q.Key.SecurityType == global::QuantConnect.SecurityType.Forex && !{name}.Bars.ContainsKey(__q.Key)) {name}.Bars[__q.Key] = __q.Value.Collapse(); ")
                    + $"if ({name}.{d.Property}.Count > 0) OnData({name}.{d.Property}); "));
                adapted.Add($"{type.Name}: OnData({string.Join(", ", typed.Select(d => d.Type.Substring(d.Type.LastIndexOf('.') + 1)))}) called from OnData(Slice)");
                if (method == null)
                {
                    // QCAlgorithm's own OnData(Slice) looks for this very method and would call it again: only a base class's is called
                    var above = bases.Any(b => b.GetMembers("OnData").OfType<IMethodSymbol>().Any(IsSlice)) ? "base.OnData(slice); " : "";
                    var added = SyntaxFactory.ParseMemberDeclaration(
                        $" public override void OnData(global::QuantConnect.Data.Slice slice) {{ {calls}{above}}} ");
                    changed[node] = n => ((ClassDeclarationSyntax)n).AddMembers(added);
                    continue;
                }
                var first = SyntaxFactory.ParseStatement($"{{ {calls}}} ");
                var body = method.Body ?? SyntaxFactory.Block(SyntaxFactory.ExpressionStatement(method.ExpressionBody.Expression));
                changed[method] = n => ((MethodDeclarationSyntax)n).WithBody(body.WithStatements(body.Statements.Insert(0, first)))
                    .WithExpressionBody(null).WithSemicolonToken(default);
            }
            return changed.Count == 0 ? tree
                : tree.WithRootAndOptions(tree.GetRoot().ReplaceNodes(changed.Keys, (original, inner) => changed[original](inner)), tree.Options);
        }

        /// <summary>Removes IRegressionAlgorithmDefinition from every class's base list.</summary>
        private sealed class RegressionInterfaceRemover : CSharpSyntaxRewriter
        {
            public override SyntaxNode VisitClassDeclaration(ClassDeclarationSyntax node)
            {
                node = (ClassDeclarationSyntax)base.VisitClassDeclaration(node);
                if (node.BaseList == null)
                    return node;
                var kept = node.BaseList.Types.Where(t => !t.Type.ToString().EndsWith("IRegressionAlgorithmDefinition", StringComparison.Ordinal)).ToList();
                if (kept.Count == node.BaseList.Types.Count)
                    return node;
                return kept.Count == 0
                    ? node.WithBaseList(null)
                    : node.WithBaseList(node.BaseList.WithTypes(SyntaxFactory.SeparatedList(kept)));
            }
        }

        /// <summary>The managed assemblies of this process (framework and Lean), as compile references.</summary>
        internal static List<MetadataReference> References()
        {
            var paths = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
            if (AppContext.GetData("TRUSTED_PLATFORM_ASSEMBLIES") is string tpa)
                foreach (var path in tpa.Split(Path.PathSeparator))
                    if (path.Length > 0)
                        paths.Add(path);
            foreach (var path in Directory.EnumerateFiles(AppContext.BaseDirectory, "*.dll"))
                paths.Add(path);
            var references = new List<MetadataReference>();
            foreach (var path in paths.Where(File.Exists))
                if (IsManaged(path))
                    references.Add(MetadataReference.CreateFromFile(path));
            return references;
        }

        private static bool IsManaged(string path)
        {
            try
            {
                using var stream = File.OpenRead(path);
                using var pe = new PEReader(stream);
                return pe.HasMetadata && pe.GetMetadataReader().IsAssembly;
            }
            catch (BadImageFormatException)
            {
                return false;
            }
        }

        /// <summary>[SANDBOX-IO] [OFFLINE-NET] The tree with every use of a file type of System.IO or a network type of
        /// System.Net (s_sandboxTypes) written as the type of the same name of QuantroLean.Sandbox.IO / .Net - the same tree
        /// when it has none. The refusal scan runs on the result: what the sandbox types do not cover stays a compile error
        /// or a refusal.</summary>
        internal static SyntaxTree SandboxIO(SyntaxTree tree, SemanticModel model)
        {
            var root = tree.GetRoot();
            var targets = new Dictionary<SyntaxNode, string>();
            foreach (var name in root.DescendantNodes().OfType<IdentifierNameSyntax>())
            {
                if (!(model.GetSymbolInfo(name).Symbol is INamedTypeSymbol type))
                    continue;
                var full = type.OriginalDefinition.ToDisplayString(SymbolDisplayFormat.FullyQualifiedFormat).Replace("global::", "");
                if (!s_sandboxTypes.TryGetValue(full, out var sandbox))
                    continue;
                // the whole qualified mention (System.IO.File, IO.File) is replaced, not only its last part
                SyntaxNode node = name;
                if (name.Parent is QualifiedNameSyntax q && q.Right == name)
                    node = q;
                else if (name.Parent is MemberAccessExpressionSyntax m && m.Name == name)
                    node = m;
                else if (name.Parent is AliasQualifiedNameSyntax a && a.Name == name)
                    node = a;
                while (node.Parent is QualifiedNameSyntax q2 && q2.Right == node)
                    node = q2;
                targets[node] = sandbox;
            }
            if (targets.Count == 0)
                return tree;
            var rewritten = root.ReplaceNodes(targets.Keys, (original, _) =>
                SyntaxFactory.ParseName("global::" + SandboxNamespace + "." + targets[original]).WithTriviaFrom(original));
            return tree.WithRootAndOptions(rewritten, tree.Options);
        }

        private static bool IsSandbox(ITypeSymbol type)
        {
            for (var t = type; t != null; t = t.BaseType)
                if (t.ContainingNamespace?.ToDisplayString().StartsWith(SandboxNamespace + ".", StringComparison.Ordinal) == true)
                    return true;
            return false;
        }

        /// <summary>Every use of a denied namespace, type or member, every extern method, and every URL literal of a file
        /// that names a type which opens one (s_urlReaders; to any other file it is only a text). A member used on a sandbox
        /// object (QuantroLean.Sandbox.IO / .Net) is not a use of the type it inherits from. [UNUSED-USING] A using directive that brings nothing into the file (the compiler's
        /// CS8019) is no use: what the file does use of the namespace is found where it uses it.</summary>
        internal static List<string> Refused(SyntaxTree tree, SemanticModel model)
        {
            var found = new SortedSet<string>(StringComparer.Ordinal);
            var urls = new List<string>();
            var opensUrls = false;
            List<Microsoft.CodeAnalysis.Text.TextSpan> unusedUsings = null;
            bool InUnusedUsing(SyntaxNode node)
            {
                var directive = node.FirstAncestorOrSelf<UsingDirectiveSyntax>();
                if (directive == null)
                    return false;
                unusedUsings ??= model.GetDiagnostics().Where(d => d.Id == "CS8019").Select(d => d.Location.SourceSpan).ToList();
                return unusedUsings.Any(s => s.Contains(directive.Name.Span));
            }
            var root = tree.GetRoot();
            foreach (var node in root.DescendantNodes())
            {
                var line = node.GetLocation().GetLineSpan().StartLinePosition.Line + 1;
                switch (node)
                {
                    case LiteralExpressionSyntax literal when literal.IsKind(SyntaxKind.StringLiteralExpression):
                        var value = literal.Token.ValueText;
                        if (value.Contains("://", StringComparison.Ordinal))
                            urls.Add($"{line}: URL literal");
                        continue;
                    case MethodDeclarationSyntax method when method.Modifiers.Any(m => m.IsKind(SyntaxKind.ExternKeyword)):
                        found.Add($"{line}: extern method {method.Identifier.ValueText}");
                        continue;
                    case SimpleNameSyntax simple when simple.Parent is MemberAccessExpressionSyntax access && access.Name == simple
                                                      && IsSandbox(model.GetTypeInfo(access.Expression).Type):
                        continue;
                    case SimpleNameSyntax simple when simple.Parent is MemberBindingExpressionSyntax binding
                                                      && binding.FirstAncestorOrSelf<ConditionalAccessExpressionSyntax>() is { } conditional
                                                      && IsSandbox(model.GetTypeInfo(conditional.Expression).Type):
                        continue;
                    // a property set in the initializer of a sandbox object: new StreamWriter(path) { AutoFlush = true }
                    case SimpleNameSyntax simple when simple.Parent is AssignmentExpressionSyntax set && set.Left == simple
                                                      && set.Parent is InitializerExpressionSyntax { Parent: BaseObjectCreationExpressionSyntax made }
                                                      && IsSandbox(model.GetTypeInfo(made).Type):
                        continue;
                    case SimpleNameSyntax _:
                    case ObjectCreationExpressionSyntax _:
                    case ImplicitObjectCreationExpressionSyntax _:
                        break;
                    default:
                        continue;
                }
                var symbol = model.GetSymbolInfo(node).Symbol ?? model.GetSymbolInfo(node).CandidateSymbols.FirstOrDefault();
                if (symbol == null)
                    continue;
                if ((symbol as ITypeSymbol ?? symbol.ContainingType) is { } used)
                {
                    var name = used.OriginalDefinition.ToDisplayString(SymbolDisplayFormat.FullyQualifiedFormat).Replace("global::", "");
                    opensUrls |= s_urlReaders.Contains(name) && (!s_xmlTexts.Contains(name) || s_xmlOpens.Contains(symbol.Name));
                }
                var denied = Denied(symbol);
                if (denied != null && !InUnusedUsing(node))
                    found.Add($"{line}: {denied}");
            }
            if (opensUrls)
                found.UnionWith(urls);
            return found.Take(40).ToList();
        }

        private static string Outer(ITypeSymbol type)
        {
            ISymbol outer = type;
            while (outer.ContainingType != null)
                outer = outer.ContainingType;
            return outer.OriginalDefinition.ToDisplayString(SymbolDisplayFormat.FullyQualifiedFormat).Replace("global::", "");
        }

        private static string Denied(ISymbol symbol)
        {
            var type = symbol as ITypeSymbol ?? symbol.ContainingType;
            if (symbol is IMethodSymbol method && method.MethodKind == MethodKind.Constructor)
                type = method.ContainingType;
            if (type != null)
            {
                var typeName = type.OriginalDefinition.ToDisplayString(SymbolDisplayFormat.FullyQualifiedFormat).Replace("global::", "");
                var cut = typeName.IndexOf('<');
                if (cut > 0)
                    typeName = typeName.Substring(0, cut);
                if (s_deniedTypes.Contains(typeName))
                    return typeName;
                var memberName = symbol is ITypeSymbol ? null : $"{typeName}.{symbol.Name}";
                if (memberName != null && s_deniedMembers.Contains(memberName))
                    return memberName;
                var space = type.ContainingNamespace?.ToDisplayString() ?? "";
                // [OFFLINE-NET] what reaches nothing by itself
                if (s_netData.Contains(typeName) || (type.ContainingType != null && s_netData.Contains(Outer(type)))
                    || (space.StartsWith("System.Net.Http", StringComparison.Ordinal) && !s_netClients.Contains(typeName))
                    || space == "System.Net.Mime" || space == "System.Net.Cache")
                    return null;
                foreach (var denied in s_deniedNamespaces)
                    if (space == denied || space.StartsWith(denied + ".", StringComparison.Ordinal) || typeName.StartsWith(denied + ".", StringComparison.Ordinal))
                        return typeName;
            }
            else if (symbol is INamespaceSymbol ns)
            {
                var space = ns.ToDisplayString();
                if (space == "System.Net" || space.StartsWith("System.Net.", StringComparison.Ordinal))
                    return null;   // the types the file uses of it decide
                foreach (var denied in s_deniedNamespaces)
                    if (space == denied || space.StartsWith(denied + ".", StringComparison.Ordinal))
                        return space;
            }
            return null;
        }

        /// <summary>The algorithm classes of the corpus file (not of its repository files) Lean's loader would take, with
        /// whether another one derives from it.</summary>
        private static List<Dictionary<string, object>> Algorithms(CSharpCompilation compilation, SyntaxTree file)
        {
            var baseType = compilation.GetTypeByMetadataName("QuantConnect.Algorithm.QCAlgorithm");
            var all = new List<INamedTypeSymbol>();
            void Walk(INamespaceOrTypeSymbol container)
            {
                foreach (var member in container.GetMembers())
                {
                    if (member is INamespaceSymbol ns)
                        Walk(ns);
                    else if (member is INamedTypeSymbol type && type.Locations.Any(l => l.IsInSource))
                    {
                        all.Add(type);
                        Walk(type);
                    }
                }
            }
            Walk(compilation.Assembly.GlobalNamespace);
            bool Derives(INamedTypeSymbol type, INamedTypeSymbol of)
            {
                for (var t = type.BaseType; t != null; t = t.BaseType)
                    if (SymbolEqualityComparer.Default.Equals(t, of))
                        return true;
                return false;
            }
            var algorithms = all.Where(t => t.TypeKind == TypeKind.Class && baseType != null && Derives(t, baseType)).ToList();
            return algorithms
                .Where(t => t.Locations.Any(l => l.SourceTree == file) && !t.IsAbstract && !t.IsGenericType &&
                            (t.InstanceConstructors.Length == 0 || t.InstanceConstructors.Any(c => c.Parameters.Length == 0 && c.DeclaredAccessibility == Microsoft.CodeAnalysis.Accessibility.Public)))
                .Select(t => new Dictionary<string, object>
                {
                    ["name"] = t.Name,
                    ["full_name"] = t.ToDisplayString(),
                    ["leaf"] = !algorithms.Any(o => !SymbolEqualityComparer.Default.Equals(o, t) && Derives(o, t)),
                })
                .ToList();
        }
    }
}
