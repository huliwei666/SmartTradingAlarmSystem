import sys
from PyQt6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, 
    QPushButton, QLabel, QLineEdit, QGroupBox, 
    QFormLayout, QMessageBox, QCheckBox, QApplication, QComboBox, QColorDialog
)
from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QFont, QIcon
import time
import threading
import os
import subprocess
import re

from ui.selection_overlay import SelectionOverlay
from core.monitor_engine import MonitorEngine

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("智能盯盘报警系统 - 拖拽选区域版")
        self.setMinimumSize(420, 620)
        self.resize(420, 620)
        
        # State
        self.monitor_area = None
        self.is_monitoring = False
        self.alarm_active = False
        self.is_alarm_acknowledged = False
        self.alarm_thread = None
        self._alarm_proc = None
        self._last_price_value = None
        self._last_trend = "unknown"
        self._trend_text = ""
        self._zone_state = "normal"
        self._zone_text = "正常"
        self._color_up = "#FF2D55"
        self._color_down = "#19C37D"
        
        # Core Engine
        self.monitor_engine = MonitorEngine()
        self.monitor_engine.price_updated.connect(self.update_price_display)
        self.monitor_engine.status_updated.connect(self.update_status_display)
        self.monitor_engine.alarm_triggered.connect(self.trigger_alarm)
        self.monitor_engine.condition_cleared.connect(self.on_condition_cleared)
        
        # UI Setup
        self.init_ui()

    def init_ui(self):
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QVBoxLayout(central_widget)
        main_layout.setSpacing(10)

        # 1. Monitoring Area Settings
        group_area = QGroupBox("监控区域设置")
        layout_area = QVBoxLayout()
        
        self.btn_select_area = QPushButton("拖拽选择价格区域")
        self.btn_select_area.clicked.connect(self.start_selection)
        layout_area.addWidget(self.btn_select_area)
        
        # Add manual scale adjustment for tricky cases
        layout_scale = QHBoxLayout()
        # layout_scale.addWidget(QLabel("缩放修正:"))
        self.input_scale = QLineEdit("1.0") # Default for Quartz (Logical)
        self.input_scale.setFixedWidth(50)
        self.input_scale.setToolTip("使用原生Quartz截图，通常不需要缩放。如需微调可修改。")
        self.input_scale.setVisible(False) # Hide scale input as Quartz handles it automatically
        # layout_scale.addWidget(self.input_scale)
        
        self.chk_show_border = QCheckBox("显示红框")
        self.chk_show_border.setChecked(True)
        layout_scale.addWidget(self.chk_show_border)

        self.chk_blink_border = QCheckBox("红框闪烁")
        self.chk_blink_border.setChecked(True)
        layout_scale.addWidget(self.chk_blink_border)
        
        layout_scale.addStretch()
        layout_area.addLayout(layout_scale)
        
        self.lbl_area_status = QLabel("未选择区域")
        self.lbl_area_status.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_area_status.setStyleSheet("color: gray;")
        layout_area.addWidget(self.lbl_area_status)
        
        group_area.setLayout(layout_area)
        main_layout.addWidget(group_area)

        # 2. Warning Price Configuration
        group_config = QGroupBox("预警价位配置 (英文逗号分隔)")
        layout_config = QFormLayout()
        
        self.input_upper = QLineEdit()
        self.input_upper.setPlaceholderText("例如: 100, 105.5")
        layout_config.addRow("上限预警价 (≥触发):", self.input_upper)
        
        self.input_lower = QLineEdit()
        self.input_lower.setPlaceholderText("例如: 90, 85.5")
        layout_config.addRow("下限预警价 (≤触发):", self.input_lower)

        color_row = QWidget()
        color_layout = QHBoxLayout(color_row)
        color_layout.setContentsMargins(0, 0, 0, 0)
        color_layout.setSpacing(8)
        self.cmb_color_scheme = QComboBox()
        self.cmb_color_scheme.addItems(["国内(涨红跌绿)", "海外(涨绿跌红)", "自定义"])
        self.cmb_color_scheme.currentIndexChanged.connect(self.on_color_scheme_changed)
        color_layout.addWidget(self.cmb_color_scheme, 1)
        self.btn_up_color = QPushButton("↑")
        self.btn_up_color.setToolTip("选择上涨颜色")
        self.btn_up_color.setFixedSize(44, 28)
        self.btn_up_color.clicked.connect(self.pick_up_color)
        self.btn_down_color = QPushButton("↓")
        self.btn_down_color.setToolTip("选择下跌颜色")
        self.btn_down_color.setFixedSize(44, 28)
        self.btn_down_color.clicked.connect(self.pick_down_color)
        color_layout.addWidget(self.btn_up_color)
        color_layout.addWidget(self.btn_down_color)
        layout_config.addRow("涨跌配色:", color_row)
        
        group_config.setLayout(layout_config)
        main_layout.addWidget(group_config)

        # 3. Monitoring Control
        group_control = QGroupBox("监控控制")
        layout_control = QHBoxLayout()
        
        self.btn_start = QPushButton("开始监控")
        self.btn_start.clicked.connect(self.start_monitoring)
        self.btn_stop = QPushButton("停止监控")
        self.btn_stop.clicked.connect(self.stop_monitoring)
        self.btn_stop.setEnabled(False)
        
        self.chk_debug = QCheckBox("调试模式")
        self.chk_debug.stateChanged.connect(self.toggle_debug)

        self.chk_stable = QCheckBox("稳定模式")
        self.chk_stable.setChecked(True)
        
        layout_control.addWidget(self.btn_start)
        layout_control.addWidget(self.btn_stop)
        layout_control.addWidget(self.chk_debug)
        layout_control.addWidget(self.chk_stable)
        group_control.setLayout(layout_control)
        main_layout.addWidget(group_control)

        # 4. Monitoring Status
        group_status = QGroupBox("监控状态")
        layout_status = QVBoxLayout()
        layout_status.setContentsMargins(12, 22, 12, 12)
        layout_status.setSpacing(8)
        
        self.lbl_status = QLabel("等待启动监控")
        self.lbl_status.setWordWrap(True)
        self.lbl_status.setStyleSheet("padding-top: 2px;")
        layout_status.addWidget(self.lbl_status)

        self.lbl_trend = QLabel("—")
        trend_font = QFont()
        trend_font.setPointSize(18)
        trend_font.setBold(True)
        self.lbl_trend.setFont(trend_font)
        self.lbl_trend.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_trend.setStyleSheet("color: #666666;")
        self.lbl_trend.setWordWrap(True)
        self.lbl_trend.setMinimumHeight(32)
        layout_status.addWidget(self.lbl_trend)
        
        self.lbl_price = QLabel("当前识别价格: --")
        font = QFont()
        font.setPointSize(24)
        font.setBold(True)
        self.lbl_price.setFont(font)
        self.lbl_price.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_price.setWordWrap(True)
        layout_status.addWidget(self.lbl_price)
        
        group_status.setLayout(layout_status)
        main_layout.addWidget(group_status)
        self.on_color_scheme_changed(0)

        # 5. Alarm Control
        layout_alarm = QHBoxLayout()
        layout_alarm.addWidget(QLabel("警报声:"))
        self.cmb_alarm_sound = QComboBox()
        self.cmb_alarm_sound.addItems([
            "自定义(警报.wav)",
            "自定义(警告.wav)",
            "自定义(核警报.wav)",
            "紧急(连击哒哒)",
            "紧急(低音)",
            "紧急(潜艇)",
            "紧急(英雄)",
            "普通(玻璃)",
            "普通(叮咚)",
        ])
        layout_alarm.addWidget(self.cmb_alarm_sound)
        layout_alarm.addStretch()
        self.btn_alarm_toggle = QPushButton("关闭警报")
        self.btn_alarm_toggle.clicked.connect(self.toggle_alarm)
        self.btn_alarm_toggle.setEnabled(False)
        layout_alarm.addWidget(self.btn_alarm_toggle)
        main_layout.addLayout(layout_alarm)

        main_layout.addStretch()

    def start_selection(self):
        self.hide() # Hide main window to see screen
        self.hide_monitoring_border() # Hide border if visible
        
        # If there's an existing overlay, close it properly first
        if hasattr(self, 'overlay') and self.overlay:
            self.overlay.close()
            
        # Use QTimer to delay showing overlay slightly so window hides properly
        QTimer.singleShot(200, self._show_overlay)

    def _show_overlay(self):
        # Create a full-screen overlay to capture mouse events
        self.overlay = SelectionOverlay()
        self.overlay.selection_completed.connect(self.on_selection_completed)
        self.overlay.show()
        
        # Activate window to ensure it captures focus
        self.overlay.activateWindow()
        self.overlay.raise_()
        
    def show_monitoring_border(self):
        self.hide_monitoring_border()
            
        self.border_overlay = QWidget()
        self.border_overlay.setWindowFlags(
            Qt.WindowType.FramelessWindowHint | 
            Qt.WindowType.WindowStaysOnTopHint | 
            Qt.WindowType.Tool | 
            Qt.WindowType.WindowTransparentForInput |
            Qt.WindowType.NoDropShadowWindowHint
        )
        self.border_overlay.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.border_overlay.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.border_overlay.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        
        rect = self.monitor_area
        self.border_overlay.setGeometry(rect)
        
        layout = QVBoxLayout(self.border_overlay)
        layout.setContentsMargins(0,0,0,0)
        self.border_label = QLabel()
        self.border_label.setStyleSheet("border: 3px solid red; background-color: transparent;")
        layout.addWidget(self.border_label)
        
        self.border_overlay.show()

        if hasattr(self, "chk_blink_border") and self.chk_blink_border.isChecked():
            self.blink_timer = QTimer(self)
            self.blink_timer.timeout.connect(self._toggle_border_visibility)
            self.blink_timer.start(700)

    def _toggle_border_visibility(self):
        if hasattr(self, "border_label") and self.border_label:
            if "red" in self.border_label.styleSheet():
                self.border_label.setStyleSheet("border: 3px solid transparent; background-color: transparent;")
            else:
                self.border_label.setStyleSheet("border: 3px solid red; background-color: transparent;")

    def hide_monitoring_border(self):
        if hasattr(self, "blink_timer") and self.blink_timer:
            self.blink_timer.stop()
            self.blink_timer = None
        if hasattr(self, 'border_overlay') and self.border_overlay:
            self.border_overlay.close()
            self.border_overlay = None

    def on_selection_completed(self, rect):
        self.show()
        self.monitor_area = rect
        
        # Try to use user input scale first if valid
        try:
            scale = float(self.input_scale.text())
        except:
            scale = 1.0 # Default fallback
            self.input_scale.setText(f"{scale:.1f}")

        self.monitor_engine.set_monitor_area(rect.x(), rect.y(), rect.width(), rect.height(), scale)
        self.lbl_area_status.setText(f"已选择区域: ({rect.x()}, {rect.y()}, {rect.width()}x{rect.height()}) [缩放:{scale:.1f}]")
        self.lbl_area_status.setStyleSheet("color: green;")

    def start_monitoring(self):
        if not self.monitor_area:
            QMessageBox.warning(self, "提示", "请先选择监控区域！")
            return

        self._last_price_value = None
        self._apply_trend_style("unknown")
        self._zone_state = "normal"
        self._zone_text = "正常"
        self._update_hint_label()
        
        # Validate and update scale just in case
        try:
            scale = float(self.input_scale.text())
            rect = self.monitor_area
            self.monitor_engine.set_monitor_area(rect.x(), rect.y(), rect.width(), rect.height(), scale)
        except:
            scale = 1.0
            self.monitor_engine.set_monitor_area(rect.x(), rect.y(), rect.width(), rect.height(), scale)
            self.input_scale.setText("1.0")

        upper = self.input_upper.text()
        lower = self.input_lower.text()
        
        if not upper and not lower:
            QMessageBox.warning(self, "提示", "请至少设置一个预警价格！")
            return
            
        self.monitor_engine.set_thresholds(upper, lower)
        if hasattr(self, "chk_stable"):
            self.monitor_engine.set_stable_mode(self.chk_stable.isChecked())
        self.monitor_engine.start()
        
        # Show visual border around monitored area
        if self.chk_show_border.isChecked():
            self.show_monitoring_border()
        
        self.btn_start.setEnabled(False)
        self.btn_stop.setEnabled(True)
        self.input_upper.setEnabled(False)
        self.input_lower.setEnabled(False)
        self.btn_select_area.setEnabled(False)

    def stop_monitoring(self):
        self.monitor_engine.stop()
        self.monitor_engine.wait()
        self._last_price_value = None
        self._apply_trend_style("unknown")
        self._zone_state = "normal"
        self._zone_text = "正常"
        self._update_hint_label()
        
        # Hide visual border
        self.hide_monitoring_border()
        
        self.btn_start.setEnabled(True)
        self.btn_stop.setEnabled(False)
        self.input_upper.setEnabled(True)
        self.input_lower.setEnabled(True)
        self.btn_select_area.setEnabled(True)
        self.lbl_status.setText("监控已停止")

    def toggle_debug(self, state):
        self.monitor_engine.set_debug_mode(bool(state))
        if state:
            self.lbl_status.setText("调试模式已开启: 将保存截图并输出原始文本")
        else:
            self.lbl_status.setText("调试模式已关闭")
            for p in (
                "debug_captured.png",
                "debug_processed.png",
                "debug_full.png",
                "debug_full_rect.png",
            ):
                try:
                    if os.path.exists(p):
                        os.remove(p)
                except Exception:
                    pass

    def on_color_scheme_changed(self, idx):
        choice = self.cmb_color_scheme.currentText() if hasattr(self, "cmb_color_scheme") else ""
        if "国内" in choice:
            self._color_up = "#FF2D55"
            self._color_down = "#19C37D"
            self.btn_up_color.setEnabled(False)
            self.btn_down_color.setEnabled(False)
        elif "海外" in choice:
            self._color_up = "#19C37D"
            self._color_down = "#FF2D55"
            self.btn_up_color.setEnabled(False)
            self.btn_down_color.setEnabled(False)
        else:
            self.btn_up_color.setEnabled(True)
            self.btn_down_color.setEnabled(True)
        self._apply_color_button_styles()
        self._apply_trend_style(self._last_trend)

    def _apply_color_button_styles(self):
        self.btn_up_color.setStyleSheet(f"background-color: {self._color_up}; color: white; font-weight: bold;")
        self.btn_down_color.setStyleSheet(f"background-color: {self._color_down}; color: white; font-weight: bold;")

    def pick_up_color(self):
        color = QColorDialog.getColor(parent=self)
        if color.isValid():
            self._color_up = color.name()
            self._apply_color_button_styles()
            self._apply_trend_style(self._last_trend)

    def pick_down_color(self):
        color = QColorDialog.getColor(parent=self)
        if color.isValid():
            self._color_down = color.name()
            self._apply_color_button_styles()
            self._apply_trend_style(self._last_trend)

    def _apply_trend_style(self, trend):
        self._last_trend = trend
        def rgba(hex_color, alpha):
            try:
                c = hex_color.lstrip("#")
                r = int(c[0:2], 16)
                g = int(c[2:4], 16)
                b = int(c[4:6], 16)
                return f"rgba({r}, {g}, {b}, {alpha})"
            except Exception:
                return f"rgba(0, 0, 0, {alpha})"
        if trend == "up":
            self._trend_text = "↑ 上涨"
            self.lbl_price.setStyleSheet(f"color: {self._color_up};")
        elif trend == "down":
            self._trend_text = "↓ 下跌"
            self.lbl_price.setStyleSheet(f"color: {self._color_down};")
        elif trend == "flat":
            self._trend_text = "→ 持平"
            self.lbl_price.setStyleSheet("color: #111111;")
        else:
            self._trend_text = ""
            self.lbl_price.setStyleSheet("color: #111111;")
        self._update_hint_label()

    def _update_hint_label(self):
        def rgba(hex_color, alpha):
            try:
                c = hex_color.lstrip("#")
                r = int(c[0:2], 16)
                g = int(c[2:4], 16)
                b = int(c[4:6], 16)
                return f"rgba({r}, {g}, {b}, {alpha})"
            except Exception:
                return f"rgba(0, 0, 0, {alpha})"

        left = self._trend_text
        right = self._zone_text if self._zone_text else ""
        if left and right:
            text = f"{left}  |  {right}"
        else:
            text = left or right or "—"
        self.lbl_trend.setText(text)

        if self._zone_state == "up_cross":
            c = self._color_up
            self.lbl_trend.setStyleSheet(f"color: {c}; background-color: {rgba(c, 0.12)}; padding: 6px 10px; border-radius: 8px;")
        elif self._zone_state == "down_cross":
            c = self._color_down
            self.lbl_trend.setStyleSheet(f"color: {c}; background-color: {rgba(c, 0.12)}; padding: 6px 10px; border-radius: 8px;")
        elif self._last_trend == "up":
            c = self._color_up
            self.lbl_trend.setStyleSheet(f"color: {c}; background-color: {rgba(c, 0.10)}; padding: 6px 10px; border-radius: 8px;")
        elif self._last_trend == "down":
            c = self._color_down
            self.lbl_trend.setStyleSheet(f"color: {c}; background-color: {rgba(c, 0.10)}; padding: 6px 10px; border-radius: 8px;")
        else:
            self.lbl_trend.setStyleSheet("color: #666666; background-color: rgba(0, 0, 0, 0.04); padding: 6px 10px; border-radius: 8px;")

    def update_price_display(self, price_str):
        try:
            v = float(price_str)
        except Exception:
            self._last_price_value = None
            self._apply_trend_style("unknown")
            self.lbl_price.setText(f"当前识别价格: {price_str}")
            return

        if self._last_price_value is None:
            self._last_price_value = v
            self._apply_trend_style("flat")
            self.lbl_price.setText(f"当前识别价格: {price_str}")
            return

        if v > self._last_price_value:
            trend = "up"
        elif v < self._last_price_value:
            trend = "down"
        else:
            trend = "flat"
        self._last_price_value = v
        self._apply_trend_style(trend)
        self.lbl_price.setText(f"当前识别价格: {price_str}")

    def update_status_display(self, status):
        self.lbl_status.setText(status)

    def trigger_alarm(self, message):
        self.lbl_status.setText(f"警报触发: {message}")
        self.lbl_status.setStyleSheet("color: red; font-weight: bold;")

        if "上涨触发" in message:
            self._zone_state = "up_cross"
            m = re.search(r">=\s*([0-9]+(?:\.[0-9]+)?)", message)
            limit = m.group(1) if m else ""
            self._zone_text = f"上穿上限 {limit}".strip()
        elif "下跌触发" in message:
            self._zone_state = "down_cross"
            m = re.search(r"<=\s*([0-9]+(?:\.[0-9]+)?)", message)
            limit = m.group(1) if m else ""
            self._zone_text = f"下破下限 {limit}".strip()
        else:
            self._zone_state = "alarm"
            self._zone_text = "越界"
        self._update_hint_label()

        self.btn_alarm_toggle.setEnabled(True)
        if self.is_alarm_acknowledged:
            self.btn_alarm_toggle.setText("开启警报")
            return

        if not self.alarm_active:
            self.alarm_active = True
            self.btn_alarm_toggle.setText("关闭警报")
            self.alarm_thread = threading.Thread(target=self._play_alarm_loop)
            self.alarm_thread.daemon = True
            self.alarm_thread.start()

            self.showNormal()
            self.activateWindow()

    def on_condition_cleared(self):
        # Stop alarm sound if it's running
        self.alarm_active = False
        self.btn_alarm_toggle.setEnabled(False)
        self.btn_alarm_toggle.setText("关闭警报")
        self._zone_state = "normal"
        self._zone_text = "正常"
        self._update_hint_label()
        try:
            if hasattr(self, "_alarm_proc") and self._alarm_proc and self._alarm_proc.poll() is None:
                self._alarm_proc.terminate()
        except Exception:
            pass
        if sys.platform.startswith("win"):
            try:
                import winsound
                winsound.PlaySound(None, winsound.SND_PURGE)
            except Exception:
                pass
        
        # Reset acknowledgement flag so alarm can trigger again next time
        if self.is_alarm_acknowledged:
            self.is_alarm_acknowledged = False
            
        self.lbl_status.setText("监控中...")
        self.lbl_status.setStyleSheet("color: black;")

    def _play_alarm_loop(self):
        while self.alarm_active:
            try:
                choice = self.cmb_alarm_sound.currentText() if hasattr(self, "cmb_alarm_sound") else ""
                if sys.platform.startswith("win"):
                    import winsound
                    if choice.startswith("自定义("):
                        sound = self._get_alarm_sound_path()
                        if sound and os.path.exists(sound):
                            winsound.PlaySound(sound, winsound.SND_FILENAME | winsound.SND_ASYNC)
                            for _ in range(10):
                                if not self.alarm_active:
                                    break
                                time.sleep(0.15)
                            winsound.PlaySound(None, winsound.SND_PURGE)
                            time.sleep(0.2)
                            continue
                    if "连击" in choice or "哒哒" in choice:
                        for _ in range(8):
                            if not self.alarm_active:
                                break
                            winsound.Beep(900, 80)
                            time.sleep(0.05)
                        time.sleep(0.35)
                    elif "潜艇" in choice:
                        for _ in range(3):
                            if not self.alarm_active:
                                break
                            winsound.Beep(220, 350)
                            time.sleep(0.05)
                        time.sleep(0.35)
                    elif "低音" in choice:
                        winsound.MessageBeep(winsound.MB_ICONHAND)
                        time.sleep(0.55)
                    elif "英雄" in choice:
                        winsound.MessageBeep(winsound.MB_ICONEXCLAMATION)
                        time.sleep(0.55)
                    elif "叮咚" in choice:
                        winsound.MessageBeep(winsound.MB_OK)
                        time.sleep(0.55)
                    else:
                        winsound.MessageBeep(winsound.MB_OK)
                        time.sleep(0.55)
                else:
                    sound = self._get_alarm_sound_path()
                    self._alarm_proc = subprocess.Popen(["afplay", sound], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    self._alarm_proc.wait()
                    time.sleep(0.35)
            except:
                time.sleep(1)

    def _resource_base(self):
        base = getattr(sys, "_MEIPASS", None)
        if base:
            return base
        return os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))

    def _find_custom_wav(self, filename):
        base = self._resource_base()
        candidates = [
            os.path.join(base, filename),
            os.path.join(os.path.dirname(__file__), "..", filename),
        ]
        for p in candidates:
            p2 = os.path.abspath(p)
            if os.path.exists(p2):
                return p2
        return None

    def _get_alarm_sound_path(self):
        choice = self.cmb_alarm_sound.currentText() if hasattr(self, "cmb_alarm_sound") else ""
        if choice.startswith("自定义(") and choice.endswith(")"):
            name = choice[len("自定义("):-1]
            p = self._find_custom_wav(name)
            if p:
                return p
        if "连击" in choice or "哒哒" in choice:
            p = "/System/Library/Sounds/Ping.aiff"
        elif "潜艇" in choice:
            p = "/System/Library/Sounds/Submarine.aiff"
        elif "低音" in choice:
            p = "/System/Library/Sounds/Basso.aiff"
        elif "英雄" in choice:
            p = "/System/Library/Sounds/Hero.aiff"
        elif "叮咚" in choice:
            p = "/System/Library/Sounds/Pop.aiff"
        else:
            p = "/System/Library/Sounds/Glass.aiff"
        return p if os.path.exists(p) else "/System/Library/Sounds/Glass.aiff"

    def toggle_alarm(self):
        if self.alarm_active:
            self.alarm_active = False
            self.is_alarm_acknowledged = True
            self.btn_alarm_toggle.setText("开启警报")
            self.btn_alarm_toggle.setEnabled(True)
            self.lbl_status.setStyleSheet("color: black;")
            self.lbl_status.setText("监控中 (警报已静音)...")
        else:
            if self.is_alarm_acknowledged:
                self.is_alarm_acknowledged = False
            self.btn_alarm_toggle.setText("关闭警报")
            self.btn_alarm_toggle.setEnabled(True)
        try:
            if hasattr(self, "_alarm_proc") and self._alarm_proc and self._alarm_proc.poll() is None:
                self._alarm_proc.terminate()
        except Exception:
            pass
        if sys.platform.startswith("win"):
            try:
                import winsound
                winsound.PlaySound(None, winsound.SND_PURGE)
            except Exception:
                pass
