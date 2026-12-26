package com.samsung.android.cocktailbar;

import android.content.ComponentName;
import android.content.Context;
import android.os.Bundle;
import android.util.Log;
import android.widget.RemoteViews;

public class SemCocktailBarManager {
    SemCocktailBarManager() {}

    public static SemCocktailBarManager getInstance(Context context) {
        return CocktailBarManager.getInstance(context);
    }

    static void unavailable() {
        Log.d("J72tHome", "Edge panel operation unavailable on this guest");
    }

    public int[] getCocktailIds(ComponentName provider) { return new int[0]; }
    public void closeCocktail(int id) { unavailable(); }
    public void showCocktail(int id) { unavailable(); }
    public void updateCocktail(int id, int orientation, int category, Class<?> panel,
            Bundle extras, RemoteViews views) { unavailable(); }
}
