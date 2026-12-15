"""배포(release.py)와 자동 복구(watchdog.py)가 함께 쓰는 서버 조작과 정상 판단 기준."""

import fcntl
import http.client
import json
import os
import ssl
import subprocess
import time
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

HOME = Path(os.environ.get("JUPJUP_HOME", "/opt/jupjup"))
REGION = "ap-northeast-2"
KST = timezone(timedelta(hours=9))
PORTS = {"api-1": 18001, "api-2": 18002, "web": 18080}
CONTAINERS = {"api": ("api-1", "api-2"), "web": ("web",)}
# 로그인 없이 실제 DB 조회까지 확인할 수 있는 요청
BUSINESS_CHECK = "/api/v1/benefits?kind=personal&page_size=1"
# caddy가 되살아난 백엔드를 다시 쓰기까지 걸리는 시간(Caddyfile의 health_interval보다 길게)
CADDY_WAIT = 7
PROBE_TIMEOUT = 10
MAX_LOG_BYTES = 5_000_000


class SiteConnection(http.client.HTTPSConnection):
    """DNS를 거치지 않고 이 서버의 caddy에 접속하되, 인증서는 실제 도메인으로 검사한다."""

    def __init__(self, domain: str, address: str, verify: bool):
        context = ssl.create_default_context() if verify else ssl._create_unverified_context()
        host, port = address.split(":")
        super().__init__(host, int(port), timeout=PROBE_TIMEOUT, context=context)
        self._domain = domain

    def connect(self):
        http.client.HTTPConnection.connect(self)
        self.sock = self._context.wrap_socket(self.sock, server_hostname=self._domain)


def service_of(container: str) -> str:
    return "api" if container.startswith("api-") else container


class Server:
    def __init__(self, home: Path = HOME):
        self.home = home
        self.state = home / "state"
        self.state.mkdir(mode=0o700, exist_ok=True)

    # ---- 설정과 버전 기록

    def settings(self) -> dict[str, str]:
        lines = (self.home / ".env.deploy").read_text().splitlines()
        return dict(line.split("=", 1) for line in lines if "=" in line)

    def write(self, name: str, content: str) -> None:
        """중간 내용이 읽히지 않게 임시 파일을 완성한 뒤 바꾼다."""
        path = self.home / name
        temporary = path.with_name(path.name + ".tmp")
        temporary.write_text(content)
        temporary.chmod(0o600)
        temporary.replace(path)

    def set_tag(self, service: str, tag: str) -> None:
        values = self.settings() | {f"{service.upper()}_TAG": tag}
        self.write(".env.deploy", "".join(f"{key}={value}\n" for key, value in values.items()))

    def tag(self, service: str) -> str:
        return self.settings()[f"{service.upper()}_TAG"]

    def recorded(self, service: str, kind: str) -> str | None:
        path = self.state / f"{service}-{kind}"
        return path.read_text().strip() or None if path.exists() else None

    def record_tags(self, service: str, current: str, previous: str | None) -> None:
        """정상 동작을 확인한 뒤에만 부른다."""
        if previous:
            self.write(f"state/{service}-previous", previous + "\n")
        else:
            (self.state / f"{service}-previous").unlink(missing_ok=True)
        self.write(f"state/{service}-current", current + "\n")

    # ---- 상태 확인

    def get(self, connection, path: str, headers: dict | None = None) -> tuple[int | None, object]:
        try:
            connection.request("GET", path, headers=headers or {})
            response = connection.getresponse()
            body = response.read()
        except (OSError, http.client.HTTPException):
            return None, None
        finally:
            connection.close()
        try:
            return response.status, json.loads(body)
        except ValueError:
            return response.status, None

    def local(self, container: str, path: str) -> tuple[int | None, object]:
        return self.get(http.client.HTTPConnection("127.0.0.1", PORTS[container], timeout=PROBE_TIMEOUT), path)

    def site(self, path: str, verify: bool = True) -> tuple[int | None, object]:
        settings = self.settings()
        address = settings.get("HTTPS_BIND", "127.0.0.1:443")
        verify = verify and settings.get("TLS_VERIFY") != "0"
        connection = SiteConnection(settings["SITE_DOMAIN"], address, verify)
        return self.get(connection, path, {"Host": settings["SITE_DOMAIN"]})

    def probe(self, container: str) -> str:
        """ok: 정상 · external: 프로그램은 켜졌지만 DB를 쓸 수 없음 · down: 응답 없음"""
        if container == "caddy":
            # 인증서 문제는 재시작으로 고칠 수 없으므로 여기서는 응답만 본다.
            return "ok" if self.site("/", verify=False)[0] == 200 else "down"
        if container == "web":
            return "ok" if self.local("web", "/")[0] == 200 else "down"
        status, body = self.local(container, "/health/ready")
        if status == 200:
            return "ok"
        return "external" if status == 503 and body == {"status": "not_ready"} else "down"

    def problem(self, service: str, tag: str) -> str | None:
        """실제 사용자 경로로 서비스 전체를 확인한다. 정상이면 None, 아니면 이유를 돌려준다."""
        if service == "api":
            for container in CONTAINERS["api"]:
                if self.local(container, "/api/version") != (200, {"app_version": tag}):
                    return f"{container} 버전이 {tag}가 아님"
                if self.probe(container) != "ok":
                    return f"{container}에서 DB를 쓸 수 없음"
            if self.site("/api/version") != (200, {"app_version": tag}):
                return "HTTPS 주소의 백엔드 버전이 다름"
        elif self.site("/version") != (200, {"web_version": tag}):
            return "HTTPS 주소의 화면 버전이 다름"
        if self.site("/")[0] != 200:
            return "홈 화면이 열리지 않음"
        status, body = self.site(BUSINESS_CHECK)
        if status != 200 or not isinstance(body, dict) or not body.get("items"):
            return f"공고 조회 실패({status})"
        return None

    def verify(self, service: str, tag: str, attempts: int = 8) -> str | None:
        for attempt in range(attempts):
            problem = self.problem(service, tag)
            if problem is None:
                return None
            if attempt < attempts - 1:
                time.sleep(3)
        return problem

    # ---- 컨테이너 조작

    def run(self, *command: str, timeout: int = 300, text: str | None = None,
            quiet: bool = False) -> str | None:
        """성공하면 출력, 실패하면 None을 돌려준다. 비밀값이 섞일 수 있어 명령 출력은 남기지 않는다."""
        try:
            result = subprocess.run(command, cwd=self.home, input=text, capture_output=True, text=True, timeout=timeout)
        except (subprocess.TimeoutExpired, OSError) as error:
            print(f"{' '.join(command[:2])} 실패: {type(error).__name__}", flush=True)
            return None
        if result.returncode:
            if quiet:
                return None
            print(f"{' '.join(command[:2])} 실패: 종료 코드 {result.returncode}", flush=True)
            return None
        return result.stdout

    def compose(self, *arguments: str) -> bool:
        files = ["-f", "compose.yaml"]
        if (self.home / "compose.logs.yaml").exists():
            files += ["-f", "compose.logs.yaml"]
        return self.run("docker", "compose", "--env-file", ".env.deploy", *files, *arguments) is not None

    def restart(self, container: str) -> None:
        self.compose("restart", "--no-deps", "--timeout", "10", container)

    def recreate(self, container: str) -> None:
        self.compose("rm", "--stop", "--force", container)
        self.compose("up", "-d", "--no-deps", container)

    def replace(self, service: str) -> bool:
        """한 개씩 바꿔서, 백엔드는 다른 한 개가 계속 요청을 받게 한다. 앞의 것이 정상일 때만 다음을 바꾼다."""
        for container in CONTAINERS[service]:
            if not self.compose("up", "-d", "--force-recreate", "--no-deps", "--wait", "--wait-timeout", "120", container):
                return False
            if service == "api":
                if self.local(container, BUSINESS_CHECK)[0] != 200:
                    return False
                time.sleep(CADDY_WAIT)
        return True

    def roll_back(self, service: str, tag: str) -> str | None:
        """tag 버전으로 되돌리고 확인한다. 버전 기록은 확인에 성공했을 때만 바꾼다. 성공하면 None."""
        original = self.tag(service)
        self.set_tag(service, tag)
        problem = self.verify(service, tag) if self.replace(service) else "이전 버전이 켜지지 않음"
        if problem:
            self.set_tag(service, original)
            return problem
        # 문제가 있던 버전으로 다시 돌아가지 않도록 '이전 버전'은 비운다.
        self.record_tags(service, tag, None)
        return None

    # ---- 잠금과 기록

    @contextmanager
    def lock(self, wait: int = 0):
        """배포와 복구가 동시에 서비스를 바꾸지 않게 한다. 얻지 못하면 False."""
        with open(self.home / ".lock", "w") as handle:
            deadline = time.monotonic() + wait
            while True:
                try:
                    fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    if time.monotonic() >= deadline:
                        yield False
                        return
                    time.sleep(2)
            yield True

    def record(self, event: dict, alert: bool = False) -> None:
        event = {"time": datetime.now(KST).isoformat(timespec="seconds"), **event}
        line = json.dumps(event, ensure_ascii=False)
        print(line, flush=True)
        path = self.state / "events.jsonl"
        if path.exists() and path.stat().st_size > MAX_LOG_BYTES:
            path.replace(self.state / "events.1.jsonl")
        with path.open("a", encoding="utf-8") as handle:
            handle.write(line + "\n")
        self._send(event, line, alert)

    def _send(self, event: dict, line: str, alert: bool) -> None:
        """CloudWatch에 기록하고 필요하면 SNS로 알린다. 실패해도 배포와 복구는 계속한다."""
        topic = self.home / "alert-topic"
        if not topic.exists():
            return
        aws = ["/snap/bin/aws", "--region", REGION, "--cli-connect-timeout", "5", "--cli-read-timeout", "10"]
        events = json.dumps([{"timestamp": int(time.time() * 1000), "message": line}], ensure_ascii=False)
        self.run(*aws, "logs", "put-log-events", "--log-group-name", "/jupjup/operations",
                 "--log-stream-name", "server", "--log-events", events, timeout=30)
        if alert:
            self.run(*aws, "sns", "publish", "--topic-arn", topic.read_text().strip(), "--subject",
                     f"[jupjup] {event['event']}", "--message", f"{event['message']}\n\n{line}", timeout=30)
