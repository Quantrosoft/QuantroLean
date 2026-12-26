# MIT License
#
# Copyright (c) 2026 Quantrosoft Pte. Ltd.
#
# Permission is hereby granted, free of charge, to any person obtaining a copy
# of this software and associated documentation files (the "Software"), to deal
# in the Software without restriction, including without limitation the rights
# to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
# copies of the Software, and to permit persons to whom the Software is
# furnished to do so, subject to the following conditions:
#
# The above copyright notice and this permission notice shall be included in all
# copies or substantial portions of the Software.
#
# THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
# IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
# FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
# AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
# LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
# OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
# SOFTWARE.
"""javarun.py: compiles a Java trading program against one of the layers in java/ and runs it in a process of its own.

- java/host (package qljava): the minutes of a market and its calendar, bars of any size, orders and fills, the result file
- java/<platform>: the platform's public interface under its own package names, and the run that drives a program with it

A JDK 17 to 23 must be installed: javac compiles the program, and the process that runs it has Java's security policy, which those
versions still have. The program's classes may read and write the run's own folder "disk", which is also their working and home folder;
no other file, no network, no process, no native library. A refused call is a SecurityException in the program, and the run goes on.

[RUN-CLOCK] a program runs on the time of the data: in the copy that is compiled the calls that ask the machine for the time
(System.currentTimeMillis(), Instant.now(), LocalDate.now(...), new Date() ...) ask qljava.Clock instead."""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import time
from pathlib import Path

import numpy as np

from quantrolean_shims.bars import COINS, BarSource, default_folder
from quantrolean_shims.jsrun import epoch_ms

JAVA = Path(__file__).resolve().parent / "java"
CURRENCIES = {"EUR", "USD", "GBP", "JPY", "CHF", "AUD", "NZD", "CAD", "SGD", "NOK", "SEK", "PLN", "TRY", "ZAR", "MXN", "HKD", "CNH"}
LIBRARIES = {"jforex": ("libraries",)}      # platforms whose programs lean on public libraries: java/libraries holds stand-ins for what they use of them
METALS = ("XAU", "XAG", "XPT", "XPD", "COPPER")
CLOCK = [(r"System\s*\.\s*currentTimeMillis\s*\(\s*\)", "millis()"), (r"System\s*\.\s*nanoTime\s*\(\s*\)", "nanos()"), (r"(?:java\.time\.)?Instant\.now\(\s*\)", "instant()"), (r"(?:java\.time\.)?ZonedDateTime\.now\(", "zoned("),
         (r"(?:java\.time\.)?LocalDateTime\.now\(", "dateTime("), (r"(?:java\.time\.)?LocalDate\.now\(", "day("), (r"(?:java\.time\.)?LocalTime\.now\(", "time("), (r"new\s+(?:java\.util\.)?Date\(\s*\)", "date()"),
         (r"(?:java\.util\.)?Calendar\.getInstance\(", "calendar(")]
SLIPS = [(r"(?:javax\.swing\.)?JOptionPane\.showMessageDialog\(", "show("), (r"(?:java\.security\.)?Security\.addProvider\(", "show("), (r"(\w+)\.getCause\(\)(?=\s*\.)", r"cause(\1)"),
         (r"(\w+)\.canExecute\(\)", r"startable(\1)"),
         (r"new\s+(?:java\.io\.)?(File|FileWriter|FileReader|FileOutputStream|FileInputStream|PrintWriter)\s*\(", lambda m: f"new{m[1]}("), (r"(?:java\.nio\.file\.)?Paths\.get\(", "path(")]      # a box nobody closes, a provider for mails; the cause of an error that has none; [OWN-DISK] files
TYPE = r"\bpublic\s+(?:final\s+|abstract\s+|strictfp\s+)*(?:class|interface|enum|record)\s+(\w+)"
_tools: dict = {}


def tool(name: str) -> str:
    if name not in _tools:
        exe = shutil.which(name)
        said = subprocess.run([exe, "-version"], capture_output=True, text=True, check=False) if exe else None
        v = re.search(r"(?:version |javac )[^0-9]?(\d+)", said.stderr + said.stdout) if said else None
        if v is None or not 17 <= int(v[1]) <= 23:
            raise SystemExit(f"{name}: {'version ' + v[1] if v else 'not installed'}; a JDK of version 17 to 23 is needed")
        _tools[name] = exe
    return _tools[name]


def javac(sources, out: Path, folders=(), path=(), seconds: float = 180, most: int = 60, flags=()) -> str:
    """compiles into `out`; what the compiler said of errors, empty when there is none"""
    out.mkdir(parents=True, exist_ok=True)
    args = out.parent / f"{out.name}.args"

    def quoted(items) -> str:
        return '"' + os.pathsep.join(Path(p).as_posix() for p in items) + '"'
    lines = [*flags, "-nowarn", "-proc:none", "-encoding UTF-8", f"-Xmaxerrs {most}", f"-d {quoted([out])}"]
    lines += [f"-cp {quoted(path)}"] if path else []
    lines += [f"-sourcepath {quoted(folders)}"] if folders else []
    args.write_text("\n".join(lines + [quoted([p]) for p in sources]), encoding="utf-8")
    p = subprocess.run([tool("javac"), "-J-Duser.language=en", "-J-XX:ActiveProcessorCount=1", f"@{args}"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=seconds, check=False)
    args.unlink()
    return "" if p.returncode == 0 else (p.stdout + p.stderr) or f"javac ended with {p.returncode}"


def layer(platform: str) -> Path:
    """the compiled classes of java/host and java/<platform>, made once for each state of their sources"""
    files = sorted(f for folder in ("host", *LIBRARIES.get(platform, ()), platform) for f in (JAVA / folder).rglob("*.java"))
    state = hashlib.sha256(b"".join(p.relative_to(JAVA).as_posix().encode() + p.read_bytes() for p in files)).hexdigest()[:16]
    out = default_folder().parent / "java_classes" / f"{platform}_{state}"
    if not out.exists():
        part = out.with_name(f"{out.name}.{os.getpid()}")
        said = javac(files, part)
        if said:
            raise SystemExit(f"the {platform} layer does not compile: {said[:2000]}")
        try:
            part.rename(out)
        except OSError:      # another process was first
            shutil.rmtree(part, ignore_errors=True)
            if not out.exists():
                raise
    return out


def read(p: Path) -> str:
    raw = p.read_bytes()
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("cp1252", errors="replace")


def clean(text: str) -> str:
    """without comments, for looking at the code; texts stay"""
    return re.sub(r'"(?:\\.|[^"\\\n])*"|//[^\n]*|/\*.*?\*/', lambda m: m[0] if m[0][0] == '"' else " ", text, flags=re.S)


def package_of(code: str) -> str:
    m = re.search(r"^\s*package\s+([\w.]+)\s*;", code, re.M)
    return m[1] if m else ""


def stage(file: Path, path: str, repository, dest: Path, own, change=None) -> tuple:
    """lays the program and the files of its repository out as their packages say; (the program's copy, its class), both None for a
    file without a class. Of two files with one class the one whose path shares more with the program's. `own`: the packages the
    layer brings itself; `change`: what a layer does to every text first"""
    def put(text: str, package: str, name: str) -> Path:
        p = dest.joinpath(*filter(None, package.split(".")), f"{name}.java")
        p.parent.mkdir(parents=True, exist_ok=True)
        text = change(text) if change else text
        for asks, says in CLOCK:      # [RUN-CLOCK]
            text = re.sub(r"(?<![\w.])" + asks, "qljava.Clock." + says, text)
        for asks, says in SLIPS:
            text = re.sub(r"(?<![\w.])" + asks, lambda m, says=says: "qljava.Slips." + (says(m) if callable(says) else m.expand(says)), text)
        if "JFrame" in text:      # [NO-WINDOWS]
            text = re.sub(r"(?m)^([ ]*import[ ]+javax[.]swing[.])JFrame[ ]*;", "", text)
            text = re.sub(r"(?:javax[.]swing[.])?(?<![A-Za-z0-9_])JFrame(?![A-Za-z0-9_])", "qljava.Frame", text)
            text = re.sub(r"[A-Za-z_.]+(?:[(][)])?[.]getScreenSize[(][)]", "new java.awt.Dimension(1920, 1080)", text)
        for whole, outer, inner in set(re.findall(r"^\s*import\s+([\w.]*?(\w+))\$(\w+)\s*;", text, re.M)):      # an inner class by its file's name
            text = re.sub(rf"(import\s+{re.escape(whole)})\${inner}\s*;", r"\1;", text)
            text = re.sub(rf"\b{outer}\${inner}\b", f"{outer}.{inner}", text)
        text = re.sub(r"(\b[a-z]\w*\.[A-Z]\w*)\$([A-Z]\w*)\b", r"\1.\2", text)
        used = re.sub(r"^[ \t]*import\s[^;]*;", "", clean(text), flags=re.M)      # [UNUSED-IMPORTS] an import no line uses asks for a class that need not be there
        text = re.sub(r"^[ \t]*import\s+[\w.]+\.(\w+)\s*;", lambda m: m[0] if re.search(rf"\b{m[1]}\b", used) else "", text, flags=re.M)
        if ".sdk.common.*" in text:      # an editor's import of another Instrument: no line of the program fits it
            text = re.sub(r"^\s*import\s+javax\.sound\.midi\.Instrument\s*;", "", text, flags=re.M)
        p.write_text(text, encoding="utf-8")
        return p

    text = read(file)
    code = clean(text)
    m = re.search(TYPE, code) or re.search(r"\bclass\s+(\w+)", code)
    if m is None:
        return None, None
    name, package, parts, chosen = m[1], package_of(code), path.split("/"), {}
    for p in sorted(Path(repository).rglob("*.java")) if repository else []:
        if p.stem in ("module-info", "package-info"):
            continue
        rel = p.relative_to(repository).as_posix().split("/")
        shared = next((i for i, (a, b) in enumerate(zip(rel, parts)) if a != b), min(len(rel), len(parts)))
        t = read(p)
        k = package_of(clean(t)), p.stem
        if not k[0].startswith(own) and k != (package, name) and (k not in chosen or shared > chosen[k][0]):
            chosen[k] = shared, t
    for (where, stem), (_, t) in chosen.items():
        put(t, where, stem)
    return put(text, package, name), ".".join(filter(None, (package, name)))


def kind_of(bars: BarSource, sym: str) -> str:
    if sym in COINS:
        return "coin"
    if sym.startswith(METALS):
        return "metal"
    if len(sym) == 6 and sym[:3] in CURRENCIES and sym[3:] in CURRENCIES:
        return "fx"
    return "share" if str(bars.describe(sym).get("lean", "")).startswith("equity") else "index"


def tick_of(close: np.ndarray) -> float:
    """the step of the prices: a quarter, else the last decimal in use"""
    x = close[:: max(1, len(close) // 5000)]
    if np.allclose(x * 4, np.rint(x * 4), atol=1e-6) and np.any(np.abs(x - np.rint(x)) > 0.1):
        return 0.25
    return next((round(0.1 ** d, d) for d in range(6) if np.mean(np.abs(x * 10 ** d - np.rint(x * 10 ** d)) < 1e-3) > 0.99), 1e-5)


def minutes(bars: BarSource, sym: str, target: Path, most: int) -> tuple:
    """writes the last `most` minutes of a market for qljava.Market; (its line in the job, times in ms, closes)"""
    f = bars.frame(sym, "1m").tail(most)
    t, close = epoch_ms(f), f["close"].to_numpy(dtype=float)
    np.concatenate([t, *(f[k].to_numpy(dtype=float) for k in ("open", "high", "low", "close", "volume"))]).tofile(target)
    return f"{kind_of(bars, sym)}|{tick_of(close):.10g}|{target.as_posix()}", t, close


POLICY = """grant codeBase "file:/{classes}/-" {{ permission java.security.AllPermission; }};
grant {{
  permission java.util.PropertyPermission "*", "read";
  permission java.util.PropertyPermission "user.timezone", "write";
  permission java.lang.RuntimePermission "accessDeclaredMembers";
  permission java.lang.RuntimePermission "modifyThread";
  permission java.lang.RuntimePermission "modifyThreadGroup";
  permission java.io.FilePermission "{disk}", "read";
  permission java.io.FilePermission "{disk}/-", "read,write,delete";
}};
"""


def escaped(value) -> str:
    """the text as a properties file keeps letters outside ASCII"""
    raw = str(value).encode("utf-16-be")
    units = [raw[i] * 256 + raw[i + 1] for i in range(0, len(raw), 2)]
    return "".join(chr(u) if u < 128 else f"\\u{u:04x}" for u in units)


def launch(job: dict, run_dir: Path, classes: Path, program: Path, seconds: float, flags=(), zone: str = "America/New_York", files=()) -> dict:
    """what qljava.Host wrote for the job, or {"error": ...}; `flags`: more settings of the virtual machine,
    `zone`: the time zone a program takes for the machine's own, `files`: laid into the folder it starts in"""
    disk, out, asked, policy = run_dir / "disk", run_dir / "host.json", run_dir / "job.properties", run_dir / "run.policy"
    shutil.rmtree(disk, ignore_errors=True)
    disk.mkdir()
    for f in files:
        shutil.copy(f, disk)
    out.unlink(missing_ok=True)
    lines = job | {"out": out.as_posix(), "program": program.as_posix(), "seconds": seconds}
    asked.write_text("\n".join(f"{k}={escaped(v)}" for k, v in lines.items()), encoding="ascii")
    policy.write_text(POLICY.format(classes=classes.as_posix().lstrip("/"), disk=disk.as_posix()), encoding="utf-8")
    command = [tool("java"), *flags, "-Xmx3g", "-XX:+UseSerialGC", "-XX:ActiveProcessorCount=1", "-Djava.awt.headless=true", "-Djava.security.manager", f"-Djava.security.policy=={policy.as_uri()}", f"-Duser.home={disk}",
               f"-Duser.timezone={zone}", "-Duser.language=en", "-Duser.country=US", "-Dfile.encoding=UTF-8", "-cp", str(classes), "qljava.Host", str(asked)]
    env = {k: v for k, v in os.environ.items() if k.upper() in ("SYSTEMROOT", "PATH", "TEMP", "TMP")}
    t0 = time.time()
    try:
        p = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=seconds * 1.5 + 60, cwd=disk, env=env, check=False)
        return json.loads(out.read_text(encoding="utf-8")) if out.exists() else {"error": {"type": "JavaError", "msg": p.stderr[-600:]}}
    except subprocess.TimeoutExpired:
        return {"error": {"type": "hangs", "msg": f"no end after {time.time() - t0:.0f} s"}}
    finally:
        for f in (out, asked, policy):
            f.unlink(missing_ok=True)
