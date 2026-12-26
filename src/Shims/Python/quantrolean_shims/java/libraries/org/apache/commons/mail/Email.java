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
package org.apache.commons.mail;

/** A mail nobody gets. */
public class Email {
    public void setHostName(String s) { }
    public void setSmtpPort(int n) { }
    public void setSslSmtpPort(String s) { }
    public void setAuthenticator(DefaultAuthenticator a) { }
    public void setAuthentication(String user, String password) { }
    public Email setSSLOnConnect(boolean b) { return this; }
    public Email setStartTLSEnabled(boolean b) { return this; }
    public Email setFrom(String s) throws EmailException { return this; }
    public Email setFrom(String s, String name) throws EmailException { return this; }
    public Email setSubject(String s) { return this; }
    public Email setMsg(String s) throws EmailException { return this; }
    public Email addTo(String... s) throws EmailException { return this; }
    public void setSocketConnectionTimeout(int ms) { }
    public void setSocketTimeout(int ms) { }
    public void setCharset(String s) { }
    public void setDebug(boolean b) { }
    public String send() throws EmailException { return ""; }
}
