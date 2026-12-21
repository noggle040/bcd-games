#!/usr/bin/env python3
"""Compile/test the actual patched USER32 touch implementation with Win32 ABI shims."""
from pathlib import Path
from tempfile import TemporaryDirectory
from subprocess import run

root = Path(__file__).resolve().parents[2]
# Patch was already applied by the workflow. The optional root is convenient
# for validating exact pinned sources outside a full checkout.
import sys
src = Path(sys.argv[1]) if len(sys.argv) > 1 else root
input_c = (src / "wine/dlls/user32/input.c").read_text()
start = input_c.index("/* BCD legacy touch packets:")
end = input_c.index(" * GetGestureInfo (USER32.@)", start)
body = input_c[start:input_c.rfind("/*****", start, end)]
assert "CloseTouchInputHandle" in body and "UnregisterTouchWindow" in body
harness = r'''
#include <assert.h>
#include <stdint.h>
#include <string.h>
#include <stddef.h>
#include <wchar.h>
#include <stdio.h>
typedef uint32_t DWORD, ULONG, UINT;
typedef uintptr_t ULONG_PTR, WPARAM, HWND;
typedef intptr_t LPARAM;
typedef int32_t LONG;
typedef int16_t SHORT;
typedef wchar_t WCHAR;
typedef int BOOL, SRWLOCK;
typedef void *HANDLE, *HTOUCHINPUT;
typedef struct { LONG x, y; } POINT;
typedef struct { HWND hwnd; UINT message; WPARAM wParam; LPARAM lParam; DWORD time; POINT pt; } MSG;
typedef struct {
 LONG x,y; HANDLE hSource; DWORD dwID,dwFlags,dwMask,dwTime; ULONG_PTR dwExtraInfo; DWORD cxContact,cyContact;
} TOUCHINPUT;
#define WINAPI
#define TRUE 1
#define FALSE 0
#define SRWLOCK_INIT 0
#define WM_TOUCH 0x240
#define TWF_FINETOUCH 1
#define TWF_WANTPALM 2
#define TOUCHINPUTMASKF_TIMEFROMSYSTEM 1
#define ERROR_NOT_ENOUGH_MEMORY 8
#define ERROR_INVALID_HANDLE 6
#define ERROR_INVALID_PARAMETER 87
#define ERROR_ACCESS_DENIED 5
#define ERROR_INVALID_WINDOW_HANDLE 1400
#define LOWORD(x) ((uint16_t)(uintptr_t)(x))
#define HIWORD(x) ((uint16_t)((uintptr_t)(x) >> 16))
static DWORD error, test_thread = 7;
static HANDLE property;
static DWORD GetCurrentThreadId(void) { return test_thread; }
static void SetLastError(DWORD e) { error = e; }
static void AcquireSRWLockExclusive(SRWLOCK *l) { assert(!*l); *l = 1; }
static void ReleaseSRWLockExclusive(SRWLOCK *l) { assert(*l); *l = 0; }
static HWND WIN_IsCurrentThread(HWND w) { return w == 1 ? w : 0; }
static BOOL IsWindow(HWND w) { return w == 1 || w == 2; }
static HANDLE GetPropW(HWND w, const WCHAR *name) { assert(!wcscmp(name,L"BCD_LEGACY_TOUCH")); return w==1?property:NULL; }
static BOOL SetPropW(HWND w, const WCHAR *name,HANDLE h) { assert(w==1&&!wcscmp(name,L"BCD_LEGACY_TOUCH")); property=h; return 1; }
static HANDLE RemovePropW(HWND w,const WCHAR *name) { HANDLE h=GetPropW(w,name); property=NULL; return h; }
'''
tail = r'''
static MSG touch(unsigned id, unsigned flags, short x, short y, unsigned time)
{
    MSG msg = {0};
    msg.hwnd = 1; msg.message = WM_TOUCH; msg.wParam = id | ((0xbc00u|flags)<<16);
    msg.lParam = (uint16_t)x | ((uint32_t)(uint16_t)y<<16); msg.time = time;
    return msg;
}
int main(void)
{
    MSG raw = touch(2,0x1a,-7,64,1234), peek=raw, next=raw, other=touch(3,0x0a,123,456,1235);
    MSG ordinary = {0}; ULONG flags = 0xffff;
    TOUCHINPUT info[2]; HTOUCHINPUT h, h2;
    assert(!IsTouchWindow(1,&flags) && flags==0);
    assert(RegisterTouchWindow(1,TWF_FINETOUCH|TWF_WANTPALM));
    assert(IsTouchWindow(1,&flags) && flags==3);
    assert(!RegisterTouchWindow(1,4) && error==ERROR_INVALID_PARAMETER);
    assert(!RegisterTouchWindow(2,0) && error==ERROR_ACCESS_DENIED);
    assert(!RegisterTouchWindow(3,0) && error==ERROR_INVALID_WINDOW_HANDLE);
    assert(bcd_touch_marshal_message(&ordinary,TRUE) && ordinary.wParam==0);
    assert(bcd_touch_marshal_message(&peek,FALSE) && peek.wParam==1);
    h=(HTOUCHINPUT)peek.lParam;
    assert((ULONG_PTR)h<=0x7fffffff);
    assert(bcd_touch_marshal_message(&next,FALSE) && next.lParam==peek.lParam);
    next=raw;
    assert(bcd_touch_marshal_message(&next,TRUE) && next.lParam==peek.lParam);
    assert(GetTouchInputInfo(h,2,info,sizeof(info[0])));
    assert(info[0].x==-700 && info[0].y==6400 && info[0].dwID==2 && info[0].dwFlags==0x1a);
    assert(info[0].dwTime==1234 && info[0].dwMask==1 && info[1].dwID==0);
    assert(bcd_touch_marshal_message(&other,TRUE)); h2=(HTOUCHINPUT)other.lParam;
    assert(h2!=h && GetTouchInputInfo(h2,1,info,sizeof(info[0])) && info[0].dwID==3);
    assert(CloseTouchInputHandle(h) && !CloseTouchInputHandle(h) && error==ERROR_INVALID_HANDLE);
    assert(!GetTouchInputInfo(h,1,info,sizeof(info[0])) && error==ERROR_INVALID_HANDLE);
    assert(!GetTouchInputInfo(h2,0,info,sizeof(info[0])) && error==ERROR_INVALID_PARAMETER);
    assert(!GetTouchInputInfo(h2,1,info,0) && error==ERROR_INVALID_PARAMETER);
    assert(CloseTouchInputHandle(h2));
    next=touch(2,0x11,8,9,1236); assert(bcd_touch_marshal_message(&next,TRUE));
    assert((HTOUCHINPUT)next.lParam!=h);
    assert(GetTouchInputInfo((HTOUCHINPUT)next.lParam,1,info,sizeof(info[0])) && info[0].dwFlags==0x11);
    assert(CloseTouchInputHandle((HTOUCHINPUT)next.lParam));
    next=touch(2,0x14,9,10,1237); assert(bcd_touch_marshal_message(&next,TRUE));
    assert(GetTouchInputInfo((HTOUCHINPUT)next.lParam,1,info,sizeof(info[0])) && info[0].dwFlags==0x14);
    assert(CloseTouchInputHandle((HTOUCHINPUT)next.lParam));
    HTOUCHINPUT handles[BCD_TOUCH_SLOTS];
    for (unsigned i=0; i<BCD_TOUCH_SLOTS; ++i) {
        next=touch(2,0x11,8,9,i); assert(bcd_touch_marshal_message(&next,TRUE));
        handles[i]=(HTOUCHINPUT)next.lParam;
    }
    next=touch(2,0x11,8,9,10000);
    assert(!bcd_touch_marshal_message(&next,TRUE) && error==ERROR_NOT_ENOUGH_MEMORY);
    for (unsigned i=0; i<BCD_TOUCH_SLOTS; ++i) assert(CloseTouchInputHandle(handles[i]));
    assert(UnregisterTouchWindow(1) && !IsTouchWindow(1,&flags));
    assert(!UnregisterTouchWindow(2) && error==ERROR_ACCESS_DENIED);
    puts("WM_TOUCH registration, signed coordinates, two contacts, peek, lifetime and exhaustion PASS");
    return 0;
}
'''
with TemporaryDirectory() as temp:
    c = Path(temp) / "touch.c"
    c.write_text(harness + body + tail)
    exe = Path(temp) / "touch"
    run(["cc", "-std=c11", "-Wall", "-Wextra", "-Werror", str(c), "-o", str(exe)], check=True)
    run([str(exe)], check=True)
queue = (src / "build/wineserver/queue_ios.c").read_text()
message = (src / "build/win32u-unix/message_ios.c").read_text()
win = (src / "build/wineserver/window_ios.c").read_text()
assert "if (message == WM_TOUCH) return QS_TOUCH" in queue
assert "pointer->legacy_touch = !!legacy;" in queue
assert "if (!repeated && pointer->primary" in queue
assert "else for (i = 0; i < 2" in queue
assert "if (!pointer->legacy_touch)" in queue
assert "msg->msg    = WM_TOUCH;" in queue
assert "QS_RAWINPUT | QS_POINTER | QS_TOUCH" in queue
assert "msg_data->source.device == IMDT_TOUCH" in message
assert "first <= WM_TOUCH && last >= WM_TOUCH" in message
assert "child_window_from_point( win, x, y )" in win
assert "get_property( win, atom )" in win
assert (src / "wine/dlls/user32/defwnd.c").read_text().count("CloseTouchInputHandle( (HTOUCHINPUT)lParam );") == 2
print("Legacy touch runtime wiring PASS")
