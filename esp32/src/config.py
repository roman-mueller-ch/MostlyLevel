"""MostlyLevel hardware, sensor, vehicle, and display tuning settings."""

# WT901BLE67-compatible sensor connection and GATT settings.
SENSOR_NAME = "WT901BLE67"
SENSOR_MAC = bytes.fromhex("F0A07ADB7D45")
SENSOR_WRITE_UUID = "0000ffe9-0000-1000-8000-00805f9a34fb"
SENSOR_NOTIFY_UUID = "0000ffe4-0000-1000-8000-00805f9a34fb"
SENSOR_CCCD_HANDLE = 16  # Candidate handle; not yet derived from discovery.
SENSOR_POWER_REGISTER = 0x64
# Scanning for the sensor: listen 30 ms of every 100 ms, passively (no scan
# requests). Meant to keep USB responsive while the sensor is unavailable,
# but the board still cannot be reached over USB then (owner, 2026-10-18;
# cause unknown): deploy while the display is connected to the sensor.
SENSOR_SCAN_DURATION_MS = 15000
SENSOR_SCAN_INTERVAL_US = 100000
SENSOR_SCAN_WINDOW_US = 30000
SENSOR_SCAN_ACTIVE = False
SENSOR_POWER_READ_COMMAND = bytes((0xFF, 0xAA, 0x27, SENSOR_POWER_REGISTER, 0x00))

# Turn-by-turn directions from the phone app (nav.py). The app uses the same
# UUIDs and icon size (mobile/modules/nav-link). First run on the board 2026-12-22.
NAV_DEVICE_NAME = "MostlyLevel"
NAV_SERVICE_UUID = "6d6c0001-5e7a-4c3b-9f1d-2a8b7c4e9d10"
NAV_WRITE_UUID = "6d6c0002-5e7a-4c3b-9f1d-2a8b7c4e9d10"
NAV_ADVERTISE_INTERVAL_US = 250000
NAV_MTU = 247
NAV_ICON_SIZE = 112
# How long the last directions stay after the phone disconnects.
NAV_LOST_TIMEOUT_MS = 15000

# Fixed assumptions used by the current sensor packet decoder.
SENSOR_PACKET_HEADER = 0x55
SENSOR_ATTITUDE_PACKET_TYPE = 0x61
SENSOR_REGISTER_PACKET_TYPE = 0x71
SENSOR_ATTITUDE_PACKET_LENGTH = 20
SENSOR_RAW_FULL_SCALE = 32768.0
SENSOR_ACCEL_RANGE_G = 16.0
SENSOR_GYRO_RANGE_DPS = 2000.0
SENSOR_ANGLE_RANGE_DEG = 180.0
SENSOR_POWER_VOLTAGE_DIVISOR = 100.0
SENSOR_BATTERY_PERCENT_BANDS = (
    (397, 100),
    (393, 90),
    (387, 75),
    (382, 60),
    (379, 50),
    (377, 40),
    (373, 30),
    (370, 20),
    (368, 15),
    (350, 10),
    (340, 5),
)

# Decoded sensor channels mapped to vehicle axes. Hardware-tested 2026-10-16 with
# the installed sensor: front up gives positive pitch, left up positive roll.
# Recheck if the sensor is remounted.
DISPLAY_PITCH_SENSOR_KEY = "roll"
DISPLAY_PITCH_SIGN = 1.0
DISPLAY_ROLL_SENSOR_KEY = "pitch"
DISPLAY_ROLL_SIGN = 1.0

# CALIBRATE and the language button act only after being held this long,
# so a stray touch cannot overwrite the level reference. Untested value.
LONG_PRESS_MS = 1000

# Screen languages, in the order the HORIZON language button cycles; each
# needs a lang_<code>.json file. The chosen one is saved in /language.cfg.
LANGUAGES = ("en", "de", "fr", "es")
DEFAULT_LANGUAGE = "en"

# Vehicle geometry used for corner lift estimates.
WHEELBASE_MM = 4035.0
FRONT_TRACK_MM = 1810.0
REAR_TRACK_MM = 1790.0
NO_WEDGE_NEEDED_THRESHOLD_CM = 0.5

# Display update tuning.
# HORIZON view: pixels the horizon moves per degree of pitch.
PITCH_PIXELS_PER_DEGREE = 1.8
# VAN view: the vans' tilt is the measured angle times VAN_TILT_GAIN, so a
# 1-2 degree slope is visible, clamped to VAN_TILT_MAX_DEG. Display only; the
# readouts show the true angles. Untested values.
VAN_TILT_GAIN = 3.0
VAN_TILT_MAX_DEG = 20.0
# Rows at the top of the LCD hidden by the case. Header, navigation, and the
# top of each page move down by this amount; bottom and side positions stay
# fixed. The first printed case hid ~9 rows (10 here); the redesigned case
# (2026-10-18) leaves the whole display visible, so 0; confirmed on the device
# by the owner the same day.
SCREEN_TOP_INSET = 0
LEVEL_FRAME_THRESHOLD_DEG = 0.5
LEVEL_FRAME_RELEASE_THRESHOLD_DEG = 0.7
# Minimum wait between live redraws, counted from the end of the last one.
# A HORIZON redraw step took ~130-140 ms on the board at 40 MHz (measured
# 2026-10-16), so the screen updates about every 0.25 s while moving.
RENDER_INTERVAL_MS = 100
ATTITUDE_REDRAW_THRESHOLD_DEG = 0.2
SENSOR_STALE_MS = 1500
# BLE link recovery (see WT901BLEClient.maintain): retry after an ERROR, give
# up on a connection setup or scan that never completes, and reconnect when a
# connected sensor sends nothing. After SENSOR_RECOVERY_RESET_COUNT
# recoveries without new data, the board hard-resets. Untested values.
SENSOR_ERROR_RETRY_MS = 5000
SENSOR_SETUP_TIMEOUT_MS = 20000
SENSOR_SCAN_TIMEOUT_MS = 30000
SENSOR_SILENT_RECONNECT_MS = 10000
SENSOR_RECOVERY_RESET_COUNT = 5
BATTERY_POLL_INTERVAL_MS = 60000
# Main-loop error handling: after an unexpected error the loop waits
# STEP_ERROR_RETRY_MS and redraws; after STEP_ERROR_RESET_COUNT errors in a
# row, or SETUP_ERROR_RESET_MS after a failed startup, the board hard-resets.
# Untested values.
STEP_ERROR_RETRY_MS = 1000
STEP_ERROR_RESET_COUNT = 5
SETUP_ERROR_RESET_MS = 10000
# Page strip buffer height, shared by HORIZON and LEVELLING: 240 * rows * 2
# bytes (19.2 KB at 40). If allocation fails at startup, smaller strips are
# tried. Untested value.
HORIZON_STRIP_ROWS = 40

# ILI9341 SPI wiring for the current board setup.
LCD_SPI_ID = 2
# 40 MHz matches the reference BSP's LCD pixel clock for this board. Ran on
# the board 2026-10-16 (previously 20 MHz); owner confirmed a clean image.
LCD_SPI_BAUDRATE = 40000000
LCD_SPI_SCK_PIN = 12
LCD_SPI_MOSI_PIN = 11
LCD_SPI_MISO_PIN = 13
LCD_CS_PIN = 10
LCD_DC_PIN = 46
LCD_BACKLIGHT_PIN = 45
# Reused per-colour fill buffers: CHUNK_PIXELS * 2 bytes each, at most
# CACHE_COLOURS buffers (16 KB with these values). Untested tuning values.
LCD_FILL_CHUNK_PIXELS = 512
LCD_FILL_CACHE_COLOURS = 16

# FT5x06-compatible touchscreen wiring from the reference BSP.
TOUCH_I2C_ID = 0
TOUCH_I2C_SCL_PIN = 15
TOUCH_I2C_SDA_PIN = 16
TOUCH_I2C_FREQUENCY = 400000
TOUCH_RESET_PIN = 18
TOUCH_ADDRESS = 0x38
TOUCH_DATA_REGISTER = 0x02
TOUCH_RESET_LOW_MS = 10
TOUCH_STARTUP_DELAY_MS = 150
