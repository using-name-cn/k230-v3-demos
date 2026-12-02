# capture5s.py -- simplest version: take a photo every 5 seconds
# No display, no serial screen, no extras. Just camera -> file.
#
# Verified on hardware:
#   - snapshot() works without Display init
#   - img.save() writes jpg (~10KB per photo)
#   - /data has 13.5GB free (use it, /sdcard only has 119MB)
#
# How to run: open CanMV IDE, paste this whole file, click Run.
# Stop: click the stop button in the IDE.
#
# Photos are saved as: /data/pest/p_0001.jpg, p_0002.jpg, ...
# They do NOT show up in the "CanMV" USB drive (/sdcard only).

import time
import os
from media.sensor import *
from media.media import *

INTERVAL_MS = 5000          # 5 seconds
SAVE_DIR = "/data/pest"

# create folder
try:
    os.mkdir(SAVE_DIR)
    print("created:", SAVE_DIR)
except OSError:
    print("exists:", SAVE_DIR)

# count existing files so we never overwrite
def count_start():
    n = 0
    try:
        for f in os.listdir(SAVE_DIR):
            if f.startswith("p_") and f.endswith(".jpg"):
                try:
                    v = int(f[2:6])
                    if v > n:
                        n = v
                except ValueError:
                    pass
    except OSError:
        pass
    return n

seq = count_start()
print("starting from p_%04d.jpg" % (seq + 1))

sensor = None
try:
    sensor = Sensor(width=640, height=480)
    sensor.reset()
    sensor.set_framesize(width=640, height=480)
    sensor.set_pixformat(Sensor.RGB565)

    MediaManager.init()
    sensor.run()
    time.sleep_ms(1000)

    print("capture every %d ms" % INTERVAL_MS)

    while True:
        os.exitpoint()

        img = sensor.snapshot()
        seq += 1
        path = "%s/p_%04d.jpg" % (SAVE_DIR, seq)

        try:
            img.save(path)
            print("#%d saved %s" % (seq, path))
        except BaseException as e:
            print("#%d SAVE FAIL: %s" % (seq, e))

        time.sleep_ms(INTERVAL_MS)

except KeyboardInterrupt:
    print("user stop")
except BaseException as e:
    print("Exception:", e)
finally:
    if isinstance(sensor, Sensor):
        sensor.stop()
    try:
        MediaManager.deinit()
    except Exception:
        pass
    print("done, last = p_%04d.jpg" % seq)
