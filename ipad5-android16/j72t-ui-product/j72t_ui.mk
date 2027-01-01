# Select the ARM64 app runtime before full_base pulls in the default 32-bit
# startup configuration. The PowerVR Vulkan HAL is built for ARM64.
$(call inherit-product, $(SRC_TARGET_DIR)/product/core_64_bit_only.mk)
$(call inherit-product, device/apple/j72t-port/j72t_vendor.mk)
$(call inherit-product, $(SRC_TARGET_DIR)/product/full_base.mk)
$(call inherit-product, $(SRC_TARGET_DIR)/product/updatable_apex.mk)

PRODUCT_NAME := j72t_ui
PRODUCT_DEVICE := j72t-port
PRODUCT_BRAND := Android
PRODUCT_MODEL := iPad (5th generation) J72t Android development build
PRODUCT_CHARACTERISTICS := tablet
PRODUCT_AAPT_PREF_CONFIG := xhdpi
PRODUCT_BUILD_SYSTEM_IMAGE := true

# Use regular Back on this tablet until Shell can run without a bar customizer.
PRODUCT_PRODUCT_PROPERTIES += persist.wm.debug.predictive_back=0

# Product resource overlays shared with j72t_desktop. No additional service.
PRODUCT_PACKAGES += \
    J72tTabHomeFramework \
    J72tTabHomeSystemUI \
    J72tTabHomeLauncher \
    J72tTabHomeWeb \
    J72tTabHomeGallery \
    J72tTabHomeCamera \
    J72tTabHomeContacts \
    J72tTabHomeFiles \
    J72tTabHomeSettings \
    J72tTabHomeClock \
    J72tTabHomeCalendar \
    J72tTabHomeSearch

# The J72t vendor supplies PowerVR Vulkan. Use the system ANGLE libraries
# installed by base_system.mk for clients that start through EGL/OpenGL ES.
PRODUCT_VENDOR_PROPERTIES += ro.hardware.egl=angle

# At target FCM 202504 the framework declares the software Codec2 store
# via AIDL. HalSelection otherwise probes HIDL and finds no decoders.
PRODUCT_VENDOR_PROPERTIES += media.c2.hal.selection=aidl

# PixelFormat::BGRA_8888 matches the ADBE primary plane's linear DRM ARGB8888
# and the target requested by the J72t composer on its first validation.
PRODUCT_VENDOR_PROPERTIES += ro.surface_flinger.default_composition_pixel_format=5

# Manual offscreen hardware buffer test. No service or automatic launch.
PRODUCT_PACKAGES_DEBUG += j72t-display-probe

# Use the Android Go build settings for the UI's system services.
PRODUCT_SYSTEM_SERVER_COMPILER_FILTER := speed-profile
PRODUCT_ART_TARGET_INCLUDE_DEBUG_BUILD := false
PRODUCT_MINIMIZE_JAVA_DEBUG_INFO := true

# Launcher3's search fragment needs AppWidgetManager on the first home screen.
PRODUCT_COPY_FILES += \
    frameworks/native/data/etc/android.software.app_widgets.xml:$(TARGET_COPY_OUT_VENDOR)/etc/permissions/android.software.app_widgets.xml

# Include the keyboard and Clock used by the J72t cold-start input tests.
# Keep the system server on its existing startup profile.
PRODUCT_DEXPREOPT_SPEED_APPS += SystemUI Launcher3QuickStep Settings TeleService LatinIME DeskClock

# Keep product and system_ext content inside system.img for the existing
# first-stage layout, which mounts system and vendor.
PRODUCT_BUILD_PRODUCT_IMAGE := false
PRODUCT_BUILD_SYSTEM_EXT_IMAGE := false
PRODUCT_PACKAGES += \
    Launcher3QuickStep \
    Settings \
    SystemUI
