"""서비스를 계속 점검하고, 원인에 맞는 방법으로 자동 복구한다. (EC2 서버에서 systemd로 실행)

- 응답 없음(down): 연속 FAIL_LIMIT번이면 재시작 → 컨테이너 새로 만들기 → 이전 버전으로 되돌리기
- DB를 쓸 수 없음(external): 재시작으로 고칠 수 없어 기록만 하고 회복을 기다린다.
- 되돌리기는 백엔드 두 개가 모두 응답하지 않을 때만 한다. 하나만 고장이면 버전 문제가 아니다.

프로그램이 다시 켜진 것(process_recovered)과 서비스가 정상이 된 것(recovered)을 구분해 기록한다.
최근 WINDOW초 안의 시도만 세며, 모두 실패하면 COOLDOWN초 동안 자동 조치를 멈추고 사람에게 넘긴다.
"""

import json
import time

from common import CONTAINERS, Server, service_of

INTERVAL = 15
FAIL_LIMIT = 3
RECOVERY_WAIT = 90
WINDOW = 900
COOLDOWN = 1800
TARGETS = ("api-1", "api-2", "web", "caddy")


class Watchdog:
    def __init__(self, server, clock=time.time, sleep=time.sleep):
        self.server, self.clock, self.sleep = server, clock, sleep
        self.failures = dict.fromkeys(TARGETS, 0)
        self.external = 0
        # 감시 프로그램이 다시 시작돼도 시도 횟수를 잊지 않는다.
        saved = server.load()
        self.attempts = {target: saved.get("attempts", {}).get(target, []) for target in TARGETS}
        self.gave_up = saved.get("gave_up", {})

    def save(self) -> None:
        self.server.save({"attempts": self.attempts, "gave_up": self.gave_up})

    def event(self, kind: str, target: str, message: str, **extra) -> None:
        self.server.record({"event": kind, "service": target, "message": message, **extra}, alert=True)

    def tick(self) -> None:
        with self.server.lock() as acquired:
            if not acquired:  # 배포 중
                self.failures = dict.fromkeys(TARGETS, 0)
                return
            results = {target: self.server.probe(target) for target in CONTAINERS["api"]}
            self._track_external(results)
            results["web"] = self.server.probe("web")
            if results["web"] != "down":  # 화면이 고장이면 caddy 탓으로 보지 않는다.
                results["caddy"] = self.server.probe("caddy")
            for target, result in results.items():
                self.failures[target] = self.failures[target] + 1 if result == "down" else 0
                if result == "ok" and self.gave_up.pop(target, None) is not None:
                    self.attempts[target] = []
                    self.save()
                    self.event("recovered", target, f"{target} 정상 회복")
            for target in results:
                if self.failures[target] >= FAIL_LIMIT:
                    self._recover(target)

    def _track_external(self, results: dict[str, str]) -> None:
        if "ok" in results.values():
            if self.external >= FAIL_LIMIT:
                self.event("recovered", "api", "DB 연결 정상 회복")
            self.external = 0
        elif "external" in results.values():
            self.external += 1
            if self.external == FAIL_LIMIT:
                self.event("external", "api", "백엔드는 켜져 있지만 DB를 쓸 수 없어요. 재시작하지 않고 회복을 기다려요.")

    def _recover(self, target: str) -> None:
        now = self.clock()
        if target in self.gave_up:
            if now - self.gave_up[target] < COOLDOWN:
                return
            del self.gave_up[target]
            self.attempts[target] = []
        tried = self.attempts[target] = [item for item in self.attempts[target] if now - item[0] < WINDOW]
        done = {action for _, action in tried}
        service = service_of(target)
        previous = self.server.recorded(service, "previous") if service in CONTAINERS else None
        all_down = service in CONTAINERS and all(self.server.probe(item) == "down" for item in CONTAINERS[service])

        if "restart" not in done:
            action, label = "restart", "재시작"
        elif "recreate" not in done:
            action, label = "recreate", "컨테이너 새로 만들기"
        elif "rollback" not in done and all_down and previous:
            action, label = "rollback", f"이전 버전({previous})으로 되돌리기"
        else:
            self.gave_up[target] = now
            self.save()
            self.event("gave_up", target, f"{target} 자동 복구에 실패했어요. 사람이 확인해야 해요.")
            return

        tried.append([now, action])
        self.save()  # 조치 도중에 꺼져도 시도한 사실을 남긴다.
        self.event("recovering", target, f"{target} 응답 없음. 복구 조치: {label}", action=action)
        if action == "rollback":
            problem = self.server.roll_back(service, previous)
            result = "down" if problem else "ok"
        else:
            problem = None
            getattr(self.server, action)(target)
            result = self._wait(target)
        seconds = round(self.clock() - now)
        if result == "ok":
            for item in CONTAINERS.get(service, (target,)) if action == "rollback" else (target,):
                self.failures[item] = 0
            self.event("recovered", target, f"{target} 복구 성공: {label} ({seconds}초)", action=action, seconds=seconds)
        elif result == "external":
            self.failures[target] = 0
            self.event("process_recovered", target, f"{target} 프로그램은 다시 켜졌지만 DB를 쓸 수 없어요. 아직 정상 복구가 아니에요.",
                       action=action, seconds=seconds)
        else:
            self.event("failed", target, f"{target} 복구 실패: {label}" + (f" ({problem})" if problem else ""), action=action)

    def _wait(self, target: str) -> str:
        """정상이 될 때까지 기다리고 마지막 상태를 돌려준다."""
        deadline = self.clock() + RECOVERY_WAIT
        while (result := self.server.probe(target)) != "ok" and self.clock() < deadline:
            self.sleep(2)
        return result


class WatchedServer(Server):
    def load(self) -> dict:
        try:
            return json.loads((self.state / "watchdog.json").read_text())
        except (OSError, ValueError):
            return {}

    def save(self, value: dict) -> None:
        self.write("state/watchdog.json", json.dumps(value))


def main() -> None:
    watchdog = Watchdog(WatchedServer())
    print("자동 복구 감시 시작", flush=True)
    while True:
        try:
            watchdog.tick()
        except Exception as error:  # 감시 자체는 멈추지 않는다.
            print(f"점검 오류: {type(error).__name__}: {error}", flush=True)
        time.sleep(INTERVAL)


if __name__ == "__main__":
    main()
