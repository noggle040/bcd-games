#!/usr/bin/env python3
"""BCD compatibility test: SDL 2.0.10 Win32 WM_POINTER -> SDL finger events.
Original SDL is zlib-licensed. This is an altered source version, not upstream SDL.
"""
from pathlib import Path
import sys

root = Path(sys.argv[1])
def replace(path, old, new):
    p = root / path
    s = p.read_text(encoding="utf-8-sig")
    assert s.count(old) == 1, (path, old, s.count(old))
    p.write_text(s.replace(old, new), encoding="utf-8")

events = "src/video/windows/SDL_windowsevents.c"
replace(events, "static SDL_Scancode\nVKeytoScancode(WPARAM vkey)", r'''/* BCD pointer-touch test, added to SDL 2.0.10. */
#define BCD_WM_POINTERUPDATE 0x0245
#define BCD_WM_POINTERDOWN 0x0246
#define BCD_WM_POINTERUP 0x0247
#define BCD_WM_POINTERCAPTURECHANGED 0x024c
#define BCD_INCONTACT 0x0004U
#define BCD_CANCELED 0x8000U
#define BCD_TOUCH_ID ((SDL_TouchID)0x42434401)
typedef BOOL (WINAPI *BCDGetPointerType)(UINT, UINT *);

static void
BCDTouchLog(const char *line)
{
    WCHAR path[MAX_PATH];
    DWORD n, written;
    HANDLE file;
    n = GetModuleFileNameW(NULL, path, MAX_PATH);
    if (!n || n >= MAX_PATH) return;
    while (n && path[n - 1] != L'\\') --n;
    if (n + 24 >= MAX_PATH) return;
    lstrcpyW(path + n, L"BCD-SDL-Touch.txt");
    file = CreateFileW(path, FILE_APPEND_DATA, FILE_SHARE_READ | FILE_SHARE_WRITE,
                       NULL, OPEN_ALWAYS, FILE_ATTRIBUTE_NORMAL, NULL);
    if (file != INVALID_HANDLE_VALUE) {
        WriteFile(file, line, (DWORD)SDL_strlen(line), &written, NULL);
        CloseHandle(file);
    }
}

SDL_bool
WIN_BCDPointerTouchEnabled(void)
{
    const char *setting = SDL_getenv("SDL_BCD_POINTER_TOUCH");
    return (!setting || SDL_strcmp(setting, "0") != 0) ? SDL_TRUE : SDL_FALSE;
}

void
WIN_BCDInitPointerTouch(void)
{
    static SDL_bool logged = SDL_FALSE;
    if (SDL_AddTouch(BCD_TOUCH_ID, SDL_TOUCH_DEVICE_DIRECT, "BCD touchscreen") >= 0 && !logged) {
        BCDTouchLog("BCD SDL2 2.0.10 pointer bridge initialized\r\n");
        logged = SDL_TRUE;
    }
}

static SDL_Touch *
BCDGetTouch(void)
{
    int i;
    for (i = 0; i < SDL_GetNumTouchDevices(); ++i) {
        if (SDL_GetTouchDevice(i) == BCD_TOUCH_ID) return SDL_GetTouch(BCD_TOUCH_ID);
    }
    return NULL;
}

static SDL_Finger *
BCDGetFinger(SDL_FingerID id)
{
    SDL_Touch *touch = BCDGetTouch();
    int i;
    if (touch) {
        for (i = 0; i < touch->num_fingers; ++i) {
            if (touch->fingers[i]->id == id) return touch->fingers[i];
        }
    }
    return NULL;
}

static void
BCDReleaseFingers(void)
{
    SDL_Touch *touch = BCDGetTouch();
    while (touch && touch->num_fingers > 0) {
        SDL_Finger *f = touch->fingers[0];
        int count = touch->num_fingers;
        SDL_SendTouch(BCD_TOUCH_ID, f->id, SDL_FALSE, f->x, f->y, 0.0f);
        if (touch->num_fingers >= count) break;
    }
}

static SDL_bool
BCDHandlePointer(HWND hwnd, SDL_WindowData *data, UINT msg, WPARAM wp, LPARAM lp)
{
    static BCDGetPointerType get_type = NULL;
    static SDL_bool resolved = SDL_FALSE;
    static unsigned int logged = 0;
    SDL_FingerID id;
    SDL_Finger *finger;
    UINT type = 0;
    UINT flags;
    RECT rect;
    POINT pt;
    float x, y;
    int posted;
    char line[128];

    if (msg != BCD_WM_POINTERDOWN && msg != BCD_WM_POINTERUPDATE &&
        msg != BCD_WM_POINTERUP && msg != BCD_WM_POINTERCAPTURECHANGED)
        return SDL_FALSE;
    if (!WIN_BCDPointerTouchEnabled()) return SDL_FALSE;

    id = (SDL_FingerID)LOWORD(wp);
    flags = HIWORD(wp);
    finger = BCDGetFinger(id);
    if (!resolved) {
        HMODULE user32 = GetModuleHandleW(L"user32.dll");
        if (user32) get_type = (BCDGetPointerType)GetProcAddress(user32, "GetPointerType");
        resolved = SDL_TRUE;
        if (!get_type) BCDTouchLog("GetPointerType unavailable\r\n");
    }
    if (!finger && (!get_type || !get_type((UINT)id, &type) || type != 2))
        return SDL_FALSE; /* Do not intercept mouse or pen pointers. */

    if (msg == BCD_WM_POINTERCAPTURECHANGED || (flags & BCD_CANCELED)) {
        if (finger) {
            SDL_SendTouch(BCD_TOUCH_ID, id, SDL_FALSE, finger->x, finger->y, 0.0f);
            return SDL_TRUE;
        }
        return SDL_FALSE;
    }

    pt.x = GET_X_LPARAM(lp);
    pt.y = GET_Y_LPARAM(lp);
    if (!ScreenToClient(hwnd, &pt) || !GetClientRect(hwnd, &rect) ||
        rect.right <= rect.left || rect.bottom <= rect.top) {
        if (!finger) return SDL_FALSE;
        x = finger->x;
        y = finger->y;
    } else {
        x = (float)(pt.x - rect.left) / (float)(rect.right - rect.left);
        y = (float)(pt.y - rect.top) / (float)(rect.bottom - rect.top);
        if (msg == BCD_WM_POINTERDOWN &&
            (x < 0.0f || x >= 1.0f || y < 0.0f || y >= 1.0f))
            return SDL_FALSE;
        if (x < 0.0f) x = 0.0f;
        if (x > 1.0f) x = 1.0f;
        if (y < 0.0f) y = 0.0f;
        if (y > 1.0f) y = 1.0f;
    }

    if (msg == BCD_WM_POINTERDOWN) {
        if (finger) return SDL_TRUE;
        WIN_BCDInitPointerTouch();
        SDL_SetMouseFocus(data->window);
        posted = SDL_SendTouch(BCD_TOUCH_ID, id, SDL_TRUE, x, y, 1.0f);
        if (logged++ < 100) {
            SDL_snprintf(line, sizeof(line), "FINGERDOWN id=%u posted=%d\r\n", (unsigned int)id, posted);
            BCDTouchLog(line);
        }
    } else if (msg == BCD_WM_POINTERUPDATE) {
        if (finger && (flags & BCD_INCONTACT))
            SDL_SendTouchMotion(BCD_TOUCH_ID, id, x, y, 1.0f);
    } else if (msg == BCD_WM_POINTERUP && finger) {
        /* SDL 2.0.10 reports the stored position on release. */
        SDL_SendTouchMotion(BCD_TOUCH_ID, id, x, y, 1.0f);
        posted = SDL_SendTouch(BCD_TOUCH_ID, id, SDL_FALSE, x, y, 0.0f);
        if (logged++ < 100) {
            SDL_snprintf(line, sizeof(line), "FINGERUP id=%u posted=%d\r\n", (unsigned int)id, posted);
            BCDTouchLog(line);
        }
    }
    return SDL_TRUE;
}

static SDL_Scancode
VKeytoScancode(WPARAM vkey)''')
replace(events, "    if (IME_HandleMessage(hwnd, msg, wParam, &lParam, data->videodata))\n        return 0;\n\n    switch (msg) {",
'''    if (IME_HandleMessage(hwnd, msg, wParam, &lParam, data->videodata))
        return 0;

    if (BCDHandlePointer(hwnd, data, msg, wParam, lParam))
        return 0;
    if ((msg == WM_KILLFOCUS || msg == WM_CANCELMODE || msg == WM_DESTROY) &&
        WIN_BCDPointerTouchEnabled())
        BCDReleaseFingers();

    switch (msg) {''')
replace("src/video/windows/SDL_windowsevents.h", "extern void WIN_PumpEvents(_THIS);",
        "extern SDL_bool WIN_BCDPointerTouchEnabled(void);\nextern void WIN_BCDInitPointerTouch(void);\nextern void WIN_PumpEvents(_THIS);")
replace("src/video/windows/SDL_windowswindow.c",
        "    if (videodata->RegisterTouchWindow) {",
        "    if (WIN_BCDPointerTouchEnabled()) {\n        WIN_BCDInitPointerTouch();\n    } else if (videodata->RegisterTouchWindow) {")
# MSVC v143 may emit the legacy x87 float-to-integer helper name.
# Reuse the existing SDL no-CRT implementation, preserving the original ABI.
replace("src/stdlib/SDL_stdlib.c", "void\n_ftol2_sse()\n{\n    _ftol();\n}",
r'''void
__declspec(naked)
_ftol2()
{
    __asm { jmp _ftol }
}

void
_ftol2_sse()
{
    _ftol();
}''')
print("SDL 2.0.10 pointer patch applied.")
