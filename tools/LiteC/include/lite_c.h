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
/* The types, operators and loop words of lite-C as plain C, for the preprocessor and pycparser (litec_translate.py). */
typedef double var;
typedef double *vars;
typedef char *string;
typedef int function;
typedef int BOOL;
typedef int bool;
typedef unsigned int DWORD;
typedef unsigned int uint;
typedef unsigned int ulong;
typedef unsigned short WORD;
typedef unsigned char byte;
typedef unsigned char BYTE;
typedef int HANDLE;
typedef int HWND;
typedef int COLOR;
typedef int size_t;
typedef int time_t;
typedef double DATE;
typedef long long __int64;
typedef struct TRADE TRADE;
typedef struct ASSET ASSET;
typedef struct CONTRACT CONTRACT;
typedef struct T1 T1;
typedef struct T6 T6;
typedef struct DATA DATA;
#define and &&
#define or ||
#define not !
#define true 1
#define false 0
#define TRUE 1
#define FALSE 0
#define NULL 0
#define open_trades __tl("open_trades"); __tn();
#define all_trades __tl("all_trades"); __tn();
#define last_trades __tl("last_trades"); __tn();
#define past_trades __tl("past_trades"); __tn();
#define closed_trades __tl("closed_trades"); __tn();
#define current_trades __tl("current_trades"); __tn();
#define break_trades break
#define return_trades return
#define __stdcall
#define _stdcall
#define DLLFUNC
#define API(name, library)
