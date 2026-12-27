// SPDX-License-Identifier: GPL-2.0-only
#include <assert.h>
#include <stdbool.h>
#include <stdio.h>
typedef unsigned int u32;
#define BIT(n) (1u << (n))
#include "port-test-routines.h"

int main(void) {
    assert(j72t_ans_port_valid(1, 1, 1, 1, 0, false));
    assert(j72t_ans_port_valid(1, 257, 1, 1, 1, true));
    assert(!j72t_ans_port_valid(1, 1, 1, 1, 1, true));
    assert(!j72t_ans_port_valid(1, 257, 1, 1, 0, true));
    assert(!j72t_ans_port_valid(1, 257, 1, 1, -5, true));
    assert(!j72t_ans_port_valid(257, 257, 1, 1, 1, true));
    assert(!j72t_ans_port_valid(1, 1, 1, 1, 1, false));
    for (int i=0; i<4; i++) {
        u32 r[] = {1,257,1,1};
        r[i] = 0;
        assert(!j72t_ans_port_valid(r[0], r[1], r[2], r[3], 1, true));
        r[i] = ~0u;
        assert(!j72t_ans_port_valid(r[0], r[1], r[2], r[3], 1, true));
    }
    puts("PASS two port states and 13 rejected register or reset states");
}
