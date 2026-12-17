"""Check daily refresh completion without exposing or loading service secrets."""

import json
import os
from datetime import datetime, time, timedelta, timezone
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

KST = ZoneInfo("Asia/Seoul")
DUE_TIME = time(4, 17)


class GitHub:
    def __init__(self, repository, token):
        self.base = "https://api.github.com/repos/" + repository
        self.token = token

    def get(self, path):
        request = Request(self.base + path, headers={
            "Authorization": "Bearer " + self.token,
            "Accept": "application/vnd.github+json",
            "User-Agent": "jupjup-daily-refresh-gate",
        })
        with urlopen(request, timeout=20) as response:
            return json.load(response)

    def successful_refresh_today(self, now, current_run):
        today = now.astimezone(KST).date()
        cutoff = datetime.combine(today - timedelta(days=1), time(), KST).astimezone(timezone.utc)
        # Include yesterday's queued runs, which may have started today after a delay.
        for page in range(1, 4):
            query = urlencode({"branch": "main", "per_page": 100, "page": page,
                               "created": ">=" + cutoff.strftime("%Y-%m-%dT%H:%M:%SZ")})
            runs = self.get("/actions/workflows/daily-refresh.yml/runs?" + query)["workflow_runs"]
            for run in runs:
                if str(run["id"]) == str(current_run) or run["status"] != "completed":
                    continue
                started = datetime.fromisoformat(run["run_started_at"].replace("Z", "+00:00"))
                if started.astimezone(KST).date() != today:
                    continue
                # Check the refresh job, not the whole workflow: SNS failure must not recollect data.
                jobs = self.get("/actions/runs/" + str(run["id"]) + "/jobs?filter=latest&per_page=100")["jobs"]
                if any(job["name"] == "refresh" and job["conclusion"] == "success" for job in jobs):
                    return {"id": run["id"], "url": run["html_url"]}
            if len(runs) < 100:
                return None
        raise RuntimeError("Too many recent workflow runs to safely determine daily completion")


def decide(now, event, force, api, current_run):
    local = now.astimezone(KST)
    report = {"date_kst": local.date().isoformat(), "checked_at_kst": local.isoformat(),
              "event": event, "should_run": False}
    if event == "workflow_dispatch" and force:
        return {**report, "should_run": True, "reason": "manual_force"}
    if event == "schedule" and local.time().replace(tzinfo=None) < DUE_TIME:
        return {**report, "reason": "before_daily_start"}
    previous = api.successful_refresh_today(now, current_run)
    if previous:
        return {**report, "reason": "already_refreshed_today", "previous_success": previous}
    return {**report, "should_run": True, "reason": "daily_refresh_due"}


def main():
    try:
        api = GitHub(os.environ["GITHUB_REPOSITORY"], os.environ["GITHUB_TOKEN"])
        report = decide(datetime.now(timezone.utc), os.environ["GITHUB_EVENT_NAME"],
                        os.environ.get("FORCE_REFRESH", "false").lower() == "true", api,
                        os.environ["GITHUB_RUN_ID"])
    except Exception as error:
        # Fail closed: do not guess that collection is due when metadata cannot be read.
        print(json.dumps({"status": "failed", "phase": "daily_gate", "error_type": type(error).__name__}))
        return 1
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as handle:
        handle.write("should_run=" + str(report["should_run"]).lower() + "\n")
        handle.write("reason=" + report["reason"] + "\n")
    document = json.dumps(report, ensure_ascii=False, indent=2)
    with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as handle:
        handle.write("## 일일 갱신 실행 여부 확인\n\n```json\n" + document + "\n```\n")
    print(document)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
