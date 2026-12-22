package expo.modules.navlink

import org.junit.Assert.assertEquals
import org.junit.Test

class NavFormatTest {
  private fun hex(bytes: ByteArray) = bytes.joinToString("") { "%02x".format(it) }

  @Test
  fun `text keeps the display's characters`() {
    assertEquals("Grosse Strasse", NavFormat.screenText("Große  Straße"))
    assertEquals("Rue de l'Église - A1/E35", NavFormat.screenText("Rue de l’Église – A1/E35"))
    assertEquals("Lódz", NavFormat.screenText("Łódź"))
  }

  @Test
  fun `a leading distance is split off`() {
    assertEquals("200 m" to "Turn right", NavFormat.split("200\u00A0m - Turn right", ""))
    assertEquals("1,5 km" to "A1", NavFormat.split("1,5 km · A1", ""))
    assertEquals("80 m" to "", NavFormat.split("80 m", ""))
  }

  @Test
  fun `other titles stay whole`() {
    assertEquals("" to "Head toward Bahnhofstrasse", NavFormat.split("Head toward Bahnhofstrasse", ""))
    assertEquals("" to "3 minutes of traffic", NavFormat.split("3 minutes of traffic", ""))
    assertEquals("300 m" to "Turn left", NavFormat.split("Turn left", "300 m"))
  }

  @Test
  fun `the frame is the one the display's tests parse`() {
    assertEquals(
      "a5541100323030206d0ac3bc620a31383a0a343230",
      hex(NavFormat.textMessage("200 m", "üb", "18:", 420)),
    )
  }

  @Test
  fun `the icon has four bits per pixel, leftmost high`() {
    val alpha = IntArray(112 * 112)
    alpha[0] = 255
    alpha[1] = 128
    alpha[112] = 17
    val message = NavFormat.iconMessage(alpha)
    assertEquals(4 + 6272, message.size)
    assertEquals("a5498018f800", hex(message.copyOfRange(0, 6)))
    assertEquals("10", hex(message.copyOfRange(4 + 56, 4 + 57)))
  }
}
