# The J72t image has a read-only vendor firmware directory. Configure
# the built-in loader before Android init starts the vendor modules.
progress firmware-path
fw=/sys/module/firmware_class/parameters/path
[ -w "$fw" ]
[ -z "$("$bb" cat "$fw")" ] || [ "$("$bb" cat "$fw")" = /vendor/firmware ]
printf '%s' /vendor/firmware > "$fw"
[ "$("$bb" cat "$fw")" = /vendor/firmware ]
