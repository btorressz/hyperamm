const { test } = require('node:test');
const assert = require('node:assert/strict');
const path = require('node:path');
const { checkedJobs, boundResult } = require(path.join(process.env.TERMINAL_TEST_BUILD, 'utils/researchJobs.js'));

const at = '2026-12-01T02:03:04Z';
const base = { job_id: 'a'.repeat(32), operation: 'run_scenario', request_fingerprint: 'b'.repeat(64),
  authority: 'NONE', execution_eligible: false, read_only: true };
const job = { ...base, contract_version: 'phase19-research-job-v1', revision: 3, historical: true,
  recorded_at: at, state: 'COMPLETED', receipt: {
    ...base, contract_version: 'phase19-research-receipt-v1', accepted_at: at, committed_at: at,
    canonical_body_sha256: 'c'.repeat(64), receipt_id: 'c'.repeat(64), receipt_size_bytes: 1234,
    result_fingerprint: 'd'.repeat(64), source_fingerprint: 'e'.repeat(64), catalog_fingerprint: null,
  }};
const check = item => checkedJobs({ jobs: [item] });
test('historical lookup binds the full selected event and receipt', () => {
  assert.deepEqual(check(job), [job]);
  assert.deepEqual(boundResult(job, {job, result:{}}).result, {});
  assert.throws(() => boundResult(job, {job:{...job, revision:4}, result:{}}));
  assert.throws(() => boundResult(job, {job, result:{execution_eligible:true}}));
  assert.throws(() => checkedJobs({jobs:[job,job]}));
});
for (const state of ['PREPARED','RUNNING','INTERRUPTED','REPLAYABLE','CANCELED','UNVERIFIABLE']) {
  test(state + ' cannot carry or retrieve financial results', () => {
    const item = {...job,state,receipt:null};
    assert.deepEqual(check(item),[item]);
    assert.throws(() => check({...job,state}));
    assert.throws(() => boundResult(item, {job:item,result:{}}));
  });
}
for (const [key,value] of Object.entries({authority:'TRADE',execution_eligible:true,read_only:false,
  contract_version:'future', job_id:'../path',operation:'venue', request_fingerprint:'unbound',
  receipt_size_bytes:33554433,canonical_body_sha256:'f'.repeat(64),committed_at:'2025-01-01T00:00:00Z'})) {
  test('reject altered historical pointer ' + key, () => {
    assert.throws(() => check({...job,receipt:{...job.receipt,[key]:value}}));
  });
}
