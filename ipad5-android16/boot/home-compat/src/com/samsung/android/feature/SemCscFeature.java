package com.samsung.android.feature;

public final class SemCscFeature extends FeatureTable {
    private static final SemCscFeature INSTANCE = new SemCscFeature();
    private SemCscFeature() { super("/system/csc/feature.xml", "CscFeature_"); }
    public static SemCscFeature getInstance() { return INSTANCE; }
}
