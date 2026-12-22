package expo.modules.navlink

import android.content.Context
import java.io.File

/**
 * The troubleshooting record, in the app's external files folder so that adb can
 * pull it. It holds street names and destinations: keep it out of the repository.
 */
internal object NavLog {
  private const val MAX_BYTES = 5L * 1024 * 1024

  private fun base(context: Context) = context.getExternalFilesDir(null) ?: context.filesDir

  fun folder(context: Context): File = File(base(context), "nav-link").apply { mkdirs() }

  private fun file(context: Context) = File(folder(context), "log.jsonl")

  @Synchronized
  fun append(context: Context, line: String) {
    val log = file(context)
    if (log.length() < MAX_BYTES) log.appendText(line + "\n")
  }

  @Synchronized
  fun count(context: Context): Int {
    val log = file(context)
    return if (log.exists()) log.useLines { it.count() } else 0
  }

  @Synchronized
  fun clear(context: Context) {
    folder(context).deleteRecursively()
    // Left by the trial version.
    File(base(context), "nav-probe").deleteRecursively()
  }
}
