import { useEffect, useState } from "react";
import { api } from "../../api/client";
import { Badge } from "../Badge";
import { Metrics, Panel, StatusBanner } from "../TerminalPrimitives";

const states = {
  BLOCKED: "Blocked", DEGRADED: "Degraded", DRAINING: "Draining",
  INCOMPATIBLE: "Incompatible version", MISSING: "No published backup",
  QUARANTINED: "Quarantined", RESTORE_REVIEW_REQUIRED: "Restore review required",
  UNAVAILABLE: "Unavailable", UNCONFIGURED: "Unconfigured", VERIFIED: "Verified",
} as const;

const reasons: Record<string, string> = {
  EVIDENCE_INCONSISTENT: "Local storage evidence failed validation.",
  EVIDENCE_MISSING: "Required evidence is missing.",
  FILESYSTEM_UNAVAILABLE: "Private local storage could not be opened.",
  GENERATION_READ_ONLY: "A sealed generation requires recovered read-only review.",
  HISTORICAL_BUNDLE_INCOMPLETE: "A historical dataset requirement or integrity manifest is missing.",
  INDEPENDENT_RECONCILIATION_REQUIRED: "Current account evidence requires independent reconciliation.",
  OWNER_BUSY: "Another local process holds the storage lease.",
  ROOTS_OVERLAP: "Configure separate, non-nested storage directories.",
  SCHEMA_INCOMPATIBLE: "The store schema is incompatible with this release.",
  APPLICATION_VERSION_INCOMPATIBLE: "The backup requires a different application version.",
  BACKUP_VERSION_INCOMPATIBLE: "The backup format is incompatible with this release.",
  UNEXPECTED_STORE_ENTRY: "An unfinished or unexpected storage entry needs offline review.",
  STORE_OWNER_UNAVAILABLE: "The backend could not open this store.",
  VENUE_BINDING_REQUIRED: "The venue journal requires its pinned local identity.",
  WAL_CHECKPOINT_REQUIRED: "The original journal owner must verify and checkpoint the WAL.",
};

const storeLabels = {
  research: "Research receipt store",
  historical: "Historical Replay vault",
  venue: "Venue intent journal",
} as const;

const countLabels: Record<keyof typeof storeLabels, Array<[string, string]>> = {
  research: [["jobs", "Retained jobs"], ["pending", "Pending jobs"], ["interrupted", "Interrupted jobs"],
    ["unverifiable", "Unverifiable receipts"], ["unindexed", "Unindexed files"]],
  historical: [["datasets", "Datasets"], ["verified_manifests", "Verified manifests"], ["legacy_datasets", "Legacy datasets"], ["pending_manifests", "Pending manifests"]],
  venue: [["unresolved_intent_count", "Unresolved intents"], ["unknown_exposure_count", "Unknown exposure"],
    ["cancel_uncertainty_count", "Cancellation uncertainty"], ["pending_accounting_count", "Pending accounting"],
    ["unmanaged_order_count", "Unmanaged orders"]],
};

type EvidenceState = keyof typeof states;
type StoreStatus = {
  state: EvidenceState;
  configured: boolean;
  schema: string;
  verified_at?: string | null;
  code?: string | null;
  counts: Record<string, number | null>;
};
export type RecoveryReport = {
  contract_version: "phase194-status-v1";
  application_version: string;
  state: EvidenceState;
  mode: "ORDINARY" | "RECOVERED_READ_ONLY";
  verified_at: string;
  compatibility: "SUPPORTED" | "INCOMPATIBLE" | "UNKNOWN";
  recovery_code?: string | null;
  stores: Record<keyof typeof storeLabels, StoreStatus>;
  backup: { state: EvidenceState; code?: string; captured_at?: string; verified_at?: string; incomplete_stages?: number };
};

function reason(code?: string | null) {
  return code ? (reasons[code] ?? "Local recovery verification did not complete.") : null;
}

function LocalTime({ value }: { value: string }) {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? "Unavailable" : (
    <time dateTime={value} title={value}>
      {date.toLocaleString(undefined, { dateStyle: "medium", timeStyle: "medium" })}
    </time>
  );
}

export function RecoveryStatus() {
  const [request, setRequest] = useState(0);
  const [report, setReport] = useState<RecoveryReport>();
  const [state, setState] = useState<"loading" | "loaded" | "unavailable">("loading");
  const [copyMessage, setCopyMessage] = useState("");
  useEffect(() => {
    const controller = new AbortController();
    api.recoveryStatus(controller.signal).then((result) => {
      if (controller.signal.aborted) return;
      setReport(result);
      setState("loaded");
    }).catch(() => {
      if (controller.signal.aborted) return;
      setReport(undefined);
      setState("unavailable");
    });
    return () => controller.abort();
  }, [request]);

  function refresh() {
    if (state === "loading") return;
    setCopyMessage("");
    setState("loading");
    setRequest(value => value + 1);
  }

  async function copy() {
    if (!report) return;
    try {
      // Copy the redacted contract returned by the local diagnostic endpoint.
      await navigator.clipboard.writeText(JSON.stringify(report, null, 2));
      setCopyMessage("Recovery summary copied.");
    } catch {
      setCopyMessage("Clipboard unavailable.");
    }
  }

  return (
    <Panel className="recoveryPanel" title="System Recovery & Storage" meta="Local storage evidence · read-only">
      <div className="recoveryContent">
        <div className="operationsActions">
          <button aria-disabled={state === "loading"} onClick={refresh}>Refresh recovery status</button>
          {report && <button onClick={() => void copy()}>Copy diagnostic summary</button>}
        </div>
        <p className="localPreferenceFeedback" role="status">
          {copyMessage || (state === "loading" ? "Checking local recovery evidence…" :
            state === "unavailable" ? "Recovery status unavailable. Refresh after the local backend reconnects." :
              report ? <>Storage check complete · <LocalTime value={report.verified_at} /></> : "")}
        </p>
        {report && <>
          <Metrics items={[
            ["Overall status", states[report.state]],
            ["Operating mode", report.mode === "RECOVERED_READ_ONLY" ? "Recovered · read-only" : "Ordinary"],
            ["Application version", report.application_version],
            ["Upgrade / schema compatibility", { SUPPORTED: "Supported", INCOMPATIBLE: "Incompatible", UNKNOWN: "Unconfirmed" }[report.compatibility]],
          ]} />
          {report.mode === "RECOVERED_READ_ONLY" && <StatusBanner>
            Restored evidence requires offline review. New research, Start and Resume are blocked.
            {report.recovery_code && ` ${reason(report.recovery_code)}`}
          </StatusBanner>}
          <div className="recoveryGrid">
            {(Object.keys(storeLabels) as Array<keyof typeof storeLabels>).map((key) => {
              const store = report.stores[key];
              return <div className="researchInset" key={key}>
                <h3>{storeLabels[key]}</h3>
                <Badge tone={store.state === "VERIFIED" ? "blue" : "warn"}>{states[store.state]}</Badge>
                {store.configured && <p className="muted">{store.schema}</p>}
                {store.verified_at && <p className="muted">Validated <LocalTime value={store.verified_at} /></p>}
                {reason(store.code) && <p>{reason(store.code)}</p>}
                {key === "venue" && <p>Signed TESTNET blocked.</p>}
                {key === "research" && store.state === "VERIFIED" && <p>Completed receipts are read-only historical evidence.</p>}
                {key === "historical" && store.state === "VERIFIED" && <p>Local integrity checks cover stored dataset bytes and manifests.</p>}
                {Object.keys(store.counts).length > 0 && <Metrics items={countLabels[key].map(([field, label]) =>
                  [label, store.counts[field] ?? "Unavailable"]
                )} />}
              </div>;
            })}
            <div className="researchInset">
              <h3>Last validated backup</h3>
              <Badge tone={report.backup.state === "VERIFIED" ? "blue" : "warn"}>{states[report.backup.state]}</Badge>
              {report.backup.verified_at && <p>Verified <LocalTime value={report.backup.verified_at} /></p>}
              {report.backup.captured_at && <p>Captured <LocalTime value={report.backup.captured_at} /></p>}
              {!!report.backup.incomplete_stages && <p>Incomplete backup stages {report.backup.incomplete_stages}</p>}
              {reason(report.backup.code) && <p>{reason(report.backup.code)}</p>}
            </div>
          </div>
        </>}
        <details className="researchInset">
          <summary>Open recovery instructions</summary>
          <ol>
            <li>Stop the local backend gracefully and wait for the research worker and storage reads to finish.</li>
            <li>From the backend directory, run <code>python -m app.recovery preflight</code> and <code>python -m app.recovery backup</code>.</li>
            <li>Use <code>python -m app.recovery --help</code> for verification, staged restore and upgrade rehearsal.
              Follow <code>docs/PHASE19_RECOVERY_RUNBOOK.md</code> for private directories and offline review.</li>
          </ol>
        </details>
      </div>
    </Panel>
  );
}
