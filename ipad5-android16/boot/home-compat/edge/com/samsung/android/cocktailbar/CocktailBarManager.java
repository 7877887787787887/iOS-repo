package com.samsung.android.cocktailbar;

import android.content.Context;
import android.util.Log;

/** The isolated AOSP guest has no Edge panel service or registered panels. */
public final class CocktailBarManager extends SemCocktailBarManager {
    private static final CocktailBarManager INSTANCE = new CocktailBarManager();

    private CocktailBarManager() {}

    public static CocktailBarManager getInstance(Context context) {
        Log.i("J72tHome", "Edge panel lookup, no provider service");
        return INSTANCE;
    }

    public int[] getAllCocktailIds() { return new int[0]; }
    public int[] getEnabledCocktailIds() { return new int[0]; }
    public Cocktail getCocktail(int id) { return null; }
    public boolean requestToUpdateCocktail(int id) { return false; }
    public void setEnabledCocktailIds(int[] ids) {
        if (ids != null && ids.length > 0) unavailable();
    }

    // Keep the spelling from the caller's method descriptor.
    public void notifyCocktailVisibiltyChanged(int id, int visibility) { unavailable(); }
    public void updateCocktailBarWindowType(int type) { unavailable(); }

    public abstract static class SystemUiVisibilityListener {}
    public void registerSystemUiVisibilityListener(SystemUiVisibilityListener listener) { unavailable(); }
    public void unregisterSystemUiVisibilityListener(SystemUiVisibilityListener listener) {}
}
