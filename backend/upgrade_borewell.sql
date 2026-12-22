-- Apply separately after the existing AquaSentinel schema. No changes to existing RPCs.
begin;
create table if not exists aqua.borewells (
  id uuid primary key, content jsonb not null, created_at timestamptz not null default now()
);
create table if not exists aqua.borewell_reports (
  id uuid primary key, borewell_id uuid not null references aqua.borewells(id),
  sampled_at date not null, content jsonb not null,
  unique(borewell_id, sampled_at)
);
revoke all on aqua.borewells, aqua.borewell_reports from public, anon, authenticated;
alter table aqua.borewells enable row level security;
alter table aqua.borewell_reports enable row level security;
create or replace function public.aqua_borewell_store(op text, payload jsonb)
returns jsonb language plpgsql security definer set search_path='' as $$
declare result jsonb; item jsonb;
begin
  if not exists(select 1 from aqua.access_key where hash=encode(sha256(convert_to(
      current_setting('request.headers',true)::jsonb->>'x-aqua-token','UTF8')),'hex')) then
    raise insufficient_privilege;
  end if;
  case op
  when 'sources' then
    select coalesce(jsonb_agg(content order by created_at desc),'[]'::jsonb) into result from aqua.borewells;
  when 'source_add' then
    item := payload->'source';
    if coalesce(length(trim(item->>'name')),0) not between 1 and 80
      or coalesce(length(trim(item->>'location')),0) not between 1 and 160 then
      raise exception 'Invalid source';
    end if;
    insert into aqua.borewells(id,content) values((item->>'id')::uuid,item);
    result := item;
  when 'history' then
    select coalesce(jsonb_agg(content order by sampled_at desc),'[]'::jsonb) into result
      from aqua.borewell_reports where borewell_id=(payload->>'borewell_id')::uuid;
  when 'report_add' then
    item := payload->'report';
    if not exists(select 1 from aqua.borewells where id=(item->>'borewell_id')::uuid) then
      return '{"error":"source_not_found"}'::jsonb;
    end if;
    if item->'reviewed' is distinct from 'true'::jsonb
      or jsonb_typeof(item->'observations') is distinct from 'object'
      or (item->>'sampled_at')::date > current_date
      or length(item::text)>20000 then raise exception 'Invalid report'; end if;
    insert into aqua.borewell_reports values((item->>'id')::uuid,(item->>'borewell_id')::uuid,
      (item->>'sampled_at')::date,item) on conflict(borewell_id,sampled_at) do nothing;
    if not found then return '{"error":"duplicate_date"}'::jsonb; end if;
    result := item;
  else raise exception 'Unknown operation';
  end case;
  return result;
end $$;
revoke all on function public.aqua_borewell_store(text,jsonb) from public,anon,authenticated;
grant execute on function public.aqua_borewell_store(text,jsonb) to anon;
comment on function public.aqua_borewell_store(text,jsonb) is 'Server-only private report operations; every call requires the existing x-aqua-token. Never expose token to browser.';
commit;
