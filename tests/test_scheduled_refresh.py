import io
import json
import os
import tempfile
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from app.features.collection.scheduled import load_settings, main


class ScheduledRefreshTests(TestCase):
    def test_reads_injected_environment_without_aws(self):
        with patch.dict(os.environ, {
            "DATABASE_URL": "postgresql://test", "GOV24_SERVICE_KEY": "gov-key",
            "BIZINFO_SERVICE_KEY": "biz-key", "OPENAI_API_KEY": "openai-key",
        }):
            settings = load_settings()
        self.assertEqual(settings.gov24_service_key.get_secret_value(), "gov-key")
        self.assertEqual(settings.bizinfo_service_key.get_secret_value(), "biz-key")
        self.assertEqual(settings.database_url.get_secret_value(), "postgresql://test")

    def test_does_not_read_a_checked_out_env_file(self):
        with tempfile.TemporaryDirectory() as directory:
            Path(directory, ".env").write_text("OPENAI_API_KEY=checked-out-secret", encoding="utf-8")
            previous = os.getcwd()
            try:
                os.chdir(directory)
                with patch.dict(os.environ, {"OPENAI_API_KEY": ""}):
                    self.assertIsNone(load_settings().openai_api_key)
            finally:
                os.chdir(previous)

    def test_workflow_identity_is_passed_to_collection_and_summary_is_written(self):
        with tempfile.TemporaryDirectory() as directory:
            summary = Path(directory) / "summary.md"
            report = Path(directory) / "report.json"
            with patch("app.features.collection.scheduled.load_settings", return_value=object()), \
                    patch("app.features.collection.scheduled.refresh", return_value={"status": "succeeded"}) as refresh, \
                    patch("sys.stdout", io.StringIO()), patch.dict(os.environ, {
                        "GITHUB_RUN_ID": "123", "GITHUB_RUN_ATTEMPT": "2", "GITHUB_STEP_SUMMARY": str(summary),
                    }):
                self.assertEqual(main(["--report-file", str(report)]), 0)
            self.assertEqual(refresh.call_args.kwargs, {"github_run_id": 123, "github_run_attempt": 2})
            self.assertEqual(json.loads(report.read_text(encoding="utf-8"))["status"], "succeeded")
            self.assertIn('"status": "succeeded"', summary.read_text(encoding="utf-8"))

    def test_validation_failure_does_not_leak_exception_or_start_collection(self):
        output = io.StringIO()
        failure = ValueError("secret-must-not-appear")
        with patch("app.features.collection.scheduled.load_settings", side_effect=failure), \
                patch("app.features.collection.scheduled.refresh") as refresh, \
                patch("sys.stdout", output), patch.dict(os.environ, {"GITHUB_STEP_SUMMARY": ""}):
            self.assertEqual(main([]), 1)
        refresh.assert_not_called()
        self.assertNotIn("secret-must-not-appear", output.getvalue())
        self.assertEqual(json.loads(output.getvalue())["phase"], "configuration")

    def test_partial_refresh_is_a_failed_workflow_step(self):
        with patch("app.features.collection.scheduled.load_settings", return_value=object()), \
                patch("app.features.collection.scheduled.refresh", return_value={"status": "partial"}), \
                patch("sys.stdout", io.StringIO()), patch.dict(os.environ, {
                    "GITHUB_RUN_ID": "123", "GITHUB_RUN_ATTEMPT": "1", "GITHUB_STEP_SUMMARY": "",
                }):
            self.assertEqual(main([]), 1)
