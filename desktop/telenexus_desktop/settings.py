"""設定：外觀、管理的部署與關於。"""

from __future__ import annotations

from pathlib import Path

from . import config, theme
from .deployment import Deployment, Problem
from .widgets import VERTICAL, box, boxed_list, button, icon, page, section

from gi.repository import Adw, Gio, GLib, Gtk  # isort: skip

PROJECT_URL = "https://github.com/raybird/telenexus"
APPEARANCES = {"system": "跟隨系統", "light": "淺色", "dark": "深色"}


class Settings(Adw.Bin):
    def __init__(self, window, path: Path, app_version: str) -> None:
        super().__init__()
        self.window = window
        look = boxed_list()
        self.appearance = Adw.ComboRow(title="顏色模式", model=Gtk.StringList.new(list(APPEARANCES.values())))
        self.appearance.set_selected(list(APPEARANCES).index(config.load_appearance()))
        self.appearance.connect("notify::selected", self._on_appearance)
        look.append(self.appearance)
        look_note = "選淺色或深色時，從這裡開啟的主控台也會使用。已經開著的主控台要重新開啟。"

        managed = boxed_list()
        self.deployment = Adw.ActionRow(title="部署資料夾", subtitle=GLib.markup_escape_text(str(path)))
        self.change = button("更改", self._on_change)
        self.deployment.add_suffix(self.change)
        managed.append(self.deployment)

        about = boxed_list()
        about.append(Adw.ActionRow(title="桌面程式版本", subtitle=app_version or "沒有版本資訊"))
        self.project = Adw.ActionRow(title="專案網址", subtitle=PROJECT_URL, activatable=True)
        self.project.add_suffix(icon("web-browser-symbolic"))
        self.project.connect("activated", lambda _r: window.open_link(PROJECT_URL))
        about.append(self.project)

        note = "改成管理另一個資料夾時，目前這個部署的服務不會停止。"
        sections = (section("外觀", look, look_note), section("管理的部署", managed, note), section("關於", about))
        self.set_child(page(box(VERTICAL, *sections, spacing=24)))

    @property
    def chosen(self) -> str:
        return list(APPEARANCES)[self.appearance.get_selected()]

    def _on_appearance(self, *_) -> None:
        name = self.chosen
        theme.set_appearance(name)
        try:
            config.save_appearance(name)
        except OSError as error:
            self.window.toast(f"已套用，但無法保留到下次開啟：{error.strerror}")

    def _on_change(self, _button) -> None:
        dialog = Gtk.FileDialog(title="選擇 TeleNexus 的部署資料夾", accept_label="選擇")
        if self.window.path.is_dir():
            dialog.set_initial_folder(Gio.File.new_for_path(str(self.window.path)))

        def chosen(_dialog, result) -> None:
            try:
                folder = dialog.select_folder_finish(result)
            except GLib.Error as error:
                if not error.matches(Gtk.DialogError.quark(), Gtk.DialogError.DISMISSED):
                    self.window.toast(f"無法選擇資料夾：{error.message}")
                return
            self.manage(Path(folder.get_path()) if folder.get_path() else None)

        dialog.select_folder(self.window, None, chosen)

    def manage(self, path: Path | None) -> None:
        """確認是 TeleNexus 的部署才更改；不是的話說明原因，維持原本的設定。"""
        if self.window.occupied():
            return
        try:
            if path is None:
                raise Problem("missing", "這個位置不在這台電腦上。", "請選擇這台電腦上的資料夾。")
            path = path.resolve()
            if path == self.window.path:
                self.window.toast("已經在管理這個部署。")
                return
            Deployment(path).check_directory()
            config.save_deployment(path)
        except Problem as problem:
            hint = HINTS.get(problem.kind, problem.hint)
            self.window.explain("沒有更改管理的部署", f"{problem.message}\n\n{hint}")
        except OSError as error:
            self.window.explain("沒有更改管理的部署", f"無法儲存設定：{error.strerror}")
        else:
            self.window.get_application().manage(path)


HINTS = {  # 原本的說明是給還沒開啟視窗時看的，要使用者到終端機重新安裝
    "missing": "請選擇裡面有 docker-compose.yml 的資料夾。",
    "not-telenexus": "請選擇用安裝程式建立的部署資料夾；從原始碼建置的版本不能用這個程式管理。",
}
