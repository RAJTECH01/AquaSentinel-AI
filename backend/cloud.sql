create schema if not exists aqua;
revoke all on schema aqua from public,anon,authenticated;
create table if not exists aqua.access_key(hash text primary key);
create table if not exists aqua.imports(
 id text primary key, filename text not null, created_at timestamptz default now(), row_count integer not null);
create table if not exists aqua.observations(
 dataset text references aqua.imports(id), station text, collected date, observation jsonb not null,
 primary key(dataset,station,collected));
create table if not exists aqua.acks(
 sample integer, parameter text, version text, acknowledged_at timestamptz default now(),
 primary key(sample,parameter,version));
create table if not exists aqua.snapshot(
 snapshot_id text, sample_id int, record jsonb not null, primary key(snapshot_id,sample_id));
alter table aqua.imports add column if not exists status text not null default 'pending'
 check(status in ('pending','approved','rejected'));
alter table aqua.imports add column if not exists reviewed_at timestamptz;
alter table aqua.imports add column if not exists summary jsonb;
create table if not exists aqua.events(
 id bigint generated always as identity primary key, dataset text references aqua.imports(id) not null,
 kind text not null, created_at timestamptz not null default now(),
 samples integer not null, exceedances integer not null default 0, sent_at timestamptz,
 attempts integer not null default 0, retry_after timestamptz not null default now()
);
create index if not exists aqua_pending on aqua.events(retry_after) where sent_at is null;
create index if not exists aqua_dataset_events on aqua.events(dataset);
revoke all on aqua.events from public,anon,authenticated;
revoke all on all tables in schema aqua from public,anon,authenticated;
create or replace function aqua.authorized_store(op text, payload jsonb)
returns jsonb language plpgsql security definer set search_path='' as $$
declare
  n int;
  result jsonb;
begin
  if not exists(select 1 from aqua.access_key where hash=encode(sha256(convert_to(
      current_setting('request.headers',true)::jsonb->>'x-aqua-token','UTF8')),'hex')) then
    raise insufficient_privilege;
  end if;
  case op
  when 'archive' then
    insert into aqua.snapshot select payload->>'sha',(v->>'id')::int,v
      from jsonb_array_elements(payload->'rows') v on conflict do nothing;
    get diagnostics n = row_count;
    return to_jsonb(n);
  when 'counts' then
    select jsonb_build_object('samples',count(*),'stations',count(distinct record->>'source_id'),
      'slots',sum(jsonb_array_length(record->'measurements'))) into result
      from aqua.snapshot where snapshot_id=payload->>'sha';
    return result;
  when 'review' then
    if payload->>'status' not in ('approved','rejected') then raise exception 'Invalid status'; end if;
    update aqua.imports set status=payload->>'status',reviewed_at=now(),
      summary=case when payload->>'status'='approved' then payload->'summary' end
      where id=payload->>'id' and status=payload->>'expected' and status<>payload->>'status'
      returning row_count into n;
    if not found then return '{"updated":false}'::jsonb; end if;
    insert into aqua.events(dataset,kind,samples,exceedances)
      values(payload->>'id',payload->>'status',n,coalesce((payload->>'exceedances')::int,0));
    return '{"updated":true}'::jsonb;
  when 'approved' then
    select jsonb_agg(t order by reviewed_at desc) into result from
      (select id,reviewed_at,row_count from aqua.imports where status='approved') t;
  when 'summary' then
    select summary into result from aqua.imports where id=payload->>'id' and status='approved';
  when 'mail_counts' then
    select jsonb_build_object('pending',count(*) filter(where sent_at is null),
      'sent',count(sent_at),'last_sent',max(sent_at)) into result from aqua.events;
  when 'claim' then
    with batch as (select id from aqua.events where sent_at is null and retry_after<=now()
        order by id limit 5 for update skip locked),
    claimed as (update aqua.events set attempts=attempts+1,retry_after=now()+interval '5 minutes'
        where id in (select id from batch) returning *)
    select jsonb_agg(c order by id) into result from claimed c;
  when 'delivered' then
    update aqua.events set sent_at=now() where id=(payload->>'event')::bigint and sent_at is null;
    return '{"updated":true}'::jsonb;
  when 'history' then
    select jsonb_agg(t order by created_at desc) into result from
        (select id,filename,created_at,row_count,status,reviewed_at from aqua.imports order by created_at desc) t;
  when 'read' then
    select jsonb_agg(observation order by collected,station) into result from aqua.observations
      where dataset=payload->>'id';
  when 'import' then
    insert into aqua.imports(id,filename,row_count) values
      (payload->>'id',payload->>'filename',jsonb_array_length(payload->'rows')) on conflict do nothing;
    if not found then return '{"duplicate":true}'::jsonb; end if;
    insert into aqua.observations select payload->>'id',v->>'station',(v->>'date')::date,v
      from jsonb_array_elements(payload->'rows') v;
    insert into aqua.events(dataset,kind,samples) values
      (payload->>'id','pending',jsonb_array_length(payload->'rows'));
    return '{"duplicate":false}'::jsonb;
  when 'ack' then
    insert into aqua.acks(sample,parameter,version,acknowledged_at)
    values ((payload->>'sample')::integer,payload->>'parameter',payload->>'version',coalesce((payload->>'at')::timestamptz,now())) on conflict do nothing;
    get diagnostics n = row_count;
    return to_jsonb(n);
  when 'acks' then
    select jsonb_agg(a) into result from aqua.acks a where version=payload->>'version';
  else raise exception 'Unknown operation';
  end case;
  return coalesce(result,'[]'::jsonb);
end $$;
revoke all on function aqua.authorized_store(text,jsonb) from public,authenticated;
grant usage on schema aqua to anon;
grant execute on function aqua.authorized_store(text,jsonb) to anon;
create or replace function public.aqua_store(op text, payload jsonb)
returns jsonb language sql security invoker set search_path='' as $$
  select aqua.authorized_store(op,payload);
$$;
revoke all on function public.aqua_store(text,jsonb) from public, authenticated, anon;
grant execute on function public.aqua_store(text,jsonb) to anon;
