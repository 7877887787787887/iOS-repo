// A single helper per display. Both painters take disjoint bands from a
// shared queue. No pixels or buffer references survive a return from Run.
class BandWorker {
  static constexpr unsigned kRows = 64;
  static_assert(kH % kRows == 0);

  struct Job {
    std::atomic<unsigned> next{0};
    void *context;
    void (*paint)(void *, unsigned, unsigned);

    unsigned Drain() {
      unsigned count = 0;
      for (;;) {
        unsigned y = next.fetch_add(kRows, std::memory_order_relaxed);
        if (y >= kH) return count;
        paint(context, y, y + kRows);
        ++count;
      }
    }
  };

  pthread_t thread_{};
  std::mutex mutex_;
  std::condition_variable changed_;
  Job *job_ = nullptr;
  bool stop_ = false;
  bool active_ = false;
  unsigned taken_ = 0;
  bool ready_ = false;

  void Loop() {
    std::unique_lock<std::mutex> lock(mutex_);
    while (true) {
      changed_.wait(lock, [this]{ return stop_ || job_; });
      if (stop_) return;
      Job *job = job_;
      job_ = nullptr;
      active_ = true;
      lock.unlock();
      unsigned count = job->Drain();
      lock.lock();
      taken_ = count;
      active_ = false;
      changed_.notify_one();
    }
  }

 public:
  BandWorker() {
    ready_ = pthread_create(&thread_, nullptr, [](void *p) -> void * {
      static_cast<BandWorker *>(p)->Loop();
      return nullptr;
    }, this) == 0;
  }
  BandWorker(const BandWorker&) = delete;
  BandWorker& operator=(const BandWorker&) = delete;

  ~BandWorker() {
    if (!ready_) return;
    {
      std::lock_guard<std::mutex> lock(mutex_);
      stop_ = true;
      changed_.notify_one();
    }
    pthread_join(thread_, nullptr);
  }

  // HWC serializes access to each display's painter and its source geometry.
  // The caller can drain the whole queue if thread creation or wakeup is late.
  template <class PaintRows>
  unsigned Run(PaintRows& paint) {
    if (!ready_) {
      paint(0, kH);
      return 0;
    }
    Job job;
    job.context = &paint;
    job.paint = [](void *ctx, unsigned first, unsigned end) {
      (*static_cast<PaintRows *>(ctx))(first, end);
    };
    {
      std::lock_guard<std::mutex> lock(mutex_);
      taken_ = 0;
      job_ = &job;
      changed_.notify_one();
    }
    job.Drain();
    std::unique_lock<std::mutex> lock(mutex_);
    job_ = nullptr;
    changed_.wait(lock, [this]{ return !active_; });
    return taken_;
  }
};
