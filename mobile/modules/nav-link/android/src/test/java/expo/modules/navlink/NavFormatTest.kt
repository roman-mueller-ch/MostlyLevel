package expo.modules.navlink

import org.junit.Assert.assertEquals
import org.junit.Test

class NavFormatTest {
  private fun hex(bytes: ByteArray) = bytes.joinToString("") { "%02x".format(it) }

  @Test
  fun `text is made of the display's capitals`() {
    assertEquals("GROSSE STRASSE", NavFormat.screenText("Große  Straße"))
    assertEquals("RUE DE L'ÉGLISE - A1/E35", NavFormat.screenText("Rue de l’Église – A1/E35"))
    assertEquals("LÓDZ", NavFormat.screenText("Łódź"))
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
    assertEquals("a5540d00323030204d0ac39c420a31383a", hex(NavFormat.textMessage("200 m", "üb", "18:")))
  }

  @Test
  fun `the icon has one bit per pixel, leftmost first`() {
    val alpha = IntArray(96 * 96)
    alpha[0] = 255
    alpha[9] = 200
    alpha[96] = 100
    val message = NavFormat.iconMessage(alpha)
    assertEquals(4 + 1152, message.size)
    assertEquals("a5498004804000", hex(message.copyOfRange(0, 7)))
  }
}
