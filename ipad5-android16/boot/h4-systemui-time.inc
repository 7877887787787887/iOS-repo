// Disposable VM timing only. No surface names, shader data or handles.
#include <cstring>
#include <cerrno>
#include <cstdio>
#include <sys/resource.h>
#include <fcntl.h>
#include <time.h>
#include <unistd.h>
extern "C" int __android_log_print(int, const char *, const char *, ...);

namespace {
class H4Span {
    const char *label;
    long long begin = 0;
    long long cpu = 0;
    static bool enabled()
    {
        static const bool selected = []() {
            constexpr char expected[] = "com.android.systemui";
            char name[sizeof(expected)] = {};
            int fd = open("/proc/self/cmdline", O_RDONLY | O_CLOEXEC);
            if(fd < 0) return false;
            auto n = read(fd, name, sizeof(name));
            close(fd);
            return n == sizeof(name) && std::memcmp(expected, name, sizeof(name)) == 0;
        }();
        return selected;
    }
    static long long stamp(clockid_t id)
    {
        timespec ts = {};
        if(clock_gettime(id, &ts) != 0) return 0;
        return ts.tv_sec * 1000000LL + ts.tv_nsec / 1000;
    }
    // Bracket compiler work with snapshots of this thread alone. The first
    // counter is sampled separately with CLOCK_THREAD_CPUTIME_ID above.
    struct Snapshot {
        long long wait = -1;
        long long slices = -1;
        int priority = 99;
        void sample()
        {
            int saved = errno;
            int fd = open("/proc/thread-self/schedstat", O_RDONLY | O_CLOEXEC);
            if(fd >= 0)
            {
                char bytes[128] = {};
                ssize_t n = read(fd, bytes, sizeof(bytes)-1);
                close(fd);
                long long run, queued, count;
                if(n > 0 && sscanf(bytes, "%lld %lld %lld", &run, &queued, &count) == 3)
                {
                    wait = queued;
                    slices = count;
                }
            }
            errno = 0;
            int value = getpriority(PRIO_PROCESS, 0);
            if(!errno) priority = value;
            errno = saved;
        }
    };
    Snapshot before;
    long long outer = 0;
public:
    explicit H4Span(const char *name) : label(name)
    {
        if(enabled())
        {
            if(!std::strcmp(label, "jit") || !std::strcmp(label, "opt"))
            {
                outer = stamp(CLOCK_MONOTONIC);
                before.sample();
            }
            begin = stamp(CLOCK_MONOTONIC);
            cpu = stamp(CLOCK_THREAD_CPUTIME_ID);
        }
    }
    ~H4Span()
    {
        if(!begin || !cpu) return;
        const long long end = stamp(CLOCK_MONOTONIC);
        if(end - begin < 8000) return;
        const long long used = stamp(CLOCK_THREAD_CPUTIME_ID) - cpu;
        if(outer && used >= 0)
        {
            Snapshot after;
            after.sample();
            const long long overhead = (begin - outer) + (stamp(CLOCK_MONOTONIC) - end);
            const bool valid = before.wait >= 0 && after.wait >= before.wait &&
                               before.slices >= 0 && after.slices >= before.slices;
            __android_log_print(4, "J72UiSched", "%s %lld %lld %lld %lld %lld %d %d",
                                label, begin, end, valid ? (after.wait - before.wait) / 1000 : -1LL,
                                valid ? after.slices - before.slices : -1LL, overhead,
                                before.priority, after.priority);
        }
        if(used >= 0)
            __android_log_print(4, "J72UiGpu", "%s %lld %lld %lld", label, begin, end, used);
    }
};
}
