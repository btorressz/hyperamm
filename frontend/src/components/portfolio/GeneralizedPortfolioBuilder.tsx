import { useEffect, useMemo, useRef, useState } from 'react';
import { api } from '../../api/client';
import { useScopedMarketPages } from '../../hooks/useScopedMarketPages';
import { assetFamilies, assetModels, assetDecimalFields, type AssetFamily, type AssetAmmModel } from '../../types/assetAmm';
import { paperProfileVersion } from '../../types/generalizedPaper';
import type { GeneralizedPortfolioDraft, GeneralizedPortfolioLeg } from '../../types/generalizedPortfolio';
import type { MarketUniverseNetwork } from '../../types/marketUniverse';
import { marketUniverseKey, checkedMarketUniverseIdentity } from '../../utils/marketUniverse';
import { parseGeneralizedPortfolioDraft } from '../../utils/generalizedPortfolio';
import { canonicalResearchJson } from '../../utils/researchFingerprint';
import { exactAtMost, exactPositive, exactSum } from '../../utils/institutionalPortfolio';
import { Panel, StatusBanner } from '../TerminalPrimitives';
import { PortfolioWorkloadPanel } from './InstitutionalPortfolioAnalytics';

type Partition=GeneralizedPortfolioDraft['partitions'][number];
type Unit=Partition['unit'];
type Quote=Extract<Unit,{kind:'HYPOTHETICAL_QUOTE'}>;
const quoteUnit=(network:MarketUniverseNetwork):Quote=>({contract_version:'phase183a-v1',network,
  kind:'HYPOTHETICAL_QUOTE',symbol:'HYPOTHETICAL_QUOTE',asset_namespace:'',asset_reference:null,provenance:'RESEARCH_ASSUMPTION'});
const same=(a:unknown,b:unknown)=>canonicalResearchJson(a)===canonicalResearchJson(b);
const label=(identity:GeneralizedPortfolioLeg['identity'])=>identity.dex?identity.dex+':'+identity.instrument_name:identity.instrument_name;
const name=(unit:Unit)=>unit.kind==='HYPOTHETICAL_QUOTE'?'PAPER quote units':unit.symbol||'Unspecified token';
const decimalPattern='-?[0-9]+(?:[.][0-9]+)?';
const maxValuationRows=8;
function editable(text:string):GeneralizedPortfolioDraft|undefined{
  if(!text.trim()) return undefined;
  try{
    const d=parseGeneralizedPortfolioDraft(text);
    if(!d.legs.every(l=>checkedMarketUniverseIdentity(l.identity,d.network)&&l.selection&&l.assumptions?.controls&&
      l.assumptions.classification&&l.assumptions.economics&&l.assumptions.quote_unit)||
      !d.partitions.every(p=>typeof p.partition_id==='string'&&p.unit&&typeof p.unit.symbol==='string')||
      !d.allocations.every(a=>checkedMarketUniverseIdentity(a.instrument,d.network)&&a.unit&&typeof a.amount==='string')||
      d.reporting && (!d.reporting.reporting_unit||d.reporting.conversions&&!Array.isArray(d.reporting.conversions))) return undefined;
    return d;
  }catch{return undefined;}
}
function Money({label:caption,value,change,disabled=false}:{label:string;value:string;change:(v:string)=>void;disabled?:boolean}){
  return <label>{caption}<input inputMode="decimal" pattern={decimalPattern} value={value} disabled={disabled}
    onChange={e=>change(e.target.value)}/></label>;
}
export function GeneralizedPortfolioBuilder({text,change,disabled,onBusy}:{text:string;change:(value:string)=>void;
  disabled:boolean;onBusy:(busy:boolean)=>void}){
  const draft=useMemo(()=>editable(text),[text]);
  const invalidImport=!!text.trim()&&!draft;
  const [dex,setDex]=useState<string|null>(null),[namespace,setNamespace]=useState(''),[search,setSearch]=useState('');
  const [nsQuery,setNsQuery]=useState(''),[marketQuery,setMarketQuery]=useState('');
  const [selected,setSelected]=useState(''),[family,setFamily]=useState<AssetFamily>('UNKNOWN');
  const [curve,setCurve]=useState<AssetAmmModel>('CONSTANT_PRODUCT'),[reference,setReference]=useState('');
  const [allocation,setAllocation]=useState('20000'),[minimum,setMinimum]=useState('100'),[pool,setPool]=useState('');
  const [busy,setBusy]=useState(false),[error,setError]=useState('');
  const pending=useRef<AbortController | undefined>(undefined);
  useEffect(()=>()=>pending.current?.abort(),[]);
  useEffect(()=>{const t=window.setTimeout(()=>setNsQuery(namespace.trim()),250);return()=>window.clearTimeout(t)},[namespace]);
  useEffect(()=>{const t=window.setTimeout(()=>setMarketQuery(search.trim()),250);return()=>window.clearTimeout(t)},[search]);
  const scoped=useScopedMarketPages(dex,12,nsQuery,{search:marketQuery||undefined,listing:'LISTED'});
  const generation=scoped.marketGeneration, marketPage=scoped.markets.data;
  const row=marketPage?.records.find(x=>marketUniverseKey(x.metadata.identity)===selected);
  const network=scoped.inventory.data?.network;
  const locked=disabled||busy||invalidImport;
  const eligible=!!row&&!!generation&&!scoped.restartRequired&&generation.scope==='NAMESPACE_METADATA'&&
    generation.namespace_metadata_complete===true&&row.metadata.listed&&row.metadata.metadata_status==='EXCHANGE_VERIFIED'&&
    row.trading_state==='UNKNOWN'&&row.research_payoff!=='UNSUPPORTED'&&Date.parse(generation.expires_at)>Date.now();
  const options=draft?.partitions.filter(p=>p.dex===dex&&p.unit.kind==='HYPOTHETICAL_QUOTE'&&
    p.collateral_requirement==='HYPOTHETICAL'&&p.margin_mode==='UNKNOWN')??[];
  const edit=(next:GeneralizedPortfolioDraft)=>change(JSON.stringify(next,null,2));
  const updateLeg=(key:string,patch:Partial<GeneralizedPortfolioLeg['assumptions']>)=>{
    if(draft)edit({...draft,legs:draft.legs.map(l=>marketUniverseKey(l.identity)===key?
      {...l,assumptions:{...l.assumptions,...patch}}:l)});
  };
  const updatePartition=(id:string,patch:Partial<Partition>)=>{
    if(draft)edit({...draft,partitions:draft.partitions.map(p=>p.partition_id===id?{...p,...patch}:p)});
  };
  async function add(){
    if(locked||!eligible||!row||!generation||!network||!exactPositive(reference)||!exactPositive(allocation)||!exactPositive(minimum))return;
    if(draft&&(draft.network!==network||draft.legs.length>=8||draft.legs.some(l=>marketUniverseKey(l.identity)===selected))){
      setError('Select a distinct market on the configured network (up to eight).');return;
    }
    const controller=new AbortController(); pending.current=controller;setBusy(true);onBusy(true);setError('');
    try{
      const identity=row.metadata.identity,selection={generation_id:generation.generation_id,metadata_fingerprint:row.metadata_fingerprint};
      const preset=await api.scopedPaperPreset({profile_version:paperProfileVersion,identity,scoped_selection:selection,
        family,amm_model:curve,simulated_reference_price:reference,minimum_order_notional:minimum,capital_quote:allocation},controller.signal);
      if(controller.signal.aborted)return;
      if(Date.parse(generation.expires_at)<=Date.now())throw new Error('Scope expired while preparing the preset. Restart discovery.');
      const unit=quoteUnit(network);
      const d:GeneralizedPortfolioDraft=draft??{portfolio_id:'portfolio-research',network,legs:[],partitions:[],allocations:[],
        clock:{start_at:'2026-01-01T00:00:00Z',frame_count:40,interval_seconds:1,valuation_stride_frames:1},
        reporting:{reporting_unit:unit,reporting_decimals:8,conversions:[]}};
      const existing=options.find(p=>p.partition_id===pool);
      let partitionId=existing?.partition_id??('pool-'+(dex||'core')+'-1');
      if(!existing){let n=1;while(d.partitions.some(p=>p.partition_id===partitionId))partitionId='pool-'+(dex||'core')+'-'+(++n);}
      const partition:Partition={partition_id:partitionId,capital_pool_id:partitionId,network,dex:identity.dex,unit,
        collateral_requirement:'HYPOTHETICAL',margin_mode:'UNKNOWN',initial_capital:allocation,reservation_capacity:null};
      const leg:GeneralizedPortfolioLeg={identity,selection,assumptions:{classification:preset.classification,
        controls:preset.controls,quote_unit:unit,simulated_reference_price:reference,minimum_order_notional:minimum,
        scenario:preset.scenario,economics:preset.economics,synthetic_top_depth_quote:preset.synthetic_top_depth_quote,
        movement_multiplier:preset.scoped_scenario.movement_multiplier,book_levels_per_side:preset.scoped_scenario.book_levels_per_side,
        funding_rate:preset.scoped_scenario.funding_rate,trace_max_points:0}};
      edit({...d,legs:[...d.legs,leg],partitions:existing?d.partitions:[...d.partitions,partition],
        allocations:[...d.allocations,{instrument:identity,partition_id:partitionId,unit,amount:allocation}]});
      setSelected('');setReference('');
    }catch(e){if(!controller.signal.aborted)setError(e instanceof Error?e.message:'Preset preparation failed.');}
    finally{if(pending.current===controller){pending.current=undefined;setBusy(false);onBusy(false);}}
  }
  function remove(key:string){
    if(!draft)return;
    const legs=draft.legs.filter(l=>marketUniverseKey(l.identity)!==key);
    const allocations=draft.allocations.filter(a=>marketUniverseKey(a.instrument)!==key);
    if(!legs.length){change('');return;}
    edit({...draft,legs,allocations,partitions:draft.partitions.filter(p=>allocations.some(a=>a.partition_id===p.partition_id))});
  }
  function changeUnit(part:Partition,unit:Unit){
    if(!draft)return;
    const owners=draft.allocations.filter(a=>a.partition_id===part.partition_id);
    if(part.collateral_requirement==='RESOLVED'||draft.legs.some(l=>l.assumptions.research_risk&&
      owners.some(a=>marketUniverseKey(a.instrument)===marketUniverseKey(l.identity))))return;
    edit({...draft,partitions:draft.partitions.map(p=>p.partition_id===part.partition_id?{...p,unit}:p),
      allocations:draft.allocations.map(a=>a.partition_id===part.partition_id?{...a,unit}:a),
      legs:draft.legs.map(l=>owners.some(a=>marketUniverseKey(a.instrument)===marketUniverseKey(l.identity))?
        {...l,assumptions:{...l.assumptions,paper_quote_per_partition_unit:null}}:l)});
  }
  function updateLimit(field:'max_allocation_fraction'|'max_market_exposure_fraction'|'max_dex_exposure_fraction'|
      'max_capital_utilization'|'max_leg_gross_exposure'|'max_portfolio_gross_exposure',value:string){
    if(!draft)return;
    const next:NonNullable<GeneralizedPortfolioDraft['risk_limits']>={...draft.risk_limits};
    if(value)next[field]=value;else delete next[field];
    if(next.max_leg_gross_exposure||next.max_portfolio_gross_exposure){
      if(draft.reporting)next.exposure_unit=draft.reporting.reporting_unit;
    }else delete next.exposure_unit;
    edit({...draft,risk_limits:Object.keys(next).length?next:null});
  }
  return <Panel title="Portfolio builder" meta="HYPOTHETICAL · EXPLICIT VALIDATION" className="institutionalBuilder">
    {invalidImport&&<StatusBanner tone="bad">The imported draft cannot be edited safely here. Correct it in advanced JSON.</StatusBanner>}
    <p>Choose retained Core or HIP-3 markets. Presets are operator-declared synthetic research, not trading eligibility.
      Every edit retires the prepared configuration.</p>
    <fieldset disabled={locked} className="stack">
      <legend>Add a market</legend>
      {dex===null?<button type="button" onClick={()=>setDex('')}>Browse qualified markets</button>:<>
        <div className="institutionalFields">
          <label>Find namespace<input value={namespace} onChange={e=>setNamespace(e.target.value)}/></label>
          <label>Namespace<select value={dex} onChange={e=>{setDex(e.target.value);setSelected('');setPool('')}}>
            <option value="">Core</option>
            {dex&&!scoped.namespaces.data?.records.some(x=>x.dex===dex)&&<option value={dex}>{dex}</option>}
            {scoped.namespaces.data?.records.filter(x=>x.dex&&x.status!=='CONFLICT').map(x=>
              <option key={x.dex} value={x.dex}>{x.dex}</option>)}</select></label>
          <label>Search retained namespace<input value={search} onChange={e=>{setSearch(e.target.value);setSelected('')}}/></label>
          <label>Market<select value={selected} onChange={e=>setSelected(e.target.value)}>
            <option value="">Select market</option>{marketPage?.records.map(x=><option key={marketUniverseKey(x.metadata.identity)}
              value={marketUniverseKey(x.metadata.identity)} disabled={x.trading_state!=='UNKNOWN'||x.research_payoff==='UNSUPPORTED'}>
              {x.metadata.source_coin}</option>)}</select></label>
        </div>
        <div className="actions">
          <button type="button" disabled={scoped.inventoryPage<=1||scoped.restartRequired} onClick={scoped.previousInventory}>Previous namespaces</button>
          <button type="button" disabled={!scoped.canAdvanceInventory} onClick={scoped.advanceInventory}>Next namespaces</button>
          <button type="button" disabled={scoped.marketPage<=1||scoped.restartRequired} onClick={()=>{setSelected('');scoped.previousMarkets()}}>Previous markets</button>
          <button type="button" disabled={!scoped.canAdvanceMarkets} onClick={()=>{setSelected('');scoped.advanceMarkets()}}>Next markets</button>
          <button type="button" onClick={()=>{setSelected('');scoped.restart()}}>Restart discovery</button>
        </div>
        <p role="status">{scoped.restartRequired?'Generation expired. Restart before selecting.':scoped.markets.isFetching?'Qualifying selected namespace…':
          scoped.markets.isError||scoped.namespaces.isError?'Discovery unavailable.':generation?('Scope '+generation.generation_id+' · '+(marketPage?.match_count??'unknown')+' retained matches'):'Select a namespace.'}</p>
        <div className="institutionalFields">
          <label>Declared asset family<select value={family} onChange={e=>setFamily(e.target.value as AssetFamily)}>
            {Object.entries(assetFamilies).map(([key,v])=><option key={key} value={key}>{v}</option>)}</select></label>
          <label>AMM curve<select value={curve} onChange={e=>setCurve(e.target.value as AssetAmmModel)}>
            {Object.entries(assetModels).map(([key,v])=><option key={key} value={key}>{v}</option>)}</select></label>
          <Money label="Synthetic reference price" value={reference} change={setReference}/>
          <Money label="Allocated PAPER capital" value={allocation} change={setAllocation}/>
          <Money label="Minimum notional" value={minimum} change={setMinimum}/>
          <label>Capital pool<select value={pool} onChange={e=>setPool(e.target.value)}>
            <option value="">New independent pool</option>{options.map(p=><option value={p.partition_id} key={p.partition_id}>{p.partition_id}</option>)}</select></label>
        </div>
        <button type="button" disabled={locked||!eligible||!exactPositive(reference)||!exactPositive(allocation)||!exactPositive(minimum)||
          (draft?.legs.length??0)>=8||!!draft?.legs.some(l=>marketUniverseKey(l.identity)===selected)||
          !!draft&&!!network&&draft.network!==network} onClick={()=>void add()}>{busy?'Preparing preset…':'Add market from preset'}</button>
        <p className="muted">New pools start with the declared allocation; edit reserve and capacity below. Adding to a pool does not increase its capital.</p>
      </>}
      {error&&<StatusBanner tone="bad">{error}</StatusBanner>}
    </fieldset>
    {draft&&<fieldset disabled={locked} className="stack">
      <legend>Portfolio configuration · {draft.legs.length}/8 markets</legend>
      <div className="institutionalFields">
        <label>Portfolio name<input value={draft.portfolio_id} onChange={e=>edit({...draft,portfolio_id:e.target.value})}/></label>
        <label>Modeled frames<input type="number" min={2} max={120} value={draft.clock.frame_count}
          onChange={e=>edit({...draft,clock:{...draft.clock,frame_count:Number(e.target.value)}})}/></label>
        <label>Frame interval (seconds)<input type="number" min={1} max={60} value={draft.clock.interval_seconds??1}
          onChange={e=>edit({...draft,clock:{...draft.clock,interval_seconds:Number(e.target.value)}})}/></label>
        <label>Modeled UTC start<input value={draft.clock.start_at??''} onChange={e=>edit({...draft,clock:{...draft.clock,start_at:e.target.value}})}/></label>
        <label>Valuation stride (frames)<input type="number" min={1} max={119} value={draft.clock.valuation_stride_frames??1}
          onChange={e=>edit({...draft,clock:{...draft.clock,valuation_stride_frames:Number(e.target.value)}})}/></label>
      </div>
      <PortfolioWorkloadPanel draft={draft}/>
      {draft.legs.map(leg=>{
        const key=marketUniverseKey(leg.identity),a=draft.allocations.find(a=>marketUniverseKey(a.instrument)===key),s=leg.assumptions;
        return <details key={key} className="institutionalLeg">
          <summary>{label(leg.identity)} · {assetModels[s.controls.amm_model]} · {a?.partition_id??'No allocation'}</summary>
          <div className="institutionalFields">
            <label>Curve for {label(leg.identity)}<select value={s.controls.amm_model}
              onChange={e=>updateLeg(key,{controls:{...s.controls,amm_model:e.target.value as AssetAmmModel}})}>
              {Object.entries(assetModels).map(([k,v])=><option key={k} value={k}>{v}</option>)}</select></label>
            {a&&<Money label={'Allocation ('+name(a.unit)+')'} value={a.amount} change={amount=>
              edit({...draft,allocations:draft.allocations.map(x=>marketUniverseKey(x.instrument)===key?{...x,amount}:x)})}/>}
            <Money label="Synthetic reference" value={s.simulated_reference_price} change={v=>updateLeg(key,{simulated_reference_price:v})}/>
            <Money label="Minimum notional" value={s.minimum_order_notional??'100'} change={v=>updateLeg(key,{minimum_order_notional:v})}/>
            <Money label="Synthetic quote depth" value={s.synthetic_top_depth_quote??'18000'} change={v=>updateLeg(key,{synthetic_top_depth_quote:v})}/>
            <Money label="Funding rate" value={s.funding_rate??'0'} change={v=>updateLeg(key,{funding_rate:v})}/>
            <label>Funding interval seconds (empty = off)<input type="number" min={1} value={s.economics.funding_interval_seconds??''}
              onChange={e=>updateLeg(key,{economics:{...s.economics,funding_interval_seconds:e.target.value?Number(e.target.value):null}})}/></label>
            <Money label="Maker fees (bps)" value={s.economics.maker_fee_bps??'0'} change={v=>updateLeg(key,{economics:{...s.economics,maker_fee_bps:v}})}/>
            <Money label="Taker fees (bps)" value={s.economics.taker_fee_bps??'0'} change={v=>updateLeg(key,{economics:{...s.economics,taker_fee_bps:v}})}/>
            <label>Retained trace points<input type="number" min={0} max={120} value={s.trace_max_points??0}
              onChange={e=>updateLeg(key,{trace_max_points:Number(e.target.value)})}/></label>
            {a&&a.unit.kind!=='HYPOTHETICAL_QUOTE'&&!s.research_risk&&<Money label="PAPER units per partition unit"
              value={s.paper_quote_per_partition_unit??''} change={v=>updateLeg(key,{paper_quote_per_partition_unit:v||null})}/>}
          </div>
          <details><summary>Curve controls · {s.classification.family} preset</summary>
            <div className="institutionalFields">
              <label>Levels per side<input type="number" min={1} max={50} value={s.controls.levels_per_side}
                onChange={e=>updateLeg(key,{controls:{...s.controls,levels_per_side:Number(e.target.value)}})}/></label>
              {Object.entries(assetDecimalFields).map(([field,descriptor])=><Money key={field} label={descriptor[0]}
                value={s.controls[field as keyof typeof assetDecimalFields]}
                change={value=>updateLeg(key,{controls:{...s.controls,[field]:value}})}/>)}
            </div>
          </details>
          <p className="muted">Reference and capital edits retain existing curve settings; revalidate to check feasibility.
            Scope {leg.selection.generation_id}</p>
          <button type="button" onClick={()=>remove(key)}>Remove {label(leg.identity)}</button>
        </details>;
      })}
      <h3>Capital and collateral</h3>
      {draft.partitions.map(p=>{
        let allocated='Unavailable';
        try{allocated=exactSum(draft.allocations.filter(a=>a.partition_id===p.partition_id).map(a=>a.amount));}catch{}
        const bound=p.collateral_requirement!=='HYPOTHETICAL'||draft.legs.some(l=>l.assumptions.research_risk&&draft.allocations.some(a=>
          a.partition_id===p.partition_id&&marketUniverseKey(a.instrument)===marketUniverseKey(l.identity)));
        return <section className="institutionalLeg" key={p.partition_id}>
          <h4>{p.partition_id} · {p.dex||'Core'} · {name(p.unit)}</h4>
          <div className="institutionalFields">
            <Money label="Initial partition capital" value={p.initial_capital} change={initial_capital=>updatePartition(p.partition_id,{initial_capital})}/>
            <Money label="Reservation capacity (empty = default)" value={p.reservation_capacity??''}
              change={v=>updatePartition(p.partition_id,{reservation_capacity:v||null})}/>
            <label>Declared native unit<select disabled={bound} value={p.unit.kind} onChange={e=>changeUnit(p,e.target.value==='HYPOTHETICAL_QUOTE'?
              quoteUnit(draft.network):{contract_version:'phase183a-v1',network:draft.network,kind:'EXCHANGE_ASSET',symbol:'',
              asset_namespace:'declared',asset_reference:'',provenance:'DECLARED_UNVERIFIED'})}>
              <option value="HYPOTHETICAL_QUOTE">Hypothetical quote</option><option value="EXCHANGE_ASSET">Explicit declared token</option></select></label>
            {p.unit.kind==='EXCHANGE_ASSET'&&<>
              <label>Declared token symbol<input disabled={bound} value={p.unit.symbol}
                onChange={e=>changeUnit(p,{...p.unit,symbol:e.target.value} as Unit)}/></label>
              <label>Declared token namespace<input disabled={bound} value={p.unit.asset_namespace}
                onChange={e=>changeUnit(p,{...p.unit,asset_namespace:e.target.value} as Unit)}/></label>
              <label>Declared token identity<input disabled={bound} value={p.unit.asset_reference??''}
                onChange={e=>changeUnit(p,{...p.unit,asset_reference:e.target.value} as Unit)}/></label></>}
          </div>
          <p>Allocated {allocated} · {name(p.unit)}. {!exactAtMost(allocated,p.initial_capital)&&'Allocation exceeds initial capital or is invalid.'}</p>
          {bound&&<p className="muted">Source-bound risk/collateral is preserved; use advanced import to change its complete assumptions.</p>}
        </section>;
      })}
      <h3>Research risk limits</h3>
      <p className="muted">Fractions use 0–1. Monetary gross limits require a common declared reporting unit. Blank disables only that declared optional limit; the local firewall and partition constraints still apply.</p>
      <div className="institutionalFields">
        {([['max_allocation_fraction','Maximum allocation fraction'],['max_market_exposure_fraction','Market exposure / spendable capital'],
          ['max_dex_exposure_fraction','DEX exposure / spendable capital'],['max_capital_utilization','Capital utilization ceiling'],
          ['max_leg_gross_exposure','Per-leg gross exposure ceiling'],['max_portfolio_gross_exposure','Portfolio gross exposure ceiling']] as const).map(([field,caption])=>
          <Money key={field} label={caption} value={draft.risk_limits?.[field]??''} change={v=>updateLimit(field,v)}/>)}
      </div>
      {(draft.risk_limits?.max_leg_gross_exposure||draft.risk_limits?.max_portfolio_gross_exposure)&&!draft.reporting&&
        <StatusBanner tone="bad">Define a reporting unit before using monetary exposure limits.</StatusBanner>}
      <h3>Reporting valuations</h3>
      <p className="muted">Rates are explicit hypothetical target units per source unit at a modeled timestamp. No implicit parity or forward fill.</p>
      <label><input type="checkbox" checked={!!draft.reporting} onChange={e=>edit({...draft,reporting:e.target.checked?
        {reporting_unit:quoteUnit(draft.network),reporting_decimals:8,conversions:[]}:null})}/> Normalize into an explicit reporting unit</label>
      {draft.reporting&&(()=>{
        const reporting=draft.reporting;
        const units=[quoteUnit(draft.network),...draft.partitions.map(p=>p.unit)].filter((u,i,a)=>a.findIndex(v=>same(v,u))===i);
        if(!units.some(u=>same(u,reporting.reporting_unit)))units.push(reporting.reporting_unit);
        const available=units.filter(u=>!same(u,reporting.reporting_unit));
        return <>
          <label>Reporting unit<select value={JSON.stringify(reporting.reporting_unit)} onChange={e=>edit({...draft,
            reporting:{...reporting,reporting_unit:JSON.parse(e.target.value) as Unit,conversions:[]},
            risk_limits:draft.risk_limits?.exposure_unit?{...draft.risk_limits,exposure_unit:JSON.parse(e.target.value) as Unit}:draft.risk_limits})}>
            {units.map((unit,i)=><option key={i} value={JSON.stringify(unit)}>{name(unit)} · {unit.asset_reference??'hypothetical'}</option>)}</select></label>
          {(reporting.conversions??[]).map((rate,index)=>{
            const update=(patch:Partial<typeof rate>)=>edit({...draft,reporting:{...reporting,conversions:(reporting.conversions??[]).map((r,i)=>i===index?{...r,...patch}:r)}});
            const sources=available.some(u=>same(u,rate.source_unit))?available:[...available,rate.source_unit];
            return <div className="institutionalFields" key={index}>
              <label>Source unit<select value={JSON.stringify(rate.source_unit)} onChange={e=>update({source_unit:JSON.parse(e.target.value) as Unit})}>
                {sources.map((u,i)=><option key={i} value={JSON.stringify(u)}>{name(u)}</option>)}</select></label>
              <Money label="Explicit directed rate" value={rate.target_units_per_source_unit} change={v=>update({target_units_per_source_unit:v})}/>
              <label>Valuation UTC<input value={rate.valuation_at} onChange={e=>update({valuation_at:e.target.value})}/></label>
              <button type="button" onClick={()=>edit({...draft,reporting:{...reporting,conversions:(reporting.conversions??[]).filter((_,i)=>i!==index)}})}>Remove valuation</button>
            </div>;
          })}
          <p className="muted">{reporting.conversions?.length??0} of {maxValuationRows} directed valuation rows.
            Comparable values require a rate for each distinct native unit at the exact modeled time.</p>
          <button type="button" disabled={!available.length||(reporting.conversions?.length??0)>=maxValuationRows}
            onClick={()=>edit({...draft,reporting:{...reporting,conversions:[...(reporting.conversions??[]),{
              source_unit:available[0],target_unit:reporting.reporting_unit,target_units_per_source_unit:'',valuation_at:draft.clock.start_at??''}]}})}>Add explicit valuation</button>
        </>;
      })()}
    </fieldset>}
  </Panel>;
}
