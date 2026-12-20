/* SPDX-License-Identifier: GPL-3.0-only
 * Experimental native touch bridge, added in the December 2026 fork.
 * Single producer (UIKit) and serialized consumers (Wine event pumps);
 * caller holds a mutex around push/pop. IDs 2..11 leave mouse ID 1 alone.
 * Reserve one slot for every accepted live contact's terminal event.
 */
#ifndef BCD_NATIVE_TOUCH_QUEUE_H
#define BCD_NATIVE_TOUCH_QUEUE_H
#include <stdint.h>
#define BCD_TOUCH_CAPACITY 256u
#define BCD_TOUCH_FIRST_ID 2u
#define BCD_TOUCH_CONTACTS 10u
enum bcd_touch_phase { BCD_TOUCH_DOWN = 0, BCD_TOUCH_MOVE = 1, BCD_TOUCH_UP = 2, BCD_TOUCH_CANCEL = 3 };
struct bcd_touch_event { unsigned id, phase; int x, y; };
struct bcd_touch_queue {
    struct bcd_touch_event events[BCD_TOUCH_CAPACITY];
    unsigned read, count, active, mask;
};
static inline int bcd_touch_push(struct bcd_touch_queue *q, unsigned id, unsigned phase, int x, int y)
{
    unsigned bit, free_slots;
    if (id < BCD_TOUCH_FIRST_ID || id >= BCD_TOUCH_FIRST_ID + BCD_TOUCH_CONTACTS || phase > BCD_TOUCH_CANCEL) return 0;
    bit = 1u << (id - BCD_TOUCH_FIRST_ID);
    free_slots = BCD_TOUCH_CAPACITY - q->count;
    if (phase == BCD_TOUCH_DOWN) {
        if ((q->mask & bit) || free_slots < q->active + 2) return 0;
        q->mask |= bit;
        ++q->active;
    } else {
        if (!(q->mask & bit)) return 0;
        if (phase == BCD_TOUCH_MOVE) {
            if (q->count) {
                struct bcd_touch_event *last = &q->events[(q->read + q->count - 1) % BCD_TOUCH_CAPACITY];
                if (last->id == id && last->phase == BCD_TOUCH_MOVE) {
                    last->x = x; last->y = y; return 1;
                }
            }
            if (free_slots <= q->active) return 0;
        } else {
            /* The reservation invariant guarantees space for this release. */
            q->mask &= ~bit;
            --q->active;
        }
    }
    q->events[(q->read + q->count++) % BCD_TOUCH_CAPACITY] = (struct bcd_touch_event){id, phase, x, y};
    return 1;
}
static inline int bcd_touch_pop(struct bcd_touch_queue *q, struct bcd_touch_event *ev)
{
    if (!q->count) return 0;
    *ev = q->events[q->read];
    q->read = (q->read + 1) % BCD_TOUCH_CAPACITY;
    --q->count;
    return 1;
}
/* Wine's server accepts absolute 16-bit normalized offsets. Round upwards so
 * converting back with floor recovers the guest pixel (for spans <= 65535). */
static inline unsigned bcd_touch_normalize(int coord, int span)
{
    if (span <= 1 || coord <= 0) return 0;
    if (coord >= span) coord = span - 1;
    return (unsigned)(((uint64_t)coord * 65535u + (unsigned)span - 1u) / (unsigned)span);
}
#endif
