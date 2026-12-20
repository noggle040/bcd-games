/* SPDX-License-Identifier: GPL-3.0-only */
#include <assert.h>
#include <stdio.h>
#include "../../app/Madeira/Winios/BCDNativetouchQueue.h"

int main(void)
{
    struct bcd_touch_queue q = {0};
    struct bcd_touch_event e;
    assert(!bcd_touch_push(&q, 1, BCD_TOUCH_DOWN, 0, 0));
    assert(!bcd_touch_push(&q, 2, BCD_TOUCH_MOVE, 0, 0));
    assert(bcd_touch_push(&q, 2, BCD_TOUCH_DOWN, 10, 20));
    assert(bcd_touch_push(&q, 3, BCD_TOUCH_DOWN, 30, 40));
    assert(!bcd_touch_push(&q, 2, BCD_TOUCH_DOWN, 0, 0));
    assert(bcd_touch_push(&q, 2, BCD_TOUCH_MOVE, 12, 22));
    assert(bcd_touch_push(&q, 2, BCD_TOUCH_MOVE, 14, 24));
    assert(bcd_touch_push(&q, 3, BCD_TOUCH_CANCEL, 30, 40));
    assert(bcd_touch_push(&q, 2, BCD_TOUCH_UP, 14, 24));
    assert(bcd_touch_pop(&q, &e) && e.id == 2 && e.phase == BCD_TOUCH_DOWN);
    assert(bcd_touch_pop(&q, &e) && e.id == 3 && e.phase == BCD_TOUCH_DOWN);
    assert(bcd_touch_pop(&q, &e) && e.id == 2 && e.phase == BCD_TOUCH_MOVE && e.x == 14);
    assert(bcd_touch_pop(&q, &e) && e.id == 3 && e.phase == BCD_TOUCH_CANCEL);
    assert(bcd_touch_pop(&q, &e) && e.id == 2 && e.phase == BCD_TOUCH_UP);
    assert(!bcd_touch_pop(&q, &e) && !q.active);
    for (unsigned id = 2; id < 12; ++id) assert(bcd_touch_push(&q, id, BCD_TOUCH_DOWN, 0, 0));
    for (unsigned i = 0; i < 4000; ++i) bcd_touch_push(&q, 2 + i % 10, BCD_TOUCH_MOVE, i, i);
    assert(q.count == BCD_TOUCH_CAPACITY - 10);
    for (unsigned id = 2; id < 12; ++id) assert(bcd_touch_push(&q, id, BCD_TOUCH_UP, 0, 0));
    assert(q.count == BCD_TOUCH_CAPACITY && !q.active);
    assert(!bcd_touch_push(&q, 2, BCD_TOUCH_DOWN, 0, 0));
    unsigned downs = 0, ups = 0;
    while (bcd_touch_pop(&q, &e)) { downs += e.phase == BCD_TOUCH_DOWN; ups += e.phase == BCD_TOUCH_UP; }
    assert(downs == 10 && ups == 10 && !q.mask);
    assert(bcd_touch_push(&q, 2, BCD_TOUCH_DOWN, 0, 0));
    assert(bcd_touch_push(&q, 2, BCD_TOUCH_CANCEL, 0, 0));
    for (int span = 2; span <= 5000; span += 13) {
        for (int x = 0; x < span; x += 7) {
            assert((uint64_t)bcd_touch_normalize(x, span) * span / 65535u == (unsigned)x);
        }
        assert(bcd_touch_normalize(-100, span) == 0);
        assert((uint64_t)bcd_touch_normalize(span, span) * span / 65535u == (unsigned)(span - 1));
    }
    puts("native touch queue: multitouch, coalescing, release reservation, cancellation and coordinates PASS");
    return 0;
}
