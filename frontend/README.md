# 줍줍 AI 프런트엔드

기존 HTML 시안을 React와 Vite로 옮긴 프런트엔드입니다. 상담과 공고 조회는 브라우저의 예시 데이터로 동작합니다.

## 실행

Node.js 22.12 이상에서 실행할 수 있습니다.

```sh
npm ci
npm run dev
```

`npm run build`로 배포용 파일을 만들고 `npm run preview`로 확인합니다.

## 배포

`Dockerfile`로 빌드한 화면을 Nginx가 보여 줍니다(`nginx.conf`). `/api` 요청은 그 앞의 caddy가 같은 주소에서 백엔드로 보냅니다. 그래서 이미지를 만들 때 백엔드 주소나 키를 넣지 않습니다. 팀 저장소 `main`에 병합되면 `.github/workflows/deploy.yml`이 자동으로 배포합니다. 전체 배포 순서는 백엔드 저장소 README의 "배포 (AWS EC2)"를 참고하세요.

## 폴더 구조

- `src/app` — 화면 전환, 공통 상태, 기존 디자인 스타일
- `src/features/landing` — 홈, 메뉴, 하단 및 데모 안내
- `src/features/benefits` — 혜택 탐색, 카드·상세, 예시 공고와 조건 대조
- `src/features/consultation` — 상담 화면, 상담 상태, 예시 응답
- `src/features/profile` — 개인·사업장 조건 입력
- `src/features/planning` — 관심 혜택, 신청 준비 일정, 서류 체크 저장과 일정 파일
- `src/shared` — 여러 화면에서 쓰는 아이콘과 공통 대화상자
- `src/assets` — 원본의 배경 이미지

상담 예시 응답은 `src/features/consultation/consultationDemo.js`에서 관리합니다. 실제 FastAPI·Supabase 연결은 후속 작업입니다.
