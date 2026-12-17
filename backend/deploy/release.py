"""EC2 서버에서 새 버전을 배포한다: sudo python3 /opt/jupjup/release.py api sha-0123456789ab

첫 번째 값은 api(백엔드) 또는 web(화면), 두 번째 값은 ECR에 올린 이미지 버전이다.
새 버전을 옆에서 먼저 켜 보고 → 한 개씩 교체하고 → 실제 HTTPS 주소에서 화면·API·버전을 확인한다.
확인에 실패하면 이전 버전으로 되돌리고 다시 확인한다.

종료 코드: 0 성공 · 2 교체 전에 중단(기존 버전 그대로) · 3 실패해서 이전 버전으로 복구 · 4 복구도 실패
"""

import os
import re
import shutil
import sys
import time

from common import BUSINESS_CHECK, HOME, REGION, Server

PREFLIGHT = "jupjup-preflight"
CHECKS = {
    # DB 준비 상태와 실제 공고 조회까지 확인한다.
    "api": ("python", "-c", "import urllib.request as r; "
            f"[r.urlopen('http://127.0.0.1:8000' + path, timeout=8) for path in ('/health/ready', '{BUSINESS_CHECK}')]"),
    "web": ("wget", "-q", "-O", "/dev/null", "http://127.0.0.1:8080/"),
}


class Stopped(Exception):
    """교체하기 전에 멈췄다. 실행 중인 서비스는 바뀌지 않았다."""


class Release:
    def __init__(self, server: Server, service: str, tag: str, run_id: str = ""):
        self.server, self.service, self.tag, self.run_id = server, service, tag, run_id

    def note(self, result: str, message: str, **extra) -> None:
        alert = result in ("verified", "stopped", "rolled_back", "rollback_failed")
        self.server.record({"event": f"release_{result}", "service": self.service, "tag": self.tag,
                            "run_id": self.run_id, "message": message, **extra}, alert=alert)

    def prepare(self) -> None:
        """비밀값과 이미지를 준비한다. 실행 중인 서비스는 건드리지 않는다."""
        server = self.server
        aws = ["/snap/bin/aws", "--region", REGION]
        secret = server.run(*aws, "ssm", "get-parameter", "--name", "/jupjup/api-env", "--with-decryption",
                            "--query", "Parameter.Value", "--output", "text", timeout=60)
        if not secret or not re.search(r"^DATABASE_URL=.", secret, re.M):
            raise Stopped("비밀값을 받지 못했습니다.")
        server.write(".env.new", secret)
        # uid 1000은 컨테이너의 실행 사용자다.
        os.chown(server.home / ".env.new", 1000, 1000)
        registry = server.settings()["IMAGE_REGISTRY"]
        password = server.run(*aws, "ecr", "get-login-password", timeout=60)
        if not password or server.run("docker", "login", "--username", "AWS", "--password-stdin", registry,
                                      text=password, timeout=60) is None:
            raise Stopped("ECR에 로그인하지 못했습니다.")
        if server.run("docker", "pull", "--quiet", self.image(), timeout=600) is None:
            raise Stopped("이미지를 받지 못했습니다.")

    def image(self) -> str:
        return f"{self.server.settings()['IMAGE_REGISTRY']}/jupjup-{self.service}:{self.tag}"

    def preflight(self) -> None:
        server = self.server
        server.run("docker", "rm", "-f", PREFLIGHT, quiet=True)
        mount = ["-v", f"{server.home}/.env.new:/app/.env:ro"] if self.service == "api" else []
        try:
            if server.run("docker", "run", "-d", "--platform", "linux/amd64", "--name", PREFLIGHT, *mount, self.image()) is None:
                raise Stopped("새 버전을 시험 실행하지 못했습니다.")
            for _ in range(20):
                if server.run("docker", "exec", PREFLIGHT, *CHECKS[self.service], timeout=20, quiet=True) is not None:
                    return
                time.sleep(2)
            raise Stopped("새 버전이 정상으로 켜지지 않았습니다.")
        finally:
            server.run("docker", "rm", "-f", PREFLIGHT)

    def deploy(self) -> int:
        server, service = self.server, self.service
        with server.lock(wait=600) as acquired:
            if not acquired:
                raise Stopped("다른 배포나 복구가 끝나지 않았습니다.")
            before = server.tag(service)
            self.note("started", f"{service} 배포 시작: {before} → {self.tag}", previous=before)
            # 화면만 바꿀 때 백엔드나 DB가 이미 고장이면, 배포 결과를 확인할 수 없으므로 시작하지 않는다.
            if service == "web" and server.site(BUSINESS_CHECK)[0] != 200:
                raise Stopped("공고 조회가 되지 않아 배포 결과를 확인할 수 없습니다.")
            self.prepare()
            self.preflight()

            secrets, backup = server.home / ".env", server.home / ".env.prev"
            shutil.copy2(secrets, backup)
            os.chown(backup, secrets.stat().st_uid, secrets.stat().st_gid)
            (server.home / ".env.new").replace(secrets)
            server.set_tag(service, self.tag)
            problem = server.verify(service, self.tag) if server.replace(service) else "새 버전이 켜지지 않음"
            if problem:
                return self.undo(before, problem)

            recorded = server.recorded(service, "current") or before
            previous = recorded if recorded != self.tag else server.recorded(service, "previous")
            server.record_tags(service, self.tag, previous)
            self.prune(previous)
            self.note("verified", f"{service} 배포 성공: {self.tag} (화면·API·버전 확인)", previous=before)
            return 0

    def undo(self, before: str, problem: str) -> int:
        server, service = self.server, self.service
        self.note("failed", f"{service} {self.tag} 확인 실패: {problem}. {before}(으)로 되돌려요.")
        (server.home / ".env.prev").replace(server.home / ".env")
        server.set_tag(service, before)
        # 버전 기록(state)은 아직 바꾸지 않았으므로 되돌리기 결과와 상관없이 그대로 남는다.
        failure = server.verify(service, before) if server.replace(service) else "이전 버전이 켜지지 않음"
        if failure:
            self.note("rollback_failed", f"{service} 되돌리기 실패: {failure}. 사람이 확인해야 해요.", restored=before)
            return 4
        self.note("rolled_back", f"{service} 배포 실패({problem}). 이전 버전 {before} 정상 동작을 확인했어요.", restored=before)
        return 3

    def prune(self, previous: str | None) -> None:
        """디스크가 차지 않게 지금 버전과 바로 전 버전만 남긴다."""
        repository = self.image().rsplit(":", 1)[0]
        tags = self.server.run("docker", "image", "ls", "--format", "{{.Tag}}", repository) or ""
        for tag in tags.split():
            if tag not in (self.tag, previous):
                self.server.run("docker", "image", "rm", f"{repository}:{tag}")


def main(arguments: list[str]) -> int:
    if len(arguments) not in (2, 3) or arguments[0] not in CHECKS \
            or not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9._-]{0,127}", arguments[1]):
        print("사용법: release.py api|web 이미지버전 [실행번호]", file=sys.stderr)
        return 2
    release = Release(Server(HOME), *arguments)
    try:
        return release.deploy()
    except Stopped as error:
        release.note("stopped", f"{release.service} 배포 중단: {error} 사이트는 기존 버전 그대로예요.")
        return 2
    finally:
        (HOME / ".env.new").unlink(missing_ok=True)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
