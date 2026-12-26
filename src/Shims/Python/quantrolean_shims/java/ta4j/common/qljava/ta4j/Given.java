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
package qljava.ta4j;

import java.lang.reflect.Constructor;
import java.lang.reflect.InvocationHandler;
import java.lang.reflect.Method;
import java.lang.reflect.Modifier;
import java.lang.reflect.Proxy;
import java.security.AccessController;
import java.security.PrivilegedAction;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collection;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import java.util.Optional;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/** [GIVEN] What a framework puts into the marked fields of a program before it starts: one object of each class, made with what its
    constructor asks for of the same kind and then told to begin (its methods `init...` without arguments, which programs call when
    they start); a repository keeps in memory what is saved to it and finds it again by the values its method names. */
public final class Given {
    private static final Pattern FINDS = Pattern.compile("(find|get|read|query|count|exists)(?:All|First|Top|Distinct)?By([A-Z]\\w*?)(?:OrderBy\\w+)?");
    private static final Map<Class<?>, Object> made = new HashMap<>();

    private Given() { }

    static void clear() { made.clear(); }

    static boolean repository(Class<?> type) {
        return type.isInterface() && (type.getName().startsWith("org.springframework.data.") || Arrays.stream(type.getInterfaces()).anyMatch(Given::repository));
    }

    public static <T> T of(Class<T> type) {
        if (!made.containsKey(type)) {
            made.put(type, null);      // two that ask for each other
            // the program may not reach into classes, this may; what it calls of the program is asked for its own rights again
            made.put(type, AccessController.doPrivileged((PrivilegedAction<Object>) () -> repository(type) ? kept(type) : started(type)));
        }
        return type.cast(made.get(type));
    }

    private static Object started(Class<?> type) {
        Class<?> c = type;
        if (type.isInterface()) {
            c = null;
            for (String name : new String[] {type.getName() + "Impl", type.getPackageName() + ".impl." + type.getSimpleName() + "Impl"}) {
                try {
                    if (c == null) c = Class.forName(name, true, type.getClassLoader());
                } catch (ClassNotFoundException | LinkageError e) {
                    // the next name
                }
            }
        }
        if (c == null || Modifier.isAbstract(c.getModifiers())) return null;
        Object self = null;
        for (Constructor<?> k : c.getDeclaredConstructors()) {
            Class<?>[] asked = k.getParameterTypes();
            if (self != null || Arrays.stream(asked).anyMatch(p -> p.isPrimitive() || p.getName().startsWith("java."))) continue;
            try {
                k.setAccessible(true);
                self = k.newInstance(Arrays.stream(asked).map(Given::of).toArray());
            } catch (ReflectiveOperationException | RuntimeException e) {
                // no object of it: the field stays empty
            }
        }
        if (self == null) return null;
        made.put(type, self);
        for (Method m : c.getDeclaredMethods()) {
            if (!m.getName().startsWith("init") || m.getParameterCount() > 0 || !Modifier.isPublic(m.getModifiers())) continue;
            try {
                m.setAccessible(true);
                m.invoke(self);
            } catch (ReflectiveOperationException | RuntimeException e) {
                // what it needs is not there: what it would have set stays empty, and the program says so when it asks
            }
        }
        return self;
    }

    private static Object value(Object row, String property) {
        for (String name : new String[] {"get" + property, "is" + property}) {
            try {
                return row.getClass().getMethod(name).invoke(row);
            } catch (ReflectiveOperationException e) {
                // the other name
            }
        }
        throw new Maker.Missing(row.getClass().getSimpleName() + " has no " + property);
    }

    private static Object answer(Class<?> type, List<Object> rows) {
        if (type.isAssignableFrom(ArrayList.class)) return rows;
        if (type == Optional.class) return rows.stream().findFirst();
        if (type == long.class || type == Long.class) return (long) rows.size();
        if (type == int.class || type == Integer.class) return rows.size();
        if (type == boolean.class || type == Boolean.class) return !rows.isEmpty();
        return rows.isEmpty() ? null : rows.get(0);
    }

    private static Object kept(Class<?> type) {
        List<Object> rows = new ArrayList<>();
        InvocationHandler h = (self, m, a) -> {
            String name = m.getName();
            Object first = a == null || a.length == 0 ? null : a[0];
            switch (name) {
                case "hashCode": return System.identityHashCode(self);
                case "equals": return self == first;
                case "toString": return type.getSimpleName();
                case "save", "saveAndFlush":
                    if (rows.stream().noneMatch(r -> r == first)) rows.add(first);
                    return first;
                case "saveAll", "saveAllAndFlush":
                    for (Object x : (Iterable<?>) first) if (rows.stream().noneMatch(r -> r == x)) rows.add(x);
                    return first;
                case "flush": return null;
                case "delete": rows.removeIf(r -> r == first); return null;
                case "deleteAll":
                    if (first instanceof Collection<?> some) rows.removeIf(some::contains);
                    else rows.clear();
                    return null;
                case "findAll": if (first == null) return answer(m.getReturnType(), new ArrayList<>(rows)); break;
                case "count": if (first == null) return answer(m.getReturnType(), rows); break;
                case "findById", "existsById", "getById", "getOne", "getReferenceById":
                    return answer(m.getReturnType(), rows.stream().filter(r -> Objects.equals(value(r, "Id"), first)).toList());
                default:
            }
            Matcher asked = FINDS.matcher(name);
            if (asked.matches() && a != null) {
                String[] by = asked.group(2).split("And(?=[A-Z])");
                if (by.length == a.length) {
                    List<Object> found = new ArrayList<>();
                    for (Object r : rows) {
                        boolean all = true;
                        for (int i = 0; i < by.length; i++) all &= Objects.equals(value(r, by[i]), a[i]);
                        if (all) found.add(r);
                    }
                    return answer(m.getReturnType(), found);
                }
            }
            if (m.isDefault()) return InvocationHandler.invokeDefault(self, m, a);
            throw new Maker.Missing(type.getSimpleName() + "." + name + " of the program's surroundings");
        };
        return Proxy.newProxyInstance(type.getClassLoader(), new Class<?>[] {type}, h);
    }
}
