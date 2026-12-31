"""更新與備份：版本、檢查更新、升級進度，以及升級時建立的備份。"""

from __future__ import annotations

from pathlib import Path

from . import operation
from .backups import Backup
from .widgets import UNKNOWN, VERTICAL, box, boxed_list, button, file_size, icon, icon_button, moment, page, replace_rows, section

from gi.repository import Adw, GLib, Gtk  # isort: skip


class Updates(Gtk.Stack):
    def __init__(self, window, path: Path, app_version: str) -> None:
        super().__init__(transition_type=Gtk.StackTransitionType.CROSSFADE)
        self.window = window
        self.last_backups: object = ()
        self.operation = operation.OperationView(window)

        versions = boxed_list()
        self.version = Adw.ActionRow(title="服務版本", subtitle="讀取中")
        self.check = button("檢查更新", window.on_check_update)
        self.version.add_suffix(self.check)
        versions.append(self.version)
        versions.append(Adw.ActionRow(title="桌面程式版本", subtitle=app_version or "沒有版本資訊"))
        folder = Adw.ActionRow(title="部署資料夾", subtitle=GLib.markup_escape_text(str(path)), activatable=True)
        folder.add_suffix(icon("folder-open-symbolic"))
        folder.connect("activated", lambda _r: window.open_folder(path))
        versions.append(folder)

        self.backups = boxed_list()
        about = "升級時會自動備份設定與資料。退回會還原成當時的內容，之後新增的對話、記憶與排程會消失。"
        self.add_named(page(box(VERTICAL, section("版本", versions), section("備份", self.backups, about), spacing=24)), "main")
        self.add_named(page(self.operation), "operation")

    def show_version(self, version: str | None) -> None:
        self.version.set_subtitle(version or UNKNOWN)

    def show_backups(self, backups: list[Backup] | None) -> None:
        if backups == self.last_backups:  # 沒有變化就不重建，避免打斷鍵盤焦點
            return
        self.last_backups = backups
        if backups is None:
            rows = [Adw.ActionRow(title=UNKNOWN, subtitle="讀不到備份資料夾")]
        else:
            rows = [self._row(backup) for backup in backups] or [Adw.ActionRow(title="還沒有備份", subtitle="第一次從這裡升級時就會建立")]
        replace_rows(self.backups, rows)

    def _row(self, backup: Backup) -> Gtk.Widget:
        when = moment(backup.created)
        about = f"{backup.from_version} 升級到 {backup.to_version} 之前 · {file_size(backup.size)}"
        row = Adw.ActionRow(title=when, subtitle=about if backup.complete else f"{about} · 不完整，不能用來退回")
        if backup.complete:
            copy = icon_button(
                "edit-copy-symbolic", f"複製退回 {backup.from_version} 的命令（{when} 的備份）",
                lambda _b: self.window.copy_restore(backup.restore_command),
            )  # fmt: skip
            row.add_suffix(copy)
        row.add_suffix(icon_button("folder-open-symbolic", f"開啟 {when} 的備份資料夾", lambda _b: self.window.open_folder(backup.path)))
        return row
