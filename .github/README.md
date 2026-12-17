# 제출용 저장소의 Actions 정책

이 저장소는 코드·이력 제출용이며 GitHub Actions를 비활성화했습니다.
루트 `.github/workflows/`에는 workflow를 두지 않습니다.

원본 구현은 다음 위치에 보관합니다.

- 백엔드 시험·배포: [`backend/.github/workflows/deploy.yml`](../backend/.github/workflows/deploy.yml)
- 일일 수집·임베딩: [`backend/.github/workflows/daily-refresh.yml`](../backend/.github/workflows/daily-refresh.yml)
- 프론트 시험·배포: [`frontend/.github/workflows/deploy.yml`](../frontend/.github/workflows/deploy.yml)

프로젝트 하위 폴더의 workflow는 이 저장소의 Actions로 등록되지 않습니다.
기존 운영 저장소의 CI/CD와 일일 예약 수집은 그대로 유지합니다.
이 제출 저장소에는 Secrets나 AWS 권한을 복사하지 않습니다.
