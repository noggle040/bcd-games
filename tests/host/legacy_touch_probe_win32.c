/* SPDX-License-Identifier: GPL-3.0-only
 * BCD Windows legacy-touch regression diagnostic, run the i386 build on device.
 * Report saved at C:\\BCD-LegacyTouchProbe.txt; no full-screen/GPU dependency.
 */
#define _WIN32_WINNT 0x0602
#include <windows.h>
#include <stdio.h>

static FILE *report;
static unsigned downs, moves, ups, errors, pointer_events;
static DWORD first_id, second_id;
static BOOL active_first, active_second, two_contacts;
static void status(void)
{
    fprintf(report, "TOTAL down=%u move=%u up=%u errors=%u pointer=%u simultaneous=%d\n",
            downs,moves,ups,errors,pointer_events,(int)two_contacts);
    fflush(report);
}

static LRESULT CALLBACK probe(HWND hwnd, UINT msg, WPARAM wp, LPARAM lp)
{
    if (msg == WM_TOUCH) {
        UINT n = LOWORD(wp);
        TOUCHINPUT contacts[32] = {0};
        HTOUCHINPUT handle = (HTOUCHINPUT)lp;
        if (!n || n > 32 || !GetTouchInputInfo(handle,n,contacts,sizeof(contacts[0]))) {
            fprintf(report,"GetTouchInputInfo failed: %lu count=%u\n",(unsigned long)GetLastError(),n);
            ++errors;
        } else for (UINT i=0;i<n;i++) {
            TOUCHINPUT *t=contacts+i;
            if (t->dwFlags & TOUCHEVENTF_DOWN) {
                ++downs;
                if (!active_first) { first_id=t->dwID; active_first=TRUE; }
                else if (t->dwID != first_id && !active_second) {
                    second_id=t->dwID; active_second=TRUE; two_contacts=TRUE;
                }
            }
            if (t->dwFlags & TOUCHEVENTF_MOVE) ++moves;
            if (t->dwFlags & TOUCHEVENTF_UP) {
                ++ups;
                if (active_first && first_id==t->dwID) active_first=FALSE;
                if (active_second && second_id==t->dwID) active_second=FALSE;
            }
            fprintf(report,"TOUCH id=%lu flags=0x%lx x=%ld y=%ld time=%lu\n",
                    (unsigned long)t->dwID,(unsigned long)t->dwFlags,(long)t->x,(long)t->y,
                    (unsigned long)t->dwTime);
        }
        if (!CloseTouchInputHandle(handle)) ++errors;
        else if (GetTouchInputInfo(handle,1,contacts,sizeof(contacts[0]))) {
            fprintf(report,"ERROR: closed handle remained readable\n"); ++errors;
        }
        status();
        return 0;
    }
    if (msg == WM_POINTERDOWN || msg == WM_POINTERUPDATE || msg == WM_POINTERUP) {
        ++pointer_events;
        status();
    }
    if (msg == WM_TIMER) { status(); return 0; }
    if (msg == WM_DESTROY) {
        UnregisterTouchWindow(hwnd); status(); PostQuitMessage(0); return 0;
    }
    return DefWindowProcA(hwnd,msg,wp,lp);
}

int main(void)
{
    WNDCLASSA wc={0}; MSG msg; HWND hwnd; ULONG flags=0;
    report=fopen("C:\\BCD-LegacyTouchProbe.txt","w");
    if (!report) return 2;
    wc.lpfnWndProc=probe; wc.hInstance=GetModuleHandleA(NULL);
    wc.lpszClassName="BCDLegacyTouchProbe";
    wc.hCursor=LoadCursorA(NULL,IDC_ARROW);
    wc.hbrBackground=(HBRUSH)(COLOR_WINDOW+1);
    if (!RegisterClassA(&wc)) { fprintf(report,"RegisterClass failed\n"); fclose(report); return 3; }
    hwnd=CreateWindowA(wc.lpszClassName,"BCD Legacy Touch: tap and drag two fingers",
                       WS_OVERLAPPEDWINDOW|WS_VISIBLE,80,80,700,480,NULL,NULL,wc.hInstance,NULL);
    if (!hwnd) { fprintf(report,"CreateWindow failed\n"); fclose(report); return 4; }
    BOOL reg=RegisterTouchWindow(hwnd,TWF_FINETOUCH);
    BOOL query=IsTouchWindow(hwnd,&flags);
    fprintf(report,"RegisterTouchWindow=%d IsTouchWindow=%d flags=0x%lx\n",
            (int)reg,(int)query,(unsigned long)flags);
    if (!reg || !query || flags!=TWF_FINETOUCH) ++errors;
    SetTimer(hwnd,1,2000,NULL); status();
    while (GetMessageA(&msg,NULL,0,0)>0) {
        TranslateMessage(&msg); DispatchMessageA(&msg);
    }
    fclose(report); return errors?1:0;
}
