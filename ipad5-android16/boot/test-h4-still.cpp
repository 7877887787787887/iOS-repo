#include <cstring>
static void check_still() {
  std::vector<uint8_t> base(kStride*kH, 0x52);
  std::vector<uint8_t> status(kStride*48), task(kStride*268);
  std::vector<uint8_t> out(base.size()+128, 0x5b), want(out);
  uint32_t keys[kH]{};
  auto check = [&](unsigned bottom, bool raised, unsigned kept) {
    PaintBars(want.data()+64, base.data(), status.data(), task.data(), bottom, raised);
    assert(PaintStillBars(out.data()+64, base.data(), status.data(), task.data(),
                          bottom, raised, keys) == kept);
    assert(out == want);
  };
  check(268, false, 0);
  std::fill(status.begin(), status.end(), 0x55);
  std::fill(task.begin(), task.end(), 0x38);
  check(234, false, 1732);
  std::fill(base.begin()+1780*kStride, base.end(), 0x23);
  check(234, true, 1732);
  for (unsigned x : {0u, 15u, 16u, 63u, 64u, 255u, 256u, 3073u, kStride-2, kStride-1}) {
    auto& byte = base[1779*kStride+x];
    byte ^= 1;
    check(268, false, 1731);
    byte ^= 1;
    check(234, true, 1731);
  }
  std::fill(base.begin()+48*kStride, base.begin()+49*kStride, 0);
  check(234, false, 1731);
  check(268, false, 1732);
  for (unsigned i=0; i<kStride; ++i) {
    base[56*kStride+i] ^= 1;
    assert(!FlatKey(base.data()+56*kStride));
    base[56*kStride+i] ^= 1;
  }
  std::fill(out.begin()+64, out.end()-64, 0xa9);
  std::memset(keys, 0, sizeof(keys));
  check(268, false, 0);
  for (unsigned i=0; i<base.size(); ++i) base[i] = (i*7+i/71)%256;
  check(234, true, 0);
  puts("PASS all 6144 one-byte changes, bar motion, mixed rows and target reset");
}
