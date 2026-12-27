; J72t boot, Android 16 with Linux 7.3. Restrict firmware to the board files.
(allow kernel_202504 vendor_j72t_firmware_file (system (firmware_load)))
; Only the confirmed display and GPU discovery files need graphics labels.
(genfscon sysfs "/devices/platform/soc/206200000.display-controller/uevent" (u object_r sysfs_gpu ((s0) (s0))))
(genfscon sysfs "/devices/platform/soc/201000000.gpu/uevent" (u object_r sysfs_gpu ((s0) (s0))))
; The sensor service reads this name to distinguish the PMIC ADC from the light sensor.
(genfscon sysfs "/devices/platform/soc/20a110000.i2c/i2c-0/0-003c/20a110000.i2c:pmic@3c:adc@4000/iio:device0/name" (u object_r vendor_sysfs_j72s_iio ((s0) (s0))))
; Read-only graphics options under vendor.mesa.*. No general vendor property access.
(type vendor_j72t_mesa_prop)
(roletype object_r vendor_j72t_mesa_prop)
(typeattributeset property_type (vendor_j72t_mesa_prop))
(typeattributeset vendor_property_type (vendor_j72t_mesa_prop))
(typeattributeset vendor_restricted_property_type (vendor_j72t_mesa_prop))
(allow surfaceflinger_202504 vendor_j72t_mesa_prop (file (read getattr map open)))
