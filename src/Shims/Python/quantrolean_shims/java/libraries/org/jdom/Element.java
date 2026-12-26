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
package org.jdom;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

public class Element {
    private final String name;
    private final Map<String, Attribute> attributes = new LinkedHashMap<>();
    private final List<Element> inside = new ArrayList<>();
    private String text = "";

    public Element(String name) { this.name = name; }
    public String getName() { return name; }
    public Element setAttribute(Attribute a) { attributes.put(a.getName(), a); return this; }
    public Element setAttribute(String k, String v) { return setAttribute(new Attribute(k, v)); }
    public Attribute getAttribute(String k) { return attributes.get(k); }
    public String getAttributeValue(String k) { Attribute a = attributes.get(k); return a == null ? null : a.getValue(); }
    public Element addContent(Element e) { inside.add(e); return this; }
    public Element addContent(String s) { text += s; return this; }
    public Element setText(String s) { text = s; return this; }
    public String getText() { return text; }
    public List<Element> getChildren() { return inside; }
    public List<Element> getChildren(String k) { return inside.stream().filter(e -> e.name.equals(k)).toList(); }
    public Element getChild(String k) { return inside.stream().filter(e -> e.name.equals(k)).findFirst().orElse(null); }
}
