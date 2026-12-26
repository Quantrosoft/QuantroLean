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
package qljava.jforex;

import java.lang.reflect.InvocationHandler;
import java.lang.reflect.Method;
import java.lang.reflect.ParameterizedType;
import java.lang.reflect.Proxy;
import java.security.AccessController;
import java.security.PrivilegedAction;
import java.util.ArrayList;
import java.util.Collection;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;

/** Stands in for what a program draws on: an object of any interface that remembers what it is set to and answers with it, and gives further
    stand-ins where the interface returns objects of the platform. */
final class Stand implements InvocationHandler {
    private final Class<?> type;
    private final Map<String, Object> known;
    private final List<Object[]> points = new ArrayList<>();
    private final Map<Object, Object> parts = new HashMap<>();

    private Stand(Class<?> type, Map<String, Object> known) { this.type = type; this.known = known; }

    static <T> T of(Class<T> type, Map<String, Object> known) { return type.cast(make(type, known, null)); }

    private static Object make(Class<?> type, Map<String, Object> known, Object[] args) {
        Stand s = new Stand(type, known);
        if (args != null) {
            if (args.length > 0 && args[0] instanceof String key) known.put("Key", key);
            Long time = null;
            for (Object a : args) {
                if (a instanceof Long t) time = t;
                else if (a instanceof Double p) { s.points.add(new Object[] {time == null ? 0L : time, p}); time = null; }
            }
            if (time != null) s.points.add(new Object[] {time, 0.0});
        }
        return AccessController.doPrivileged((PrivilegedAction<Object>) () -> Proxy.newProxyInstance(Stand.class.getClassLoader(), new Class<?>[] {type}, s));
    }

    private Object[] point(int i) { while (points.size() <= i) points.add(new Object[] {0L, 0.0}); return points.get(i); }

    @Override public Object invoke(Object self, Method m, Object[] a) {
        String name = m.getName();
        Class<?> r = m.getReturnType();
        int n = a == null ? 0 : a.length;
        if (m.getDeclaringClass() == Object.class) return name.equals("equals") ? (Object) (self == a[0]) : name.equals("hashCode") ? (Object) System.identityHashCode(this) : type.getSimpleName();
        if (name.equals("iterator")) return List.of().iterator();
        if ((name.equals("setPrice") || name.equals("setTime")) && n == 2 && a[0] instanceof Integer i) { point(i)[name.equals("setPrice") ? 1 : 0] = a[1]; return null; }
        if ((name.equals("getPrice") || name.equals("getTime")) && n == 1 && a[0] instanceof Integer i) return point(i)[name.equals("getPrice") ? 1 : 0];
        if (name.equals("move") && n == 2 && a[0] instanceof Long t) { point(0)[0] = t; point(0)[1] = a[1]; return null; }
        if (name.startsWith("set") && n == 1) { known.put(name.substring(3), a[0]); return zero(m, null); }
        if ((name.startsWith("get") || name.startsWith("is")) && n == 0) {
            String key = name.substring(name.startsWith("is") ? 2 : 3);
            if (known.containsKey(key)) { Object v = known.get(key); return v; }
            if (r.isInterface() && r.getName().startsWith("com.dukascopy.")) { Object v = make(r, new HashMap<>(), null); known.put(key, v); return v; }
            return zero(m, null);
        }
        if (name.startsWith("add") && n > 0 && a[0] != null) { parts.put(parts.size(), a[0]); return zero(m, a); }
        if (name.equals("remove") || name.equals("removeAll")) { parts.clear(); return zero(m, a); }
        return zero(m, a);
    }

    private static Object zero(Method m, Object[] a) {
        Class<?> r = m.getReturnType();
        if (r == void.class) return null;
        if (r == boolean.class) return false;
        if (r == int.class) return 0;
        if (r == long.class) return 0L;
        if (r == double.class) return 0.0;
        if (r == float.class) return 0f;
        if (r == short.class) return (short) 0;
        if (r == byte.class) return (byte) 0;
        if (r == char.class) return ' ';
        if (r == Map.class) return new HashMap<>();
        if (r == Set.class) return new java.util.HashSet<>();
        if (r == List.class || r == Collection.class || r == Iterable.class) return new ArrayList<>();
        if (m.getGenericReturnType() instanceof ParameterizedType) return null;
        if (r.isInterface() && r.getName().startsWith("com.dukascopy.") && m.getName().startsWith("create") || r.isInterface() && m.getName().startsWith("draw")) return make(r, new HashMap<>(), a);
        return null;
    }
}
