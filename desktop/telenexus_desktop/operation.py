"""操作進度與結果。總覽與「更新與備份」各有一個，顯示自己那一類的操作。"""

from __future__ import annotations

from .widgets import HORIZONTAL, VERTICAL, box, boxed_list, button, duration, icon, icon_button, label, replace_rows, short_label

from gi.repository import Adw, GLib, Gtk  # isort: skip

SUFFIX = {"running": "進行中", "succeeded": "完成", "failed": "失敗", "interrupted": "中斷"}
STEP_TEXT = {"done": "完成", "failed": "失敗", "waiting": "等待中", "running": "進行中", "interrupted": "中斷"}
_UNAFFECTED = "目前不影響服務"  # 服務可能原本就停著，所以不說「照常執行」
# 進行到哪一步時服務是停著的
_SERVICES = {
    "stop": "正在停止服務",
    "backup": "服務暫停中",
    "verify": "服務暫停中",
    "install": "服務暫停中",
    "start": "服務暫停中",
    "health": "服務已啟動，正在確認",
}

_STEP_STYLE = {"done": "success", "failed": "error", "interrupted": "warning"}
_STEP_ICON = {"done": "object-select-symbolic", "failed": "dialog-error-symbolic", "interrupted": "dialog-warning-symbolic"}


def title(data: dict) -> str:
    versions = f"（{data['from_version']} → {data['to_version']}）" if data.get("to_version") else ""
    return f"{data['title']}{SUFFIX[data['status']]}{versions}"


def summary(data: dict) -> str:
    """第幾步、共幾步，以及服務現在能不能用。"""
    steps = data["steps"]
    current = next((n for n, step in enumerate(steps, 1) if step["state"] in ("running", "failed")), 0)
    if data["status"] == "running":
        if data["operation"] == "update-app":
            services = _UNAFFECTED
        else:
            default = _UNAFFECTED if data["operation"] == "upgrade" else ""
            services = _SERVICES.get(steps[current - 1]["id"], default) if current else default
        return " · ".join(part for part in (f"第 {current} 步，共 {len(steps)} 步" if current else "準備中", services) if part)
    if data["status"] == "succeeded" or not current:
        return ""
    return f"停在第 {current} 步，共 {len(steps)} 步：{steps[current - 1]['title']}"


class OperationView(Gtk.Box):
    def __init__(self, window) -> None:
        super().__init__(orientation=VERTICAL, spacing=18)
        self.title = label("", "headline")
        self.summary = label("", "muted")
        self.bar = Gtk.ProgressBar()
        self.bar.update_property([Gtk.AccessibleProperty.LABEL], ["操作進度"])
        self.message = label("", selectable=True)
        self.done = button("完成", window.on_operation_seen, "suggested-action")
        self.done.set_halign(Gtk.Align.START)
        words = (self.title, self.summary, self.message, self.bar, self.done)
        self.append(box(VERTICAL, *words, spacing=9, css_classes=["tile"]))

        self.restore = Adw.ActionRow(title="退回原本版本的命令", subtitle_selectable=True, css_classes=["property"])
        self.restore.add_suffix(icon_button("edit-copy-symbolic", "複製退回命令", lambda _b: window.copy_restore(self.restore_command)))
        self.restore_command = ""
        self.backup = Adw.ActionRow(title="備份與紀錄", activatable=True, css_classes=["property"])
        self.backup.add_suffix(icon("folder-open-symbolic"))
        self.backup.connect("activated", lambda _r: window.open_folder(self.backup_path))
        self.backup_path = ""
        self.files = boxed_list()
        self.files.append(self.restore)
        self.files.append(self.backup)
        self.append(self.files)

        self.steps = boxed_list()
        self.append(self.steps)
        self.hint = label("可以關閉視窗，升級會在背景繼續。請不要關機或登出。", "muted", "small")
        self.append(self.hint)
        self.detail_text = label("", "caption", "monospace", selectable=True)
        self.detail = Gtk.Expander(label="詳細輸出", child=self.detail_text)
        self.append(self.detail)

    def show_data(self, data: dict) -> None:
        running = data["status"] == "running"
        steps = data["steps"]
        self.title.set_label(title(data))
        self.summary.set_label(summary(data))
        self.summary.set_visible(bool(self.summary.get_label()))
        self.message.set_label(data["message"])
        self.message.set_visible(bool(data["message"]))
        self.message.set_css_classes([] if running or data["status"] == "succeeded" else ["error"])
        self.bar.set_visible(running)
        finished = sum(step["state"] == "done" for step in steps)
        self.bar.set_fraction((finished + 0.5) / len(steps) if steps else 0)
        replace_rows(self.steps, [_step_row(number, step, running) for number, step in enumerate(steps, 1)])
        self.steps.set_visible(bool(steps))
        self.restore_command, self.backup_path = data.get("restore", ""), data.get("backup", "")
        self.restore.set_subtitle(GLib.markup_escape_text(self.restore_command))
        self.restore.set_visible(bool(self.restore_command))
        self.backup.set_subtitle(GLib.markup_escape_text(self.backup_path))
        self.files.set_visible(bool(self.backup_path) and not running)
        self.hint.set_visible(running and data["operation"] == "upgrade")
        self.detail_text.set_label(data["detail"])
        self.detail.set_visible(bool(data["detail"]))
        self.done.set_visible(not running)


def _step_row(number: int, step: dict, running: bool) -> Gtk.Widget:
    state = "interrupted" if step["state"] == "running" and not running else step["state"]
    row = Adw.ActionRow(title=step["title"])
    text = "沒有執行" if state == "waiting" and not running else STEP_TEXT[state]
    if state in ("done", "failed") and "started" in step and "finished" in step:  # 舊版寫的進度檔沒有時間
        row.add_suffix(short_label(duration(step["finished"] - step["started"]), "muted", "small"))
    row.add_suffix(short_label(text, "small", _STEP_STYLE.get(state, "muted")))
    if state == "running":
        row.add_css_class("now")
        mark = Adw.Spinner(width_request=18)
    elif state in _STEP_ICON:
        mark = icon(_STEP_ICON[state], _STEP_STYLE[state])
    else:
        mark = Gtk.Label(label=str(number), css_classes=["muted", "small"], width_request=18)
    row.add_prefix(box(HORIZONTAL, mark))
    return row
