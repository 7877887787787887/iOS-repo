// H4 VM only. Each private output target tracks flat rows independently.
// Recheck all 1536 RGBA pixels on each hit. Alpha is forced opaque by Paint,
// so zero can represent a row whose prior contents are unknown.
inline uint32_t FlatKey(const uint8_t *source) {
  static_assert(kStride == kW*4 && kStride % 256 == 0);
  const uint8x16_t pixel = vreinterpretq_u8_u32(
      vdupq_laneq_u32(vreinterpretq_u32_u8(vld1q_u8(source)), 0));
  for (unsigned off = 0; off < kStride; off += 256) {
    uint8x16_t d0{}, d1{}, d2{}, d3{};
    for (unsigned k = 0; k < 256; k += 64) {
      const auto v = vld1q_u8_x4(source + off + k);
      d0 = vorrq_u8(d0, veorq_u8(pixel, v.val[0]));
      d1 = vorrq_u8(d1, veorq_u8(pixel, v.val[1]));
      d2 = vorrq_u8(d2, veorq_u8(pixel, v.val[2]));
      d3 = vorrq_u8(d3, veorq_u8(pixel, v.val[3]));
    }
    if (vmaxvq_u8(vorrq_u8(vorrq_u8(d0,d1), vorrq_u8(d2,d3)))) return 0;
  }
  return vgetq_lane_u32(vreinterpretq_u32_u8(pixel), 0) | 0xff000000u;
}

inline unsigned PaintStillBars(uint8_t *out, const uint8_t *base,
                               const uint8_t *status, const uint8_t *task,
                               unsigned bottom, bool raised, uint32_t *keys) {
  // All accepted bar layouts have the same unobscured interior. Redraw
  // the entire variable band even when a bar moves or becomes shorter.
  const unsigned y = raised ? 1780 : kH-bottom;
  Paint(out, base, status, 48);
  unsigned kept = 0;
  for (unsigned row = 48; row < 1780; ++row) {
    const auto offset = row*kStride;
    const uint32_t key = FlatKey(base + offset);
    if (key && keys[row] == key) {
      ++kept;
    } else {
      Paint(out + offset, base + offset, nullptr, 1);
    }
    keys[row] = key;
  }
  if (y > 1780) Paint(out+1780*kStride, base+1780*kStride, nullptr, y-1780);
  Paint(out+y*kStride, base+y*kStride, task, bottom);
  if (raised) {
    const unsigned end = y+bottom;
    Paint(out+end*kStride, base+end*kStride, nullptr, kH-end);
  }
  return kept;
}
