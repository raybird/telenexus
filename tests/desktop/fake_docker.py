#!/usr/bin/python3 -IS
"""測試用的 docker：狀態放在同目錄的 state.json，記錄每個命令，可以指定哪一步失敗。

compose 設定由部署目錄裡真正的 docker-compose.yml 推得，所以換版本要真的改到檔案才算數。
"""

import fcntl
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
STATE = HERE / "state.json"
MAIN = "ghcr.io/raybird/telenexus"
VOLUMES = ("memoria_data", "opencode_auth", "opencode_config", "tunnel_key")
SERVICES = {
    "telenexus": {"/home/node/.local/share/opencode": "opencode_auth", "/home/node/.config/opencode": "opencode_config"},
    "agent-runner": {"/home/node/.local/share/opencode": "opencode_auth"},
    "memoria": {"/data": "memoria_data"},
    "tunnel-manager": {"/run/telenexus-tunnel": "tunnel_key"},
    "memoria-ui": {"/data": "memoria_data"},
}

lock = (HERE / "state.lock").open("a")
fcntl.flock(lock, fcntl.LOCK_EX)  # 視窗與操作會同時執行 docker；到程序結束才放開
state = json.loads(STATE.read_text())
args = sys.argv[1:]
state["calls"].append(args)


def done(output="", code=0, error=""):
    STATE.write_text(json.dumps(state))
    sys.stdout.write(output)
    sys.stderr.write(error)
    sys.exit(code)


def fail_if(name, error="模擬失敗"):
    if name in state["fail"]:
        done(code=1, error=state["fail"][name] or error)


def config(directory, files):
    source = Path(files[0] if files else Path(directory) / "docker-compose.yml")
    text = source.read_text() if source.exists() else ""
    if "image:" not in text:
        done(code=1, error="empty compose file")
    tag = re.search(rf"image: {MAIN}:(\S+)", text)[1]
    volume = lambda key: f"{state['project']}_{key}"
    services = {}
    for name in SERVICES:
        repo = f"{MAIN}-memoria" if name.startswith("memoria") else MAIN
        services[name] = {"image": f"{repo}:{tag}"}
    if state.get("custom_service"):  # 使用者在 override 加的服務，版本和 TeleNexus 無關
        services["redis"] = {"image": "redis:7"}
    for name in state.get("removed", {}).get(tag, []):  # 這個版本的部署檔已經沒有的服務
        del services[name]
    services["memoria-ui"]["profiles"] = ["memory-ui"]
    services["telenexus"].update(
        environment={"TELEGRAM_TOKEN": "123456789:" + "A" * 35, "WEB_ENABLED": state.get("web_enabled", "true"), **state.get("environment", {})},
        ports=[{"host_ip": state.get("host_ip", "127.0.0.1"), "target": 3030, "published": "3030"}],
        volumes=[{"type": "bind", "target": "/app/data", "source": str(Path(directory) / "data")}],
    )
    return {"name": state["project"], "services": services, "volumes": {k: {"name": volume(k)} for k in VOLUMES}}


def up(names, directory, files, recreate=True):
    images = config(directory, files)["services"]
    for name in names or [n for n in images if n != "memoria-ui"]:
        if name not in images:
            done(code=1, error=f"no such service: {name}")
        if name in state["boxes"] and not recreate:
            state["boxes"][name].update(state="running", health="healthy")
            continue
        state["boxes"][name] = {
            "state": "running",
            "health": state["health_after_up"].get(name, "healthy"),
            "image": images[name]["image"],
        }


def compose():
    leaked = [key for key in os.environ if key.startswith("COMPOSE_")]
    if leaked:
        done(code=1, error=f"{leaked} 會讓 Compose 操作到別的專案")
    rest, files, directory = args[1:], [], None
    while rest and rest[0].startswith("-"):
        if rest[0] == "-f":
            files.append(rest[1])
        elif rest[0] == "--project-directory":
            directory = rest[1]
        rest = rest[2:]
    directory = directory or str(Path.cwd())
    command, rest = rest[0], rest[1:]
    if command == "version":
        fail_if("compose version")
        done("Docker Compose version v2\n")
    fail_if(command)
    if command == "config":
        done(json.dumps(config(directory, files)))
    if command == "up":
        up([item for item in rest if not item.startswith("-")], directory, files, "--no-recreate" not in rest)
        done()
    if command == "ps":
        done()
    if command == "exec":
        service, script = rest[1], rest[-1]
        if "package.json" in script:
            done((state.get("reported") or state["boxes"][service]["image"].rpartition(":")[2]) + "\n")
        answers = state["work"][service]
        answer = answers.pop(0) if len(answers) > 1 else answers[0]
        done(code=1) if answer is None else done(json.dumps(answer) + "\n")
    if command == "logs":
        done("telenexus-1 | 啟動失敗 token=" + "123456789:" + "A" * 35 + "\n")
    done(code=64, error=f"fake docker: compose {command}?")


def run_tool():
    mounts, rest = {}, args[1:]
    tool = rest[rest.index("--entrypoint") + 1]
    fail_if(tool)
    for index, item in enumerate(rest):
        if item == "-v":
            source, target, *mode = rest[index + 1].split(":")
            assert mode == ["ro"] or tool == "sh", "備份只能讀取來源"
            mounts[target] = source if source.startswith("/") else str(HERE / "volumes" / source)
    inner = rest[rest.index("--entrypoint") + 3 :]
    if tool == "du":
        done(f"{state.get('size', 1000)}\t/from\n")
    if tool == "tar" and state.get("truncate_tar"):
        STATE.write_text(json.dumps(state))
        sys.stdout.buffer.write(b"\x1f\x8b\x08\x00broken")
        sys.exit(0)
    with tempfile.TemporaryDirectory() as stage:
        root = mounts.get("/from", stage)
        for target, source in mounts.items():
            if target != "/from":
                (Path(stage) / Path(target).name).symlink_to(source)
        STATE.write_text(json.dumps(state))
        if tool == "sh":  # restore.sh 寫回 volume
            assert all(box["state"] != "running" for box in state["boxes"].values()), "服務還在執行就改寫 volume"
            sys.exit(subprocess.run(["sh", "-c", inner[-1].replace("/to", f"'{mounts['/to']}'")]).returncode)
        follow = [] if "/from" in mounts else ["-h"]
        made = subprocess.run(["tar", *follow, *[root if item == "/from" else item for item in inner]]).returncode
        # 真的 tar 讀不到某個檔案時會略過它、繼續打包，最後以結束碼 2 結束：檔案讀得出來，但少了內容
        sys.exit(2 if state.get("partial_tar") else made)


command = args[0]
if command == "compose":
    compose()
if command == "run":
    run_tool()
fail_if(command)
if command == "version":
    done("28\n")
if command == "info":
    done(str(HERE) + "\n")
if command in ("stop", "start"):
    for name in args[1:]:
        if name.startswith("-") or (command == "stop" and state.get("ignore_stop")):
            continue
        state["boxes"][name]["state"] = "exited" if command == "stop" else "running"
        if command == "start":
            state["boxes"][name]["health"] = "healthy"
    done()
if command == "ps":
    all_boxes = any(item.startswith("-") and "a" in item for item in args[1:2])
    done("".join(f"{name}\n" for name, box in state["boxes"].items() if all_boxes or box["state"] == "running"))
if command == "inspect":
    done(json.dumps([
        {
            "Id": name,
            "State": {"Status": box["state"], "Health": {"Status": box["health"]},
                      "StartedAt": box.get("started", "2026-01-01T00:00:00.123456789Z")},
            "Config": {"Image": box["image"], "Env": ["TELEGRAM_TOKEN=secret"], "Labels": {
                "com.docker.compose.service": name,
                "com.docker.compose.project.working_dir": state["working_dir"]}},
            "Mounts": [{"Type": "volume", "Destination": target, "Name": f"{state.get('mounted_project', state['project'])}_{key}"}
                       for target, key in SERVICES.get(name, {}).items()],
        }
        for name, box in state["boxes"].items() if name in args[1:]
    ]))
if command == "logs":  # logs --timestamps --tail N 容器；每筆是 [輸出, 內容]
    name = args[-1]
    fail_if(f"logs {name}")
    lines = state.get("logs", {}).get(name, [["stdout", f"2026-01-01T00:00:00.000000000Z {name} started"]])
    for stream, line in lines[-int(args[args.index("--tail") + 1]):]:
        print(line, file=getattr(sys, stream), flush=True)
    if name in state.get("logs_break", []):  # 讀到一半才失敗
        done(code=1, error="Error grabbing logs: invalid character")
    done()
if command == "volume":
    done("[]") if (HERE / "volumes" / args[-1]).is_dir() else done(code=1, error="no such volume")
if command == "image":
    image = args[-1]
    done("1000\n") if image in state["images"] else done(code=1, error="No such image")
if command == "pull":
    state["images"].append(args[-1])
    done()
done(code=64, error=f"fake docker: {args}?")
