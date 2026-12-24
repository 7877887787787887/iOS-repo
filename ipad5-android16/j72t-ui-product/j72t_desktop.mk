# Keep the same board, ARM64 zygote, Launcher3 Quickstep and SystemUI.
$(call inherit-product, device/apple/j72t-port/j72t_ui.mk)
PRODUCT_NAME := j72t_desktop
PRODUCT_PACKAGE_OVERLAYS += device/apple/j72t-port/desktop-overlay
PRODUCT_COPY_FILES += \
    frameworks/native/data/etc/android.software.freeform_window_management.xml:$(TARGET_COPY_OUT_VENDOR)/etc/permissions/android.software.freeform_window_management.xml \
    frameworks/native/data/etc/android.software.picture_in_picture.xml:$(TARGET_COPY_OUT_VENDOR)/etc/permissions/android.software.picture_in_picture.xml
