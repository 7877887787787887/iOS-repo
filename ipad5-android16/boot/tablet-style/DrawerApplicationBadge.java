package org.j72t.home;

import android.content.Context;
import android.util.AttributeSet;
import com.android.launcher3.icons.FastBitmapDrawable;
import com.android.launcher3.model.data.ItemInfoWithIcon;

public final class DrawerApplicationBadge extends com.android.launcher3.BubbleTextView {
    public DrawerApplicationBadge(Context context, AttributeSet attrs) {
        super(context, attrs);
    }

    @Override public void applyIconAndLabel(ItemInfoWithIcon item) {
        super.applyIconAndLabel(item);
        FastBitmapDrawable tile = Tiles.forApp(item);
        if (tile != null) setIcon(tile);
    }
}
