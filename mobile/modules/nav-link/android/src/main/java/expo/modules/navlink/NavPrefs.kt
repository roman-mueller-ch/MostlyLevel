package expo.modules.navlink

import android.content.Context

internal class NavPrefs(context: Context) {
  private val prefs = context.getSharedPreferences("nav-link", Context.MODE_PRIVATE)

  var send: Boolean
    get() = prefs.getBoolean("send", true)
    set(value) = prefs.edit().putBoolean("send", value).apply()

  var record: Boolean
    get() = prefs.getBoolean("record", false)
    set(value) = prefs.edit().putBoolean("record", value).apply()
}
