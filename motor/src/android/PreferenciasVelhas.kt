package android.preference

object PreferenceManager { @JvmStatic fun getDefaultSharedPreferences(c: android.content.Context): android.content.SharedPreferences = c.getSharedPreferences(c.getPackageName() + "_preferences", 0) }
