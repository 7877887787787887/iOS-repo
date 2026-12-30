package com.samsung.android.widget;

/** Window-local placement for the experimental launcher adapter. */
final class TipPosition {
    static int clamp(int start, int length, int low, int high) {
        return Math.max(low, Math.min(start, high - length));
    }

    static int top(int anchorTop, int anchorBottom, int height,
                   int low, int high, int gap, boolean preferAbove) {
        int above = anchorTop - gap - height;
        int below = anchorBottom + gap;
        if (preferAbove && above >= low) return above;
        if (below + height <= high) return below;
        if (above >= low) return above;
        int best = anchorTop - low > high - anchorBottom ? above : below;
        return clamp(best, height, low, high);
    }

    private TipPosition() {}
}
