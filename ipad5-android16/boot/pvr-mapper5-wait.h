/* Protected by the resolver mutex. Never reuse an earlier mapper result. */
#pragma once
#include <chrono>

struct J72MapperWait {
    using Clock = std::chrono::steady_clock;
    using Time = Clock::time_point;
    static constexpr auto cap = std::chrono::milliseconds(150);
    static constexpr auto cooldown = std::chrono::seconds(1);

    bool begin() {
        const bool eligible = healthy && pending == 0;
        ++pending;
        return eligible;
    }

    bool extend(bool eligible, Time start, Time now) {
        if (!eligible || !healthy || pending != 1 || now < next ||
            now < start + std::chrono::milliseconds(50) || now >= start + cap)
            return false;
        next = now + cooldown;
        return true;
    }

    void finish(bool success) {
        --pending;
        healthy = success;
    }

private:
    unsigned pending = 0;
    bool healthy = false;
    Time next{};
};
