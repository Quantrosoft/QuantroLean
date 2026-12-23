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
using System;
using System.Collections.Generic;
using System.Net;
using System.Net.Http;
using System.Net.Mail;
using System.Net.Sockets;
using System.Net.WebSockets;
using System.Threading;
using System.Threading.Tasks;

#pragma warning disable SYSLIB0014 // the request classes of the .NET Framework: what the strategies were written for

namespace QuantroLean.Sandbox.Net
{
   /// <summary>[OFFLINE-NET] The network classes a strategy of the corpus uses, on a computer without a network: every
   /// connection, request and name lookup fails at once with the exception .NET raises there, a listener opens and nobody
   /// ever calls. Nothing here opens a socket. A strategy that only reports its trades (a chat message, a web hook) runs as
   /// it does when the message does not go out; one that takes its signals from the network never gets one.</summary>
   internal static class Offline
   {
      private static int s_count;
      /// <summary>Attempts to reach the network during the run.</summary>
      public static int Count => s_count;
      private static void Note()
      {
         if (Interlocked.Increment(ref s_count) == 1)
            Console.WriteLine("[OFFLINE-NET] the strategy asked for the network: the run has none, every request fails");
      }
      public static SocketException Socket() { Note(); return new SocketException((int)SocketError.NetworkUnreachable); }
      public static SocketException Lookup() { Note(); return new SocketException((int)SocketError.HostNotFound); }
      public static WebException Web() { Note(); return new WebException("No network in the run.", null, WebExceptionStatus.NameResolutionFailure, null); }
      public static HttpRequestException Http() { Note(); return new HttpRequestException("No network in the run."); }

      /// <summary>A call that waits for somebody to connect or send: nobody does. The thread ends with the process.</summary>
      public static void WaitForNobody()
      {
         Note();
         if (!Thread.CurrentThread.IsBackground && Thread.CurrentThread.ManagedThreadId != 1)
            Thread.CurrentThread.IsBackground = true;
         Thread.Sleep(Timeout.Infinite);
      }
      public static Task<T> Never<T>(CancellationToken token = default)
      {
         Note();
         var never = new TaskCompletionSource<T>();
         if (token.CanBeCanceled)
            token.Register(() => never.TrySetCanceled(token));
         return never.Task;
      }
      public static Task Failed(Exception error) => Task.FromException(error);

      /// <summary>What a Begin call that never completes returns.</summary>
      public sealed class Pending : IAsyncResult
      {
         public Pending(object state) { AsyncState = state; }
         public object AsyncState { get; }
         public WaitHandle AsyncWaitHandle { get; } = new ManualResetEvent(false);
         public bool CompletedSynchronously => false;
         public bool IsCompleted => false;
      }

      /// <summary>A Begin call that fails: complete, and its End call throws.</summary>
      public static IAsyncResult BeginFailed(AsyncCallback callback, object state)
      {
         var done = new Done(state);
         if (callback != null)
            ThreadPool.QueueUserWorkItem(_ => { try { callback(done); } catch (Exception e) when (e is SocketException || e is WebException || e is ObjectDisposedException) { } });
         return done;
      }
      private sealed class Done : IAsyncResult
      {
         public Done(object state) { AsyncState = state; }
         public object AsyncState { get; }
         public WaitHandle AsyncWaitHandle { get; } = new ManualResetEvent(true);
         public bool CompletedSynchronously => false;
         public bool IsCompleted => true;
      }
   }

   public class HttpClient : System.Net.Http.HttpClient
   {
      private sealed class NoNetwork : HttpMessageHandler
      {
         protected override Task<HttpResponseMessage> SendAsync(HttpRequestMessage request, CancellationToken cancellationToken) =>
            Task.FromException<HttpResponseMessage>(Offline.Http());
         protected override HttpResponseMessage Send(HttpRequestMessage request, CancellationToken cancellationToken) => throw Offline.Http();
      }
      public HttpClient() : base(new NoNetwork()) { }
      public HttpClient(HttpMessageHandler handler) : base(new NoNetwork()) { }
      public HttpClient(HttpMessageHandler handler, bool disposeHandler) : base(new NoNetwork()) { }
   }

   public class WebClient : System.Net.WebClient
   {
      protected override System.Net.WebRequest GetWebRequest(Uri address) => throw Offline.Web();
   }

   /// <summary>WebRequest.Create gives a request that takes every setting and fails when it is sent.</summary>
   public abstract class WebRequest : System.Net.WebRequest
   {
      public new static WebRequest Create(string requestUriString) => new HttpWebRequest(new Uri(requestUriString));
      public new static WebRequest Create(Uri requestUri) => new HttpWebRequest(requestUri);
      public new static WebRequest CreateDefault(Uri requestUri) => new HttpWebRequest(requestUri);
      public new static HttpWebRequest CreateHttp(string requestUriString) => new HttpWebRequest(new Uri(requestUriString));
      public new static HttpWebRequest CreateHttp(Uri requestUri) => new HttpWebRequest(requestUri);
      public new static IWebProxy DefaultWebProxy { get; set; }
      public new static IWebProxy GetSystemWebProxy() => null;
   }

   public class HttpWebRequest : WebRequest
   {
      internal HttpWebRequest(Uri uri) { RequestUri = uri; Address = uri; }
      public override Uri RequestUri { get; }
      public Uri Address { get; }
      public override string Method { get; set; } = "GET";
      public override string ContentType { get; set; }
      public override long ContentLength { get; set; } = -1;
      public override WebHeaderCollection Headers { get; set; } = new WebHeaderCollection();
      public override IWebProxy Proxy { get; set; }
      public override ICredentials Credentials { get; set; }
      public override bool UseDefaultCredentials { get; set; }
      public override bool PreAuthenticate { get; set; }
      public override string ConnectionGroupName { get; set; }
      public override System.Net.Cache.RequestCachePolicy CachePolicy { get; set; }
      public override int Timeout { get; set; } = 100000;
      public int ReadWriteTimeout { get; set; } = 300000;
      public int ContinueTimeout { get; set; } = 350;
      public string Accept { get; set; }
      public string UserAgent { get; set; }
      public string Referer { get; set; }
      public string Host { get; set; }
      public string Expect { get; set; }
      public string Connection { get; set; }
      public string TransferEncoding { get; set; }
      public string MediaType { get; set; }
      public bool KeepAlive { get; set; } = true;
      public bool Pipelined { get; set; } = true;
      public bool SendChunked { get; set; }
      public bool AllowAutoRedirect { get; set; } = true;
      public bool AllowWriteStreamBuffering { get; set; } = true;
      public bool AllowReadStreamBuffering { get; set; }
      public bool UnsafeAuthenticatedConnectionSharing { get; set; }
      public int MaximumAutomaticRedirections { get; set; } = 50;
      public int MaximumResponseHeadersLength { get; set; } = 64;
      public DateTime Date { get; set; }
      public DateTime IfModifiedSince { get; set; }
      public Version ProtocolVersion { get; set; } = HttpVersion.Version11;
      public CookieContainer CookieContainer { get; set; }
      public DecompressionMethods AutomaticDecompression { get; set; }
      public System.Security.Cryptography.X509Certificates.X509CertificateCollection ClientCertificates { get; set; } =
         new System.Security.Cryptography.X509Certificates.X509CertificateCollection();
      public System.Net.Security.RemoteCertificateValidationCallback ServerCertificateValidationCallback { get; set; }
      public bool HaveResponse => false;
      public void AddRange(int range) { }
      public void AddRange(int from, int to) { }
      public void AddRange(long range) { }
      public void AddRange(long from, long to) { }
      public override void Abort() { }
      public override System.IO.Stream GetRequestStream() => throw Offline.Web();
      public override Task<System.IO.Stream> GetRequestStreamAsync() => Task.FromException<System.IO.Stream>(Offline.Web());
      public override WebResponse GetResponse() => throw Offline.Web();
      public override Task<WebResponse> GetResponseAsync() => Task.FromException<WebResponse>(Offline.Web());
      public override IAsyncResult BeginGetRequestStream(AsyncCallback callback, object state) => Offline.BeginFailed(callback, state);
      public override System.IO.Stream EndGetRequestStream(IAsyncResult asyncResult) => throw Offline.Web();
      public override IAsyncResult BeginGetResponse(AsyncCallback callback, object state) => Offline.BeginFailed(callback, state);
      public override WebResponse EndGetResponse(IAsyncResult asyncResult) => throw Offline.Web();
   }

   public static class Dns
   {
      public static string GetHostName() => "localhost";
      public static IPHostEntry GetHostEntry(string hostNameOrAddress) => Local(hostNameOrAddress) ?? throw Offline.Lookup();
      public static IPHostEntry GetHostEntry(IPAddress address) => IPAddress.IsLoopback(address) ? Local("localhost") : throw Offline.Lookup();
      public static IPHostEntry GetHostByName(string hostName) => GetHostEntry(hostName);
      public static IPHostEntry Resolve(string hostName) => GetHostEntry(hostName);
      public static IPAddress[] GetHostAddresses(string hostNameOrAddress) => GetHostEntry(hostNameOrAddress).AddressList;
      public static Task<IPHostEntry> GetHostEntryAsync(string hostNameOrAddress) => Local(hostNameOrAddress) is { } own ? Task.FromResult(own) : Task.FromException<IPHostEntry>(Offline.Lookup());
      public static Task<IPAddress[]> GetHostAddressesAsync(string hostNameOrAddress) =>
         Local(hostNameOrAddress) is { } own ? Task.FromResult(own.AddressList) : Task.FromException<IPAddress[]>(Offline.Lookup());
      // the computer itself, and an address that is written out, need no lookup
      private static IPHostEntry Local(string name)
      {
         if (string.IsNullOrEmpty(name) || name.Equals("localhost", StringComparison.OrdinalIgnoreCase))
            return new IPHostEntry { HostName = "localhost", AddressList = new[] { IPAddress.Loopback }, Aliases = Array.Empty<string>() };
         return IPAddress.TryParse(name, out var address)
            ? new IPHostEntry { HostName = name, AddressList = new[] { address }, Aliases = Array.Empty<string>() } : null;
      }
   }

   /// <summary>A socket that never connects and hears nothing; a datagram is sent into nowhere, as UDP does.</summary>
   public class Socket : IDisposable
   {
      public Socket(AddressFamily addressFamily, SocketType socketType, ProtocolType protocolType)
      {
         AddressFamily = addressFamily; SocketType = socketType; ProtocolType = protocolType;
      }
      public Socket(SocketType socketType, ProtocolType protocolType) : this(AddressFamily.InterNetworkV6, socketType, protocolType) { }
      public AddressFamily AddressFamily { get; }
      public SocketType SocketType { get; }
      public ProtocolType ProtocolType { get; }
      public bool Connected => false;
      public bool IsBound => LocalEndPoint != null;
      public int Available => 0;
      public bool Blocking { get; set; } = true;
      public bool NoDelay { get; set; }
      public bool DualMode { get; set; }
      public bool EnableBroadcast { get; set; }
      public bool ExclusiveAddressUse { get; set; }
      public int ReceiveBufferSize { get; set; } = 65536;
      public int SendBufferSize { get; set; } = 65536;
      public int ReceiveTimeout { get; set; }
      public int SendTimeout { get; set; }
      public short Ttl { get; set; } = 128;
      public LingerOption LingerState { get; set; }
      public EndPoint LocalEndPoint { get; private set; }
      public EndPoint RemoteEndPoint => null;
      public void Bind(EndPoint localEP) { LocalEndPoint = localEP; }
      public void Listen() { }
      public void Listen(int backlog) { }
      public Socket Accept() { Offline.WaitForNobody(); return null; }
      public Task<Socket> AcceptAsync() => Offline.Never<Socket>();
      public IAsyncResult BeginAccept(AsyncCallback callback, object state) => new Offline.Pending(state);
      public Socket EndAccept(IAsyncResult asyncResult) => throw Offline.Socket();
      public void Connect(EndPoint remoteEP) => throw Offline.Socket();
      public void Connect(IPAddress address, int port) => throw Offline.Socket();
      public void Connect(IPAddress[] addresses, int port) => throw Offline.Socket();
      public void Connect(string host, int port) => throw Offline.Socket();
      public Task ConnectAsync(EndPoint remoteEP) => Offline.Failed(Offline.Socket());
      public Task ConnectAsync(IPAddress address, int port) => Offline.Failed(Offline.Socket());
      public Task ConnectAsync(string host, int port) => Offline.Failed(Offline.Socket());
      public IAsyncResult BeginConnect(EndPoint remoteEP, AsyncCallback callback, object state) => Offline.BeginFailed(callback, state);
      public IAsyncResult BeginConnect(string host, int port, AsyncCallback callback, object state) => Offline.BeginFailed(callback, state);
      public IAsyncResult BeginConnect(IPAddress address, int port, AsyncCallback callback, object state) => Offline.BeginFailed(callback, state);
      public void EndConnect(IAsyncResult asyncResult) => throw Offline.Socket();
      public int Send(byte[] buffer) => throw Offline.Socket();
      public int Send(byte[] buffer, SocketFlags socketFlags) => throw Offline.Socket();
      public int Send(byte[] buffer, int size, SocketFlags socketFlags) => throw Offline.Socket();
      public int Send(byte[] buffer, int offset, int size, SocketFlags socketFlags) => throw Offline.Socket();
      public IAsyncResult BeginSend(byte[] buffer, int offset, int size, SocketFlags socketFlags, AsyncCallback callback, object state) => Offline.BeginFailed(callback, state);
      public int EndSend(IAsyncResult asyncResult) => throw Offline.Socket();
      public int SendTo(byte[] buffer, EndPoint remoteEP) => buffer.Length;
      public int SendTo(byte[] buffer, SocketFlags socketFlags, EndPoint remoteEP) => buffer.Length;
      public int SendTo(byte[] buffer, int size, SocketFlags socketFlags, EndPoint remoteEP) => size;
      public int SendTo(byte[] buffer, int offset, int size, SocketFlags socketFlags, EndPoint remoteEP) => size;
      public int Receive(byte[] buffer) => throw Offline.Socket();
      public int Receive(byte[] buffer, SocketFlags socketFlags) => throw Offline.Socket();
      public int Receive(byte[] buffer, int size, SocketFlags socketFlags) => throw Offline.Socket();
      public int Receive(byte[] buffer, int offset, int size, SocketFlags socketFlags) => throw Offline.Socket();
      public int ReceiveFrom(byte[] buffer, ref EndPoint remoteEP) { Offline.WaitForNobody(); return 0; }
      public IAsyncResult BeginReceive(byte[] buffer, int offset, int size, SocketFlags socketFlags, AsyncCallback callback, object state) => new Offline.Pending(state);
      public int EndReceive(IAsyncResult asyncResult) => throw Offline.Socket();
      public bool Poll(int microSeconds, SelectMode mode) => false;
      public void SetSocketOption(SocketOptionLevel optionLevel, SocketOptionName optionName, int optionValue) { }
      public void SetSocketOption(SocketOptionLevel optionLevel, SocketOptionName optionName, bool optionValue) { }
      public void SetSocketOption(SocketOptionLevel optionLevel, SocketOptionName optionName, byte[] optionValue) { }
      public void SetSocketOption(SocketOptionLevel optionLevel, SocketOptionName optionName, object optionValue) { }
      public void Shutdown(SocketShutdown how) { }
      public void Disconnect(bool reuseSocket) { }
      public void Close() { }
      public void Close(int timeout) { }
      public void Dispose() { }
   }

   public class TcpClient : IDisposable
   {
      public TcpClient() { }
      public TcpClient(AddressFamily family) { }
      public TcpClient(IPEndPoint localEP) { }
      public TcpClient(string hostname, int port) => throw Offline.Socket();
      public Socket Client { get; set; } = new Socket(AddressFamily.InterNetwork, SocketType.Stream, ProtocolType.Tcp);
      public bool Connected => false;
      public int Available => 0;
      public bool NoDelay { get; set; }
      public bool ExclusiveAddressUse { get; set; }
      public int ReceiveBufferSize { get; set; } = 65536;
      public int SendBufferSize { get; set; } = 65536;
      public int ReceiveTimeout { get; set; }
      public int SendTimeout { get; set; }
      public LingerOption LingerState { get; set; }
      public void Connect(string hostname, int port) => throw Offline.Socket();
      public void Connect(IPAddress address, int port) => throw Offline.Socket();
      public void Connect(IPAddress[] ipAddresses, int port) => throw Offline.Socket();
      public void Connect(IPEndPoint remoteEP) => throw Offline.Socket();
      public Task ConnectAsync(string host, int port) => Offline.Failed(Offline.Socket());
      public Task ConnectAsync(IPAddress address, int port) => Offline.Failed(Offline.Socket());
      public Task ConnectAsync(IPEndPoint remoteEP) => Offline.Failed(Offline.Socket());
      public ValueTask ConnectAsync(string host, int port, CancellationToken cancellationToken) => new ValueTask(Offline.Failed(Offline.Socket()));
      public ValueTask ConnectAsync(IPAddress address, int port, CancellationToken cancellationToken) => new ValueTask(Offline.Failed(Offline.Socket()));
      public IAsyncResult BeginConnect(string host, int port, AsyncCallback requestCallback, object state) => Offline.BeginFailed(requestCallback, state);
      public IAsyncResult BeginConnect(IPAddress address, int port, AsyncCallback requestCallback, object state) => Offline.BeginFailed(requestCallback, state);
      public void EndConnect(IAsyncResult asyncResult) => throw Offline.Socket();
      public NetworkStream GetStream() => throw new InvalidOperationException("The operation is not allowed on non-connected sockets.");
      public void Close() { }
      public void Dispose() { }
   }

   public class TcpListener
   {
      public TcpListener(int port) { LocalEndpoint = new IPEndPoint(IPAddress.Any, port); }
      public TcpListener(IPAddress localaddr, int port) { LocalEndpoint = new IPEndPoint(localaddr, port); }
      public TcpListener(IPEndPoint localEP) { LocalEndpoint = localEP; }
      public static TcpListener Create(int port) => new TcpListener(port);
      public EndPoint LocalEndpoint { get; }
      public Socket Server { get; } = new Socket(AddressFamily.InterNetwork, SocketType.Stream, ProtocolType.Tcp);
      public bool ExclusiveAddressUse { get; set; }
      public void Start() { }
      public void Start(int backlog) { }
      public void Stop() { }
      public bool Pending() => false;
      public TcpClient AcceptTcpClient() { Offline.WaitForNobody(); return null; }
      public Socket AcceptSocket() { Offline.WaitForNobody(); return null; }
      public Task<TcpClient> AcceptTcpClientAsync() => Offline.Never<TcpClient>();
      public ValueTask<TcpClient> AcceptTcpClientAsync(CancellationToken cancellationToken) => new ValueTask<TcpClient>(Offline.Never<TcpClient>(cancellationToken));
      public Task<Socket> AcceptSocketAsync() => Offline.Never<Socket>();
      public IAsyncResult BeginAcceptTcpClient(AsyncCallback callback, object state) => new Offline.Pending(state);
      public TcpClient EndAcceptTcpClient(IAsyncResult asyncResult) => throw Offline.Socket();
      public IAsyncResult BeginAcceptSocket(AsyncCallback callback, object state) => new Offline.Pending(state);
      public Socket EndAcceptSocket(IAsyncResult asyncResult) => throw Offline.Socket();
   }

   public class UdpClient : IDisposable
   {
      public UdpClient() { }
      public UdpClient(int port) { }
      public UdpClient(AddressFamily family) { }
      public UdpClient(IPEndPoint localEP) { }
      public UdpClient(string hostname, int port) { }
      public Socket Client { get; set; } = new Socket(AddressFamily.InterNetwork, SocketType.Dgram, ProtocolType.Udp);
      public int Available => 0;
      public bool EnableBroadcast { get; set; }
      public bool ExclusiveAddressUse { get; set; }
      public bool MulticastLoopback { get; set; }
      public bool DontFragment { get; set; }
      public short Ttl { get; set; } = 128;
      public void Connect(string hostname, int port) { }
      public void Connect(IPAddress addr, int port) { }
      public void Connect(IPEndPoint endPoint) { }
      public int Send(byte[] dgram, int bytes) => bytes;
      public int Send(byte[] dgram, int bytes, IPEndPoint endPoint) => bytes;
      public int Send(byte[] dgram, int bytes, string hostname, int port) => bytes;
      public Task<int> SendAsync(byte[] datagram, int bytes) => Task.FromResult(bytes);
      public Task<int> SendAsync(byte[] datagram, int bytes, IPEndPoint endPoint) => Task.FromResult(bytes);
      public Task<int> SendAsync(byte[] datagram, int bytes, string hostname, int port) => Task.FromResult(bytes);
      public byte[] Receive(ref IPEndPoint remoteEP) { Offline.WaitForNobody(); return null; }
      public Task<UdpReceiveResult> ReceiveAsync() => Offline.Never<UdpReceiveResult>();
      public IAsyncResult BeginReceive(AsyncCallback requestCallback, object state) => new Offline.Pending(state);
      public byte[] EndReceive(IAsyncResult asyncResult, ref IPEndPoint remoteEP) => throw Offline.Socket();
      public void JoinMulticastGroup(IPAddress multicastAddr) { }
      public void DropMulticastGroup(IPAddress multicastAddr) { }
      public void Close() { }
      public void Dispose() { }
   }

   /// <summary>A web server of the strategy: it opens, and no request ever comes.</summary>
   public sealed class HttpListener : IDisposable
   {
      public static bool IsSupported => true;
      public ICollection<string> Prefixes { get; } = new List<string>();
      public bool IsListening { get; private set; }
      public bool IgnoreWriteExceptions { get; set; }
      public string Realm { get; set; }
      public AuthenticationSchemes AuthenticationSchemes { get; set; } = AuthenticationSchemes.Anonymous;
      public void Start() { IsListening = true; }
      public void Stop() { IsListening = false; }
      public void Abort() { IsListening = false; }
      public void Close() { IsListening = false; }
      public void Dispose() { IsListening = false; }
      public HttpListenerContext GetContext() { Offline.WaitForNobody(); return null; }
      public Task<HttpListenerContext> GetContextAsync() => Offline.Never<HttpListenerContext>();
      public IAsyncResult BeginGetContext(AsyncCallback callback, object state) => new Offline.Pending(state);
      public HttpListenerContext EndGetContext(IAsyncResult asyncResult) => throw Offline.Socket();
   }

   /// <summary>A web socket that never connects.</summary>
   public sealed class ClientWebSocket : WebSocket
   {
      public sealed class Settings
      {
         public TimeSpan KeepAliveInterval { get; set; } = TimeSpan.FromSeconds(30);
         public ICredentials Credentials { get; set; }
         public IWebProxy Proxy { get; set; }
         public CookieContainer Cookies { get; set; }
         public bool UseDefaultCredentials { get; set; }
         public System.Net.Security.RemoteCertificateValidationCallback RemoteCertificateValidationCallback { get; set; }
         public void SetRequestHeader(string headerName, string headerValue) { }
         public void AddSubProtocol(string subProtocol) { }
         public void SetBuffer(int receiveBufferSize, int sendBufferSize) { }
      }
      private WebSocketState _state = WebSocketState.None;
      public Settings Options { get; } = new Settings();
      public override WebSocketCloseStatus? CloseStatus => null;
      public override string CloseStatusDescription => null;
      public override WebSocketState State => _state;
      public override string SubProtocol => null;
      private static WebSocketException Fault() => new WebSocketException(WebSocketError.Faulted, "Unable to connect to the remote server", Offline.Socket());
      private static InvalidOperationException NotConnected() => new InvalidOperationException("The WebSocket is not connected.");
      public Task ConnectAsync(Uri uri, CancellationToken cancellationToken) { _state = WebSocketState.Closed; return Offline.Failed(Fault()); }
      public override void Abort() { _state = WebSocketState.Closed; }
      public override Task CloseAsync(WebSocketCloseStatus closeStatus, string statusDescription, CancellationToken cancellationToken) => Offline.Failed(NotConnected());
      public override Task CloseOutputAsync(WebSocketCloseStatus closeStatus, string statusDescription, CancellationToken cancellationToken) => Offline.Failed(NotConnected());
      public override void Dispose() { _state = WebSocketState.Closed; }
      public override Task<WebSocketReceiveResult> ReceiveAsync(ArraySegment<byte> buffer, CancellationToken cancellationToken) =>
         Task.FromException<WebSocketReceiveResult>(NotConnected());
      public override Task SendAsync(ArraySegment<byte> buffer, WebSocketMessageType messageType, bool endOfMessage, CancellationToken cancellationToken) =>
         Offline.Failed(NotConnected());
   }

   public class SmtpClient : IDisposable
   {
      public SmtpClient() { }
      public SmtpClient(string host) { Host = host; }
      public SmtpClient(string host, int port) { Host = host; Port = port; }
      public string Host { get; set; }
      public int Port { get; set; } = 25;
      public int Timeout { get; set; } = 100000;
      public bool EnableSsl { get; set; }
      public bool UseDefaultCredentials { get; set; }
      public ICredentialsByHost Credentials { get; set; }
      public SmtpDeliveryMethod DeliveryMethod { get; set; }
      public SmtpDeliveryFormat DeliveryFormat { get; set; }
      public string TargetName { get; set; }
      public event SendCompletedEventHandler SendCompleted;
      private static SmtpException Fault() => new SmtpException("Failure sending mail.", Offline.Web());
      public void Send(MailMessage message) => throw Fault();
      public void Send(string from, string recipients, string subject, string body) => throw Fault();
      public void SendAsync(MailMessage message, object userToken) =>
         SendCompleted?.Invoke(this, new System.ComponentModel.AsyncCompletedEventArgs(Fault(), false, userToken));
      public void SendAsyncCancel() { }
      public Task SendMailAsync(MailMessage message) => Offline.Failed(Fault());
      public Task SendMailAsync(string from, string recipients, string subject, string body) => Offline.Failed(Fault());
      public void Dispose() { }
   }
}
