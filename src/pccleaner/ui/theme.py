from __future__ import annotations

DARK_QSS = """
QWidget { background: #10131a; color: #f5f7fb; font-family: Segoe UI; font-size: 14px; }
QMainWindow { background: #10131a; }
QFrame#sidebar { background: #171b24; border-right: 1px solid #2b3240; }
QLabel#brand { font-size: 22px; font-weight: 700; color: #8ef0c8; padding: 18px 12px; }
QPushButton { background: #242b38; border: 1px solid #343d4d; border-radius: 9px; padding: 10px 14px; }
QPushButton:hover { background: #303a4b; }
QPushButton#primary { background: #54d6a7; color: #07100d; border: none; font-weight: 700; padding: 12px 22px; }
QPushButton#danger { background: #d85c70; color: white; border: none; font-weight: 700; }
QPushButton#nav { text-align: left; background: transparent; border: none; color: #aab3c2; padding: 12px; }
QPushButton#nav:checked, QPushButton#nav:hover { background: #252d3b; color: #ffffff; }
QFrame#card { background: #1a202b; border: 1px solid #2b3442; border-radius: 14px; }
QLabel#title { font-size: 28px; font-weight: 700; }
QLabel#muted { color: #9aa5b5; }
QProgressBar { background: #252c38; border: none; border-radius: 6px; height: 12px; text-align: center; }
QProgressBar::chunk { background: #54d6a7; border-radius: 6px; }
QTableWidget { background: #171c25; border: 1px solid #2b3442; gridline-color: #293241; border-radius: 10px; }
QHeaderView::section { background: #242b38; color: #c5cedb; padding: 8px; border: none; }
QComboBox, QSpinBox, QLineEdit { background: #1b222e; border: 1px solid #354052; border-radius: 7px; padding: 8px; }
QCheckBox { spacing: 8px; }
"""


LIGHT_QSS = (
    DARK_QSS.replace("#10131a", "#f5f7fb")
    .replace("#171b24", "#ffffff")
    .replace("#1a202b", "#ffffff")
    .replace("#171c25", "#ffffff")
    .replace("#f5f7fb", "#18202b")
    .replace("#ffffff", "#18202b")
)
