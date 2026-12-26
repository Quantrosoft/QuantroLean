# MIT License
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
"""javaplain.py: a Java source as the compiler alone can read it - what a build step or a framework would have added to it.

- [LOMBOK] the members the annotations of Lombok stand for are written into the class: loggers, getters, setters, constructors, builders
- [OUTSIDE-ANNOTATIONS] an annotation of a package that neither the JDK, nor the repository, nor the layer has says something to a framework
  that is not there: it goes, with its import; @Value("${name:default}") of a field becomes the field's first value
- [WITHOUT-ITS-SURROUNDINGS] repair() takes what does not compile out of the sources, piece by piece: an import, a field, a method whose
  signature names a class nobody has; a method that leans on one inside throws where it is called, a call on an object nobody has goes.
  What went is told
- [MESSAGES] messages() writes the classes the protocol compiler would make of a .proto file, as far as a program sets and asks values"""
from __future__ import annotations

import re

LOGGERS = {"Slf4j", "XSlf4j", "Log4j", "Log4j2", "Log", "CommonsLog", "Flogger", "JBossLog"}
WHOLE = {"lombok", "lombok.extern.slf4j", "lombok.extern.log4j", "lombok.experimental"}      # packages imported as a whole that are never there
MODIFIERS = r"(?:(?:public|protected|private|static|final|transient|volatile)\s+)*"
FIELD = re.compile(rf"^(?P<mods>{MODIFIERS})(?P<type>[A-Za-z_][\w.]*(?:\s*<.*>)?(?:\s*\[\s*\])*)\s+(?P<name>[A-Za-z_]\w*)\s*(?P<array>(?:\[\s*\])*)\s*(?:=(?P<init>.*))?$", re.S)


def masked(text: str) -> str:
    """comments and what stands in quotes as blanks, every other character at its place"""
    def blank(m) -> str:
        s = m[0]
        return s[0] + " " * (len(s) - 2) + s[-1] if s[0] in "\"'" and len(s) > 1 else re.sub(r"[^\n]", " ", s)
    return re.sub(r'"""[\s\S]*?"""|"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\'|//[^\n]*|/\*[\s\S]*?\*/', blank, text)


def closing(m: str, at: int) -> int:
    """the place of the bracket that closes the one at `at`"""
    pairs = {"(": ")", "{": "}", "[": "]"}
    a, b, depth = m[at], pairs[m[at]], 0
    for i in range(at, len(m)):
        depth += (m[i] == a) - (m[i] == b)
        if depth == 0:
            return i
    return len(m) - 1


def annotations(m: str, start: int, end: int) -> list:
    """(name, start, end) of the annotations between two places of a masked text"""
    out, at = [], start
    while found := re.compile(r"@\s*([A-Za-z_][\w.]*)").search(m, at, end):
        if found[1] == "interface":
            at = found.end()
            continue
        stop = found.end()
        opened = re.compile(r"\s*\(").match(m, stop)
        if opened:
            stop = closing(m, opened.end() - 1) + 1
        out.append((found[1], found.start(), stop))
        at = stop
    return out


def without(text: str, parts) -> str:
    """the text without the annotations in it"""
    for _, a, b in sorted(parts, key=lambda p: -p[1]):
        text = text[:a] + re.sub(r"[^\n]", " ", text[a:b]) + text[b:]
    return text


def members(text: str, m: str, start: int, end: int) -> list:
    """the fields of a class body: {mods, type, name, init, marks}; text and its masked copy, the places of the body"""
    out, at, i = [], start, start
    while i < end:
        c = m[i]
        if c in "({[":
            i = closing(m, i)
            if c == "{" and "=" not in m[at:i]:      # a method, a class or a block, not a value
                at = i + 1
        elif c == ";":
            marks = annotations(m, at, i)
            said = " ".join(without(text[:i], marks)[at:i].split()) if not re.search(r"//|/\*", text[at:i]) else " ".join(without(blank_comments(text, m)[:i], marks)[at:i].split())
            f = FIELD.match(said)
            if f and f["type"] not in ("return", "package", "import", "throw"):
                out.append({"mods": f["mods"].split(), "type": f["type"] + f["array"], "name": f["name"], "init": f["init"], "marks": {k: text[a:b] for k, a, b in marks}})
            at = i + 1
        i += 1
    return out


def blank_comments(text: str, m: str) -> str:
    return re.sub(r'"(?:\\.|[^"\\\n])*"|//[^\n]*|/\*[\s\S]*?\*/', lambda x: x[0] if x[0][0] == '"' else re.sub(r"[^\n]", " ", x[0]), text)


def big(name: str) -> str:
    return name[:1].upper() + name[1:]


def lombok(name: str, marks: dict, fields: list, body: str, above: str = "", abstract: bool = False) -> str:
    """the members Lombok would write for a class; `body` is its masked text, `above` the class it extends"""
    has = marks.keys()
    out = []
    if has & LOGGERS and not re.search(r"\blog\s*[=;]", body):
        out.append(f'private static final org.slf4j.Logger log = org.slf4j.LoggerFactory.getLogger("{name}");')
    own = [f for f in fields if "static" not in f["mods"]]
    fluent = "fluent" in marks.get("Accessors", "") and "true" in marks.get("Accessors", "")
    for f in own:
        boolean, n = f["type"] == "boolean", f["name"]
        stem = n[2:] if boolean and re.match(r"is[A-Z]", n) else n
        getter = n if fluent else ("is" if boolean else "get") + big(stem)
        setter = n if fluent else "set" + big(stem)
        if (has & {"Getter", "Data", "Value"} or "Getter" in f["marks"]) and not re.search(rf"\b{getter}\s*\(\s*\)\s*(?:throws[^{{]*)?\{{", body):
            out.append(f"public {f['type']} {getter}() {{ return this.{n}; }}")
        if (has & {"Setter", "Data"} or "Setter" in f["marks"]) and "final" not in f["mods"] and "Value" not in has and not re.search(rf"\bvoid\s+{setter}\s*\(", body):
            out.append(f"public void {setter}({f['type']} {n}) {{ this.{n} = {n}; }}")
    unset = [f for f in own if f["init"] is None]
    needed = [f for f in unset if "final" in f["mods"] or "NonNull" in f["marks"]] if "Value" not in has else unset
    every = [f for f in own if f["init"] is None or "final" not in f["mods"] and "Value" not in has or "Builder.Default" in f["marks"]]
    written = re.search(rf"(?:^|[;}}{{\s]){name}\s*\([^)]*\)\s*(?:throws[^{{]*)?\{{", body) is not None
    made: set = set()

    def constructor(of: list, access: str = "public") -> None:
        kinds = tuple(f["type"] for f in of)
        if kinds not in made:
            made.add(kinds)
            out.append(f"{access} {name}({', '.join(f['type'] + ' ' + f['name'] for f in of)}) {{ {' '.join('this.' + f['name'] + ' = ' + f['name'] + ';' for f in of)} }}")
    asked = has & {"NoArgsConstructor", "RequiredArgsConstructor", "AllArgsConstructor"}
    if "NoArgsConstructor" in has:
        constructor([])
    if "RequiredArgsConstructor" in has or has & {"Data"} and not asked and not written and "Builder" not in has:
        constructor(needed)
    if "AllArgsConstructor" in has or has & {"Value"} and not asked and not written:
        constructor(every)
    if "SuperBuilder" in has:      # each class sets its own fields from a builder that extends the one of the class above
        parts = [f"{f['type']} {f['name']}{' = ' + f['init'] if 'Builder.Default' in f['marks'] and f['init'] else ''};" for f in every]
        parts += [f"public B {f['name']}({f['type']} {f['name']}) {{ this.{f['name']} = {f['name']}; return self(); }}" for f in every]
        out.append(f"protected {name}({name}Builder<?, ?> b) {{ {'super(b); ' if above else ''}{' '.join('this.' + f['name'] + ' = b.' + f['name'] + ';' for f in every)} }}")
        out.append(f"public static abstract class {name}Builder<C extends {name}, B extends {name}Builder<C, B>> {f'extends {above}.{above}Builder<C, B> ' if above else ''}"
                   f"{{ {' '.join(parts)} protected abstract B self(); public abstract C build(); }}")
        if not abstract:
            out.append(f"private static final class {name}BuilderImpl extends {name}Builder<{name}, {name}BuilderImpl> {{ protected {name}BuilderImpl self() {{ return this; }} "
                       f"public {name} build() {{ return new {name}(this); }} }}")
            out.append(f"public static {name}Builder<?, ?> builder() {{ return new {name}BuilderImpl(); }}")
    if "Builder" in has:
        if tuple(f["type"] for f in every) not in made and not written:
            constructor(every, "")
        parts = [f"private {f['type']} {f['name']}{' = ' + f['init'] if 'Builder.Default' in f['marks'] and f['init'] else ''};" for f in every]
        parts += [f"public {name}Builder {f['name']}({f['type']} {f['name']}) {{ this.{f['name']} = {f['name']}; return this; }}" for f in every]
        out.append(f"public static {name}Builder builder() {{ return new {name}Builder(); }}")
        out.append(f"public static class {name}Builder {{ {' '.join(parts)} public {name} build() {{ return new {name}({', '.join(f['name'] for f in every)}); }} }}")
    return " ".join(out)


def first_value(mark: str, kind: str, settings: dict):
    """the first value of a field with @Value("${name:default}"), None where nothing says it"""
    m = re.search(r'"\s*\$\{\s*([^:}]+?)\s*(?::([^}]*))?\}\s*"', mark)
    if m is None:
        plain = re.search(r'\(\s*"([^"#$]*)"\s*\)', mark)
        v = plain[1] if plain else None
    else:
        v = settings.get(m[1], m[2])
    if v is None:
        return None
    if kind in ("String", "java.lang.String"):
        return '"' + v.replace("\\", "\\\\").replace('"', '\\"') + '"'
    if kind in ("boolean", "Boolean"):
        return v.strip().lower() if v.strip().lower() in ("true", "false") else None
    if kind in ("BigDecimal", "java.math.BigDecimal"):
        return f'new java.math.BigDecimal("{v.strip()}")'
    if re.fullmatch(r"-?\d+(?:\.\d+)?", v.strip()):
        return v.strip() + {"long": "L", "Long": "L", "float": "f", "Float": "f"}.get(kind, "d" if kind in ("double", "Double") else "")
    return None


GONE = 'if (true) throw new UnsupportedOperationException("left out: it leans on a library that is not there");'
NOTHING = {"boolean": "false", "char": "' '", "byte": "0", "short": "0", "int": "0", "long": "0", "float": "0", "double": "0"}


GIVEN = "qljava.ta4j.Given"      # what a framework would put into a field


def bodies(m: str) -> list:
    """(kind, name, place of the word, place after its brace, place of the closing brace) of the types a masked source declares"""
    return [(c[1], c[2], c.start(), c.end(), closing(m, c.end() - 1)) for c in re.finditer(r"\b(class|interface|enum|record)\s+([A-Za-z_]\w*)[^{};]*\{", m)]


def pieces(m: str, start: int, end: int):
    """(from, to, its brace or -1) of the members of a type's body"""
    at = i = start
    while i < end:
        c = m[i]
        if c in "([":
            i = closing(m, i)
        elif c == "{":
            stop = closing(m, i)
            if "=" not in re.sub(r"\([^()]*(?:\([^()]*\)[^()]*)*\)", "", m[at:i]):
                yield at, stop + 1, i
                at = stop + 1
            i = stop
        elif c == ";":
            yield at, i + 1, -1
            at = i + 1
        i += 1


def statement(m: str, start: int, pos: int) -> tuple:
    """the place where the statement that holds pos begins, and the place after it"""
    a = max(start - 1, *(m.rfind(x, start, pos) for x in ";{}")) + 1
    i = pos
    while i < len(m) and m[i] != ";":
        i = closing(m, i) + 1 if m[i] in "({[" else i + 1
    return a, i + 1


def repair(text: str, faults: list) -> tuple:
    """a source without what the compiler does not take; `faults`: (line, column, message, name the message is about) of its errors.
    (the text, what went)"""
    m = masked(text)
    lines = [0]
    for x in re.finditer(r"\n", text):
        lines.append(x.end())
    types, edits, told = bodies(m), {}, []

    def blank(a: int, b: int, said: str = "") -> None:
        edits[a, b] = re.sub(r"[^\n]", " ", text[a:b])
        if said:
            told.append(said)

    for line, column, message, about in faults:
        pos = min(lines[min(line, len(lines)) - 1] + column, len(text) - 1)
        row = text[lines[min(line, len(lines)) - 1]:(text.find("\n", pos) + 1 or len(text)) - 1]
        if re.match(r"\s*import\b", row):
            blank(pos - column, pos - column + len(row))
            continue
        mark = pos if m[pos] == "@" else pos - 1 if m[pos - 1:pos] == "@" else -1
        if mark >= 0 and "cannot find symbol" in message:
            whole = [x for x in annotations(m, mark, min(len(m), mark + 4000)) if x[1] == mark]
            if whole:
                blank(mark, whole[0][2])
                continue
        if "does not override or implement a method" in message:
            spot = m.rfind("@Override", 0, pos + 9)
            blank(spot, spot + 9)
            continue
        inside = [t for t in types if t[3] <= pos <= t[4]]
        header = [t for t in types if t[2] <= pos < t[3]] or ([t for t in types if t[3] > pos][:1] if not inside else [])
        if header or not inside:
            if not header:
                continue
            kind, name, a, b, last = header[0]
            if re.match(r"no suitable constructor|constructor \w+ in (?:class|enum) ", message):      # its constructors went, and the class above has none without arguments
                a = max(m.rfind(x, 0, a) for x in ";{}") + 1
                blank(a, last + 1, f"without {name}")
                continue
            if "does not override abstract method" in message and kind == "enum":
                less = re.sub(r"\bimplements\b[^{]*(?=\{)", "", text[a:b])
                if less != text[a:b]:
                    edits[a, b] = less
                    told.append(f"{name}: without its interfaces ({message[:90]})")
                continue
            if "does not override abstract method" in message:
                if not re.search(r"\babstract\s*$", m[:a]) and not re.search(r"\bfinal\s*$", m[:a]):
                    edits[a, a] = "abstract "
                    told.append(f"{name}: is made abstract ({message[:90]})")
                continue
            head = text[a:b]
            if (away := re.match(r"package ([\w.]+) does not exist", message)) and (full := re.search(re.escape(away[1]) + r"\.(\w+)", head)):
                about = full[1]
            if about and re.search(rf"\b{re.escape(about)}\b", head):
                less = re.sub(rf"\bextends\s+(?:[\w.]+\.)?{re.escape(about)}\b\s*(?:<[^{{]*>)?(?=\s*(?:implements|\{{))", "", head)
                word = "extends" if kind == "interface" else "implements"
                kept = ""
                bound = rf"(\b\w+)\s+extends\s+(?:[\w.]+\.)?{re.escape(about)}\b(?:<[^<>]*>)?(?=\s*[,>&])"      # of a type parameter
                if kind == "interface" and (typed := re.match(r"interface\s+\w+\s*<", less)):
                    depth, at = 1, typed.end()
                    while depth and at < len(less):
                        depth += (less[at] == "<") - (less[at] == ">")
                        at += 1
                    kept, less = re.sub(bound, r"\1", less[:at]), less[at:]
                less = re.sub(rf"(\b{word}\b|,)\s*(?:[\w.]+\.)?{re.escape(about)}\b\s*(?:<[^<>]*(?:<[^<>]*>[^<>]*)*>)?", lambda x: f"{word} " if x[1] == word else "", less)
                less = re.sub(rf"(<[^{{]*?\b\w+)\s+extends\s+(?:[\w.]+\.)?{re.escape(about)}\b(?:<[^<>]*>)?(?=\s*[,>&])", r"\1", less)
                less = re.sub(rf"\b{word}\s*,", f"{word} ", less)
                less = kept + re.sub(rf"\b{word}\s*(?=\{{)", "", less)
                if less != head:
                    edits[a, b] = less
                    told.append(f"{name}: without {about}")
            continue
        kind, name, _, start, end = max(inside, key=lambda t: t[3])
        lost = re.match(r"variable (\w+) (?:not initialized|might not have been initialized)", message)
        if lost:
            for a, b, brace in pieces(m, start, end):
                if brace < 0 and re.search(rf"\b{lost[1]}\s*(?:=|;)", m[a:b]) and re.search(r"\bfinal\b", m[a:b]):
                    f = re.compile(r"\bfinal\b").search(m, a, b)
                    blank(f.start(), f.end())
                    break
            else:
                lost = None
        if lost:
            continue
        for a, b, brace in pieces(m, start, end):
            if not a <= pos < b:
                continue
            first = a + len(m[a:b]) - len(m[a:b].lstrip())
            if brace >= 0 and pos > brace:      # inside a method
                method = re.search(r"([A-Za-z_]\w*)\s*\([^{]*$", m[a:brace])
                s, stop = statement(m, brace + 1, pos)
                word = re.compile(r"\s*([A-Za-z_]\w*)\s*\.").match(m, s)
                line_of = " ".join(m[s:stop].split())
                value = FIELD.match(line_of[:-1]) if line_of.endswith(";") and stop <= b else None
                if value and value["init"] and value["type"] not in ("return", "throw", "new", "else", "case") and not re.match(r"(?:for|if|while|try|switch|catch)\b", line_of):
                    blank(s + len(m[s:stop]) - len(m[s:stop].lstrip()), stop, f"{name}.{method[1] if method else ''}: without {line_of[:70]}")
                    break
                if re.match(r"return\b", line_of) and stop <= b and method and end_of(m[a:brace]) and m.rfind("->", brace, s) < 0:
                    at = s + len(m[s:stop]) - len(m[s:stop].lstrip())
                    edits[at, stop] = end_of(m[a:brace]) + re.sub(r"[^\n]", "", text[at:stop])
                    told.append(f"{name}.{method[1]}: returns nothing instead of {line_of[7:70]}")
                    break
                if word and word.start(1) == pos and stop <= b and re.fullmatch(r"\s*[\w.]+\s*\(.*\)\s*;", m[s:stop], re.S) and closing(m, m.index("(", s)) >= 0:
                    edits[word.start(1), stop] = ";" + re.sub(r"[^\n]", " ", text[word.start(1) + 1:stop])
                    told.append(f"{name}.{method[1] if method else ''}: without {' '.join(text[word.start(1):stop].split())[:70]}")
                elif stop <= b and re.match(r"(?!(?:for|if|while|try|switch|catch|finally|else|do|case|default|return|this|super)\b)[A-Za-z_(+-]", line_of) and line_of.endswith(";") and m.rfind("->", brace, s) < 0:
                    # what stands before it is done, the method ends here
                    at = s + len(m[s:stop]) - len(m[s:stop].lstrip())
                    edits[at, stop] = GONE + re.sub(r"[^\n]", "", text[at:stop])
                    told.append(f"{name}.{method[1] if method else 'a block'}: throws at {line_of[:40]} ({message[:60]}{' ' + about if about else ''})")
                else:
                    rows = re.sub(r"[^\n]", "", text[brace:b])
                    above = re.compile(r"\{\s*(?:super|this)\s*\(").match(m, brace)      # a constructor calls the one above it first
                    first = ""
                    if above:
                        ends = closing(m, above.end() - 1) + 1
                        first = "" if above.start() < pos < ends else " ".join(blank_comments(text, m)[brace + 1:ends].split()) + "; "
                    edits[brace, b] = "{ " + first + GONE + " " + end_of(m[a:brace]) + rows + "}"
                    told.append(f"{name}.{method[1] if method else 'a block'}: throws ({message[:60]}{' ' + about if about else ''})")
            elif brace < 0 and "=" in m[a:b] and pos > m.index("=", a, b) and not re.search(r"\bvar\b", m[a:b]):      # the value of a field
                said = " ".join(without(blank_comments(text, m), annotations(m, a, b))[a:b - 1].split())
                f = FIELD.match(said)
                if f is None:
                    blank(first, b, f"{name}: without {said[:50]}")
                else:
                    at = m.index("=", a, b)
                    edits[at, b - 1] = "= " + NOTHING.get(f["type"], "null") + re.sub(r"[^\n]", "", text[at:b - 1])
                    told.append(f"{name}.{f['name']}: without its value ({message[:60]}{' ' + about if about else ''})")
            else:
                blank(first, b, f"{name}: without {' '.join(text[first:brace if brace >= 0 else b].split())[-70:]}")
            break
    done, last = [], len(text) + 1
    for (a, b), said in sorted(edits.items(), key=lambda x: (-x[0][1], x[0][0])):      # of two that overlap the wider one, met first or not
        if any(a < d and b > c for c, d in done):
            wider = [(c, d) for c, d in done if a <= c and d <= b and (c, d) != (a, b)]
            if len(wider) != sum(a < d and b > c for c, d in done):
                continue
            done = [x for x in done if x not in wider]
        done.append((a, b))
    for a, b in sorted(done, reverse=True):
        text = text[:a] + edits[a, b] + text[b:]
    return text, told


def methods(text: str) -> list:
    """(path of the type as the compiler names it, method, what stands before its brace, its body) of a source, comments and quotes blank"""
    m, out = masked(text), []
    types = bodies(m)
    for kind, name, a, start, end in types:
        above = sorted((t for t in types if t[3] <= a and end < t[4]), key=lambda t: t[3])
        for x, y, brace in pieces(m, start, end):
            head = m[x:brace] if brace >= 0 else ""
            called = re.search(r"([A-Za-z_]\w*)\s*\(", without(head, annotations(head, 0, len(head))))
            if called and not re.search(r"\b(?:class|interface|enum|record)\s+\w+\s*[^(]*$", head):
                out.append(("$".join([*(t[1] for t in above), name]), called[1], head, m[brace:y]))
    return out


def end_of(head: str) -> str:
    """what a method body ends with so that it compiles: a value where one is asked for"""
    kind = re.search(r"([\w.]+(?:\s*<.*>)?(?:\s*\[\s*\])*)\s+\w+\s*\([^{]*$", head, re.S)
    if kind is None or kind[1] in ("void", "public", "private", "protected", "static"):
        return ""
    return f"return {NOTHING.get(kind[1], 'null')};"


def faults(said: str) -> dict:
    """{file: [(line, column, message, name)]} of what javac said"""
    out: dict = {}
    parts = re.split(r"(?m)^(?=.+?\.java:\d+: error: )", said)
    for p in parts:
        h = re.match(r"(.+?\.java):(\d+): error: (.*)", p)
        if h is None:
            continue
        caret = re.search(r"^( *)\^ *$", p, re.M)
        about = re.search(r"^\s*symbol: +(?:class|variable|method|static)?\s*@?(\w+)", p, re.M)
        out.setdefault(h[1], []).append((int(h[2]), len(caret[1]) if caret else 0, h[3], about[1] if about else ""))
    return out


SCALARS = {"double": "double", "float": "float", "int32": "int", "int64": "long", "uint32": "int", "uint64": "long", "sint32": "int", "sint64": "long", "fixed32": "int",
           "fixed64": "long", "bool": "boolean", "string": "String"}


def messages(proto: str) -> dict:
    """{(package, class): source} for the messages and enums of a .proto file: getters, a builder, the default instance. A value of
    another kind than a number, a text, a truth value or a message of the same file is an Object"""
    code = re.sub(r"//[^\n]*|/\*[\s\S]*?\*/", " ", proto)
    package = re.search(r"option\s+java_package\s*=\s*\"([\w.]+)\"", code) or re.search(r"\bpackage\s+([\w.]+)\s*;", code)
    if package is None or not re.search(r"option\s+java_multiple_files\s*=\s*true", code):
        return {}
    names = set(re.findall(r"\b(?:message|enum)\s+(\w+)", code))
    out = {}

    def camel(n: str) -> str:
        return re.sub(r"_+(\w)", lambda x: x[1].upper(), n)

    def write(kind: str, name: str, body: str, inner: bool) -> str:
        public = "public static" if inner and kind == "message" else "public"
        if kind == "enum":
            values = re.findall(r"\b([A-Z]\w*)\s*=\s*-?\d+", body)
            return f"{public} enum {name} {{ {', '.join(values)} }}"
        nested, rest, i = [], "", 0
        while found := re.compile(r"\b(message|enum|oneof)\s+(\w+)\s*\{").search(body, i):
            stop = closing(body, found.end() - 1)
            rest += body[i:found.start()]
            if found[1] == "oneof":
                rest += body[found.end():stop]
            else:
                nested.append(write(found[1], found[2], body[found.end():stop], True))
            i = stop + 1
        rest += body[i:]
        fields = []
        for f in re.finditer(r"(?:^|;)\s*(?:(optional|required|repeated)\s+)?([\w.]+)\s+(\w+)\s*=\s*\d+", rest):
            t = SCALARS.get(f[2]) or (f[2] if f[2] in names else "Object")
            boxed = {"int": "Integer", "boolean": "Boolean"}.get(t, big(t))
            fields.append((f"java.util.List<{boxed}>" if f[1] == "repeated" else t, camel(f[3]), "java.util.List.of()" if f[1] == "repeated" else '""' if t == "String" else NOTHING.get(t, "null")))
        lists = [(t[15:-1], n) for t, n, _ in fields if t.startswith("java.util.List<")]
        shown = "".join(f" private {t} {n} = {v}; public {t} get{big(n)}{'List' if t.startswith('java.util') else ''}() {{ return {n}; }}" for t, n, v in fields)
        sets = "".join(f" public Builder set{big(n)}({t} v) {{ made.{n} = v; return this; }}" for t, n, _ in fields)
        shown += "".join(f" public int get{big(n)}Count() {{ return {n}.size(); }} public {t} get{big(n)}(int i) {{ return {n}.get(i); }}" for t, n in lists)
        sets += "".join(f" public Builder add{big(n)}({t} v) {{ made.{n} = new java.util.ArrayList<>(made.{n}); made.{n}.add(v); return this; }}"
                        f" public Builder addAll{big(n)}(Iterable<{t}> v) {{ made.{n} = new java.util.ArrayList<>(made.{n}); v.forEach(made.{n}::add); return this; }}" for t, n in lists)
        copies = " ".join(f"b.made.{n} = {n};" for _, n, _ in fields)
        return (f"{public} final class {name} implements com.google.protobuf.Message {{{shown} public static Builder newBuilder() {{ return new Builder(); }} public static {name} getDefaultInstance() {{ return new {name}(); }}"
                f" public Builder toBuilder() {{ Builder b = new Builder(); {copies} return b; }}"
                f" public static final class Builder {{ private final {name} made = new {name}();{sets} public {name} build() {{ return made; }} }} {' '.join(nested)} }}")
    i = 0
    while found := re.compile(r"\b(message|enum)\s+(\w+)\s*\{").search(code, i):
        stop = closing(code, found.end() - 1)
        out[package[1], found[2]] = f"package {package[1]};\n{write(found[1], found[2], code[found.end():stop], False)}\n"
        i = stop + 1
    return out


def plain(text: str, there, settings: dict | None = None) -> str:
    """the source without what only a build step or a framework understands; `there(package or class)`: whether the compiler will find it"""
    settings = settings or {}
    text = re.sub(r"^([ \t]*import\s[^;\n]*;)[ \t]*;+", r"\1", text, flags=re.M)      # since version 21 the compiler takes no second semicolon there
    m = masked(text)
    imports = {x[2]: x[1] for x in re.finditer(r"^[ \t]*import\s+([\w.]+\.(\w+))\s*;", m, re.M)}
    whole = [x[1] for x in re.finditer(r"^[ \t]*import\s+([\w.]+)\.\*\s*;", m, re.M)]
    lost = [w for w in whole if not there(w)]

    def outside(name: str) -> bool:
        head = name.split(".")[0]
        if head in imports:
            return not there(imports[head])
        if "." in name and name[0].islower():
            return not there(name)
        return bool(lost) and head not in ("Override", "Deprecated", "SuppressWarnings", "FunctionalInterface", "SafeVarargs")
    lombokish = any(v.startswith("lombok.") for v in imports.values()) or any(w in WHOLE for w in whole)
    adds, puts = [], []
    for c in re.finditer(r"\b(class|enum)\s+([A-Za-z_]\w*)[^{};()]*\{", m):
        start, end = c.end(), closing(m, c.end() - 1)
        before = max(m.rfind(x, 0, c.start()) for x in ";{}")
        # an annotation's own braces: @Table(indexes = {..}) - go back to where the annotations begin
        while before >= 0 and m[before] == "}" and m[before + 1:c.start()].lstrip()[:1] == ")":
            opened = m.rfind("@", 0, before)
            before = max(m.rfind(x, 0, opened) for x in ";{}")
        marks = {k: text[a:b] for k, a, b in annotations(m, before + 1, c.start())}
        fields = members(text, m, start, end)
        if lombokish:
            up = re.search(r"\bextends\s+([A-Za-z_]\w*)", m[c.start():start])
            said = lombok(c[2], marks, fields, m[start:end], up[1] if up else "", bool(re.search(r"\babstract\b", m[before + 1:c.start()])))
            if said:
                adds.append((end, " " + said + " ") if c[1] == "class" else (end, ""))
        for f in fields:
            if {"Autowired", "Inject", "Resource"} & set(f["marks"]) and f["init"] is None and re.fullmatch(r"[A-Z]\w*", f["type"]) and not (f["type"] in imports and outside(f["type"])) \
                    and not imports.get(f["type"], "").startswith("java"):      # [GIVEN]
                spot = re.compile(rf"\b{re.escape(f['name'])}\s*;").search(m, start, end)
                if spot:
                    puts.append((spot.end() - 1, f" = {GIVEN}.of({f['type']}.class)"))
            if "Value" in f["marks"] and f["init"] is None and f["marks"]["Value"].strip() != "@Value":
                v = first_value(f["marks"]["Value"], f["type"], settings)
                spot = re.compile(rf"\b{re.escape(f['name'])}\s*;").search(m, start, end)
                if v is not None and spot:
                    puts.append((spot.end() - 1, " = " + v))
    for at, said in sorted(adds + puts, key=lambda x: -x[0]):
        text = text[:at] + said + text[at:]
    m = masked(text)
    text = without(text, [a for a in annotations(m, 0, len(m)) if outside(a[0])])
    if lombokish:
        text = re.sub(r"\bval(\s+\w+\s*[=:])", r"final var\1", text)
    for w in lost:
        text = re.sub(rf"^[ \t]*import\s+{re.escape(w)}\.\*\s*;", "", text, flags=re.M)
    return re.sub(r"^[ \t]*import\s+(?:static\s+)?lombok\.[\w.*]+\s*;", "", text, flags=re.M)
