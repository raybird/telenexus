"""總覽：服務能不能用、現在在做什麼，以及啟停。"""

from __future__ import annotations

from . import operation
from .deployment import Status, Work
from .widgets import (
    HORIZONTAL, UNKNOWN, VERTICAL, age, box, boxed_list, button, icon, label, moment, page, replace_rows, section, short_label,
)  # fmt: skip

from gi.repository import Adw, GLib, Gtk  # isort: skip

OVERALL = {
    "running": ("服務正常執行中", "object-select-symbolic", "tone-ok"),
    "starting": ("服務啟動中", "content-loading-symbolic", "tone-busy"),
    "partial": ("部分服務異常", "dialog-warning-symbolic", "tone-warn"),
    "stopped": ("服務已停止", "media-playback-stop-symbolic", "tone-off"),
}
SERVICES = {
    "telenexus": ("chat-message-new-symbolic", "Telegram、排程與主控台"),
    "agent-runner": ("system-run-symbolic", "執行聊天與排程的 AI 工作"),
    "memoria": ("drive-harddisk-symbolic", "保存與搜尋過去的對話"),
    "tunnel-manager": ("phone-symbolic", "在手機上切換模型時使用"),
    "memoria-ui": ("web-browser-symbolic", "在瀏覽器查看長期記憶"),
}
_STOPPED = ("已停止", "尚未建立", "尚未啟動")


class Stat(Gtk.Box):
    def __init__(self, name: str, icon_name: str) -> None:
        super().__init__(orientation=VERTICAL, spacing=4, hexpand=True, css_classes=["tile", "stat"])
        self.head = box(HORIZONTAL, icon(icon_name, "muted", size=15), label(name, "muted", "small", hexpand=True), spacing=7)
        self.append(self.head)
        self.value = label("", "value")
        self.note = label("", "muted", "small")
        self.append(self.value)
        self.append(self.note)
        self.alert = label("", "small", hexpand=True)
        self.warning = box(HORIZONTAL, icon("dialog-warning-symbolic", size=15), self.alert, spacing=7, visible=False, css_classes=["alert"])
        self.append(self.warning)
        self.put("讀取中")

    def put(self, value: str, note: str = "") -> None:
        self.value.set_label(value)
        self.note.set_label(note or " ")

    def warn(self, text: str) -> None:
        self.alert.set_label(text)
        self.warning.set_visible(bool(text))


class Overview(Gtk.Stack):
    def __init__(self, window) -> None:
        super().__init__(transition_type=Gtk.StackTransitionType.CROSSFADE)
        self.window = window
        self.last_rows: list = []
        self.loading = Adw.StatusPage(child=Adw.Spinner(width_request=48, height_request=48))
        self.operation = operation.OperationView(window)
        for name, child in {
            "loading": self.loading,
            "problem": self._problem_page(window),
            "main": self._main_page(window),
            "operation": page(self.operation),
        }.items():
            self.add_named(child, name)
        self.show_loading()

    def _problem_page(self, window) -> Gtk.Widget:
        self.problem_text = label(selectable=True, xalign=0.5)
        self.problem_detail = label("", "muted", "caption", "monospace", selectable=True, xalign=0.5)
        self.retry = button("重試", lambda _b: window.refresh(), "suggested-action")
        self.retry.set_halign(Gtk.Align.CENTER)
        self.choose = button("選擇部署資料夾", lambda _b: window.show_page("settings"))
        self.choose.set_halign(Gtk.Align.CENTER)
        content = box(VERTICAL, self.problem_text, self.problem_detail, self.retry, self.choose, spacing=18)
        self.problem = Adw.StatusPage(icon_name="dialog-warning-symbolic", child=content, css_classes=["compact", "trouble"])
        return self.problem

    def _main_page(self, window) -> Gtk.Widget:
        self.orb = box(VERTICAL, valign=Gtk.Align.CENTER)
        self.headline = label("", "headline")
        self.explain = label("", "muted")
        words = box(VERTICAL, self.headline, self.explain, spacing=3, hexpand=True, valign=Gtk.Align.CENTER)

        self.buttons = {
            "restart": button("重新啟動", lambda _b: window.on_operation("restart")),
            "stop": button("停止", lambda _b: window.on_operation("stop")),
            "start": button("啟動", lambda _b: window.on_operation("start"), icon_name="media-playback-start-symbolic"),
        }
        self.console = button("開啟主控台", window.on_console, icon_name="window-new-symbolic")
        self.follow = button("查看進度", lambda _b: window.show_page("updates"), "suggested-action")
        self.pair = box(HORIZONTAL, self.buttons["restart"], self.buttons["stop"], spacing=8, homogeneous=True)
        self.actions = box(HORIZONTAL, self.pair, self.buttons["start"], self.console, self.follow, spacing=8, valign=Gtk.Align.CENTER)
        self.hero = box(
            HORIZONTAL, box(HORIZONTAL, self.orb, words, spacing=16, hexpand=True), self.actions, spacing=16, css_classes=["tile"]
        )

        self.work = Stat("執行中的工作", "system-run-symbolic")
        self.model = Stat("目前模型", "starred-symbolic")
        self.change_model = button("更換", lambda opener: window.on_console(opener, "#/models"), "in-tile")
        self.change_model.set_tooltip_text("在主控台更換模型")
        self.change_model.update_property([Gtk.AccessibleProperty.LABEL], ["更換模型"])
        self.model.head.append(self.change_model)
        self.backup = Stat("最近的備份", "document-save-symbolic")
        self.stats = box(HORIZONTAL, self.work, self.model, self.backup, spacing=12, homogeneous=True)
        self.services = boxed_list()
        return page(box(VERTICAL, self.hero, self.stats, section("服務", self.services), spacing=20))

    # --- 內容 -------------------------------------------------------------

    def show_loading(self, title: str = "讀取狀態中") -> None:
        self.loading.set_title(title)
        self.set_visible_child_name("loading")

    def show_problem(self, heading: str, message: str, hint: str, detail: str, wrong_folder: bool = False) -> None:
        self.problem.set_title(heading)
        self.problem.set_description(GLib.markup_escape_text(message))
        self.problem_text.set_label(hint)
        self.problem_detail.set_label(detail)
        self.problem_detail.set_visible(bool(detail))
        self.choose.set_visible(wrong_folder)
        if self.get_visible_child_name() != "problem":
            self.set_visible_child_name("problem")
            self.window.focus_on(self, self.retry)  # 否則焦點落在可選取的文字上，整段反白

    def show_status(self, status: Status, elsewhere: dict | None) -> None:
        """elsewhere 是正在「更新與備份」顯示的操作；那段期間不能從這裡啟停。"""
        state = status.overall
        if elsewhere:
            running = elsewhere["status"] == "running"
            tone = "tone-busy" if running else "tone-ok" if elsewhere["status"] == "succeeded" else "tone-danger"
            name = {"tone-busy": "emblem-system-symbolic", "tone-ok": "object-select-symbolic"}.get(tone, "dialog-error-symbolic")
            self._show_hero(operation.title(elsewhere), operation.summary(elsewhere), name, tone)
            self.follow.get_child().set_label("查看進度" if running else "查看結果")
        else:
            title, name, tone = OVERALL[state]
            self._show_hero(title, self._explain(status), name, tone)
        waiting = [service for service in status.services if not (service.container and service.container.running)]
        primary = {"running": "console", "starting": "console", "stopped": "start"}.get(state, "start" if waiting else "restart")
        shown = {
            "restart": state != "stopped", "stop": state != "stopped", "start": state == "stopped" or (state == "partial" and waiting),
            "console": state != "stopped",
        }  # fmt: skip
        for key, widget in {**self.buttons, "console": self.console}.items():
            widget.set_visible(bool(shown[key]) and not elsewhere)
            (widget.add_css_class if key == primary else widget.remove_css_class)("suggested-action")
        self.change_model.set_visible(self.console.get_visible())
        self.pair.set_visible(state != "stopped" and not elsewhere)
        self.follow.set_visible(bool(elsewhere))

        rows = [(service.name, service.title, service.summary, *self._row_state(service)) for service in status.services]
        if rows != self.last_rows:  # 沒有變化就不重建，避免打斷螢幕閱讀器
            self.last_rows = rows
            replace_rows(self.services, [self._service_row(*row) for row in rows])
        if state == "stopped":
            self.work.put("—", "服務停止中")
        elif elsewhere and elsewhere["status"] == "running" and elsewhere["operation"] == "upgrade":
            self.work.put("—", "升級期間不查詢")
        self.set_visible_child_name("main")

    def _show_hero(self, title: str, explain: str, icon_name: str, tone: str) -> None:
        self.headline.set_label(title)
        self.explain.set_label(explain)
        self.explain.set_visible(bool(explain))
        while child := self.orb.get_first_child():
            self.orb.remove(child)
        self.orb.append(icon(icon_name, size=26))
        self.orb.set_css_classes(["orb", tone])

    @staticmethod
    def _explain(status: Status) -> str:
        state = status.overall
        if state == "stopped":
            return "Telegram 訊息與排程目前不會處理"
        if state == "starting":
            return "通常一分鐘內會完成，完成前主控台可能打不開"
        if state == "partial":
            broken = [f"{service.title}{service.summary}" for service in status.services if not (service.container and service.container.ready)]
            return f"{'、'.join(broken)}，相關功能可能無法使用"
        since = f"，已持續執行 {age(status.started)}" if status.started else ""
        return f"{len(status.services)} 個服務都正常{since}"

    @staticmethod
    def _row_state(service) -> tuple[str, str]:
        """狀態的顏色，與執行多久。"""
        since = service.container.started if service.container else None
        if service.container and service.container.ready:
            tone = "tone-ok"
        elif service.summary == "啟動中":
            tone = "tone-busy"
        else:
            tone = "tone-off" if service.summary in _STOPPED else "tone-danger"
        return tone, age(since) if since else ""

    @staticmethod
    def _service_row(name: str, title: str, summary: str, tone: str, since: str) -> Gtk.Widget:
        icon_name, note = SERVICES.get(name, ("application-x-executable-symbolic", "自行加入的服務"))
        row = Adw.ActionRow(title=GLib.markup_escape_text(title), subtitle=note)
        row.add_prefix(box(HORIZONTAL, icon(icon_name), css_classes=["chip"], valign=Gtk.Align.CENTER))
        if since:
            row.add_suffix(short_label(since, "muted", "small"))
        row.add_suffix(short_label(summary, "pill-label", tone))
        return row

    def show_work(self, work: Work | None) -> None:
        if not work or not work.known:
            self.work.put(UNKNOWN, "服務沒有回應")
        else:
            self.work.put(str(work.running), f"另有 {work.pending} 個排隊中" if work.pending else "沒有排隊的工作")

    def show_facts(self, model: str | None, problem: tuple | None, backups: list | None) -> None:
        self.model.warn(f"{problem[0]}，{moment(problem[1])} 起" if problem else "")
        if model is None:
            self.model.put(UNKNOWN, "讀不到設定檔")
        elif not model:
            self.model.put("沒有設定")
        else:
            provider, _, name = model.rpartition("/")
            self.model.put(name, provider)
        if backups is None:
            self.backup.put(UNKNOWN, "讀不到備份資料夾")
            return
        latest = next((backup for backup in backups if backup.complete or backup.size is None), None)  # 不完整的不算
        if not latest:
            self.backup.put("還沒有", "升級時會自動建立")
        elif latest.complete:
            self.backup.put(moment(latest.created), "升級前自動建立")
        else:
            self.backup.put(UNKNOWN, "讀不到最新的備份")
