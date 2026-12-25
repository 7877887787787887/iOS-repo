J72T_DEVICE_PATH := device/apple/j72t-port
include $(J72T_DEVICE_PATH)/vendor-inputs.mk

TARGET_ARCH := arm64
TARGET_ARCH_VARIANT := armv8-a
TARGET_CPU_ABI := arm64-v8a
TARGET_CPU_VARIANT := generic
TARGET_SUPPORTS_64_BIT_APPS := true
ifneq ($(filter j72t_ui j72t_desktop,$(TARGET_PRODUCT)),)
# The 32-bit app_process in AOSP has 4 KiB LOAD segments on this target.
# Keep the 16 KiB UI and the PowerVR driver on the same ARM64 ABI.
TARGET_SUPPORTS_32_BIT_APPS := false
else
TARGET_2ND_ARCH := arm
TARGET_2ND_ARCH_VARIANT := armv7-a-neon
TARGET_2ND_CPU_ABI := armeabi-v7a
TARGET_2ND_CPU_ABI2 := armeabi
TARGET_2ND_CPU_VARIANT := cortex-a15
TARGET_SUPPORTS_32_BIT_APPS := true
endif
TARGET_BOARD_PLATFORM := s8003
# The J72t kernel boots with CONFIG_ARM64_16K_PAGES. ELF alignment alone
# does not set the page size Android reports in its product properties.
TARGET_BOOTS_16K := true

TARGET_NO_BOOTLOADER := true
TARGET_NO_KERNEL := true
TARGET_COPY_OUT_VENDOR := vendor
BOARD_VENDORIMAGE_FILE_SYSTEM_TYPE := ext4
ifneq ($(filter j72t_ui j72t_desktop,$(TARGET_PRODUCT)),)
BOARD_SYSTEMIMAGE_FILE_SYSTEM_TYPE := ext4
# 1536 x 2048 native pixels give a 768 x 1024 dp portrait viewport.
TARGET_SCREEN_DENSITY := 320
# Reserve the mount point before init switches to the read-only system root.
# No metadata block device has been selected on this iPad.
BOARD_ROOT_EXTRA_FOLDERS += metadata
# Our separate kernel may start without BOARD_KERNEL_CMDLINE. Give its direct
# firmware loader the same vendor files through the standard Linux path.
BOARD_ROOT_EXTRA_SYMLINKS += /vendor/firmware:lib/firmware
endif
TARGET_USERIMAGES_SPARSE_EXT_DISABLED := true
DEVICE_MANIFEST_FILE := $(J72T_DEVICE_PATH)/manifest.xml

# The product uses the shared iPad 5 ALSA implementation in the AIDL audio APEX.
j72s_audio_sources := hardware/interfaces/audio/aidl/default/primary/alsa_endpoint.c \
    hardware/interfaces/audio/aidl/default/primary/alsa_endpoint.h \
    hardware/interfaces/audio/aidl/default/primary/alsa_controls.c \
    hardware/interfaces/audio/aidl/default/primary/alsa_controls.h
ifneq ($(wildcard $(j72s_audio_sources)),$(j72s_audio_sources))
$(error Stage the shared iPad 5 audio sources with scripts/stage-j72s-audio.sh)
endif

ifeq ($(J72S_ENABLE_WIRELESS_MODULES),true)
j72s_bluetooth_sources := hardware/interfaces/bluetooth/aidl/default/j72s_hci_transport.cpp \
    hardware/interfaces/bluetooth/aidl/default/j72s_hci_transport.h
ifneq ($(wildcard $(j72s_bluetooth_sources)),$(j72s_bluetooth_sources))
$(error Stage the shared iPad 5 Bluetooth sources with scripts/stage-j72s-bluetooth.sh)
endif
endif

j72t_required_inputs := \
    $(J72S_TOUCH_FIRMWARE) \
    $(J72S_GPU_FIRMWARE) \
    $(addprefix $(J72S_INPUT_DIR)/firmware/,$(J72S_WIRELESS_FIRMWARE_PATHS) $(J72S_COPROCESSOR_FIRMWARE_PATHS)) \
    $(J72T_DEVICE_PATH)/vendor-vulkan/Android.bp \
    $(J72T_DEVICE_PATH)/vendor-vulkan/vulkan.j72s.so
j72t_missing_inputs := $(filter-out $(wildcard $(j72t_required_inputs)),$(j72t_required_inputs))
ifneq ($(strip $(j72t_missing_inputs)),)
$(error Missing J72t vendor inputs: $(j72t_missing_inputs))
endif

include $(J72T_DEVICE_PATH)/android-hal/BoardConfigJ72sHal.mk
# The S8003 MCA consumes NCO channel 2 via the device tree. modules.dep
# does not record this clock dependency. Preserve the legacy input set.
ifeq ($(J72S_ENABLE_AUDIO_MODULES),true)
j72t_nco := $(wildcard $(J72S_VENDOR_MODULES_DIR)/clk-apple-nco.ko)
ifneq ($(j72t_nco),)
j72t_mca := $(J72S_VENDOR_MODULES_DIR)/snd-soc-apple-s8000-mca.ko
BOARD_VENDOR_KERNEL_MODULES_LOAD := $(subst $(j72t_mca),$(j72t_nco) $(j72t_mca),$(BOARD_VENDOR_KERNEL_MODULES_LOAD))
endif
endif
BOARD_VENDOR_SEPOLICY_DIRS += $(J72T_DEVICE_PATH)/android-stage/sensors/sepolicy
BOARD_VENDOR_SEPOLICY_DIRS += $(J72T_DEVICE_PATH)/android-stage/firmware/sepolicy
BOARD_VENDOR_SEPOLICY_DIRS += $(J72T_DEVICE_PATH)/android-stage/memory/sepolicy
