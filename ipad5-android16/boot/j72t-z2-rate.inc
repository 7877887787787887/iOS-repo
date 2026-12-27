// SPDX-License-Identifier: GPL-2.0
// Bound the delay after a poll, independently of SPI transaction timings.
static unsigned int j72t_poll_ms(bool enabled, bool j72t, bool active,
                                 bool recovering)
{
    if (!enabled || !j72t || recovering)
        return 25;
    return active ? 8 : 16;
}
