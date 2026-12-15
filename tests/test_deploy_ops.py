"""배포(release.py)와 자동 복구(watchdog.py)의 판단 규칙 시험. Docker와 AWS는 쓰지 않는다."""

import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app

sys.path.insert(0, str(Path(__file__).parents[1] / "deploy"))
import common  # noqa: E402
import release  # noqa: E402
import watchdog  # noqa: E402


class FakeServer:
    """fixes에 적힌 조치를 하면 after 상태가 된다."""

    def __init__(self, broken=(), fixes=(), previous="v1", after="ok", rollback_problem=None):
        self.results = {target: "down" if target in broken else "ok" for target in watchdog.TARGETS}
        self.fixes, self.previous, self.after = fixes, previous, after
        self.rollback_problem = rollback_problem
        self.actions, self.events, self.saved, self.free = [], [], {}, True

    def probe(self, target):
        return self.results[target]

    def _act(self, action, target):
        self.actions.append((action, target))
        if action in self.fixes:
            self.results[target] = self.after

    def restart(self, target):
        self._act("restart", target)

    def recreate(self, target):
        self._act("recreate", target)

    def roll_back(self, service, tag):
        self.actions.append(("rollback", service))
        if self.rollback_problem is None:
            self.results.update({target: "ok" for target in common.CONTAINERS[service]})
        return self.rollback_problem

    def recorded(self, service, kind):
        return self.previous

    @contextmanager
    def lock(self, wait=0):
        yield self.free

    def record(self, event, alert=False):
        self.events.append(event["event"])

    def load(self):
        return self.saved

    def save(self, value):
        self.saved = value


class WatchdogTest(TestCase):
    now = 1_000_000.0
    dog = None

    def run_ticks(self, server, count):
        def sleep(seconds):
            self.now += seconds

        if self.dog is None:
            self.dog = watchdog.Watchdog(server, clock=lambda: self.now, sleep=sleep)
        for _ in range(count):
            self.dog.tick()
            self.now += watchdog.INTERVAL

    def test_short_failure_is_ignored(self):
        server = FakeServer(broken=["api-1"])
        self.run_ticks(server, watchdog.FAIL_LIMIT - 1)
        server.results["api-1"] = "ok"
        self.run_ticks(server, 5)
        self.assertEqual((server.actions, server.events), ([], []))

    def test_restarts_only_the_hung_backend(self):
        server = FakeServer(broken=["api-2"], fixes=["restart"])
        self.run_ticks(server, 6)
        self.assertEqual(server.actions, [("restart", "api-2")])
        self.assertEqual(server.events, ["recovering", "recovered"])

    def test_database_failure_after_restart_is_not_a_recovery(self):
        server = FakeServer(broken=["api-1", "api-2"], fixes=["restart"], after="external")
        self.run_ticks(server, 8)
        self.assertIn("process_recovered", server.events)
        self.assertNotIn("recovered", server.events)
        for target in common.CONTAINERS["api"]:
            server.results[target] = "ok"
        self.run_ticks(server, 1)
        self.assertEqual(server.events[-1], "recovered")

    def test_database_outage_never_restarts(self):
        server = FakeServer()
        server.results.update({"api-1": "external", "api-2": "external"})
        self.run_ticks(server, 30)
        self.assertEqual((server.actions, server.events), ([], ["external"]))

    def test_rolls_back_when_both_backends_are_down(self):
        server = FakeServer(broken=["api-1", "api-2"])
        self.run_ticks(server, 12)
        self.assertEqual(server.actions.count(("rollback", "api")), 1)
        self.assertEqual(server.events[-1], "recovered")

    def test_one_broken_backend_is_never_rolled_back(self):
        server = FakeServer(broken=["api-1"])
        self.run_ticks(server, 20)
        self.assertEqual(server.actions, [("restart", "api-1"), ("recreate", "api-1")])
        self.assertEqual(server.events.count("gave_up"), 1)

    def test_failed_rollback_is_reported_as_failed(self):
        server = FakeServer(broken=["web"], rollback_problem="홈 화면이 열리지 않음")
        self.run_ticks(server, 12)
        self.assertIn(("rollback", "web"), server.actions)
        self.assertNotIn("recovered", server.events)
        self.assertIn("gave_up", server.events)

    def test_restarted_watchdog_remembers_attempts(self):
        server = FakeServer(broken=["api-1"])
        self.run_ticks(server, 3)
        self.dog = None
        self.run_ticks(server, 3)
        self.assertEqual(server.actions, [("restart", "api-1"), ("recreate", "api-1")])

    def test_gives_up_then_retries_after_cooldown(self):
        server = FakeServer(broken=["caddy"])
        self.run_ticks(server, 20)
        self.assertEqual(server.actions, [("restart", "caddy"), ("recreate", "caddy")])
        self.now += watchdog.COOLDOWN
        self.run_ticks(server, 1)
        self.assertEqual(server.actions[-1], ("restart", "caddy"))

    def test_waits_while_deploying(self):
        server = FakeServer(broken=["api-1"])
        server.free = False
        self.run_ticks(server, 10)
        self.assertEqual(server.actions, [])


class FileServer(common.Server):
    """설정과 버전 기록은 실제 파일로, 교체와 확인 결과는 정해 둔 값으로 시험한다."""

    def __init__(self, home, problems):
        (home / ".env.deploy").write_text("IMAGE_REGISTRY=r\nAPI_TAG=v2\nWEB_TAG=w1\nSITE_DOMAIN=d\n")
        (home / ".env").write_text("OLD=1\n")
        super().__init__(home)
        self.record_tags("api", "v2", "v1")
        self.problems, self.events, self.replaced = list(problems), [], []

    def replace(self, service):
        self.replaced.append(self.tag(service))
        return True

    def verify(self, service, tag, attempts=8):
        return self.problems.pop(0)

    def run(self, *command, **options):
        return ""

    def record(self, event, alert=False):
        self.events.append(event["event"])


class VersionRecordTest(TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name)

    def records(self, server):
        return server.tag("api"), server.recorded("api", "current"), server.recorded("api", "previous")

    def deploy(self, problems):
        server = FileServer(self.home, problems)
        job = release.Release(server, "api", "v3")
        job.prepare = lambda: (self.home / ".env.new").write_text("NEW=1\n")
        job.preflight = lambda: None
        with patch("release.os.chown"):
            code = job.deploy()
        return server, code

    def test_success_records_new_version(self):
        server, code = self.deploy([None])
        self.assertEqual((code, self.records(server)), (0, ("v3", "v3", "v2")))
        self.assertEqual(server.events, ["release_started", "release_verified"])

    def test_failed_check_restores_version_and_secrets(self):
        server, code = self.deploy(["공고 조회 실패(500)", None])
        self.assertEqual((code, self.records(server)), (3, ("v2", "v2", "v1")))
        self.assertEqual(server.replaced, ["v3", "v2"])
        self.assertEqual((self.home / ".env").read_text(), "OLD=1\n")
        self.assertEqual(server.events[-1], "release_rolled_back")

    def test_failed_rollback_keeps_records(self):
        server, code = self.deploy(["실패", "또 실패"])
        self.assertEqual((code, self.records(server)), (4, ("v2", "v2", "v1")))
        self.assertEqual(server.events[-1], "release_rollback_failed")

    def test_watchdog_rollback_changes_records_only_after_check(self):
        server = FileServer(self.home, ["실패", None])
        self.assertEqual(server.roll_back("api", "v1"), "실패")
        self.assertEqual(self.records(server), ("v2", "v2", "v1"))
        self.assertIsNone(server.roll_back("api", "v1"))
        self.assertEqual(self.records(server), ("v1", "v1", None))


class VersionEndpointTest(TestCase):
    def test_version_works_without_database(self):
        client = TestClient(create_app(settings=Settings(_env_file=None, app_version="v9")))
        self.assertEqual(client.get("/api/version").json(), {"app_version": "v9"})
        self.assertEqual(client.get("/health/ready").status_code, 503)
