/* VM-only shim: simulate the missing Android property service while testing
 * the real Binder service manager. Never ship or install this library. */
#include <chrono>
#include <cstring>
#include <dlfcn.h>
#include <string>
#include <sys/system_properties.h>

extern "C" __attribute__((visibility("default")))
int __system_property_get(const char *name, char *value)
{
    if (name && !std::strcmp(name, "servicemanager.ready")) {
        std::memcpy(value, "true", 5); return 4;
    }
    auto real = reinterpret_cast<int (*)(const char *, char *)>(dlsym(RTLD_NEXT, "__system_property_get"));
    return real ? real(name, value) : 0;
}
namespace android::base {
__attribute__((visibility("default")))
bool WaitForProperty(const std::string &name, const std::string &value,
                     std::chrono::milliseconds timeout)
{
    if (name == "servicemanager.ready" && value == "true") return true;
    using fn = bool (*)(const std::string &, const std::string &, std::chrono::milliseconds);
    auto real = reinterpret_cast<fn>(dlsym(RTLD_NEXT,
        "_ZN7android4base15WaitForPropertyERKNSt3__112basic_stringIcNS1_11char_traitsIcEENS1_9allocatorIcEEEES9_NS1_6chrono8durationIxNS1_5ratioILl1ELl1000EEEEE"));
    return real && real(name, value, timeout);
}
}
