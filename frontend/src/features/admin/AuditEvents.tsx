import { useEffect, useState } from "react";
import { Activity, RefreshCw } from "lucide-react";

import { apiRequest, ApiError } from "../../api/client";
import { apiEndpoints } from "../../api/endpoints";

interface AuditEvent {
  id: string;
  actor: string;
  action: string;
  entity_type: string;
  object_id: string;
  metadata: Record<string, unknown>;
  created_at: string;
}

export function AuditEvents() {
  const [events, setEvents] = useState<AuditEvent[]>([]);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  async function load() {
    setLoading(true); setError("");
    try { setEvents(await apiRequest<AuditEvent[]>(apiEndpoints.audit)); }
    catch (caught) { setError(caught instanceof ApiError ? caught.message : "Could not load audit history."); }
    finally { setLoading(false); }
  }

  useEffect(() => { void load(); }, []);

  return (
    <section className="panel admin-panel">
      <div className="panel-heading"><div><p className="eyebrow">TRACEABLE OPERATIONS</p><h2>Recent activity</h2></div><span className="panel-icon"><Activity size={18} /></span></div>
      <div className="toolbar-row"><p className="panel-description">Append-only events for authentication, account management, roster imports and registration decisions.</p><button className="secondary-button" type="button" onClick={() => void load()}><RefreshCw size={14} /> Refresh</button></div>
      {error && <div className="form-alert form-alert-error" role="alert">{error}</div>}
      {loading ? <div className="empty-panel">Loading recent events…</div> : events.length === 0 ? <div className="empty-panel">No activity has been recorded yet.</div> : <div className="audit-list">
        {events.map((event) => <article className="audit-row" key={event.id}><span className="audit-dot" /><div className="audit-copy"><strong>{event.action.replaceAll(".", " · ").replaceAll("_", " ")}</strong><small>{event.actor} · {event.entity_type}{event.object_id ? ` · ${event.object_id.slice(0, 12)}` : ""}</small></div><time>{new Date(event.created_at).toLocaleString()}</time></article>)}
      </div>}
      <p className="fine-print">Showing up to 100 latest events. Audit details are read-only and are not user-editable.</p>
    </section>
  );
}
