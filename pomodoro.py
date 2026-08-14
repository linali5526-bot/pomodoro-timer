"""
番茄钟桌面应用 — Pomodoro Timer
使用 Python + PyQt6 构建
"""
import sys
import json
import os
import math
import threading
import winsound
from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QFrame,
    QDialog, QSpinBox, QFormLayout,
    QCheckBox, QLineEdit
)
from PyQt6.QtCore import Qt, QTimer, QRectF, QPointF
from PyQt6.QtGui import QPainter, QPen, QColor, QFont

# ─── 配置 ────────────────────────────────────────────────────────
CONFIG_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")
DEFAULT_CONFIG = {
    "work_duration": 25,
    "short_break": 5,
    "long_break": 15,
    "pomodoros_before_long": 4,
    "sound_enabled": True,
    "always_on_top": False,
    "auto_start_breaks": True,
    "auto_start_work": False,
}

def load_config():
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                cfg = json.load(f)
                for k, v in DEFAULT_CONFIG.items():
                    if k not in cfg:
                        cfg[k] = v
                return cfg
        except Exception:
            pass
    return DEFAULT_CONFIG.copy()

def save_config(cfg):
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2, ensure_ascii=False)

# ─── 颜色主题 ─────────────────────────────────────────────────────
class Theme:
    BG = "#1E1E2E"
    BG_LIGHT = "#2A2A3E"
    BG_CARD = "#313244"
    TEXT = "#CDD6F4"
    TEXT_DIM = "#6C7086"
    WORK = "#E74C3C"
    WORK_GLOW = "#FF6B6B"
    SHORT_BREAK = "#2ECC71"
    SHORT_BREAK_GLOW = "#55EFC4"
    LONG_BREAK = "#3498DB"
    LONG_BREAK_GLOW = "#74B9FF"
    BTN_BG = "#45475A"
    BTN_HOVER = "#585B70"
    ACCENT = "#F38BA8"

# ─── 模式元数据 ──────────────────────────────────────────────────
MODE_DATA = {
    "work": {
        "color": Theme.WORK, "glow": Theme.WORK_GLOW,
        "label": "🍅 工作中", "short_label": "🍅 工作",
        "duration_key": "work_duration",
    },
    "short_break": {
        "color": Theme.SHORT_BREAK, "glow": Theme.SHORT_BREAK_GLOW,
        "label": "☕ 短休息", "short_label": "☕ 短休",
        "duration_key": "short_break",
    },
    "long_break": {
        "color": Theme.LONG_BREAK, "glow": Theme.LONG_BREAK_GLOW,
        "label": "🌴 长休息", "short_label": "🌴 长休",
        "duration_key": "long_break",
    },
}

def _btn_style(bg, fg, hover, pressed, radius=12, size=15, disabled=None):
    """Build a QPushButton stylesheet with optional :disabled state."""
    css = f"""
        QPushButton {{
            background: {bg}; color: {fg};
            border: none; border-radius: {radius}px;
            padding: 14px; font-size: {size}px;
            font-weight: bold; font-family: 'Microsoft YaHei';
        }}
        QPushButton:hover {{ background: {hover}; }}
        QPushButton:pressed {{ background: {pressed}; }}
    """
    if disabled:
        css += f"""
            QPushButton:disabled {{
                background: {disabled[0]}; color: {disabled[1]};
            }}
        """
    return css

# ─── 圆形进度环组件 ─────────────────────────────────────────────
class ProgressRing(QWidget):
    """自定义绘制的圆形进度环"""
    # Cached fonts (never change, created once)
    TIME_FONT = QFont("Consolas", 42, QFont.Weight.Bold)
    MODE_FONT = QFont("Microsoft YaHei", 13, QFont.Weight.Bold)
    TASK_FONT = QFont("Microsoft YaHei", 9)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.progress = 0.0  # 0.0 ~ 1.0
        self.color = Theme.WORK
        self.glow_color = Theme.WORK_GLOW
        self.time_text = "25:00"
        self.mode_text = "工作"
        self.task_text = ""
        self.setMinimumSize(280, 280)
        self.setMaximumSize(280, 280)

    def set_state(self, progress, color, glow_color, time_text, mode_text, task_text=""):
        """Batch-update all ring properties with a single repaint."""
        self.progress = max(0.0, min(1.0, progress))
        self.color = color
        self.glow_color = glow_color
        self.time_text = time_text
        self.mode_text = mode_text
        self.task_text = task_text
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        w = self.width()
        h = self.height()
        cx, cy = w / 2, h / 2
        radius = min(w, h) / 2 - 16
        ring_width = 10

        # 背景环
        bg_pen = QPen(QColor(Theme.BG_CARD), ring_width)
        bg_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(bg_pen)
        rect = QRectF(cx - radius, cy - radius, radius * 2, radius * 2)
        painter.drawArc(rect, 0, 360 * 16)

        # 进度环
        if self.progress > 0:
            progress_pen = QPen(QColor(self.color), ring_width)
            progress_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.setPen(progress_pen)
            angle = int(self.progress * 360 * 16)
            painter.drawArc(rect, 90 * 16, -angle)

            # 发光端点
            if self.progress > 0.01:
                end_angle = math.radians(90 - self.progress * 360)
                dot_x = cx + radius * 0.95 * math.cos(end_angle)
                dot_y = cy - radius * 0.95 * math.sin(end_angle)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor(self.glow_color))
                painter.drawEllipse(QPointF(dot_x, dot_y), 6, 6)

        # 时间文字
        painter.setPen(QColor(Theme.TEXT))
        painter.setFont(self.TIME_FONT)
        painter.drawText(QRectF(0, cy - 40, w, 50), Qt.AlignmentFlag.AlignCenter, self.time_text)

        # 模式文字
        painter.setPen(QColor(self.color))
        painter.setFont(self.MODE_FONT)
        painter.drawText(QRectF(0, cy + 15, w, 25), Qt.AlignmentFlag.AlignCenter, self.mode_text)

        # 任务文字
        if self.task_text:
            painter.setPen(QColor(Theme.TEXT_DIM))
            painter.setFont(self.TASK_FONT)
            task_display = self.task_text[:20] + "..." if len(self.task_text) > 20 else self.task_text
            painter.drawText(QRectF(0, cy + 42, w, 20), Qt.AlignmentFlag.AlignCenter, task_display)

        painter.end()


# ─── 番茄指示器 ─────────────────────────────────────────────────
class TomatoIndicator(QWidget):
    """显示番茄完成进度的小圆点"""
    # Pre-created GDI objects (never change)
    _FILL_PEN = Qt.PenStyle.NoPen
    _FILL_BRUSH = QColor(Theme.WORK)
    _EMPTY_PEN = QPen(QColor(Theme.BTN_BG), 2)
    _LEAF_PEN = QPen(QColor("#27AE60"), 1.5)

    def __init__(self, count=4, parent=None):
        super().__init__(parent)
        self.total = count
        self.completed = 0
        self.setFixedHeight(30)

    def set_state(self, completed, total):
        self.completed = completed
        self.total = total
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        w = self.width()
        dot_size = 14
        gap = 8
        total_w = self.total * dot_size + (self.total - 1) * gap
        start_x = (w - total_w) / 2

        for i in range(self.total):
            x = start_x + i * (dot_size + gap)
            y = (self.height() - dot_size) / 2
            if i < self.completed:
                painter.setPen(self._FILL_PEN)
                painter.setBrush(self._FILL_BRUSH)
                painter.drawEllipse(QRectF(x, y, dot_size, dot_size))
                painter.setPen(self._LEAF_PEN)
                painter.drawLine(QPointF(x + dot_size/2, y), QPointF(x + dot_size/2, y - 4))
            else:
                painter.setPen(self._EMPTY_PEN)
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawEllipse(QRectF(x, y, dot_size, dot_size))
        painter.end()


# ─── 设置对话框 ──────────────────────────────────────────────────
class SettingsDialog(QDialog):
    def __init__(self, config, parent=None):
        super().__init__(parent)
        self.config = config
        self.setWindowTitle("⚙ 设置")
        self.setStyleSheet(f"""
            QDialog {{
                background-color: {Theme.BG};
                color: {Theme.TEXT};
            }}
            QLabel {{
                color: {Theme.TEXT};
                font-size: 13px;
            }}
            QSpinBox {{
                background-color: {Theme.BG_CARD};
                color: {Theme.TEXT};
                border: 1px solid {Theme.BTN_BG};
                border-radius: 6px;
                padding: 6px 10px;
                font-size: 14px;
                min-width: 60px;
            }}
            QSpinBox:focus {{
                border-color: {Theme.WORK};
            }}
            QCheckBox {{
                color: {Theme.TEXT};
                font-size: 13px;
                spacing: 8px;
            }}
            QCheckBox::indicator {{
                width: 18px;
                height: 18px;
                border-radius: 4px;
                border: 2px solid {Theme.BTN_BG};
                background: {Theme.BG_CARD};
            }}
            QCheckBox::indicator:checked {{
                background: {Theme.WORK};
                border-color: {Theme.WORK};
            }}
            QPushButton {{
                background-color: {Theme.WORK};
                color: white;
                border: none;
                border-radius: 8px;
                padding: 10px 30px;
                font-size: 14px;
                font-weight: bold;
            }}
            QPushButton:hover {{
                background-color: {Theme.WORK_GLOW};
            }}
        """)
        self.setFixedWidth(340)
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(16)
        layout.setContentsMargins(24, 24, 24, 24)

        # 时长设置
        title = QLabel("⏱ 时长设置（分钟）")
        title.setStyleSheet(f"font-size: 15px; font-weight: bold; color: {Theme.ACCENT};")
        layout.addWidget(title)

        form = QFormLayout()
        form.setSpacing(12)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)

        self.work_spin = QSpinBox()
        self.work_spin.setRange(1, 120)
        self.work_spin.setValue(self.config["work_duration"])
        form.addRow("🍅 工作时长:", self.work_spin)

        self.short_spin = QSpinBox()
        self.short_spin.setRange(1, 30)
        self.short_spin.setValue(self.config["short_break"])
        form.addRow("☕ 短休息:", self.short_spin)

        self.long_spin = QSpinBox()
        self.long_spin.setRange(1, 60)
        self.long_spin.setValue(self.config["long_break"])
        form.addRow("🌴 长休息:", self.long_spin)

        self.pomo_spin = QSpinBox()
        self.pomo_spin.setRange(2, 8)
        self.pomo_spin.setValue(self.config["pomodoros_before_long"])
        form.addRow("🔄 长休前番茄数:", self.pomo_spin)

        layout.addLayout(form)

        # 行为设置
        sep = QFrame()
        sep.setFrameShape(QFrame.Shape.HLine)
        sep.setStyleSheet(f"background-color: {Theme.BG_CARD}; max-height: 1px;")
        layout.addWidget(sep)

        behavior_title = QLabel("🔧 行为设置")
        behavior_title.setStyleSheet(f"font-size: 15px; font-weight: bold; color: {Theme.ACCENT};")
        layout.addWidget(behavior_title)

        self.sound_cb = QCheckBox("🔊 启用声音提醒")
        self.sound_cb.setChecked(self.config["sound_enabled"])
        layout.addWidget(self.sound_cb)

        self.auto_break_cb = QCheckBox("▶ 工作结束后自动开始休息")
        self.auto_break_cb.setChecked(self.config["auto_start_breaks"])
        layout.addWidget(self.auto_break_cb)

        self.auto_work_cb = QCheckBox("▶ 休息结束后自动开始工作")
        self.auto_work_cb.setChecked(self.config["auto_start_work"])
        layout.addWidget(self.auto_work_cb)

        # 保存按钮
        layout.addSpacing(8)
        save_btn = QPushButton("💾 保存")
        save_btn.clicked.connect(self.accept)
        layout.addWidget(save_btn, alignment=Qt.AlignmentFlag.AlignCenter)

    def get_config(self):
        return {
            "work_duration": self.work_spin.value(),
            "short_break": self.short_spin.value(),
            "long_break": self.long_spin.value(),
            "pomodoros_before_long": self.pomo_spin.value(),
            "sound_enabled": self.sound_cb.isChecked(),
            "always_on_top": self.config.get("always_on_top", False),
            "auto_start_breaks": self.auto_break_cb.isChecked(),
            "auto_start_work": self.auto_work_cb.isChecked(),
        }


# ─── 主窗口 ──────────────────────────────────────────────────────
class PomodoroWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.config = load_config()
        self.mode = "work"  # work / short_break / long_break
        self.state = "idle"  # idle / running / paused
        self.remaining_seconds = self.config["work_duration"] * 60
        self.total_seconds = self.remaining_seconds
        self.completed_pomodoros = 0
        self.today_pomodoros = 0
        self.today_focus_seconds = 0
        self.current_task = ""

        self.init_ui()
        self.apply_settings()
        self.update_display()

        # 计时器
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)

    def init_ui(self):
        self.setWindowTitle("🍅 番茄钟")
        self.setMinimumSize(380, 600)
        self.setFixedSize(380, 640)

        # 主样式
        self.setStyleSheet(f"""
            QMainWindow {{
                background-color: {Theme.BG};
            }}
            QWidget {{
                background-color: transparent;
            }}
        """)

        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QVBoxLayout(central)
        main_layout.setSpacing(0)
        main_layout.setContentsMargins(20, 10, 20, 20)

        # ── 顶部栏 ──
        top_bar = QHBoxLayout()
        title_label = QLabel("🍅 番茄钟")
        title_label.setStyleSheet(f"""
            font-size: 18px;
            font-weight: bold;
            color: {Theme.TEXT};
            font-family: 'Microsoft YaHei';
        """)
        top_bar.addWidget(title_label)
        top_bar.addStretch()

        # 置顶按钮
        self.pin_btn = QPushButton("📌")
        self.pin_btn.setFixedSize(36, 36)
        self.pin_btn.setToolTip("窗口置顶")
        self.pin_btn.setStyleSheet(f"""
            QPushButton {{
                background: {Theme.BG_CARD};
                border: none;
                border-radius: 8px;
                font-size: 16px;
            }}
            QPushButton:hover {{ background: {Theme.BTN_HOVER}; }}
            QPushButton:checked {{ background: {Theme.WORK}; }}
        """)
        self.pin_btn.setCheckable(True)
        self.pin_btn.setChecked(self.config["always_on_top"])
        self.pin_btn.clicked.connect(self.toggle_pin)
        top_bar.addWidget(self.pin_btn)

        # 设置按钮
        settings_btn = QPushButton("⚙")
        settings_btn.setFixedSize(36, 36)
        settings_btn.setToolTip("设置")
        settings_btn.setStyleSheet(f"""
            QPushButton {{
                background: {Theme.BG_CARD};
                border: none;
                border-radius: 8px;
                font-size: 16px;
            }}
            QPushButton:hover {{ background: {Theme.BTN_HOVER}; }}
        """)
        settings_btn.clicked.connect(self.open_settings)
        top_bar.addWidget(settings_btn)

        main_layout.addLayout(top_bar)
        main_layout.addSpacing(8)

        # ── 任务输入 ──
        task_layout = QHBoxLayout()
        task_label = QLabel("📝")
        task_label.setStyleSheet("font-size: 14px;")
        task_layout.addWidget(task_label)

        self.task_input = QLineEdit()
        self.task_input.setPlaceholderText("输入当前任务...")
        self.task_input.setStyleSheet(f"""
            QLineEdit {{
                background: {Theme.BG_CARD};
                color: {Theme.TEXT};
                border: 1px solid {Theme.BTN_BG};
                border-radius: 8px;
                padding: 8px 14px;
                font-size: 13px;
                font-family: 'Microsoft YaHei';
            }}
            QLineEdit:focus {{
                border-color: {Theme.WORK};
            }}
            QLineEdit::placeholder {{
                color: {Theme.TEXT_DIM};
            }}
        """)
        self.task_input.textChanged.connect(self._on_task_changed)
        task_layout.addWidget(self.task_input)
        main_layout.addLayout(task_layout)
        main_layout.addSpacing(12)

        # ── 模式切换 ──
        mode_layout = QHBoxLayout()
        mode_layout.setSpacing(6)

        self.mode_buttons = {}
        for mode_id, mdata in MODE_DATA.items():
            btn = QPushButton(mdata["short_label"])
            btn.setFixedHeight(36)
            btn.setCheckable(True)
            btn.clicked.connect(lambda checked, m=mode_id: self.switch_mode(m))
            mode_layout.addWidget(btn)
            self.mode_buttons[mode_id] = btn

        self.mode_buttons["work"].setChecked(True)
        self.update_mode_buttons_style()
        main_layout.addLayout(mode_layout)
        main_layout.addSpacing(20)

        # ── 圆形进度环 ──
        ring_container = QWidget()
        ring_container.setFixedHeight(290)
        ring_layout = QVBoxLayout(ring_container)
        ring_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.ring = ProgressRing()
        ring_layout.addWidget(self.ring, alignment=Qt.AlignmentFlag.AlignCenter)
        main_layout.addWidget(ring_container)
        main_layout.addSpacing(16)

        # ── 控制按钮 ──
        ctrl_layout = QHBoxLayout()
        ctrl_layout.setSpacing(12)

        self.start_btn = QPushButton("▶  开始")
        self.start_btn.setFixedHeight(50)
        self.start_btn.setStyleSheet(_btn_style(
            Theme.WORK, "white", Theme.WORK_GLOW, Theme.WORK,
            disabled=(Theme.BTN_BG, Theme.TEXT_DIM),
        ))
        self.start_btn.clicked.connect(self.start_timer)
        ctrl_layout.addWidget(self.start_btn, stretch=2)

        self.pause_btn = QPushButton("⏸ 暂停")
        self.pause_btn.setFixedHeight(50)
        self.pause_btn.setEnabled(False)
        self.pause_btn.setStyleSheet(_btn_style(
            Theme.BTN_BG, Theme.TEXT, Theme.BTN_HOVER, Theme.BTN_BG
        ))
        self.pause_btn.clicked.connect(self.pause_timer)
        ctrl_layout.addWidget(self.pause_btn, stretch=1)

        self.reset_btn = QPushButton("↺")
        self.reset_btn.setFixedSize(50, 50)
        self.reset_btn.setStyleSheet(_btn_style(
            Theme.BG_CARD, Theme.TEXT, Theme.BTN_HOVER, Theme.BG_CARD
        ))
        self.reset_btn.clicked.connect(self.reset_timer)
        ctrl_layout.addWidget(self.reset_btn)

        main_layout.addLayout(ctrl_layout)
        main_layout.addSpacing(20)

        # ── 番茄指示器 ──
        self.tomato_indicator = TomatoIndicator(self.config["pomodoros_before_long"])
        main_layout.addWidget(self.tomato_indicator, alignment=Qt.AlignmentFlag.AlignCenter)
        main_layout.addSpacing(8)

        # ── 统计栏 ──
        stats_layout = QHBoxLayout()

        self.pomo_count_label = QLabel()
        self.pomo_count_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.pomo_count_label.setStyleSheet(f"""
            color: {Theme.TEXT_DIM};
            font-size: 12px;
            font-family: 'Microsoft YaHei';
        """)
        stats_layout.addWidget(self.pomo_count_label)

        main_layout.addLayout(stats_layout)
        main_layout.addStretch()

    def update_mode_buttons_style(self):
        for mode_id, btn in self.mode_buttons.items():
            md = MODE_DATA[mode_id]
            if btn.isChecked():
                btn.setStyleSheet(f"""
                    QPushButton {{
                        background: {md['color']}; color: white;
                        border: none; border-radius: 8px;
                        padding: 8px 16px; font-size: 13px;
                        font-weight: bold; font-family: 'Microsoft YaHei';
                    }}
                    QPushButton:hover {{ background: {md['glow']}; }}
                """)
            else:
                btn.setStyleSheet(f"""
                    QPushButton {{
                        background: {Theme.BG_CARD}; color: {Theme.TEXT_DIM};
                        border: none; border-radius: 8px;
                        padding: 8px 16px; font-size: 13px;
                        font-family: 'Microsoft YaHei';
                    }}
                    QPushButton:hover {{
                        background: {Theme.BTN_HOVER}; color: {Theme.TEXT};
                    }}
                """)

    def _mode_color(self):
        return MODE_DATA[self.mode]["color"]

    def _mode_glow(self):
        return MODE_DATA[self.mode]["glow"]

    def _mode_label(self):
        return MODE_DATA[self.mode]["label"]

    def _mode_duration(self):
        return self.config[MODE_DATA[self.mode]["duration_key"]] * 60

    def format_time(self, seconds):
        m = seconds // 60
        s = seconds % 60
        return f"{m:02d}:{s:02d}"

    def _on_task_changed(self, text):
        self.current_task = text.strip()

    def update_display(self):
        time_str = self.format_time(self.remaining_seconds)
        label = self._mode_label()

        # 进度 — single batched ring update (one repaint instead of two)
        progress = 1.0 - (self.remaining_seconds / self.total_seconds) if self.total_seconds > 0 else 0.0
        self.ring.set_state(progress, self._mode_color(), self._mode_glow(),
                            time_str, label, self.current_task)

        # 窗口标题
        if self.state == "running":
            self.setWindowTitle(f"{time_str} - {label}")
        elif self.state == "paused":
            self.setWindowTitle(f"⏸ {time_str} - 已暂停")
        else:
            self.setWindowTitle("🍅 番茄钟")

        # 按钮状态
        if self.state == "idle":
            self.start_btn.setEnabled(True)
            self.start_btn.setText("▶  开始")
            self.pause_btn.setEnabled(False)
        elif self.state == "running":
            self.start_btn.setEnabled(False)
            self.pause_btn.setEnabled(True)
        elif self.state == "paused":
            self.start_btn.setEnabled(True)
            self.start_btn.setText("▶  继续")
            self.pause_btn.setEnabled(False)

        # 统计
        focus_min = self.today_focus_seconds // 60
        if focus_min >= 60:
            focus_str = f"{focus_min // 60}h{focus_min % 60:02d}m"
        else:
            focus_str = f"{focus_min}m"
        self.pomo_count_label.setText(
            f"🍅 今日完成: {self.today_pomodoros} 个  |  ⏱ 专注: {focus_str}"
        )

    # ── 计时逻辑 ──
    def tick(self):
        if self.remaining_seconds > 0:
            self.remaining_seconds -= 1
            if self.mode == "work":
                self.today_focus_seconds += 1
            self.update_display()
        else:
            self.timer.stop()
            self.on_timer_finished()

    def on_timer_finished(self):
        if self.config["sound_enabled"]:
            self.play_notification_sound()

        # Determine next mode and whether to auto-start
        if self.mode == "work":
            self.completed_pomodoros += 1
            self.today_pomodoros += 1
            self._update_tomato_indicator()
            next_mode = ("long_break"
                         if self.completed_pomodoros % self.config["pomodoros_before_long"] == 0
                         else "short_break")
            auto_start = self.config["auto_start_breaks"]
        else:
            next_mode = "work"
            auto_start = self.config["auto_start_work"]

        self.switch_mode(next_mode)
        if auto_start:
            self.start_timer()

        self.update_display()
        self.show_notification()

    def play_notification_sound(self):
        """播放提示音 — runs on background thread to avoid freezing UI."""
        def _beep():
            try:
                import time
                for _ in range(3):
                    winsound.Beep(880, 300)
                    time.sleep(0.1)
            except Exception:
                pass
        threading.Thread(target=_beep, daemon=True).start()

    def show_notification(self):
        """在窗口标题闪烁提醒"""
        if self.mode == "work":
            msg = "休息结束，开始新的番茄！"
        else:
            msg = f"🍅 第 {self.completed_pomodoros} 个番茄完成！休息一下~"
        self.setWindowTitle(f"⚡ {msg}")

    def start_timer(self):
        self.state = "running"
        self.timer.start(1000)
        self.update_display()

    def pause_timer(self):
        self.state = "paused"
        self.timer.stop()
        self.update_display()

    def _reset_timer(self):
        """Reset the countdown to the current mode's full duration."""
        self.remaining_seconds = self._mode_duration()
        self.total_seconds = self.remaining_seconds

    def reset_timer(self):
        self.state = "idle"
        self.timer.stop()
        self._reset_timer()
        self.update_display()

    def switch_mode(self, mode):
        self.mode = mode
        self.state = "idle"
        self.timer.stop()
        self._reset_timer()

        for m, btn in self.mode_buttons.items():
            btn.setChecked(m == mode)
        self.update_mode_buttons_style()

        # Update start button color via shared helper
        md = MODE_DATA[mode]
        self.start_btn.setStyleSheet(_btn_style(
            md["color"], "white", md["glow"], md["color"],
            disabled=(Theme.BTN_BG, Theme.TEXT_DIM),
        ))

        self.update_display()

    def toggle_pin(self):
        pinned = self.pin_btn.isChecked()
        self.config["always_on_top"] = pinned
        save_config(self.config)
        self.apply_settings()

    def apply_settings(self):
        if self.config["always_on_top"]:
            self.setWindowFlags(self.windowFlags() | Qt.WindowType.WindowStaysOnTopHint)
        else:
            self.setWindowFlags(self.windowFlags() & ~Qt.WindowType.WindowStaysOnTopHint)
        self.show()

    def open_settings(self):
        dialog = SettingsDialog(self.config, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            new_config = dialog.get_config()
            self.config.update(new_config)
            save_config(self.config)

            # 更新番茄指示器
            self.tomato_indicator.total = self.config["pomodoros_before_long"]

            # 如果空闲状态，重新设置时长
            if self.state == "idle":
                self.remaining_seconds = self.get_mode_duration()
                self.total_seconds = self.remaining_seconds

            self.apply_settings()
            self.update_display()

    def closeEvent(self, event):
        """关闭窗口时保存配置"""
        save_config(self.config)
        event.accept()


# ─── 入口 ────────────────────────────────────────────────────────
def main():
    app = QApplication(sys.argv)

    # 全局字体
    font = QFont("Microsoft YaHei", 10)
    app.setFont(font)

    # 高 DPI 支持
    app.setStyle("Fusion")

    window = PomodoroWindow()
    window.show()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
