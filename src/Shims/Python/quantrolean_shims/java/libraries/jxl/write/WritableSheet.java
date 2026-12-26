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

import java.util.ArrayList;
import java.util.List;
import jxl.Cell;
import jxl.CellView;
import jxl.write.biff.RowsExceededException;

/** A sheet kept in memory. */
public class WritableSheet {
    private final String name;
    private final List<List<Cell>> columns = new ArrayList<>();

    WritableSheet(String name) { this.name = name; }

    public String getName() { return name; }
    public int getColumns() { return columns.size(); }
    public int getRows() { return columns.stream().mapToInt(List::size).max().orElse(0); }
    public void addCell(WritableCell c) throws WriteException, RowsExceededException {
        while (columns.size() <= c.getColumn()) columns.add(new ArrayList<>());
        List<Cell> q = columns.get(c.getColumn());
        while (q.size() <= c.getRow()) q.add(new Label(c.getColumn(), q.size(), ""));
        q.set(c.getRow(), c);
    }
    public Cell[] getColumn(int i) { return columns.get(i).toArray(new Cell[0]); }
    public Cell getCell(int column, int row) { return columns.get(column).get(row); }
    public void removeColumn(int i) { columns.remove(i); }
    public void setColumnView(int i, CellView v) { }
    public void setColumnView(int i, int width) { }
}
