/* SPDX-License-Identifier: GPL-3.0-only
 * BCD native touch diagnostic: file output, independent of GDI painting.
 */
#define _WIN32_WINNT 0x0602
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <windowsx.h>
#include <stdio.h>
#include <wchar.h>
#include <stdarg.h>

static FILE *report;
static unsigned pointer_down, pointer_move, pointer_up, mouse_down, mouse_move, mouse_up, heartbeat;
static void note(const char *fmt, ...)
{
    va_list args;
    va_start(args, fmt);
    if (report) { vfprintf(report, fmt, args); fflush(report); }
    va_end(args);
}

static FILE *open_report(void)
{
    static wchar_t path[32768];
    DWORD n = GetModuleFileNameW(NULL, path, (DWORD)(sizeof(path) / sizeof(path[0])));
    if (n && n < sizeof(path) / sizeof(path[0])) {
        wchar_t *slash = wcsrchr(path, L'\\');
        wchar_t *alt = wcsrchr(path, L'/');
        if (alt && (!slash || alt > slash)) slash = alt;
        if (slash && (size_t)(slash - path) + 1 + sizeof(L"NativeTouchResults.txt") / sizeof(wchar_t) < sizeof(path) / sizeof(wchar_t)) {
            wcscpy(slash + 1, L"NativeTouchResults.txt");
            FILE *f = _wfopen(path, L"w");
            if (f) { fputs("Report is beside the diagnostic EXE.\n", f); fflush(f); return f; }
        }
    }
    FILE *f = _wfopen(L"NativeTouchResults.txt", L"w");
    if (f) { fputs("Report is in the Windows working directory.\n", f); fflush(f); return f; }
    return NULL;
}

static void title(HWND hwnd)
{
    char text[160];
    snprintf(text, sizeof(text), "BCD Touch Test - pointer D%u M%u U%u | mouse D%u U%u",
             pointer_down, pointer_move, pointer_up, mouse_down, mouse_up);
    SetWindowTextA(hwnd, text);
}

static LRESULT CALLBACK probe(HWND hwnd, UINT msg, WPARAM wp, LPARAM lp)
{
    switch (msg) {
    case WM_CREATE:
        note("WM_CREATE: window created\n");
        SetTimer(hwnd, 1, 5000, NULL);
        break;
    case WM_SETFOCUS: note("WM_SETFOCUS\n"); break;
    case WM_KILLFOCUS: note("WM_KILLFOCUS\n"); break;
    case WM_ACTIVATE: note("WM_ACTIVATE state=%u\n", (unsigned)LOWORD(wp)); break;
    case WM_TIMER:
        if (wp == 1 && heartbeat++ < 24) {
            RECT r = {0};
            GetWindowRect(hwnd, &r);
            note("ALIVE %u: foreground=%d focus=%d visible=%d window=%ldx%ld | POINTER D=%u M=%u U=%u MOUSE D=%u M=%u U=%u\n",
                 heartbeat, GetForegroundWindow() == hwnd, GetFocus() == hwnd, IsWindowVisible(hwnd),
                 (long)(r.right-r.left), (long)(r.bottom-r.top), pointer_down, pointer_move, pointer_up,
                 mouse_down, mouse_move, mouse_up);
        }
        break;
    case WM_POINTERDOWN:
    case WM_POINTERUPDATE:
    case WM_POINTERUP: {
        UINT32 id = GET_POINTERID_WPARAM(wp);
        POINTER_INPUT_TYPE type = PT_POINTER;
        POINTER_INFO info = {0};
        BOOL type_ok = GetPointerType(id, &type);
        BOOL info_ok = GetPointerInfo(id, &info);
        unsigned count;
        if (msg == WM_POINTERDOWN) { count = ++pointer_down; }
        else if (msg == WM_POINTERUP) { count = ++pointer_up; }
        else { count = ++pointer_move; }
        if (msg != WM_POINTERUPDATE || count <= 25 || count % 100 == 0) {
            note("POINTER %s id=%lu type=%s(%u) type_ok=%d info_ok=%d x=%ld y=%ld flags=0x%lx\n",
                 msg == WM_POINTERDOWN ? "DOWN" : msg == WM_POINTERUP ? "UP" : "MOVE",
                 (unsigned long)id, type_ok && type == PT_TOUCH ? "PT_TOUCH" : "other",
                 (unsigned)type, type_ok, info_ok,
                 info_ok ? (long)info.ptPixelLocation.x : (long)GET_X_LPARAM(lp),
                 info_ok ? (long)info.ptPixelLocation.y : (long)GET_Y_LPARAM(lp),
                 (unsigned long)info.pointerFlags);
        }
        if (msg != WM_POINTERUPDATE) title(hwnd);
        break;
    }
    case WM_POINTERENTER: note("POINTER ENTER id=%u\n", (unsigned)GET_POINTERID_WPARAM(wp)); break;
    case WM_POINTERLEAVE: note("POINTER LEAVE id=%u\n", (unsigned)GET_POINTERID_WPARAM(wp)); break;
    case WM_TOUCH: note("WM_TOUCH contacts=%u\n", (unsigned)LOWORD(wp)); break;
    case WM_MOUSEMOVE:
    case WM_LBUTTONDOWN:
    case WM_LBUTTONUP: {
        unsigned count;
        if (msg == WM_LBUTTONDOWN) count = ++mouse_down;
        else if (msg == WM_LBUTTONUP) count = ++mouse_up;
        else count = ++mouse_move;
        if (msg != WM_MOUSEMOVE || count <= 10 || count % 100 == 0) {
            note("MOUSE %s x=%d y=%d extra=0x%llx\n",
                 msg == WM_LBUTTONDOWN ? "DOWN" : msg == WM_LBUTTONUP ? "UP" : "MOVE",
                 GET_X_LPARAM(lp), GET_Y_LPARAM(lp), (unsigned long long)(ULONG_PTR)GetMessageExtraInfo());
        }
        if (msg != WM_MOUSEMOVE) title(hwnd);
        break;
    }
    case WM_DESTROY:
        note("WM_DESTROY: pointer D=%u M=%u U=%u mouse D=%u M=%u U=%u\n",
             pointer_down,pointer_move,pointer_up,mouse_down,mouse_move,mouse_up);
        KillTimer(hwnd, 1);
        PostQuitMessage(0);
        return 0;
    }
    return DefWindowProcA(hwnd, msg, wp, lp);
}

int main(void)
{
    report = open_report();
    if (!report) puts("Unable to write NativeTouchResults.txt");
    note("BCD TOUCH DIAGNOSTIC - startup\n");
    HINSTANCE instance = GetModuleHandleA(NULL);
    WNDCLASSA wc = {0};
    wc.lpfnWndProc = probe;
    wc.hInstance = instance;
    wc.lpszClassName = "BCDTouchFileProbe";
    wc.hCursor = LoadCursorA(NULL, IDC_ARROW);
    wc.hbrBackground = (HBRUSH)(COLOR_WINDOW + 1);
    if (!RegisterClassA(&wc)) { note("RegisterClass failed error=%lu\n", (unsigned long)GetLastError()); return 1; }
    HWND hwnd = CreateWindowA(wc.lpszClassName, "BCD Touch Test - tap and drag two fingers",
                    WS_OVERLAPPEDWINDOW | WS_VISIBLE, CW_USEDEFAULT, CW_USEDEFAULT,
                    700, 480, NULL, NULL, instance, NULL);
    if (!hwnd) { note("CreateWindow failed error=%lu\n", (unsigned long)GetLastError()); return 1; }
    note("Window created; touch it and wait at least 5 seconds.\n");
    MSG msg;
    while (GetMessageA(&msg, NULL, 0, 0) > 0) {
        TranslateMessage(&msg);
        DispatchMessageA(&msg);
    }
    note("Exit\n");
    if (report) fclose(report);
    return 0;
}
