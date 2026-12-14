-- Digitizing jobs, orders, guest claiming and storage buckets.
--
-- Writes come from the FastAPI service with the service-role key, which
-- bypasses RLS. Signed-in users read their own rows through the anon key and
-- RLS. Guests never read tables directly: the API checks their session token.

create extension if not exists pgcrypto;

-- ---------------------------------------------------------------------------
-- Enums
-- ---------------------------------------------------------------------------
create type public.digitize_mode as enum ('standard', '3d_puff');
create type public.job_status as enum ('queued', 'processing', 'preview_ready', 'failed');
create type public.stitch_format as enum ('dst', 'pes', 'exp', 'jef');
create type public.order_status as enum ('pending', 'paid', 'refunded', 'expired');

-- ---------------------------------------------------------------------------
-- digitize_jobs
-- ---------------------------------------------------------------------------
create table public.digitize_jobs (
  id                      uuid primary key default gen_random_uuid(),
  created_at              timestamptz not null default now(),
  updated_at              timestamptz not null default now(),

  -- ownership: a guest token from the browser, a user once claimed (or both)
  user_id                 uuid references auth.users (id) on delete set null,
  session_token           text,

  status                  public.job_status not null default 'queued',
  error_message           text,             -- plain English, shown to the customer
  pipeline_log            jsonb not null default '[]'::jsonb,  -- CLI steps, for staff

  -- what the customer asked for
  mode                    public.digitize_mode not null,
  output_format           public.stitch_format not null,
  target_width_mm         numeric(7, 2) not null check (target_width_mm > 0 and target_width_mm <= 500),
  target_height_mm        numeric(7, 2) not null check (target_height_mm > 0 and target_height_mm <= 500),
  artwork_filename        text,
  artwork_kind            text check (artwork_kind in ('vector', 'raster')),
  color_overrides         jsonb not null default '{}'::jsonb,  -- {"#rrggbb": "#rrggbb"}
  text_params             jsonb,            -- {text, font_id, font_source, height_mm, letter_spacing_pct}
  text_svg                text,             -- browser-rendered outlines of the text, for the record
  custom_font_filename    text,
  vectorize_upgrade       boolean not null default false,

  -- results
  stitch_metadata         jsonb,            -- stitch_count, width_mm, height_mm, color_stops, trims, ...
  preview_path            text,             -- object key in the public `previews` bucket
  stitch_file_path        text,             -- object key in the private `stitch-files` bucket (never sent to clients)
  stitch_bundle_path      text,             -- zip with every format + thread list

  -- pricing (cents), fixed when the preview is ready
  price_base_cents        integer,
  price_puff_cents        integer not null default 0,
  price_vectorize_cents   integer not null default 0,
  price_total_cents       integer,
  currency                text not null default 'usd',

  is_paid                 boolean not null default false,

  constraint job_has_owner check (user_id is not null or session_token is not null),
  constraint job_has_input check (artwork_filename is not null or text_params is not null)
);

create index digitize_jobs_user_idx on public.digitize_jobs (user_id, created_at desc);
create index digitize_jobs_session_idx on public.digitize_jobs (session_token) where session_token is not null;

-- ---------------------------------------------------------------------------
-- orders
-- ---------------------------------------------------------------------------
create table public.orders (
  id                      uuid primary key default gen_random_uuid(),
  created_at              timestamptz not null default now(),
  updated_at              timestamptz not null default now(),
  paid_at                 timestamptz,

  job_id                  uuid not null references public.digitize_jobs (id) on delete restrict,
  user_id                 uuid references auth.users (id) on delete set null,
  session_token           text,

  status                  public.order_status not null default 'pending',
  stripe_session_id       text unique,
  stripe_payment_intent   text,
  buyer_email             text,

  amount_total_cents      integer not null,
  currency                text not null default 'usd',
  line_items              jsonb not null default '[]'::jsonb,   -- what the customer was charged for
  vectorize_upgrade       boolean not null default false,

  -- secret that lets the buyer download from the order page on any device
  download_token          text not null default encode(gen_random_bytes(24), 'hex'),

  constraint order_has_owner check (user_id is not null or session_token is not null)
);

create index orders_user_idx on public.orders (user_id, created_at desc);
create index orders_job_idx on public.orders (job_id);
create index orders_session_idx on public.orders (session_token) where session_token is not null;

-- ---------------------------------------------------------------------------
-- updated_at
-- ---------------------------------------------------------------------------
create or replace function public.touch_updated_at() returns trigger
language plpgsql as $$
begin
  new.updated_at := now();
  return new;
end;
$$;

create trigger digitize_jobs_touch before update on public.digitize_jobs
  for each row execute function public.touch_updated_at();
create trigger orders_touch before update on public.orders
  for each row execute function public.touch_updated_at();

-- ---------------------------------------------------------------------------
-- Row-Level Security
-- ---------------------------------------------------------------------------
alter table public.digitize_jobs enable row level security;
alter table public.orders enable row level security;

-- Signed-in users read their own jobs. No insert/update/delete policies:
-- only the API (service role) writes, so a client can't mark a job paid.
create policy "Users read own jobs"
  on public.digitize_jobs for select
  to authenticated
  using (user_id = auth.uid());

create policy "Users read own orders"
  on public.orders for select
  to authenticated
  using (user_id = auth.uid());

-- Column-level guard: even through RLS, the private key and the download
-- secret are not readable by clients. The API reads them with the service role.
revoke select on public.digitize_jobs from anon, authenticated;
grant select (
  id, created_at, updated_at, user_id, status, error_message, mode, output_format,
  target_width_mm, target_height_mm, artwork_filename, artwork_kind, color_overrides,
  text_params, custom_font_filename, vectorize_upgrade, stitch_metadata, preview_path,
  price_base_cents, price_puff_cents, price_vectorize_cents, price_total_cents, currency, is_paid
) on public.digitize_jobs to authenticated;

revoke select on public.orders from anon, authenticated;
grant select (
  id, created_at, updated_at, paid_at, job_id, user_id, status, buyer_email,
  amount_total_cents, currency, line_items, vectorize_upgrade
) on public.orders to authenticated;

-- ---------------------------------------------------------------------------
-- Guest to account claiming
-- ---------------------------------------------------------------------------
-- Called by the web app right after sign-in / sign-up with the browser's
-- guest token. Attaches unowned rows only; never moves another user's rows.
create or replace function public.claim_guest_session(p_session_token text)
returns table (claimed_jobs integer, claimed_orders integer)
language plpgsql
security definer
set search_path = public
as $$
declare
  v_uid uuid := auth.uid();
  v_jobs integer;
  v_orders integer;
begin
  if v_uid is null then
    raise exception 'not signed in' using errcode = '42501';
  end if;
  if p_session_token is null or length(p_session_token) < 16 then
    return query select 0, 0;
    return;
  end if;

  update public.digitize_jobs
     set user_id = v_uid
   where session_token = p_session_token and user_id is null;
  get diagnostics v_jobs = row_count;

  update public.orders
     set user_id = v_uid
   where session_token = p_session_token and user_id is null;
  get diagnostics v_orders = row_count;

  return query select v_jobs, v_orders;
end;
$$;

revoke all on function public.claim_guest_session(text) from public, anon;
grant execute on function public.claim_guest_session(text) to authenticated;

-- ---------------------------------------------------------------------------
-- Storage buckets
-- ---------------------------------------------------------------------------
insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values
  ('previews', 'previews', true, 10485760, array['image/png']),
  ('stitch-files', 'stitch-files', false, 52428800, null)
on conflict (id) do nothing;

-- Anyone may read watermarked previews (the bucket is public; this policy
-- covers API listing too). Only the service role writes either bucket, and
-- stitch files have no client policy at all: they are reached only through
-- signed URLs the API makes after checking payment.
create policy "Public read previews"
  on storage.objects for select
  to anon, authenticated
  using (bucket_id = 'previews');
