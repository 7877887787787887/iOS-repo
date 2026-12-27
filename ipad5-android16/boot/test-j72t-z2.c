#include <assert.h>
#include <stdbool.h>
#include <stdio.h>
#include "j72t-z2-rate.inc"

int main(void)
{
    for (int i = 0; i < 16; i++) {
        bool enabled = i & 1, board = i & 2, down = i & 4, faults = i & 8;
        unsigned interval = j72t_poll_ms(enabled, board, down, faults);
        if (!board || !enabled || faults)
            assert(interval == 25);
        else
            assert(interval == (down ? 8 : 16));
    }
    puts("PASS all 16 contact, board, override and recovery combinations");
    return 0;
}
