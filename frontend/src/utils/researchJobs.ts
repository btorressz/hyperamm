import { checkResearchAuthority } from './marketRisk';
import { canonicalResearchJson } from './researchFingerprint';

export const operations = {
  run_generalized_paper: 'Generalized PAPER', run_scenario: 'Scenario', optimize: 'Optimization',
  compare_research_configs: 'Vault comparison', compare_scenario_historical: 'Scenario vs historical',
  replay_history: 'Replay', run_portfolio_research: 'Portfolio run',
  analyze_portfolio_research: 'Portfolio analysis', stress_portfolio_research: 'Portfolio stress',
  terminal_portfolio_research: 'Portfolio terminal',
  run_generalized_portfolio: 'Generalized portfolio run',
  stress_generalized_portfolio: 'Generalized portfolio stress',
};
const states = ['PREPARED','RUNNING','COMPLETED','INTERRUPTED','REPLAYABLE','UNVERIFIABLE','CANCELED'];
type Job = {
  job_id: string; operation: keyof typeof operations; state: string; recorded_at: string;
  request_fingerprint: string; revision: number; contract_version: string;
  historical: boolean; read_only: boolean; execution_eligible: boolean; authority: string;
};
export type ResearchJob = Job & {receipt: null | Omit<Job,'state'|'revision'|'recorded_at'|'historical'> & {
  result_fingerprint: string; source_fingerprint: string; catalog_fingerprint: string | null;
  receipt_size_bytes: number; canonical_body_sha256: string; receipt_id: string;
  accepted_at: string; committed_at: string;
}};

export function verify(condition: unknown): asserts condition {
  if (!condition) throw new Error('Unsupported or inconsistent research receipt.');
}
const digest = (value: unknown) => typeof value === 'string' && /^[a-f0-9]{64}$/.test(value);
const timestamp = (v: string) => typeof v === 'string' && /Z$/.test(v) && Number.isFinite(Date.parse(v));

export function checkedJobs(raw: unknown): ResearchJob[] {
  const jobs = (raw as {jobs: ResearchJob[]}).jobs;
  verify(Array.isArray(jobs) && jobs.length <= 10 && new Set(jobs.map(j => j.job_id)).size === jobs.length);
  for (const j of jobs) {
    verify(j.contract_version === 'phase19-research-job-v1' && j.historical === true &&
      j.authority === 'NONE' && j.read_only === true && j.execution_eligible === false &&
      Object.hasOwn(operations, j.operation) && states.includes(j.state) &&
      typeof j.job_id === 'string' && /^[a-f0-9]{32}$/.test(j.job_id) && timestamp(j.recorded_at) &&
      Number.isInteger(j.revision) && j.revision >= 1 && digest(j.request_fingerprint));
    const r = j.receipt;
    if (j.state !== 'COMPLETED') { verify(r === null); continue; }
    verify(r && r.contract_version === 'phase19-research-receipt-v1' && j.revision === 3 &&
      r.job_id === j.job_id && r.operation === j.operation && r.request_fingerprint === j.request_fingerprint &&
      r.authority === 'NONE' && r.read_only === true && r.execution_eligible === false &&
      digest(r.result_fingerprint) && digest(r.source_fingerprint) && digest(r.canonical_body_sha256) &&
      r.receipt_id === r.canonical_body_sha256 && (r.catalog_fingerprint === null || digest(r.catalog_fingerprint)) &&
      Number.isInteger(r.receipt_size_bytes) && r.receipt_size_bytes > 0 && r.receipt_size_bytes <= 33554432 &&
      timestamp(r.accepted_at) && timestamp(r.committed_at) &&
      Date.parse(r.accepted_at) <= Date.parse(r.committed_at) && Date.parse(r.committed_at) <= Date.parse(j.recorded_at));
  }
  return jobs;
}

export function boundResult(job: ResearchJob, raw: unknown) {
  const wire = raw as {job: ResearchJob; result: Record<string,unknown>; request: unknown};
  verify(job.receipt && canonicalResearchJson(wire.job) === canonicalResearchJson(job) &&
    wire.result && typeof wire.result === 'object');
  checkResearchAuthority(wire.result);
  return wire;
}
