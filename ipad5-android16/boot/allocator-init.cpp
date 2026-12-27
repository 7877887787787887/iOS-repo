// Android 16 minigbm driver initialization only. No service or Binder registration.
#include <memory>
#include <stdio.h>

// Public entry points from cros_gralloc_driver.h in this pinned vendor build.
// No private layout or driver construction is used by the probe.
class cros_gralloc_driver {
public:
    static std::shared_ptr<cros_gralloc_driver> get_instance();
    bool is_initialized();
};

int main() {
    auto driver = cros_gralloc_driver::get_instance();
    if (!driver || !driver->is_initialized()) {
        puts("NO_DRIVER");
        return 1;
    }
    puts("DRIVER_INITIALIZED");
    return 0;
}
