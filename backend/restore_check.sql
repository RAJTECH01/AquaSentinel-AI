-- Non-destructive restore drill in temporary tables. Run as owner in one session.
-- Uncomment SET LOCAL after BEGIN to test a new payload before the next daily run.
begin;
-- set local aqua_recovery.restore_source = 'current';
create temp table restore_manifest on commit drop as
 with mode as (
   select coalesce(current_setting('aqua_recovery.restore_source',true),'latest') as source
 ), current_payload as (
   select aqua_recovery.snapshot_payload() as payload from mode where source='current'
 )
 select * from (
   select backup_day,taken_at,payload,checksum,archived_samples
   from aqua_recovery.daily cross join mode where source='latest'
   order by backup_day desc limit 1
 ) latest
 union all
 select (now() at time zone 'Asia/Kolkata')::date,now(),payload,
        encode(sha256(convert_to(payload::text,'UTF8')),'hex'),
        (select count(*)::int from aqua.snapshot)
 from current_payload;
do $$
begin
 if not exists (select from restore_manifest where checksum=encode(sha256(convert_to(payload::text,'UTF8')),'hex'))
 then raise exception 'Missing or damaged snapshot'; end if;
 if exists (select from restore_manifest where coalesce(payload->>'schema_version','1') not in ('1','2')
     or ((payload->>'schema_version'='2') and jsonb_typeof(payload->'drift_runs') is distinct from 'array'))
 then raise exception 'Unsupported or incomplete snapshot format'; end if;
end $$;
create temp table restored_imports (like aqua.imports including constraints including indexes) on commit drop;
create temp table restored_observations (like aqua.observations including constraints including indexes) on commit drop;
create temp table restored_acks (like aqua.acks including constraints including indexes) on commit drop;
create temp table restored_events (like aqua.events including constraints including indexes) on commit drop;
create temp table restored_drift_runs (like aqua.drift_runs including constraints including indexes) on commit drop;
create temp table restored_snapshot (like aqua.snapshot including constraints including indexes) on commit drop;
insert into restored_imports select t.* from restore_manifest, jsonb_populate_recordset(null::aqua.imports,payload->'imports') t;
insert into restored_observations select t.* from restore_manifest, jsonb_populate_recordset(null::aqua.observations,payload->'observations') t;
insert into restored_acks select t.* from restore_manifest, jsonb_populate_recordset(null::aqua.acks,payload->'acks') t;
insert into restored_events select t.* from restore_manifest, jsonb_populate_recordset(null::aqua.events,payload->'events') t;
insert into restored_drift_runs select t.* from restore_manifest,
 jsonb_populate_recordset(null::aqua.drift_runs,coalesce(payload->'drift_runs','[]'::jsonb)) t;
insert into restored_snapshot select * from aqua_recovery.archive;
do $$
begin
 if exists(select 1 from restored_imports i full join
   (select dataset,count(*) n from restored_observations group by dataset) o on o.dataset=i.id
   where o.n is distinct from i.row_count)
   or (select count(*) from restored_snapshot)<(select archived_samples from restore_manifest)
 then raise exception 'Restored records mismatch'; end if;
 if exists (
   select 1 from restored_drift_runs r
   left join restored_imports i on i.id=r.dataset
   left join restored_events e on e.id=r.alert_event
   where i.id is null or (r.alert_event is not null and
     (e.id is null or e.dataset is distinct from r.dataset or e.kind is distinct from 'model_drift'))
 ) then raise exception 'Drift report has a missing or mismatched alert link'; end if;
 if exists (select from restore_manifest where payload->>'schema_version'='2') and exists (
   select 1 from restored_events e where e.kind='model_drift'
   and not exists (select 1 from restored_drift_runs r where r.alert_event=e.id)
 ) then raise exception 'Drift email without its report'; end if;
end $$;
select (select count(*) from restored_snapshot) samples,(select count(*) from restored_imports) imports,
 (select count(*) from restored_observations) observations,(select count(*) from restored_acks) acks,
 (select count(*) from restored_events) events,
 (select payload ? 'drift_runs' from restore_manifest) drift_included,
 (select count(*) from restored_drift_runs) drift_runs,
 (select count(*) from restored_drift_runs where alert_event is not null) drift_alert_links;
rollback;
