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
import java.lang.reflect.Executable;
import java.lang.reflect.Field;
import java.lang.reflect.InvocationHandler;
import java.lang.reflect.InvocationTargetException;
import java.lang.reflect.Method;
import java.lang.reflect.Modifier;
import java.lang.reflect.Proxy;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Comparator;
import java.util.List;
import java.util.Map;
import java.util.Properties;
import java.util.TreeMap;

/** Finds what of a program's classes makes a strategy and calls it with what a run has to give: the series, and the values the
    program's own repository calls it with (`call.<class>.<name>` of the job file, the arguments one behind the other). */
final class Maker {
    static final class Missing extends RuntimeException {
        Missing(String what) { super(what); }
    }

    private final Library library;
    private final Object series;
    private final Properties settings;
    private Object maker;      // the object whose method makes the strategy
    private final List<Class<?>> casts = new ArrayList<>();

    Maker(Library library, Object series, Properties settings) { this.library = library; this.series = series; this.settings = settings; }

    /** the makers of a class and the classes inside it by name; a method of a class nobody can make stays, the run says why */
    static Map<String, Object> makers(Class<?> type, Library library, String caught) {
        Map<String, Object> found = new TreeMap<>();
        add(type, library, found);
        for (String name : caught.isEmpty() ? new String[0] : caught.split(";")) {
            String method = name.substring(0, name.indexOf('#'));
            if (found.keySet().stream().noneMatch(k -> k.equals(method) || k.startsWith(method + "/")) && !(found.get(method.substring(0, method.indexOf('.'))) instanceof Class<?>))
                found.put(name, name);
        }
        return found;
    }

    /** [CAUGHT] the n-th strategy made while a method runs, the first of those named that gets so far */
    private Object caught(String name, Class<?> program) {
        Throwable first = null;
        for (String way : settings.getProperty("ways", name.substring(0, name.indexOf('#'))).split(";")) {
            String owner = way.substring(0, way.indexOf('.')), method = way.substring(way.indexOf('.') + 1);
            try {
                String above = program.getName().substring(0, program.getName().lastIndexOf('.') + 1);
                Class<?> c = Class.forName(above + owner, true, program.getClassLoader());
                List<Executable> all = new ArrayList<>();
                if (method.equals(c.getSimpleName())) all.addAll(Arrays.asList(c.getDeclaredConstructors()));
                for (Method m : methods(c)) if (m.getName().equals(method) && !m.isSynthetic()) all.add(m);
                for (Executable e : all) {
                    Caught.wait(Integer.parseInt(name.substring(name.indexOf('#') + 1)));
                    try {
                        e.setAccessible(true);
                        if (e instanceof Constructor<?> k) k.newInstance(arguments(e, c.getSimpleName(), 0));
                        else {
                            Object self = Modifier.isStatic(e.getModifiers()) ? null : make(c, 0);
                            if (self != null) fill(self);
                            maker = self;
                            ((Method) e).invoke(self, arguments(e, c.getSimpleName() + "." + method, 0));
                        }
                        if (first == null) first = new Missing(way + " makes no strategy here");
                    } catch (Throwable t) {
                        if (Caught.strategy == null && first == null) first = cause(t);
                    }
                    Object got = Caught.strategy;
                    Caught.wait(0);
                    if (got != null) return got;
                }
            } catch (ClassNotFoundException e) {
                if (first == null) first = e;
            }
        }
        if (first instanceof RuntimeException r) throw r;
        throw new Missing(first == null ? name + " is not there" : first.toString());
    }

    private static void add(Class<?> type, Library library, Map<String, Object> found) {
        String name = type.getName().substring(type.getName().lastIndexOf('.') + 1);
        if (library.strategyType().isAssignableFrom(type) && !Modifier.isAbstract(type.getModifiers())) found.put(name, type);
        Map<String, List<Method>> named = new TreeMap<>();
        for (Method m : methods(type)) {
            if (!library.strategyType().isAssignableFrom(m.getReturnType()) || m.isSynthetic() || m.isBridge() || Modifier.isAbstract(m.getModifiers())) continue;
            if (Arrays.stream(m.getParameterTypes()).anyMatch(library.strategyType()::isAssignableFrom)) continue;      // changes a strategy
            named.computeIfAbsent(name + "." + m.getName(), k -> new ArrayList<>()).add(m);
        }
        named.forEach((key, all) -> {      // the name alone is the one that takes the series and asks for least, the others say how much they ask for
            Method first = all.stream().filter(m -> takesSeries(m, library)).findFirst().orElse(all.get(0));
            found.put(key, first);
            for (Method m : all) {
                if (m == first) continue;
                String more = key + "/" + m.getParameterCount(), free = more;
                for (int n = 2; found.containsKey(free); n++) free = more + "-" + n;
                found.put(free, m);
            }
        });
        for (Class<?> c : type.getDeclaredClasses()) add(c, library, found);
    }

    /** [ONE-ORDER] the methods of a class in the same order in every process: the virtual machine gives them in another one each time it starts, and a run that
        is asked for a strategy by its name must find the one that was named in the process before */
    static Method[] methods(Class<?> c) {
        Method[] all = c.getDeclaredMethods();
        Arrays.sort(all, Comparator.comparing(Method::getName).thenComparingInt(Method::getParameterCount).thenComparing(Method::toGenericString));
        return all;
    }

    private static boolean takesSeries(Method m, Library library) { return Arrays.stream(m.getParameterTypes()).anyMatch(p -> p.isAssignableFrom(library.seriesType()) && p != Object.class); }

    Object strategy(Object what, Class<?> program) throws ReflectiveOperationException {
        if (what instanceof Class<?> c) return make(c, 0);
        if (what instanceof String name) return caught(name, program);
        Method m = (Method) what;
        m.setAccessible(true);
        Object self = Modifier.isStatic(m.getModifiers()) ? null : make(m.getDeclaringClass(), 0);
        if (self != null) fill(self);
        maker = self;
        while (true) {
            try {
                return m.invoke(self, arguments(m, m.getDeclaringClass().getSimpleName() + "." + m.getName(), 0));
            } catch (InvocationTargetException e) {      // [CASTS] the method wants a class of what its argument is declared as
                var said = java.util.regex.Pattern.compile("Proxy\\d+ cannot be cast to class ([\\w.$]+)").matcher(String.valueOf(cause(e).getMessage()));
                if (!(cause(e) instanceof ClassCastException) || !said.find() || casts.size() > 3) throw e;
                casts.add(Class.forName(said.group(1), true, program.getClassLoader()));
            }
        }
    }

    /** a series the object waits for: a setter of one, a field of one that is empty */
    private void fill(Object self) throws ReflectiveOperationException {
        for (Class<?> c = self.getClass(); c != null && c != Object.class; c = c.getSuperclass()) {
            for (Method m : methods(c))
                if (m.getParameterCount() == 1 && m.getParameterTypes()[0] != Object.class && serial(m.getParameterTypes()[0]) && m.getName().startsWith("set") && !Modifier.isAbstract(m.getModifiers())) {
                    m.setAccessible(true);
                    m.invoke(self, series);
                }
            for (Field f : c.getDeclaredFields())
                if (serial(f.getType()) && !Modifier.isStatic(f.getModifiers())) {
                    f.setAccessible(true);
                    if (f.get(self) == null) f.set(self, series);
                }
        }
    }

    private Object make(Class<?> type, int depth) throws ReflectiveOperationException {
        for (Class<?> c : casts) if (c != type && type.isAssignableFrom(c)) return make(c, depth);
        if (type.isInterface()) return Given.repository(type) ? Given.of(type) : stand(type);
        if (Modifier.isAbstract(type.getModifiers())) throw new Missing(type.getSimpleName() + " is abstract");
        List<Constructor<?>> all = new ArrayList<>(Arrays.asList(type.getDeclaredConstructors()));
        // the one that takes the series, then the one that asks for least
        all.sort(Comparator.<Constructor<?>>comparingInt(c -> Arrays.stream(c.getParameterTypes()).anyMatch(this::serial) ? 0 : 1).thenComparingInt(Constructor::getParameterCount));
        RuntimeException first = null;
        for (Constructor<?> c : all) {
            try {
                c.setAccessible(true);
                return c.newInstance(arguments(c, type.getSimpleName(), depth));
            } catch (Missing e) {
                if (first == null) first = e;
            }
        }
        throw first == null ? new Missing(type.getSimpleName() + " has no constructor") : first;
    }

    /** a series: the interface, or the class of it a program names */
    private boolean serial(Class<?> t) { return t != Object.class && (t.isAssignableFrom(library.seriesType()) || library.seriesType().isAssignableFrom(t) && t.isInstance(series)); }

    private Object[] arguments(Executable e, String name, int depth) throws ReflectiveOperationException {
        Class<?>[] types = e.getParameterTypes();
        Object[] a = new Object[types.length];
        String said = settings.getProperty("call." + name + "/" + types.length);
        String[] given = said == null ? null : said.split("\u001f", -1);
        for (int i = 0; i < types.length; i++) {
            Class<?> t = types[i];
            if (serial(t)) a[i] = series;
            else if (given != null && i < given.length && plain(t)) a[i] = value(t, given[i], name);
            else if (t.isEnum()) a[i] = side(t);
            else if (t.isArray()) a[i] = java.lang.reflect.Array.newInstance(t.getComponentType(), 0);
            else if (t == String.class && word(e.getParameters()[i].getName(), e.getDeclaringClass()) != null) a[i] = word(e.getParameters()[i].getName(), e.getDeclaringClass());
            else if ((t == boolean.class || t == Boolean.class) && e.getParameters()[i].getName().matches("(?i)(is_?)?(back_?test(ing|ed)?|mock|simulat\\w*|paper|dry_?run)")) a[i] = true;
            else if (plain(t)) throw new Missing(name + " asks for " + t.getSimpleName() + " " + e.getParameters()[i].getName());
            else if (Map.class.isAssignableFrom(t)) a[i] = new java.util.HashMap<>();
            else if (t.getName().startsWith("org.ta4j.") && indicator(t) != null) a[i] = indicator(t);
            else if (depth > 2) throw new Missing(name + " asks for " + t.getSimpleName());
            else a[i] = settled(t, depth);
        }
        return a;
    }

    /** a text a program is not seen to give itself: the market's name, or a name for what is made; null for any other */
    private String word(String parameter, Class<?> owner) {
        String p = parameter.toLowerCase(java.util.Locale.ROOT);
        if (p.matches("symbol|symbolname|ticker|instrument|pair|currencypair|market|asset|coin|stockcode|stock")) return settings.getProperty("market");
        return p.matches("name|(strategy|bot|rule|display|series)(name|id|code)|label|title|alias|desc|description|comment|id") ? owner.getSimpleName() : null;
    }

    private Object side(Class<?> t) {
        for (Object x : t.getEnumConstants()) if (x.toString().equals("BUY")) return x;
        return t.getEnumConstants()[0];
    }

    /** an indicator of the prices a method is written for: the closes */
    private Object indicator(Class<?> t) throws ReflectiveOperationException {
        Class<?> close = Class.forName("org.ta4j.core.indicators.helpers.ClosePriceIndicator");
        Class<?> c = t.isAssignableFrom(close) ? close : t;
        for (Constructor<?> k : c.isInterface() || Modifier.isAbstract(c.getModifiers()) ? new Constructor<?>[0] : c.getConstructors())
            if (k.getParameterCount() == 1 && k.getParameterTypes()[0] == library.seriesType()) return k.newInstance(series);
        return null;
    }

    /** an object of the program's own: what a method without arguments gives of it (its defaults) - one of the maker's, then one of its own
        class -, else a new one */
    private Object settled(Class<?> t, int depth) throws ReflectiveOperationException {
        for (Class<?> c = maker == null || t.getName().startsWith("java.") ? null : maker.getClass(); c != null && c != Object.class; c = c.getSuperclass())
            for (Method m : methods(c))
                if (m.getParameterCount() == 0 && m.getReturnType() == t && !m.isBridge() && !Modifier.isAbstract(m.getModifiers())) {
                    m.setAccessible(true);
                    Object given = m.invoke(maker);
                    if (given != null) return given;
                }
        for (Method m : methods(t))
            if (Modifier.isStatic(m.getModifiers()) && m.getParameterCount() == 0 && m.getReturnType() == t && !m.getName().equals("getDefaultInstance")) {      // of a message: all zeros
                m.setAccessible(true);
                return m.invoke(null);
            }
        return t.getName().startsWith("java.") ? null : make(t, depth + 1);
    }

    private static boolean plain(Class<?> t) { return t.isPrimitive() || t == String.class || t == Boolean.class || Number.class.isAssignableFrom(t); }

    private static Object value(Class<?> t, String s, String name) {
        s = s.trim();
        if (t == String.class) return s;
        if (t == boolean.class || t == Boolean.class) return Boolean.parseBoolean(s);
        if (t == char.class) return s.charAt(0);
        try {
            double x = Double.parseDouble(s.replaceAll("[dDfFlL_]$|_", ""));
            if (t == int.class || t == Integer.class) return (int) x;
            if (t == long.class || t == Long.class) return (long) x;
            if (t == float.class || t == Float.class) return (float) x;
            if (t == short.class || t == Short.class) return (short) x;
            if (t == java.math.BigDecimal.class) return java.math.BigDecimal.valueOf(x);
            return x;
        } catch (NumberFormatException e) {
            throw new Missing(name + " is called with " + s);
        }
    }

    /** a service the program would be given: it hands out the run's series and nothing else */
    private Object stand(Class<?> type) {
        InvocationHandler h = (self, m, a) -> {
            if (m.getName().equals("hashCode")) return 1;
            if (m.getName().equals("equals")) return self == a[0];
            if (m.getName().equals("toString")) return type.getSimpleName();
            if (m.getReturnType() == library.seriesType()) return series;
            if (m.isDefault()) return InvocationHandler.invokeDefault(self, m, a);
            throw new Missing(type.getSimpleName() + "." + m.getName() + " of the program's surroundings");
        };
        return Proxy.newProxyInstance(type.getClassLoader(), new Class<?>[] {type}, h);
    }

    static Throwable cause(Throwable e) {
        while (e instanceof InvocationTargetException && e.getCause() != null) e = e.getCause();
        return e;
    }
}
