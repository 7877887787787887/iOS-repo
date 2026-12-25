// The J72t kernel owns frequency scaling and the Lightning current limit.
// Advertise only capabilities that the board can actually implement.
#include <aidl/android/hardware/power/BnPower.h>
#include <android/binder_manager.h>
#include <android/binder_process.h>
#include <cstdlib>

namespace {
using namespace aidl::android::hardware::power;
using Status = ndk::ScopedAStatus;

class BoardPower final : public BnPower {
    static Status unsupported() {
        return Status::fromExceptionCode(EX_UNSUPPORTED_OPERATION);
    }

  public:
    Status getSupportInfo(SupportInfo* out) override {
        *out = SupportInfo{};
        out->compositionData.maxBatchSize = 1;
        return Status::ok();
    }

    Status isModeSupported(Mode, bool* out) override {
        *out = false;
        return Status::ok();
    }
    Status isBoostSupported(Boost, bool* out) override {
        *out = false;
        return Status::ok();
    }

    // These notifications are one-way. There are no active modes or sessions.
    Status setMode(Mode, bool) override { return Status::ok(); }
    Status setBoost(Boost, int32_t) override { return Status::ok(); }
    Status closeSessionChannel(int32_t, int32_t) override { return Status::ok(); }
    Status sendCompositionData(const std::vector<CompositionData>&) override {
        return Status::ok();
    }
    Status sendCompositionUpdate(const CompositionUpdate&) override { return Status::ok(); }

    Status getHintSessionPreferredRate(int64_t*) override { return unsupported(); }
    Status createHintSession(int32_t, int32_t, const std::vector<int32_t>&, int64_t,
                             std::shared_ptr<IPowerHintSession>*) override {
        return unsupported();
    }
    Status createHintSessionWithConfig(int32_t, int32_t, const std::vector<int32_t>&,
                                       int64_t, SessionTag, SessionConfig*,
                                       std::shared_ptr<IPowerHintSession>*) override {
        return unsupported();
    }
    Status getSessionChannel(int32_t, int32_t, ChannelConfig*) override { return unsupported(); }
    Status getCpuHeadroom(const CpuHeadroomParams&, CpuHeadroomResult*) override {
        return unsupported();
    }
    Status getGpuHeadroom(const GpuHeadroomParams&, GpuHeadroomResult*) override {
        return unsupported();
    }
};
}  // namespace

int main() {
    ABinderProcess_setThreadPoolMaxThreadCount(0);
    auto power = ndk::SharedRefBase::make<BoardPower>();
    const auto name = std::string(BoardPower::descriptor) + "/default";
    if (AServiceManager_addService(power->asBinder().get(), name.c_str()) != STATUS_OK) {
        return EXIT_FAILURE;
    }
    ABinderProcess_joinThreadPool();
    return EXIT_FAILURE;
}
