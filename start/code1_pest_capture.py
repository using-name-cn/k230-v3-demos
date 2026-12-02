# code1_pest_capture.py -- [CODE 1] periodic photo capture + live preview on CanMV
#
# PREVIEW_MODE:
#   "live"   = live video in CanMV IDE (needs IDE connected)
#   "frozen" = push each captured photo, then hold it
#   "off"    = no preview; IDE may be closed (overnight run)
#
# EVERY 5 s: save one jpg to /data/pest/p_0001.jpg, p_0002.jpg, ...
# OPTIONAL: TJC serial screen on GPIO3(TX)/GPIO4(RX) @115200 shows count.

import time, os, gc, math
from media.sensor import *
from media.media import *

PREVIEW_MODE = "live"
INTERVAL_MS = 5000
DIFF_TH = 6
MIN_GAP_MS = 3000
LIMIT_MS = 0
SAVE_DIR = "/data/pest"
W, H = 640, 480
ROI = (160, 120, 320, 240)

try:
    os.mkdir(SAVE_DIR)
except OSError:
    pass


# ---------- serial screen: optional ----------
SEP = b"\xff\xff\xff"
scr = None
try:
    from machine import UART, FPIOA
    _f = FPIOA()
    _f.set_function(3, FPIOA.UART1_TXD)
    _f.set_function(4, FPIOA.UART1_RXD)
    scr = UART(1, baudrate=115200, bits=8, parity=0, stop=1)
except BaseException as e:
    print("screen skip:", e)
    scr = None


def ssend(txt):
    if scr is None:
        return
    try:
        scr.write(txt.encode() + SEP)
        time.sleep_ms(3)
    except BaseException:
        pass


def screen_page():
    ssend("cls 0")
    ssend("circle 160,120,90,65535")
    ssend("line 160,120,160,45,33808")


def screen_count(n):
    ssend("cls 0")
    ssend("circle 160,120,90,65535")
    ssend("fill 8,8,40,28,63488")
    ssend('xstr 20,60,280,50,2,65535,0,0,0,1,"N%d"' % n)


# ---------- camera + display ----------
sensor = Sensor(width=W, height=H)
sensor.reset()
sensor.set_framesize(width=W, height=H)
sensor.set_pixformat(Sensor.RGB565)

preview = PREVIEW_MODE != "off"
if preview:
    from media.display import *
    Display.init(Display.VIRT, width=W, height=H, fps=60)

MediaManager.init()
sensor.run()
time.sleep_ms(1000)

screen_page()

count = 0
seq = 0
for _f2 in os.listdir(SAVE_DIR):
    if _f2.startswith("p_"):
        try:
            seq = max(seq, int(_f2[2:6]))
        except ValueError:
            pass

print("start: interval=%ds dir=%s preview=%s" % (INTERVAL_MS // 1000, SAVE_DIR, PREVIEW_MODE))

last_shot = time.ticks_ms()
t_start = time.ticks_ms()
last_stat = None
clock = time.clock()

while True:
    os.exitpoint()
    if LIMIT_MS and time.ticks_diff(time.ticks_ms(), t_start) >= LIMIT_MS:
        break

    clock.tick()
    img = sensor.snapshot()
    st = img.get_statistics(roi=ROI)
    cur = (st.l_mean(), st.a_mean(), st.b_mean())

    now = time.ticks_ms()
    due = time.ticks_diff(now, last_shot) >= INTERVAL_MS
    if last_stat is not None:
        d = abs(cur[0] - last_stat[0]) + abs(cur[1] - last_stat[1]) + abs(cur[2] - last_stat[2])
        if d >= DIFF_TH:
            due = True

    if due:
        seq += 1
        path = "%s/p_%04d.jpg" % (SAVE_DIR, seq)
        img.save(path)
        count += 1
        print("[%s] #%d L=%.0f A=%.0f B=%.0f" % (path, count, cur[0], cur[1], cur[2]))
        screen_count(count)
        last_shot = now

    last_stat = cur

    if preview:
        img.draw_rectangle(ROI, color=(0, 255, 0), thickness=2)
        img.draw_string_advanced(8, 8, 26, "N=%d FPS=%.0f" % (count, clock.fps()), color=(255, 0, 0))
        Display.show_image(img)

    gc.collect()
