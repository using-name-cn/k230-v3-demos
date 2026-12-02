# camera_5s_diag.py -- same as camera_5s.py but prints diagnostics every second
#
# Purpose: if the IDE preview window is black, this script still tells you
# whether the camera is actually working, by printing frame statistics.
#
# What you should see in the terminal (bottom tab "serial terminal"):
#   [t=1s] fps=38.2  L=51 A=-4 B=2
#   [t=2s] fps=38.4  L=51 A=-4 B=2
#   saved #1 /data/pest/p_0001.jpg
#
# Reading the numbers:
#   L is brightness 0..100.  L=0 means a completely black frame (camera covered
#   or not working).  L=30..80 means a normal scene.  A is red-green, B is
#   blue-yellow; both near 0 means a gray scene.

import time
import os
from media.sensor import *
from media.display import *
from media.media import *

WIDTH = 640
HEIGHT = 480
SAVE_DIR = "/data/pest"
INTERVAL_MS = 5000
DIAG_MS = 1000

try:
    os.mkdir(SAVE_DIR)
    print("created:", SAVE_DIR)
except OSError:
    print("exists:", SAVE_DIR)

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
    print("step 1: sensor ok")

    Display.init(Display.VIRT, width=WIDTH, height=HEIGHT, fps=60)
    print("step 2: display init ok")

    MediaManager.init()
    sensor.run()
    time.sleep_ms(800)
    print("step 3: camera running")

    clock = time.clock()
    last_save = time.ticks_ms()
    last_diag = time.ticks_ms()
    t0 = time.ticks_ms()

    while True:
        os.exitpoint()
        clock.tick()
        img = sensor.snapshot()

        now = time.ticks_ms()

        # diagnostics every second
        if time.ticks_diff(now, last_diag) >= DIAG_MS:
            last_diag = now
            st = img.get_statistics()
            print("[t=%.0fs] fps=%.1f  L=%.0f A=%.0f B=%.0f" % (
                time.ticks_diff(now, t0) / 1000.0,
                clock.fps(), st.l_mean(), st.a_mean(), st.b_mean()))

        # save every 5 seconds
        if time.ticks_diff(now, last_save) >= INTERVAL_MS:
            last_save = now
            seq += 1
            count += 1
            path = "%s/p_%04d.jpg" % (SAVE_DIR, seq)
            try:
                img.save(path)
                print("saved #%d %s" % (count, path))
            except BaseException as e:
                print("SAVE FAIL:", e)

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
