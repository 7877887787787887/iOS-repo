package org.j72t.home;

import android.content.Context;
import android.view.View;
import android.util.AttributeSet;
import android.view.InputDevice;
import android.view.MotionEvent;
import android.view.ScaleGestureDetector;
import android.widget.FrameLayout;

/** Optional VM diagnostic around the real tablet header. No input injection in Android. */
public final class PinchHeader extends FrameLayout {
    private final ScaleGestureDetector detector;
    private boolean intercept, valid;
    private int first, second;
    private float startSpan, ratio, zoom = 1f;
    private int moves;

    public PinchHeader(Context context, AttributeSet attrs) {
        super(context, attrs);
        detector = new ScaleGestureDetector(context,
                new ScaleGestureDetector.SimpleOnScaleGestureListener() {
            @Override public boolean onScale(ScaleGestureDetector d) {
                if (!valid || startSpan <= 0f) return false;
                moves++;
                ratio = d.getCurrentSpan() / startSpan;
                return true;
            }
        });
        detector.setQuickScaleEnabled(false);
        detector.setStylusScaleEnabled(false);
    }

    private boolean pair(MotionEvent e) {
        return e.getPointerCount() == 2 && first != second &&
               e.findPointerIndex(first) >= 0 && e.findPointerIndex(second) >= 0 &&
               e.getToolType(0) == MotionEvent.TOOL_TYPE_FINGER &&
               e.getToolType(1) == MotionEvent.TOOL_TYPE_FINGER;
    }

    @Override public boolean dispatchTouchEvent(MotionEvent e) {
        if (!e.isFromSource(InputDevice.SOURCE_TOUCHSCREEN)) return super.dispatchTouchEvent(e);
        int action = e.getActionMasked();
        if (action == MotionEvent.ACTION_DOWN) {
            first = e.getPointerId(0);
            moves = 0;
            ratio = 1f;
            valid = intercept = false;
            getParent().requestDisallowInterceptTouchEvent(true);
        } else if (action == MotionEvent.ACTION_POINTER_DOWN) {
            second = e.getPointerId(e.getActionIndex());
            valid = !intercept && pair(e);
            startSpan = Math.abs(e.getX(0) - e.getX(1));
            if (!intercept) {
                MotionEvent cancel = MotionEvent.obtain(e);
                cancel.setAction(MotionEvent.ACTION_CANCEL);
                super.dispatchTouchEvent(cancel);
                cancel.recycle();
                intercept = true;
            }
        } else if (intercept && (action == MotionEvent.ACTION_POINTER_UP ||
                   (action == MotionEvent.ACTION_MOVE && e.getPointerCount() > 1))) {
            valid &= pair(e);
        }
        detector.onTouchEvent(e);
        if (!intercept) return super.dispatchTouchEvent(e);
        if (action == MotionEvent.ACTION_UP || action == MotionEvent.ACTION_CANCEL) {
            if (valid && action == MotionEvent.ACTION_UP && e.getPointerId(0) == first && moves >= 2) {
                if (ratio > 1.8f) zoom = 1.25f;
                if (ratio < .6f) zoom = 1f;
                // Anchor Search to its outside edge so the clock stays visible.
                TabletHeader header = (TabletHeader) getChildAt(0);
                View search = header.getChildAt(1);
                search.setPivotX(header.getLayoutDirection() == LAYOUT_DIRECTION_RTL
                        ? 0f : search.getWidth());
                search.setScaleX(zoom);
                search.setScaleY(zoom);
            }
            intercept = valid = false;
        }
        return true;
    }
}
