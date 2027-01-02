// Compile the actual band scheduler on the host, including a failed start.
#include <atomic>
#include <cassert>
#include <cerrno>
#include <chrono>
#include <condition_variable>
#include <cstdio>
#include <mutex>
#include <pthread.h>
#include <thread>

constexpr unsigned kH = 2048;
static bool fail_start;
static int start_thread(pthread_t *thread, const pthread_attr_t *attrs,
                        void *(*entry)(void *), void *arg) {
  return fail_start ? EAGAIN : pthread_create(thread, attrs, entry, arg);
}
#define pthread_create start_thread
#include "h4-bands.inc"
#undef pthread_create

int main() {
  const auto caller = std::this_thread::get_id();
  unsigned shared = 0;
  for (unsigned lifetime = 0; lifetime < 16; ++lifetime) {
    fail_start = lifetime % 4 == 0;
    BandWorker worker;
    for (unsigned frame = 0; frame < 256; ++frame) {
      std::atomic<unsigned> visits[kH]{};
      std::atomic<unsigned> helper{0};
      auto draw = [&](unsigned first, unsigned end) {
        assert(first < end && end <= kH);
        if (fail_start) {
          assert(!first && end == kH && std::this_thread::get_id() == caller);
        } else {
          assert(first % 64 == 0 && end-first == 64);
          if (std::this_thread::get_id() != caller) ++helper;
          if (frame % 32 == 0 && first == 0)
            std::this_thread::sleep_for(std::chrono::microseconds(100));
        }
        for (unsigned y = first; y < end; ++y) ++visits[y];
      };
      auto count = worker.Run(draw);
      assert(count == helper && count <= 32);
      if (count && count < 32) ++shared;
      for (auto& n : visits) assert(n == 1);
    }
  }
  assert(shared);
  printf("PASS 4096 draws including fallback, 16 worker lifetimes, %u shared draws\n", shared);
}
