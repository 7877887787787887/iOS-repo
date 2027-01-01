// Included inside android::h4 in the opt-in VM composer. All sources are
// read again on each frame under their original DMA-BUF synchronization.
constexpr unsigned kWallWidth = 2160, kWallHeight = 2400, kWallStride = 8704;

struct HomeAxis {
  unsigned first;
  uint8_t weight;
};

// Pixel centers are at n + 0.5. Clamp taps at the outer buffer boundaries.
inline HomeAxis Axis(float lo, float hi, unsigned n, unsigned dst, unsigned limit) {
  const float v = lo + (n + .5f) * ((hi - lo) / dst) - .5f;
  if (v <= 0) return {0, 0};
  if (v >= limit - 1) return {limit - 2, 255};
  unsigned i = static_cast<unsigned>(v);
  return {i, static_cast<uint8_t>((v - i) * 255.f + .5f)};
}

// Each output group spans at most seven source pixels for this exact
// geometry. Select both pairs of taps from a single bounded 32-byte read.
struct HomeColumn {
  unsigned offset;
  uint8x16_t left, right, weight;
  void Init(float x0, float x1, unsigned x) {
    uint8_t ix[16], mix[16];
    const unsigned first = Axis(x0, x1, x, kW, kWallWidth).first;
    const unsigned base = first < kWallWidth - 8 ? first : kWallWidth - 8;
    offset = 4 * base;
    for (unsigned j = 0; j < 4; ++j) {
      const auto tap = Axis(x0, x1, x + j, kW, kWallWidth);
      for (unsigned c = 0; c < 4; ++c) {
        ix[4*j+c] = static_cast<uint8_t>((tap.first - base)*4 + c);
        mix[4*j+c] = tap.weight;
      }
    }
    left = vld1q_u8(ix);
    right = vaddq_u8(left, vdupq_n_u8(4));
    weight = vld1q_u8(mix);
  }
};

inline uint8x16_t Interpolate(uint8x16_t a, uint8x16_t b, uint8x16_t w) {
  auto part = [](uint8x8_t u, uint8x8_t v, uint8x8_t t) {
    const auto p = vmlal_u8(vmull_u8(u, vmvn_u8(t)), v, t);
    const auto bias = vaddq_u16(p, vdupq_n_u16(128));
    return vshrn_n_u16(vsraq_n_u16(bias, bias, 8), 8);
  };
  return vcombine_u8(part(vget_low_u8(a), vget_low_u8(b), vget_low_u8(w)),
                     part(vget_high_u8(a), vget_high_u8(b), vget_high_u8(w)));
}

inline uint8x16_t Horizontal(const uint8_t *src, const HomeColumn& c) {
  const auto v = vld1q_u8_x2(src + c.offset);
  return Interpolate(vqtbl2q_u8(v, c.left), vqtbl2q_u8(v, c.right), c.weight);
}

inline uint8x16_t BlendHome(uint8x16_t src, uint8x16_t bg) {
  const uint8x16_t alpha = {3,3,3,3,7,7,7,7,11,11,11,11,15,15,15,15};
  return Over(src, bg, vmvnq_u8(vqtbl1q_u8(src, alpha)));
}

struct HomePainter {
  HomeColumn columns[kW / 4];
  float top, bottom;

  bool Setup(float x0, float y0, float x1, float y1) {
    if (!(x0 >= 0 && x1 <= kWallWidth && x1 > x0 &&
          y0 >= 0 && y1 <= kWallHeight && y1 > y0)) return false;
    top = y0;
    bottom = y1;
    for (unsigned i = 0; i < kW/4; ++i) columns[i].Init(x0, x1, i*4);
    return true;
  }

  void Draw(uint8_t *out, const uint8_t *wall, const uint8_t *app,
            const uint8_t *status, const uint8_t *taskbar) const {
    const uint8x16_t order = {2,1,0,3,6,5,4,7,10,9,8,11,14,13,12,15};
    const auto solid = vreinterpretq_u8_u32(vdupq_n_u32(0xff000000));
    for (unsigned y = 0; y < kH; ++y) {
      const auto tap = Axis(top, bottom, y, kH, kWallHeight);
      const auto *row = wall + tap.first * kWallStride;
      const auto weight = vdupq_n_u8(tap.weight);
      const uint8_t *bar = y < 48 ? status + y*kStride :
                           y >= 1780 ? taskbar + (y-1780)*kStride : nullptr;
      for (unsigned i = 0; i < kW/4; ++i) {
        const unsigned offset = y*kStride + i*16;
        auto bg = Interpolate(Horizontal(row, columns[i]),
                              Horizontal(row + kWallStride, columns[i]), weight);
        auto pixel = BlendHome(vld1q_u8(app + offset), bg);
        if (bar) pixel = BlendHome(vld1q_u8(bar + i*16), pixel);
        vst1q_u8(out + offset, vorrq_u8(vqtbl1q_u8(pixel, order), solid));
      }
    }
  }
};
