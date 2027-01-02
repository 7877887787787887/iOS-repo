// Validate a single prepared ADBE composition before accepting device layers.
// Keep the validated state separate from any ioctl side effects on test args.
#pragma once

#include <optional>
#include <utility>

namespace android::h4 {
template <class Args, class Manager>
bool CheckPanel(Args candidate, Manager& manager, std::optional<Args>& prepared) {
  prepared.reset();
  if (!candidate.composition || candidate.test_only) return false;
  auto test = candidate;
  test.test_only = true;
  if (manager.ExecuteAtomicCommit(test) != 0) return false;
  prepared.emplace(std::move(candidate));
  return true;
}
}  // namespace android::h4
