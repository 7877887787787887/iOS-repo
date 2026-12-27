; Private Android 16 userdebug trial. Keep system and vendor loop mounts read-only.
; First-stage init creates loop nodes on tmpfs before enforcing their file contexts.
; Permit the stock transition to loop_device. Never grant vold access to arbitrary tmpfs.
(allow init_202504 loop_device_202504 (blk_file (relabelto)))
; cfg80211 inserts its compiled certificates into the module's own regulatory keyring.
; The kernel worker searches that ring to validate the signed regulatory database.
(allow vendor_modprobe_202504 self (key (write)))
(allow kernel_202504 vendor_modprobe_202504 (key (search)))
; SwiftShader generates native code in the two graphics services. Test profile only.
(allow surfaceflinger self (process (execmem)))
(allow bootanim self (process (execmem)))
; Read the single public allocator diagnostic property only.
(type vendor_j72t_gbm_prop)
(roletype object_r vendor_j72t_gbm_prop)
(typeattributeset property_type (vendor_j72t_gbm_prop))
(typeattributeset vendor_property_type (vendor_j72t_gbm_prop))
(typeattributeset vendor_restricted_property_type (vendor_j72t_gbm_prop))
(allow surfaceflinger_202504 vendor_j72t_gbm_prop (file (read getattr map open)))
(allow system_server_202504 vendor_j72t_gbm_prop (file (read getattr map open)))
(allow bootanim_202504 vendor_j72t_gbm_prop (file (read getattr map open)))
(allow system_app_202504 vendor_j72t_gbm_prop (file (read getattr map open)))
(allow platform_app_202504 vendor_j72t_gbm_prop (file (read getattr map open)))
; Actual physical wake-source paths. Use Android's existing read-only statistics policy.
(genfscon sysfs "/devices/platform/soc/20c900000.bus/20c100000.usbdev/wakeup" (u object_r sysfs_wakeup ((s0) (s0))))
(genfscon sysfs "/devices/platform/soc/20a110000.i2c/i2c-0/0-003c/20a110000.i2c:pmic@3c:charger@180/power_supply/lightning/wakeup1" (u object_r sysfs_wakeup ((s0) (s0))))
(genfscon sysfs "/devices/platform/soc/20a110000.i2c/i2c-0/0-003c/20a110000.i2c:pmic@3c:charger@180/wakeup" (u object_r sysfs_wakeup ((s0) (s0))))
(genfscon sysfs "/devices/platform/soc/20a110000.i2c/i2c-0/0-003c/20a110000.i2c:pmic@3c:rtc@500/wakeup" (u object_r sysfs_wakeup ((s0) (s0))))
(genfscon sysfs "/devices/platform/soc/20a110000.i2c/i2c-0/0-003c/20a110000.i2c:pmic@3c:rtc@500/rtc/rtc0/alarmtimer.0.auto/wakeup" (u object_r sysfs_wakeup ((s0) (s0))))
(genfscon sysfs "/devices/platform/gpio-keys/wakeup" (u object_r sysfs_wakeup ((s0) (s0))))
(genfscon sysfs "/devices/platform/soc/610000000.pcie/pci0000:00/0000:00:01.0/0000:02:00.0/wakeup" (u object_r sysfs_wakeup ((s0) (s0))))
