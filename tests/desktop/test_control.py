"""issue 0035 SCN-002～006、009：狀態、啟停、工作判斷、更新查詢與操作鎖。"""

import json
import os
import subprocess
import sys
import time
import unittest
from unittest import mock

from support import NEW, OLD, ROOT, SERVICES, TOKEN, DesktopCase, compose_text
from telenexus_desktop import progress, releases, worker
from telenexus_desktop.deployment import Deployment, Problem
from telenexus_desktop.shell import OperationError, Redactor

CHANGELOG = """# 更新紀錄

## 2.46.0 — 2027-01-02

新的

## 2.45.1 — 2026-12-30

中間

## 2.45.0 — 2026-12-30

目前的
"""


class StatusTest(DesktopCase):
    def overall(self):
        return self.deployment.status().overall

    def test_status_follows_the_containers(self):
        status = self.deployment.status()
        self.assertEqual(status.version, OLD)
        self.assertEqual([service.name for service in status.services], list(SERVICES[:3]) + ["tunnel-manager"])
        self.assertEqual({service.summary for service in status.services}, {"正常"})
        self.assertEqual(self.overall(), "running")

        self.set_box("memoria", health="starting")
        self.assertEqual(self.overall(), "starting")
        self.set_box("memoria", health="unhealthy")
        self.assertEqual(self.overall(), "partial")
        for name in SERVICES:
            self.set_box(name, state="exited")
        self.assertEqual(self.overall(), "stopped")
        self.set_state(boxes={})
        self.assertEqual(self.overall(), "stopped")
        self.assertEqual({service.summary for service in self.deployment.status().services}, {"尚未建立"})

    def assert_problem(self, kind):
        with self.assertRaises(Problem) as caught:
            Deployment(self.path).check()
        self.assertEqual(caught.exception.kind, kind)
        self.assertTrue(caught.exception.hint)

    def test_each_problem_has_its_own_explanation(self):
        self.deployment.check()
        for error, kind in {
            "permission denied while trying to connect to the docker API": "permission",
            "Cannot connect to the Docker daemon": "not-running",
        }.items():
            self.set_state(fail={"version": error})
            self.assert_problem(kind)
        self.set_state(fail={"compose version": "docker: 'compose' is not a docker command"})
        self.assert_problem("no-compose")
        self.set_state(fail={})

        with mock.patch.dict(os.environ, {"PATH": "/nonexistent"}):
            self.assert_problem("no-docker")
        (self.path / "docker-compose.yml").write_text("services:\n  web:\n    image: nginx\n")
        self.assert_problem("not-telenexus")
        (self.path / "docker-compose.yml").unlink()
        self.assert_problem("missing")

    def test_other_directory_with_the_same_project_name_is_never_touched(self):
        self.set_state(working_dir="/somewhere/else")
        for operation in ("start", "stop", "restart", "upgrade"):
            self.assertFalse(worker.execute(self.path, operation, NEW))
        self.assertEqual(self.actions(), [])
        self.assertEqual(self.running(), sorted(SERVICES))

    def test_desktop_environment_does_not_leak_into_compose(self):
        with mock.patch.dict(os.environ, {"COMPOSE_PROJECT_NAME": "other", "WEB_PORT": "1"}):
            from telenexus_desktop.shell import clean_env

            self.assertNotIn("COMPOSE_PROJECT_NAME", clean_env())
            self.assertNotIn("WEB_PORT", clean_env())

    def test_console_url(self):
        self.assertEqual(self.deployment.console_url(), "http://localhost:3030/")
        self.set_state(host_ip="0.0.0.0")
        self.assertEqual(self.deployment.console_url(), "http://localhost:3030/")
        self.set_state(host_ip="192.168.1.5")
        self.assertEqual(self.deployment.console_url(), "http://192.168.1.5:3030/")
        self.set_state(web_enabled="false")
        with self.assertRaises(OperationError):
            self.deployment.console_url()


class WorkTest(DesktopCase):
    def work(self, queue, runner):
        self.set_state(work={"telenexus": [queue], "agent-runner": [runner]})
        return self.deployment.work()

    def test_work_is_counted_once_and_unknown_is_not_idle(self):
        idle = self.work([0, 0], [0, 0])
        self.assertTrue(idle.known and not idle.busy)
        same = self.work([1, 2], [1, 0])
        self.assertEqual((same.running, same.pending), (1, 2))
        self.assertTrue(self.work([0, 0], [1, 0]).busy)
        self.assertFalse(self.work(None, [0, 0]).known)
        self.assertFalse(self.work([0, 0], [None, 0]).known)  # 舊版 runner 沒有這個數字
        self.assertTrue(self.work(None, [1, 0]).busy)

    def test_stopped_services_have_no_work(self):
        for name in SERVICES:
            self.set_box(name, state="exited")
        work = self.work(None, None)
        self.assertTrue(work.known and not work.busy)


class OperationTest(DesktopCase):
    def test_start_stop_restart(self):
        self.assertTrue(worker.execute(self.path, "stop"))
        self.assertEqual(self.running(), [])
        self.assertTrue(worker.execute(self.path, "start"))
        self.assertEqual(self.running(), sorted(SERVICES))
        self.assertTrue(worker.execute(self.path, "restart"))
        self.assertEqual(self.actions(), ["stop", "up", "stop", "up"])
        for call in self.state["calls"]:
            self.assertFalse({"down", "rm", "prune", "--volumes"} & set(call), call)

    def test_optional_service_comes_back_after_restart(self):
        self.set_box("memoria-ui")
        for operations in (["restart"], ["stop", "start"]):
            for operation in operations:
                self.assertTrue(worker.execute(self.path, operation))
            self.assertIn("memoria-ui", self.running())
            self.assertEqual(self.deployment.status().overall, "running")

    def test_success_always_matches_the_status_page(self):
        self.set_box("memoria-ui")
        self.patch(mock.patch.object(worker, "READY_TIMEOUT", 0.05))
        self.set_state(health_after_up={"memoria-ui": "unhealthy"})
        self.assertFalse(worker.execute(self.path, "restart"))
        self.assertEqual(self.deployment.status().overall, "partial")

    def test_start_never_replaces_a_running_service(self):
        """部分服務停止時按啟動，不能重建還在執行的容器而中斷工作。"""
        self.set_box("memoria", state="exited")
        self.set_box("telenexus", image="ghcr.io/raybird/telenexus:v2.44.0")  # 設定改過，compose 會想重建
        self.assertTrue(worker.execute(self.path, "start"))
        self.assertEqual(self.running(), sorted(SERVICES))
        self.assertTrue(self.state["boxes"]["telenexus"]["image"].endswith("v2.44.0"))

    def test_container_of_a_removed_service_is_left_alone(self):
        self.set_box("old-service")
        self.assertTrue(worker.execute(self.path, "stop"))
        self.assertEqual(self.running(), ["old-service"])

    def test_failure_shows_reason_and_redacted_output(self):
        self.set_state(fail={"up": f"port is already allocated {TOKEN}"})
        self.assertFalse(worker.execute(self.path, "start"))
        data = progress.read_progress(self.path)
        self.assertEqual(data["detail"], "port is already allocated ***")

    def test_secret_cut_by_the_length_limit_is_still_masked(self):
        """很長的輸出只留最後一段；密碼剛好在切開的位置時，也不能留下後半截。"""
        for shown in range(1, 40, 6):
            for limit in (2000, 4000):
                self.set_state(fail={"up": TOKEN + "x" * (limit - shown)})
                self.assertFalse(worker.execute(self.path, "start"))
                detail = progress.read_progress(self.path)["detail"]
                self.assertNotIn("A", detail, (shown, limit))
                self.assertLessEqual(len(detail), 4000)

    def test_success_needs_every_service_ready(self):
        self.patch(mock.patch.object(worker, "READY_TIMEOUT", 0.05))
        self.set_state(health_after_up={"agent-runner": "unhealthy"})
        self.assertFalse(worker.execute(self.path, "restart"))
        self.assertIn("AI 執行：異常", progress.read_progress(self.path)["message"])


class LockTest(DesktopCase):
    def test_second_operation_is_refused_and_leaves_progress_alone(self):
        with progress.operation_lock(self.path):
            progress.Progress(self.path, "upgrade", [("check", "檢查")])
            before = progress.read_progress(self.path)
            self.assertEqual(before["status"], "running")
            # 從符號連結進來也是同一個部署
            (self.root / "link").symlink_to(self.path)
            for path in (self.path, self.root / "link"):
                with self.assertRaises(OperationError):
                    worker.execute(path, "stop")
            self.assertEqual(progress.read_progress(self.path), before)
        self.assertEqual(self.actions(), [])
        self.assertEqual(progress.read_progress(self.path)["status"], "interrupted")

    def test_progress_polling_never_blocks_an_operation(self):
        """視窗查詢進度時會短暫占用鎖，不能讓操作誤以為有另一個操作。"""
        with self.polled_by_window(), progress.operation_lock(self.path):
            pass

    def test_worker_survives_its_parent(self):
        """視窗開啟操作後就結束，操作照樣做完。"""
        env = {**os.environ, "PYTHONPATH": str(ROOT / "desktop")}
        code = (
            "from pathlib import Path; from telenexus_desktop.launch import start_worker; import sys;"
            "start_worker(Path(sys.argv[1]), 'stop')"
        )
        subprocess.run([sys.executable, "-c", code, str(self.path)], env=env, check=True, timeout=20)
        for _ in range(200):
            data = progress.read_progress(self.path)
            if data and data["status"] not in ("running", "interrupted"):
                break
            time.sleep(0.05)
        self.assertEqual(data["status"], "succeeded")
        self.assertEqual(self.running(), [])


class ReleaseTest(unittest.TestCase):
    def check(self, current, tag="v2.46.0", changelog=CHANGELOG, body=None):
        def read(url):
            if url == releases.LATEST_URL:
                return json.dumps({"tag_name": tag, "body": body})
            if changelog is None:
                raise OperationError("讀不到")
            return changelog

        with mock.patch.object(releases, "_read", read):
            return releases.check_update(current)

    def test_notes_cover_every_version_in_between(self):
        update = self.check("v2.45.0")
        self.assertTrue(update.available)
        self.assertIn("新的", update.notes)
        self.assertIn("中間", update.notes)
        self.assertNotIn("目前的", update.notes)

    def test_latest_or_newer_has_no_update(self):
        self.assertFalse(self.check("v2.46.0").available)
        self.assertFalse(self.check("v2.100.0").available)

    def test_notes_fall_back(self):
        self.assertEqual(self.check("v2.45.0", changelog=None, body="發布說明").notes, "發布說明")
        self.assertIn("沒有提供", self.check("v2.45.0", changelog=None).notes)

    def test_unusable_answers_are_errors(self):
        for tag in ("v2.46.0-rc.1", "v1; rm -rf /", None):
            with self.assertRaises(OperationError):
                self.check("v2.45.0", tag=tag)
        with mock.patch("urllib.request.urlopen", side_effect=OSError("offline")):
            with self.assertRaisesRegex(OperationError, "連不到 GitHub"):
                releases.check_update("v2.45.0")


class RedactorTest(DesktopCase):
    def test_masks_env_secrets_and_telegram_tokens(self):
        redact = Redactor(self.path / ".env")
        self.assertEqual(redact("a web-secret b 3030"), "a *** b 3030")
        (self.path / ".env").write_text("A_TOKEN=plain-secret # 註解\nB_KEY='quo ted' # 註解\nC_PASS=has#hash\n")
        redact = Redactor(self.path / ".env")
        self.assertEqual(redact("plain-secret, quo ted, has#hash"), "***, ***, ***")
        self.assertEqual(redact("987654321:" + "b" * 35), "***")

    def test_compose_text_fixture_matches_real_template(self):
        self.assertIn("image: ghcr.io/raybird/telenexus:latest", (ROOT / "docker-compose.release.yml").read_text())
        self.assertIn("image: ghcr.io/raybird/telenexus:v1", compose_text("v1"))


if __name__ == "__main__":
    unittest.main()
