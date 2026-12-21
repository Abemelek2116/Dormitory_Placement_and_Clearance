import { Activity, AlertCircle, CheckCircle2, Database, Server, Wifi } from "lucide-react";
import { useQuery } from "@tanstack/react-query";

import { ApiError, getSystemHealth } from "../api/health";

type IndicatorState = "checking" | "healthy" | "unavailable";

function StatusIndicator({ label, state }: { label: string; state: IndicatorState }) {
  const isHealthy = state === "healthy";
  const isChecking = state === "checking";
  const Icon = isChecking ? Activity : isHealthy ? CheckCircle2 : AlertCircle;

  return (
    <div className="status-row">
      <span className={`status-icon ${isHealthy ? "is-healthy" : isChecking ? "is-checking" : "is-down"}`}>
        <Icon size={16} aria-hidden="true" />
      </span>
      <span className="status-label">{label}</span>
      <span className={`status-value ${isHealthy ? "text-emerald" : isChecking ? "text-muted" : "text-warning"}`}>
        {isHealthy ? "Operational" : isChecking ? "Checking" : "Unavailable"}
      </span>
    </div>
  );
}

export function HealthCard() {
  const healthQuery = useQuery({
    queryKey: ["system-health"],
    queryFn: getSystemHealth,
    refetchInterval: 15_000,
    retry: false,
  });

  const failedPayload = healthQuery.error instanceof ApiError ? healthQuery.error.payload : null;
  const failedHealth =
    failedPayload && typeof failedPayload === "object" ? failedPayload as { application?: string; database?: string } : null;
  const appState: IndicatorState = healthQuery.isPending
    ? "checking"
    : healthQuery.data?.application === "ok" || failedHealth?.application === "ok"
      ? "healthy"
      : "unavailable";
  const dbState: IndicatorState = healthQuery.isPending
    ? "checking"
    : healthQuery.data?.database === "ok" || failedHealth?.database === "ok"
      ? "healthy"
      : "unavailable";

  return (
    <section className="panel health-panel" aria-labelledby="health-title">
      <div className="panel-heading">
        <div>
          <p className="eyebrow">LIVE ENVIRONMENT CHECK</p>
          <h2 id="health-title">Service health</h2>
        </div>
        <span className="panel-icon"><Activity size={19} aria-hidden="true" /></span>
      </div>
      <div className="health-list">
        <StatusIndicator label="Django API" state={appState} />
        <StatusIndicator label="PostgreSQL" state={dbState} />
      </div>
      <div className="health-footer">
        <span>
          {healthQuery.isPending
            ? "Checking the local services…"
            : healthQuery.isError
              ? healthQuery.error.message
              : "Health endpoint responding successfully."}
        </span>
        <button className="text-button" type="button" onClick={() => void healthQuery.refetch()}>
          Refresh
        </button>
      </div>
    </section>
  );
}

export function FoundationSummary() {
  return (
    <section className="summary-grid" aria-label="Technology foundation">
      <div className="summary-item">
        <span className="summary-icon"><Server size={18} aria-hidden="true" /></span>
        <span className="summary-copy"><strong>Django</strong><small>Application API</small></span>
      </div>
      <div className="summary-item">
        <span className="summary-icon"><Database size={18} aria-hidden="true" /></span>
        <span className="summary-copy"><strong>PostgreSQL</strong><small>Relational data</small></span>
      </div>
      <div className="summary-item">
        <span className="summary-icon"><Wifi size={18} aria-hidden="true" /></span>
        <span className="summary-copy"><strong>React</strong><small>Web interface</small></span>
      </div>
    </section>
  );
}
