-- JanSeva AI prototype schema. Apply to a Supabase project by hand; nothing applies it automatically.
-- Access model: backend only. Row level security is on with no policies, so the anon and
-- authenticated roles can read nothing; the backend uses a secret (service_role) key.

create table if not exists public.applications (
  id          text primary key,
  service_id  text not null,
  language    text not null check (language in ('en', 'hi', 'mr')),
  status      text not null default 'collecting'
              check (status in ('collecting', 'ready_for_review', 'confirmed')),
  -- fields, conversation, consent and other per-application state
  state       jsonb not null default '{}'::jsonb,
  created_at  timestamptz not null default now(),
  updated_at  timestamptz not null default now()
);

create table if not exists public.documents (
  id              text primary key,
  application_id  text not null references public.applications (id) on delete cascade,
  document_type   text not null,
  filename        text not null,
  storage_path    text not null unique,
  mime_type       text not null,
  size_bytes      bigint not null check (size_bytes >= 0),
  channel         text not null check (channel in ('web', 'sample', 'whatsapp')),
  status          text not null check (status in ('received', 'processed', 'needs_review', 'failed')),
  note            text,
  uploaded_at     timestamptz not null default now()
);

create table if not exists public.field_history (
  id              bigint generated always as identity primary key,
  application_id  text not null references public.applications (id) on delete cascade,
  field_id        text not null,
  old_value       text,
  new_value       text,
  source          text,
  action          text not null,
  at              timestamptz not null default now()
);

create index if not exists documents_application_idx on public.documents (application_id, uploaded_at);
create index if not exists field_history_application_idx on public.field_history (application_id, id);
create index if not exists applications_created_idx on public.applications (created_at desc);
-- WhatsApp senders are matched to applications by the mobile field.
create index if not exists applications_mobile_idx
  on public.applications ((state -> 'fields' -> 'mobile' ->> 'value'));

alter table public.applications enable row level security;
alter table public.documents enable row level security;
alter table public.field_history enable row level security;

-- Supabase no longer grants new public tables to the Data API roles by default, so grant the
-- backend role explicitly and make sure browser roles have nothing. (Identity columns need no
-- separate sequence grant.)
revoke all on public.applications, public.documents, public.field_history from anon, authenticated;
grant select, insert, update, delete on public.applications to service_role;
grant select, insert, update, delete on public.documents to service_role;
grant select, insert, update, delete on public.field_history to service_role;

-- Private bucket for uploaded documents and generated application copies.
insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values (
  'citizen-documents',
  'citizen-documents',
  false,
  10485760,
  array['application/pdf', 'image/jpeg', 'image/png', 'text/plain']
)
on conflict (id) do update
  set public = false,
      file_size_limit = excluded.file_size_limit,
      allowed_mime_types = excluded.allowed_mime_types;
