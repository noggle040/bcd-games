#!/usr/bin/env python3
"""BCD legacy touch bridge, applied to the pinned Wine and iOS overrides before building.

Keep Windows-facing HTOUCHINPUT values process-local (including WoW64).
The server-to-client wire values are private and never returned by GetMessage/PeekMessage.
"""
from pathlib import Path
import sys

root = Path(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).resolve().parents[1])
# Fail closed on source drift; calculate every edit before writing any file.
edits = {}
def replace(path, old, new):
    p = root / path
    s = edits.get(p, p.read_text())
    if new in s:
        return
    if s.count(old) != 1:
        raise SystemExit(f"{path}: unexpected source anchor: {old[:100]!r}")
    edits[p] = s.replace(old, new, 1)

# Private packet encoding: 0xbc00 | TOUCHEVENTF_* in the high word, contact
# ID in the low word; LPARAM holds signed physical screen-pixel coordinates.
# Each packet contains one contact, not a fake mouse or combined gesture.
queue = "build/wineserver/queue_ios.c"
window = "build/wineserver/window_ios.c"
message = "build/win32u-unix/message_ios.c"
replace(queue, "    if (last < WM_NCMOUSEFIRST) return 0;",
        "    if (first <= WM_POINTERLEAVE && last >= WM_TOUCH) return 1;\n    if (last < WM_NCMOUSEFIRST) return 0;")
replace(queue, "    if (message >= WM_POINTERUPDATE", "    if (message == WM_TOUCH) return QS_TOUCH;\n    if (message >= WM_POINTERUPDATE")
replace(queue, "    case QS_POINTER:\n    case QS_RAWINPUT:", "    case QS_TOUCH:\n    case QS_POINTER:\n    case QS_RAWINPUT:")
replace(queue, "(QS_RAWINPUT | QS_POINTER))) flags", "(QS_RAWINPUT | QS_POINTER | QS_TOUCH))) flags")
replace(queue, "    int primary;\n    union hw_input input;", "    int primary;\n    int legacy_touch;\n    union hw_input input;")
replace(queue, "    for (i = 0; i < 2 && messages[input->hw.msg - WM_POINTERUPDATE][i]; i++)",
r"""    if (pointer->legacy_touch)
    {
        unsigned int flags = pointer->primary ? TOUCHEVENTF_PRIMARY : 0;
        if (input->hw.msg == WM_POINTERDOWN) flags |= TOUCHEVENTF_DOWN | TOUCHEVENTF_INRANGE;
        else if (input->hw.msg == WM_POINTERUP) flags |= TOUCHEVENTF_UP;
        else flags |= TOUCHEVENTF_MOVE | TOUCHEVENTF_INRANGE;
        if (!repeated && (msg = alloc_hardware_message( 0, source, time, 0 )))
        {
            msg->win    = get_user_full_handle( win );
            msg->msg    = WM_TOUCH;
            msg->wparam = MAKELONG( LOWORD(wparam), 0xbc00 | flags );
            msg->lparam = MAKELONG( x, y );
            msg->x      = x;
            msg->y      = y;
            queue_hardware_message( desktop, msg, 1 );
        }
    }
    else for (i = 0; i < 2 && messages[input->hw.msg - WM_POINTERUPDATE][i]; i++)""")
replace(queue, "        pointer->timeout = add_timeout_user( -160000, pointer_message_timeout, pointer );",
        "        if (!pointer->legacy_touch)\n            pointer->timeout = add_timeout_user( -160000, pointer_message_timeout, pointer );")
replace(queue, "    pointer->win = 0;\n    pointer->desktop", "    pointer->win = 0;\n    pointer->legacy_touch = 0;\n    pointer->desktop")
replace(queue, "        if (pointer->timeout) remove_timeout_user( pointer->timeout );\n        if (input->hw.msg == WM_POINTERDOWN)",
        "        if (pointer->timeout) remove_timeout_user( pointer->timeout );\n        pointer->timeout = NULL;\n        if (input->hw.msg == WM_POINTERDOWN)")
replace(queue, "            pointer->win = win ? win : shallow_window_from_point( desktop, x, y );",
        """            user_handle_t legacy;
            pointer->win = win ? win : shallow_window_from_point( desktop, x, y );
            legacy = bcd_legacy_touch_target( pointer->win, x, y );
            pointer->legacy_touch = !!legacy;
            if (legacy) pointer->win = legacy;""")
# The legacy target is chosen once during DOWN. Leave window chrome in the
# existing pointer/mouse path. Find the nearest registered client ancestor.
replace("wine/server/user.h", "extern struct thread *get_window_thread( user_handle_t handle );",
        "extern struct thread *get_window_thread( user_handle_t handle );\nextern user_handle_t bcd_legacy_touch_target( user_handle_t handle, int x, int y );")
replace(window, "/* return thread of top-most window containing point (in absolute raw coords) */",
r"""/* BCD: route client-area native contacts to registered legacy touch windows.
 * The window property is owned by the window, so destruction clears registration. */
user_handle_t bcd_legacy_touch_target( user_handle_t handle, int x, int y )
{
    static const WCHAR property[] = {'B','C','D','_','L','E','G','A','C','Y','_','T','O','U','C','H',0};
    struct unicode_str name = { .str = property, .len = sizeof(property) - sizeof(WCHAR) };
    struct window *win = get_user_object( handle, NTUSER_OBJ_WINDOW );
    struct atom_table *table;
    unsigned int saved_error;
    atom_t atom;

    if (!win || is_desktop_window( win ) || !is_clickable( win )) return 0;
    map_point_raw_to_virt( win->desktop, &x, &y );
    screen_to_client( win, &x, &y, 0 );
    if (x < 0 || y < 0 || x >= win->client_rect.right - win->client_rect.left ||
        y >= win->client_rect.bottom - win->client_rect.top) return 0;

    saved_error = get_error();
    table = get_global_atom_table();
    atom = table ? find_atom( table, name ) : 0;
    set_error( saved_error );
    if (!atom) return 0;

    win = child_window_from_point( win, x, y );
    for (; win && !is_desktop_window( win ); win = win->parent)
        if (get_property( win, atom )) return win->handle;
    return 0;
}

/* return thread of top-most window containing point (in absolute raw coords) */""")
replace(message, "    else if (msg->message >= WM_POINTERUPDATE && msg->message <= WM_POINTERLEAVE)\n        ret = process_pointer_message( msg, hw_id, msg_data );",
r"""    else if (msg->message == WM_TOUCH && (HIWORD(msg->wParam) & 0xff00) == 0xbc00 &&
             msg_data->source.device == IMDT_TOUCH)
        ret = TRUE; /* The PE user32 message pump creates the process-local HTOUCHINPUT. */
    else if (msg->message >= WM_POINTERUPDATE && msg->message <= WM_POINTERLEAVE)
        ret = process_pointer_message( msg, hw_id, msg_data );""")
replace(message, "        if ((first <= WM_TIMER) && (last >= WM_TIMER)) mask |= QS_TIMER;",
        "        if (first <= WM_TOUCH && last >= WM_TOUCH) mask |= QS_TOUCH;\n        if (first <= WM_POINTERLEAVE && last >= WM_POINTERUPDATE) mask |= QS_POINTER;\n        if ((first <= WM_TIMER) && (last >= WM_TIMER)) mask |= QS_TIMER;")

# User32.dll (all Wine PE architectures). Keep the packet table local to the
# Windows process, with stable opaque 32-bit-safe handles and bounded storage.
p = "wine/dlls/user32/input.c"
old = '''BOOL WINAPI CloseTouchInputHandle( HTOUCHINPUT handle )
{
    FIXME( "handle %p stub!\\n", handle );
    SetLastError( ERROR_CALL_NOT_IMPLEMENTED );
    return FALSE;
}'''
new = r'''/* BCD legacy touch packets: no host pointer is exposed to WOW64. */
#define BCD_TOUCH_SLOTS 1024
static const WCHAR bcd_touch_property[] = L"BCD_LEGACY_TOUCH";
static SRWLOCK bcd_touch_lock = SRWLOCK_INIT;
static ULONG bcd_touch_serial;
static struct bcd_touch_packet
{
    HTOUCHINPUT handle;
    TOUCHINPUT input;
    MSG wire;
    DWORD owner;
    BOOL peeked;
} bcd_touch_packets[BCD_TOUCH_SLOTS];

static struct bcd_touch_packet *bcd_find_touch( HTOUCHINPUT handle )
{
    unsigned int i;
    if (!handle) return NULL;
    for (i = 0; i < BCD_TOUCH_SLOTS; ++i)
        if (bcd_touch_packets[i].handle == handle) return &bcd_touch_packets[i];
    return NULL;
}

BOOL bcd_touch_marshal_message( MSG *msg, BOOL remove )
{
    struct bcd_touch_packet *packet = NULL, *empty = NULL;
    unsigned int i;
    DWORD thread = GetCurrentThreadId();
    if (msg->message != WM_TOUCH || (HIWORD(msg->wParam) & 0xff00) != 0xbc00) return TRUE;

    AcquireSRWLockExclusive( &bcd_touch_lock );
    for (i = 0; i < BCD_TOUCH_SLOTS; ++i)
    {
        struct bcd_touch_packet *candidate = &bcd_touch_packets[i];
        if (!candidate->handle)
        {
            if (!empty) empty = candidate;
            continue;
        }
        if (candidate->peeked && candidate->owner == thread &&
            candidate->wire.hwnd == msg->hwnd && candidate->wire.wParam == msg->wParam &&
            candidate->wire.lParam == msg->lParam && candidate->wire.time == msg->time)
        {
            packet = candidate;
            break;
        }
    }
    if (!packet && (packet = empty))
    {
        HTOUCHINPUT handle;
        do
        {
            bcd_touch_serial = (bcd_touch_serial + 1) & 0x3fffffff;
            handle = (HTOUCHINPUT)(ULONG_PTR)(0x40000000 | bcd_touch_serial);
        } while (bcd_find_touch( handle ));
        memset( packet, 0, sizeof(*packet) );
        packet->handle = handle;
        packet->wire = *msg;
        packet->owner = thread;
        packet->input.x = (SHORT)LOWORD(msg->lParam) * 100;
        packet->input.y = (SHORT)HIWORD(msg->lParam) * 100;
        packet->input.hSource = (HANDLE)(ULONG_PTR)0x42434401;
        packet->input.dwID = LOWORD(msg->wParam);
        packet->input.dwFlags = HIWORD(msg->wParam) & 0xff;
        packet->input.dwMask = TOUCHINPUTMASKF_TIMEFROMSYSTEM;
        packet->input.dwTime = msg->time;
    }
    if (packet)
    {
        packet->peeked = !remove;
        msg->wParam = 1;
        msg->lParam = (LPARAM)packet->handle;
    }
    ReleaseSRWLockExclusive( &bcd_touch_lock );
    if (!packet) SetLastError( ERROR_NOT_ENOUGH_MEMORY );
    return !!packet;
}

BOOL WINAPI CloseTouchInputHandle( HTOUCHINPUT handle )
{
    struct bcd_touch_packet *packet;
    AcquireSRWLockExclusive( &bcd_touch_lock );
    packet = bcd_find_touch( handle );
    if (packet) memset( packet, 0, sizeof(*packet) );
    ReleaseSRWLockExclusive( &bcd_touch_lock );
    if (!packet) SetLastError( ERROR_INVALID_HANDLE );
    return !!packet;
}'''
replace(p, old, new)
replace(p, '''    FIXME( "handle %p, count %u, ptr %p, size %u stub!\\n", handle, count, ptr, size );
    SetLastError( ERROR_CALL_NOT_IMPLEMENTED );
    return FALSE;''',
r'''    struct bcd_touch_packet *packet;
    if (!ptr || !count || count > 0xffff || size != (int)sizeof(*ptr))
    {
        SetLastError( ERROR_INVALID_PARAMETER );
        return FALSE;
    }
    AcquireSRWLockExclusive( &bcd_touch_lock );
    packet = bcd_find_touch( handle );
    if (packet)
    {
        ptr[0] = packet->input;
        if (count > 1) memset( ptr + 1, 0, (count - 1) * sizeof(*ptr) );
    }
    ReleaseSRWLockExclusive( &bcd_touch_lock );
    if (!packet) SetLastError( ERROR_INVALID_HANDLE );
    return !!packet;''')
replace(p, '''    FIXME( "hwnd %p, flags %p stub!\\n", hwnd, flags );
    return FALSE;''',
r'''    ULONG_PTR value = (ULONG_PTR)GetPropW( hwnd, bcd_touch_property );
    if (flags) *flags = value ? (ULONG)(value - 1) : 0;
    return !!value;''')
replace(p, '''    FIXME( "hwnd %p, flags %#lx stub!\\n", hwnd, flags );
    return TRUE;''',
r'''    if (!WIN_IsCurrentThread( hwnd ))
    {
        SetLastError( IsWindow( hwnd ) ? ERROR_ACCESS_DENIED : ERROR_INVALID_WINDOW_HANDLE );
        return FALSE;
    }
    if (flags & ~(TWF_FINETOUCH | TWF_WANTPALM))
    {
        SetLastError( ERROR_INVALID_PARAMETER );
        return FALSE;
    }
    return SetPropW( hwnd, bcd_touch_property, (HANDLE)(ULONG_PTR)(flags + 1) );''')
# Anchor to the entire function (there are other stub functions with hwnd).
replace(p, '''BOOL WINAPI UnregisterTouchWindow( HWND hwnd )
{
    FIXME( "hwnd %p stub!\\n", hwnd );
    return TRUE;
}''',
r'''BOOL WINAPI UnregisterTouchWindow( HWND hwnd )
{
    if (!WIN_IsCurrentThread( hwnd ))
    {
        SetLastError( IsWindow( hwnd ) ? ERROR_ACCESS_DENIED : ERROR_INVALID_WINDOW_HANDLE );
        return FALSE;
    }
    RemovePropW( hwnd, bcd_touch_property );
    return TRUE;
}''')
replace("wine/dlls/user32/user_private.h", "HWND WIN_IsCurrentThread( HWND hwnd );",
        "HWND WIN_IsCurrentThread( HWND hwnd );\nBOOL bcd_touch_marshal_message( MSG *msg, BOOL remove );")
p = "wine/dlls/user32/message.c"
replace(p, "    return NtUserPeekMessage( msg_out, hwnd, first, last, flags );",
        "    if (!NtUserPeekMessage( msg_out, hwnd, first, last, flags )) return FALSE;\n"
        "    return bcd_touch_marshal_message( msg_out, !!(flags & PM_REMOVE) );")
replace(p, "    return NtUserGetMessage( msg, hwnd, first, last );",
        "    BOOL ret = NtUserGetMessage( msg, hwnd, first, last );\n"
        "    if (ret > 0 && !bcd_touch_marshal_message( msg, TRUE )) return -1;\n    return ret;")
p = "wine/dlls/user32/defwnd.c"
# Use unique function anchors; both W and A default handlers close owned touch packets.
for func in ("A", "W"):
    file = root / p
    s = edits.get(file, file.read_text())
    start = s.index("LRESULT WINAPI DefWindowProc" + func + "(")
    end = s.index("    case WM_SYSCOMMAND:", start)
    marker = "    case WM_TOUCH:\n        CloseTouchInputHandle( (HTOUCHINPUT)lParam );\n        break;\n\n"
    if marker not in s[start:end]:
        edits[file] = s[:end] + marker + s[end:]

for p, content in edits.items():
    p.write_text(content)
    print("legacy touch:", p.relative_to(root))
print("BCD legacy touch source patch ready")
