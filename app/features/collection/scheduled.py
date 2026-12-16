"""GitHub Actions entry point: use injected repository secrets and run a daily refresh."""

import argparse
import json
import os
from pathlib import Path

from app.core.config import Settings
from app.features.collection.refresh import refresh


def load_settings():
    # The workflow injects secrets only into the refresh step; never read a checked-out .env.
    return Settings(_env_file=None)


def write_report(report, report_file=None):
    document = json.dumps(report, ensure_ascii=False, indent=2)
    if report_file:
        Path(report_file).write_text(document + "\n", encoding="utf-8")
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as handle:
            handle.write(f"## 일일 공고 수집·임베딩 갱신\n\n```json\n{document}\n```\n")
    print(document, flush=True)


def main(arguments=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report-file")
    args = parser.parse_args(arguments)
    try:
        settings = load_settings()
        report = refresh(settings, github_run_id=int(os.environ["GITHUB_RUN_ID"]),
                         github_run_attempt=int(os.environ["GITHUB_RUN_ATTEMPT"]))
    except Exception as error:
        # Validation exception strings may include credentials.
        report = {"status": "failed", "phase": "configuration", "error_code": type(error).__name__}
    write_report(report, args.report_file)
    return 0 if report["status"] == "succeeded" else 3 if report["status"] == "skipped" else 1


if __name__ == "__main__":
    raise SystemExit(main())
