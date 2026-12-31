"""issue 0035 SCN-006～009：升級的順序、備份、失敗處理與紀錄。"""

import json
import os
import shutil
import signal
import subprocess
import tarfile
import time
import unittest
from unittest import mock

from support import NEW, OLD, SERVICES, TOKEN, DesktopCase, compose_text
from telenexus_desktop import deployment, progress, shell, upgrade, worker
from telenexus_desktop.shell import OperationError


class UpgradeCase(DesktopCase):
    def upgrade(self, interrupt=False) -> dict:
        ok = worker.execute(self.path, "upgrade", NEW, interrupt)
        data = progress.read_progress(self.path)
        self.assertEqual(data["status"], "succeeded" if ok else "failed")
        return data

    def backups(self):
        return sorted((self.path / "backups").glob("*")) if (self.path / "backups").exists() else []

    def assert_untouched(self, data):
        """沒有升級，而且原本在執行的服務都還在執行。"""
        self.assertEqual(data["status"], "failed")
        self.assertIn(f":{OLD}", (self.path / "docker-compose.yml").read_text())
        self.assertEqual(self.running(), sorted(SERVICES))
        self.assertNotIn("up", self.actions())
        self.assertFalse(data.get("restore"))


class SuccessTest(UpgradeCase):
    def test_backs_up_after_stop_and_before_installing(self):
        old = self.path / "backups" / "既有備份.tgz"
        old.parent.mkdir()
        old.write_text("keep")

        data = self.upgrade()

        self.assertEqual(self.actions(), ["pull", "stop", "backup", "up"])
        self.assertEqual([step["state"] for step in data["steps"]], ["done"] * len(upgrade.STEPS))
        self.assertIn(NEW, data["message"])
        self.assertEqual({box["image"].rpartition(":")[2] for box in self.state["boxes"].values()}, {NEW})
        self.assertEqual(old.read_text(), "keep")

        backup = next(path for path in self.backups() if path.is_dir())
        self.assertEqual(backup.stat().st_mode & 0o777, 0o700)
        names = {path.name for path in backup.iterdir()}
        self.assertEqual(
            names,
            {"files.tar.gz", "memoria_data.tar.gz", "opencode_auth.tar.gz", "opencode_config.tar.gz",
             "manifest.json", "restore.sh", "upgrade.log"},
        )  # fmt: skip
        for path in backup.iterdir():
            self.assertEqual(path.stat().st_mode & 0o777, 0o600, path.name)
        with tarfile.open(backup / "files.tar.gz") as tar:
            self.assertEqual(tar.extractfile("data/moltbot.db").read(), b"history")
            self.assertIn(TOKEN, tar.extractfile(".env").read().decode())
            self.assertIn(f":{OLD}", tar.extractfile("docker-compose.yml").read().decode())
        for key in ("memoria_data", "opencode_auth", "opencode_config"):
            with tarfile.open(backup / f"{key}.tar.gz") as tar:
                self.assertEqual(tar.extractfile("./content").read(), key.encode())
        self.assertEqual(json.loads((backup / "manifest.json").read_text())["from"], OLD)

    def test_log_and_progress_have_no_secrets(self):
        self.upgrade()
        backup = self.backups()[0]
        log = (backup / "upgrade.log").read_text()
        self.assertIn("部署完成 TELEGRAM_TOKEN=***", log)
        for text in (log, (backup / "manifest.json").read_text(), (backup / "restore.sh").read_text()):
            self.assertNotIn(TOKEN, text)
        self.assertNotIn(TOKEN, (progress.state_dir(self.path) / "progress.json").read_text())

    def test_service_added_by_the_user_keeps_its_own_version(self):
        self.set_state(custom_service=True)
        self.set_box("redis", image="redis:7")
        self.assertEqual(self.upgrade()["status"], "succeeded")

    def test_failing_to_update_the_app_is_still_a_success(self):
        self.patch(mock.patch.object(worker, "_refresh_app", side_effect=TimeoutError("slow")))
        self.assertEqual(self.upgrade()["status"], "succeeded")

    def test_service_dropped_by_the_new_version_stays_stopped(self):
        self.set_state(removed={NEW: ["tunnel-manager"]})
        self.assertEqual(self.upgrade()["status"], "succeeded")
        self.assertEqual(self.running(), sorted(set(SERVICES) - {"tunnel-manager"}), "舊版容器不能和新版一起執行")

    def test_optional_service_moves_to_the_new_version_too(self):
        self.set_box("memoria-ui")
        self.upgrade()
        self.assertTrue(self.state["boxes"]["memoria-ui"]["image"].endswith(NEW))
        self.assertIn("memoria-ui", self.running())


class FailureBeforeInstallTest(UpgradeCase):
    def test_download_failure_never_stops_services(self):
        self.set_state(fail={"pull": "no space left on device"})
        data = self.upgrade()
        self.assert_untouched(data)
        self.assertNotIn("stop", self.actions())
        self.assertIn("no space left", data["detail"])
        self.assertEqual(self.backups(), [])

    def test_not_enough_space_never_stops_services(self):
        self.set_state(size=10**16)
        data = self.upgrade()
        self.assert_untouched(data)
        self.assertEqual(self.actions(), [])
        self.assertIn("磁碟空間不足", data["message"])

    def test_backup_failure_resumes_only_what_was_running(self):
        self.set_box("tunnel-manager", state="exited")
        self.set_state(fail={"tar": "read error"})
        data = self.upgrade()
        self.assertEqual(self.actions(), ["pull", "stop", "backup", "start"])
        self.assertEqual(self.running(), ["agent-runner", "memoria", "telenexus"])
        self.assertIn(f":{OLD}", (self.path / "docker-compose.yml").read_text())
        self.assertIn("已恢復成升級前的狀態", data["message"])

    def test_unreadable_backup_is_not_trusted(self):
        self.set_state(truncate_tar=True)
        data = self.upgrade()
        self.assert_untouched(data)
        self.assertIn("無法讀取", data["message"])

    def test_readable_but_incomplete_backup_is_not_trusted(self):
        self.set_state(partial_tar=True)
        data = self.upgrade()
        self.assert_untouched(data)
        self.assertIn("備份 files.tar.gz 失敗", data["message"])

    def test_backup_without_data_is_not_trusted(self):
        with mock.patch.object(upgrade, "REQUIRED_FILES", (*upgrade.REQUIRED_FILES, "data2")):
            self.patch(mock.patch.object(upgrade.Upgrade, "_check_files"))
            self.assert_untouched(self.upgrade())

    def test_stop_failure_resumes_services(self):
        self.set_state(fail={"stop": "timeout"})
        self.assert_untouched(self.upgrade())

    def test_installer_failing_before_any_change_resumes_services(self):
        self.installer = "echo 無法下載 bundle; exit 1\n"
        data = self.upgrade()
        self.assert_untouched(data)
        self.assertIn("無法下載", data["detail"])

    def test_symlinked_data_is_refused(self):
        (self.path / "data").rename(self.root / "elsewhere")
        (self.path / "data").symlink_to(self.root / "elsewhere")
        data = self.upgrade()
        self.assert_untouched(data)
        self.assertEqual(self.actions(), [])

    def test_volume_other_than_the_mounted_one_is_refused(self):
        self.set_state(mounted_project="other")
        data = self.upgrade()
        self.assert_untouched(data)
        self.assertEqual(self.actions(), [])

    def test_missing_volume_is_refused_instead_of_created(self):
        (self.bin / "volumes" / "tn_memoria_data" / "content").unlink()
        (self.bin / "volumes" / "tn_memoria_data").rmdir()
        data = self.upgrade()
        self.assert_untouched(data)
        self.assertEqual(self.actions(), [])

    def test_same_or_older_version_is_refused(self):
        self.assertFalse(worker.execute(self.path, "upgrade", OLD))
        self.assertEqual(self.actions(), [])

    def test_full_disk_never_leaves_services_stopped(self):
        """備份寫到一半磁碟滿了：連紀錄與進度都寫不進去，服務還是要恢復。"""
        real = progress.write_private

        stopped = []

        def full(path, text):
            if self.running() != sorted(SERVICES):
                stopped.append(True)
            if stopped and path.name == "upgrade.log":  # 恢復之後備份所在的磁碟仍然是滿的
                raise OSError(28, "No space left on device")
            if any(box["state"] != "running" for box in self.state["boxes"].values()):
                raise OSError(28, "No space left on device")
            real(path, text)

        self.set_state(fail={"tar": "No space left on device"})
        with mock.patch.object(upgrade, "write_private", full), mock.patch.object(progress, "write_private", full):
            data = self.upgrade()
        self.assert_untouched(data)
        self.assertIn("服務已恢復成升級前的狀態", data["message"])
        left = [path.name for path in self.backups()[0].iterdir()]
        self.assertEqual([name for name in left if name != "upgrade.log"], [], "不完整的備份不能留著占空間或被誤用")

    def test_container_of_a_removed_service_does_not_block_the_upgrade(self):
        self.set_box("old-service")
        self.set_state(fail={"tar": "read error"})
        self.assertEqual(self.upgrade()["status"], "failed")
        self.assertEqual(self.running(), sorted([*SERVICES, "old-service"]))
        self.set_state(fail={})
        self.assertEqual(self.upgrade()["status"], "succeeded")
        self.assertIn("old-service", self.running())


class UnexpectedErrorTest(UpgradeCase):
    def test_unexpected_error_anywhere_after_stopping_still_resumes(self):
        for step in ("_create_backup", "_archive", "_verify_backup", "_deployment_digest"):
            for error in (RuntimeError("bug"), OSError(28, "No space left on device"), OperationError("終止")):
                with self.subTest(step=step, error=error), mock.patch.object(upgrade.Upgrade, step, side_effect=error):
                    data = self.upgrade()
                    self.assert_untouched(data)
                    self.assertIn("服務已恢復成升級前的狀態", data["message"])


class TerminationTest(UpgradeCase):
    """登出或關機時系統會送 SIGTERM；不論正在做什麼，都要停下來並恢復服務。"""

    def setUp(self) -> None:
        super().setUp()
        self.addCleanup(signal.signal, signal.SIGTERM, signal.signal(signal.SIGTERM, worker._terminated))

    def terminate_during(self, *words):
        """第一次執行含有這些字的命令時收到 SIGTERM。"""
        real = shell.run
        sent = []

        def run(args, **options):
            if not sent and all(any(word in item for item in args) for word in words):
                sent.append(args)
                os.kill(os.getpid(), signal.SIGTERM)
            return real(args, **options)

        self.sent = sent
        for module in (deployment, upgrade):
            self.patch(mock.patch.object(module, "run", run))

    def test_never_mistaken_for_an_ordinary_failure(self):
        for words in (("image", "inspect"), ("volume", "inspect"), ("exec", "telenexus"), ("exec", "agent-runner")):
            with self.subTest(words=words):
                signal.signal(signal.SIGTERM, worker._terminated)
                self.set_state(calls=[])
                self.terminate_during(*words)
                data = self.upgrade()
                self.assertTrue(self.sent)
                self.assert_untouched(data)
                self.assertNotIn("stop", self.actions())
                self.assertIn("系統要求停止", data["message"])

    def test_resumes_when_services_were_already_stopped(self):
        self.terminate_during("stop")
        data = self.upgrade()
        self.assert_untouched(data)
        self.assertIn("系統要求停止", data["message"])
        self.assertIn("服務已恢復成升級前的狀態", data["message"])

    def test_finished_upgrade_stays_a_success(self):
        self.patch(mock.patch.object(worker, "_refresh_app", side_effect=lambda _: os.kill(os.getpid(), signal.SIGTERM) or ""))
        self.assertEqual(self.upgrade()["status"], "succeeded")


class FailureAfterInstallTest(UpgradeCase):
    def assert_not_rolled_back(self, data):
        self.assertEqual(data["status"], "failed")
        self.assertNotIn("start", self.actions())
        backup = self.backups()[0]
        self.assertEqual(data["backup"], str(backup))
        self.assertIn(str(backup / "restore.sh"), data["restore"])
        self.assertIn(OLD, data["message"])
        self.assertIn("沒有自動退回", data["message"])

    def test_unhealthy_service_is_not_success(self):
        self.set_state(health_after_up={"memoria": "unhealthy"})
        data = self.upgrade()
        self.assert_not_rolled_back(data)
        self.assertIn("長期記憶：異常", data["message"])
        self.assertIn("啟動失敗 token=***", data["detail"])
        self.assertNotIn(TOKEN, json.dumps(data))

    def test_service_reporting_another_version_is_not_success(self):
        self.set_state(reported=OLD)
        self.assert_not_rolled_back(self.upgrade())

    def test_installer_failing_after_changing_files(self):
        self.installer = f"sed -i 's/:{OLD}/:{NEW}/' docker-compose.yml; exit 1\n"
        self.assert_not_rolled_back(self.upgrade())


    def test_unexpected_errors_also_show_how_to_go_back(self):
        for step in ("_confirm", "_reported_version"):
            with self.subTest(step=step), mock.patch.object(upgrade.Upgrade, step, side_effect=RuntimeError("bug")):
                (self.path / "docker-compose.yml").write_text(compose_text(OLD))
                shutil.rmtree(self.path / "backups", ignore_errors=True)
                self.assert_not_rolled_back(self.upgrade())

    def test_secret_cut_by_the_length_limit_is_still_masked(self):
        for limit in (2000, 4000):
            self.installer = f"echo '{TOKEN}{'x' * (limit - 20)}'; exit 1\n"
            data = self.upgrade()
            self.assertNotIn("AAAA", data["detail"])
            self.assertNotIn("AAAA", "".join(path.read_text() for path in self.path.glob("backups/*/upgrade.log")))
            shutil.rmtree(self.path / "backups")

    def test_colored_output_is_redacted_on_screen_and_in_the_log(self):
        """issue 0039 AC-8。安裝程式的輸出會寫進 upgrade.log 與詳細輸出，兩處都不能留下夾著顏色碼的密碼。"""
        key = "Ab1_" * 6
        lines = ("\x1b[1m開始\x1b[0m", "a web-\x1b[31msecret\x1b[0m b", f"abc\x1b[32msk-{key} c", f"金鑰Bearer {key} d", f"\\u001b[32msk-{key} e")
        (self.path / "output.txt").write_text("\n".join(lines) + "\n")
        self.installer = "cat output.txt; exit 1\n"
        data = self.upgrade()
        shown = "開始\na *** b\nabc*** c\n金鑰Bearer *** d\n\\u001b[32m*** e"
        self.assertEqual(data["detail"], shown)
        log = (self.backups()[0] / "upgrade.log").read_text()
        self.assertEqual(log.count(shown), 2, "執行時與失敗時各記一次")
        self.assertNotIn("\x1b", log)

    def test_restore_command_is_recorded_before_installing(self):
        """程序在套用途中被強制終止時，畫面仍要有退回命令。"""
        seen = []
        real = upgrade.Upgrade._install

        def install(this, bundle):
            seen.append(progress.read_progress(self.path)["restore"])
            real(this, bundle)

        self.patch(mock.patch.object(upgrade.Upgrade, "_install", install))
        data = self.upgrade()
        self.assertIn("restore.sh", seen[0])
        self.assertEqual(data["restore"], "", "成功之後不再顯示")

    def test_stuck_installer_is_stopped(self):
        self.patch(mock.patch.object(upgrade, "INSTALL_TIMEOUT", 0.5))
        self.installer = f"sed -i 's/:{OLD}/:{NEW}/' docker-compose.yml; sleep 60 & wait\n"
        started = time.monotonic()
        self.assert_not_rolled_back(self.upgrade())
        self.assertLess(time.monotonic() - started, 15)


class RestoreTest(UpgradeCase):
    """真的執行產生的 restore.sh。"""

    def setUp(self) -> None:
        super().setUp()
        self.set_box("memoria-ui")
        self.assertEqual(self.upgrade()["status"], "succeeded")
        self.script = self.backups()[0] / "restore.sh"
        # 升級後資料改變了
        (self.path / "data/moltbot.db").write_text("after")
        (self.path / "bot/NEW.md").write_text("new")
        for key in upgrade.REQUIRED_VOLUMES:
            volume = self.bin / "volumes" / f"tn_{key}"
            (volume / "content").write_text("after")
            (volume / "extra").write_text("after")

    def restore(self, code=0, **env):
        done = subprocess.run(
            ["bash", self.script], capture_output=True, text=True, check=False, cwd="/", env={**os.environ, **env}
        )
        self.assertEqual(done.returncode, code, done.stdout + done.stderr)
        return done.stdout + done.stderr

    def assert_restored(self):
        self.assertIn(f":{OLD}", (self.path / "docker-compose.yml").read_text())
        self.assertEqual((self.path / "data/moltbot.db").read_text(), "history")
        self.assertIn(TOKEN, (self.path / ".env").read_text())
        self.assertFalse((self.path / "bot/NEW.md").exists())
        for key in upgrade.REQUIRED_VOLUMES:
            volume = self.bin / "volumes" / f"tn_{key}"
            self.assertEqual([(p.name, p.read_text()) for p in volume.iterdir()], [("content", key)])
        self.assertEqual({box["image"].rpartition(":")[2] for box in self.state["boxes"].values()}, {OLD})
        self.assertEqual(self.running(), sorted([*SERVICES, "memoria-ui"]))
        self.assertEqual(self.leftovers(), [])

    def leftovers(self):
        return list(self.path.glob(".telenexus-restore.*"))

    def kept(self):
        return [(path / "moltbot.db").read_text() for path in sorted(self.path.glob("data.before-restore-*"))]

    def test_restores_everything_and_keeps_the_newer_data(self):
        self.restore(COMPOSE_PROJECT_NAME="other", COMPOSE_FILE="/nonexistent")
        self.assert_restored()
        self.assertEqual(self.kept(), ["after"])
        self.restore()  # 再執行一次也安全
        self.assert_restored()
        self.assertEqual(sorted(self.kept()), ["after", "history"])

    def test_works_when_the_new_files_are_broken_or_missing(self):
        """新版部署檔只解壓到一半時，restore.sh 是唯一的退路。"""
        for broken in ("", None):
            with self.subTest(broken=broken):
                compose = self.path / "docker-compose.yml"
                compose.unlink() if broken is None else compose.write_text(broken)
                shutil.rmtree(self.path / "skills")
                if broken is None:
                    shutil.rmtree(self.path / "data")  # 上次剛好在搬走之後中斷
                self.restore()
                self.assert_restored()

    def test_cleans_up_after_an_interrupted_run(self):
        """強制終止時留下的暫存裡有 .env 與整份 data/。"""
        left = self.path / ".telenexus-restore.aB3xYz"
        left.mkdir()
        (left / ".env").write_text(TOKEN)
        self.restore()
        self.assert_restored()

    def test_files_that_cannot_be_deleted_do_not_block_it(self):
        locked = self.path / "skills/root-owned"
        locked.mkdir()
        (locked / "file").write_text("x")
        locked.chmod(0o555)
        self.addCleanup(lambda: [p.chmod(0o755) for p in self.path.rglob("root-owned")])
        self.assertIn("刪不掉", self.restore())
        self.assertFalse((self.path / "skills/root-owned").exists())
        for left in self.leftovers():
            for path in left.rglob("root-owned"):
                path.chmod(0o755)
        self.restore()
        self.assert_restored()

    def test_open_window_does_not_block_it(self):
        with self.polled_by_window():
            self.restore()
        self.assert_restored()

    def test_damaged_backup_changes_nothing(self):
        (self.script.parent / "opencode_auth.tar.gz").write_bytes(b"broken")
        self.set_state(calls=[])
        self.restore(code=1)
        self.assertEqual((self.path / "data/moltbot.db").read_text(), "after")
        self.assertEqual(self.actions(), [])

    def test_refuses_while_another_operation_runs(self):
        with progress.operation_lock(self.path):
            self.assertIn("另一個操作", self.restore(code=1))
        self.assertEqual((self.path / "data/moltbot.db").read_text(), "after")

    def test_never_rewrites_a_volume_still_in_use(self):
        self.set_state(ignore_stop=True)
        self.restore(code=1)
        self.assertEqual((self.path / "data/moltbot.db").read_text(), "after")
        self.assertEqual((self.bin / "volumes/tn_memoria_data/content").read_text(), "after")


class WorkTest(UpgradeCase):
    def test_waits_for_work_started_during_download(self):
        self.set_state(work={"telenexus": [[1, 2], [1, 0], [0, 0]], "agent-runner": [[0, 0]]})
        self.upgrade()
        calls = self.state["calls"]
        stop = next(i for i, call in enumerate(calls) if call[0] == "stop")
        self.assertEqual(sum("exec" in call and "telenexus" in call for call in calls[:stop]), 3)

    def test_busy_or_unknown_never_stops_services(self):
        self.patch(mock.patch.object(upgrade, "IDLE_TIMEOUT", 0.05))
        for work in ([1, 0], None):
            self.set_state(work={"telenexus": [work], "agent-runner": [[0, 0]]}, calls=[])
            data = self.upgrade()
            self.assert_untouched(data)
            self.assertNotIn("stop", self.actions())

    def test_continues_when_user_agreed_to_interrupt(self):
        self.set_state(work={"telenexus": [[1, 0]], "agent-runner": [None]})
        self.assertEqual(self.upgrade(interrupt=True)["status"], "succeeded")


if __name__ == "__main__":
    unittest.main()
