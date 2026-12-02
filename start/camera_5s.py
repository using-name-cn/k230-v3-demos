# camera_5s.py -- live preview in CanMV IDE + save a photo every 5 seconds
#
# This is 02_camera_preview.py (which you confirmed works) + a save every 5s.
# Nothing else: no serial screen, no statistics, no overlay drawing.
# Kept minimal on purpose: if the preview is black with this too, then the
# problem is not in the capture logic.
#
# Expect:
#   - IDE preview window: live camera video, refreshed continuously
#   - terminal: "saved #1 /data/pest/p_0001.jpg" every 5 seconds

import time
import os
from media.sensor import *
from media.display import *
from media.media import *

WIDTH = 640
HEIGHT = 480
SAVE_DIR = "/data/pest"
INTERVAL_MS = 5000

try:
    os.mkdir(SAVE_DIR)
    print("created:", SAVE_DIR)
except OSError:
    print("exists:", SAVE_DIR)

# continue numbering, never overwrite
seq = 0
try:
    for f in os.listdir(SAVE_DIR):
        if f.startswith("p_") and f.endswith(".jpg"):
            try:
                v = int(f[2:6])
                if v > seq:
                    seq = v
            except ValueError:
                pass
except OSError:
    pass
print("next file: p_%04d.jpg" % (seq + 1))

sensor = None
count = 0
try:
    sensor = Sensor(width=WIDTH, height=HEIGHT)
    sensor.reset()
    sensor.set_framesize(width=WIDTH, height=HEIGHT)
    sensor.set_pixformat(Sensor.RGB565)

    # same as 02_camera_preview.py
    Display.init(Display.VIRT, width=WIDTH, height=HEIGHT, fps=60)

    MediaManager.init()
    sensor.run()
    time.sleep_ms(800)

    print("preview ON -- open the frame buffer window in CanMV IDE")
    print("saving every %d ms to %s" % (INTERVAL_MS, SAVE_DIR))

    clock = time.clock()
    last_save = time.ticks_ms()

    while True:
        os.exitpoint()
        clock.tick()
        img = sensor.snapshot()

        # save every 5 seconds (before drawing anything, keeps file clean)
        now = time.ticks_ms()
        if time.ticks_diff(now, last_save) >= INTERVAL_MS:
            last_save = now
            seq += 1
            count += 1
            path = "%s/p_%04d.jpg" % (SAVE_DIR, seq)
            try:
                img.save(path)
                print("saved #%d %s  fps=%.1f" % (count, path, clock.fps()))
            except BaseException as e:
                print("SAVE FAIL:", e)

        # show live video (this is what makes the IDE preview update)
        Display.show_image(img)

except KeyboardInterrupt:
    print("user stop")
except BaseException as e:
    print("Exception:", e)
finally:
    if isinstance(sensor, Sensor):
        sensor.stop()
    try:
        Display.deinit()
    except Exception:
        pass
    try:
        MediaManager.deinit()
    except Exception:
        pass
    print("done, saved %d photos" % count)
