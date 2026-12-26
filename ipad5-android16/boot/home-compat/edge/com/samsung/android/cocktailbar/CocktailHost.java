package com.samsung.android.cocktailbar;

import android.content.Context;

/** No callbacks or listener retention when there is no Edge service. */
public final class CocktailHost {
    public interface ICallbackListener {}
    public CocktailHost(Context context, int category, ICallbackListener listener) {}
    public void startListening(int category) { SemCocktailBarManager.unavailable(); }
    public void stopListening() {}
}
