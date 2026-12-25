// Only run inside a disposable QEMU guest with no physical backlight.
#define main j72t_lights_entry
#include "j72t-ui-product/android-hal/lights/service.cpp"
#undef main
#include <cstdio>

int main() {
    // Refuse to touch a real panel, including one whose driver is still probing.
    std::ifstream input("/sys/firmware/devicetree/base/compatible");
    std::string board;
    if (!std::getline(input, board, '\0') || board != "linux,dummy-virt") return 1;
    auto lights = ndk::SharedRefBase::make<Lights>();
    auto client = light::ILights::fromBinder(lights->asBinder());
    if (!client) return 2;
    std::vector<light::HwLight> known;
    if (!client->getLights(&known).isOk() || known.size() != 1 ||
        known.front().type != light::LightType::BACKLIGHT) return 3;
    light::HwLightState state{};
    state.color = 0x00ffffff;
    state.flashMode = light::FlashMode::NONE;
    state.brightnessMode = light::BrightnessMode::USER;
    for (int id : {known.front().id, -1}) {
        const auto status = client->setLightState(id, state);
        if (status.getExceptionCode() != EX_UNSUPPORTED_OPERATION) return 4;
    }
    std::puts("J72T_LIGHTS_PASS missing panel and invalid light ID");
    return 0;
}
