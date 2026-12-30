// For the disposable two-core VM only. Record no shader text, buffer
// contents, application names, task IDs, object handles or addresses.
#include <time.h>
extern "C" int __android_log_print(int, const char *, const char *, ...);

namespace {
class H4Span {
    const char *label;
    long long begin;
    long long cpu;
    static long long stamp(clockid_t id)
    {
        timespec ts = {};
        if(clock_gettime(id, &ts) != 0) return 0;
        return ts.tv_sec * 1000000LL + ts.tv_nsec / 1000;
    }
public:
    explicit H4Span(const char *name)
        : label(name), begin(stamp(CLOCK_BOOTTIME)), cpu(stamp(CLOCK_THREAD_CPUTIME_ID)) {}
    ~H4Span()
    {
        const long long end = stamp(CLOCK_BOOTTIME);
        if(begin && end - begin >= 8000 && cpu)
        {
            const long long used = stamp(CLOCK_THREAD_CPUTIME_ID) - cpu;
            if(used >= 0)
                __android_log_print(4, "J72GpuTime", "%s %lld %lld %lld", label, begin, end, used);
        }
    }
};
}
