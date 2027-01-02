#include <chrono>
static void check_scroll_tiles() {
  constexpr unsigned total = (1814-48)*12;
  std::vector<uint8_t> base(kStride*kH, 0x56), status(48*kStride), task(234*kStride);
  std::vector<uint8_t> out(base.size()+128, 0xcd), want(out);
  std::vector<uint32_t> keys(total+2, 0xfeedface);
  auto draw = [&](bool valid) {
    return PaintScroll(out.data()+64, base.data(), status.data(), task.data(), keys.data()+1, valid);
  };
  auto reference = [&] {
    PaintBars(want.data()+64,base.data(),status.data(),task.data(),234,false);
  };
  auto verify = [&](unsigned expected, bool valid = true) {
    reference();
    assert(draw(valid) == expected && out == want);
    assert(keys.front() == 0xfeedface && keys.back() == 0xfeedface);
  };
  verify(0, false);
  std::fill(task.begin(),task.end(),0x38);
  std::fill(status.begin(),status.end(),0x95);
  verify(total);
  for (unsigned i=0; i<512; ++i) {
    auto *src = base.data()+48*kStride;
    src[i] ^= 1;
    assert(!ScrollKey(src));
    src[i] ^= 1;
  }
  for (unsigned off : {48*kStride,48*kStride+511,48*kStride+512,1814*kStride-1}) {
    base[off] ^= 1;
    verify(total-1);
    base[off] ^= 1;
    verify(total-1);
  }
  std::fill(base.begin()+48*kStride,base.begin()+48*kStride+512,0);
  verify(total-1);
  verify(total);
  std::fill(out.begin()+64,out.end()-64,0x7b);
  verify(0, false);
  puts("PASS 512 single-byte mutations, tile boundaries, changing bars, guards and invalidation");
  // Alternate the order of two independent targets. Scroll text-like bands
  // through a flat background and require exact output after every step.
  std::vector<double> before, after;
  using Clock = std::chrono::steady_clock;
  for (unsigned f=0; f<25; ++f) {
    for (unsigned y=48; y<1814; ++y) {
      auto *p = base.data()+y*kStride;
      std::fill(p,p+kStride,0xfa);
      if ((y+f*19)%145 < 48)
        for (unsigned i=364; i<3552; ++i) p[i]=uint8_t(i*y+f);
    }
    auto ref = [&] {
      auto start = Clock::now();
      reference();
      before.push_back(std::chrono::duration<double,std::milli>(Clock::now()-start).count());
    };
    auto candidate = [&] {
      auto start = Clock::now();
      unsigned saved = draw(true);
      after.push_back(std::chrono::duration<double,std::milli>(Clock::now()-start).count());
      assert(f ? saved>total/2 : !saved);
    };
    if (f%2) {ref(); candidate();} else {candidate(); ref();}
    assert(out == want);
  }
  std::sort(before.begin(), before.end());
  std::sort(after.begin(), after.end());
  printf("PASS 25 scrolling panels, median reference %.3f ms and tiled %.3f ms\n", before[12], after[12]);
  for (unsigned i=0; i<base.size(); ++i) base[i] = uint8_t(i/5+i*3);
  verify(0);
  verify(0);

  // Exercise three independently owned outputs, with non-cyclic selection.
  // A splash invalidates tile state only on the target that it overwrites.
  struct Target {
    std::vector<uint8_t> image;
    std::vector<uint32_t> colors;
    bool valid = false;
    Target() : image(kStride*kH+128, 0xcd), colors((1814-48)*12) {}
  } targets[3];
  auto panel = [&](int slot, bool splash, unsigned expected) {
    auto &target = targets[slot];
    auto *dest = target.image.data()+64;
    std::fill(base.begin(),base.end(),splash ? 0x33 : 0x50+slot);
    status[17] ^= 0x32;
    task[39] ^= 0x15;
    reference();
    if (splash) {
      PaintBars(dest,base.data(),status.data(),task.data(),234,false);
    } else {
      assert(PaintScroll(dest,base.data(),status.data(),task.data(),
                         target.colors.data(),target.valid) == expected);
    }
    target.valid = !splash;
    assert(target.image == want);
  };
  for (int slot : {0,1,2}) panel(slot,false,0);
  for (int slot : {1,0,2,0}) panel(slot,false,total);
  panel(1,true,0);
  panel(2,false,total);
  panel(1,false,0);
  panel(0,false,total);
  panel(1,false,total);
  puts("PASS independent tile history across three targets and a splash overwrite");
}
