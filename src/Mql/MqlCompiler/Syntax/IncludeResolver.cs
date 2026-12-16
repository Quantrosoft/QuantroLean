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
using System.Collections.Generic;
using System.IO;

namespace QuantroLean.Mql.Syntax
{
    /// <summary>
    /// Resolves <c>#include</c> directives by parsing each included file and splicing its declarations in at the
    /// directive's position, the way the MQL preprocessor would include the text. A local <c>"header.mqh"</c> is found
    /// next to the including file; an angle-bracket <c>&lt;Path\header.mqh&gt;</c> under the terminal's
    /// <c>MQL5\Include</c> folder, located by walking up from the main file. An include guard (the same file reached
    /// twice) is honoured by a seen-set. Headers whose classes the runtime already supplies (the <c>Trade\</c>
    /// standard-library wrappers CTrade/CSymbolInfo/...) are skipped, so the generated code uses the runtime type
    /// rather than a second MQL definition. A header that is missing or that the parser cannot handle yet is skipped
    /// rather than failing the compile (its names then surface as the usual unresolved-type codegen errors).
    /// </summary>
    public static class IncludeResolver
    {
        public static MqlFile Resolve(MqlFile main, string mainPath)
        {
            string includeRoot = FindIncludeRoot(mainPath);
            string mainDir = SafeDir(mainPath);
            var seen = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
            if (TryFullPath(mainPath, out var mainFull)) seen.Add(mainFull);

            var merged = new List<Declaration>();
            Process(main, mainDir, includeRoot, seen, merged);

            var result = new MqlFile { FileName = main.FileName, IsMql5 = main.IsMql5 };
            result.Declarations.AddRange(merged);
            return result;
        }

        private static void Process(MqlFile file, string fileDir, string includeRoot,
            HashSet<string> seen, List<Declaration> merged)
        {
            foreach (var decl in file.Declarations)
            {
                if (decl is PreprocessorDecl pp && pp.Kind == "include")
                {
                    string path = ParseIncludePath(pp.Text, out bool isLocal);
                    if (path == null) { merged.Add(decl); continue; }       // malformed: keep the directive as-is
                    if (ShouldSkip(path)) continue;                          // runtime supplies these classes

                    string resolved = ResolvePath(path, isLocal, fileDir, includeRoot);
                    if (resolved == null || !File.Exists(resolved)) continue;   // not found: skip, do not fail
                    if (!TryFullPath(resolved, out string full) || !seen.Add(full)) continue;  // already included

                    string incText;
                    MqlFile inc;
                    try
                    {
                        incText = File.ReadAllText(resolved);
                        inc = Parser.Parse(incText, resolved);
                    }
                    catch (MqlSyntaxException) { continue; }   // a header the parser cannot handle yet: skip it
                    catch (IOException) { continue; }

                    Process(inc, SafeDir(resolved), includeRoot, seen, merged);
                }
                else merged.Add(decl);
            }
        }

        // The standard-library headers whose classes the MQL runtime already provides. Including them as parsed MQL
        // would redefine CTrade/CSymbolInfo/... and clash, so they are skipped and the runtime type is used instead.
        private static bool ShouldSkip(string includePath)
        {
            string p = includePath.Replace('\\', '/').TrimStart('/').ToLowerInvariant();
            return p.StartsWith("trade/", StringComparison.Ordinal) || p == "trade.mqh";
        }

        // Extract the path between "..." (local) or <...> (include root) from an #include directive's text, e.g.
        // `include "Bollinger.cs.mqh"` or `include <NinjaShim\NinjaShimIndicator.mqh>`.
        private static string ParseIncludePath(string directiveText, out bool isLocal)
        {
            isLocal = true;
            int q1 = directiveText.IndexOf('"');
            if (q1 >= 0)
            {
                int q2 = directiveText.IndexOf('"', q1 + 1);
                if (q2 > q1) { isLocal = true; return directiveText.Substring(q1 + 1, q2 - q1 - 1).Trim(); }
            }
            int a1 = directiveText.IndexOf('<');
            if (a1 >= 0)
            {
                int a2 = directiveText.IndexOf('>', a1 + 1);
                if (a2 > a1) { isLocal = false; return directiveText.Substring(a1 + 1, a2 - a1 - 1).Trim(); }
            }
            return null;
        }

        private static string ResolvePath(string includePath, bool isLocal, string fileDir, string includeRoot)
        {
            string rel = includePath.Replace('\\', Path.DirectorySeparatorChar).Replace('/', Path.DirectorySeparatorChar);
            if (isLocal && fileDir != null)
            {
                string local = Path.Combine(fileDir, rel);
                if (File.Exists(local)) return local;
                // MQL also resolves a quoted include against the include root as a fallback.
            }
            if (includeRoot != null)
            {
                string underRoot = Path.Combine(includeRoot, rel);
                if (File.Exists(underRoot)) return underRoot;
            }
            if (!isLocal) return null;
            return fileDir != null ? Path.Combine(fileDir, rel) : null;   // let the caller's File.Exists reject it
        }

        // Find the include root (the folder an angle-bracket <...> include is resolved against). Two layouts:
        //   1. The standard terminal tree - the file lives inside an MQL5 folder, whose Include child is the root.
        //   2. A collected corpus - the file sits beside or above an MQL5\Include tree (e.g. <id>\ea.mq5 with the
        //      headers under <id>\mql5\Include) rather than inside it; the walk-up finds no MQL5 ancestor, so also
        //      look for an MQL5\Include (then a bare Include) under the file's own directory and a few ancestors.
        // Null when neither is found (e.g. the in-repo examples) - then angle-bracket includes simply are not found.
        // On Windows the file system is case-insensitive, so this matches mql5\include and TradeAlgorithms.mqh too.
        private static string FindIncludeRoot(string mainPath)
        {
            try
            {
                var dir = new DirectoryInfo(SafeDir(Path.GetFullPath(mainPath)));
                for (var d = dir; d != null; d = d.Parent)
                    if (string.Equals(d.Name, "MQL5", StringComparison.OrdinalIgnoreCase))
                    {
                        string inc = Path.Combine(d.FullName, "Include");
                        return Directory.Exists(inc) ? inc : null;
                    }
                int levels = 0;
                for (var d = dir; d != null && levels <= 4; d = d.Parent, levels++)
                {
                    string viaMql5 = Path.Combine(d.FullName, "MQL5", "Include");
                    if (Directory.Exists(viaMql5)) return viaMql5;
                    string bare = Path.Combine(d.FullName, "Include");
                    if (Directory.Exists(bare)) return bare;
                }
            }
            catch { }
            return null;
        }

        private static string SafeDir(string path)
        {
            try { return Path.GetDirectoryName(path); } catch { return null; }
        }

        private static bool TryFullPath(string path, out string full)
        {
            try { full = Path.GetFullPath(path); return true; } catch { full = null; return false; }
        }
    }
}
