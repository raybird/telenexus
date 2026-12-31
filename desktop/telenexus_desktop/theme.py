"""外觀：和 Web Console 相同的配色、繁體中文字型與圖示。"""

from __future__ import annotations

import os
from pathlib import Path

# 系統語系是英文時，中文會挑到別種字型。要在第一次排版之前設定。
os.environ["PANGO_LANGUAGE"] = "zh-tw"

import gi  # noqa: E402

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gtk, Pango  # noqa: E402

# 名稱與數值來自 src/web/public/app/styles.css：（淺色, 深色）。ok、warn 是桌面程式另外需要的
PALETTE = {
    "bg": ("#f4f6f5", "#131817"),
    "surface": ("#ffffff", "#1b2221"),
    "surface-2": ("#eaefed", "#252e2c"),
    "text": ("#18211f", "#e6ecea"),
    "muted": ("#54625f", "#a0aeab"),
    "line": ("#d3dbd9", "#364240"),
    "control-line": ("#7d8b88", "#72817e"),
    "accent": ("#0f6b68", "#74c9c4"),
    "on-accent": ("#ffffff", "#0b2221"),
    "accent-soft": ("#dcecea", "#213836"),
    "danger": ("#ac2b22", "#ff9c92"),
    "on-danger": ("#ffffff", "#36100c"),
    "danger-soft": ("#fbe7e4", "#3a2220"),
    "warn": ("#7a5200", "#f0c674"),
    "warn-soft": ("#fdf0d2", "#3a3019"),
    "ok": ("#17693f", "#6fd3a0"),
    "ok-soft": ("#def3e7", "#1d3a2c"),
}
# libadwaita 的元件讀這些變數，所以對話框、橫幅與開關也會是同一套顏色
ADWAITA = {
    "window-bg-color": "bg", "window-fg-color": "text", "view-bg-color": "surface", "view-fg-color": "text",
    "headerbar-bg-color": "bg", "headerbar-fg-color": "text", "headerbar-backdrop-color": "bg",
    "sidebar-bg-color": "surface-2", "sidebar-fg-color": "text", "sidebar-backdrop-color": "surface-2",
    "sidebar-border-color": "line", "card-bg-color": "surface", "card-fg-color": "text",
    "dialog-bg-color": "surface", "dialog-fg-color": "text", "popover-bg-color": "surface", "popover-fg-color": "text",
    "accent-bg-color": "accent", "accent-fg-color": "on-accent", "accent-color": "accent",
    "destructive-bg-color": "danger", "destructive-fg-color": "on-danger", "destructive-color": "danger",
    "error-bg-color": "danger", "error-fg-color": "on-danger", "error-color": "danger",
    "success-color": "ok", "warning-color": "warn",
}  # fmt: skip
# 英數字後面的標點不看語言，仍會取自別的字型而歪掉，所以指明接在系統字型後面的中文字型；沒有安裝的會略過
CHINESE_FONTS = ("Noto Sans CJK TC", "Noto Sans TC", "Source Han Sans TC", "Noto Sans CJK HK")
ICON_THEME = "Adwaita"  # 隨 GTK 安裝；固定用它，換了圖示佈景主題也不會變成另一種風格
STYLE_FILE = Path(__file__).with_name("style.css")
LOGO_FILE = Path(__file__).resolve().parent.parent / "icon.svg"


def variables(dark: bool, high_contrast: bool = False) -> str:
    colors = {name: pair[dark] for name, pair in PALETTE.items()}
    if high_contrast:
        colors.update(line=colors["control-line"], muted=colors["text"])
    values = {**{f"tn-{name}": value for name, value in colors.items()}, **{key: colors[name] for key, name in ADWAITA.items()}}
    return ":root {" + "".join(f"--{key}: {value};" for key, value in values.items()) + "}"


def fonts(system: str) -> str:
    """system 是系統設定的介面字型，例如「Adwaita Sans 11」。"""
    family = Pango.FontDescription.from_string(system).get_family() or "sans-serif"
    names = [name.strip().replace('"', "") for name in family.split(",")]
    return "window, tooltip, popover {font-family: " + ", ".join(f'"{name}"' for name in (*names, *CHINESE_FONTS)) + ";}"


def apply(display: Gdk.Display) -> None:
    """套用到這個螢幕上的所有視窗，並跟著淺色、深色切換。"""
    settings = Gtk.Settings.get_for_display(display)
    if settings.find_property("gtk-font-rendering"):  # GTK 4.16 起
        # 自動模式算出的文字範圍會少 1 像素：「工」的上緣被切掉，文字改變時也留下殘影。改用系統的字型設定就沒有
        settings.set_property("gtk-font-rendering", Gtk.FontRendering.MANUAL)
    if Gtk.IconTheme(theme_name=ICON_THEME).has_icon("go-home-symbolic"):
        settings.set_property("gtk-icon-theme-name", ICON_THEME)
    manager = Adw.StyleManager.get_for_display(display)
    colors = Gtk.CssProvider()
    style = Gtk.CssProvider()
    style.load_from_string(STYLE_FILE.read_text(encoding="utf-8"))

    def update(*_) -> None:
        font = fonts(settings.get_property("gtk-font-name") or "")
        colors.load_from_string(variables(manager.get_dark(), manager.get_high_contrast()) + font)

    manager.connect("notify::dark", update)
    manager.connect("notify::high-contrast", update)
    settings.connect("notify::gtk-font-name", update)
    update()
    for provider in (colors, style):
        Gtk.StyleContext.add_provider_for_display(display, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)


def set_appearance(name: str) -> None:
    schemes = {"light": Adw.ColorScheme.FORCE_LIGHT, "dark": Adw.ColorScheme.FORCE_DARK}
    Adw.StyleManager.get_default().set_color_scheme(schemes.get(name, Adw.ColorScheme.DEFAULT))
