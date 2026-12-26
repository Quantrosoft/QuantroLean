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
package jxl.write;

import java.io.IOException;
import java.util.ArrayList;
import java.util.List;

/** A workbook kept in memory; no file is written. */
public class WritableWorkbook {
    private final List<WritableSheet> sheets = new ArrayList<>();

    public WritableSheet createSheet(String name, int at) { WritableSheet s = new WritableSheet(name); sheets.add(Math.min(at, sheets.size()), s); return s; }
    public WritableSheet getSheet(int i) { return sheets.get(i); }
    public WritableSheet getSheet(String s) { return sheets.stream().filter(q -> q.getName().equals(s)).findFirst().orElse(null); }
    public int getNumberOfSheets() { return sheets.size(); }
    public void write() throws IOException { }
    public void close() throws IOException, WriteException { }
}
