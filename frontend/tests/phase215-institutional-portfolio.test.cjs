const assert = require('node:assert/strict');
const test = require('node:test');
const path = require('node:path');
const { portfolioWorkload, exactComparison, exactSum, exactAtMost, summarizeObservedRisk, portfolioRiskHistory } =
  require(path.join(process.env.TERMINAL_TEST_BUILD,'utils/institutionalPortfolio.js'));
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
});
