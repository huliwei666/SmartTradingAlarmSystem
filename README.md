# 智能盯盘报警系统 (Smart Trading Alarm System)

[![Python](https://img.shields.io/badge/Python-3.8+-blue.svg)](https://www.python.org/)
[![License](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![GUI](https://img.shields.io/badge/GUI-PyQt6-brightgreen.svg)](https://riverbankcomputing.com/software/pyqt/)

智能盯盘系统是一款专为股票交易者和投资者设计的跨平台桌面应用程序。无论您使用的是哪种交易软件、网页或终端，只要能在屏幕上显示的数字，本系统都能通过 **无感框选 + OCR 识别** 技术实现毫秒级的实时监控，并在价格触及设定的上下限时触发声音报警，帮助您彻底解放双眼，不错过任何交易良机。

## 🚀 核心功能与亮点

- **🎯 万能兼容**：基于底层屏幕截取技术，完美兼容各类交易软件（同花顺、东方财富、通达信等）、加密货币平台、甚至网页端K线图。
- **🖱️ 极简操作 (Drag-and-Drop)**：一键呼出透明遮罩，鼠标拖拽即可框选需要监控的价格区域。
- **⚡ 实时精准识别**：内置优化的 Tesseract OCR 引擎，结合灰度、二值化、自适应阈值等多重图像预处理算法，有效过滤背景干扰，对数字字体的识别率极高。
- **📊 智能容错机制**：内置稳定模式（Stable Mode），结合滑动窗口与中位数滤波算法，有效避免因界面闪烁或单次 OCR 识别错误导致的误报。
- **🔔 多阈值自定义报警**：支持同时设置多个“上限预警价”和“下限预警价”（支持英文逗号分隔，如 `100, 105`），触发条件自动响铃。
- **💻 多端支持**：针对 macOS 视网膜屏幕（Retina）进行了自适应缩放处理，确保框选坐标与截屏坐标完美对应。

---

## 🧩 系统架构与业务逻辑

本系统采用了高度解耦的**多 Agent 协作架构**（详见 `AGENTS.md`）：

1. **User Interface Agent (UI Agent)**：前端交互核心。基于 `PyQt6` 构建，负责接收用户输入、渲染主界面、展示实时监控状态与识别到的当前价格。
2. **Selection Agent (选区 Agent)**：通过绘制全屏透明图层，捕捉鼠标的拖拽事件，精确计算并返回绝对屏幕坐标 `(x, y, width, height)`。
3. **Screen Capture Agent (截屏 Agent)**：视觉数据获取层。底层调用操作系统原生截屏 API（如 `pyautogui`/`mss`），根据逻辑坐标进行区域抓取，并处理不同分辨率（如 Retina 屏幕）下的坐标转换。
4. **OCR Agent (图像解析 Agent)**：数据转换核心。
   - **预处理**：对原始截图进行放大、高斯模糊、灰度化、Otsu 二值化以及形态学操作，强化数字轮廓。
   - **识别与清洗**：利用 Tesseract 引擎解析，结合正则表达式（Regex）过滤非数字字符，自动处理千分位符、正负号及小数点，将文本转换为标准的浮点数。
5. **Notification Agent (通知 Agent)**：监听条件满足信号，触发报警提示音，并管理报警的激活与重置状态。
6. **Monitor Agent (编排 Agent)**：中枢大脑。在一个独立的子线程（`QThread`）中运行，统筹上述 Agent，每秒多次循环执行 `截屏 -> 识别 -> 比较 -> 报警` 流程，确保主界面不卡顿。

---

## 🛠️ 技术栈

- **开发语言**: Python 3.8+
- **GUI 框架**: PyQt6
- **截屏模块**: PyAutoGUI / mss
- **OCR 引擎**: Tesseract-OCR (`pytesseract`)
- **图像处理**: OpenCV (`cv2`), Numpy, Pillow (PIL)
- **打包工具**: PyInstaller

---

## 📦 安装与运行指南

### 1. 安装系统依赖：Tesseract-OCR
系统依赖 `Tesseract` 引擎来进行图像文字识别。请根据您的操作系统进行安装：

- **macOS**:
  ```bash
  brew install tesseract
  ```
- **Windows**:
  下载并安装 [Tesseract 官方编译版](https://github.com/UB-Mannheim/tesseract/wiki)。安装后请确保将其安装路径添加至系统的环境变量 `PATH` 中。
- **Linux (Ubuntu/Debian)**:
  ```bash
  sudo apt-get install tesseract-ocr
  ```

### 2. 安装 Python 依赖包

```bash
# 克隆仓库
git clone https://github.com/your-username/smart-trading-alarm.git
cd smart-trading-alarm

# 安装依赖
pip install -r requirements.txt
```
*(注：如果当前项目中未提供 `requirements.txt`，可直接运行 `pip install PyQt6 pyautogui pytesseract opencv-python numpy`)*

### 3. 运行程序

```bash
python core/monitor_engine.py  # 或者运行对应的 main.py
```

---

## 📖 使用说明

1. 启动程序后，点击 **“拖拽选择价格区域”** 按钮。
2. 屏幕将变暗进入框选模式，使用鼠标在你的交易软件上**框选出当前价格数字**。
3. 在主界面输入 **上限预警价** 和 **下限预警价**（例如想要在价格突破100或跌破90时报警，分别输入 `100` 和 `90`）。
4. 勾选或取消 **稳定模式**（建议开启，可大幅降低误报率）。
5. 点击 **“开始监控”**。
6. 系统会实时在界面上显示“当前识别价格”。一旦价格触及阈值，将会自动发出报警声。

---

## 🤝 贡献与开源协议

欢迎提交 Pull Request 或者 Issue 来共同完善此项目！

本项目基于 [MIT License](LICENSE) 开源，您可以自由地使用、修改和分发。
