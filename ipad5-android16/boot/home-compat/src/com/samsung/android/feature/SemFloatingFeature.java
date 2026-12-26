package com.samsung.android.feature;

public final class SemFloatingFeature extends FeatureTable {
    private static final SemFloatingFeature INSTANCE = new SemFloatingFeature();
    private SemFloatingFeature() { super("/system/etc/floating_feature.xml", "SEC_FLOATING_FEATURE_"); }
    public static SemFloatingFeature getInstance() { return INSTANCE; }
}
