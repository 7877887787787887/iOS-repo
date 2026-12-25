// Standalone ARM64 contract test for the J72t IPower implementation.
#define main j72t_service_entry
#include "j72t-ui-product/android-stage/power/service.cpp"
#undef main
#include <android/binder_parcel.h>
#include <cstdio>

#define CHECK(x) do { if (!(x)) { std::printf("J72T_POWER_FAIL line=%d\n", __LINE__); return 1; } } while (0)

int main() {
    using namespace aidl::android::hardware::power;
    auto service = ndk::SharedRefBase::make<BoardPower>();
    auto power = IPower::fromBinder(service->asBinder());
    CHECK(power != nullptr);
    SupportInfo support;
    support.usesSessions = true;
    support.headroom.isCpuSupported = true;
    CHECK(power->getSupportInfo(&support).isOk());
    ndk::ScopedAParcel parcel(AParcel_create());
    CHECK(parcel.get());
    CHECK(support.writeToParcel(parcel.get()) == STATUS_OK);
    CHECK(AParcel_setDataPosition(parcel.get(), 0) == STATUS_OK);
    SupportInfo decoded;
    CHECK(decoded.readFromParcel(parcel.get()) == STATUS_OK);
    CHECK(!decoded.usesSessions && decoded.boosts == 0 && decoded.modes == 0);
    CHECK(!decoded.headroom.isCpuSupported && !decoded.headroom.isGpuSupported);
    CHECK(!decoded.compositionData.isSupported);
    bool answer = true;
    CHECK(power->isModeSupported(Mode::SUSTAINED_PERFORMANCE, &answer).isOk() && !answer);
    answer = true;
    CHECK(power->isBoostSupported(Boost::INTERACTION, &answer).isOk() && !answer);
    int64_t rate = 0;
    CHECK(power->getHintSessionPreferredRate(&rate).getExceptionCode() == EX_UNSUPPORTED_OPERATION);
    std::puts("J72T_POWER_PASS binder interface, SupportInfo parcel, headroom, modes, boosts, hint rate");
    return 0;
}
