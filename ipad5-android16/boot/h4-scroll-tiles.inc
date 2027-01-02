// Opaque XBGR app and compact bars, on private VM scanout buffers only.
// For every tile check all 128 input pixels, including the unused high byte.
// A nonzero key names the opaque source color last written into this slot.
inline uint32_t ScrollKey(const uint8_t *src) {
  const auto flat = vreinterpretq_u8_u32(vdupq_laneq_u32(
      vreinterpretq_u32_u8(vld1q_u8(src)), 0));
  uint8x16_t a{}, b{}, c{}, d{};
  for (unsigned i = 0; i < 512; i += 64) {
    const auto v = vld1q_u8_x4(src + i);
    a = vorrq_u8(a, veorq_u8(v.val[0], flat));
    b = vorrq_u8(b, veorq_u8(v.val[1], flat));
    c = vorrq_u8(c, veorq_u8(v.val[2], flat));
    d = vorrq_u8(d, veorq_u8(v.val[3], flat));
  }
  if (vmaxvq_u8(vorrq_u8(vorrq_u8(a,b), vorrq_u8(c,d)))) return 0;
  return vgetq_lane_u32(vreinterpretq_u32_u8(flat), 0) | 0xff000000u;
}

inline unsigned PaintScroll(uint8_t *out, const uint8_t *base,
                            const uint8_t *status, const uint8_t *task,
                            uint32_t *keys, bool valid) {
  static_assert(kStride == 6144 && kH == 2048 && kW == 1536);
  const uint8x16_t order = {2,1,0,3,6,5,4,7,10,9,8,11,14,13,12,15};
  const auto opaque = vreinterpretq_u8_u32(vdupq_n_u32(0xff000000));
  Paint(out, base, status, 48);
  unsigned kept = 0;
  for (unsigned off = 48*kStride; off < 1814*kStride; off += 512, ++keys) {
    const auto color = ScrollKey(base + off);
    if (valid && color && *keys == color) {
      ++kept;
      continue;
    }
    *keys = color;
    for (unsigned j = off; j < off + 512; j += 64) {
      auto v = vld1q_u8_x4(base + j);
      for (int i = 0; i < 4; ++i)
        v.val[i] = vorrq_u8(vqtbl1q_u8(v.val[i], order), opaque);
      vst1q_u8_x4(out + j, v);
    }
  }
  Paint(out+1814*kStride, base+1814*kStride, task, 234);
  return kept;
}
