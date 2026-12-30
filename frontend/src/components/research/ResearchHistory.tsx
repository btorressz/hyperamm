import { useState, type ReactNode } from 'react';
import { useQuery } from '@tanstack/react-query';
import { api } from '../../api/client';
import { boundResult, checkedJobs, operations, verify, type ResearchJob } from '../../utils/researchJobs';
import { researchFingerprint } from '../../utils/researchFingerprint';
import { checkedPaperResult, verifyScopedPaperAdmission } from '../../utils/generalizedPaper';
import { checkedComparison } from '../../utils/researchVault';
import { checkedComparisonResponse } from '../../utils/scenarioReplayComparison';
import { checkedReplayResult, readSegmentArchive, researchPaperDefaults } from '../../utils/replayEvidence';
import { checkedTerminal } from '../../utils/portfolioResearch';
import type { PaperProposal, PaperBinding } from '../../types/generalizedPaper';
import type { HistoricalReplayResult } from '../../types/replay';
import type { TerminalRequest, TerminalResult } from '../../types/portfolioResearch';
import type { ScenarioHistoricalResponse } from '../../types/scenarioReplayComparison';
import type { SimulationResult, OptimizationResult, ResearchComparison } from '../../types';
import { PaperResult } from '../simulation/GeneralizedPaper';
import { SimulationPanel } from '../SimulationPanel';
import { CandidateComparison } from '../simulation/CandidateComparison';
import { ResearchComparisonView } from '../simulation/ResearchComparison';
import { ReplayPerformance } from '../replay/ReplayPerformance';
import { ComparisonMetrics } from '../scenario-replay-comparison/ComparisonMetrics';
import { PortfolioAnalytics } from '../portfolio/PortfolioAnalytics';
import { GeneralizedPortfolioSummary } from '../portfolio/GeneralizedPortfolio';
import { checkedGeneralizedPortfolioResult } from '../../utils/generalizedPortfolio';
import type { GeneralizedPortfolioRunRequest } from '../../types/generalizedPortfolio';
import type { GeneralizedPortfolioStressRequest } from '../../types/generalizedPortfolioStress';
import { checkedGeneralizedPortfolioStress } from '../../utils/generalizedPortfolioStress';
import { GeneralizedStressSummary } from '../portfolio/GeneralizedPortfolioStress';

async function restore(job: ResearchJob, signal: AbortSignal): Promise<ReactNode> {
  const { result, request } = boundResult(job, await api.researchResult(job.job_id, signal));
  const r = job.receipt!;
  const fingerprint = r.result_fingerprint;
  switch (job.operation) {
    case 'run_generalized_paper': {
      const { proposal, expected } = request as {proposal: PaperProposal; expected: PaperBinding};
      const policy = proposal.asset_amm_policy;
      const evidence = checkedPaperResult(result, proposal, expected, policy ? await researchFingerprint(policy) : undefined);
      await verifyScopedPaperAdmission(evidence.admission);
      verify(evidence.result_fingerprint === fingerprint && (expected.catalog_fingerprint ?? null) === r.catalog_fingerprint &&
        expected.metadata_fingerprint === r.source_fingerprint);
      return <PaperResult completed={{evidence, receivedAt: r.accepted_at}} guided={false} />;
    }
    case 'replay_history': {
      const value = result as HistoricalReplayResult;
      // Phase 16 omits implicit baseline settings on the wire.
      const { execution } = value.request;
      const replay = checkedReplayResult(value, {...value.request,
        execution: {...execution, paper: execution.paper ?? researchPaperDefaults()}});
      verify(replay.result_fingerprint === fingerprint && replay.provenance.source_fingerprint === r.source_fingerprint);
      return <><p>{replay.request.market} · {replay.request.dataset_id} · {replay.provenance.source_kind}</p>
        {replay.segments.map(s => <ReplayPerformance key={s.segment_index} segment={s} archive={readSegmentArchive(s)}/>)}</>;
    }
    case 'compare_scenario_historical': {
      const value = result as ScenarioHistoricalResponse;
      const comparison = checkedComparisonResponse(value, value.request);
      verify(comparison.receipt.receipt_fingerprint === fingerprint && comparison.provenance.source_fingerprint === r.source_fingerprint);
      return <ComparisonMetrics receipt={comparison.receipt}/>;
    }
    case 'terminal_portfolio_research': {
      const terminal = checkedTerminal(result as TerminalResult, request as TerminalRequest);
      verify(terminal.evidence_fingerprint === fingerprint && terminal.config_fingerprint === r.source_fingerprint);
      return <PortfolioAnalytics result={terminal}/>;
    }
    case 'run_generalized_portfolio': {
      const completed = await checkedGeneralizedPortfolioResult(result, request as GeneralizedPortfolioRunRequest);
      verify(completed.result_fingerprint === fingerprint && completed.preview.binding.preview_fingerprint === r.source_fingerprint);
      return <GeneralizedPortfolioSummary result={completed} receiptId={r.receipt_id}/>;
    }
    case 'stress_generalized_portfolio': {
      const completed = await checkedGeneralizedPortfolioStress(result, request as GeneralizedPortfolioStressRequest);
      verify(completed.result_fingerprint === fingerprint && completed.preview.binding.preview_fingerprint === r.source_fingerprint);
      return <GeneralizedStressSummary result={completed} receiptId={r.receipt_id}/>;
    }
    case 'run_scenario': {
      const scenario = (result.result ?? result) as SimulationResult;
      verify(scenario.simulated && scenario.vault?.mode === 'PAPER' && scenario.metrics &&
        scenario.dataset_fingerprint === r.source_fingerprint && await researchFingerprint(scenario) === fingerprint);
      return <><p>{scenario.vault.market} · {scenario.scenario} · {scenario.engine_version}</p>
        <SimulationPanel m={scenario.metrics}/></>;
    }
    case 'compare_research_configs': {
      const value = result as ResearchComparison;
      verify(await researchFingerprint(result) === fingerprint && value.baseline_result.dataset_fingerprint === r.source_fingerprint);
      return <ResearchComparisonView data={checkedComparison(value, value.scenario, value.frame_count, value.custom_config_fingerprint)}/>;
    }
    case 'optimize': {
      const opt = result as OptimizationResult;
      verify(opt.simulated && opt.baseline && Array.isArray(opt.ranked_candidates) && await researchFingerprint(opt) === fingerprint);
      return <CandidateComparison result={opt}/>;
    }
    default: {
      const version = { run_portfolio_research: 'phase172-executed-v1', analyze_portfolio_research: 'phase173-analysis-v1',
        stress_portfolio_research: 'phase174-stress-v1' }[job.operation];
      verify(result.contract_version === version && result.simulated === true && result.read_only === true &&
        result.authority === 'NONE' && (result.bundle_fingerprint ?? result.evidence_fingerprint) === fingerprint);
      const {bundle_fingerprint, evidence_fingerprint, ...payload} = result;
      verify(await researchFingerprint(payload) === fingerprint);
      type Bundle = {config_fingerprint: string; markets: Array<{
        market: string; vault: {equity_quote: string; net_pnl_quote: string};
      }>};
      const stress = job.operation === 'stress_portfolio_research';
      const bundle = (stress ? (result.baseline as {execution: Bundle}).execution :
        result.execution ?? result) as Bundle;
      verify(bundle.config_fingerprint === r.source_fingerprint && Array.isArray(bundle.markets) &&
        bundle.markets.length > 0 && bundle.markets.length <= 3);
      return <><h4>{stress ? 'Pre-stress' : 'Completed'} PAPER legs</h4>
        {bundle.markets.map(({market, vault}) => <p key={market}>{market} · Equity {vault.equity_quote} · Net PnL {vault.net_pnl_quote} (quote)</p>)}
        <details><summary>Inspect native portfolio evidence</summary>
        <pre style={{whiteSpace:'pre-wrap', maxHeight:'28rem', overflow:'auto'}}>{JSON.stringify(result, null, 2)}</pre></details></>;
    }
  }
}

// This component never writes to the live selection, draft, advisory or terminal stores.
function Selection({job}: {job: ResearchJob}) {
  const receipt = useQuery({queryKey:['research-receipt',job.job_id,job.revision],
    queryFn: ({signal}) => restore(job,signal), enabled: !!job.receipt, retry:false, gcTime:0,
    refetchOnWindowFocus:false, structuralSharing:false});
  const r = job.receipt;
  if (!r) return <p role="status">{job.state} · No verified result. A new run requires fresh inputs and admission.</p>;
  if (receipt.isError) return <p role="alert">Receipt missing, unsupported or unverifiable. Refresh the job list.</p>;
  if (receipt.isFetching || !receipt.data) return <p role="status">Checking persisted evidence…</p>;
  return <section className="stack" aria-label="Restored research">
    <h3>Historical · Verified persisted receipt</h3>
    <p>Completed <time dateTime={r.committed_at}>{r.committed_at}</time> · Read-only research evidence</p>
    <p>Job <code>{job.job_id}</code> · Authority NONE</p>
    <details><summary>Captured request and source fingerprints</summary>
      <p>Request <code>{job.request_fingerprint}</code></p>
      <p>Source or configuration <code>{r.source_fingerprint}</code></p>
      <p>Result <code>{r.result_fingerprint}</code></p>
    </details>
    {receipt.data}
  </section>;
}

function RecentJobs() {
  const [offset, setOffset] = useState(0);
  const [id,setId] = useState('');
  const query = useQuery({queryKey:['recent-research',offset], gcTime:0, retry:false, refetchOnWindowFocus:false,
    queryFn: async ({signal}) => checkedJobs(await api.researchJobs(offset,signal))});
  const jobs = query.data ?? [];
  const selected = jobs.find(job => job.job_id === id);
  const move = (next: number) => {setId(''); setOffset(next);};
  return <div className="stack">
    <div><button type="button" onClick={() => {setId(''); void query.refetch();}}>Refresh jobs</button>
      {offset > 0 && <button type="button" onClick={() => move(offset-10)}>Newer jobs</button>}
      {jobs.length === 10 && <button type="button" onClick={() => move(offset+10)}>Older jobs</button>}</div>
    {query.isError ? <p role="alert">Local research storage is disabled, unavailable or incompatible.</p> :
     query.isFetching ? <p role="status">Checking recent jobs…</p> :
     !jobs.length ? <p role="status">No stored jobs on this page.</p> : <>
      <label>Research job
        <select style={{width:'100%'}} value={id} onChange={e => setId(e.target.value)}>
          <option value="">Select historical evidence</option>
          {jobs.map(j => <option key={j.job_id} value={j.job_id}>
            {operations[j.operation]} · {j.state} · {j.recorded_at} · {j.job_id.slice(0,8)}
          </option>)}
        </select>
      </label>
      {selected && <Selection key={id} job={selected}/>}
    </>}
  </div>;
}

export function ResearchHistory() {
  const [open, setOpen] = useState(false);
  return <details className="researchInset" style={{minWidth:0, overflowWrap:'anywhere'}}
    onToggle={e => setOpen(e.currentTarget.open)}>
    <summary>Restore previous research</summary>
    {open && <RecentJobs/>}
  </details>;
}
