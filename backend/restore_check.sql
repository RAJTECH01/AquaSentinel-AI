-- Non-destructive restore drill in temporary tables. Run as owner in one session.
begin;
create temp table restore_manifest on commit drop as
 select * from aqua_recovery.daily order by backup_day desc limit 1;
do $$
begin
 if not exists (select from restore_manifest where checksum=encode(sha256(convert_to(payload::text,'UTF8')),'hex'))
 then raise exception 'Missing or damaged snapshot'; end if;
end $$;
create temp table restored_imports (like aqua.imports including constraints including indexes) on commit drop;
create temp table restored_observations (like aqua.observations including constraints including indexes) on commit drop;
create temp table restored_acks (like aqua.acks including constraints including indexes) on commit drop;
create temp table restored_events (like aqua.events including constraints including indexes) on commit drop;
create temp table restored_snapshot (like aqua.snapshot including constraints including indexes) on commit drop;
insert into restored_imports select t.* from restore_manifest, jsonb_populate_recordset(null::aqua.imports,payload->'imports') t;
insert into restored_observations select t.* from restore_manifest, jsonb_populate_recordset(null::aqua.observations,payload->'observations') t;
insert into restored_acks select t.* from restore_manifest, jsonb_populate_recordset(null::aqua.acks,payload->'acks') t;
insert into restored_events select t.* from restore_manifest, jsonb_populate_recordset(null::aqua.events,payload->'events') t;
insert into restored_snapshot select * from aqua_recovery.archive;
do $$
begin
 if exists(select 1 from restored_imports i full join
   (select dataset,count(*) n from restored_observations group by dataset) o on o.dataset=i.id
   where o.n is distinct from i.row_count)
   or (select count(*) from restored_snapshot)<(select archived_samples from restore_manifest)
 then raise exception 'Restored records mismatch'; end if;
end $$;
select (select count(*) from restored_snapshot) samples,(select count(*) from restored_imports) imports,
 (select count(*) from restored_observations) observations,(select count(*) from restored_acks) acks,
 (select count(*) from restored_events) events;
rollback;
