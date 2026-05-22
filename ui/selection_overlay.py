from PyQt6.QtWidgets import QWidget, QApplication
from PyQt6.QtCore import Qt, QRect, pyqtSignal, QPoint
from PyQt6.QtGui import QPainter, QColor, QPen

class SelectionOverlay(QWidget):
    selection_completed = pyqtSignal(QRect)

    def __init__(self):
        super().__init__()
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setCursor(Qt.CursorShape.CrossCursor)
        
        screens = QApplication.screens()
        if screens:
            left = min(s.geometry().left() for s in screens)
            top = min(s.geometry().top() for s in screens)
            right = max(s.geometry().right() for s in screens)
            bottom = max(s.geometry().bottom() for s in screens)
            rect = QRect(QPoint(left, top), QPoint(right, bottom))
        else:
            screen = QApplication.primaryScreen()
            rect = screen.geometry()
        self.setGeometry(rect)
        
        self.start_point = None
        self.end_point = None
        self.is_selecting = False

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            p = event.globalPosition().toPoint()
            self.start_point = p
            self.end_point = p
            self.is_selecting = True
            self.update()

    def mouseMoveEvent(self, event):
        if self.is_selecting:
            self.end_point = event.globalPosition().toPoint()
            self.update()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.is_selecting:
            self.is_selecting = False
            rect = self.get_selection_rect()
            if rect.width() > 5 and rect.height() > 5:
                self.selection_completed.emit(rect)
                self.close()
            else:
                # Too small, maybe accidental click
                self.start_point = None
                self.end_point = None
                self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        # Draw semi-transparent background to dim screen
        painter.fillRect(self.rect(), QColor(0, 0, 0, 100))

        if self.start_point and self.end_point:
            rect_global = self.get_selection_rect()
            rect = QRect(
                rect_global.x() - self.geometry().x(),
                rect_global.y() - self.geometry().y(),
                rect_global.width(),
                rect_global.height(),
            )
            
            # Clear the selected area (make it fully transparent)
            painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Clear)
            painter.fillRect(rect, Qt.GlobalColor.transparent)
            
            # Draw border around selection
            painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
            pen = QPen(QColor(255, 0, 0), 2)
            painter.setPen(pen)
            painter.drawRect(rect)

    def get_selection_rect(self):
        if not self.start_point or not self.end_point:
            return QRect()
            
        x = min(self.start_point.x(), self.end_point.x())
        y = min(self.start_point.y(), self.end_point.y())
        w = abs(self.start_point.x() - self.end_point.x())
        h = abs(self.start_point.y() - self.end_point.y())
        return QRect(x, y, w, h)

    def keyPressEvent(self, event):
        # Allow cancelling with ESC
        if event.key() == Qt.Key.Key_Escape:
            self.close()
