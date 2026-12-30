import { useEffect, useRef, useState } from 'react';
import { api } from '../../api/client';
import { assetModels } from '../../types/assetAmm';
import { portfolioLegStatuses } from '../../types/generalizedPortfolio';
import type { GeneralizedPortfolioExecutionResult, GeneralizedPortfolioPreview, PortfolioValuation } from '../../types/generalizedPortfolio';
import { generalizedStressVersion } from '../../types/generalizedPortfolioStress';
import type { GeneralizedPortfolioStressResult, GeneralizedPortfolioStressScenario } from '../../types/generalizedPortfolioStress';
import { generalizedPortfolioRequestByteLimit, generalizedPortfolioRunRequest, parseGeneralizedPortfolioDraft } from '../../utils/generalizedPortfolio';
import { marketUniverseKey } from '../../utils/marketUniverse';
import { exactDecimal } from '../../utils/orderView';
import { researchPaperDefaults } from '../../utils/replayEvidence';
import { Metrics, Panel, StatusBanner } from '../TerminalPrimitives';
import { GeneralizedStressForm, GeneralizedStressSummary } from './GeneralizedPortfolioStress';
import { GeneralizedPortfolioBuilder } from './GeneralizedPortfolioBuilder';
import { PortfolioRiskTimeline, PortfolioEvidenceExport, PortfolioWorkloadPanel, PortfolioCapturedSources } from './InstitutionalPortfolioAnalytics';
import { portfolioWorkload } from '../../utils/institutionalPortfolio';

const words = (value: string) => value.toLowerCase().replaceAll('_', ' ');
const unitName = (symbol: string) => symbol === 'HYPOTHETICAL_QUOTE' ? 'PAPER quote units' : symbol;
const amount = (value: string, unit: string) => `${exactDecimal(value)} ${unitName(unit)}`;

function Cohort({ preview, execution }: { preview: GeneralizedPortfolioPreview;
  execution?: GeneralizedPortfolioExecutionResult['execution'] }) {
  const { config } = preview;
  return <>
    <div className="tableWrap" tabIndex={0} role="region" aria-label="Selected markets">
      <table><caption>Selected markets</caption><thead><tr>
        <th scope="col">Market</th><th scope="col">AMM</th><th scope="col">Scenario</th>
        <th scope="col">Partition</th><th scope="col">Allocation</th><th scope="col">Status</th>
        {execution && <th scope="col">Net P&L</th>}
      </tr></thead><tbody>{config.legs.map(({identity, assumptions}, index) => {
        const allocation = config.allocations[index], leg = execution?.legs[index];
        return <tr key={marketUniverseKey(identity)}>
          <th scope="row">{identity.dex ? `${identity.dex}:` : ''}{identity.instrument_name}</th>
          <td>{assetModels[assumptions.controls.amm_model]}</td><td>{words(assumptions.scenario)}</td>
          <td>{allocation.partition_id}</td><td>{amount(allocation.amount, allocation.unit.symbol)}</td>
          <td>{leg ? portfolioLegStatuses[leg.status] : 'Prepared'}</td>
          {leg && <td>{amount(leg.simulation.vault.net_pnl_quote, assumptions.quote_unit.symbol)}</td>}
        </tr>;
      })}</tbody></table>
    </div>
    <div className="tableWrap" tabIndex={0} role="region" aria-label="Capital partitions">
      <table><caption>Capital partitions</caption><thead><tr>
        <th scope="col">Partition</th><th scope="col">Initial capital</th><th scope="col">Allocated capital</th>
        <th scope="col">Unallocated reserve</th>{execution && <><th scope="col">Ending equity</th>
          <th scope="col">Quote reservations</th><th scope="col">Margin reservations</th><th scope="col">Headroom</th>
          <th scope="col">Gross exposure</th></>}
      </tr></thead><tbody>{preview.accounting.map((entry, index) => {
        const { partition } = entry, final = execution?.partitions[index];
        const symbol = partition.unit.symbol, gross = execution?.exposure.gross.partition_values[index].native.amount;
        return <tr key={partition.partition_id}>
          <th scope="row">{partition.partition_id}</th><td>{amount(partition.initial_capital, symbol)}</td>
          <td>{amount(entry.allocated_capital, symbol)}</td><td>{amount(entry.unallocated_reserve, symbol)}</td>
          {final && <><td>{amount(final.equity, symbol)}</td><td>{amount(final.reserved_quote_capital, symbol)}</td>
            <td>{amount(final.reserved_margin, symbol)}</td><td>{amount(final.available_headroom, symbol)}</td>
            <td>{gross == null ? 'Unavailable' : amount(gross, symbol)}</td></>}
        </tr>;
      })}</tbody></table>
    </div>
  </>;
}

function portfolioValue(value: PortfolioValuation) {
  if (value.status === 'COMPLETE' && value.rounded_complete_total !== null && value.reporting_unit)
    return amount(value.rounded_complete_total, value.reporting_unit.symbol);
  const limitations = [...new Set(value.partition_values.map(row => row.reason))]
    .filter(reason => reason !== 'SAME_UNIT' && reason !== 'EXPLICIT_HYPOTHETICAL_CONVERSION');
  return `Unavailable · ${limitations.length ? limitations.map(words).join(', ') : words(value.status)}`;
}

export function GeneralizedPortfolioSummary({ result, receiptId, jobId }: {
  result: GeneralizedPortfolioExecutionResult; receiptId?: string; jobId?: string;
}) {
  const { preview, execution } = result;
  return <Panel title="Generalized portfolio result" meta={`${preview.config.network} · HYPOTHETICAL PAPER`}>
    <Metrics items={[
      ['Portfolio equity', portfolioValue(execution.equity)], ['Portfolio net P&L', portfolioValue(execution.pnl)],
      ['Portfolio gross exposure', portfolioValue(execution.exposure.gross)],
      ['Scenario clock', `${preview.config.clock.frame_count} frames · ${preview.config.clock.interval_seconds} s interval`],
      ['Modeled start', preview.config.clock.start_at],
    ]}/>
    <Cohort preview={preview} execution={execution}/>
    <PortfolioRiskTimeline preview={preview} baseline={execution.frames} fitKey={result.result_fingerprint}/>
    <PortfolioCapturedSources preview={preview}/>
    <PortfolioEvidenceExport result={result} fingerprint={result.result_fingerprint}/>
    <p className="portfolioIdentifier">Result fingerprint <code>{result.result_fingerprint}</code></p>
    {jobId && <p className="portfolioIdentifier">Research job <code>{jobId}</code></p>}
    {receiptId && <p className="portfolioIdentifier">Receipt ID <code>{receiptId}</code></p>}
  </Panel>;
}

export function GeneralizedPortfolioResearch() {
  const [text, setText] = useState('');
  const [preview, setPreview] = useState<GeneralizedPortfolioPreview>();
  const [completed, setCompleted] = useState<{result: GeneralizedPortfolioExecutionResult; jobId?: string}>();
  const [stress, setStress] = useState<{result: GeneralizedPortfolioStressResult; jobId?: string}>();
  const [pending, setPending] = useState<'preview' | 'run' | 'stress'>();
  const [message, setMessage] = useState('');
  const [builderBusy, setBuilderBusy] = useState(false);
  const draftRevision = useRef(0);
  function changeDraft(value: string) { draftRevision.current++; setText(value); setPreview(undefined); setCompleted(undefined); setStress(undefined); setMessage(''); }
  const abort = useRef<AbortController | undefined>(undefined);
  useEffect(() => () => abort.current?.abort(), []);
  useEffect(() => {
    if (!preview) return;
    const timer = window.setTimeout(() => setPreview(current => current?.binding.preview_fingerprint === preview.binding.preview_fingerprint ? undefined : current), Math.max(0, Date.parse(preview.valid_until) - Date.now()));
    return () => window.clearTimeout(timer);
  }, [preview]);
  const prepared = generalizedPortfolioRunRequest(preview);

  async function submit(mode: 'preview' | 'run' | 'stress', scenario?: GeneralizedPortfolioStressScenario, cancelLatency = 0) {
    const request = mode !== 'preview' ? generalizedPortfolioRunRequest(preview) : undefined;
    if (abort.current || builderBusy || (mode !== 'preview' && (!request || !portfolioWorkload(request.config, mode === 'stress').valid))) return;
    const revision = draftRevision.current;
    const controller = new AbortController();
    abort.current = controller;
    const current = () => !controller.signal.aborted && abort.current === controller && draftRevision.current === revision;
    setPending(mode);
    setCompleted(undefined);
    setStress(undefined);
    setMessage('');
    if (!request) setPreview(undefined);
    try {
      if (request && scenario) {
        const portfolio = scenario.scenario_type === 'DEX_DOWNTIME'
          ? {...request, execution_assumptions: {...researchPaperDefaults(), mode: 'MODELED_CROSSING' as const,
            cancel_latency_ms: cancelLatency, depth_sensitive: true}}
          : request;
        const evidence = await api.generalizedPortfolioStress({contract_version: generalizedStressVersion, portfolio, scenario}, controller.signal);
        if (current()) setStress(evidence);
      } else if (request) {
        const evidence = await api.generalizedPortfolioRun(request, controller.signal);
        if (current()) setCompleted(evidence);
      } else {
        const checked = await api.generalizedPortfolioPreview(parseGeneralizedPortfolioDraft(text), controller.signal);
        if (current()) setPreview(checked);
      }
    } catch (error) {
      if (!current()) return;
      if (mode !== 'stress') setPreview(undefined);
      setMessage(error instanceof TypeError ? 'Local research connection is unavailable.' :
        error instanceof Error ? error.message : 'Generalized portfolio research is unavailable.');
    } finally {
      if (abort.current === controller) {
        abort.current = undefined;
        setPending(undefined);
      }
    }
  }

  return <details className="researchInset generalizedPortfolio">
    <summary>Generalized portfolio execution</summary>
    <div className="portfolioActions stack">
      <GeneralizedPortfolioBuilder text={text} change={changeDraft} disabled={!!pending} onBusy={setBuilderBusy}/>
      <details><summary>Advanced configuration import / JSON</summary>
        <label>Generalized portfolio configuration JSON
          <textarea rows={6} value={text} maxLength={generalizedPortfolioRequestByteLimit} disabled={!!pending || builderBusy}
            onChange={e => changeDraft(e.target.value)}/>
        </label>
      </details>
      <div className="actions">
        <button type="button" disabled={!!pending || builderBusy || !text.trim()} onClick={() => void submit('preview')}>
          Validate generalized portfolio
        </button>
        <button type="button" disabled={!!pending || builderBusy || !prepared || !portfolioWorkload(prepared.config).valid} onClick={() => void submit('run')}>
          Run generalized PAPER portfolio
        </button>
        {pending && <button type="button" onClick={() => {
          abort.current?.abort(); abort.current = undefined;
          setPending(undefined); setPreview(undefined);
          setMessage(pending !== 'preview' ? 'Stopped waiting. An admitted job can continue in Research History.' : 'Stopped waiting.');
        }}>Stop waiting</button>}
      </div>
      <p role="status">{pending === 'run' ? 'Coordinated PAPER simulation in progress.' :
        pending === 'stress' ? 'Coordinated baseline and stress simulations in progress.' :
        pending ? 'Validating selected markets and capital assumptions.' : completed ? 'Coordinated PAPER simulation completed.' :
        stress ? 'Baseline and stress simulations completed.' :
        prepared ? `Configuration prepared until ${preview?.valid_until}.` : 'Validate the configuration before running.'}</p>
      {message && <StatusBanner>{message}</StatusBanner>}
      {completed ? <GeneralizedPortfolioSummary {...completed}/> : preview && <Cohort preview={preview}/>}
      {preview && <PortfolioWorkloadPanel draft={preview.config}/>}
      {preview && <GeneralizedStressForm key={preview.binding.preview_fingerprint} preview={preview} disabled={!!pending || builderBusy || !prepared || !portfolioWorkload(preview.config, true).valid}
        run={(scenario, cancelLatency) => void submit('stress', scenario, cancelLatency)}/>}
      {stress && <GeneralizedStressSummary {...stress}/>}
    </div>
  </details>;
}
