import type { GeneralizedPortfolioDraft, GeneralizedPortfolioPreview } from '../types/generalizedPortfolio';
import type { GeneralizedPortfolioStressResult, PortfolioStressArm } from '../types/generalizedPortfolioStress';
import { marketUniverseKey, marketUniverseTimestamp } from './marketUniverse';
import { exactDecimal } from './orderView';
import { canonicalResearchJson } from './researchFingerprint';

export const portfolioWorkloadLimits = {
  run: {frames: 960, levels: 24000, trace: 480}, stress: {frames: 480, levels: 8000, trace: 480},
} as const;
export function portfolioWorkload(draft: GeneralizedPortfolioDraft, stress = false) {
  const arms = stress ? 2 : 1, frames = draft.clock.frame_count, limits = portfolioWorkloadLimits[stress ? 'stress' : 'run'];
  const rows = draft.legs;
  const used = {
    frames: arms * frames * rows.length,
    levels: arms * frames * rows.reduce((n, leg) => n + 2 * (leg.assumptions.controls.levels_per_side + (leg.assumptions.book_levels_per_side ?? 5)), 0),
    trace: arms * rows.reduce((n, leg) => n + (leg.assumptions.trace_max_points ?? 0), 0),
  };
  const valid = Number.isInteger(frames) && frames >= 2 && frames <= 120 && rows.length >= 1 && rows.length <= 8 &&
    rows.every(leg => Number.isInteger(leg.assumptions.controls.levels_per_side) && leg.assumptions.controls.levels_per_side > 0 &&
      leg.assumptions.controls.levels_per_side <= 50 &&
      2 * frames * leg.assumptions.controls.levels_per_side <= 1000 &&
      Number.isInteger(leg.assumptions.book_levels_per_side ?? 5) && (leg.assumptions.book_levels_per_side ?? 5) >= 1 &&
      (leg.assumptions.book_levels_per_side ?? 5) <= 5 &&
      Number.isInteger(leg.assumptions.trace_max_points ?? 0) && (leg.assumptions.trace_max_points ?? 0) >= 0 &&
      (leg.assumptions.trace_max_points ?? 0) <= frames) &&
    Object.keys(used).every(key => used[key as keyof typeof used] <= limits[key as keyof typeof limits]);
  return {used, limits, valid};
}

type Exact = { n: bigint; s: number };
const zero: Exact = {n: 0n, s: 0};
function exact(value: unknown): Exact {
  if (typeof value !== 'string' || value.length > 160) throw new Error('Invalid portfolio decimal.');
  const plain = exactDecimal(value);
  if (!/^[+-]?\d+(?:\.\d+)?$/.test(plain) || plain.length > 160) throw new Error('Invalid portfolio decimal.');
  const [whole, fraction = ''] = plain.split('.');
  return {n: BigInt(whole + fraction), s: fraction.length};
}
const align = (a: Exact, s: number) => a.n * 10n ** BigInt(s - a.s);
const add = (a: Exact,b: Exact): Exact => { const s = Math.max(a.s,b.s); return {n:align(a,s)+align(b,s),s}; };
const neg = (a: Exact): Exact => ({n:-a.n,s:a.s});
const mul = (a: Exact,b: Exact): Exact => ({n:a.n*b.n,s:a.s+b.s});
const cmp = (a: Exact,b: Exact) => { const n=add(a,neg(b)).n; return n<0n?-1:n>0n?1:0; };
const sum = (a: Exact[]) => a.reduce(add,zero);
const same = (a: unknown,b: unknown) => canonicalResearchJson(a) === canonicalResearchJson(b);
const obj = (v: unknown): Record<string,unknown> => {
  if (!v || typeof v !== 'object' || Array.isArray(v)) throw new Error('Invalid portfolio frame evidence.');
  return v as Record<string,unknown>;
};
function list(v: unknown): unknown[] {
  if (!Array.isArray(v)) throw new Error('Invalid portfolio frame evidence.');
  return v;
}
export function exactComparison(a: string,b: string,difference: string) {
  return cmp(add(exact(b),neg(exact(a))),exact(difference))===0;
}
export function exactPositive(value: string) { try { return cmp(exact(value),zero)>0; } catch { return false; } }
function formatExact(v:Exact){
  const negative=v.n<0n, digits=(negative?-v.n:v.n).toString().padStart(v.s+1,'0');
  return (negative?'-':'')+(v.s?digits.slice(0,-v.s)+'.'+digits.slice(-v.s):digits);
}
export function exactSum(values: string[]) { return formatExact(sum(values.map(exact))); }
export function exactAtMost(a: string,b: string) { try { return cmp(exact(a),exact(b))<=0; } catch { return false; } }

export interface PortfolioRiskObservation {
  sequence: number;
  timestamp: string;
  breaches: string[];
  unavailable: string[];
  restrictions: number;
  localHalts: number;
  partitionEquity: Record<string,string>;
}

/** Display projection of accepted end-of-frame evidence, never an admission decision. */
export function portfolioRiskHistory(preview: GeneralizedPortfolioPreview, frames: unknown[]): PortfolioRiskObservation[] {
  const config=preview.config, ids=config.legs.map(x=>marketUniverseKey(x.identity));
  if (frames.length!==config.clock.frame_count || frames.length>120) throw new Error('Incomplete modeled portfolio clock.');
  const start=marketUniverseTimestamp(config.clock.start_at), interval=BigInt(config.clock.interval_seconds ?? 1)*1_000_000n;
  const partitions=new Map(config.partitions.map(x=>[x.partition_id,x]));
  const allocations=config.allocations;
  const limits=config.risk_limits;
  return frames.map((raw,index)=>{
    const frame=obj(raw), sequence=index+1, timestamp=frame.timestamp;
    if (typeof timestamp!=='string' || frame.sequence!==sequence ||
        marketUniverseTimestamp(timestamp)!==start+BigInt(index)*interval) throw new Error('Invalid modeled portfolio timestamp.');
    const legs=list(frame.legs).map(obj), parts=list(frame.partitions).map(obj);
    if (legs.length!==ids.length || parts.length!==partitions.size ||
        legs.some((leg,i)=>leg.market_key!==ids[i])) throw new Error('Invalid portfolio frame cohort.');
    const breaches:string[]=[], unavailable:string[]=[], partitionEquity:Record<string,string>=Object.create(null);
    const threshold=(label:string,value:Exact|null,limit:Exact|undefined)=>{
      if (limit===undefined) return;
      if (value===null) unavailable.push(label);
      else if (cmp(value,limit)>0) breaches.push(label);
    };
    const seen=new Set<string>();
    for(const part of parts){
      const id=part.partition_id;
      if(typeof id!=='string'||seen.has(id)||!partitions.has(id)||!same(part.unit,partitions.get(id)!.unit))
        throw new Error('Invalid portfolio partition evidence.');
      seen.add(id);
      exact(part.equity); partitionEquity[id]=part.equity as string;
      if(cmp(exact(part.encumbrance_deficit),zero)>0) breaches.push('ENCUMBRANCE_DEFICIT:'+id);
      if(cmp(exact(part.reservation_deficit),zero)>0) breaches.push('RESERVATION_DEFICIT:'+id);
      const spendable=exact(part.spendable_capital), used=sum([part.used_capital,part.reserved_quote_capital,part.reserved_margin].map(exact));
      if(limits?.max_capital_utilization){
        if(cmp(spendable,zero)<=0 && cmp(used,zero)>0) unavailable.push('CAPITAL_UTILIZATION:'+id);
        else threshold('CAPITAL_UTILIZATION:'+id,used,mul(spendable,exact(limits.max_capital_utilization)));
      }
    }
    const gross:(Exact|null)[]=[], available:(Exact|null)[]=[];
    let restrictions=0,localHalts=0;
    for(const [i,leg] of legs.entries()){
      const ending=obj(leg.ending), a=allocations[i];
      if(cmp(exact(ending.equity),zero)<0) breaches.push('NEGATIVE_EQUITY:'+ids[i]);
      if(leg.local_risk_state==='HALT') localHalts++;
      restrictions+=list(leg.decisions).map(obj).filter(row=>typeof row.reason==='string').length;
      const reporting=config.reporting;
      const value=reportingRate(reporting,a.unit,timestamp);
      gross.push(value?mul(exact(ending.worst_case_gross_exposure),value):null);
      available.push(value?mul(exact(ending.spendable_capital),value):null);
      if(limits?.max_leg_gross_exposure) threshold('LEG_GROSS_EXPOSURE:'+ids[i],gross[i],exact(limits.max_leg_gross_exposure));
    }
    const all=gross.every(x=>x!==null)&&available.every(x=>x!==null);
    const total=all?sum(gross as Exact[]):null, capital=all?sum(available as Exact[]):null;
    if(limits?.max_portfolio_gross_exposure) threshold('PORTFOLIO_GROSS_EXPOSURE',total,exact(limits.max_portfolio_gross_exposure));
    if(limits?.max_market_exposure_fraction) for(const [i,key] of ids.entries())
      threshold('MARKET_EXPOSURE_TO_SPENDABLE:'+key,capital&&cmp(capital,zero)>0?gross[i]:null,
        capital?mul(capital,exact(limits.max_market_exposure_fraction)):zero);
    if(limits?.max_dex_exposure_fraction) for(const dex of new Set(config.legs.map(x=>x.identity.dex)))
      threshold('DEX_EXPOSURE_TO_SPENDABLE:'+dex,capital&&cmp(capital,zero)>0?
        sum((gross as Exact[]).filter((_,i)=>config.legs[i].identity.dex===dex)):null,
        capital?mul(capital,exact(limits.max_dex_exposure_fraction)):zero);
    return {sequence,timestamp,breaches,unavailable,restrictions,localHalts,partitionEquity};
  });
}

function reportingRate(reporting: GeneralizedPortfolioDraft['reporting'],
  unit: GeneralizedPortfolioDraft['partitions'][number]['unit'], timestamp: string): Exact | null {
  if (!reporting) return null;
  if (same(unit, reporting.reporting_unit)) return exact('1');
  const at = marketUniverseTimestamp(timestamp);
  const rate = reporting.conversions?.find(row => same(row.source_unit, unit) &&
    same(row.target_unit, reporting.reporting_unit) && marketUniverseTimestamp(row.valuation_at) === at);
  return rate ? exact(rate.target_units_per_source_unit) : null;
}

/** Comparable display series only when every partition has an explicit applicable valuation. */
export function reportingEquity(preview:GeneralizedPortfolioPreview,row:PortfolioRiskObservation):string|null{
  const reporting=preview.config.reporting;
  if(!reporting)return null;
  const values:Exact[]=[];
  for(const part of preview.config.partitions){
    const balance=row.partitionEquity[part.partition_id];
    if(balance===undefined)return null;
    const rate=reportingRate(reporting,part.unit,row.timestamp);
    if(!rate)return null;
    values.push(mul(exact(balance),rate));
  }
  return formatExact(sum(values));
}
export function summarizeObservedRisk(rows: PortfolioRiskObservation[]) {
  const last=rows.at(-1), current=new Set(last?.breaches??[]);
  const events=[...new Set(rows.flatMap(row=>row.breaches))].map(reason=>{
    const occurrences=rows.filter(row=>row.breaches.includes(reason));
    return {reason,first:occurrences[0].sequence,last:occurrences.at(-1)!.sequence,frames:occurrences.length,
      recovered:!current.has(reason) && !last?.unavailable.includes(reason)};
  });
  return {events, worst:events.length?'KNOWN BREACH':rows.some(row=>row.unavailable.length)?'INCOMPLETE EVIDENCE':'NO RECORDED BREACH',
    localHalts:rows.reduce((n,row)=>n+row.localHalts,0), restrictions:rows.reduce((n,row)=>n+row.restrictions,0)};
}

export function validateStressPresentation(result: GeneralizedPortfolioStressResult) {
  const {preview,baseline,stressed,agents,comparison}=result;
  const config=preview.config;
  const expectedUnit=config.reporting?.reporting_unit??null;
  for(const [arm,supervision] of [[baseline,agents.baseline],[stressed,agents.stressed]] as const){
    if(!same(arm.finance.reporting_unit,expectedUnit)) throw new Error('Inconsistent stress reporting unit.');
    const risk=arm.finance.risk;
    if(!['NORMAL','WARN','REDUCE','HALT','BLOCKED'].includes(risk?.decision)||
        !Array.isArray(risk.known_breaches)||!risk.known_breaches.every(reason=>typeof reason==='string'))
      throw new Error('Invalid closing stress risk evidence.');
    const frames=portfolioRiskHistory(preview,arm.execution.frames);
    const frameTimes=new Map(frames.map(frame=>[marketUniverseTimestamp(frame.timestamp),frame.sequence]));
    let previousSequence=0;
    const collateralHistory=arm.finance.collateral_valuation_history;
    if(!Array.isArray(collateralHistory)||collateralHistory.length>frames.length)
      throw new Error('Invalid collateral valuation history.');
    for(const row of collateralHistory){
      const sequence=frameTimes.get(marketUniverseTimestamp(row?.timestamp));
      if(sequence===undefined||sequence<=previousSequence) throw new Error('Invalid collateral valuation timestamp.');
      previousSequence=sequence;
      const {unshocked_rate_equity:before,stressed_rate_equity:after,valuation_effect:difference}=row;
      if(before===null||after===null){
        if(before!==null) exact(before);
        if(after!==null) exact(after);
        if(difference!==null) throw new Error('Incomplete collateral valuation cannot have a difference.');
      }else if(difference===null||!exactComparison(before,after,difference)){
        throw new Error('Invalid collateral valuation difference.');
      }
    }
    const table=arm.execution.supervisor_recommendations;
    if(!Array.isArray(table)) throw new Error('Missing supervisor evidence.');
    arm.finance.markets.forEach((row,i)=>{
      if(!same(row.unit,config.allocations[i].unit)||row.partition_id!==config.allocations[i].partition_id)
        throw new Error('Inconsistent stress market partition.');
    });
    supervision.forEach((row, legIndex)=>{
      const indices=row.latest_recommendation_indices;
      const roles=['REGIME','TOXIC_FLOW','EXECUTION_QUALITY','LIQUIDITY_QUALITY','PERP_CROWDING'];
      const witnesses=arm.execution.frames.map(raw=>{
        const frame=obj(raw),leg=obj(list(frame.legs)[legIndex]);
        return {frame,leg,witness:leg.authorization_witness};
      });
      const latest=witnesses.reverse().find(({witness})=>witness!=null);
      const binding=latest?obj(obj(latest.witness).agent_material).recommendation_indices:[];
      if(!same(row.roles.map(role=>role.role),roles)||!same(indices,binding)||
          row.latest_recommendation_sequence!==(latest?.frame.sequence??null)||
          row.latest_recommendation_timestamp!==(latest?.frame.timestamp??null)||
          row.latest_authority_fingerprint!==(latest?.leg.agent_fingerprint??null))
        throw new Error('Invalid supervisor recommendation binding.');
      if(!Array.isArray(indices)|| (row.latest_recommendation_sequence===null?indices.length!==0:indices.length!==5)||
          indices.some((index,i)=>!Number.isInteger(index)||index<0||index>=table.length||
            table[index].agent!==roles[i])) throw new Error('Invalid supervisor recommendation index.');
    });
  }
  if(new Set(comparison.map(row=>row.metric)).size!==comparison.length) throw new Error('Duplicate stress comparison metric.');
  const riskMetrics=['capital_utilization','maximum_market_concentration','maximum_dex_concentration','maximum_collateral_concentration','max_drawdown_fraction'];
  const countMetrics=['orders','fills','local_restricted_frames','portfolio_restricted_quotes'];
  // Contract v1 names are fixed. An omitted value remains explicit inside both arms.
  const closing=['equity','net_pnl','initial_capital','allocated_capital','unallocated_reserve','used_capital',
    'reserved_quote_capital','reserved_margin','available_headroom','encumbrance_deficit','reservation_deficit',
    'realized_pnl','unrealized_pnl','native_reconciliation_residual','net_funding','total_fees','gross_exposure',
    'signed_notional','opening_equity','collateral_valuation_effect','opening_to_closing_initial_capital_revaluation',
    'initial_margin','maintenance_margin','minimum_maintenance_headroom','minimum_projected_margin_headroom'];
  const eventTime=['funding_received','funding_paid','net_funding','maker_fees','taker_fees','total_fees'];
  const expected=new Set([...closing.map(key=>'closing.'+key),...eventTime.map(key=>'event_time.'+key),...riskMetrics,...countMetrics]);
  if(comparison.length!==expected.size||comparison.some(row=>!expected.has(row.metric))||
      [baseline,stressed].some(({finance})=>!same(Object.keys(obj(obj(finance).closing)).sort(),closing.slice().sort())||
        !same(Object.keys(obj(obj(finance).event_time)).sort(),eventTime.slice().sort())))
    throw new Error('Incomplete stress comparison metrics.');
  const metricValue=(arm:PortfolioStressArm, metric:string):unknown=>{
    const [scope,name]=metric.split('.');
    if(name && (scope==='closing'||scope==='event_time')) {
      const bucket=obj(obj(arm.finance)[scope]);
      if(!Object.hasOwn(bucket,name)) throw new Error('Unknown stress comparison metric.');
      const value=obj(bucket[name]);
      if(value.status==='COMPLETE' ? typeof value.exact_complete_total!=='string' :
          !['PARTIAL','PARTITION_ONLY','INCOMPARABLE','UNAVAILABLE'].includes(String(value.status))||value.exact_complete_total!==null)
        throw new Error('Invalid stress valuation status.');
      return value.exact_complete_total;
    }
    const risk=obj(arm.finance.risk), finance=obj(arm.finance);
    if(riskMetrics.includes(metric)) return risk[metric];
    if(countMetrics.includes(metric)&&Number.isSafeInteger(finance[metric])&&Number(finance[metric])>=0) return String(finance[metric]);
    throw new Error('Unknown stress comparison metric.');
  };
  for(const row of comparison){
    const before=metricValue(baseline,row.metric),after=metricValue(stressed,row.metric);
    const matches=(a:unknown,b:unknown)=>a===null&&b===null||typeof a==='string'&&typeof b==='string'&&cmp(exact(a),exact(b))===0;
    if(!matches(before,row.baseline)||!matches(after,row.stressed)) throw new Error('Inconsistent stress comparison values.');
    const comparable=before!==null&&after!==null&&(!row.metric.includes('.')||expectedUnit!==null);
    if(comparable?(row.status!=='COMPARABLE'||row.difference===null||
        !exactComparison(row.baseline!,row.stressed!,row.difference)):(row.status!=='UNAVAILABLE'||row.difference!==null))
      throw new Error('Inconsistent stress comparison difference.');
  }
}
