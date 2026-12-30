import { useId, useState } from 'react';
import { generalizedStressScenarios, generalizedStressTransformation } from '../../types/generalizedPortfolioStress';
import type { GeneralizedPortfolioStressResult, GeneralizedPortfolioStressScenario, InstrumentShock,
  MarketSupervision, PortfolioStressArm, StressKind } from '../../types/generalizedPortfolioStress';
import type { GeneralizedPortfolioPreview } from '../../types/generalizedPortfolio';
import type { MarketUniverseIdentity } from '../../types/marketUniverse';
import { marketUniverseKey } from '../../utils/marketUniverse';
import { exactDecimal } from '../../utils/orderView';
import { Metrics, Panel } from '../TerminalPrimitives';
import { PortfolioRiskTimeline, PortfolioEvidenceExport, PortfolioStressContributions, PortfolioCapturedSources } from './InstitutionalPortfolioAnalytics';

const words = (value: string) => value.toLowerCase().replaceAll('_', ' ');
const name = (identity: MarketUniverseIdentity) => `${identity.dex ? `${identity.dex}:` : ''}${identity.instrument_name}`;
const amount = (value: string | null | undefined) => value == null ? 'Unavailable' : exactDecimal(value);
const counts = (rows: Record<string, number>) => Object.entries(rows).map(([state, n]) => `${words(state)} (${n})`).join(', ');
const decimalPattern = '-?[0-9]+(?:[.][0-9]+)?';

export function GeneralizedStressForm({preview, disabled, run}: {preview: GeneralizedPortfolioPreview; disabled: boolean;
  run: (scenario: GeneralizedPortfolioStressScenario, cancelLatency: number) => void}) {
  const id = useId();
  const [kind, setKind] = useState<StressKind>('PRICE_GAP');
  const [onset, setOnset] = useState('1');
  const [duration, setDuration] = useState('1');
  const [recovery, setRecovery] = useState<GeneralizedPortfolioStressScenario['recovery_profile']>('STEP_TO_BASELINE');
  const [instruments, setInstruments] = useState<Record<string, InstrumentShock>>({});
  const [namespaces, setNamespaces] = useState<string[]>([]);
  const [collateral, setCollateral] = useState<Record<string, string>>({});
  const [leader, setLeader] = useState('');
  const [concentration, setConcentration] = useState('0.1');
  const [cancelLatency, setCancelLatency] = useState('1000');
  const liquidity = kind === 'LIQUIDITY_SHOCK';
  const downtime = kind === 'DEX_DOWNTIME';
  const devaluation = kind === 'COLLATERAL_DEVALUATION';
  const concentrated = kind === 'CONCENTRATION_STRESS';
  const transmission = kind === 'LEADER_TRANSMISSION';
  const useInstruments = !downtime && !devaluation && !concentrated;
  const selected = Object.values(instruments);
  const needTwo = kind === 'CORRELATED_SELLOFF' || transmission;
  const partitionShocks = Object.entries(collateral).filter(([, value]) => value.length > 0);
  const submitDisabled = (useInstruments && selected.length < (needTwo ? 2 : 1)) ||
    (downtime && !namespaces.length) || (transmission && !instruments[leader]) || (devaluation && !partitionShocks.length);
  const update = (key: string, changes: Partial<InstrumentShock>) => setInstruments(current =>
    ({...current, [key]: {...current[key], ...changes}}));

  return <details className="researchInset">
    <summary>Configure generalized portfolio stress</summary>
    <form className="stack generalizedStressForm" aria-labelledby={id} onSubmit={event => {
      event.preventDefault();
      if (disabled || submitDisabled) return;
      run({transformation_version: generalizedStressTransformation, scenario_type: kind, onset_frame: Number(onset),
        duration_frames: Number(duration), recovery_profile: downtime ? 'STEP_TO_BASELINE' : recovery,
        instrument_shocks: useInstruments ? selected : [], namespace_shocks: downtime ? namespaces.map(dex => ({dex})) : [],
        partition_shocks: partitionShocks.map(([partition_id, multiplier]) => ({partition_id, multiplier})),
        leader_market_key: transmission ? leader : null, concentration_decline_fraction: concentrated ? concentration : null,
      }, downtime ? Number(cancelLatency) : 0);
    }}>
      <h3 id={id}>Hypothetical scenario</h3>
      <fieldset className="stack" disabled={disabled}>
        <label>Shock type <select value={kind} onChange={e => {
          setKind(e.target.value as StressKind); setInstruments({}); setLeader('');
        }}>{Object.entries(generalizedStressScenarios).map(([key, label]) => <option key={key} value={key}>{label}</option>)}</select></label>
        <div className="actions">
          <label>Unchanged frames before onset <input type="number" required min={1} max={preview.config.clock.frame_count - 1}
            value={onset} onChange={e => setOnset(e.target.value)}/></label>
          <label>Shock duration in frames <input type="number" required min={recovery === 'LINEAR_TO_BASELINE' && !downtime ? 2 : 1}
            max={preview.config.clock.frame_count - Number(onset)} value={duration} onChange={e => setDuration(e.target.value)}/></label>
          {!downtime && <label>Recovery <select value={recovery} onChange={e =>
            setRecovery(e.target.value as GeneralizedPortfolioStressScenario['recovery_profile'])}>
            <option value="STEP_TO_BASELINE">Step to baseline</option><option value="LINEAR_TO_BASELINE">Linear to baseline</option>
          </select></label>}
        </div>
        {useInstruments && <fieldset className="stack">
          <legend>Market shock targets</legend>
          {preview.config.legs.map(({identity}) => {
            const key = marketUniverseKey(identity), label = name(identity), row = instruments[key];
            const magnitude = kind === 'FUNDING_STRESS' ? 'Additive funding rate' : liquidity ? 'Depth multiplier' :
              transmission && leader !== key ? 'Transmission coefficient' : 'Signed price fraction';
            return <div key={key} className="actions">
              <label className="portfolioToggle"><input type="checkbox" checked={!!row} onChange={e => {
                if (e.target.checked) update(key, {market_key: key, magnitude: liquidity ? '0.5' :
                  kind === 'FUNDING_STRESS' ? '0.0005' : '-0.1'});
                else setInstruments(current => Object.fromEntries(Object.entries(current).filter(([market]) => market !== key)));
              }}/>{label}</label>
              {row && <><label>{magnitude} for {label} <input inputMode="decimal" required pattern={decimalPattern}
                value={row.magnitude} onChange={e => update(key, {magnitude: e.target.value})}/></label>
              {transmission && leader !== key && <label>Lag frames for {label}<input type="number" min={0}
                max={Math.max(0, preview.config.clock.frame_count - Number(onset) - Number(duration))} value={row.lag_frames ?? 0}
                onChange={e => update(key, {lag_frames: Number(e.target.value)})}/></label>}
              {liquidity && <><label>Spread multiplier for {label}<input inputMode="decimal" pattern={decimalPattern}
                value={row.spread_multiplier ?? ''} onChange={e => update(key, {spread_multiplier: e.target.value || null})}/></label>
                <label>Book levels per side for {label}<input type="number" min={1} max={5} value={row.max_book_levels ?? ''}
                  onChange={e => update(key, {max_book_levels: e.target.value ? Number(e.target.value) : null})}/></label></>}
              </>}
            </div>;
          })}
          {transmission && <label>Leader market <select required value={leader} onChange={e => {
            setLeader(e.target.value);
            if (instruments[e.target.value]) update(e.target.value, {lag_frames: 0});
          }}><option value="">Choose a leader</option>{preview.config.legs.filter(leg => instruments[marketUniverseKey(leg.identity)])
            .map(({identity}) => <option key={marketUniverseKey(identity)} value={marketUniverseKey(identity)}>{name(identity)}</option>)}
          </select></label>}
        </fieldset>}
        {downtime && <fieldset className="stack"><legend>DEX downtime targets</legend>
          {[...new Set(preview.config.legs.map(leg => leg.identity.dex))].map(dex => <label className="portfolioToggle" key={dex}>
            <input type="checkbox" checked={namespaces.includes(dex)} onChange={e => setNamespaces(current =>
              e.target.checked ? [...current, dex] : current.filter(value => value !== dex))}/>{dex || 'Core'}
          </label>)}
          <label>Modeled cancellation latency (ms) <input type="number" min={0} max={60000} required value={cancelLatency}
            onChange={e => setCancelLatency(e.target.value)}/></label>
        </fieldset>}
        {concentrated && <label>Concentrated market decline fraction <input inputMode="decimal" pattern={decimalPattern}
          required value={concentration} onChange={e => setConcentration(e.target.value)}/></label>}
        <fieldset className="stack"><legend>Reporting valuation multipliers</legend>
          {preview.config.partitions.map(partition => <label key={partition.partition_id}>
            {partition.partition_id} ({partition.unit.symbol}) <input inputMode="decimal" pattern={decimalPattern}
              placeholder="Unchanged" value={collateral[partition.partition_id] ?? ''}
              onChange={e => setCollateral({...collateral, [partition.partition_id]: e.target.value})}/>
          </label>)}
        </fieldset>
        <button type="submit" disabled={submitDisabled}>Run baseline and stress</button>
      </fieldset>
    </form>
  </details>;
}

function MarketEvidence({ title, rows, arm }: {title: string; rows: MarketSupervision[]; arm: PortfolioStressArm}) {
  return <details>
    <summary>{title} market evidence</summary>
    {rows.map((market, i) => {
      const finance = arm.finance.markets[i];
      return <section key={marketUniverseKey(market.identity)} aria-label={`${title} evidence for ${name(market.identity)}`}>
        <h4>{name(market.identity)}</h4>
        <p>Partition {finance.partition_id} · {finance.unit.symbol} · Margin {words(finance.margin_status)}
          {finance.margin_reason && ` · ${words(finance.margin_reason)}`}</p>
        <Metrics items={[
          ['Ending equity', amount(finance.ending_equity)], ['Realized P&L', amount(finance.realized_pnl)],
          ['Unrealized P&L', amount(finance.unrealized_pnl)], ['Net P&L', amount(finance.net_pnl)],
          ['Funding received', amount(finance.event_native.funding_received)], ['Funding paid', amount(finance.event_native.funding_paid)],
          ['Net funding', amount(finance.event_native.net_funding)], ['Maker fees', amount(finance.event_native.maker_fees)],
          ['Taker fees', amount(finance.event_native.taker_fees)],
        ]}/>
        {finance.margin && <><p>Modeled margin · {finance.margin.unit.symbol}</p><Metrics items={[
          ['Initial margin', amount(finance.margin.current.initial)], ['Maintenance margin', amount(finance.margin.current.maintenance)],
          ['Maintenance headroom', amount(finance.margin.maintenance_headroom)], ['Projected headroom', amount(finance.margin.projected_headroom)],
        ]}/></>}
        <p>Local firewall states {counts(market.local_risk_states)} · Local restrictions {counts(market.local_reasons) || 'None'}</p>
        <p>Portfolio coordination restrictions {counts(market.portfolio_restrictions) || 'None'}</p>
        <p>Final authorized quote levels {market.final_authorized_quote_levels} · Modeled orders {market.modeled_order_submissions} · Fills {market.modeled_fills}</p>
        <details><summary>Five supervisory recommendations</summary>
          {market.latest_recommendation_timestamp && <p>Latest retained frame {market.latest_recommendation_sequence} · {market.latest_recommendation_timestamp} · <code>{market.latest_authority_fingerprint}</code></p>}
          <ul>{market.roles.map((role, index) => {
            const recommendation = arm.execution.supervisor_recommendations[market.latest_recommendation_indices[index]];
            return <li key={role.role}>{words(role.role)} · {counts(role.states) || 'Unavailable'}
              {role.unavailable_frames > 0 && ` · ${role.unavailable_frames} unavailable frames`}
              {recommendation && <> · {words(recommendation.health)} · Confidence {amount(recommendation.confidence)} · {recommendation.implementation_version}
                <p>Spread ×{amount(recommendation.spread_multiplier)} · Bid size ×{amount(recommendation.bid_size_multiplier)} · Ask size ×{amount(recommendation.ask_size_multiplier)}</p>
                <p>{recommendation.reasons.join(' · ')}</p></>}
            </li>;
          })}</ul>
        </details>
        <p>Predictive SHADOW · {words(market.shadow.status)}{market.shadow.state && ` · ${words(market.shadow.state)}`} · {market.shadow.limitation}</p>
      </section>;
    })}
  </details>;
}

export function GeneralizedStressSummary({result, jobId, receiptId}: {result: GeneralizedPortfolioStressResult;
  jobId?: string; receiptId?: string}) {
  const {agents, baseline, stressed, preview} = result;
  return <Panel title="Generalized portfolio stress comparison" meta="HYPOTHETICAL PAPER">
    <Metrics items={[
      ['Scenario', generalizedStressScenarios[result.scenario.scenario_type]], ['Matched pre-stress frames', result.pre_stress_frames],
      ['Baseline portfolio risk (closing)', baseline.finance.risk.decision], ['Stressed portfolio risk (closing)', stressed.finance.risk.decision],
    ]}/>
    {(baseline.finance.risk.known_breaches.length > 0 || stressed.finance.risk.known_breaches.length > 0) &&
      <p>Known baseline breaches {baseline.finance.risk.known_breaches.join(', ') || 'None'} · Known stress breaches {stressed.finance.risk.known_breaches.join(', ') || 'None'}</p>}
    <div className="tableWrap" tabIndex={0} role="region" aria-label="Comparable portfolio metrics">
      <table><caption>Comparable portfolio metrics</caption><thead><tr>
        <th scope="col">Metric</th><th scope="col">Baseline</th><th scope="col">Stress</th><th scope="col">Change</th>
      </tr></thead><tbody>{result.comparison.map(row => <tr key={row.metric}>
        <th scope="row">{words(row.metric).replace('.', ' · ')}{row.metric.includes('.') && baseline.finance.reporting_unit &&
          ` (${baseline.finance.reporting_unit.symbol})`}</th>
        <td>{amount(row.baseline)}</td><td>{amount(row.stressed)}</td><td>{amount(row.difference)}</td>
      </tr>)}</tbody></table>
    </div>
    {agents.markets_with_more_portfolio_restrictions.length > 0 && <p>Increased portfolio restrictions · {preview.config.legs
      .filter(leg => agents.markets_with_more_portfolio_restrictions.includes(marketUniverseKey(leg.identity)))
      .map(leg => name(leg.identity)).join(', ')}</p>}
    <PortfolioRiskTimeline preview={preview} baseline={baseline.execution.frames} stressed={stressed.execution.frames}
      closingBaseline={baseline.finance.risk.decision} closingStress={stressed.finance.risk.decision} fitKey={result.result_fingerprint}
      collateralHistory={stressed.finance.collateral_valuation_history}/>
    <PortfolioStressContributions result={result}/>
    <PortfolioCapturedSources preview={preview}/>
    <PortfolioEvidenceExport result={result} fingerprint={result.result_fingerprint}/>
    <MarketEvidence title="Baseline" rows={agents.baseline} arm={baseline}/>
    <MarketEvidence title="Stress" rows={agents.stressed} arm={stressed}/>
    <details><summary>Three observational advisers</summary>
      {agents.advisers.map(row => <section key={marketUniverseKey(row.identity)} aria-label={`Advisers for ${name(row.identity)}`}>
        <h4>{name(row.identity)}</h4>
        <p>Source observed {row.source_observed_at} · Qualified at {row.evaluated_at} until {row.valid_until} · <code>{row.source_generation}</code></p>
        <ul>
          <li>Market Eligibility · {words(row.market_eligibility.status)} · {row.market_eligibility.reasons.join(' · ')}</li>
          <li>Funding/Basis · {words(row.funding_basis_availability)} · {row.funding_basis.reasons.join(' · ')}</li>
          <li>Quote Economics · {words(row.quote_economics_availability)} · {row.quote_economics.reasons.join(' · ')}</li>
        </ul>
      </section>)}
      {agents.limitations.map(limit => <p key={limit}>{limit}</p>)}
    </details>
    <p className="portfolioIdentifier">Scenario fingerprint <code>{result.scenario_fingerprint}</code></p>
    <p className="portfolioIdentifier">Result fingerprint <code>{result.result_fingerprint}</code></p>
    {jobId && <p className="portfolioIdentifier">Research job <code>{jobId}</code></p>}
    {receiptId && <p className="portfolioIdentifier">Receipt ID <code>{receiptId}</code></p>}
  </Panel>;
}
