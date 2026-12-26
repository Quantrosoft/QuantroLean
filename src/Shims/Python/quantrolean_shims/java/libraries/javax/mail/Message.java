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
package javax.mail;

import java.util.Date;

public abstract class Message {
    public enum RecipientType { TO, CC, BCC }

    public void setFrom(Address a) throws MessagingException { }
    public void setReplyTo(Address[] a) throws MessagingException { }
    public void setRecipient(RecipientType t, Address a) throws MessagingException { }
    public void setRecipients(RecipientType t, Address[] a) throws MessagingException { }
    public void addRecipient(RecipientType t, Address a) throws MessagingException { }
    public void addRecipients(RecipientType t, Address[] a) throws MessagingException { }
    public Address[] getAllRecipients() throws MessagingException { return new Address[0]; }
    public void setSubject(String s) throws MessagingException { }
    public void setSubject(String s, String charset) throws MessagingException { }
    public void setSentDate(Date d) throws MessagingException { }
    public void setHeader(String k, String v) throws MessagingException { }
    public void addHeader(String k, String v) throws MessagingException { }
    public void setText(String s) throws MessagingException { }
    public void setText(String s, String charset) throws MessagingException { }
    public void setText(String s, String charset, String kind) throws MessagingException { }
    public void setContent(Object o, String type) throws MessagingException { }
    public void setContent(Multipart m) throws MessagingException { }
    public void saveChanges() throws MessagingException { }
}
