import { useEffect, useMemo, useState, type FormEvent } from "react";
import { AlertCircle, CheckCircle2, RefreshCw, Receipt, ShieldCheck } from "lucide-react";

import { apiRequest, ApiError } from "../../api/client";
import { apiEndpoints } from "../../api/endpoints";

interface Page<T> { count: number; results: T[]; next: string | null; previous: string | null; }
interface Clearance {
  id: string;
  assignment: string;
  student_id: string;
  student_name: string;
  academic_year: string;
  block_code: string;
  room_number: string;
  status: "SUBMITTED" | "ON_HOLD" | "APPROVED";
  hold_reason: string;
  payment_verifications: Array<{ id: string; outcome: "VERIFIED" | "REJECTED"; damage_record_ids: string[]; receipt_reference: string; verifier_name: string; verified_at: string }>;
}
interface Damage {
  id: string;
  assignment_id: string;
  item_name: string;
  student_id: string;
  block_code: string;
  damage_type: "DAMAGED" | "MISSING";
  quantity: number;
  remarks: string;
  created_at: string;
}
type Draft = { reference: string; outcome: "VERIFIED" | "REJECTED"; selected: string[]; remarks: string };

const errorText = (error: unknown) => error instanceof ApiError ? error.message : error instanceof Error ? error.message : "The operation could not be completed.";

export function PaymentVerifier() {
  const [clearances, setClearances] = useState<Clearance[]>([]);
  const [damages, setDamages] = useState<Damage[]>([]);
  const [drafts, setDrafts] = useState<Record<string, Draft>>({});
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  async function load() {
    setError("");
    const [clearancePage, damagePage] = await Promise.all([
      apiRequest<Page<Clearance>>(`${apiEndpoints.clearanceRequests}?page_size=100`),
      apiRequest<Page<Damage>>(`${apiEndpoints.inventoryDamages}?page_size=100`),
    ]);
    setClearances(clearancePage.results);
    setDamages(damagePage.results);
  }

  useEffect(() => {
    load().catch((caught: unknown) => setError(errorText(caught))).finally(() => setLoading(false));
  }, []);

  const cases = useMemo(() => clearances
    .filter((row) => row.status !== "APPROVED")
    .map((row) => {
      const related = damages.filter((damage) => damage.assignment_id === row.assignment);
      const covered = new Set(row.payment_verifications.filter((record) => record.outcome === "VERIFIED").flatMap((record) => record.damage_record_ids));
      const outstanding = related.filter((damage) => !covered.has(damage.id));
      return { row, related, covered, outstanding };
    })
    .filter((item) => item.related.length > 0), [clearances, damages]);

  function draftFor(clearanceId: string, outstandingIds: string[]): Draft {
    return drafts[clearanceId] ?? { reference: "", outcome: "VERIFIED", selected: outstandingIds, remarks: "" };
  }

  async function submit(event: FormEvent<HTMLFormElement>, clearance: Clearance) {
    event.preventDefault();
    const found = cases.find((item) => item.row.id === clearance.id);
    const draft = draftFor(clearance.id, found?.outstanding.map((item) => item.id) ?? []);
    if (!draft.selected.length) {
      setError("Select at least one outstanding damage or missing-property finding.");
      return;
    }
    setBusy(true); setError(""); setNotice("");
    try {
      await apiRequest(apiEndpoints.clearancePaymentVerifications, {
        method: "POST",
        json: {
          clearance: clearance.id,
          receipt_reference: draft.reference,
          outcome: draft.outcome,
          damage_record_ids: draft.selected,
          remarks: draft.remarks,
        },
      });
      setNotice(`Receipt verification ${draft.outcome.toLowerCase()} for ${clearance.student_id}. This does not make the final clearance decision.`);
      setDrafts((old) => ({ ...old, [clearance.id]: { ...draft, reference: "", selected: [] } }));
      await load();
    } catch (caught) {
      setError(errorText(caught));
    } finally {
      setBusy(false);
    }
  }

  if (loading) return <section className="panel"><p className="panel-description">Loading receipt-verification queue…</p></section>;

  return <section className="panel payment-verifier-workspace">
    <div className="panel-heading">
      <div><p className="eyebrow">SEPARATE FINANCIAL CONTROL</p><h2>Receipt verification</h2><p className="panel-description">This permission records a receipt-check outcome only. It never approves dormitory property clearance.</p></div>
      <span className="panel-icon"><Receipt size={19} /></span>
    </div>
    {error && <div className="form-alert form-alert-error" role="alert"><AlertCircle size={14} /> {error}</div>}
    {notice && <div className="form-alert form-alert-success" role="status"><CheckCircle2 size={14} /> {notice}</div>}
    <div className="section-toolbar">
      <div><strong>Cases with damage or missing-property records</strong><small>{cases.length} open clearance case(s) in your authorized scope.</small></div>
      <button className="secondary-button" type="button" onClick={() => void load()} disabled={busy}><RefreshCw size={13} /> Refresh</button>
    </div>
    {!cases.length ? <div className="empty-panel">There are no open clearance cases with recorded damage or missing property in your authorized scope.</div> : <div className="clearance-card-list">
      {cases.map(({ row, related, covered, outstanding }) => {
        const draft = draftFor(row.id, outstanding.map((item) => item.id));
        return <article className="clearance-card" key={row.id}>
          <div className="inventory-card-head">
            <div><strong>{row.student_name} · {row.student_id}</strong><small>{row.block_code} / {row.room_number} · {row.academic_year}</small><small>Clearance: {row.status === "ON_HOLD" ? "On hold" : "Submitted"}</small></div>
            <span className="status-chip">{outstanding.length} finding(s) awaiting verification</span>
          </div>
          {row.hold_reason && <div className="form-alert form-alert-warning">Proctor hold reason: {row.hold_reason}</div>}
          <div className="damage-check-list">
            {related.map((damage) => <div className="damage-check" key={damage.id}>
              <span className="damage-check-copy"><strong>{damage.item_name} · {damage.damage_type}</strong><small>Quantity {damage.quantity} · {damage.remarks}</small></span>
              {covered.has(damage.id) ? <span className="status-chip status-approved">Verified</span> : <span className="status-chip status-needs_review">Not verified</span>}
            </div>)}
          </div>
          {outstanding.length > 0 ? <form className="payment-verification-form" onSubmit={(event) => void submit(event, row)}>
            <div className="damage-check-list">
              {outstanding.map((damage) => <label className="damage-check" key={damage.id}>
                <input type="checkbox" checked={draft.selected.includes(damage.id)} onChange={(event) => setDrafts((old) => ({
                  ...old,
                  [row.id]: { ...draft, selected: event.target.checked ? [...draft.selected, damage.id] : draft.selected.filter((id) => id !== damage.id) },
                }))} />
                <span className="damage-check-copy"><strong>Include {damage.item_name} · {damage.damage_type}</strong><small>Quantity {damage.quantity}</small></span>
              </label>)}
            </div>
            <div className="inventory-inline-form">
              <label><span className="field-label">Receipt reference</span><input className="text-input" required maxLength={120} value={draft.reference} onChange={(event) => setDrafts((old) => ({ ...old, [row.id]: { ...draft, reference: event.target.value } }))} /></label>
              <label><span className="field-label">Verification outcome</span><select className="text-input" value={draft.outcome} onChange={(event) => setDrafts((old) => ({ ...old, [row.id]: { ...draft, outcome: event.target.value as Draft["outcome"] } }))}><option value="VERIFIED">Verified</option><option value="REJECTED">Rejected</option></select></label>
            </div>
            <label className="clearance-note-field"><span className="field-label">Verifier remarks</span><textarea className="text-input" rows={2} maxLength={1500} value={draft.remarks} onChange={(event) => setDrafts((old) => ({ ...old, [row.id]: { ...draft, remarks: event.target.value } }))} /></label>
            <button className="primary-button" type="submit" disabled={busy || !draft.selected.length || !draft.reference.trim()}><ShieldCheck size={14} /> Record verification outcome</button>
          </form> : <p className="clearance-meta">All recorded findings have verified receipt records. The assigned proctor must still inspect property and make the final clearance decision.</p>}
          {row.payment_verifications.length > 0 && <div className="verification-history"><strong>Verification history</strong>{row.payment_verifications.map((record) => <p key={record.id}><span className={record.outcome === "VERIFIED" ? "text-emerald" : "text-warning"}>{record.outcome}</span> · {record.receipt_reference} · {record.verifier_name} · {new Date(record.verified_at).toLocaleString()}</p>)}</div>}
        </article>;
      })}
    </div>}
  </section>;
}
