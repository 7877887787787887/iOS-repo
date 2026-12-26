package com.samsung.android.app;

import android.app.role.RoleManager;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ActivityInfo;
import android.content.pm.PackageManager;
import android.content.pm.ResolveInfo;
import android.provider.Telephony;
import android.telecom.TelecomManager;
import android.util.Log;
import java.util.Collections;
import java.util.List;

/** Current-user, read-only default lookups for the three roles referenced by Home. */
public final class SemRoleManager {
    private final Context context;

    public SemRoleManager(Context context) {
        this.context = context;
    }

    public List<String> getRoleHolders(String role) {
        Log.i("J72tHome", "Default app lookup requested");
        if (role == null) return Collections.emptyList();
        try {
            RoleManager roles = context.getSystemService(RoleManager.class);
            if (roles == null || !roles.isRoleAvailable(role)) return Collections.emptyList();
            String holder;
            switch (role) {
                case RoleManager.ROLE_HOME:
                    holder = roles.isRoleHeld(role) ? context.getPackageName() : resolveHome();
                    break;
                case RoleManager.ROLE_DIALER:
                    TelecomManager telecom = context.getSystemService(TelecomManager.class);
                    holder = telecom == null ? null : telecom.getDefaultDialerPackage();
                    break;
                case RoleManager.ROLE_SMS:
                    holder = Telephony.Sms.getDefaultSmsPackage(context);
                    break;
                default:
                    return Collections.emptyList();
            }
            return holder == null || holder.isEmpty()
                    ? Collections.emptyList() : Collections.singletonList(holder);
        } catch (SecurityException denied) {
            Log.d("J72tHome", "Default app lookup denied");
            return Collections.emptyList();
        }
    }

    private String resolveHome() {
        PackageManager pm = context.getPackageManager();
        Intent home = new Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_HOME);
        ResolveInfo resolved = pm.resolveActivity(home, PackageManager.MATCH_DEFAULT_ONLY);
        if (resolved == null || resolved.activityInfo == null) return null;
        ActivityInfo selected = resolved.activityInfo;
        // The system chooser can resolve the intent without being a HOME candidate.
        for (ResolveInfo app : pm.queryIntentActivities(home, PackageManager.MATCH_DEFAULT_ONLY)) {
            ActivityInfo candidate = app.activityInfo;
            if (candidate != null && selected.packageName.equals(candidate.packageName)
                    && selected.name.equals(candidate.name)) {
                return selected.packageName;
            }
        }
        return null;
    }
}
