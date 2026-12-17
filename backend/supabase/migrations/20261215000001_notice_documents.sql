-- 정부24 상세(serviceDetail)의 구비서류와 온라인 신청 주소를 공고에 담는다.
-- documents: [{"id", "title", "kind", "group"?}] — group은 "<사업주 융자>" 같은 묶음 이름 — kind는 submit(직접 제출) · official(공무원이 확인) · consent(본인 동의 후 확인)
alter table public.notice
    add column if not exists documents jsonb not null default '[]'::jsonb
        check (jsonb_typeof(documents) = 'array'),
    add column if not exists apply_url text;
