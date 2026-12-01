# 入门脚本（start）

按顺序跑，每步都能看到明确结果。全部**不需要外接 HDMI 屏**——画面直接显示在 CanMV IDE 的预览窗口里。

| 顺序 | 文件 | 做什么 | 你应该看到 |
|---|---|---|---|
| ① | `01_hello.py` | 打印固件/内存/文件系统 | 终端输出 `Hello K230!` 和版本信息 |
| ② | `02_camera_preview.py` | 摄像头实时预览 + 帧率 | IDE 预览窗口出现画面，左上角显示 FPS |
| ③ | `03_qrcode.py` | 二维码识别 | 对准二维码后出现红框，终端打印内容 |

## 怎么用

1. 打开桌面上的 **CanMV IDE K230**
2. 在 IDE 里新建文件，把某个脚本的内容整个复制进去
3. 点左下角的 **运行**（绿色三角）
4. 点 **停止** 结束（脚本里有 `os.exitpoint()`，停止按钮才会立刻生效）

## 常见问题

| 现象 | 原因 | 处理 |
|---|---|---|
| 提示串口被占用 | 别的程序占着 COM 口（一次只能一个） | 关掉串口助手/另一个 IDE 实例 |
| 点运行没画面 | 用了 `Display.VIRT` 但没在 IDE 里跑 | 必须在 CanMV IDE 内运行，预览窗口才有图 |
| 画面卡住/帧率极低 | 分辨率过高 | 把 `WIDTH/HEIGHT` 降到 320x240 再试 |
| 停止按钮没反应 | 脚本循环里缺 `os.exitpoint()` | 三个脚本都已加，自己改代码时注意保留 |

## 下一步

跑通这三个之后，`examples/` 目录下有 129 个官方示例可以直接拿来改：

- 人脸检测：`examples/04-AI-Demo/face_detection.py`
- 颜色追踪：`examples/09-Color-Tracking/single_color_code_tracking.py`
- 手势识别：`examples/04-AI-Demo/hand_recognition.py`
- 网络上报：`examples/14-Socket/tcp_client.py`
