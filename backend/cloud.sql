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
  when 'history' then
    select jsonb_agg(t order by created_at desc) into result from
        (select * from aqua.imports order by created_at desc limit 100) t;
  when 'read' then
    select jsonb_agg(observation order by collected,station) into result from aqua.observations
      where dataset=payload->>'id';
  when 'import' then
    insert into aqua.imports(id,filename,row_count) values
      (payload->>'id',payload->>'filename',jsonb_array_length(payload->'rows')) on conflict do nothing;
    if not found then return '{"duplicate":true}'::jsonb; end if;
    insert into aqua.observations select payload->>'id',v->>'station',(v->>'date')::date,v
      from jsonb_array_elements(payload->'rows') v;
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
