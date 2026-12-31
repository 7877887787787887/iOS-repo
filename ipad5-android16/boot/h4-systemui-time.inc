// Disposable VM timing only. No surface names, shader data or handles.
#include <cstring>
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
public:
    explicit H4Span(const char *name) : label(name)
    {
        if(enabled())
        {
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
        if(used >= 0)
            __android_log_print(4, "J72UiGpu", "%s %lld %lld %lld", label, begin, end, used);
    }
};
}
