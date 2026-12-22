/* MIT License
Copyright (c) 2025 Quantrosoft Pte. Ltd.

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
// Ninja7Shim - the MySQL client library that NinjaTrader 7 ships and scripts log to or read from (see Script.cs).
using System;
using System.Data;

namespace MySql.Data.MySqlClient
{
   /// <summary>[NO-DATABASE] A backtest has no database server. Opening a connection fails as the client library's does on
   /// a machine without one (MySqlException, number 1042); a command on the closed connection throws
   /// InvalidOperationException. A script that catches the exception trades on without its database.</summary>
   public sealed class MySqlException : SystemException
   {
      internal MySqlException(string message, int number) : base(message) { Number = number; }
      public int Number { get; }
   }

   public sealed class MySqlConnection : IDisposable
   {
      public MySqlConnection() { }
      public MySqlConnection(string connectionString) { ConnectionString = connectionString; }
      public string ConnectionString { get; set; }
      public ConnectionState State => ConnectionState.Closed;
      public void Open() => throw new MySqlException("Unable to connect to any of the specified MySQL hosts.", 1042);
      public void Close() { }
      public void Dispose() { }
      public MySqlCommand CreateCommand() => new MySqlCommand("", this);
      public object BeginTransaction() => throw Closed();
      internal static InvalidOperationException Closed() => new InvalidOperationException("Connection must be valid and open.");
   }

   public sealed class MySqlCommand : IDisposable
   {
      public MySqlCommand() { }
      public MySqlCommand(string commandText) { CommandText = commandText; }
      public MySqlCommand(string commandText, MySqlConnection connection) { CommandText = commandText; Connection = connection; }
      public string CommandText { get; set; }
      public int CommandTimeout { get; set; }
      public CommandType CommandType { get; set; } = CommandType.Text;
      public MySqlConnection Connection { get; set; }
      public MySqlParameterCollection Parameters { get; } = new MySqlParameterCollection();
      public void Prepare() => throw MySqlConnection.Closed();
      public int ExecuteNonQuery() => throw MySqlConnection.Closed();
      public object ExecuteScalar() => throw MySqlConnection.Closed();
      public MySqlDataReader ExecuteReader() => throw MySqlConnection.Closed();
      public IAsyncResult BeginExecuteNonQuery() => throw MySqlConnection.Closed();
      public int EndExecuteNonQuery(IAsyncResult result) => throw MySqlConnection.Closed();
      public void Dispose() { }
   }

   public sealed class MySqlParameterCollection
   {
      public void AddWithValue(string name, object value) { }
      public void Clear() { }
   }

   /// <summary>Never made: a query needs an open connection.</summary>
   public sealed class MySqlDataReader : IDisposable
   {
      private MySqlDataReader() { }
      public bool HasRows => false;
      public object this[int i] => throw MySqlConnection.Closed();
      public object this[string name] => throw MySqlConnection.Closed();
      public bool Read() => false;
      public string GetString(int i) => throw MySqlConnection.Closed();
      public string GetString(string name) => throw MySqlConnection.Closed();
      public short GetInt16(int i) => throw MySqlConnection.Closed();
      public short GetInt16(string name) => throw MySqlConnection.Closed();
      public int GetInt32(int i) => throw MySqlConnection.Closed();
      public int GetInt32(string name) => throw MySqlConnection.Closed();
      public double GetDouble(int i) => throw MySqlConnection.Closed();
      public double GetDouble(string name) => throw MySqlConnection.Closed();
      public DateTime GetDateTime(int i) => throw MySqlConnection.Closed();
      public DateTime GetDateTime(string name) => throw MySqlConnection.Closed();
      public void Close() { }
      public void Dispose() { }
   }
}
