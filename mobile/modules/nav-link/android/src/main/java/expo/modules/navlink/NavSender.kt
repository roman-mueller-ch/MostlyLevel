package expo.modules.navlink

import android.annotation.SuppressLint
import android.bluetooth.BluetoothDevice
import android.bluetooth.BluetoothGatt
import android.bluetooth.BluetoothGattCallback
import android.bluetooth.BluetoothGattCharacteristic
import android.bluetooth.BluetoothManager
import android.bluetooth.BluetoothProfile
import android.bluetooth.le.ScanCallback
import android.bluetooth.le.ScanFilter
import android.bluetooth.le.ScanResult
import android.bluetooth.le.ScanSettings
import android.content.Context
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.os.ParcelUuid
import android.util.Log
import java.util.UUID

private const val TAG = "NavLink"

/** The same values as NAV_* in esp32/src/config.py. */
private val SERVICE = UUID.fromString("6d6c0001-5e7a-4c3b-9f1d-2a8b7c4e9d10")
private val WRITE = UUID.fromString("6d6c0002-5e7a-4c3b-9f1d-2a8b7c4e9d10")
private const val MTU = 247
private const val SCAN_MS = 8_000L
// Android allows about five scan starts in 30 s.
private const val RETRY_MS = 10_000L
private const val SETUP_MS = 10_000L

/**
 * Keeps the display up to date while a route runs: finds it, connects, and
 * writes the newest arrow and text. Only the newest state is kept, so a slow
 * link skips updates instead of queueing them. Runs on the main thread.
 */
@SuppressLint("MissingPermission") // Refusals are caught where calls start.
internal object NavSender {
  @Volatile
  var state = "idle"
    private set

  private val handler = Handler(Looper.getMainLooper())
  private var context: Context? = null
  private var wanted = false
  private var ending = false

  private var icon: ByteArray? = null
  private var text: ByteArray? = null
  private var sentIcon: ByteArray? = null
  private var sentText: ByteArray? = null

  private var gatt: BluetoothGatt? = null
  private var characteristic: BluetoothGattCharacteristic? = null
  private var scanCallback: ScanCallback? = null
  private var chunkSize = 20
  private var sending: ByteArray? = null
  private var offset = 0

  private val retry = Runnable { connect() }
  private val giveUp = Runnable { restart() }

  fun update(context: Context, iconMessage: ByteArray?, textMessage: ByteArray) {
    this.context = context.applicationContext
    ending = false
    icon = iconMessage ?: icon
    text = textMessage
    if (!wanted) {
      wanted = true
      connect()
    } else {
      sendNext()
    }
  }

  /** The route ended: tell the display, then disconnect. */
  fun end() {
    if (!wanted) return
    ending = true
    icon = null
    text = null
    // A route starting right after this one must be sent in full.
    sentIcon = null
    sentText = null
    if (characteristic == null) stop() else sendNext()
  }

  fun stop() {
    wanted = false
    ending = false
    icon = null
    text = null
    close()
    state = "idle"
  }

  private fun close() {
    handler.removeCallbacks(retry)
    handler.removeCallbacks(giveUp)
    stopScan()
    try {
      gatt?.disconnect()
      gatt?.close()
    } catch (e: SecurityException) {
      Log.w(TAG, "no Bluetooth permission", e)
    }
    gatt = null
    characteristic = null
    sending = null
    sentIcon = null
    sentText = null
    chunkSize = 20
  }

  private fun restart() {
    close()
    if (!wanted || ending) {
      stop()
      return
    }
    state = "searching"
    handler.postDelayed(retry, RETRY_MS)
  }

  private fun adapter() =
    (context?.getSystemService(Context.BLUETOOTH_SERVICE) as? BluetoothManager)?.adapter

  private fun connect() {
    if (!wanted || gatt != null) return
    try {
      val scanner = adapter()?.takeIf { it.isEnabled }?.bluetoothLeScanner
      if (scanner == null) {
        unavailable()
        return
      }
      val callback = object : ScanCallback() {
        override fun onScanResult(callbackType: Int, result: ScanResult) {
          handler.post { if (scanCallback === this) open(result.device) }
        }

        override fun onScanFailed(errorCode: Int) {
          handler.post { if (scanCallback === this) restart() }
        }
      }
      scanCallback = callback
      state = "searching"
      scanner.startScan(
        listOf(ScanFilter.Builder().setServiceUuid(ParcelUuid(SERVICE)).build()),
        ScanSettings.Builder().setScanMode(ScanSettings.SCAN_MODE_LOW_LATENCY).build(),
        callback,
      )
      handler.postDelayed(giveUp, SCAN_MS)
    } catch (e: SecurityException) {
      Log.w(TAG, "no Bluetooth permission", e)
      unavailable()
    }
  }

  private fun unavailable() {
    state = "no_bluetooth"
    handler.postDelayed(retry, RETRY_MS)
  }

  private fun stopScan() {
    val callback = scanCallback ?: return
    scanCallback = null
    try {
      adapter()?.bluetoothLeScanner?.stopScan(callback)
    } catch (e: Exception) {
      Log.w(TAG, "could not stop the scan", e)
    }
  }

  private fun open(device: BluetoothDevice) {
    handler.removeCallbacks(giveUp)
    stopScan()
    state = "connecting"
    try {
      gatt = device.connectGatt(context, false, gattCallback, BluetoothDevice.TRANSPORT_LE)
      handler.postDelayed(giveUp, SETUP_MS)
    } catch (e: SecurityException) {
      Log.w(TAG, "no Bluetooth permission", e)
      unavailable()
    }
  }

  private val gattCallback = object : BluetoothGattCallback() {
    private fun onMain(from: BluetoothGatt, action: () -> Unit) {
      handler.post { if (from === gatt) action() }
    }

    override fun onConnectionStateChange(from: BluetoothGatt, status: Int, newState: Int) = onMain(from) {
      if (newState == BluetoothProfile.STATE_CONNECTED && status == BluetoothGatt.GATT_SUCCESS) {
        if (!from.requestMtu(MTU)) from.discoverServices()
      } else {
        restart()
      }
    }

    override fun onMtuChanged(from: BluetoothGatt, mtu: Int, status: Int) = onMain(from) {
      if (status == BluetoothGatt.GATT_SUCCESS) chunkSize = mtu - 3
      from.discoverServices()
    }

    override fun onServicesDiscovered(from: BluetoothGatt, status: Int) = onMain(from) {
      val found = from.getService(SERVICE)?.getCharacteristic(WRITE)
      if (found == null) {
        restart()
      } else {
        handler.removeCallbacks(giveUp)
        characteristic = found
        state = "connected"
        sendNext()
      }
    }

    override fun onCharacteristicWrite(
      from: BluetoothGatt,
      written: BluetoothGattCharacteristic,
      status: Int,
    ) = onMain(from) {
      handler.removeCallbacks(giveUp)
      if (status == BluetoothGatt.GATT_SUCCESS) writeChunk() else restart()
    }
  }

  /** Starts the next message the display does not have yet. */
  private fun sendNext() {
    if (characteristic == null || sending != null) return
    val next = when {
      ending -> NavFormat.endMessage()
      // The display shows an arrow with the text that follows, so resend that.
      icon != null && !icon.contentEquals(sentIcon) -> icon.also {
        sentIcon = it
        sentText = null
      }
      text != null && !text.contentEquals(sentText) -> text.also { sentText = it }
      else -> null
    } ?: return
    sending = next
    offset = 0
    writeChunk()
  }

  private fun writeChunk() {
    val message = sending ?: return
    if (offset >= message.size) {
      sending = null
      if (ending && message[1] == 'E'.code.toByte()) stop() else sendNext()
      return
    }
    val chunk = message.copyOfRange(offset, minOf(offset + chunkSize, message.size))
    offset += chunk.size
    if (write(chunk)) handler.postDelayed(giveUp, SETUP_MS) else restart()
  }

  private fun write(chunk: ByteArray): Boolean {
    val target = characteristic ?: return false
    val link = gatt ?: return false
    return try {
      if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
        link.writeCharacteristic(target, chunk, BluetoothGattCharacteristic.WRITE_TYPE_DEFAULT) == 0
      } else {
        @Suppress("DEPRECATION")
        run {
          target.value = chunk
          link.writeCharacteristic(target)
        }
      }
    } catch (e: SecurityException) {
      Log.w(TAG, "no Bluetooth permission", e)
      false
    }
  }
}
