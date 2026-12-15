"""서비스를 계속 점검하고, 원인에 맞는 방법으로 자동 복구한다. (EC2 서버에서 systemd로 실행)

점검 결과
- ok       정상 응답
- external API는 응답하지만 DB 준비가 안 됨. 재시작으로 고칠 수 없어 기록만 하고 회복을 기다린다.
- down     응답 없음. 연속 FAIL_LIMIT번이면 아래 순서로 복구한다.

복구 순서: 재시작 → 컨테이너 새로 만들기 → 이전 정상 버전으로 되돌리기 → 사람에게 넘기기
최근 WINDOW초 안의 시도만 세며, 사람에게 넘긴 뒤에는 COOLDOWN초 동안 자동 조치를 멈춘다.
"""

import fcntl
import http.client
import json
import os
import ssl
import subprocess
import time
import urllib.request
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

INTERVAL = 15
FAIL_LIMIT = 3
PROBE_TIMEOUT = 10
RECOVERY_WAIT = 90
WINDOW = 900
COOLDOWN = 1800
MAX_LOG_BYTES = 5_000_000
KST = timezone(timedelta(hours=9))
# 뒤의 서비스는 앞의 서비스를 거치므로, 앞에서부터 고친다.
SERVICES = ("api", "web", "caddy")


class Server:
    """Docker와 파일을 실제로 다루는 부분. 시험에서는 가짜로 바꾼다."""

    def __init__(self, home: Path):
        self.home = home
        self.state = home / "state"
        self.state.mkdir(mode=0o700, exist_ok=True)

    def settings(self) -> dict[str, str]:
        lines = (self.home / ".env.deploy").read_text().splitlines()
        return dict(line.split("=", 1) for line in lines if "=" in line)

    def probe(self, service: str) -> str:
        settings = self.settings()
        if service == "api":
            address, path = settings.get("API_BIND", "127.0.0.1:18000"), "/health/ready"
        else:
            address, path = settings.get("WEB_BIND", "127.0.0.1:18080"), "/"
        if service == "caddy":
            address = settings.get("HTTPS_BIND", "127.0.0.1:443").replace("0.0.0.0", "127.0.0.1")
            return self._probe_https(address, settings["SITE_DOMAIN"])
        status = self._http_status(http.client.HTTPConnection(address, timeout=PROBE_TIMEOUT), path)
        if status == 200:
            return "ok"
        return "external" if service == "api" and status == 503 else "down"

    def _probe_https(self, address: str, domain: str) -> str:
        # 서버 안에서 살아 있는지만 본다. 인증서 문제는 재시작으로 고칠 수 없어 검사하지 않는다.
        context = ssl._create_unverified_context()
        host, port = address.split(":")
        connection = http.client.HTTPSConnection(host, int(port), timeout=PROBE_TIMEOUT, context=context)
        plain_wrap = context.wrap_socket
        context.wrap_socket = lambda sock, server_hostname=None: plain_wrap(sock, server_hostname=domain)
        return "ok" if self._http_status(connection, "/", {"Host": domain}) == 200 else "down"

    @staticmethod
    def _http_status(connection, path: str, headers: dict | None = None) -> int | None:
        try:
            connection.request("GET", path, headers=headers or {})
            response = connection.getresponse()
            response.read()
            return response.status
        except (OSError, http.client.HTTPException):
            return None
        finally:
            connection.close()

    def _docker(self, *args: str, timeout: int = 240) -> bool:
        try:
            result = subprocess.run(["docker", *args], cwd=self.home, capture_output=True, text=True, timeout=timeout)
        except (subprocess.TimeoutExpired, OSError) as error:
            print(f"docker {args[0]} 실패: {type(error).__name__}", flush=True)
            return False
        if result.returncode:
            print(result.stderr[-500:], flush=True)
        return result.returncode == 0

    def _compose(self, *args: str) -> bool:
        return self._docker("compose", "--env-file", ".env.deploy", "-f", "compose.yaml", *args)

    def restart(self, service: str) -> None:
        self._compose("restart", "--timeout", "10", service)

    def recreate(self, service: str) -> None:
        self._compose("rm", "--stop", "--force", service)
        self._compose("up", "-d", "--no-deps", service)

    def previous_tag(self) -> str | None:
        path = self.state / "previous-good"
        tag = path.read_text().strip() if path.exists() else ""
        return tag if tag and tag != self.settings()["IMAGE_TAG"] else None

    def rollback(self) -> None:
        """이미 서버에 있는 이전 이미지로 되돌린다. AWS에 접속하지 않아도 된다."""
        tag = self.previous_tag()
        path = self.home / ".env.deploy"
        lines = [f"IMAGE_TAG={tag}" if line.startswith("IMAGE_TAG=") else line for line in path.read_text().splitlines()]
        temporary = self.home / ".env.deploy.new"
        temporary.write_text("\n".join(lines) + "\n")
        temporary.chmod(0o600)
        temporary.replace(path)
        previous_env = self.home / ".env.prev"
        if previous_env.exists():
            previous_env.replace(self.home / ".env")
        self._compose("up", "-d", "--force-recreate", "--no-deps", "api", "web")
        (self.state / "current-good").write_text(tag + "\n")
        (self.state / "previous-good").unlink(missing_ok=True)

    @contextmanager
    def lock(self):
        """배포 중에는 끼어들지 않는다. 얻지 못하면 False."""
        with open(self.home / ".lock", "w") as handle:
            try:
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                yield False
                return
            yield True

    def record(self, event: dict) -> None:
        line = json.dumps(event, ensure_ascii=False)
        print(line, flush=True)
        path = self.state / "events.jsonl"
        if path.exists() and path.stat().st_size > MAX_LOG_BYTES:
            path.replace(self.state / "events.1.jsonl")
        with path.open("a", encoding="utf-8") as handle:
            handle.write(line + "\n")
        self._notify(event)

    def _notify(self, event: dict) -> None:
        """alert-webhook 파일에 Discord 웹훅 주소가 있으면 알린다. 실패해도 복구는 계속한다."""
        path = self.home / "alert-webhook"
        if not path.exists():
            return
        body = json.dumps({"content": f"[줍줍] {event['message']} ({event['time']})", "allowed_mentions": {"parse": []}})
        request = urllib.request.Request(
            path.read_text().strip(), body.encode(),
            {"Content-Type": "application/json", "User-Agent": "jupjup-watchdog"},
        )
        try:
            urllib.request.urlopen(request, timeout=5).close()
        except (OSError, ValueError) as error:
            print(f"알림 실패: {type(error).__name__}", flush=True)


class Watchdog:
    def __init__(self, server, clock=time.time, sleep=time.sleep):
        self.server = server
        self.clock = clock
        self.sleep = sleep
        self.failures = dict.fromkeys(SERVICES, 0)
        self.attempts = {service: [] for service in SERVICES}
        self.gave_up: dict[str, float] = {}
        self.external = 0

    def event(self, kind: str, service: str, message: str, **extra) -> None:
        now = datetime.fromtimestamp(self.clock(), KST).isoformat(timespec="seconds")
        self.server.record({"time": now, "event": kind, "service": service, "message": message, **extra})

    def tick(self) -> None:
        with self.server.lock() as acquired:
            if not acquired:  # 배포 중
                self.failures = dict.fromkeys(SERVICES, 0)
                return
            for service in SERVICES:
                result = self.server.probe(service)
                if service == "api":
                    self._track_external(result)
                if result != "down":
                    self.failures[service] = 0
                    if self.gave_up.pop(service, None) is not None:
                        self.attempts[service] = []
                        self.event("recovered", service, f"{service} 정상 회복")
                    continue
                self.failures[service] += 1
                if self.failures[service] >= FAIL_LIMIT:
                    self._recover(service)
                return  # 앞 단계가 고장이면 뒤 단계 결과로는 판단하지 않는다.

    def _track_external(self, result: str) -> None:
        if result == "external":
            self.external += 1
            if self.external == FAIL_LIMIT:
                self.event("external", "api", "백엔드는 켜져 있지만 DB를 쓸 수 없어요. 재시작하지 않고 회복을 기다려요.")
            return
        if self.external >= FAIL_LIMIT and result == "ok":
            self.event("recovered", "api", "DB 연결이 다시 정상으로 돌아왔어요.")
        if result == "ok" or self.external < FAIL_LIMIT:
            self.external = 0

    def _recover(self, service: str) -> None:
        now = self.clock()
        if service in self.gave_up:
            if now - self.gave_up[service] < COOLDOWN:
                return
            del self.gave_up[service]
            self.attempts[service] = []
        tried = self.attempts[service] = [item for item in self.attempts[service] if now - item[0] < WINDOW]
        done = {action for _, action in tried}

        if "restart" not in done:
            action, label = "restart", "재시작"
        elif "recreate" not in done:
            action, label = "recreate", "컨테이너 새로 만들기"
        elif service != "caddy" and "rollback" not in done and self.server.previous_tag():
            action, label = "rollback", f"이전 버전({self.server.previous_tag()})으로 되돌리기"
        else:
            self.gave_up[service] = now
            self.event("gave_up", service, f"{service} 자동 복구에 실패했어요. 사람이 확인해야 해요.")
            return

        self.event("recovering", service, f"{service} 응답 없음. 복구 조치: {label}", action=action)
        tried.append((now, action))
        if action == "rollback":
            self.server.rollback()
        else:
            getattr(self.server, action)(service)
        if self._wait(service):
            self.failures[service] = 0
            seconds = round(self.clock() - now)
            self.event("recovered", service, f"{service} 복구 성공: {label} ({seconds}초)", action=action, seconds=seconds)
        else:
            self.event("failed", service, f"{service} 복구 실패: {label}", action=action)

    def _wait(self, service: str) -> bool:
        deadline = self.clock() + RECOVERY_WAIT
        while self.clock() < deadline:
            if self.server.probe(service) != "down":
                return True
            self.sleep(2)
        return False


def main() -> None:
    watchdog = Watchdog(Server(Path(os.environ.get("JUPJUP_HOME", "/opt/jupjup"))))
    print("자동 복구 감시 시작", flush=True)
    while True:
        try:
            watchdog.tick()
        except Exception as error:  # 감시 자체는 멈추지 않는다.
            print(f"점검 오류: {type(error).__name__}: {error}", flush=True)
        time.sleep(INTERVAL)


if __name__ == "__main__":
    main()
