// Optional migration test: PGLITE_MODULE may point to a local @electric-sql/pglite installation.
const { PGlite } = require(process.env.PGLITE_MODULE || '@electric-sql/pglite');
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
(async () => {
  const db = new PGlite();
  try {
    await db.exec(`create role anon; create role authenticated; create schema aqua;
      create table aqua.access_key(hash text primary key);
      insert into aqua.access_key values(encode(sha256(convert_to('fixture-token','UTF8')),'hex'));`);
    const migration = fs.readFileSync(path.join(__dirname, 'upgrade_borewell.sql'), 'utf8');
    await db.exec(migration); await db.exec(migration);
    await db.exec('set role anon');
    await assert.rejects(db.query("select public.aqua_borewell_store('sources','{}')"));
    await assert.rejects(db.query('select * from aqua.borewells'));
    await db.query("select set_config('request.headers',$1,false)", [JSON.stringify({'x-aqua-token':'fixture-token'})]);
    const call = async (op, payload) => (await db.query('select public.aqua_borewell_store($1,$2) result', [op, JSON.stringify(payload)])).rows[0].result;
    const id='00000000-0000-4000-8000-000000000001';
    const source={id,name:'Fixture',location:'Synthetic'};
    assert.deepEqual(await call('source_add',{source}),source);
    assert.equal((await call('sources',{})).length,1);
    const report={id:'00000000-0000-4000-8000-000000000002',borewell_id:id,sampled_at:'2024-01-01',reviewed:true,observations:{NO3:{value:55,unit:'mg/L'}}};
    assert.deepEqual(await call('report_add',{report}),report);
    assert.equal((await call('report_add',{report})).error,'duplicate_date');
    assert.equal((await call('history',{borewell_id:id})).length,1);
    assert.equal((await call('history',{borewell_id:'00000000-0000-4000-8000-000000000003'})).length,0);
    await db.query("select set_config('request.headers',$1,false)", [JSON.stringify({'x-aqua-token':'wrong'})]);
    await assert.rejects(call('sources',{}));
    console.log('Private report SQL passed: rerun, authorization, table isolation, persistence and duplicate dates');
  } finally { await db.close(); }
})().catch(e=>{console.error(e);process.exitCode=1;});
