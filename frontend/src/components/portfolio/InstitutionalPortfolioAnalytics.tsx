import { useMemo, useState } from 'react';
import type { GeneralizedPortfolioDraft, GeneralizedPortfolioPreview } from '../../types/generalizedPortfolio';
import type { GeneralizedPortfolioStressResult } from '../../types/generalizedPortfolioStress';
import { portfolioWorkload, portfolioRiskHistory, summarizeObservedRisk } from '../../utils/institutionalPortfolio';
import { exactDecimal } from '../../utils/orderView';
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

export function PortfolioRiskTimeline({preview,baseline,stressed,closingBaseline,closingStress,fitKey}:{
  preview:GeneralizedPortfolioPreview;baseline:unknown[];stressed?:unknown[];closingBaseline?:string;closingStress?:string;fitKey:string;
}){
  const [pool,setPool]=useState(preview.config.partitions[0]?.partition_id??'');
  const projection=useMemo(()=>{
    try{return {a:portfolioRiskHistory(preview,baseline),b:stressed?portfolioRiskHistory(preview,stressed):undefined};}
    catch{return null;}
  },[preview,baseline,stressed]);
  if(!projection)return <StatusBanner>Complete retained frame evidence is unavailable for this historical projection.</StatusBanner>;
  const {a,b}=projection,part=preview.config.partitions.find(x=>x.partition_id===pool)??preview.config.partitions[0];
  const points=a.map((row,i)=>({sequence:row.sequence,timestamp:row.timestamp,baseline:row.partitionEquity[part.partition_id]??null,
    stressed:b?.[i]?.partitionEquity[part.partition_id]??null}));
  const lines=[{key:'baseline',label:b?'Baseline equity':'Modeled equity',color:'#77aaff',unit:part.unit.symbol},
    ...(b?[{key:'stressed',label:'Stress equity',color:'#f0b46b',unit:part.unit.symbol}]:[])];
  const arms=[{label:b?'Baseline':'Run',rows:a,closing:closingBaseline},...(b?[{label:'Stress',rows:b,closing:closingStress}]:[])];
  return <Panel title="Scenario-wide risk and native equity" meta="RETAINED END-OF-FRAME EVIDENCE">
    <p>Observed end-of-frame deficits and configured exposure ceilings are separate from the server’s closing risk assessment.
      Local HALT and quote restrictions are recorded separately. This projection is informational, not a full intra-frame or liquidation assessment.</p>
    <div className="institutionalFields">
      <label>Capital partition<select value={part.partition_id} onChange={e=>setPool(e.target.value)}>
        {preview.config.partitions.map(p=><option key={p.partition_id} value={p.partition_id}>{p.partition_id} · {p.unit.symbol}</option>)}</select></label>
    </div>
    <HistoryChart points={points} lines={lines} axis="frame" fitKey={fitKey+':'+part.partition_id}/>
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
