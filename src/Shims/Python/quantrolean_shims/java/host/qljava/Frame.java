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

import java.awt.Component;
import java.awt.Container;
import java.awt.Image;
import java.awt.event.WindowListener;

/** [NO-WINDOWS] a JFrame nobody sees: a panel that takes the calls of a window. A run has no screen, and a JFrame refuses to exist there. */
public class Frame extends javax.swing.JPanel {
    public static final int DO_NOTHING_ON_CLOSE = 0, HIDE_ON_CLOSE = 1, DISPOSE_ON_CLOSE = 2, EXIT_ON_CLOSE = 3;
    private String title;
    private Container content = this;

    public Frame() { this(""); }
    public Frame(String title) { this.title = title; }

    public String getTitle() { return title; }
    public void setTitle(String title) { this.title = title; }
    public Container getContentPane() { return content; }
    public void setContentPane(Container content) { this.content = content; }
    public void setDefaultCloseOperation(int operation) { }
    public void setLocationRelativeTo(Component other) { }
    public void setResizable(boolean yes) { }
    public void setAlwaysOnTop(boolean yes) { }
    public void setUndecorated(boolean yes) { }
    public void setExtendedState(int state) { }
    public void setIconImage(Image image) { }
    public void setJMenuBar(javax.swing.JMenuBar bar) { }
    public void addWindowListener(WindowListener listener) { }
    public void pack() { }
    public void toFront() { }
    public void dispose() { }
}
