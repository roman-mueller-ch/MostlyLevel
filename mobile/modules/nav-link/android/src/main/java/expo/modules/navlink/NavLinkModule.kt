package expo.modules.navlink

import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.os.Handler
import android.os.Looper
import android.provider.Settings
import expo.modules.kotlin.exception.Exceptions
import expo.modules.kotlin.modules.Module
import expo.modules.kotlin.modules.ModuleDefinition

class NavLinkModule : Module() {
  private val context: Context
    get() = appContext.reactContext ?: throw Exceptions.ReactContextLost()

  override fun definition() = ModuleDefinition {
    Name("NavLink")

    Function("status") {
      val prefs = NavPrefs(context)
      mapOf(
        "access" to hasAccess(),
        "send" to prefs.send,
        "record" to prefs.record,
        "count" to NavLog.count(context),
        "link" to NavSender.state,
      )
    }

    Function("setSend") { on: Boolean ->
      NavPrefs(context).send = on
      Handler(Looper.getMainLooper()).post {
        // Switching on picks up a route that is already running.
        if (on) NavListenerService.running?.readActive() else NavSender.stop()
      }
    }

    Function("setRecord") { on: Boolean ->
      NavPrefs(context).record = on
    }

    Function("openAccessSettings") {
      context.startActivity(
        Intent(Settings.ACTION_NOTIFICATION_LISTENER_SETTINGS).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
      )
    }

    Function("clearRecords") {
      NavLog.clear(context)
    }
  }

  private fun hasAccess(): Boolean {
    val enabled = Settings.Secure.getString(context.contentResolver, "enabled_notification_listeners") ?: return false
    val service = ComponentName(context, NavListenerService::class.java)
    return enabled.split(':').any { ComponentName.unflattenFromString(it) == service }
  }
}
