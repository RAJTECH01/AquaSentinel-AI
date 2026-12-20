-- Add private monitor history and three token-checked operations. Existing ACLs stay intact.
create table if not exists aqua.drift_runs(
  dataset text not null references aqua.imports(id),
  version text not null,
  checked_at timestamptz not null default now(),
  report jsonb not null,
  alert_event bigint references aqua.events(id),
  primary key(dataset,version)
);
alter table aqua.drift_runs enable row level security;

CREATE OR REPLACE FUNCTION aqua.authorized_store(op text, payload jsonb)
 RETURNS jsonb
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO ''
AS $function$
declare
  n int;
  event_id bigint;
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
  when 'drift_pending' then
    select jsonb_agg(t order by reviewed_at,id) into result from (
      select i.id,i.reviewed_at from aqua.imports i
      where i.status='approved' and not exists (
        select 1 from aqua.drift_runs r where r.dataset=i.id and r.version=payload->>'version'
      ) order by i.reviewed_at,i.id limit 2
    ) t;
  when 'drift_run' then
    select jsonb_build_object('report',r.report,'checked_at',r.checked_at,'email',
      case when e.sent_at is not null then 'accepted'
           when e.id is not null then 'queued' else 'not_queued' end) into result
    from aqua.drift_runs r join aqua.imports i on r.dataset=i.id
    left join aqua.events e on e.id=r.alert_event
    where r.dataset=payload->>'id' and i.status='approved'
      and (case when payload ? 'event' then r.alert_event=(payload->>'event')::bigint
                else r.version=payload->>'version' end);
  when 'drift_record' then
    perform 1 from aqua.imports where id=payload->>'id' and status='approved'
      and reviewed_at=(payload->>'reviewed_at')::timestamptz for update;
    if not found then return '{"recorded":false}'::jsonb; end if;
    insert into aqua.drift_runs(dataset,version,report)
      values (payload->>'id',payload->>'version',payload->'report')
      on conflict (dataset,version) do nothing;
    if not found then return '{"recorded":false}'::jsonb; end if;
    if jsonb_array_length(payload->'report'->'high')>0 then
      insert into aqua.events(dataset,kind,samples,exceedances)
        values(payload->>'id','model_drift',(payload->'report'->>'n')::integer,0)
        returning id into event_id;
      update aqua.drift_runs set alert_event=event_id
        where dataset=payload->>'id' and version=payload->>'version';
    end if;
    return '{"recorded":true}'::jsonb;
  when 'mail_counts' then
    select jsonb_build_object('pending',count(*) filter(where sent_at is null and
        (kind<>'model_drift' or exists(select 1 from aqua.imports i where i.id=dataset and i.status='approved'))),
      'sent',count(sent_at),'last_sent',max(sent_at)) into result from aqua.events;
  when 'claim' then
    with batch as (select id from aqua.events where sent_at is null and retry_after<=now()
        and (kind<>'model_drift' or exists(select 1 from aqua.imports i where i.id=dataset and i.status='approved'))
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
end $function$;
