// SPDX-License-Identifier: GPL-2.0-only
// QEMU-only packet source. The bound Apple driver supplies the decoder.
// No physical SPI controller or calibration data is accessed.
#include <linux/input/mt.h>
#include <linux/input/touchscreen.h>
#include <linux/unaligned.h>

struct apple_z2 {
    struct input_dev *input_dev, *spidev; /* .dev only for decoder warnings */
    struct touchscreen_properties props;
    bool surface_descriptor_valid;
    s16 sensor_min_x, sensor_max_x, sensor_min_y, sensor_max_y;
};

#include "classic-decoder.inc"

static struct apple_z2 decoder = {
    .surface_descriptor_valid = true,
    .props = { .max_x = 1535, .max_y = 2047, .invert_y = true },
    // Same synthetic signed descriptor as test-j72t-touch.py.
    .sensor_min_x = -7500, .sensor_max_x = 7500,
    .sensor_min_y = -10000, .sensor_max_y = 10000,
};
static int tablet_x, tablet_y;
static bool physical_tip, reported_tip;
#ifdef J72T_VM_PINCH
static bool second_tip, reported_second;
#endif

static void contact(u8 *c, u8 id, u8 state, int x, int y)
{
    c[0] = id;
    c[1] = state;
    put_unaligned_le16(x, c + 4);
    put_unaligned_le16(y, c + 6);
    put_unaligned_le16(384, c + 12);
    put_unaligned_le16(288, c + 14);
}

// Reconstruct the N1 transport envelope in memory, including the payload
// length and the two checksums. The J71T branch requires an exact packet
// length and does not require echoing the requested counter.
static bool valid_packet(const u8 *packet, size_t size)
{
    return apple_z2_gen2_packet_valid(packet, size, 1, true, false) &&
           get_unaligned_le16(packet + 2) + 5 == size;
}

static bool decode_frame(const u8 *frame, size_t length, bool negative_test)
{
    u8 packet[62 + 7 + 1] = { 0xea, 2 };
    u16 sum = 0;
    size_t i, size = length + 7;

    if (length > 62)
        return false;
    put_unaligned_le16(length + 2, packet + 2);
    packet[4] = -(packet[0] + packet[1] + packet[2] + packet[3]);
    memcpy(packet + 5, frame, length);
    for (i = 0; i < length; ++i)
        sum += frame[i];
    put_unaligned_le16(sum, packet + 5 + length);
    if (negative_test) {
        if (valid_packet(packet, size - 1) || valid_packet(packet, size + 1))
            return false;
        packet[4] ^= 1;
        if (valid_packet(packet, size))
            return false;
        packet[4] ^= 1;
        packet[5] ^= 1;
        if (valid_packet(packet, size))
            return false;
        packet[5] ^= 1;
    }
    if (!valid_packet(packet, size))
        return false;
    apple_z2_parse_classic_touches(&decoder, packet + 5, get_unaligned_le16(packet + 2) - 2);
    return true;
}

static void submit_classic(bool pressed)
{
    static int start_y, track;
    static bool moved, verified;
    struct input_mt_slot *s = touch->mt->slots;
#ifdef J72T_VM_PINCH
    u8 frame[62] = { 0x43, 0, 22, [17] = 20 };
#else
    u8 frame[42] = { 0x43, 0, 22, [17] = 20 };
#endif

    if (pressed) {
        frame[16] = 1;
        contact(frame + 22, 3, reported_tip ? APPLE_Z2_TOUCH_MOVED : APPLE_Z2_TOUCH_STARTED,
                DIV_ROUND_CLOSEST(tablet_x * 15000, 32767) - 7500,
                10000 - DIV_ROUND_CLOSEST(tablet_y * 20000, 32767));
    }
#ifdef J72T_VM_PINCH
    // QEMU's second button mirrors the first contact about the search
    // field's horizontal center. Keep IDs stable when either tip lifts.
    if (second_tip && pressed) {
        int center = DIV_ROUND_CLOSEST(258 * 32767, 383);
        int mirror = clamp(2 * center - tablet_x, 0, 32767);

        frame[16] = 2;
        contact(frame + 42, 7, reported_second ? APPLE_Z2_TOUCH_MOVED : APPLE_Z2_TOUCH_STARTED,
                DIV_ROUND_CLOSEST(mirror * 15000, 32767) - 7500,
                10000 - DIV_ROUND_CLOSEST(tablet_y * 20000, 32767));
    }
    reported_second = second_tip && pressed;
    if ((pressed || reported_tip) && !decode_frame(frame, 22 + 20 * frame[16], false))
#else
    if ((pressed || reported_tip) && !decode_frame(frame, pressed ? 42 : 22, false))
#endif
        return;
    if (!verified && pressed && input_mt_is_active(s) && s->key == 3) {
        int y = input_mt_get_value(s, ABS_MT_POSITION_Y);
        if (!reported_tip) {
            track = input_mt_get_value(s, ABS_MT_TRACKING_ID);
            start_y = y;
            moved = false;
        } else if (start_y > 1400 && y < 600 &&
                   track == input_mt_get_value(s, ABS_MT_TRACKING_ID)) {
            moved = true;
        }
    }
    if (!verified && moved && !pressed && reported_tip &&
        !input_mt_is_active(s) && !test_bit(BTN_TOUCH, touch->key)) {
        verified = true;
        pr_info("J72VM classic Z2 tracked upward swipe and release\n");
    }
    reported_tip = pressed;
}

static int configure_classic(void)
{
    decoder.input_dev = touch;
    decoder.spidev = touch;
    touch->name = "iPad6,11 Touchscreen";
    touch->phys = "j72t-vm/classic";
    touch->id.bustype = BUS_VIRTUAL;
    input_set_abs_params(touch, ABS_MT_POSITION_X, 0, decoder.props.max_x, 0, 0);
    input_set_abs_params(touch, ABS_MT_POSITION_Y, 0, decoder.props.max_y, 0, 0);
    input_set_abs_params(touch, ABS_MT_WIDTH_MAJOR, 0, 65535, 0, 0);
    input_set_abs_params(touch, ABS_MT_WIDTH_MINOR, 0, 65535, 0, 0);
    input_set_abs_params(touch, ABS_MT_TOUCH_MAJOR, 0, 65535, 0, 0);
    input_set_abs_params(touch, ABS_MT_TOUCH_MINOR, 0, 65535, 0, 0);
    input_set_abs_params(touch, ABS_MT_ORIENTATION, -32768, 32767, 0, 0);
    return input_mt_init_slots(touch, APPLE_Z2_CLASSIC_MAX_CONTACTS,
                               INPUT_MT_DIRECT | INPUT_MT_DROP_UNUSED);
}

static bool contact_at(struct input_mt_slot *slot, unsigned int key, int x, int y)
{
    return input_mt_is_active(slot) && slot->key == key &&
           input_mt_get_value(slot, ABS_MT_POSITION_X) == x &&
           input_mt_get_value(slot, ABS_MT_POSITION_Y) == y &&
           input_mt_get_value(slot, ABS_MT_TOUCH_MAJOR) == 384 &&
           input_mt_get_value(slot, ABS_MT_TOUCH_MINOR) == 288;
}

// Run in the guarded VM initramfs before opening USB or starting Android.
// Check Linux tracking IDs through record reordering and implicit release.
static bool check_classic(void)
{
    struct input_mt_slot *s = touch->mt->slots;
    u8 frame[62] = { 0x43, 0, 22, [16] = 2, [17] = 20 };
    int first, second;

    contact(frame + 22, 3, APPLE_Z2_TOUCH_STARTED, -7500, 10000);
    contact(frame + 42, 7, APPLE_Z2_TOUCH_STARTED, 7500, -10000);
    if (!decode_frame(frame, sizeof(frame), true))
        return false;
    first = input_mt_get_value(s, ABS_MT_TRACKING_ID);
    second = input_mt_get_value(s + 1, ABS_MT_TRACKING_ID);
    if (!contact_at(s, 3, 0, 0) || !contact_at(s + 1, 7, 1535, 2047) ||
        first == second || !test_bit(BTN_TOUCH, touch->key))
        return false;

    frame[0] = 0x44;
    contact(frame + 22, 7, APPLE_Z2_TOUCH_MOVED, 0, 0);
    contact(frame + 42, 3, APPLE_Z2_TOUCH_MOVED, -7500, -10000);
    if (!decode_frame(frame, sizeof(frame), false))
        return false;
    if (!contact_at(s, 3, 0, 2047) || !contact_at(s + 1, 7, 768, 1023) ||
        first != input_mt_get_value(s, ABS_MT_TRACKING_ID) ||
        second != input_mt_get_value(s + 1, ABS_MT_TRACKING_ID))
        return false;

    frame[16] = 1;
    if (!decode_frame(frame, 42, false))
        return false;
    if (input_mt_is_active(s) || !contact_at(s + 1, 7, 768, 1023) ||
        !test_bit(BTN_TOUCH, touch->key))
        return false;
    frame[16] = 0;
    if (!decode_frame(frame, 22, false))
        return false;
    return !input_mt_is_active(s + 1) && !test_bit(BTN_TOUCH, touch->key);
}
