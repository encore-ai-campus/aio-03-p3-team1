import importlib.util
import tempfile
from contextlib import contextmanager
from pathlib import Path
from unittest import TestCase

path = Path(__file__).parents[1] / "deploy" / "watchdog.py"
spec = importlib.util.spec_from_file_location("watchdog", path)
watchdog = importlib.util.module_from_spec(spec)
spec.loader.exec_module(watchdog)


class FakeServer:
    """fixes에 적힌 조치를 해야 고장이 풀린다."""

    def __init__(self, broken=(), fixes=(), previous="release-01"):
        self.results = {service: "down" if service in broken else "ok" for service in watchdog.SERVICES}
        self.fixes, self.previous = fixes, previous
        self.actions, self.events, self.free = [], [], True

    def probe(self, service):
        return self.results[service]

    def _act(self, action, service):
        self.actions.append((action, service))
        if action in self.fixes:
            self.results[service] = "ok"

    def restart(self, service):
        self._act("restart", service)

    def recreate(self, service):
        self._act("recreate", service)

    def rollback(self, service):
        self.previous = None
        self._act("rollback", service)

    def previous_tag(self, service):
        return self.previous

    @contextmanager
    def lock(self):
        yield self.free

    def record(self, event):
        self.events.append(event["event"])


class WatchdogTest(TestCase):
    def run_ticks(self, server, count):
        self.now = getattr(self, "now", 1_000_000.0)

        def sleep(seconds):
            self.now += seconds

        if getattr(self, "dog", None) is None:
            self.dog = watchdog.Watchdog(server, clock=lambda: self.now, sleep=sleep)
        for _ in range(count):
            self.dog.tick()
            self.now += watchdog.INTERVAL

    def test_short_failure_is_ignored(self):
        server = FakeServer(broken=["api"])
        self.run_ticks(server, watchdog.FAIL_LIMIT - 1)
        server.results["api"] = "ok"
        self.run_ticks(server, 5)
        self.assertEqual((server.actions, server.events), ([], []))

    def test_restart_fixes_hung_api(self):
        server = FakeServer(broken=["api"], fixes=["restart"])
        self.run_ticks(server, 6)
        self.assertEqual(server.actions, [("restart", "api")])
        self.assertEqual(server.events, ["recovering", "recovered"])

    def test_escalates_to_rollback(self):
        server = FakeServer(broken=["api"], fixes=["rollback"])
        self.run_ticks(server, 8)
        self.assertEqual([action for action, _ in server.actions], ["restart", "recreate", "rollback"])
        self.assertEqual(server.events[-1], "recovered")

    def test_gives_up_then_retries_after_cooldown(self):
        server = FakeServer(broken=["api"], previous=None)
        self.run_ticks(server, 20)
        self.assertEqual([action for action, _ in server.actions], ["restart", "recreate"])
        self.assertEqual(server.events.count("gave_up"), 1)
        self.now += watchdog.COOLDOWN
        self.run_ticks(server, 1)
        self.assertEqual(server.actions[-1], ("restart", "api"))

    def test_repeated_crashes_escalate_even_if_restart_works(self):
        server = FakeServer(broken=["api"], fixes=["restart", "recreate"])
        self.run_ticks(server, 4)
        server.results["api"] = "down"
        self.run_ticks(server, 4)
        self.assertEqual([action for action, _ in server.actions], ["restart", "recreate"])

    def test_database_outage_never_restarts(self):
        server = FakeServer()
        server.results["api"] = "external"
        self.run_ticks(server, 30)
        server.results["api"] = "ok"
        self.run_ticks(server, 3)
        self.assertEqual(server.actions, [])
        self.assertEqual(server.events, ["external", "recovered"])

    def test_only_first_broken_service_is_fixed(self):
        server = FakeServer(broken=["web", "caddy"], fixes=["restart"])
        self.run_ticks(server, 3)
        self.assertEqual(server.actions, [("restart", "web")])

    def test_caddy_is_never_rolled_back(self):
        server = FakeServer(broken=["caddy"])
        self.run_ticks(server, 20)
        self.assertEqual([action for action, _ in server.actions], ["restart", "recreate"])

    def test_waits_while_deploying(self):
        server = FakeServer(broken=["api"])
        server.free = False
        self.run_ticks(server, 10)
        self.assertEqual(server.actions, [])


class RollbackTest(TestCase):
    def test_rollback_changes_only_the_broken_service(self):
        with tempfile.TemporaryDirectory() as folder:
            home = Path(folder)
            (home / ".env.deploy").write_text("IMAGE_REGISTRY=r\nAPI_TAG=new\nWEB_TAG=web-1\nSITE_DOMAIN=d\n")
            server = watchdog.Server(home)
            (server.state / "api-previous").write_text("old\n")
            commands = []
            server._compose = lambda *args: commands.append(args) or True

            self.assertIsNone(server.previous_tag("web"))
            server.rollback("api")

            self.assertEqual(server.settings(), {"IMAGE_REGISTRY": "r", "API_TAG": "old", "WEB_TAG": "web-1", "SITE_DOMAIN": "d"})
            self.assertEqual(commands, [("up", "-d", "--force-recreate", "--no-deps", "api")])
            self.assertIsNone(server.previous_tag("api"))
            self.assertEqual((server.state / "api-current").read_text(), "old\n")
