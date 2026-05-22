import time
import re
import sys
from collections import deque
from statistics import median
import cv2
import numpy as np
import pytesseract
import subprocess
import os
import pyautogui
try:
    import Quartz  # macOS only
except Exception:
    Quartz = None
from PyQt6.QtCore import QThread, pyqtSignal

class MonitorEngine(QThread):
    price_updated = pyqtSignal(str)
    alarm_triggered = pyqtSignal(str)  # Message for the alarm
    condition_cleared = pyqtSignal()   # Signal when price returns to normal
    status_updated = pyqtSignal(str)

    def __init__(self):
        super().__init__()
        self.is_running = False
        self.debug_mode = False
        self.monitor_area = None  # {'left': int, 'top': int, 'right': int, 'bottom': int}
        self.upper_limits = []
        self.lower_limits = []
        self._last_debug_save_time = 0.0
        self.stable_mode = True
        self._price_buf = deque(maxlen=3)
        
        # Try to find tesseract if not in PATH (optional, for Mac/Windows)
        # You might need to adjust this path based on your system
        # pytesseract.pytesseract.tesseract_cmd = r'/usr/local/bin/tesseract' 

    def set_debug_mode(self, enabled):
        self.debug_mode = enabled
        if not enabled:
            self._cleanup_debug_images()

    def _cleanup_debug_images(self):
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

    def set_monitor_area(self, x, y, w, h, scale=1.0):
        # Store logical coordinates directly
        # macOS native screencapture uses logical points
        self.monitor_area = {
            'x': int(x),
            'y': int(y),
            'width': int(w),
            'height': int(h)
        }

        if self.debug_mode:
            print(f"[DEBUG] Monitor Area set to (Logical): {self.monitor_area}")

    def set_thresholds(self, upper_str, lower_str):
        self.upper_limits = self._parse_limits(upper_str)
        self.lower_limits = self._parse_limits(lower_str)

    def set_stable_mode(self, enabled):
        self.stable_mode = bool(enabled)
        self._price_buf.clear()

    def _parse_limits(self, limit_str):
        limits = []
        if not limit_str:
            return limits
        parts = limit_str.replace('，', ',').split(',')
        for p in parts:
            try:
                val = float(p.strip())
                limits.append(val)
            except ValueError:
                continue
        return limits

    def _capture_screen_pyautogui(self):
        if not self.monitor_area:
            return None
            
        try:
            # pyautogui.screenshot(region=(left, top, width, height))
            # Region matches logical coordinates on macOS
            # However, pyautogui on macOS might need physical coordinates depending on version/OS
            # But usually it handles it.
            # Let's try to double the coordinates if it's failing (Retina hack)
            # Or use full screen and crop
            
            # METHOD 1: Direct region capture
            # region = (
            #     self.monitor_area['x'],
            #     self.monitor_area['y'],
            #     self.monitor_area['width'],
            #     self.monitor_area['height']
            # )
            # screenshot = pyautogui.screenshot(region=region)
            
            # METHOD 2: Capture full screen and crop (Safest for coordinate mapping)
            screenshot = pyautogui.screenshot()
            
            # Crop using PIL (left, top, right, bottom)
            # Need to handle Retina scaling here if pyautogui returns full res image
            
            # Check size of screenshot vs monitor area
            # If screenshot width > screen logical width, we are on Retina
            img_w, img_h = screenshot.size
            
            # Use PyAutoGUI to get screen size (Logical)
            screen_w, screen_h = pyautogui.size()
            
            # Calculate scale factor
            scale_x = img_w / screen_w
            scale_y = img_h / screen_h
            
            # Use calculated scale
            x = int(self.monitor_area['x'] * scale_x)
            y = int(self.monitor_area['y'] * scale_y)
            w = int(self.monitor_area['width'] * scale_x)
            h = int(self.monitor_area['height'] * scale_y)
            
            if self.debug_mode:
                print(f"[DEBUG] Screen: {screen_w}x{screen_h}, Image: {img_w}x{img_h}, Scale: {scale_x:.2f},{scale_y:.2f}")
                print(f"[DEBUG] Crop: {x},{y},{w},{h}")
            
            margin = max(12, int(min(w, h) * 0.08))
            x0 = max(0, x - margin)
            y0 = max(0, y - margin)
            x1 = min(img_w, x + w + margin)
            y1 = min(img_h, y + h + margin)
            screenshot = screenshot.crop((x0, y0, x1, y1))
            
            if self.debug_mode:
                now = time.time()
                if now - self._last_debug_save_time >= 1.0:
                    full_np = cv2.cvtColor(np.array(pyautogui.screenshot()), cv2.COLOR_RGB2BGR)
                    full_rect_np = full_np.copy()
                    cv2.rectangle(full_rect_np, (x0, y0), (x1, y1), (0, 0, 255), 6)
                    cv2.imwrite("debug_full.png", full_np)
                    cv2.imwrite("debug_full_rect.png", full_rect_np)
                    self._last_debug_save_time = now

            return cv2.cvtColor(np.array(screenshot), cv2.COLOR_RGB2BGR)
            
        except Exception as e:
            if self.debug_mode:
                print(f"[DEBUG] PyAutoGUI Capture Error: {e}")
            return None

    def run(self):
        self.is_running = True
        self.status_updated.emit("正在监控...")

        if sys.platform == "darwin" and Quartz is not None:
            try:
                allowed = bool(Quartz.CGPreflightScreenCaptureAccess())
            except Exception:
                allowed = True
            if not allowed:
                self.status_updated.emit("错误: 未授予“屏幕录制”权限，无法读取Chrome等窗口内容")
        
        while self.is_running:
            if not self.monitor_area:
                self.status_updated.emit("错误: 未设置区域")
                time.sleep(1)
                continue

            try:
                # 1. Capture Screen using PyAutoGUI
                img_np = self._capture_screen_pyautogui()
                
                if img_np is None:
                    self.status_updated.emit("错误: 截图失败(权限?)")
                    time.sleep(1)
                    continue
                
                # 2. Preprocess Image (Grayscale + Thresholding)
                # OpenCV reads as BGR
                gray = cv2.cvtColor(img_np, cv2.COLOR_BGR2GRAY)
                
                gray = cv2.resize(gray, None, fx=4, fy=4, interpolation=cv2.INTER_CUBIC)
                gray = cv2.GaussianBlur(gray, (3, 3), 0)

                avg_brightness = float(np.mean(gray))
                if avg_brightness < 127:
                    _, thresh = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
                else:
                    _, thresh = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)

                kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (2, 2))
                thresh2 = cv2.morphologyEx(thresh, cv2.MORPH_CLOSE, kernel, iterations=1)
                thresh3 = cv2.adaptiveThreshold(
                    gray,
                    255,
                    cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
                    cv2.THRESH_BINARY_INV if avg_brightness < 127 else cv2.THRESH_BINARY,
                    31,
                    5,
                )

                # 3. OCR
                # config: digits only or loose text
                # psm 7: Treat the image as a single text line.
                cfg7 = r'--oem 3 --psm 7 -c tessedit_char_whitelist=0123456789.,+- -c classify_bln_numeric_mode=1 -c user_defined_dpi=300'
                cfg8 = r'--oem 3 --psm 8 -c tessedit_char_whitelist=0123456789.,+- -c classify_bln_numeric_mode=1 -c user_defined_dpi=300'
                candidates = [
                    pytesseract.image_to_string(thresh, config=cfg7),
                    pytesseract.image_to_string(thresh2, config=cfg7),
                    pytesseract.image_to_string(thresh3, config=cfg8),
                ]
                text = ""
                best = ""
                best_len = -1
                for c in candidates:
                    m = re.search(r"[-+]?\d+(?:[.,]\d+)?", c)
                    if m:
                        s = m.group(0).replace(",", ".")
                        if len(s) > best_len:
                            best_len = len(s)
                            best = c
                text = best if best else candidates[0]
                
                if self.debug_mode:
                    print(f"[DEBUG] Raw Text: '{text.strip()}'")
                    cv2.imwrite("debug_captured.png", img_np)
                    cv2.imwrite("debug_processed.png", thresh2)
                    self.status_updated.emit(f"调试: 原始文本 '{text.strip()}'")

                # 4. Parse Price
                price = self._clean_price(text)
                
                if price is not None:
                    self._price_buf.append(price)
                    if self.stable_mode and len(self._price_buf) == self._price_buf.maxlen:
                        stable_price = float(median(self._price_buf))
                    else:
                        stable_price = price
                    self.price_updated.emit(f"{stable_price:.2f}")
                    self._check_alarm(stable_price)
                else:
                    self.price_updated.emit("--")
                    if self.debug_mode:
                        self.status_updated.emit(f"调试: 无法解析 '{text.strip()}'")
                
                time.sleep(0.5) # Check every 0.5 seconds
                
            except pytesseract.TesseractNotFoundError:
                self.status_updated.emit("错误: 未找到Tesseract，请安装并配置路径")
                time.sleep(2)
            except Exception as e:
                print(f"Monitor Error: {e}")
                self.status_updated.emit(f"错误: {str(e)}")
                time.sleep(1)

    def _clean_price(self, text):
        try:
            text = text.replace('o', '0').replace('O', '0').replace('l', '1')
            match = re.search(r"[-+]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:[.,]\d+)?", text)
            if not match:
                return None
            val_str = match.group(0).strip()
            if "," in val_str and "." in val_str:
                val_str = val_str.replace(",", "")
            elif "," in val_str and "." not in val_str:
                parts = val_str.split(",")
                if len(parts) == 2 and len(parts[1]) in (1, 2):
                    val_str = parts[0] + "." + parts[1]
                else:
                    val_str = "".join(parts)
            return float(val_str)
        except:
            pass
        return None

    def _check_alarm(self, price):
        triggered = False
        # Check Upper Limits
        for limit in self.upper_limits:
            if price >= limit:
                self.alarm_triggered.emit(f"价格上涨触发: {price} >= {limit}")
                triggered = True
                return # Trigger once per cycle is enough

        # Check Lower Limits
        for limit in self.lower_limits:
            if price <= limit:
                self.alarm_triggered.emit(f"价格下跌触发: {price} <= {limit}")
                triggered = True
                return

        if not triggered:
            self.condition_cleared.emit()

    def stop(self):
        self.is_running = False
        self.status_updated.emit("监控已停止")
        self._cleanup_debug_images()
        self.wait()
