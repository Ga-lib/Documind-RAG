-- Safe to run more than once. The app applies it on its first database use.
create extension if not exists vector;

create table if not exists users (
  id uuid primary key,
  email text not null unique,
  password_hash text not null,
  created_at timestamptz not null default now()
);

-- Only a SHA-256 digest of each session token is stored.
create table if not exists sessions (
  token_hash text primary key,
  user_id uuid not null references users(id) on delete cascade,
  expires_at timestamptz not null
);
create index if not exists sessions_user_idx on sessions(user_id);

create table if not exists documents (
  id uuid primary key,
  owner_id uuid not null references users(id) on delete cascade,
  filename text not null,
  content_hash text not null,
  created_at timestamptz not null default now(),
  unique (owner_id, filename),
  unique (owner_id, content_hash)
);

create table if not exists chunks (
  document_id uuid not null references documents(id) on delete cascade,
  chunk_index integer not null,
  content text not null,
  embedding vector not null,
  primary key (document_id, chunk_index)
);

create table if not exists rate_limits (
  key text primary key,
  window_started timestamptz not null default now(),
  hits integer not null default 1
);
