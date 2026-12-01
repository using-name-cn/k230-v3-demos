# K230 V3.0 开发板 · 功能示例集

嘉楠 **CanMV-K230-LP4 V3.0**（RISC-V AI SoC）的 MicroPython 功能示例与配套工具。
内容整理自官方客户资料包，**129 个示例全部配有中文功能说明**。

- 板型：`CanMV-K230-LP4 V3.0`（板载 HDMI / 以太网 / WiFi / 3×MIPI-CSI）
- 固件：`CanMV_K230_V3P0_micropython_v1.3`
- 语言：MicroPython（片上 KPU 跑 AI 推理，nncase 2.9.0）

---

## 一、这块板能做什么

| 功能域 | 能力 | 示例数 |
|---|---|---|
| 视觉基础 | 摄像头采集、HDMI/屏幕显示、绘图、图像滤波 | 63 |
| AI 推理 | 人脸检测/识别/关键点、手势、姿态、跌倒、OCR、YOLOv8、语音 | 37 |
| 颜色与追踪 | 颜色识别、多色块追踪、循线 | 7 |
| 条码识别 | 二维码 / 条形码 / DataMatrix / AprilTag | 6 |
| 音视频 | G711 编解码、WAV 录制播放、H.264 编码、MP4 封装与播放 | 6 |
| 网络 | TCP / UDP / HTTP 客户端与服务端、iperf3 测速、有线与 WiFi | 10 |
| 图形界面 | LVGL 界面与触摸 | 2 |
| 系统基础 | 文件、JSON、线程、时间、内存、加解密 | 14 |

完整逐项清单见 **[docs/功能清单.md](docs/功能清单.md)**（129 行明细 + 硬件依赖统计 + 推荐上手顺序）。

---

## 二、目录结构

```
k230-v3-demos/
├─ docs/
│   ├─ 功能清单.md          129 个示例的功能说明与依赖统计
│   └─ 功能清单.json        同上，机器可读
├─ examples/                按功能分类的官方示例（17 个分类）
│   ├─ 00-Micropython-Basics/
│   ├─ 01-Media/
│   ├─ 03-Cipher/
│   ├─ 04-AI-Demo/
│   ├─ 05-nncase-Runtime/
│   ├─ 07-April-Tags/
│   ├─ 08-Codes/
│   ├─ 09-Color-Tracking/
│   ├─ 10-Drawing/
│   ├─ 11-Feature-Detection/
│   ├─ 12-Image-Filters/
│   ├─ 14-Socket/
│   ├─ 15-LVGL/
│   ├─ 16-AI-Cube/
│   └─ 99-HelloWorld/
└─ tools/
    ├─ k230.py              串口工具（raw REPL：运行/上传/下载/REPL）
    ├─ k230_gui.py          图形控制台（tkinter，零安装）
    ├─ scan_examples.py     扫描示例生成功能清单
    └─ tests/               协议实现离线单测
```

---

## 三、怎么用

### 1. 板子准备

固件在 TF 卡里，**没卡不能启动**：

| 步骤 | 说明 |
|---|---|
| ① 烧卡 | 用 Rufus 把 `CanMV_K230_V3P0_micropython_v1.3...img` 写入 microSD（16/32GB）|
| ② 插卡上电 | 卡插进板子，接 `POWER` + `USB OTG` 两根线（缺一不可）|
| ③ 确认 | 电脑出现名为 `CanMV` 的 U 盘 + 一个 USB 串口，即为启动成功 |

### 2. 连接与运行

```bash
python tools/k230.py ports        # 找串口（CanMV 固件启动后是 1209:abd1）
python tools/k230.py info         # 读固件版本 / 内存 / 文件系统
python tools/k230.py run examples/99-HelloWorld/helloworld.py
python tools/k230.py ls /sdcard   # 列板端文件
python tools/k230.py push local.py /sdcard/main.py   # 设为开机自启
```

或双击图形控制台：`python tools/k230_gui.py`

### 3. 推荐上手顺序

| 阶段 | 目标 | 示例 |
|---|---|---|
| ① | 验证链路 | `99-HelloWorld/helloworld.py` |
| ② | 看到画面 | `10-Drawing/image_drawing.py` |
| ③ | 识别 | `08-Codes/find_qrcodes.py`、`04-AI-Demo/face_detection.py` |
| ④ | 追踪 | `09-Color-Tracking/single_color_code_tracking.py` |
| ⑤ | 联动控制 | 自写：识别结果 → UART 总线舵机 |
| ⑥ | 联网 | `14-Socket/tcp_client.py`、`http_server.py` |

---

## 四、硬件依赖速查

多数示例需要摄像头（`CSI0/CSI1/CSI2` 任一）与显示输出（HDMI 用 `Display.LT9611`，MIPI 屏用 `Display.ST7701`）。
纯算法示例（绘图、滤波、特征检测）可只靠摄像头 + IDE 帧缓冲运行，不需要屏幕。

---

## 五、说明

- 示例代码来自嘉楠官方客户资料包，版权归原作者所有，此处仅作整理与索引。
- `tools/` 下的工具为配套脚本：因目标机器启用了 Smart App Control（拦截未签名 exe），故用纯 Python 实现，无需安装任何软件。
