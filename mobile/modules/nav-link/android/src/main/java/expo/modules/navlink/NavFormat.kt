package expo.modules.navlink

import java.text.Normalizer

/**
 * What goes to the display, as plain functions. The message format is the one
 * esp32/src/nav.py reads.
 */
internal object NavFormat {
  const val ICON_SIZE = 112

  /** The display font's characters (esp32/src/nav_fonts.py). */
  private const val FONT = " !#%&'()*+,-./0123456789:;=?°ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyzÄÖÜÀÁÂÉÈÊËÍÎÏÓÔÚÙÛÑÇäöüàáâéèêëíîïóôúùûñç"

  private val REPLACEMENTS = mapOf(
    '’' to "'", '‘' to "'", '–' to "-", '—' to "-", '·' to "-", '→' to "-",
    'ß' to "ss", 'Ł' to "L", 'ł' to "l", 'Ø' to "O", 'ø' to "o", 'Æ' to "AE", 'æ' to "ae",
  )

  private val DISTANCE = """\d+(?:[.,]\d+)?\s?(?:km|m|ft|mi|yd)""".toRegex(RegexOption.IGNORE_CASE)

  /** Characters the display font has; other accents are dropped. */
  fun screenText(raw: String): String {
    val result = StringBuilder()
    for (char in raw) {
      val replaced = REPLACEMENTS[char]
      when {
        replaced != null -> result.append(replaced)
        char in FONT -> result.append(char)
        else -> {
          val plain = Normalizer.normalize(char.toString(), Normalizer.Form.NFD).first()
          result.append(if (plain in FONT) plain else ' ')
        }
      }
    }
    return result.toString().replace(" +".toRegex(), " ").trim()
  }

  /** Non-breaking and narrow spaces, as used between a number and its unit. */
  private fun plainSpaces(text: String) = text.replace('\u00A0', ' ').replace('\u202F', ' ')

  /**
   * Splits "200 m · Turn right" into distance and instruction, the form Maps'
   * titles had while moving (2026-12-22, English). A title without a leading
   * distance is all instruction. `short` is the notification's short text, used
   * when it is a distance.
   */
  fun split(title: String, short: String): Pair<String, String> {
    val text = plainSpaces(title).trim()
    val leading = DISTANCE.matchAt(text, 0)
    if (leading != null) {
      val rest = text.substring(leading.range.last + 1)
      if (rest.isEmpty() || !rest.first().isLetterOrDigit()) {
        return leading.value to rest.trimStart(' ', '-', '–', '—', '·', ':', ',')
      }
    }
    val shortText = plainSpaces(short).trim()
    return (if (DISTANCE.matches(shortText)) shortText else "") to text
  }

  /** `progress` is in thousandths of the route; null if unknown. */
  fun textMessage(distance: String, instruction: String, arrival: String, progress: Int?): ByteArray {
    val text = listOf(distance, instruction, arrival).joinToString("\n") { screenText(it).take(80) } +
      "\n" + (progress?.toString() ?: "")
    return message('T', text.toByteArray(Charsets.UTF_8))
  }

  /** Packs an ICON_SIZE square of alpha values, row by row, to 4 bits per pixel. */
  fun iconMessage(alpha: IntArray): ByteArray {
    val stride = (ICON_SIZE + 1) / 2
    val pixels = ByteArray(stride * ICON_SIZE)
    for (y in 0 until ICON_SIZE) {
      for (x in 0 until ICON_SIZE) {
        val shade = (alpha[y * ICON_SIZE + x] * 15 + 127) / 255
        val index = y * stride + x / 2
        pixels[index] = (pixels[index].toInt() or (shade shl (if (x % 2 == 0) 4 else 0))).toByte()
      }
    }
    return message('I', pixels)
  }

  fun endMessage(): ByteArray = message('E', ByteArray(0))

  private fun message(kind: Char, payload: ByteArray): ByteArray =
    byteArrayOf(0xA5.toByte(), kind.code.toByte(), payload.size.toByte(), (payload.size shr 8).toByte()) +
      payload
}
