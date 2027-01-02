// Included inside android::h4 by the scaled app launch VM build.
// Only the centered app foreground is transformed. All bar layers stay native.
struct LaunchScale {
  HomeColumn columns[kW / 4];
  uint8x16_t opacity[kW / 4];
  unsigned top, rows, start, end;

  bool Setup(int left, int y, int right, int bottom, float alpha) {
    if (left < 0 || y < 0 || right > int(kW) || bottom > int(kH) ||
        left >= right || y >= bottom || left + right != int(kW) ||
        y + bottom != int(kH) || !(alpha >= 0.f && alpha <= 1.f)) return false;
    const int width = right-left, height = bottom-y;
    const int aspect = 4*width-3*height;
    if (width < int(kW)*3/4 || height < int(kH)*3/4 ||
        aspect < -7 || aspect > 7) return false;
    const uint8_t a = static_cast<uint8_t>(alpha*255.f + .5f);
    top = y;
    rows = height;
    start = left/4;
    end = (right+3)/4;
    for (unsigned i=start; i<end; ++i) {
      HomeColumn& col = columns[i];
      // One bounded 32-byte read covers the four neighboring bilinear pairs.
      // Padding lanes outside the visible rectangle get zero opacity.
      uint8_t pick[16], mix[16], mask[16];
      unsigned base = 0;
      for (int j=0; j<4; ++j) {
        const int x = int(i*4)+j-left;
        const int clamped = x < 0 ? 0 : x < width ? x : width-1;
        const auto tap = Axis(0.f, float(kW), clamped, width, kW);
        if (j == 0) base = tap.first < kW-8 ? tap.first : kW-8;
        if (tap.first < base || tap.first-base > 6) return false;
        for (int c=0; c<4; ++c) {
          pick[4*j+c] = static_cast<uint8_t>(4*(tap.first-base)+c);
          mix[4*j+c] = tap.weight;
          mask[4*j+c] = (x >= 0 && x < width) ? a : 0;
        }
      }
      col.offset = 4*base;
      col.left = vld1q_u8(pick);
      col.right = vaddq_u8(col.left, vdupq_n_u8(4));
      col.weight = vld1q_u8(mix);
      opacity[i] = vld1q_u8(mask);
    }
    return true;
  }

  const uint8_t *Row(uint8_t *out, const uint8_t *src, unsigned y) const {
    if (y < top || y-top >= rows) return nullptr;
    const auto tap = Axis(0.f, float(kH), y-top, rows, kH);
    const uint8_t *row = src + tap.first*kStride;
    const auto w = vdupq_n_u8(tap.weight);
    const auto zero = vdupq_n_u8(0);
    for (unsigned i=0; i<start; ++i) vst1q_u8(out+i*16, zero);
    for (unsigned i=start; i<end; ++i) {
      auto color = Interpolate(Horizontal(row, columns[i]),
                               Horizontal(row+kStride, columns[i]), w);
      vst1q_u8(out+i*16, Over(zero, color, opacity[i]));
    }
    for (unsigned i=end; i<kW/4; ++i) vst1q_u8(out+i*16, zero);
    return out;
  }
};
