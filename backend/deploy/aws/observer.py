"""서버 밖에서 사이트를 점검하는 Lambda. 1분마다 실행되어 결과를 CloudWatch Logs에 남긴다.

서버 안의 watchdog.py는 서버가 통째로 꺼지면 함께 멈추므로, 바깥에서 따로 확인한다.
비정상이어도 함수는 정상 종료한다. 경보는 로그의 overall_status를 세어 판단한다.
"""

import json
import os
import urllib.error
import urllib.request


def check(path):
    try:
        with urllib.request.urlopen(os.environ["BASE_URL"] + path, timeout=8) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as error:
        return error.code, b""
    except OSError as error:
        return type(error).__name__, b""


def lambda_handler(event, context):
    results = {name: check(path) for name, path in
               {"web": "/", "api": "/api/version", "database": "/health/ready"}.items()}
    try:
        version = json.loads(results["api"][1])["app_version"]
    except (ValueError, KeyError, TypeError):
        version = None
    report = {
        "overall_status": "healthy" if all(status == 200 for status, _ in results.values()) and version else "unhealthy",
        "app_version": version,
        **{name: status for name, (status, _) in results.items()},
    }
    print(json.dumps(report))
    return report
