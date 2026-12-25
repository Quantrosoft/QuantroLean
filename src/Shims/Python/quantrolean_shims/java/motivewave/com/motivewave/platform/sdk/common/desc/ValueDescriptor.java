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
package com.motivewave.platform.sdk.common.desc;

import com.motivewave.platform.sdk.common.Enums;
import java.util.List;

/** A value the study shows: its key and label. */
public class ValueDescriptor {
    /** How the value is written. */
    public interface Formatter { String format(Object value); }
    private final Object key;
    private final String label;
    private final List<String> labelValues;
    public ValueDescriptor(Object key, String label, String... labelValues) { this.key = key; this.label = label; this.labelValues = labelValues == null ? List.of() : java.util.Arrays.asList(labelValues); }
    public ValueDescriptor(Object key, Formatter f, String label, String... labelValues) { this(key, label, labelValues); }
    public ValueDescriptor(Object key, Enums.ValueType type, String label, String... labelValues) { this(key, label, labelValues); }
    public ValueDescriptor(Object key, Formatter f, Enums.ValueType type, String label, String... labelValues) { this(key, label, labelValues); }
    public ValueDescriptor(Object key, Object[] choices, String label, String... labelValues) { this(key, label, labelValues); }
    public Object getKey() { return key; }
    public String getKeyAsString() { return String.valueOf(key); }
    public String getLabel() { return label; }
    public List<String> getLabelValues() { return labelValues; }
}
