const assert = require('node:assert/strict');
const test = require('node:test');
const path = require('node:path');
const { portfolioWorkload, exactComparison, exactSum, exactAtMost, summarizeObservedRisk, portfolioRiskHistory, validateStressPresentation } =
  require(path.join(process.env.TERMINAL_TEST_BUILD,'utils/institutionalPortfolio.js'));
const { parseGeneralizedPortfolioDraft } = require(path.join(process.env.TERMINAL_TEST_BUILD,'utils/generalizedPortfolio.js'));
const unit={kind:'HYPOTHETICAL_QUOTE',network:'MAINNET',symbol:'HYPOTHETICAL_QUOTE'};
const identity={venue:'HYPERLIQUID',network:'MAINNET',instrument_type:'CORE_PERP',dex:'',instrument_name:'BTC'};
const draft = {clock:{frame_count:120},legs:Array.from({length:8},()=>({assumptions:{controls:{levels_per_side:2},book_levels_per_side:2,trace_max_points:0}}))};
test('portfolio workload distinguishes single and combined stress capacity',()=>{
  assert.equal(portfolioWorkload(draft).used.frames,960);
  assert.equal(portfolioWorkload(draft).valid,true);
  assert.equal(portfolioWorkload(draft,true).valid,false);
  assert.equal(portfolioWorkload({...draft,clock:{frame_count:30}},true).used.frames,480);
  assert.equal(portfolioWorkload({...draft,clock:{frame_count:30}},true).valid,true);
});
test('portfolio workload enforces authoritative quote, observation and per-side limits',()=>{
  const workload=(frames,controls,book,trace=0)=>({clock:{frame_count:frames}, legs:controls.map(levels=>({
    assumptions:{controls:{levels_per_side:levels},book_levels_per_side:book,trace_max_points:trace},
  }))});
  const exact=workload(120,[8,8,8,8,7,7,7,7],5,60);
  assert.deepEqual(portfolioWorkload(exact).used,{frames:960,levels:24000,trace:480});
  // The per-leg submission ceiling binds before the normal quote-level budget.
  assert.equal(portfolioWorkload(exact).valid,false);
  assert.equal(portfolioWorkload(workload(120,[8,8,8,8,8,7,7,7],5,60)).used.levels,24240);
  assert.equal(portfolioWorkload(workload(61,[4,4,4,4,4,4,4,4],2,61)).valid,false);
  const stress=workload(60,[5,5,5,6],3,60);
  assert.equal(portfolioWorkload(stress,true).used.frames,480);
  assert.equal(portfolioWorkload(stress,true).used.trace,480);
  assert.equal(portfolioWorkload(stress,true).valid,true);
  assert.equal(portfolioWorkload(workload(50,[8,8,8,8],2),true).used.levels,8000);
  assert.equal(portfolioWorkload(workload(50,[8,8,8,8],2),true).valid,true);
  assert.equal(portfolioWorkload(workload(50,[9,8,8,8],2),true).valid,false);
  assert.equal(portfolioWorkload(workload(50,[10],1)).valid,true);
  assert.equal(portfolioWorkload(workload(50,[11],1)).valid,false);
  assert.equal(portfolioWorkload(workload(2,[50],1)).valid,true);
  assert.equal(portfolioWorkload(workload(2,[51],1)).valid,false);
});
test('exact decimal differences and capital sums never depend on binary floats',()=>{
  assert.equal(exactComparison('149994.3702093027','140001.9715612742','-9992.3986480285'),true);
  assert.equal(exactComparison('0.1','0.3','0.20000000000000001'),false);
  assert.equal(exactSum(['0.1','0.2']),'0.3');
  assert.equal(exactAtMost('0.30000000000000001','0.3'),false);
});
test('transient and recovered deficits remain visible',()=>{
  const preview={config:{clock:{start_at:'2026-01-01T00:00:00Z',interval_seconds:1,frame_count:2},
    legs:[{identity}],allocations:[{partition_id:'p',unit}],partitions:[{partition_id:'p',unit}]}};
  const frame=(sequence,deficit)=>({sequence,timestamp:'2026-01-01T00:00:0'+(sequence-1)+'Z',
    legs:[{market_key:'HYPERLIQUID:MAINNET:CORE_PERP::BTC',ending:{equity:'100',worst_case_gross_exposure:'0',spendable_capital:'100'},decisions:[],local_risk_state:'NORMAL'}],
    partitions:[{partition_id:'p',unit,equity:'100',encumbrance_deficit:deficit,reservation_deficit:'0',used_capital:'0',reserved_quote_capital:'0',reserved_margin:'0',spendable_capital:'100'}]});
  const rows=portfolioRiskHistory(preview,[frame(1,'5'),frame(2,'0')]);
  assert.equal(summarizeObservedRisk(rows).events[0].recovered,true);
  assert.equal(summarizeObservedRisk(rows).worst,'KNOWN BREACH');
  assert.throws(()=>portfolioRiskHistory(preview,[frame(1,'0'),frame(1,'0')]));
  const depleted=frame(1,'5');
  depleted.partitions[0].spendable_capital='0';
  depleted.partitions[0].used_capital='5';
  depleted.legs[0].ending.equity='-1';
  depleted.legs[0].local_risk_state='HALT';
  depleted.legs[0].decisions=[{reason:'DEPLETED_EQUITY'}];
  preview.config.risk_limits={max_capital_utilization:'1'};
  const [risk]=portfolioRiskHistory(preview,[depleted,frame(2,'0')]);
  assert.deepEqual(risk.unavailable,['CAPITAL_UTILIZATION:p']);
  assert.deepEqual(risk.breaches,['ENCUMBRANCE_DEFICIT:p','NEGATIVE_EQUITY:HYPERLIQUID:MAINNET:CORE_PERP::BTC']);
  assert.equal(risk.localHalts,1);
  assert.equal(risk.restrictions,1);
  assert.throws(()=>portfolioRiskHistory(preview,[{...depleted,timestamp:'2026-01-01T00:00:00.000001Z'},frame(2,'0')]));
});

test('missing closing conversion cannot mark an observed gross-exposure breach recovered',()=>{
  const fixture=comparisonFixture();
  const eth={...unit,kind:'EXCHANGE_ASSET',symbol:'ETH',asset_reference:'declared:eth'};
  fixture.preview.config.allocations[0].unit=eth;
  fixture.preview.config.partitions[0].unit=eth;
  fixture.preview.config.reporting.conversions=[{source_unit:eth,target_unit:unit,
    target_units_per_source_unit:'2500',valuation_at:'2026-01-01T00:00:00Z'}];
  fixture.preview.config.risk_limits={max_portfolio_gross_exposure:'90000'};
  for (const frame of fixture.baseline.execution.frames) {
    frame.partitions[0].unit=eth;
    frame.legs[0].ending.worst_case_gross_exposure='40';
  }
  const rows=portfolioRiskHistory(fixture.preview,fixture.baseline.execution.frames);
  assert.deepEqual(rows[0].breaches,['PORTFOLIO_GROSS_EXPOSURE']);
  assert.deepEqual(rows[1].unavailable,['PORTFOLIO_GROSS_EXPOSURE']);
  assert.deepEqual(summarizeObservedRisk(rows).events,
    [{reason:'PORTFOLIO_GROSS_EXPOSURE',first:1,last:1,frames:1,recovered:false}]);
});

test('nested import must contain the structures consumed by preview and builder',()=>{
  const bad={network:'MAINNET',portfolio_id:'p',clock:{frame_count:2},legs:[{}],partitions:[{}],allocations:[{}]};
  assert.throws(()=>parseGeneralizedPortfolioDraft(JSON.stringify(bad)),/Enter a portfolio configuration/);
  assert.throws(()=>parseGeneralizedPortfolioDraft('{"reservation_capacity":1e999}'),/finite numbers/);
});

function comparisonFixture() {
  const preview={config:{clock:{start_at:'2026-01-01T00:00:00Z',interval_seconds:1,frame_count:2},
    legs:[{identity}],allocations:[{partition_id:'p',unit}],partitions:[{partition_id:'p',unit}],reporting:{reporting_unit:unit}}};
  const frames=[1,2].map(sequence=>({sequence,timestamp:'2026-01-01T00:00:0'+(sequence-1)+'Z',
    legs:[{market_key:'HYPERLIQUID:MAINNET:CORE_PERP::BTC',ending:{equity:'100',worst_case_gross_exposure:'0',spendable_capital:'100'},decisions:[],local_risk_state:'NORMAL'}],
    partitions:[{partition_id:'p',unit,equity:'100',encumbrance_deficit:'0',reservation_deficit:'0',used_capital:'0',reserved_quote_capital:'0',reserved_margin:'0',spendable_capital:'100'}]}));
  const roles=['REGIME','TOXIC_FLOW','EXECUTION_QUALITY','LIQUIDITY_QUALITY','PERP_CROWDING'];
  const indices=[0,1,2,3,4];
  frames[1].legs[0].agent_fingerprint='a'.repeat(64);
  frames[1].legs[0].authorization_witness={agent_material:{recommendation_indices:indices}};
  const risk=Object.fromEntries(['capital_utilization','maximum_market_concentration','maximum_dex_concentration','maximum_collateral_concentration','max_drawdown_fraction'].map(key=>[key,null]));
  const counts={orders:0,fills:0,local_restricted_frames:0,portfolio_restricted_quotes:0};
  const missing=()=>({status:'UNAVAILABLE',exact_complete_total:null});
  const closing=Object.fromEntries(`equity net_pnl initial_capital allocated_capital unallocated_reserve used_capital
    reserved_quote_capital reserved_margin available_headroom encumbrance_deficit reservation_deficit realized_pnl unrealized_pnl
    native_reconciliation_residual net_funding total_fees gross_exposure signed_notional opening_equity collateral_valuation_effect
    opening_to_closing_initial_capital_revaluation initial_margin maintenance_margin minimum_maintenance_headroom minimum_projected_margin_headroom`
    .split(/\s+/).map(key=>[key,missing()]));
  closing.equity={status:'COMPLETE',exact_complete_total:'100'};
  const event_time=Object.fromEntries('net_funding funding_received funding_paid maker_fees taker_fees total_fees'.split(' ').map(key=>[key,missing()]));
  const arm={execution:{frames,supervisor_recommendations:roles.map(agent=>({agent}))},finance:{
    reporting_unit:unit,markets:[{unit,partition_id:'p'}],risk:{...risk,decision:'NORMAL',known_breaches:[]},
    collateral_valuation_history:[],closing,event_time,...counts}};
  const row={latest_recommendation_sequence:2,latest_recommendation_timestamp:frames[1].timestamp,
    latest_authority_fingerprint:'a'.repeat(64),latest_recommendation_indices:[...indices],roles:roles.map(role=>({role}))};
  const unavailable=metric=>({metric,baseline:null,stressed:null,difference:null,status:'UNAVAILABLE'});
  const comparison=[{metric:'closing.equity',baseline:'100',stressed:'100',difference:'0',status:'COMPARABLE'},
    ...Object.keys(event_time).map(key=>unavailable(`event_time.${key}`)),
    ...Object.keys(closing).filter(key=>key!=='equity').map(key=>unavailable(`closing.${key}`)),
    ...Object.keys(risk).map(metric=>({metric,baseline:null,stressed:null,difference:null,status:'UNAVAILABLE'})),
    ...Object.keys(counts).map(metric=>({metric,baseline:'0',stressed:'0',difference:'0',status:'COMPARABLE'}))];
  return structuredClone({preview,baseline:arm,stressed:arm,agents:{baseline:[row],stressed:[row]},comparison});
}
test('comparison UI rejects duplicate, missing and arithmetically inconsistent metrics',()=>{
  assert.doesNotThrow(()=>validateStressPresentation(comparisonFixture()));
  for (const alter of [
    v=>v.comparison.push(v.comparison[0]),
    v=>v.comparison.pop(),
    v=>v.comparison[0].difference='0.01',
    v=>v.comparison[0].baseline='99',
    v=>v.comparison[0].stressed='101',
    v=>v.comparison[0].baseline='Infinity',
    v=>v.comparison[0].baseline='1e999',
    v=>v.comparison[0].status='UNAVAILABLE',
    v=>{v.comparison[1].baseline='0';v.comparison[1].status='COMPARABLE'},
    v=>{v.comparison[1].metric='unknown.metric'},
    v=>{delete v.baseline.finance.closing.equity;delete v.stressed.finance.closing.equity;v.comparison.shift()},
    v=>v.stressed.finance.markets[0].partition_id='other',
    v=>v.stressed.finance.markets[0].unit={...unit,symbol:'OTHER'},
    v=>v.stressed.finance.markets[0].unit={...unit,asset_reference:'different:identity'},
    v=>v.stressed.execution.frames[0].legs[0].market_key='BTC',
    v=>v.stressed.execution.frames.pop(),
    v=>v.stressed.execution.frames.reverse(),
    v=>v.stressed.finance.risk.known_breaches=null,
    v=>v.stressed.finance.collateral_valuation_history.push({timestamp:'2026-01-01T00:00:00.000001Z',
      unshocked_rate_equity:'100',stressed_rate_equity:'80',valuation_effect:'-20'}),
    v=>v.stressed.finance.collateral_valuation_history.push({timestamp:'2026-01-01T00:00:00Z',
      unshocked_rate_equity:'100',stressed_rate_equity:'80',valuation_effect:'-10'}),
    v=>v.agents.stressed[0].latest_recommendation_indices[0]=99,
    v=>v.agents.stressed[0].latest_recommendation_sequence=1,
    v=>v.stressed.execution.supervisor_recommendations[0].agent='TOXIC_FLOW',
  ]) {
    const v=comparisonFixture();alter(v);assert.throws(()=>validateStressPresentation(v));
  }
});
