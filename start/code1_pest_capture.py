# code1_pest_capture.py -- [CODE 1] Pest trap capture: periodic photo archive + optional preview
#
# ============================ PREVIEW MODES ============================
#   PREVIEW_MODE = "live"    continuous video to CanMV IDE (recommended for tuning)
#   PREVIEW_MODE = "frozen"  push each captured frame, then hold it
#   PREVIEW_MODE = "off"     no preview; IDE can be closed for overnight runs
#   NOTE: non-off modes require the IDE to stay connected, otherwise
#         Display.show_image() blocks.
#
# ============================ VERIFIED ON HARDWARE ============================
#   - snapshot() works without Display init; img.save() writes jpg (~10KB each)
#   - serial screen: cls / fill / line / circle OK
#   - serial screen: xstr needs exactly 10 numeric args, xcenter/ycenter must be 0
#   - sequential naming p_0001.jpg, no overwrite
#   - saving to /data (13.5GB) instead of /sdcard (only 119MB free)
#
# ============================ HARDWARE ============================
#   K230 V3P0 + OV5647 camera (CSI2 ribbon)
#   TJC3224T022 serial screen (optional): GPIO3(TX) / GPIO4(RX) / 115200
#
# ============================ SERIAL SCREEN ============================
#   white ring + red needle (27 deg per saved photo)
#   top-left counter N1, N2, ...
#   red square blinks on every save

import time, os, gc, math
from media.sensor import *
from media.media import *

# ==================== SWITCHES AND PARAMETERS ====================
PREVIEW_MODE = "live"     # "live" / "frozen" / "off"

INTERVAL_MS = 5000        # periodic capture interval
DIFF_TH = 6               # frame-change threshold (lower = more sensitive)
MIN_GAP_MS = 3000         # minimum gap between two saves
LIMIT_MS = 0              # 0 = run forever; for testing set e.g. 20000

SAVE_DIR = "/data/pest"   # /sdcard has only 119MB free, /data has 13.5GB
RES_W, RES_H = 640, 480
ROI = (RES_W // 4, RES_H // 4, RES_W // 2, RES_H // 2)

# ==================== SAVE DIRECTORY ====================
try:
    os.mkdir(SAVE_DIR)
    print("created dir:", SAVE_DIR)
except OSError:
    print("dir exists:", SAVE_DIR)

# ==================== SERIAL SCREEN (optional) ====================
SEP = b"\xff\xff\xff"
scr = None


def screen_init():
    try:
        from machine import UART, FPIOA
        fpioa = FPIOA()
        fpioa.set_function(3, FPIOA.UART1_TXD)
        fpioa.set_function(4, FPIOA.UART1_RXD)
        u = UART(1, baudrate=115200, bits=8, parity=0, stop=1)
        u.write(b"dim=100" + SEP)
        return u
    except BaseException as e:
        print("screen unavailable, continue without it:", e)
        return None


def cmds(u, *items):
    if u is None:
        return
    try:
        for s in items:
            u.write((s.encode() if isinstance(s, str) else s) + SEP)
            time.sleep_ms(4)
    except BaseException:
        pass


CX, CY, R = 160, 120, 90
A0, A1 = 135, 405


def _pt(v, r):
    a = math.radians(A0 + (A1 - A0) * (v % 101) / 100.0)
    return (int(CX + r * math.cos(a)), int(CY + r * math.sin(a)))


_needle = [0]


def screen_gauge(u, value):
    if u is None:
        return
    x1, y1 = _pt(_needle[0], R - 15)
    x2, y2 = _pt(value, R - 15)
    cmds(u,
         "line %d,%d,%d,%d,0" % (CX, CY, x1, y1),
         "line %d,%d,%d,%d,63488" % (CX, CY, x2, y2),
         "circle %d,%d,4,63488" % (CX, CY))
    _needle[0] = value


def screen_init_page(u):
    if u is None:
        return
    cmds(u, "cls 0", "circle %d,%d,%d,65535" % (CX, CY, R))
    for i in range(11):
        a, b = _pt(i * 10, R - 12), _pt(i * 10, R)
        cmds(u, "line %d,%d,%d,%d,33808" % (a[0], a[1], b[0], b[1]))


def screen_text(u, x, y, w, h, font, color, text):
    # verified: exactly 10 numeric args, xcenter/ycenter must be 0
    if u is None:
        return
    cmds(u, 'xstr %d,%d,%d,%d,%d,%d,0,0,0,1,"%s"' % (x, y, w, h, font, color, text))


def screen_blink(u, on=True):
    if u is None:
        return
    cmds(u, "fill 8,8,40,28,%d" % (63488 if on else 0))


# ==================== FILE NAMING: sequence + collision check ====================
def scan_existing():
    n = 0
    try:
        for f in os.listdir(SAVE_DIR):
            if f.startswith("p_") and f.endswith(".jpg"):
                try:
                    n = max(n, int(f[2:6]))
                except ValueError:
                    pass
    except OSError:
        pass
    return n


def next_path(seq):
    while True:
        seq += 1
        p = "%s/p_%04d.jpg" % (SAVE_DIR, seq)
        try:
            os.stat(p)
            continue
        except OSError:
            return p, seq


# ==================== MAIN ====================
sensor = None
count = 0
seq = scan_existing()
preview_ok = False
last_name = ""

try:
    scr = screen_init()
    screen_init_page(scr)

    sensor = Sensor(width=RES_W, height=RES_H)
    sensor.reset()
    sensor.set_framesize(width=RES_W, height=RES_H)
    sensor.set_pixformat(Sensor.RGB565)

    if PREVIEW_MODE != "off":
        # VIRT needs the IDE to consume frames, otherwise it blocks
        from media.display import *
        Display.init(Display.VIRT, width=RES_W, height=RES_H, fps=60)
        preview_ok = True
        print("preview ON: open the frame buffer window in CanMV IDE")
    else:
        print("preview OFF: IDE can be closed for overnight run")

    MediaManager.init()
    sensor.run()
    time.sleep_ms(1000)

    print("interval %d s, save dir %s" % (INTERVAL_MS // 1000, SAVE_DIR))

    last_shot = time.ticks_ms()
    last_save = 0
    prev = None
    t_start = time.ticks_ms()
    clock = time.clock()

    while True:
        os.exitpoint()
        if LIMIT_MS and time.ticks_diff(time.ticks_ms(), t_start) >= LIMIT_MS:
            print("time limit reached, exit")
            break

        clock.tick()
        img = sensor.snapshot()

        st = img.get_statistics(roi=ROI)
        cur = (st.l_mean(), st.a_mean(), st.b_mean())

        now = time.ticks_ms()
        due = time.ticks_diff(now, last_shot) >= INTERVAL_MS
        moved = False
        if prev is not None:
            d = abs(cur[0] - prev[0]) + abs(cur[1] - prev[1]) + abs(cur[2] - prev[2])
            moved = d >= DIFF_TH
            if moved and time.ticks_diff(now, last_save) >= MIN_GAP_MS:
                due = True

        if due:
            path, seq = next_path(seq)
            name = path.split("/")[-1]
            try:
                # 1) save a clean original first (no overlay, for later labeling)
                img.save(path)
                count += 1
                last_name = name
                print("[%s] #%d  L=%.0f A=%.0f B=%.0f%s" % (
                    name, count, cur[0], cur[1], cur[2],
                    "  <-moved" if moved else ""))

                # 2) frozen mode: push this frame (with overlay) to the IDE
                if preview_ok and PREVIEW_MODE == "frozen":
                    img.draw_rectangle(ROI, color=(0, 255, 0), thickness=2)
                    img.draw_string_advanced(8, 8, 28, "#%d  %s" % (count, name),
                                             color=(255, 255, 0))
                    img.draw_string_advanced(8, 44, 22,
                                             "L=%.0f A=%.0f B=%.0f%s" % (
                                                 cur[0], cur[1], cur[2],
                                                 " MOVED" if moved else ""),
                                             color=(0, 255, 255))
                    Display.show_image(img)

                screen_gauge(scr, (count * 10) % 101)
                screen_text(scr, 8, 8, 200, 40, 4, 65535, "N%d" % count)
                screen_blink(scr, True)
                time.sleep_ms(60)
                screen_blink(scr, False)
            except BaseException as e:
                print("SAVE FAIL:", e)
            last_shot = now
            last_save = now
            gc.collect()

        prev = cur

        # 3) live mode: push every frame (continuous video)
        if preview_ok and PREVIEW_MODE == "live":
            img.draw_rectangle(ROI, color=(0, 255, 0), thickness=2)
            img.draw_string_advanced(8, 8, 26,
                                     "N=%d FPS=%.0f" % (count, clock.fps()),
                                     color=(255, 0, 0))
            if last_name:
                img.draw_string_advanced(8, 40, 20, "last: " + last_name,
                                         color=(255, 255, 0))
            Display.show_image(img)

except KeyboardInterrupt:
    print("user stop, saved %d photos" % count)
except BaseException as e:
    print("Exception:", e)
finally:
    if isinstance(sensor, Sensor):
        sensor.stop()
    if preview_ok:
        try:
            Display.deinit()
        except Exception:
            pass
    try:
        if scr is not None:
            scr.deinit()
    except Exception:
        pass
    try:
        MediaManager.deinit()
    except Exception:
        pass
    print("done, total %d photos -> %s" % (count, SAVE_DIR))
