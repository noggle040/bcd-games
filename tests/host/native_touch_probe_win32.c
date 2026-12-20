/* SPDX-License-Identifier: GPL-3.0-only
 * Build for Windows with MSVC: cl native_touch_probe_win32.c user32.lib
 * Or MinGW: x86_64-w64-mingw32-gcc native_touch_probe_win32.c -o native_touch_probe.exe -luser32
 * Run from a terminal inside BCD to see the contact IDs, types and positions.
 */
#define _WIN32_WINNT 0x0602
#include <windows.h>
#include <stdio.h>

static LRESULT CALLBACK probe(HWND hwnd, UINT msg, WPARAM wp, LPARAM lp)
{
    if (msg == WM_POINTERDOWN || msg == WM_POINTERUPDATE || msg == WM_POINTERUP) {
        UINT32 id = GET_POINTERID_WPARAM(wp);
        POINTER_INPUT_TYPE type = PT_POINTER;
        POINTER_INFO info = {0};
        BOOL have_type = GetPointerType(id, &type);
        BOOL have_info = GetPointerInfo(id, &info);
        printf("%s id=%lu type=%s (%u) x=%ld y=%ld flags=0x%lx info=%d\n",
               msg == WM_POINTERDOWN ? "DOWN" : msg == WM_POINTERUP ? "UP" : "MOVE",
               (unsigned long)id, have_type && type == PT_TOUCH ? "TOUCH" : "other",
               (unsigned)type, (long)info.ptPixelLocation.x, (long)info.ptPixelLocation.y,
               (unsigned long)info.pointerFlags, (int)have_info);
        fflush(stdout);
        return 0;
    }
    if (msg == WM_LBUTTONDOWN || msg == WM_LBUTTONUP) {
        printf("compat mouse %s extra=0x%llx\n", msg == WM_LBUTTONDOWN ? "DOWN" : "UP",
               (unsigned long long)GetMessageExtraInfo());
        fflush(stdout);
    }
    if (msg == WM_DESTROY) { PostQuitMessage(0); return 0; }
    return DefWindowProcA(hwnd, msg, wp, lp);
}
int main(void)
{
    HINSTANCE instance = GetModuleHandleA(NULL);
    WNDCLASSA wc = {0};
    MSG msg;
    wc.lpfnWndProc = probe;
    wc.hInstance = instance;
    wc.lpszClassName = "BCDTouchProbe";
    wc.hCursor = LoadCursorA(NULL, IDC_ARROW);
    wc.hbrBackground = (HBRUSH)(COLOR_WINDOW + 1);
    if (!RegisterClassA(&wc)) return 1;
    HWND hwnd = CreateWindowA(wc.lpszClassName, "BCD: tap, drag, and lift two fingers", WS_OVERLAPPEDWINDOW | WS_VISIBLE,
                              CW_USEDEFAULT, CW_USEDEFAULT, 700, 480, NULL, NULL, instance, NULL);
    if (!hwnd) return 1;
    puts("Touch the test window. Expect WM_POINTER contacts with type TOUCH and distinct IDs.");
    while (GetMessageA(&msg, NULL, 0, 0) > 0) {
        TranslateMessage(&msg);
        DispatchMessageA(&msg);
    }
    return 0;
}
