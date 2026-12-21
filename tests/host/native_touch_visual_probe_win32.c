/* SPDX-License-Identifier: GPL-3.0-only
 * Standalone visual diagnostic for the experimental BCD Windows pointer path.
 * No file, network or game interaction. Draws all observations in its own window.
 */
#define WIN32_LEAN_AND_MEAN
#define _WIN32_WINNT 0x0602
#include <windows.h>
#include <windowsx.h>
#include <stdio.h>

static unsigned int downs, moves, ups, mouse_downs, mouse_ups, mouse_moves;
static unsigned int last_id, last_type, maximum_contacts;
static BOOL have_type, have_info;
static BOOL held[65536];
static unsigned int active_contacts;
static int last_x, last_y;
static DWORD last_flags;
static ULONG_PTR mouse_extra;
static const char *last_pointer = "None";
static const char *last_mouse = "None";

static void draw_line(HDC dc, RECT *row, int height, COLORREF color, const char *line)
{
    RECT r = *row;
    r.bottom = r.top + height;
    SetTextColor(dc, color);
    DrawTextA(dc, line, -1, &r, DT_LEFT | DT_VCENTER | DT_SINGLELINE | DT_NOPREFIX);
    row->top += height;
}

static LRESULT CALLBACK probe_window(HWND hwnd, UINT msg, WPARAM wp, LPARAM lp)
{
    switch (msg) {
        case WM_POINTERDOWN:
        case WM_POINTERUPDATE:
        case WM_POINTERUP: {
            UINT32 id = GET_POINTERID_WPARAM(wp);
            POINTER_INPUT_TYPE type = PT_POINTER;
            POINTER_INFO info = {0};
            have_type = GetPointerType(id, &type);
            have_info = GetPointerInfo(id, &info);
            last_id = id;
            last_type = (unsigned int)type;
            last_x = have_info ? info.ptPixelLocation.x : GET_X_LPARAM(lp);
            last_y = have_info ? info.ptPixelLocation.y : GET_Y_LPARAM(lp);
            last_flags = have_info ? info.pointerFlags : 0;
            if (msg == WM_POINTERDOWN) {
                ++downs;
                last_pointer = "DOWN";
                if (!held[id]) { held[id] = TRUE; ++active_contacts; }
                if (active_contacts > maximum_contacts) maximum_contacts = active_contacts;
            } else if (msg == WM_POINTERUP) {
                ++ups;
                last_pointer = "UP";
                if (held[id]) { held[id] = FALSE; --active_contacts; }
            } else {
                ++moves;
                last_pointer = "MOVE";
            }
            InvalidateRect(hwnd, NULL, FALSE);
            /* Allow the default window procedure to perform normal pointer/mouse promotion. */
            return DefWindowProcA(hwnd, msg, wp, lp);
        }
        case WM_MOUSEMOVE:
        case WM_LBUTTONDOWN:
        case WM_LBUTTONUP:
            if (msg == WM_MOUSEMOVE) { ++mouse_moves; last_mouse = "MOVE"; }
            if (msg == WM_LBUTTONDOWN) { ++mouse_downs; last_mouse = "DOWN"; }
            if (msg == WM_LBUTTONUP) { ++mouse_ups; last_mouse = "UP"; }
            mouse_extra = (ULONG_PTR)GetMessageExtraInfo();
            InvalidateRect(hwnd, NULL, FALSE);
            return 0;
        case WM_ERASEBKGND:
            return 1; /* The paint handler fills the entire client area. */
        case WM_PAINT: {
            PAINTSTRUCT ps;
            HDC dc = BeginPaint(hwnd, &ps);
            RECT client;
            GetClientRect(hwnd, &client);
            FillRect(dc, &client, (HBRUSH)GetStockObject(WHITE_BRUSH));
            int h = (client.bottom - client.top) / 12;
            if (h < 20) h = 20;
            if (h > 58) h = 58;
            const COLORREF black = RGB(20, 30, 45);
            const COLORREF green = RGB(0, 125, 70);
            const COLORREF gray = RGB(70, 80, 95);
            HFONT font = CreateFontA(-h * 3 / 5, 0, 0, 0, FW_NORMAL, FALSE, FALSE, FALSE,
                DEFAULT_CHARSET, OUT_DEFAULT_PRECIS, CLIP_DEFAULT_PRECIS,
                DEFAULT_QUALITY, DEFAULT_PITCH | FF_SWISS, "Segoe UI");
            HGDIOBJ old = font ? SelectObject(dc, font) : NULL;
            SetBkMode(dc, TRANSPARENT);
            RECT row = {24, 12, client.right - 24, 0};
            char line[256];
            draw_line(dc, &row, h, black, "BCD NATIVE TOUCH TEST");
            draw_line(dc, &row, h, gray, "Tap, drag, then try two fingers on this white area.");
            draw_line(dc, &row, h, downs ? green : black,
                downs ? "Windows pointer events detected!" : "Waiting for Windows pointer events...");
            snprintf(line, sizeof(line), "Pointer:  down %u   move %u   up %u", downs, moves, ups);
            draw_line(dc, &row, h, black, line);
            snprintf(line, sizeof(line), "Last pointer: %s   ID %u", last_pointer, last_id);
            draw_line(dc, &row, h, black, line);
            snprintf(line, sizeof(line), "GetPointerType: %s (%u)",
                !have_type ? "not available" : last_type == PT_TOUCH ? "PT_TOUCH" :
                last_type == PT_MOUSE ? "PT_MOUSE" : last_type == PT_PEN ? "PT_PEN" : "other", last_type);
            draw_line(dc, &row, h, have_type && last_type == PT_TOUCH ? green : black, line);
            snprintf(line, sizeof(line), "GetPointerInfo: %s   X %d   Y %d   flags 0x%lx",
                have_info ? "OK" : "not available", last_x, last_y, (unsigned long)last_flags);
            draw_line(dc, &row, h, black, line);
            snprintf(line, sizeof(line), "Active contacts: %u   Peak: %u", active_contacts, maximum_contacts);
            draw_line(dc, &row, h, black, line);
            snprintf(line, sizeof(line), "Mouse: down %u   move %u   up %u", mouse_downs, mouse_moves, mouse_ups);
            draw_line(dc, &row, h, gray, line);
            snprintf(line, sizeof(line), "Last mouse: %s   extra 0x%llx", last_mouse,
                (unsigned long long)mouse_extra);
            draw_line(dc, &row, h, gray, line);
            if (font) { SelectObject(dc, old); DeleteObject(font); }
            EndPaint(hwnd, &ps);
            return 0;
        }
        case WM_DESTROY:
            PostQuitMessage(0);
            return 0;
    }
    return DefWindowProcA(hwnd, msg, wp, lp);
}

int WINAPI WinMain(HINSTANCE instance, HINSTANCE previous, LPSTR command, int show)
{
    (void)previous; (void)command; (void)show;
    WNDCLASSA wc = {0};
    wc.lpfnWndProc = probe_window;
    wc.hInstance = instance;
    wc.lpszClassName = "BCDNativeTouchVisualProbe";
    wc.hCursor = LoadCursorA(NULL, IDC_ARROW);
    if (!RegisterClassA(&wc)) return 1;
    HWND hwnd = CreateWindowA(wc.lpszClassName, "BCD Native Touch Test", WS_OVERLAPPEDWINDOW,
                              CW_USEDEFAULT, CW_USEDEFAULT, 1000, 700, NULL, NULL, instance, NULL);
    if (!hwnd) return 1;
    ShowWindow(hwnd, SW_MAXIMIZE);
    UpdateWindow(hwnd);
    MSG msg;
    while (GetMessageA(&msg, NULL, 0, 0) > 0) {
        TranslateMessage(&msg);
        DispatchMessageA(&msg);
    }
    return 0;
}
