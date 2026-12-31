"""各頁面共用的元件與文字格式。"""

from __future__ import annotations

import re
import time
from datetime import datetime

from . import theme  # noqa: F401 - 要在載入 Pango 之前設定語言
from gi.repository import Adw, Gtk, Pango  # isort: skip

VERTICAL, HORIZONTAL = Gtk.Orientation.VERTICAL, Gtk.Orientation.HORIZONTAL
UNKNOWN = "無法取得"


def label(text: str = "", *classes: str, selectable: bool = False, xalign: float = 0, **properties) -> Gtk.Label:
    return Gtk.Label(
        label=text, wrap=True, wrap_mode=Pango.WrapMode.WORD_CHAR, selectable=selectable, xalign=xalign, css_classes=classes, **properties
    )


def short_label(text: str, *classes: str) -> Gtk.Label:
    return Gtk.Label(label=text, css_classes=classes, valign=Gtk.Align.CENTER)


def icon(name: str, *classes: str, size: int = 18) -> Gtk.Image:
    """裝飾用的圖示；意思一定另外有文字。"""
    return Gtk.Image(icon_name=name, pixel_size=size, css_classes=classes, accessible_role=Gtk.AccessibleRole.PRESENTATION)


def box(orientation: Gtk.Orientation, *children: Gtk.Widget, spacing: int = 0, **properties) -> Gtk.Box:
    made = Gtk.Box(orientation=orientation, spacing=spacing, **properties)
    for child in children:
        made.append(child)
    return made


def button(text: str, handler, *classes: str, icon_name: str = "") -> Gtk.Button:
    made = Gtk.Button(label=text, valign=Gtk.Align.CENTER, css_classes=["action", *classes])
    if icon_name:
        made.set_child(box(HORIZONTAL, icon(icon_name, size=16), Gtk.Label(label=text), spacing=8, halign=Gtk.Align.CENTER))
        made.update_property([Gtk.AccessibleProperty.LABEL], [text])
    made.connect("clicked", handler)
    return made


def icon_button(icon_name: str, name: str, handler) -> Gtk.Button:
    made = Gtk.Button(icon_name=icon_name, tooltip_text=name, valign=Gtk.Align.CENTER, css_classes=["flat"])
    made.update_property([Gtk.AccessibleProperty.LABEL], [name])
    made.connect("clicked", handler)
    return made


def boxed_list() -> Gtk.ListBox:
    return Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE, css_classes=["boxed-list"])


def replace_rows(rows_of: Gtk.ListBox, rows: list[Gtk.Widget]) -> None:
    rows_of.remove_all()
    for row in rows:
        rows_of.append(row)


def section(title: str, child: Gtk.Widget, description: str = "") -> Adw.PreferencesGroup:
    group = Adw.PreferencesGroup(title=title, description=description)
    group.add(child)
    return group


def page(child: Gtk.Widget) -> Gtk.Widget:
    clamp = Adw.Clamp(child=child, maximum_size=880, margin_top=12, margin_bottom=28, margin_start=20, margin_end=20)
    return Gtk.ScrolledWindow(child=clamp, hscrollbar_policy=Gtk.PolicyType.NEVER, vexpand=True)


# --- 文字格式 ---------------------------------------------------------------


def duration(seconds: float) -> str:
    """操作步驟花的時間。"""
    seconds = max(0, round(seconds))
    if seconds < 60:
        return f"{seconds} 秒"
    minutes, rest = divmod(seconds, 60)
    return f"{minutes} 分 {rest} 秒" if rest else f"{minutes} 分"


def age(since: float) -> str:
    """服務已經執行多久，只取最大的單位。"""
    seconds = time.time() - since
    for size, unit in ((86400, "天"), (3600, "小時"), (60, "分鐘")):
        if seconds >= size:
            return f"{int(seconds // size)} {unit}"
    return "不到 1 分鐘"


def moment(when: datetime) -> str:
    days = (datetime.now().date() - when.date()).days
    day = {0: "今天", 1: "昨天"}.get(days) or (f"{when.month}月{when.day}日" if when.year == datetime.now().year else f"{when:%Y-%m-%d}")
    return f"{day} {when:%H:%M}"


def file_size(size: float) -> str:
    for unit in ("B", "KB", "MB"):
        if size < 1000:
            return f"{size:.0f} {unit}"
        size /= 1000
    return f"{size:.1f} GB"


def plain_notes(markdown: str) -> str:
    """更新紀錄是 Markdown；視窗只需要讀得順的純文字。"""
    text = re.sub(r"^#+ +", "", markdown, flags=re.MULTILINE)
    text = re.sub(r"^( *)[-*] +", r"\1• ", text, flags=re.MULTILINE)
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    return re.sub(r"\*\*|`", "", text)
