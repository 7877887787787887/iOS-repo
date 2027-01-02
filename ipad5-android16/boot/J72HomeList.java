// First layout experiment for the pinned, development-only VM Settings package.
package androidx.recyclerview.widget;

import android.graphics.Rect;
import android.util.Log;
import android.view.View;
import android.view.ViewGroup;
import java.lang.ref.WeakReference;

public final class J72HomeList {
    private static WeakReference<RecyclerView> target = new WeakReference<>(null);

    public static void remember(RecyclerView list) {
        target = new WeakReference<>(list);
    }

    // RecyclerView calls dispatchLayout after auto-measuring inside a vertical
    // NestedScrollView. An unspecified height can force a full extra pass even
    // when every decorated row already exactly covers the final bounds.
    public static void firstLayout(RecyclerView v) {
        if (v != target.get()) return;
        target.clear();
        int reason = verify(v);
        if (reason == 0) v.mLayout.setExactMeasureSpecsFrom(v);
        Log.i("J72HomeList", "decision " + reason);
    }

    private static int verify(RecyclerView v) {
        if (v.mFirstLayoutComplete || v.mLayoutSuppressed || v.mPendingSavedState != null
                || v.mLayout == null || v.mLayout.getClass() != LinearLayoutManager.class
                || v.mAdapter == null || v.mAdapterHelper == null) return 1;
        LinearLayoutManager lm = (LinearLayoutManager) v.mLayout;
        if (lm.getOrientation() != RecyclerView.VERTICAL || lm.isLayoutReversed()
                || !lm.isAutoMeasureEnabled() || lm.isSmoothScrolling()) return 2;
        if (v.mState.mLayoutStep != RecyclerView.State.STEP_ANIMATIONS || v.mState.mInPreLayout
                || v.mState.mStructureChanged || v.mState.mRunSimpleAnimations
                || v.mState.mRunPredictiveAnimations || v.mItemsChanged || v.mItemsAddedOrRemoved
                || v.mAdapterHelper.hasPendingUpdates() || v.mAdapterHelper.hasUpdates()) return 3;
        if (v.getHeight() != v.getMeasuredHeight() || v.getWidth() != v.getMeasuredWidth()
                || v.getWidth() != lm.getWidth() || lm.getWidthMode() != View.MeasureSpec.EXACTLY
                || lm.getHeightMode() != View.MeasureSpec.UNSPECIFIED
                || v.getHeight() <= 0 || v.getHeight() == lm.getHeight()) return 4;
        int count = v.mAdapter.getItemCount();
        if (count <= 0 || count > 64 || v.mState.mItemCount != count
                || count != lm.getChildCount() || count != v.getChildCount()) return 5;
        // Full coverage also rules out a list offset from the top by end alignment.
        int bottom = v.getPaddingTop();
        Rect frame = new Rect();
        for (int i = 0; i < count; ++i) {
            View row = v.getChildAt(i);
            if (row != lm.getChildAt(i) || lm.getPosition(row) != i || row.isLayoutRequested()
                    || row.getLayoutParams().height == ViewGroup.LayoutParams.MATCH_PARENT
                    || row.getHeight() != row.getMeasuredHeight() || row.getWidth() != row.getMeasuredWidth()
                    || row.getTranslationX() != 0 || row.getTranslationY() != 0) return 6;
            lm.getDecoratedBoundsWithMargins(row, frame);
            if (frame.top != bottom || frame.bottom < bottom || frame.left != v.getPaddingLeft()
                    || frame.right != v.getWidth() - v.getPaddingRight()) return 7;
            bottom = frame.bottom;
        }
        if (bottom != v.getHeight() - v.getPaddingBottom()) return 8;
        return 0;
    }
}
