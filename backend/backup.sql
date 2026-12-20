-- Run as database owner after upgrade_drift.sql. No credential material or runtime sessions are copied.
create extension if not exists pg_cron;
create schema if not exists aqua_recovery;


create table if not exists aqua_recovery.archive(
 snapshot_id text not null, sample_id int not null, record jsonb not null,
 primary key(snapshot_id,sample_id)
);
create table if not exists aqua_recovery.daily(
 backup_day date primary key, taken_at timestamptz not null,
 payload jsonb not null, checksum text not null, archived_samples int not null
);


-- Keep the payload in one statement so restored records share an MVCC snapshot.
create or replace function aqua_recovery.snapshot_payload() returns jsonb
language sql stable security invoker set search_path='' as $$
 select jsonb_build_object(
   'schema_version',2,
   'imports',coalesce((select jsonb_agg(i order by id) from aqua.imports i),'[]'),
   'observations',coalesce((select jsonb_agg(o order by dataset,station,collected) from aqua.observations o),'[]'),
   'acks',coalesce((select jsonb_agg(a order by sample,parameter,version) from aqua.acks a),'[]'),
   'events',coalesce((select jsonb_agg(e order by id) from aqua.events e),'[]'),
   'drift_runs',coalesce((select jsonb_agg(r order by dataset,version) from aqua.drift_runs r),'[]')
 )
$$;

create or replace function aqua_recovery.capture() returns date
language plpgsql security invoker set search_path='' as $$
declare
 today date := (now() at time zone 'Asia/Kolkata')::date;
 data jsonb;
 archived int;
begin
 perform pg_advisory_xact_lock(823074531);
 -- One immutable copy per pinned source, with a comparison on every run.
 insert into aqua_recovery.archive select * from aqua.snapshot on conflict do nothing;
 select count(*) into archived from aqua_recovery.archive;
 if archived < 16929 or exists(
     select 1 from aqua.snapshot s full join aqua_recovery.archive b using(snapshot_id,sample_id)
     where s.record is distinct from b.record
 ) then raise exception 'Pinned source mismatch'; end if;

 data := aqua_recovery.snapshot_payload();
 if jsonb_array_length(data->'observations') <>
    (select coalesce(sum((v->>'row_count')::int),0) from jsonb_array_elements(data->'imports') v)
 then raise exception 'Observation count mismatch'; end if;
 insert into aqua_recovery.daily values(today,now(),data,
   encode(sha256(convert_to(data::text,'UTF8')),'hex'),archived)
 on conflict(backup_day) do nothing;
 delete from aqua_recovery.daily where backup_day in
    (select backup_day from aqua_recovery.daily order by backup_day desc offset 7);
 return today;
end $$;

select cron.schedule('aquasentinel-daily','30 20 * * *','select aqua_recovery.capture()');
select aqua_recovery.capture();
