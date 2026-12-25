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
package qljava;

import java.util.List;
import java.util.Map;

/** Writes maps, lists, numbers and texts. */
public final class Json {
    private Json() { }
    public static String of(Object o) { StringBuilder s = new StringBuilder(); write(s, o); return s.toString(); }
    private static void write(StringBuilder s, Object o) {
        if (o == null || o instanceof Double d && (d.isNaN() || d.isInfinite())) s.append("null");
        else if (o instanceof Number || o instanceof Boolean) s.append(o);
        else if (o instanceof Map<?, ?> m) {
            String c = "{";
            for (Map.Entry<?, ?> e : m.entrySet()) { s.append(c); write(s, e.getKey().toString()); s.append(':'); write(s, e.getValue()); c = ","; }
            s.append(m.isEmpty() ? "{}" : "}");
        } else if (o instanceof List<?> l) {
            s.append('[');
            for (int i = 0; i < l.size(); i++) { if (i > 0) s.append(','); write(s, l.get(i)); }
            s.append(']');
        } else if (o instanceof double[] a) {
            s.append('[');
            for (int i = 0; i < a.length; i++) { if (i > 0) s.append(','); write(s, a[i] == Math.rint(a[i]) && Math.abs(a[i]) < 1e15 ? (Object) (long) a[i] : (Object) a[i]); }
            s.append(']');
        } else {
            s.append('"');
            for (char c : o.toString().toCharArray()) {
                if (c == '"' || c == '\\') s.append('\\').append(c);
                else if (c < 32 || c > 126) s.append(String.format("\\u%04x", (int) c));
                else s.append(c);
            }
            s.append('"');
        }
    }
}
