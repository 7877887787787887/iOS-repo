// SPDX-License-Identifier: Apache-2.0
// Read-only Orchard test of the device port's Android health input readers.
#include "battery.h"
#include <iostream>
#include <thread>
#include <chrono>

int main() {
    std::ifstream board("/sys/firmware/devicetree/base/compatible", std::ios::binary);
    std::string device, chip;
    if (!std::getline(board, device, '\0') || !std::getline(board, chip, '\0') ||
        device != "apple,j72t" || chip != "apple,s8003") {
        std::cerr << "Expected apple,j72t and apple,s8003\n";
        return 1;
    }
    using j72s::power::Source;
    const j72s::power::PowerSupplies supplies;
    const j72s::Battery battery;
    int first = 0, last = 0, positive = 0;
    constexpr int samples = 13;
    for (int i = 0; i < samples; ++i) {
        if (i) std::this_thread::sleep_for(std::chrono::seconds(5));
        j72s::BatteryReading gauge;
        const auto input = supplies.lightning();
        const auto charge = supplies.chargeUah();
        const auto current = supplies.batteryInt("current_now");
        const auto level = supplies.capacity();
        if (!input || !charge || !current || !level || !battery.read(gauge) ||
            gauge.status.empty() || gauge.voltageMicrovolts <= 0 ||
            gauge.capacity != *level || !supplies.batteryInt("temp")) {
            std::cerr << "Missing or inconsistent power readings at sample " << i << '\n';
            return 2;
        }
        if (!i) first = *charge;
        last = *charge;
        const auto source = input->source;
        if (source != Source::Offline && gauge.status == "Charging" && *current > 0)
            ++positive;
        std::cout << (source == Source::Usb ? "USB" : source == Source::Dedicated ? "AC" :
                      source == Source::Dock ? "Dock" : "Offline")
                  << " grant_uA=" << input->maxCurrentMicroamps << " " << gauge.status
                  << " level=" << *level << " current_uA=" << *current
                  << " charge_uAh=" << last << " voltage_uV=" << gauge.voltageMicrovolts
                  << " temp_deciC=" << gauge.temperatureDeciC << std::endl;
    }
    std::cout << "valid_samples=" << samples << " charging_samples=" << positive
              << " delta_uAh=" << last - first << std::endl;
    return 0;  // Success means the readers worked, regardless of charge direction.
}
