"""MostlyLevel entry point; MicroPython runs this file at startup.

The dashboard lives in app.py (deployed as app.mpy). save_screenshot is
imported here so it stays available in the REPL after Ctrl+C, and the
running app's objects are reachable as app.sensor, app.lcd, and so on.
"""

import bluetooth

# First, while the RAM is still free: the Bluetooth stack and Python's memory
# share it, and started after the app is loaded, Bluetooth fails with EIO.
bluetooth.BLE().active(True)

import app  # noqa: E402
from app import save_screenshot  # noqa: E402, F401  (REPL helper)

app.run()
