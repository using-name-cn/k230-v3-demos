# 02_camera_preview.py —— 摄像头实时预览（画面显示在 IDE 里）
#
# 说明：
#   用 Display.VIRT（虚拟显示）把画面送到 CanMV IDE 的预览窗口，
#   不需要接 HDMI 显示器。若接了 HDMI 屏，把 Display.VIRT 换成 Display.LT9611 即可。
#
# 运行：在 CanMV IDE 里打开本文件 → 点"运行"（左下角会出画面）
# 停止：点 IDE 的"停止"，或 Ctrl-C

import time
import os
import gc

from media.sensor import *
from media.display import *
from media.media import *

WIDTH = 640
HEIGHT = 480

sensor = None

try:
    sensor = Sensor(width=WIDTH, height=HEIGHT)
    sensor.reset()
    sensor.set_framesize(width=WIDTH, height=HEIGHT)
    sensor.set_pixformat(Sensor.RGB565)

    # 输出到 IDE 预览窗口（虚拟显示）
    Display.init(Display.VIRT, width=WIDTH, height=HEIGHT, fps=60)

    MediaManager.init()
    sensor.run()

    clock = time.clock()
    while True:
        os.exitpoint()          # 必须：不调用则"停止"按钮无效
        clock.tick()
        img = sensor.snapshot()

        # 在画面上叠加帧率和分辨率，方便判断性能
        img.draw_string_advanced(6, 6, 24, "FPS: %.1f" % clock.fps(), color=(255, 0, 0))
        img.draw_string_advanced(6, 36, 24, "%dx%d" % (WIDTH, HEIGHT), color=(255, 0, 0))

        Display.show_image(img)
        gc.collect()

except KeyboardInterrupt:
    print("user stop")
except BaseException as e:
    print("Exception:", e)
finally:
    if isinstance(sensor, Sensor):
        sensor.stop()
    Display.deinit()
    os.exitpoint(os.EXITPOINT_ENABLE_SLEEP)
    time.sleep_ms(100)
    MediaManager.deinit()
    print("已释放资源")
