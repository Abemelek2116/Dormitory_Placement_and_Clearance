import { useEffect, useState } from "react";
import { Check, RefreshCw, X } from "lucide-react";

import { apiRequest, ApiError } from "../../api/client";
import { apiEndpoints } from "../../api/endpoints";

interface RegistrationRequestRow {
  id: string;
  reference: string;
  student_id: string;
  full_name: string;
  department: string;
  batch: string;
  gender: string;
  status: string;
  internal_reason: string;
  submitted_at: string;
  review_note: string;
}

export function RegistrationReview() {
  const [rows, setRows] = useState<RegistrationRequestRow[]>([]);
  const [notes, setNotes] = useState<Record<string, string>>({});
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busyId, setBusyId] = useState("");
  const [filter, setFilter] = useState("OPEN");

  async function load() {
    setError("");
    try {
      const query = filter === "OPEN" ? "?status=PENDING_ACTIVATION" : filter === "ALL" ? "" : `?status=${filter}`;
      setRows(await apiRequest<RegistrationRequestRow[]>(`${apiEndpoints.registrationRequests}${query}`));
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Could not load registration requests.");
    }
  }

  useEffect(() => { void load(); }, [filter]);

  async function decide(row: RegistrationRequestRow, decision: "approve" | "reject") {
    setBusyId(row.id);
    setError("");
    setNotice("");
    try {
      await apiRequest(`/api/v1/admin/registration-requests/${row.id}/decision/`, {
        method: "POST",
        json: { decision, note: notes[row.id] ?? "" },
      });
      setNotice(decision === "approve"
        ? `${row.student_id} was activated. The account can now sign in.`
        : `${row.student_id} was rejected. The official roster record was not deleted.`);
      await load();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "The registration decision failed.");
    } finally {
      setBusyId("");
    }
  }

  return (
    <section className="panel admin-panel">
      <div className="panel-heading"><div><p className="eyebrow">ACCOUNT ACTIVATION</p><h2>Registration review</h2></div><span className="panel-icon"><RefreshCw size={18} /></span></div>
      <div className="toolbar-row">
        <p className="panel-description">Only matched student accounts can be activated. Unmatched submissions remain restricted exceptions.</p>
        <select className="compact-select" value={filter} onChange={(event) => setFilter(event.target.value)} aria-label="Filter registration requests"><option value="OPEN">Awaiting activation</option><option value="NEEDS_REVIEW">Needs review</option><option value="APPROVED">Approved</option><option value="REJECTED">Rejected</option><option value="SUPERSEDED">Superseded</option><option value="ALL">All requests</option></select>
      </div>
      {error && <div className="form-alert form-alert-error" role="alert">{error}</div>}
      {notice && <div className="form-alert form-alert-success" role="status">{notice}</div>}
      {rows.length === 0 ? <div className="empty-panel">No registration requests are available for this filter.</div> : <div className="request-list">
        {rows.map((row) => <article className="request-card" key={row.id}>
          <div className="request-card-heading"><div><strong>{row.full_name}</strong><small>{row.student_id} · {row.department} · Batch {row.batch}</small></div><span className="status-chip">{row.status.replaceAll("_", " ")}</span></div>
          <div className="request-meta"><span>Submitted {new Date(row.submitted_at).toLocaleString()}</span><span>Roster check: {row.internal_reason || "Matched"}</span></div>
          {!["APPROVED", "REJECTED", "SUPERSEDED"].includes(row.status) && <>
            <label className="field-label" htmlFor={`review-note-${row.id}`}>Review note</label>
            <input className="text-input" id={`review-note-${row.id}`} value={notes[row.id] ?? ""} onChange={(event) => setNotes((current) => ({ ...current, [row.id]: event.target.value }))} placeholder="Optional explanation" />
            <div className="request-actions">
              <button className="secondary-button danger-button" type="button" onClick={() => void decide(row, "reject")} disabled={busyId === row.id}><X size={14} /> Reject</button>
              <button className="primary-button" type="button" onClick={() => void decide(row, "approve")} disabled={busyId === row.id || row.status !== "PENDING_ACTIVATION"}><Check size={15} /> Activate account</button>
            </div>
            {row.status === "NEEDS_REVIEW" && <p className="fine-print">This request cannot be activated until the official roster record is reconciled and the student submits a matching registration.</p>}
          </>}
        </article>)}
      </div>}
    </section>
  );
}
