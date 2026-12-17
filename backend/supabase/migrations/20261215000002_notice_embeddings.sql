create schema if not exists extensions;
create extension if not exists vector with schema extensions;

create table public.notice_embeddings (
    source text not null check (source in ('gov24', 'bizinfo')),
    source_id text not null,
    model text not null,
    content_hash text not null,
    embedding extensions.vector(512) not null,
    indexed_at timestamptz not null default now(),
    primary key (source, source_id, model)
);

create index notice_embeddings_similarity_idx
    on public.notice_embeddings using hnsw (embedding extensions.vector_cosine_ops);

alter table public.notice_embeddings enable row level security;
revoke all privileges on public.notice_embeddings from public, anon, authenticated;
