#include "h4-copy-release.h"

#include <cassert>

int main() {
  using History = android::h4::CopyRelease;
  History copies;
  auto a = std::make_shared<int>(11);
  auto b = std::make_shared<int>(12);
  auto c = std::make_shared<int>(13);
  int probes = 0;
  auto ready = [&probes](int fd) {
    ++probes;
    return fd == 11;
  };
  auto submit = [&](bool copied, const History::Fence& fence) {
    auto prior = copies.Take();
    return copies.Presented(copied, prior, fence, ready);
  };

  assert(submit(true, a) == a && probes == 0);
  assert(submit(true, b) == a && probes == 1);
  assert(submit(true, c) == c && probes == 2);  // prior signal pending
  assert(submit(false, a) == a && probes == 2);
  assert(submit(true, b) == b && probes == 2);  // returning to copy
  assert(submit(true, a) == a && probes == 3);
  copies.Reset();  // power change or deinit
  assert(submit(true, c) == c && probes == 3);
  assert(submit(true, a) == a && probes == 4);
  assert(copies.Take() == a);  // failed present consumes old history
  assert(submit(true, b) == b && probes == 4);
  assert(!submit(true, {}) && probes == 4);
  assert(submit(true, a) == a && probes == 4);
  assert(submit(true, a) == a && probes == 4);  // identical descriptor
  assert(*submit(true, std::make_shared<int>(-1)) == -1 && probes == 4);
  assert(submit(true, a) == a && probes == 4);
  assert(submit(false, c) == c && probes == 4);
  assert(!copies.Take());
  assert(a.use_count() == 1 && b.use_count() == 1 && c.use_count() == 1);
}
