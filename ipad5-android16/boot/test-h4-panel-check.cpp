#include "h4-panel-check.h"

#include <cassert>
#include <cerrno>
#include <cstdio>
#include <memory>

struct State {
    std::shared_ptr<int> composition;
    bool test_only;
    int color;
};

struct Atomic {
    int result = 0;
    int tests = 0;
    int ExecuteAtomicCommit(State& state) {
        assert(state.test_only && state.composition && state.color == 17);
        ++tests;
        // The test call may change its arguments. The real present must
        // still use the original framebuffer and metadata.
        state.color = -1;
        state.composition.reset();
        return result;
    }
};

int main() {
    Atomic drm;
    auto plan = std::make_shared<int>(42);
    State candidate{plan, false, 17};
    std::optional<State> pending;
    using android::h4::CheckPanel;
    assert(CheckPanel(candidate, drm, pending));
    assert(drm.tests == 1 && pending && !pending->test_only);
    assert(pending->composition == plan && pending->color == 17);
    for (int status : {-EINVAL, -ENOMEM, -EBUSY, 1}) {
        drm.result = status;
        pending = candidate;
        assert(!CheckPanel(candidate, drm, pending));
        assert(!pending);
    }
    pending = candidate;
    assert(!CheckPanel(State{nullptr, false, 17}, drm, pending));
    assert(!pending && drm.tests == 5);
    pending = candidate;
    assert(!CheckPanel(State{plan, true, 17}, drm, pending));
    assert(!pending && drm.tests == 5);
    assert(plan.use_count() == 2);
    puts("PASS ADBE test-only approval, exact plan retention and rejection fallback");
}
