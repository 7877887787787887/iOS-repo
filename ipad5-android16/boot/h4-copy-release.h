// H4 CPU composition only. Keep the presentation fence on the scanout
// target. For input layers use the last completed copy's fence only
// when neither of the two consecutive plans scans out an input buffer.
#pragma once

#include <memory>
#include <utility>

namespace android::h4 {
class CopyRelease {
 public:
  using Fence = std::shared_ptr<int>;

  // Consume the history before any operation that could fail. Only the
  // successful completion path may install the next fence.
  Fence Take() { return std::exchange(last_, {}); }
  void Reset() { last_.reset(); }

  template <typename Ready>
  Fence Presented(bool copied, const Fence& prior, const Fence& current,
                  Ready ready) {
    Reset();
    if (!copied || !current || *current < 0) return current;
    last_ = current;
    if (!prior || *prior < 0 || *prior == *current || !ready(*prior))
      return current;
    return prior;
  }

 private:
  Fence last_;
};
}  // namespace android::h4
