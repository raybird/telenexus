"""執行紀錄：選擇服務、重新讀取與複製。"""

from __future__ import annotations

from .deployment import Deployment, Problem, Status
from .logs import TAIL, Logs, read_logs
from .settings import HINTS
from .shell import OperationError
from .widgets import HORIZONTAL, VERTICAL, box, button, label

from gi.repository import Adw, GLib, Gtk  # isort: skip

ALL = "全部服務"


class LogView(Adw.Bin):
    def __init__(self, window) -> None:
        super().__init__()
        self.window = window
        self.names: list[str | None] = [None]  # 和下拉選單的順序相同；None 是全部
        self.request = 0  # 只顯示最後一次要求的結果
        self.loading = False
        self.asked: str | None = None  # 最後一次要求的服務
        self.updating = False

        self.service = Gtk.DropDown.new_from_strings([ALL])
        self.service.set_hexpand(True)
        self.service.set_halign(Gtk.Align.START)
        self.service.update_property([Gtk.AccessibleProperty.LABEL], ["要查看的服務"])
        self.service.connect("notify::selected", lambda *_: self.updating or self._change())
        self.reload = button("重新讀取", lambda _b: self.load())
        self.copy = button("複製", self._copy)
        self.tools = box(HORIZONTAL, self.service, box(HORIZONTAL, self.reload, self.copy, spacing=8), spacing=8)

        self.message = label("", selectable=True)
        self.text = Gtk.TextView(
            editable=False, cursor_visible=False, accepts_tab=False, wrap_mode=Gtk.WrapMode.WORD_CHAR,
            top_margin=12, bottom_margin=12, left_margin=14, right_margin=14, css_classes=["log", "monospace"],
        )  # fmt: skip
        self.text.update_property([Gtk.AccessibleProperty.LABEL], ["執行紀錄"])
        self.scroll = Gtk.ScrolledWindow(
            child=self.text, hscrollbar_policy=Gtk.PolicyType.NEVER, vexpand=True, overflow=Gtk.Overflow.HIDDEN, css_classes=["tile", "log"]
        )
        about = f"每個服務最近 {TAIL} 行。密碼與 token 已遮蔽；分享之前，請再確認有沒有不想公開的內容。"
        content = box(VERTICAL, self.tools, self.message, self.scroll, label(about, "muted", "small"), spacing=12)
        self.set_child(Adw.Clamp(child=content, maximum_size=1100, margin_top=12, margin_bottom=16, margin_start=20, margin_end=20))
        self._show("讀取中", "")

    @property
    def selected(self) -> str | None:
        return self.names[self.service.get_selected()]

    def show_services(self, status: Status) -> None:
        """有容器的服務才有紀錄。選著的服務還在時維持不變。"""
        services = [service for service in status.services if service.container]
        names = [None, *(service.name for service in services)]
        if names == self.names:
            return
        before = self.selected
        self.updating = True
        self.names = names
        self.service.set_model(Gtk.StringList.new([ALL, *(service.title for service in services)]))
        self.service.set_selected(names.index(before) if before in names else 0)
        self.updating = False
        if self.selected != before:
            self._change()

    def _change(self) -> None:
        self._show("讀取中", "")  # 不留著上一個服務的紀錄，免得看錯或複製錯
        self.load()

    def load(self) -> None:
        service = self.selected
        if self.loading and service == self.asked:
            return  # 重複按時不要同時讀很多次
        self.loading, self.asked = True, service
        self.request += 1
        request = self.request
        self.reload.set_label("讀取中")  # 不停用：停用會讓鍵盤焦點消失

        def done(logs: Logs | None, error: OperationError | None) -> None:
            if request != self.request:
                return
            self.loading = False
            self.reload.set_label("重新讀取")
            if error:
                hint = (HINTS.get(error.kind) or error.hint) if isinstance(error, Problem) else ""
                parts = (error.message, hint, self.window.redacted(error.detail))
                self._show("\n\n".join(part for part in parts if part), "")
                return
            missing = f"讀不到這些服務的紀錄：{'、'.join(logs.unreadable)}。" if logs.unreadable else ""
            text = "\n".join(line.show(with_service=service is None) for line in logs.lines)
            self._show(missing or ("" if text else "還沒有紀錄。"), text)

        self.window.in_background(lambda: read_logs(Deployment(self.window.path), service), done)

    def _show(self, message: str, text: str) -> None:
        self.message.set_label(message)
        self.message.set_visible(bool(message))
        self.scroll.set_visible(bool(text))
        self.copy.set_sensitive(bool(text))
        buffer = self.text.get_buffer()
        buffer.set_text(text)
        buffer.place_cursor(buffer.get_end_iter())
        GLib.idle_add(self._scroll_to_newest)  # 剛顯示、還沒排版時捲動沒有作用

    def _scroll_to_newest(self) -> bool:
        self.text.scroll_to_mark(self.text.get_buffer().get_insert(), 0, True, 0, 1)
        return GLib.SOURCE_REMOVE

    def _copy(self, _button) -> None:
        buffer = self.text.get_buffer()
        self.window.get_clipboard().set(buffer.get_text(*buffer.get_bounds(), False))
        self.window.toast("已複製執行紀錄。")
