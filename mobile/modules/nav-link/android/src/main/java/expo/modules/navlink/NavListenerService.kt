package expo.modules.navlink

import android.app.Notification
import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Color
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.service.notification.NotificationListenerService
import android.service.notification.StatusBarNotification
import android.util.Log
import org.json.JSONArray
import org.json.JSONObject
import java.io.ByteArrayOutputStream
import java.io.File
import java.security.MessageDigest

private const val MAPS_PACKAGE = "com.google.android.apps.maps"
private const val TAG = "NavLink"
// Maps may remove and repost its notification; wait before ending the route.
private const val END_DELAY_MS = 3_000L

/**
 * Reads Google Maps' navigation notification; those of other apps are ignored
 * unread.
 */
class NavListenerService : NotificationListenerService() {
  companion object {
    /** The connected service, or null without notification access. */
    var running: NavListenerService? = null
      private set
  }

  private val handler = Handler(Looper.getMainLooper())
  private val end = Runnable { NavSender.end() }
  private var previous: String? = null

  override fun onListenerConnected() {
    running = this
    readActive()
  }

  /** Handles a navigation that is already running. */
  fun readActive() {
    activeNotifications?.forEach { onNotificationPosted(it) }
  }

  override fun onListenerDisconnected() {
    running = null
    NavSender.stop()
  }

  override fun onNotificationPosted(sbn: StatusBarNotification) {
    if (sbn.packageName != MAPS_PACKAGE) return
    val prefs = NavPrefs(this)
    try {
      if (prefs.record) record("posted", sbn)
      if (isRoute(sbn)) {
        handler.removeCallbacks(end)
        if (prefs.send) send(sbn.notification)
      }
    } catch (e: Exception) {
      Log.w(TAG, "could not handle a notification", e)
    }
  }

  override fun onNotificationRemoved(sbn: StatusBarNotification) {
    if (sbn.packageName != MAPS_PACKAGE) return
    try {
      if (NavPrefs(this).record) record("removed", sbn)
      if (isRoute(sbn)) {
        handler.removeCallbacks(end)
        handler.postDelayed(end, END_DELAY_MS)
      }
    } catch (e: Exception) {
      Log.w(TAG, "could not handle a removal", e)
    }
  }

  private fun isRoute(sbn: StatusBarNotification) =
    sbn.isOngoing && sbn.notification.category == Notification.CATEGORY_NAVIGATION

  private fun send(notification: Notification) {
    val extras = notification.extras
    fun field(key: String) = extras.getCharSequence(key)?.toString().orEmpty()

    val (distance, title) = NavFormat.split(
      field(Notification.EXTRA_TITLE),
      field("android.shortCriticalText"),
    )
    val instruction = listOf(title, field(Notification.EXTRA_TEXT)).filter { it.isNotBlank() }.joinToString(" ")
    if (distance.isEmpty() && instruction.isEmpty()) return
    NavSender.update(
      this,
      arrow(notification),
      NavFormat.textMessage(distance, instruction, field(Notification.EXTRA_SUB_TEXT), progress(extras)),
    )
  }

  /** How far along the route, in thousandths. */
  private fun progress(extras: Bundle): Int? {
    val max = extras.getInt(Notification.EXTRA_PROGRESS_MAX)
    if (max <= 0) return null
    return (extras.getInt(Notification.EXTRA_PROGRESS) * 1000L / max).toInt().coerceIn(0, 1000)
  }

  private fun largeIcon(notification: Notification, width: Int?): Bitmap? {
    val drawable = notification.getLargeIcon()?.loadDrawable(this) ?: return null
    val w = width ?: drawable.intrinsicWidth.coerceIn(1, 512)
    val h = width ?: drawable.intrinsicHeight.coerceIn(1, 512)
    val bitmap = Bitmap.createBitmap(w, h, Bitmap.Config.ARGB_8888)
    drawable.setBounds(0, 0, w, h)
    drawable.draw(Canvas(bitmap))
    return bitmap
  }

  /** The large icon (the turn arrow, black on transparent) as the display's message. */
  private fun arrow(notification: Notification): ByteArray? {
    val bitmap = largeIcon(notification, NavFormat.ICON_SIZE) ?: return null
    val pixels = IntArray(NavFormat.ICON_SIZE * NavFormat.ICON_SIZE)
    bitmap.getPixels(pixels, 0, NavFormat.ICON_SIZE, 0, 0, NavFormat.ICON_SIZE, NavFormat.ICON_SIZE)
    return NavFormat.iconMessage(IntArray(pixels.size) { Color.alpha(pixels[it]) })
  }

  private fun record(event: String, sbn: StatusBarNotification) {
    val notification = sbn.notification
    val entry = JSONObject()
      .put("event", event)
      .put("id", sbn.id)
      .put("ongoing", sbn.isOngoing)
      .put("channel", notification.channelId)
      .put("category", notification.category)
      .put("extras", toJson(notification.extras))
      // Custom layouts would carry text that the extras do not.
      .put("customView", notification.contentView != null || notification.bigContentView != null)
      .put("largeIcon", saveIcon(notification))

    // Maps reposts often; keep changes only (the time is added afterwards).
    val content = entry.toString()
    if (content == previous) return
    previous = content
    NavLog.append(this, entry.put("time", System.currentTimeMillis()).toString())
  }

  private fun toJson(bundle: Bundle): JSONObject {
    val json = JSONObject()
    for (key in bundle.keySet().sorted()) {
      @Suppress("DEPRECATION")
      json.put(key, toJsonValue(bundle.get(key)))
    }
    return json
  }

  private fun toJsonValue(value: Any?): Any = when (value) {
    null -> JSONObject.NULL
    is Boolean, is Int, is Long -> value
    is CharSequence -> value.toString()
    is Bundle -> toJson(value)
    is Array<*> -> JSONArray(value.map { toJsonValue(it) })
    // Icons, intents and the like: the type is enough.
    else -> "<${value.javaClass.simpleName}>"
  }

  /** Saves the large icon once per distinct image; returns its file name. */
  private fun saveIcon(notification: Notification): Any {
    val bitmap = largeIcon(notification, null) ?: return JSONObject.NULL
    val png = ByteArrayOutputStream().also { bitmap.compress(Bitmap.CompressFormat.PNG, 100, it) }.toByteArray()
    val name = MessageDigest.getInstance("MD5").digest(png).joinToString("") { "%02x".format(it) } + ".png"
    val file = File(NavLog.folder(this), name)
    if (!file.exists()) file.writeBytes(png)
    return name
  }
}
