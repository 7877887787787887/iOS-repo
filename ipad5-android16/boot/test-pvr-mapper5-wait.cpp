#include "pvr-mapper5-wait.h"
#include <cassert>

int main() {
    using namespace std::chrono_literals;
    J72MapperWait budget;
    const J72MapperWait::Time t{};
    assert(!budget.begin());
    assert(!budget.extend(false, t, t + 50ms));
    budget.finish(false);
    assert(!budget.begin());  // a failed cold start cannot grant extra time
    budget.finish(true);
    assert(budget.begin());
    assert(!budget.begin());  // competing requests use the shorter wait
    assert(!budget.extend(true, t, t + 50ms));
    budget.finish(true);
    budget.finish(true);
    assert(budget.begin());
    assert(!budget.extend(true, t, t + 49ms));
    assert(!budget.extend(true, t, t + 150ms));
    assert(budget.extend(true, t, t + 50ms));
    budget.finish(true);
    assert(budget.begin());
    assert(!budget.extend(true, t + 999ms, t + 1049ms));
    budget.finish(true);
    assert(budget.begin());
    assert(budget.extend(true, t + 1s, t + 1050ms));
    budget.finish(false);
    for (int i = 0; i < 12; ++i) {
        assert(!budget.begin());
        assert(!budget.extend(false, t + 5s, t + 5050ms));
        budget.finish(false);
    }
    assert(!budget.begin());
    budget.finish(true);
    assert(budget.begin());
    assert(budget.extend(true, t + 6s, t + 6100ms));
    budget.finish(true);
}
