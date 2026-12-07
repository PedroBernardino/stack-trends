create table jobs (
    id bigint generated always as identity primary key,

    source text not null check (source in ('greenhouse', 'lever', 'ashby')),
    company text not null,
    external_id text not null,
    title text not null,
    url text not null,
    description text not null,
    location text,
    -- null means the source does not say, same as in the model.
    remote boolean,
    posted_at timestamptz,
    salary_min numeric,
    salary_max numeric,
    salary_currency text,
    salary_period text,

    -- Stored, not computed in SQL: the normalization lives in Python and must
    -- not drift between two implementations.
    content_hash text not null,

    -- Lifecycle, owned by the upsert. A job is open while closed_at is null.
    first_seen_at timestamptz not null,
    last_seen_at timestamptz not null,
    closed_at timestamptz,

    unique (source, company, external_id),
    constraint jobs_seen_order check (first_seen_at <= last_seen_at)
);

-- Not unique: the same text under two IDs is exactly the repost we want to find.
create index jobs_content_hash_idx on jobs (content_hash);
