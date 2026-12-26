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
package com.dukascopy.api.indicators;

public class IndicatorResult {
    private int firstValueIndex;
    private int lastValueIndex;
    private int numberOfElements;
    public IndicatorResult() {  }
    public IndicatorResult(int firstValueIndex, int numberOfElements) { this.firstValueIndex = firstValueIndex; this.numberOfElements = numberOfElements; }
    public IndicatorResult(int firstValueIndex, int numberOfElements, int lastValueIndex) { this.firstValueIndex = firstValueIndex; this.numberOfElements = numberOfElements; this.lastValueIndex = lastValueIndex; }
    public int getFirstValueIndex() { return firstValueIndex; }
    public void setFirstValueIndex(int firstValueIndex) { this.firstValueIndex = firstValueIndex; }
    public int getLastValueIndex() { return lastValueIndex; }
    public void setLastValueIndex(int lastValueIndex) { this.lastValueIndex = lastValueIndex; }
    public int getNumberOfElements() { return numberOfElements; }
    public void setNumberOfElements(int numberOfElements) { this.numberOfElements = numberOfElements; }
}
