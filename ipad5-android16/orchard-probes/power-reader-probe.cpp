#include "power_supply.h"
#include <iostream>

int main() {
    const j72s::power::PowerSupplies supplies;
    const auto capacity = supplies.capacity();
    const auto charge = supplies.chargeUah();
    const auto current = supplies.batteryInt("current_now");
    const auto lightning = supplies.lightning();
    if (!capacity || !charge || !current || !lightning) {
        std::cerr << "A required power reading is unavailable\n";
        return 1;
    }
    std::cout << "capacity_percent=" << *capacity
              << " charge_uah=" << *charge
              << " battery_current_ua=" << *current
              << " source_enum=" << static_cast<int>(lightning->source)
              << " input_limit_ua=" << lightning->maxCurrentMicroamps << '\n';
    return 0;
}
