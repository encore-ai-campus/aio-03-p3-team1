from datetime import datetime, timezone
from unittest import TestCase
from unittest.mock import Mock

from ci.daily_refresh_gate import GitHub, decide


def utc(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def run(identifier=1, started="2026-12-16T19:17:00Z", status="completed"):
    return {"id": identifier, "status": status, "run_started_at": started,
            "html_url": "https://github.com/test/actions/runs/" + str(identifier)}


class DailyGateTests(TestCase):
    def setUp(self):
        self.api = Mock()
        self.api.successful_refresh_today.return_value = None

    def test_schedule_before_korea_0417_does_not_collect_or_read_metadata(self):
        result = decide(utc("2026-12-16T19:16:00Z"), "schedule", False, self.api, "9")
        self.assertFalse(result["should_run"])
        self.assertEqual(result["reason"], "before_daily_start")
        self.api.successful_refresh_today.assert_not_called()

    def test_first_due_tick_collects(self):
        result = decide(utc("2026-12-16T19:17:00Z"), "schedule", False, self.api, "9")
        self.assertTrue(result["should_run"])
        self.assertEqual(result["date_kst"], "2026-12-17")

    def test_missed_daily_tick_is_caught_by_later_hour(self):
        result = decide(utc("2026-12-16T21:17:00Z"), "schedule", False, self.api, "9")
        self.assertTrue(result["should_run"])

    def test_successful_day_skips_external_collection(self):
        self.api.successful_refresh_today.return_value = {"id": 1}
        result = decide(utc("2026-12-17T00:17:00Z"), "schedule", False, self.api, "9")
        self.assertFalse(result["should_run"])
        self.assertEqual(result["reason"], "already_refreshed_today")

    def test_manual_force_can_repeat_after_success(self):
        self.api.successful_refresh_today.return_value = {"id": 1}
        result = decide(utc("2026-12-17T00:17:00Z"), "workflow_dispatch", True, self.api, "9")
        self.assertTrue(result["should_run"])
        self.api.successful_refresh_today.assert_not_called()

    def test_scheduled_event_cannot_force_repeat(self):
        self.api.successful_refresh_today.return_value = {"id": 1}
        result = decide(utc("2026-12-17T00:17:00Z"), "schedule", True, self.api, "9")
        self.assertFalse(result["should_run"])

    def test_manual_without_force_respects_daily_completion(self):
        self.api.successful_refresh_today.return_value = {"id": 1}
        result = decide(utc("2026-12-17T00:17:00Z"), "workflow_dispatch", False, self.api, "9")
        self.assertFalse(result["should_run"])


class WorkflowHistoryTests(TestCase):
    def api(self, runs, jobs):
        api = GitHub("owner/repo", "test-token")
        api.get = Mock(side_effect=[{"workflow_runs": runs}, {"jobs": jobs}])
        return api

    def test_refresh_success_counts_even_when_notification_failed(self):
        api = self.api([run()], [{"name": "refresh", "conclusion": "success"},
                                {"name": "notify", "conclusion": "failure"}])
        self.assertEqual(api.successful_refresh_today(utc("2026-12-17T00:17:00Z"), "9")["id"], 1)

    def test_skipped_gate_runs_do_not_count_as_daily_success(self):
        api = self.api([run()], [{"name": "gate", "conclusion": "success"},
                                {"name": "refresh", "conclusion": "skipped"}])
        self.assertIsNone(api.successful_refresh_today(utc("2026-12-17T00:17:00Z"), "9"))

    def test_partial_or_failed_collection_allows_next_tick_to_retry(self):
        api = self.api([run()], [{"name": "refresh", "conclusion": "failure"}])
        self.assertIsNone(api.successful_refresh_today(utc("2026-12-17T00:17:00Z"), "9"))

    def test_yesterdays_success_does_not_block_today(self):
        api = self.api([run(started="2026-12-15T19:17:00Z")], [])
        self.assertIsNone(api.successful_refresh_today(utc("2026-12-17T00:17:00Z"), "9"))
        self.assertEqual(api.get.call_count, 1)

    def test_delayed_run_is_classified_by_its_start_time(self):
        api = self.api([run(started="2026-12-17T00:00:00Z")], [{"name": "refresh", "conclusion": "success"}])
        self.assertIsNotNone(api.successful_refresh_today(utc("2026-12-17T00:17:00Z"), "9"))

    def test_running_current_workflow_cannot_count_itself(self):
        api = self.api([run(identifier=9, status="in_progress")], [])
        self.assertIsNone(api.successful_refresh_today(utc("2026-12-17T00:17:00Z"), "9"))

    def test_api_failure_is_not_treated_as_no_success(self):
        api = GitHub("owner/repo", "test-token")
        api.get = Mock(side_effect=RuntimeError("metadata unavailable"))
        with self.assertRaises(RuntimeError):
            api.successful_refresh_today(utc("2026-12-17T00:17:00Z"), "9")
