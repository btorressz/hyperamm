import type { RecoveryReport } from "../components/settings/RecoveryStatus";
import { checkedMarketSummaries, checkedScopedObservations, checkedScopedObservationCohort,
  marketSummariesByteLimit, scopedObservationCohortSize, type MarketSummaryScope } from '../utils/marketSummaries';
import type {PortfolioDraft,Preview,TerminalRequest,TerminalResult} from '../types/portfolioResearch';
import type { GeneralizedPortfolioDraft, GeneralizedPortfolioRunRequest } from '../types/generalizedPortfolio';
import type { GeneralizedPortfolioStressRequest } from '../types/generalizedPortfolioStress';
import { checkedGeneralizedPortfolioStress } from '../utils/generalizedPortfolioStress';
import { checkedGeneralizedPortfolioPreview, checkedGeneralizedPortfolioResult, generalizedPortfolioByteLimit,
  generalizedPortfolioRequestByteLimit, generalizedPortfolioResultByteLimit } from '../utils/generalizedPortfolio';
import type {
  MarketResearchComparisonRequest, MarketResearchComparisonResult,
  StrategyState,
  TerminalHistory,
  TerminalEvents,
  HistoryRange,
  EventCategory,
  AccountingLedgerState,
  PnlBreakdownState,
  VaultSnapshot,
  OptimizationResult,
  SimulationResult,
  StrategyConfig,
  AgentEvent,
  ResearchCatalog, ResearchProposal, ResearchPreviewResponse, ResearchComparison,
  ResearchMarketCatalog, LiveMarketId, LiveMarketStreamStatus, LiveMarketHistory, LiveProviderHealth, LiveStreamSnapshot,
} from "../types";
import type { ReplaySummary, ReplayVaultProvenance, HistoricalReplayRequest, HistoricalReplayResult } from '../types/replay';
import type { AgentName } from '../utils/researchEvidence';
import type { ScenarioHistoricalRequest, ScenarioHistoricalResponse } from '../types/scenarioReplayComparison';
import { checkedComparisonResponse } from '../utils/scenarioReplayComparison';
import type { AdvisoryPaperBinding, AdvisoryRequest, AdvisorySelection } from '../types/advisory';
import { advisoryByteLimit, advisoryFingerprint, checkedAdvisoryResponse } from '../utils/advisory';
import type { DiscoveryPageRequest, MarketUniverseResponse, ScopedMarketPageRequest, ScopedObservationSelection } from '../types/marketUniverse';
import {
  checkedMarketNamespacePage, checkedMarketUniverse, checkedScopedMarketPage, marketUniverseByteLimit,
  marketUniverseHttpStatus, scopedMarketPageByteLimit,
} from '../utils/marketUniverse';
import type { GeneralizedPaperResult, PaperAdmission, PaperBinding, PaperProposal, ScopedPresetRequest } from '../types/generalizedPaper';
import { checkedPaperAdmission, checkedPaperResult, checkedScopedPaperProfile, checkedScopedPreset,
  paperAdmissionHttpStatus, paperResponseByteLimit, scopedPaperProfileByteLimit, scopedPaperSelection,
  verifyScopedPaperAdmission } from '../utils/generalizedPaper';
import { assetPaperReasonText, paperProfileVersion } from '../types/generalizedPaper';
import type { AssetPolicyPreviewRequest } from '../types/assetAmm';
import { assetPreviewByteLimit, checkedAssetPolicyPreview, type AssetPreviewSelection } from '../utils/assetAmm';
import { researchFingerprint } from '../utils/researchFingerprint';
import type { FinancialEvidenceSelection } from '../types/marketRisk';
import { checkedFinancialEvidence } from '../utils/marketRisk';
const API = "/api/v1";
async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const r = await fetch(`${API}${path}`, {
    headers: { "Content-Type": "application/json" },
    ...init,
  });
  if (r.status === 429 && (path.startsWith("/simulation/") || path.startsWith('/research-vault/')))
    throw new Error(
      "Research capacity is busy. Try again after the current simulation or optimization finishes.",
    );
  if (!r.ok) {
    if (path.startsWith('/simulation/') || path.startsWith('/research-vault/')) {
      // Error bodies may come from a proxy or contain private worker details.
      // Classify by HTTP status without parsing or displaying untrusted text.
      const advice = r.status === 413
        ? 'Research payload exceeds its size limit. Reduce the request.'
        : r.status === 422
        ? 'Review the scenario, frame bounds and parameter grid; check Research Vault capital and accounting settings.'
        : r.status === 503
          ? 'Research service unavailable. Retry when coordination is restored.'
          : r.status >= 500
            ? 'Research failed on the server. Retry or inspect backend diagnostics.'
            : 'Retry the research request.';
      throw new Error(`Research request failed (HTTP ${r.status}). ${advice}`);
    }
    const body = await r.json().catch(() => null);
    const detail = body?.detail;
    throw new Error(
      Array.isArray(detail)
        ? detail
            .map(
              (e: { loc: unknown[]; msg: string }) =>
                `${e.loc.slice(1).join(".")}: ${e.msg}`,
            )
            .join("; ")
        : typeof detail === "string"
          ? detail
          : `HTTP ${r.status}`,
    );
  }
  return r.json();
}
// Bound bytes before parsing untrusted research JSON, including chunked bodies.
export async function readHistoricalJson(response:Response, limit=64_000_000):Promise<unknown> {
  const length=response.headers.get('Content-Length');
  if(length && Number(length)>limit){await response.body?.cancel();throw new Error('Historical response exceeds the browser evidence budget.');}
  const reader=response.body?.getReader();
  if(!reader)throw new Error('Historical response is unavailable.');
  const decoder=new TextDecoder('utf-8',{fatal:true});
  let size=0,wire='';
  try{
    for(;;){const {done,value}=await reader.read().catch(()=>{
        throw new Error('Historical backend connection interrupted. The admitted job may still be processing.');
      });if(done)break;
      size+=value.byteLength;
      if(size>limit)throw new Error('Historical response exceeds the browser evidence budget.');
      wire+=decoder.decode(value,{stream:true});
    }
    wire+=decoder.decode();
    return JSON.parse(wire) as unknown;
  }catch(error){
    await reader.cancel().catch(()=>{});
    if(error instanceof SyntaxError || error instanceof TypeError)throw new Error('Historical response is invalid or malformed.');
    throw error;
  }
  finally{reader.releaseLock();}
}
async function discoveryPage(
  resource: 'namespaces' | 'markets', request: DiscoveryPageRequest | ScopedMarketPageRequest, signal?: AbortSignal,
) {
  const query = new URLSearchParams({ page_size: String(request.pageSize) });
  if (request.network) query.set('network', request.network);
  if (request.cursor) query.set('cursor', request.cursor);
  if (request.expectedGenerationId) query.set('expected_generation_id', request.expectedGenerationId);
  if (request.search) query.set('search', request.search);
  if ('dex' in request) {
    if (request.coverage) query.set('coverage', request.coverage);
    else query.set('dex', request.dex);
    if (request.inventoryGenerationId) query.set('inventory_generation_id', request.inventoryGenerationId);
    if (request.exactIdentity) query.set('exact_identity', request.exactIdentity);
    if (request.instrumentType) query.set('instrument_type', request.instrumentType);
    if (request.listing) query.set('listing', request.listing);
    if (request.metadataStatus) query.set('metadata_status', request.metadataStatus);
    if (request.tradingState) query.set('trading_state', request.tradingState);
    if (request.researchPayoff) query.set('research_payoff', request.researchPayoff);
    if (request.lifecycle) query.set('lifecycle', request.lifecycle);
    if (request.sort) query.set('sort', request.sort);
    if (request.direction) query.set('direction', request.direction);
  }
  const response = await fetch(`${API}/market-universe/${resource}?${query}`, {
    method: 'GET', cache: 'no-store', signal,
  });
  if (response.status !== 200) {
    await response.body?.cancel().catch(() => {});
    throw new Error('Scoped market discovery returned an unexpected status.');
  }
  return readHistoricalJson(response, scopedMarketPageByteLimit);
}
async function historicalRequest<T>(path:string,init?:RequestInit,limit=64_000_000):Promise<T> {
  const response=await fetch(API+path,{...init,headers:{'Content-Type':'application/json'},cache:'no-store'});
  if(!response.ok){
    if(response.status===429)throw new Error('Shared research worker busy. Retry after its current job completes; cancelling a browser request does not stop a running job.');
    if(response.status===503)throw new Error('Historical replay vault or research admission unavailable. Configure private local storage in the backend.');
    if(response.status===422){
      const wire=await readHistoricalJson(response,64000).catch(()=>null) as
        {detail?:{issues?:unknown[]; integrity_status?:unknown}}|null;
      switch (wire?.detail?.integrity_status) {
        case 'DATASET_MISSING': throw new Error('Historical dataset is missing from the local vault.');
        case 'MANIFEST_MISSING': throw new Error('Required historical integrity manifest is missing.');
        case 'UNSUPPORTED_VERSION': throw new Error('Historical integrity manifest version is unsupported.');
        case 'UNVERIFIABLE': throw new Error('Historical vault evidence failed local integrity checks.');
      }
      const allowedCodes=['INCOMPLETE_FRAME','COMPONENT_TOO_OLD','SHORT_SEGMENT','NO_VIABLE_FRAMES','FRAME_LIMIT','SEGMENT_LIMIT','IDENTITY_MISMATCH'];
      const allowedFields=['order_book','perp_context','mark_price','oracle_price','funding_rate','open_interest_base','positive_l2_sizes'];
      const issues=Array.isArray(wire?.detail?.issues)?wire.detail.issues.slice(0,8).map(raw=>{
        const i=raw as {code?:unknown;missing_fields?:unknown[]}|null;
        const code=typeof i?.code==='string'&&allowedCodes.includes(i.code)?i.code:'REJECTED';
        const fields=Array.isArray(i?.missing_fields)?i.missing_fields.filter((f):f is string=>typeof f==='string'&&allowedFields.includes(f)).slice(0,7):[];
        return code+(fields.length?' ('+fields.join(', ')+')':'');
      }).join('; '):null;
      throw new Error(issues?'Historical replay rejected: '+issues:'Historical evidence or replay settings rejected (422).');
    }
    throw new Error('Historical research request failed (HTTP '+response.status+').');
  }
  return await readHistoricalJson(response,limit) as T;
}
function livePath(market: LiveMarketId, resource: string) {
  if (!['BTC','ETH','SOL'].includes(market)) throw new Error('Unsupported live market');
  return `/live-markets/${market}/${resource}`;
}
async function portfolioRequest<T>(path:string,body:unknown,signal?:AbortSignal):Promise<T>{
  const response=await fetch(API+'/portfolio-research/'+path,{method:'POST',body:JSON.stringify(body),signal,cache:'no-store',headers:{'Content-Type':'application/json'}});
  if(!response.ok){
    if(response.status===422){
      const wire=await readHistoricalJson(response,4096).catch(()=>null) as {
        detail?:{code?:unknown;market?:unknown;side?:unknown;size_decimals?:unknown};
      }|null;
      const detail=wire?.detail;
      if(detail?.code==='LIQUIDITY_DEPTH_PRECISION' &&
        (detail.market==='BTC'||detail.market==='ETH'||detail.market==='SOL') &&
        (detail.side==='BID'||detail.side==='ASK') && typeof detail.size_decimals==='number' &&
        Number.isInteger(detail.size_decimals) && detail.size_decimals>=0 && detail.size_decimals<=6){
        const places=detail.size_decimals===1?'decimal place':'decimal places';
        throw new Error(`${detail.market} ${detail.side} stressed depth is below market size precision (${detail.size_decimals} ${places}). Increase the depth multiplier for this side.`);
      }
    }
    const guidance:Record<number,string>={429:'Shared research worker busy. Retry after its current job completes.',
      413:'Request or response exceeds the portfolio size limit. Reduce frames or selected markets.',
      422:'Configuration rejected. Check positive allocations, minimum reserve, risk limits, strategy feasibility and combined stress window/workload. Funding needs an observed accrual boundary; concentration needs complete pre-onset positions.',
      503:'Research admission unavailable. Check the local backend and coordination service.',500:'Portfolio research failed. Inspect local backend diagnostics and retry.'};
    throw new Error(`Portfolio request failed (HTTP ${response.status}). ${guidance[response.status]??'Local research API unavailable.'} Browser cancellation does not stop an admitted worker.`);
  }
  return await readHistoricalJson(response,200000) as T;
}
async function generalizedPaperRequest(
  proposal: PaperProposal, expected?: PaperBinding, signal?: AbortSignal,
): Promise<PaperAdmission | GeneralizedPaperResult> {
  const path = expected ? 'run' : 'eligibility';
  const response = await postPaper(path, expected ? { ...proposal, expected } : proposal, signal);
  if (![200, 409, 422, 503].includes(response.status) && !(proposal.scoped_selection && response.status === 429)) {
    await response.body?.cancel().catch(() => {});
    throw new Error(response.status === 429 ? 'The shared PAPER worker is busy. Try again after the current run.' :
      response.status === 413 ? 'The PAPER request exceeds its size limit.' : 'The local PAPER request failed.');
  }
  const wire = await readHistoricalJson(response, paperResponseByteLimit);
  const policyFingerprint = proposal.asset_amm_policy ? await researchFingerprint(proposal.asset_amm_policy) : undefined;
  if (expected && response.ok) {
    const result = checkedPaperResult(wire, proposal, expected, policyFingerprint);
    await verifyScopedPaperAdmission(result.admission);
    const receipt = response.headers.get('X-Paper-Advisory-Receipt');
    return { ...result, advisory_receipt: advisoryFingerprint(receipt) ? receipt : undefined };
  }
  if (response.status === 503 && typeof wire === 'object' && wire !== null && 'detail' in wire) {
    throw new Error('The shared PAPER worker is unavailable.');
  }
  const admission = checkedPaperAdmission(wire, proposal, policyFingerprint);
  if (response.status !== paperAdmissionHttpStatus(admission)) throw new Error('PAPER decision disagrees with its HTTP status.');
  await verifyScopedPaperAdmission(admission);
  return admission;
}

function postPaper(path: string, body: unknown, signal?: AbortSignal) {
  return fetch(`${API}/generalized-paper/${path}`, {
    method: 'POST', cache: 'no-store', signal, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
  });
}

function rejectedPaperDraft(wire: unknown, status: number,
    body: Pick<PaperProposal, 'identity' | 'profile_version' | 'scoped_selection' | 'research_risk' | 'simulated_reference_price'>,
    fallback: string): never {
  if ([409, 422, 429, 503].includes(status) && typeof wire === 'object' && wire !== null && 'reason' in wire) {
    const decision = checkedPaperAdmission(wire, { ...body, scenario: 'QUIET', frames: 40, trace_max_points: 40,
      economics: { model: 'HYPOTHETICAL_LINEAR' } });
    if (decision.status !== 'ELIGIBLE' && decision.profile === null && paperAdmissionHttpStatus(decision) === status)
      throw new Error(assetPaperReasonText[decision.reason] ?? decision.explanation);
  }
  throw new Error(fallback);
}

async function scopedObservationRequest(selections: readonly ScopedObservationSelection[], includeBook: boolean,
  refresh: boolean, signal?: AbortSignal) {
  const response = await fetch(API + '/market-universe/scoped-observations', {
    method: 'POST', cache: 'no-store', signal, headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      network: selections[0].metadata.identity.network, include_book: includeBook, refresh,
      selections: selections.map(({ generation, metadata, metadataFingerprint }) => ({
        dex: metadata.identity.dex, instrument_name: metadata.identity.instrument_name,
        generation_id: generation.generation_id, metadata_fingerprint: metadataFingerprint,
      })),
    }),
  });
  if (!response.ok) {
    await response.body?.cancel().catch(() => {});
    if (response.status === 409) return null;
    if (response.status === 429) throw new Error('Public observation capacity is busy. Try again shortly.');
    throw new Error('Public market evidence is unavailable.');
  }
  const wire = await readHistoricalJson(response, marketSummariesByteLimit * selections.length);
  return includeBook ? checkedScopedObservations(wire, selections[0]) : checkedScopedObservationCohort(wire, selections);
}

export const api = {
  recoveryStatus: async (signal: AbortSignal): Promise<RecoveryReport> => {
    const report = await historicalRequest<RecoveryReport>('/recovery/status', {signal, cache: 'no-store'}, 8192);
    if (report?.contract_version !== "phase194-status-v1" ||
        !report.stores?.research || !report.stores?.historical || !report.stores?.venue || !report.backup) {
      throw new Error("Recovery status contract unavailable.");
    }
    return report;
  },
  researchJobs: (offset: number, signal: AbortSignal) =>
    historicalRequest<unknown>('/research-jobs?limit=10&offset=' + offset, {signal}, 64_000),
  researchResult: (id: string, signal: AbortSignal) =>
    historicalRequest<unknown>('/research-jobs/' + encodeURIComponent(id) + '/result', {signal}, 33_560_000),
  marketSummaries: async (scope: MarketSummaryScope, refresh: boolean, signal?: AbortSignal) => {
    const response = await fetch(API + '/market-universe/market-summaries', {
      method: 'POST', cache: 'no-store', signal, headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        network: scope.network, catalog_fingerprint: scope.catalogFingerprint,
        market_keys: scope.markets.map(market => market.key), refresh,
      }),
    });
    if (!response.ok) {
      await response.body?.cancel().catch(() => {});
      if (response.status === 409) throw new Error('Catalog changed. Refresh discovery.');
      throw new Error('Market observation request failed.');
    }
    return checkedMarketSummaries(await readHistoricalJson(response, marketSummariesByteLimit), scope);
  },
  scopedObservations: (selection: ScopedObservationSelection, refresh: boolean, signal?: AbortSignal) =>
    scopedObservationRequest([selection], true, refresh, signal),
  scopedObservationCohort: (selections: readonly ScopedObservationSelection[], refresh: boolean, signal?: AbortSignal) => {
    if (!selections.length || selections.length > scopedObservationCohortSize || selections.some(row =>
      row.generation.generation_id !== selections[0].generation.generation_id ||
      row.metadata.identity.network !== selections[0].metadata.identity.network ||
      row.metadata.identity.dex !== selections[0].metadata.identity.dex) ||
      new Set(selections.map(row => row.metadata.identity.instrument_name)).size !== selections.length)
      throw new Error('Select a bounded observation page from a single market generation.');
    return scopedObservationRequest(selections, false, refresh, signal);
  },
  scopedPaperProfile: async (selection: ScopedObservationSelection, resolveCollateral: boolean, signal?: AbortSignal) => {
    const body = { identity: selection.metadata.identity, scoped_selection: scopedPaperSelection(selection),
      resolve_collateral: resolveCollateral };
    const response = await postPaper('scoped-profile', body, signal);
    const wire = await readHistoricalJson(response, scopedPaperProfileByteLimit);
    if (response.ok) return checkedScopedPaperProfile(wire, selection);
    return rejectedPaperDraft(wire, response.status, { ...body, profile_version: paperProfileVersion,
      simulated_reference_price: '1' }, 'The selected market evidence could not be prepared.');
  },
  scopedPaperPreset: async (body: ScopedPresetRequest, signal?: AbortSignal) => {
    const response = await postPaper('preset', body, signal);
    const wire = await readHistoricalJson(response, assetPreviewByteLimit);
    if (response.ok) return checkedScopedPreset(wire, body);
    return rejectedPaperDraft(wire, response.status, body, 'The hypothetical preset could not be prepared.');
  },
  assetPolicyPreview: async (body: AssetPolicyPreviewRequest, selection: AssetPreviewSelection, signal?: AbortSignal) => {
    const response = await postPaper('asset-policy/preview', body, signal);
    const wire = await readHistoricalJson(response, assetPreviewByteLimit);
    if (response.status === 200) return checkedAssetPolicyPreview(wire, body, selection);
    return rejectedPaperDraft(wire, response.status, body, 'The asset AMM research draft could not be prepared.');
  },
  paperEligibility: async (proposal: PaperProposal, signal?: AbortSignal): Promise<PaperAdmission> => {
    const evidence = await generalizedPaperRequest(proposal, undefined, signal);
    if (!('status' in evidence)) throw new Error('PAPER eligibility evidence is missing.');
    return evidence;
  },
  runGeneralizedPaper: (proposal: PaperProposal, expected: PaperBinding, signal?: AbortSignal) =>
    generalizedPaperRequest(proposal, expected, signal),
  advisory: async (body: AdvisoryRequest, selection: AdvisorySelection, paper?: AdvisoryPaperBinding, signal?: AbortSignal) => {
    const response = await fetch(API + '/market-universe/advisory', {
      method: 'POST', cache: 'no-store', signal, headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    });
    const evidence = await readHistoricalJson(response, advisoryByteLimit);
    if (!response.ok) {
      const code = (evidence as { detail?: { code?: unknown } } | null)?.detail?.code;
      const guidance: Record<string, string> = {
        WRONG_NETWORK: 'This market belongs to a different discovery network.',
        WRONG_DEX: 'The DEX namespace is unavailable in this catalog.',
        UNKNOWN_MARKET: 'The selected market is unavailable in this catalog.',
        CATALOG_UNAVAILABLE: 'Current discovery metadata is unavailable.',
        CATALOG_STALE: 'Discovery changed or expired. Refresh discovery and select the market again.',
        PAPER_BINDING_MISMATCH: 'The retained PAPER run belongs to a different market.',
        RESEARCH_WORKER_UNAVAILABLE: 'Advisory research is busy or unavailable. Try again.',
        EVIDENCE_EXPIRED: 'Advisory evidence expired during evaluation. Try again.',
        EVIDENCE_BINDING_FAILURE: 'Advisory evidence failed its server binding checks.',
      };
      throw new Error(typeof code === 'string' && Object.hasOwn(guidance, code) ? guidance[code] :
        'The advisory request could not be evaluated. Check the selected research inputs.');
    }
    return checkedAdvisoryResponse(evidence, body, selection, paper);
  },
  marketRiskEvidence: async (selection: FinancialEvidenceSelection, signal?: AbortSignal) => {
    const { network, instrument_type, dex, instrument_name } = selection.metadata.identity;
    const query = new URLSearchParams({ network, instrument_type, dex, instrument_name,
      catalog_fingerprint: selection.catalog_fingerprint });
    const response = await fetch(API + '/market-universe/risk-evidence?' + query, { cache: 'no-store', signal });
    if (!response.ok) {
      await response.body?.cancel().catch(() => {});
      throw new Error(response.status === 409
        ? 'The discovery generation changed. Refresh discovery to inspect current financial evidence.'
        : 'Public collateral and margin evidence is unavailable.');
    }
    return checkedFinancialEvidence(await readHistoricalJson(response, 16_384), selection);
  },
  portfolioPreview:(body:PortfolioDraft,signal?:AbortSignal)=>portfolioRequest<Preview>('preview',body,signal),
  generalizedPortfolioPreview: async (body: GeneralizedPortfolioDraft, signal?: AbortSignal) => {
    const response = await fetch(API + '/portfolio-research/generalized/preview', {
      method: 'POST', body: JSON.stringify(body), signal, cache: 'no-store',
      headers: { 'Content-Type': 'application/json' },
    });
    if (!response.ok) {
      await response.body?.cancel().catch(() => {});
      const guidance: Record<number, string> = {
        403: 'Preview is unavailable during read-only recovery.',
        409: 'Market evidence changed or expired. Refresh the selections.',
        413: 'Preview exceeds its size limit.',
        422: 'Check instrument selections, scenario settings, units and allocations.',
        429: 'Preview capacity is busy. Try again shortly.',
        504: 'Market evidence timed out.',
      };
      throw new Error(guidance[response.status] ?? 'Generalized portfolio preview is unavailable.');
    }
    return checkedGeneralizedPortfolioPreview(await readHistoricalJson(response, generalizedPortfolioByteLimit), body);
  },
  generalizedPortfolioRun: async (request: GeneralizedPortfolioRunRequest, signal?: AbortSignal) => {
    const body = JSON.stringify(request);
    if (new TextEncoder().encode(body).byteLength > generalizedPortfolioRequestByteLimit)
      throw new Error('Bound portfolio run exceeds its request size limit.');
    const response = await fetch(API + '/portfolio-research/generalized/run', {
      method: 'POST', body, signal, cache: 'no-store', headers: { 'Content-Type': 'application/json' },
    });
    if (!response.ok) {
      await response.body?.cancel().catch(() => {});
      const guidance: Record<number, string> = {
        403: 'Portfolio runs are unavailable during read-only recovery.',
        409: 'Market evidence expired or changed. Refresh the selections and validate again.',
        413: 'Portfolio exceeds its execution workload or evidence limit.',
        422: 'Portfolio execution rejected. Check the scenario assumptions, allocations and financial limits.',
        429: 'Shared research worker busy. Try again after the current job finishes.',
        503: 'Portfolio research service is unavailable.',
      };
      throw new Error(guidance[response.status] ?? 'Generalized portfolio execution is unavailable.');
    }
    const result = await checkedGeneralizedPortfolioResult(await readHistoricalJson(response, generalizedPortfolioResultByteLimit), request);
    const jobId = response.headers.get('X-Research-Job-Id');
    return {result, jobId: jobId && /^[0-9a-f]{32}$/.test(jobId) ? jobId : undefined};
  },
  generalizedPortfolioStress: async (request: GeneralizedPortfolioStressRequest, signal?: AbortSignal) => {
    const body = JSON.stringify(request);
    if (new TextEncoder().encode(body).byteLength > generalizedPortfolioRequestByteLimit)
      throw new Error('Bound portfolio stress exceeds its request size limit.');
    const response = await fetch(API + '/portfolio-research/generalized/stress', {
      method: 'POST', body, signal, cache: 'no-store', headers: { 'Content-Type': 'application/json' },
    });
    if (!response.ok) {
      await response.body?.cancel().catch(() => {});
      const guidance: Record<number, string> = {
        403: 'Portfolio stress is unavailable during read-only recovery.',
        409: 'Market evidence expired or changed. Refresh the selections and validate again.',
        413: 'Comparison exceeds its combined workload or evidence limit. Reduce frames or markets.',
        422: 'Check shock targets, timing, magnitudes and modeled financial assumptions.',
        429: 'Shared research worker busy. Try again after the current job finishes.',
        503: 'Portfolio research service is unavailable.',
      };
      throw new Error(guidance[response.status] ?? 'Generalized portfolio stress is unavailable.');
    }
    const result = await checkedGeneralizedPortfolioStress(await readHistoricalJson(response, generalizedPortfolioResultByteLimit), request);
    const jobId = response.headers.get('X-Research-Job-Id');
    return {result, jobId: jobId && /^[0-9a-f]{32}$/.test(jobId) ? jobId : undefined};
  },
  portfolioTerminal:(body:TerminalRequest,signal?:AbortSignal)=>portfolioRequest<TerminalResult>('terminal',body,signal),
  scenarioHistoricalComparison: async(body:ScenarioHistoricalRequest,signal?:AbortSignal):Promise<ScenarioHistoricalResponse> =>
    checkedComparisonResponse(await historicalRequest('/research-comparison/scenario-historical',
      {method:'POST',body:JSON.stringify(body),signal},1_000_000),body),
  historicalReplaySummaries: (signal?:AbortSignal)=>historicalRequest<ReplaySummary[]>('/historical-replay/dataset-summaries',{signal}),
  historicalReplayProvenance: (id:string,signal?:AbortSignal)=>historicalRequest<ReplayVaultProvenance>('/historical-replay/provenance?dataset_id='+encodeURIComponent(id),{signal},16384),
  historicalReplayRun: (body:HistoricalReplayRequest,signal?:AbortSignal)=>historicalRequest<HistoricalReplayResult>('/historical-replay/run',{method:'POST',body:JSON.stringify(body),signal}),
  compareMarketResearch: (body: MarketResearchComparisonRequest, signal?: AbortSignal) =>
    request<MarketResearchComparisonResult>('/research-market-comparison/compare', {method:'POST', body:JSON.stringify(body), signal, cache:'no-store'}),
  liveStreamStatus: (market: LiveMarketId, signal?: AbortSignal) =>
    request<LiveMarketStreamStatus>(livePath(market,'stream-status'), {signal,cache:'no-store'}),
  liveStreamSnapshot: (market: LiveMarketId, signal?: AbortSignal) =>
    request<LiveStreamSnapshot>(livePath(market,'stream-snapshot'), {signal,cache:'no-store'}),
  liveMarketHistory: (market: LiveMarketId, limit = 100, signal?: AbortSignal) => {
    if (!Number.isSafeInteger(limit) || limit < 1 || limit > 1000) throw new Error('History limit must be 1–1000');
    return request<LiveMarketHistory>(livePath(market,`history?limit=${limit}`), {signal,cache:'no-store'});
  },
  liveProviderHealth: (market: LiveMarketId, signal?: AbortSignal) =>
    request<LiveProviderHealth>(livePath(market,'references'), {signal,cache:'no-store'}),
  marketUniverse: async (signal?: AbortSignal): Promise<MarketUniverseResponse> => {
    const response = await fetch(API + '/market-universe', {method: 'GET', signal, cache: 'no-store'});
    if (![200, 429, 503, 504].includes(response.status)) {
      await response.body?.cancel().catch(() => {});
      throw new Error('Market universe endpoint returned an unexpected status.');
    }
    const wire = await readHistoricalJson(response, marketUniverseByteLimit).catch(() => {
      throw new Error('Market universe response could not be read within its evidence budget.');
    });
    const result = checkedMarketUniverse(wire);
    if (response.status !== marketUniverseHttpStatus(result)) {
      throw new Error('Market universe response disagrees with its HTTP status.');
    }
    return result;
  },
  marketNamespaces: async (request: DiscoveryPageRequest, signal?: AbortSignal) =>
    checkedMarketNamespacePage(await discoveryPage('namespaces', request, signal), request),
  scopedMarkets: async (request: ScopedMarketPageRequest, signal?: AbortSignal) =>
    checkedScopedMarketPage(await discoveryPage('markets', request, signal), request),
  researchMarkets: (signal?: AbortSignal) => request<ResearchMarketCatalog>('/research-markets', {signal}),
  researchPresets: (signal?: AbortSignal) => request<ResearchCatalog>('/research-vault/presets', {signal}),
  researchPreview: (body: ResearchProposal, signal?: AbortSignal) => request<ResearchPreviewResponse>('/research-vault/preview',
    {method: 'POST', body: JSON.stringify(body), signal}),
  compareResearch: (body: unknown) => request<ResearchComparison>('/research-vault/compare',
    {method: 'POST', body: JSON.stringify(body)}),
  terminalHistory: (range: HistoryRange = "session", limit = 600, signal?: AbortSignal) =>
    request<TerminalHistory>(`/terminal/history?range=${range}&limit=${limit}`, { signal }),
  terminalEvents: (category?: EventCategory, limit = 100, signal?: AbortSignal) =>
    request<TerminalEvents>(
      `/terminal/events?limit=${limit}${category ? "&category=" + category : ""}`,
      { signal },
    ),
  health: () =>
    request<{
      status: string;
      app: string;
      stale: boolean;
      mode: string;
      simulated: boolean;
      recovery_read_only?: boolean;
    }>("/health"),
  vault: () => request<VaultSnapshot>("/vault"),
  accountingPnl: () => request<PnlBreakdownState>("/accounting/pnl"),
  accountingLedger: (limit = 100, signal?: AbortSignal) =>
    request<AccountingLedgerState>(`/accounting/ledger?limit=${limit}`, { signal }),
  accountingEvents: () => request("/accounting/events"),
  marketAdaptation: () => request("/market-adaptation"),
  perpContext: () => request("/perp-context"),
  references: () => request("/references"),
  referenceObservations: () => request<{
    market: string; authority: "NONE";
    observations: Array<{
      provider: string; symbol: string; role: string; authority: string;
      price: string | null; source_timestamp: string | null; age_ms: number;
      healthy: boolean; stale: boolean; status: string; error: string | null;
      deviations_bps: Record<string, string | null>;
    }>;
  }>("/references/observations"),
  agents: () => request("/agents"),
  agentEvents: (agent?: AgentName, limit = 100, signal?: AbortSignal) =>
    request<AgentEvent[]>(`/agents/events?limit=${Math.min(250, Math.max(1, limit))}${agent ? '&agent=' + encodeURIComponent(agent) : ''}`, { signal }),
  riskEvidence: () => request("/risk/evidence"),
  riskEvents: () => request("/risk/events"),
  riskAuthorization: () => request("/risk/authorization"),
  simulationScenarios: () =>
    request<{
      simulated: boolean;
      scenarios: Array<{ name: string; description: string }>;
    }>("/simulation/scenarios"),
  runSimulation: (body: unknown) =>
    request<SimulationResult>("/simulation/run", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  optimizeSimulation: (body: unknown) =>
    request<OptimizationResult>("/simulation/optimize", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  updateStrategy: (config: StrategyConfig) =>
    request<StrategyState>("/strategy", {
      method: "PUT",
      body: JSON.stringify(config),
    }),
  start: () => request("/strategy/start", { method: "POST" }),
  stop: () => request("/strategy/stop", { method: "POST" }),
  kill: () => request("/risk/kill", { method: "POST" }),
  resume: () => request("/risk/resume", { method: "POST" }),
};
