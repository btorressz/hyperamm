import { useMemo, useState } from 'react';
import type { GeneralizedPortfolioDraft, GeneralizedPortfolioPreview } from '../../types/generalizedPortfolio';
import type { GeneralizedPortfolioStressResult } from '../../types/generalizedPortfolioStress';
import { portfolioWorkload, portfolioRiskHistory, summarizeObservedRisk, reportingEquity } from '../../utils/institutionalPortfolio';
import { exactDecimal } from '../../utils/orderView';
import { marketUniverseTimestamp } from '../../utils/marketUniverse';
import { HistoryChart } from '../HistoryChart';
import { Metrics, Panel, StatusBanner } from '../TerminalPrimitives';

export function PortfolioWorkloadPanel({draft}:{draft:GeneralizedPortfolioDraft}){
  const rows=[['Single run',portfolioWorkload(draft)],['Baseline + stress',portfolioWorkload(draft,true)]] as const;
  return <section className="institutionalWorkload" aria-label="Portfolio workload budget">
    <h4>Workload budget · before submission</h4>
    {rows.map(([label,b])=><div key={label}>
      <strong>{label} · {b.valid?'Within declared bounds':'Exceeds a workload bound'}</strong>
      {(['frames','levels','trace'] as const).map(key=><div className="institutionalBudget" key={key}>
        <label>{key==='levels'?'Quote-level frames':key==='trace'?'Retained points':'Leg frames'}
          <span>{b.used[key].toLocaleString()} / {b.limits[key].toLocaleString()}</span>
          <meter min={0} max={b.limits[key]} value={Math.min(b.limits[key],Math.max(0,b.used[key]))}/></label>
      </div>)}
    </div>)}
    <p className="muted">Preflight estimate only. Server also enforces order, fill, ledger, evidence and 4 MiB response caps.</p>
  </section>;
}

export function PortfolioRiskTimeline({preview,baseline,stressed,closingBaseline,closingStress,fitKey,collateralHistory}:{
  preview:GeneralizedPortfolioPreview;baseline:unknown[];stressed?:unknown[];closingBaseline?:string;closingStress?:string;fitKey:string;
  collateralHistory?:{timestamp:string;stressed_rate_equity:string|null}[];
}){
  const [pool,setPool]=useState(preview.config.partitions[0]?.partition_id??'');
  const projection=useMemo(()=>{
    try{return {a:portfolioRiskHistory(preview,baseline),b:stressed?portfolioRiskHistory(preview,stressed):undefined};}
    catch{return null;}
  },[preview,baseline,stressed]);
  if(!projection)return <StatusBanner>Complete retained frame evidence is unavailable for this historical projection.</StatusBanner>;
  const {a,b}=projection,part=preview.config.partitions.find(x=>x.partition_id===pool)??preview.config.partitions[0];
  const reporting=pool==='__reporting__'&&preview.config.reporting;
  const shocked=new Map(collateralHistory?.map(row=>[marketUniverseTimestamp(row.timestamp),row.stressed_rate_equity])??[]);
  const points=a.map((row,i)=>{
    const after=b?.[i],time=marketUniverseTimestamp(row.timestamp);
    return {sequence:row.sequence,timestamp:row.timestamp,
      baseline:reporting?reportingEquity(preview,row):row.partitionEquity[part.partition_id]??null,
      stressed:after?(reporting?(shocked.has(time)?shocked.get(time)??null:reportingEquity(preview,after)):
        after.partitionEquity[part.partition_id]??null):null};
  });
  const chartUnit=reporting?reporting.reporting_unit.symbol:part.unit.symbol;
  const lines=[{key:'baseline',label:b?'Baseline equity':'Modeled equity',color:'#77aaff',unit:chartUnit},
    ...(b?[{key:'stressed',label:'Stress equity',color:'#f0b46b',unit:chartUnit}]:[])];
  const arms=[{label:b?'Baseline':'Run',rows:a,closing:closingBaseline},...(b?[{label:'Stress',rows:b,closing:closingStress}]:[])];
  return <Panel title="Scenario-wide risk and native equity" meta="RETAINED END-OF-FRAME EVIDENCE">
    <p>Observed end-of-frame deficits and configured exposure ceilings are separate from the server’s closing risk assessment.
      Local HALT and quote restrictions are recorded separately. This projection is informational, not a full intra-frame or liquidation assessment.</p>
    <div className="institutionalFields">
      <label>Equity view<select value={reporting?'__reporting__':part.partition_id} onChange={e=>setPool(e.target.value)}>
        {preview.config.reporting&&<option value="__reporting__">Comparable reporting equity · {preview.config.reporting.reporting_unit.symbol}</option>}
        {preview.config.partitions.map(p=><option key={p.partition_id} value={p.partition_id}>{p.partition_id} · {p.unit.symbol}</option>)}</select></label>
    </div>
    <p className="muted">{reporting?'Comparable values require complete timestamp-specific valuations. Gaps are not filled.':'Native partition equity; no aggregation across financial units.'}</p>
    <HistoryChart points={points} lines={lines} axis="frame" fitKey={fitKey+':'+pool}/>
    {arms.map(arm=>{
      const summary=summarizeObservedRisk(arm.rows);
      return <section className="institutionalLeg" key={arm.label}>
        <h4>{arm.label} · observed scenario risk</h4>
        <Metrics items={[
          ['Closing portfolio assessment',arm.closing??'Not supplied'],
          ['Worst recorded breach status',summary.worst],
          ['Local HALT leg-frames',summary.localHalts],
          ['Portfolio quote restrictions',summary.restrictions],
          ['Frames with unavailable limits',arm.rows.filter(r=>r.unavailable.length).length],
        ]}/>
        <div className="tableWrap" role="region" aria-label={arm.label+' observed breach history'} tabIndex={0}>
          <table><caption>Recorded breaches by modeled frame</caption><thead><tr><th scope="col">Condition</th>
            <th scope="col">First</th><th scope="col">Last</th><th scope="col">Frames</th><th scope="col">At close</th></tr></thead>
            <tbody>{summary.events.map(e=><tr key={e.reason}><th scope="row">{e.reason}</th><td>{e.first}</td>
              <td>{e.last}</td><td>{e.frames}</td><td>{e.recovered?'Recovered':arm.rows.at(-1)?.breaches.includes(e.reason)?'Present':'Unavailable'}</td></tr>)}
              {!summary.events.length&&<tr><td colSpan={5}>No recorded breach in the available checks.</td></tr>}</tbody></table>
        </div>
        <details><summary>Modeled frame timeline</summary><div className="tableWrap" role="region" tabIndex={0} aria-label={arm.label+' frame timeline'}>
          <table><thead><tr><th scope="col">Frame</th><th scope="col">UTC modeled time</th><th scope="col">Breaches</th>
            <th scope="col">Unavailable limits</th><th scope="col">Restrictions</th><th scope="col">Local HALTs</th></tr></thead>
            <tbody>{arm.rows.map(row=><tr key={row.sequence}><th scope="row">{row.sequence}</th><td>{row.timestamp}</td>
              <td>{row.breaches.join(' · ')||'None recorded'}</td><td>{row.unavailable.join(' · ')||'None'}</td>
              <td>{row.restrictions}</td><td>{row.localHalts}</td></tr>)}</tbody></table>
        </div></details>
      </section>;
    })}
  </Panel>;
}

export function PortfolioEvidenceExport({result,fingerprint}:{result:unknown;fingerprint:string}){
  return <div className="actions">
    <button type="button" onClick={()=>{
      const url=URL.createObjectURL(new Blob([JSON.stringify(result,null,2)],{type:'application/json'}));
      const anchor=document.createElement('a');anchor.href=url;anchor.download='hyperamm-research-'+fingerprint.slice(0,12)+'.json';
      anchor.click();window.setTimeout(()=>URL.revokeObjectURL(url),1000);
    }}>Export research result JSON</button>
    <span className="muted">Research result only; not a signed receipt or operational account export.</span>
  </div>;
}
export function PortfolioStressContributions({result}:{result:GeneralizedPortfolioStressResult}){
  const value=(v:unknown)=>v==null?'Unavailable':exactDecimal(v);
  return <Panel title="Per-market financial comparison" meta="NATIVE PARTITION UNITS">
    <p>Compare each market in its own declared unit. Rows using different units are not additive.</p>
    <div className="tableWrap" tabIndex={0} role="region" aria-label="Per-market stress contributions">
      <table><thead><tr><th scope="col">Market</th><th scope="col">Curve</th><th scope="col">Unit</th>
        <th scope="col">Baseline P&L</th><th scope="col">Stress P&L</th><th scope="col">Baseline funding</th>
        <th scope="col">Stress funding</th><th scope="col">Baseline fees</th><th scope="col">Stress fees</th></tr></thead>
        <tbody>{result.baseline.finance.markets.map((m,i)=>{
          const s=result.stressed.finance.markets[i],leg=result.baseline.execution.legs[i];
          return <tr key={m.market_key}><th scope="row">{m.market_key}</th><td>{leg.amm_model}</td><td>{m.unit.symbol}</td>
            <td>{value(m.net_pnl)}</td><td>{value(s.net_pnl)}</td><td>{value(m.event_native.net_funding)}</td>
            <td>{value(s.event_native.net_funding)}</td><td>{value(m.event_native.total_fees)}</td><td>{value(s.event_native.total_fees)}</td></tr>;
        })}</tbody></table>
    </div>
    <p className="muted">Curve outcomes describe the actual selected model per leg; no counterfactual comparison between curves is inferred.</p>
  </Panel>;
}

export function PortfolioCapturedSources({preview}:{preview:GeneralizedPortfolioPreview}){
  return <Panel title="Captured research provenance" meta="SOURCE CONSISTENCY · NO ATTESTATION">
    <p>Captured at {preview.evaluated_at}; preparation deadline {preview.valid_until}. Historical inspection does not confer current admission.</p>
    <div className="tableWrap" role="region" tabIndex={0} aria-label="Captured market sources">
      <table><thead><tr><th scope="col">Market</th><th scope="col">Namespace generation</th>
        <th scope="col">Source observed</th><th scope="col">Engine</th><th scope="col">Valid until</th></tr></thead>
        <tbody>{preview.legs.map(leg=><tr key={leg.source_fingerprint}><th scope="row">
          {leg.identity.dex?leg.identity.dex+':':''}{leg.identity.instrument_name}</th><td><code>{leg.source.generation.generation_id}</code></td>
          <td>{leg.source.record.metadata.observed_at}</td><td>{leg.simulation_engine_version}</td><td>{leg.valid_until}</td></tr>)}</tbody>
      </table>
    </div>
    <details><summary>Configuration and source identities</summary>
      <p className="portfolioIdentifier">Configuration <code>{preview.binding.configuration_fingerprint}</code></p>
      <p className="portfolioIdentifier">Preview <code>{preview.binding.preview_fingerprint}</code></p>
      {preview.legs.map(leg=><div key={leg.source_fingerprint} className="institutionalLeg">
        <p>{leg.identity.instrument_name} · {leg.identity.dex||'Core'}</p>
        <p className="portfolioIdentifier">Source <code>{leg.source_fingerprint}</code></p>
        <p className="portfolioIdentifier">Metadata <code>{leg.source.record.metadata_fingerprint}</code></p>
        <p className="portfolioIdentifier">Profile <code>{leg.profile_fingerprint}</code></p>
      </div>)}
    </details>
    <p>Hypothetical PAPER only. Fingerprints bind captured evidence, not exchange-authenticated account data or future performance.</p>
  </Panel>;
}
