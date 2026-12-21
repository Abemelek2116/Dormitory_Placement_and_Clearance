import { useEffect, useMemo, useState, type FormEvent } from "react";
import { AlertCircle, CheckCircle2, ClipboardCheck, Package, RefreshCw, ShieldCheck } from "lucide-react";
import { apiRequest, ApiError } from "../../api/client";
import { apiEndpoints } from "../../api/endpoints";
import type { AuthUser } from "../auth/types";

interface Page<T> { count: number; results: T[]; next: string | null; previous: string | null; }
interface ItemType { id: string; code: string; name: string; description: string; must_return: boolean; is_active: boolean; }
interface Assignment { id: string; student_id: string; student_name: string; academic_year_name: string; bed: { display_label: string }; }
interface Issue { id: string; assignment: string; student_id: string; student_name: string; block_code: string; room_number: string; bed_label: string; item: ItemType; quantity: number; must_return_at_issue: boolean; returned_quantity: number; outstanding_quantity: number; condition_at_issue: string; issued_at: string; }
interface Damage { id: string; issued_item: string; assignment_id: string; item_name: string; student_id: string; damage_type: "DAMAGED" | "MISSING"; quantity: number; remarks: string; }
interface Clearance { id: string; assignment: string; student_id: string; student_name: string; academic_year: string; block_code: string; room_number: string; bed_label: string; status: "SUBMITTED" | "ON_HOLD" | "APPROVED"; hold_reason: string; submitted_at: string; latest_inspection: { inspection_complete: boolean; condition_summary: string } | null; }

type ReturnDraft = { quantity: string; condition: string; remarks: string };
type DamageDraft = { type: "DAMAGED" | "MISSING"; quantity: string; remarks: string };
type ReceiptDraft = { reference: string; outcome: "VERIFIED" | "REJECTED"; selected: string[]; remarks: string };

const message = (error: unknown) => error instanceof ApiError ? error.message : error instanceof Error ? error.message : "The operation could not be completed.";
const label = (status: string) => status === "SUBMITTED" ? "Submitted" : status === "ON_HOLD" ? "On hold" : status === "APPROVED" ? "Approved" : status;

export function ProctorWorkspace({ user }: { user: AuthUser }) {
  const [tab, setTab] = useState<"inventory" | "clearance" | "payments">("inventory");
  const [assignments, setAssignments] = useState<Assignment[]>([]);
  const [items, setItems] = useState<ItemType[]>([]);
  const [issues, setIssues] = useState<Issue[]>([]);
  const [damages, setDamages] = useState<Damage[]>([]);
  const [clearances, setClearances] = useState<Clearance[]>([]);
  const [assignmentId, setAssignmentId] = useState("");
  const [itemId, setItemId] = useState("");
  const [issueQuantity, setIssueQuantity] = useState("1");
  const [issueCondition, setIssueCondition] = useState("Good");
  const [issueRemarks, setIssueRemarks] = useState("");
  const [returns, setReturns] = useState<Record<string, ReturnDraft>>({});
  const [damageDrafts, setDamageDrafts] = useState<Record<string, DamageDraft>>({});
  const [inspectionNotes, setInspectionNotes] = useState<Record<string, string>>({});
  const [decisionNotes, setDecisionNotes] = useState<Record<string, string>>({});
  const [receiptDrafts, setReceiptDrafts] = useState<Record<string, ReceiptDraft>>({});
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const openClearances = useMemo(() => clearances.filter((item) => item.status !== "APPROVED"), [clearances]);

  async function load() {
    setError("");
    const [assignmentPage, itemPage, issuePage, damagePage, clearancePage] = await Promise.all([
      apiRequest<Page<Assignment>>(`${apiEndpoints.assignments}?active=true&page_size=100`),
      apiRequest<Page<ItemType>>(`${apiEndpoints.inventoryItemTypes}?page_size=100`),
      apiRequest<Page<Issue>>(`${apiEndpoints.inventoryIssues}?page_size=100`),
      apiRequest<Page<Damage>>(`${apiEndpoints.inventoryDamages}?page_size=100`),
      apiRequest<Page<Clearance>>(`${apiEndpoints.clearanceRequests}?page_size=100`),
    ]);
    setAssignments(assignmentPage.results); setItems(itemPage.results); setIssues(issuePage.results);
    setDamages(damagePage.results); setClearances(clearancePage.results);
    if (!assignmentId && assignmentPage.results.length) setAssignmentId(assignmentPage.results[0].id);
    if (!itemId && itemPage.results.length) setItemId(itemPage.results[0].id);
  }

  useEffect(() => { load().catch((e: unknown) => setError(message(e))).finally(() => setLoading(false)); }, []);

  async function run(action: () => Promise<unknown>, success: string) {
    setBusy(true); setError(""); setNotice("");
    try { await action(); setNotice(success); await load(); }
    catch (e) { setError(message(e)); }
    finally { setBusy(false); }
  }

  async function issue(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    await run(() => apiRequest(apiEndpoints.inventoryIssues, { method: "POST", json: {
      assignment: assignmentId, item: itemId, quantity: Number(issueQuantity), condition_at_issue: issueCondition, remarks: issueRemarks,
    } }), "Property issue recorded.");
    setIssueRemarks("");
  }

  async function returnItem(event: FormEvent<HTMLFormElement>, row: Issue) {
    event.preventDefault();
    const draft = returns[row.id] ?? { quantity: "1", condition: "Good", remarks: "" };
    await run(() => apiRequest(apiEndpoints.inventoryReturns, { method: "POST", json: {
      issued_item: row.id, quantity: Number(draft.quantity), condition_on_return: draft.condition, remarks: draft.remarks,
    } }), `Return recorded for ${row.item.name}.`);
  }

  async function reportDamage(event: FormEvent<HTMLFormElement>, row: Issue) {
    event.preventDefault();
    const draft = damageDrafts[row.id] ?? { type: "DAMAGED" as const, quantity: "1", remarks: "" };
    await run(() => apiRequest(apiEndpoints.inventoryDamages, { method: "POST", json: {
      issued_item: row.id, damage_type: draft.type, quantity: Number(draft.quantity), remarks: draft.remarks,
    } }), `${draft.type === "MISSING" ? "Missing-property" : "Damage"} finding recorded.`);
  }

  async function inspect(row: Clearance) {
    await run(() => apiRequest(`${apiEndpoints.clearanceRequests}${row.id}/inspection/`, { method: "POST", json: {
      inspection_complete: true, condition_summary: inspectionNotes[row.id] ?? "Property inspection completed.",
    } }), `Inspection recorded for ${row.student_id}.`);
  }

  async function decide(row: Clearance, decision: "APPROVE" | "HOLD") {
    const note = decisionNotes[row.id] ?? "";
    if (decision === "HOLD" && !note.trim()) { setError("A reason is required when placing clearance on hold."); return; }
    await run(() => apiRequest(`${apiEndpoints.clearanceRequests}${row.id}/decision/`, { method: "POST", json: { decision, note } }), decision === "APPROVE" ? `Clearance approved for ${row.student_id}.` : `Clearance placed on hold for ${row.student_id}.`);
  }

  async function verify(event: FormEvent<HTMLFormElement>, row: Clearance) {
    event.preventDefault();
    const draft = receiptDrafts[row.id] ?? { reference: "", outcome: "VERIFIED" as const, selected: [], remarks: "" };
    if (!draft.selected.length) { setError("Select the property findings covered by this receipt."); return; }
    await run(() => apiRequest(apiEndpoints.clearancePaymentVerifications, { method: "POST", json: {
      clearance: row.id, receipt_reference: draft.reference, outcome: draft.outcome,
      damage_record_ids: draft.selected, remarks: draft.remarks,
    } }), `Receipt verification recorded for ${row.student_id}.`);
  }

  if (loading) return <section className="panel"><p className="panel-description">Loading assigned block operations…</p></section>;

  return <section className="panel proctor-workspace">
    <div className="panel-heading"><div><p className="eyebrow">BLOCK OPERATIONS</p><h2>Inventory and clearance</h2><p className="panel-description">Every operational record is restricted to blocks assigned to your proctor account.</p></div><span className="panel-icon"><ShieldCheck size={19} /></span></div>
    <nav className="proctor-tabs" aria-label="Proctor operations">
      <button type="button" className={tab === "inventory" ? "active" : ""} onClick={() => setTab("inventory")}><Package size={14} /> Inventory</button>
      <button type="button" className={tab === "clearance" ? "active" : ""} onClick={() => setTab("clearance")}><ClipboardCheck size={14} /> Clearance <span>{openClearances.length}</span></button>
      {user.can_verify_payment && <button type="button" className={tab === "payments" ? "active" : ""} onClick={() => setTab("payments")}><ShieldCheck size={14} /> Receipt verification</button>}
      <button type="button" className="refresh-button" onClick={() => void load()} disabled={busy}><RefreshCw size={13} /> Refresh</button>
    </nav>
    {error && <div className="form-alert form-alert-error" role="alert"><AlertCircle size={14} /> {error}</div>}
    {notice && <div className="form-alert form-alert-success" role="status"><CheckCircle2 size={14} /> {notice}</div>}

    {tab === "inventory" && <>
      <div className="inventory-issue-panel"><div><p className="eyebrow">NEW PROPERTY ISSUE</p><h3>Issue property to a student</h3><p className="panel-description">Choose an active placement, property type, quantity and issue-time condition.</p></div>
        <form className="inventory-issue-form" onSubmit={(event) => void issue(event)}>
          <label><span className="field-label">Student placement</span><select className="text-input" value={assignmentId} onChange={(e) => setAssignmentId(e.target.value)} required><option value="">Select a student</option>{assignments.map((a) => <option key={a.id} value={a.id}>{a.student_id} · {a.student_name} · {a.bed.display_label}</option>)}</select></label>
          <label><span className="field-label">Property type</span><select className="text-input" value={itemId} onChange={(e) => setItemId(e.target.value)} required><option value="">Select property</option>{items.filter((i) => i.is_active).map((i) => <option key={i.id} value={i.id}>{i.name}{i.must_return ? " · Return required" : ""}</option>)}</select></label>
          <label><span className="field-label">Quantity</span><input className="text-input" type="number" min="1" value={issueQuantity} onChange={(e) => setIssueQuantity(e.target.value)} required /></label>
          <label><span className="field-label">Condition at issue</span><input className="text-input" value={issueCondition} onChange={(e) => setIssueCondition(e.target.value)} maxLength={120} required /></label>
          <label className="wide-field"><span className="field-label">Remarks</span><input className="text-input" value={issueRemarks} onChange={(e) => setIssueRemarks(e.target.value)} maxLength={1000} /></label>
          <button className="primary-button" type="submit" disabled={busy || !assignments.length || !items.length}>Record issue</button>
        </form>
      </div>
      <div className="section-toolbar"><div><strong>Issued property</strong><small>{issues.length} issue record(s) in your assigned scope.</small></div></div>
      {issues.length === 0 ? <div className="empty-panel">No property has been issued in your assigned blocks.</div> : <div className="inventory-card-list">{issues.map((row) => {
        const ret = returns[row.id] ?? { quantity: "1", condition: "Good", remarks: "" };
        const dmg = damageDrafts[row.id] ?? { type: "DAMAGED" as const, quantity: "1", remarks: "" };
        return <article className="inventory-card" key={row.id}>
          <div className="inventory-card-head"><div><strong>{row.item.name}</strong><small>{row.student_id} · {row.student_name}</small><small>{row.block_code} / {row.room_number} / {row.bed_label}</small></div><span className="status-chip">{!row.must_return_at_issue ? "No return required" : row.outstanding_quantity > 0 ? `${row.outstanding_quantity} outstanding` : "Fully returned"}</span></div>
          <div className="inventory-quantity-row"><span>Issued <b>{row.quantity}</b></span><span>Returned <b>{row.returned_quantity}</b></span><span>Condition <b>{row.condition_at_issue}</b></span><span>Return required <b>{row.must_return_at_issue ? "Yes" : "No"}</b></span></div>
          {row.outstanding_quantity > 0 && <form className="inventory-inline-form" onSubmit={(e) => void returnItem(e, row)}>
            <label><span className="field-label">Return quantity</span><input className="text-input" type="number" min="1" max={row.outstanding_quantity} value={ret.quantity} onChange={(e) => setReturns((old) => ({ ...old, [row.id]: { ...ret, quantity: e.target.value } }))} /></label>
            <label><span className="field-label">Return condition</span><input className="text-input" value={ret.condition} onChange={(e) => setReturns((old) => ({ ...old, [row.id]: { ...ret, condition: e.target.value } }))} /></label>
            <label><span className="field-label">Remarks</span><input className="text-input" value={ret.remarks} onChange={(e) => setReturns((old) => ({ ...old, [row.id]: { ...ret, remarks: e.target.value } }))} /></label>
            <button className="secondary-button" type="submit" disabled={busy}>Record return</button>
          </form>}
          <form className="inventory-inline-form damage-inline-form" onSubmit={(e) => void reportDamage(e, row)}>
            <p className="form-hint">A damaged-property finding must be recorded against returned quantity. Record the return first. Missing-property findings apply to outstanding quantity.</p>
            <label><span className="field-label">Finding</span><select className="text-input" value={dmg.type} onChange={(e) => setDamageDrafts((old) => ({ ...old, [row.id]: { ...dmg, type: e.target.value as DamageDraft["type"] } }))}><option value="DAMAGED">Damaged</option><option value="MISSING">Missing</option></select></label>
            <label><span className="field-label">Quantity</span><input className="text-input" type="number" min="1" max={row.quantity} value={dmg.quantity} onChange={(e) => setDamageDrafts((old) => ({ ...old, [row.id]: { ...dmg, quantity: e.target.value } }))} /></label>
            <label><span className="field-label">Explanation</span><input className="text-input" required value={dmg.remarks} onChange={(e) => setDamageDrafts((old) => ({ ...old, [row.id]: { ...dmg, remarks: e.target.value } }))} /></label>
            <button className="secondary-button" type="submit" disabled={busy}>Record finding</button>
          </form>
        </article>;
      })}</div>}
    </>}

    {tab === "clearance" && <>
      <div className="section-toolbar"><div><strong>Clearance review queue</strong><small>Only submitted cases within your assigned block scope are available for decisions.</small></div></div>
      {clearances.length === 0 ? <div className="empty-panel">No clearance requests in your assigned blocks.</div> : <div className="clearance-card-list">{clearances.map((row) => <article className="clearance-card" key={row.id}>
        <div className="inventory-card-head"><div><strong>{row.student_name} · {row.student_id}</strong><small>{row.block_code} / {row.room_number} / {row.bed_label} · {row.academic_year}</small><small>Submitted {new Date(row.submitted_at).toLocaleString()}</small></div><span className={`status-chip ${row.status === "APPROVED" ? "status-approved" : row.status === "ON_HOLD" ? "status-needs_review" : "status-pending_activation"}`}>{label(row.status)}</span></div>
        {row.hold_reason && <div className="form-alert form-alert-warning">{row.hold_reason}</div>}
        {row.latest_inspection && <p className="clearance-meta">Latest inspection: {row.latest_inspection.inspection_complete ? "Completed" : "Incomplete"} · {row.latest_inspection.condition_summary}</p>}
        {row.status !== "APPROVED" && <>
          <label className="clearance-note-field"><span className="field-label">Inspection notes</span><textarea className="text-input" rows={2} value={inspectionNotes[row.id] ?? ""} onChange={(e) => setInspectionNotes((old) => ({ ...old, [row.id]: e.target.value }))} placeholder="Record inspection findings." /></label>
          <div className="clearance-card-actions"><button className="secondary-button" type="button" disabled={busy} onClick={() => void inspect(row)}>Record completed inspection</button></div>
          <label className="clearance-note-field"><span className="field-label">Decision note / hold reason</span><textarea className="text-input" rows={2} value={decisionNotes[row.id] ?? ""} onChange={(e) => setDecisionNotes((old) => ({ ...old, [row.id]: e.target.value }))} placeholder="Required for a hold." /></label>
          <div className="clearance-card-actions"><button className="primary-button" type="button" disabled={busy} onClick={() => void decide(row, "APPROVE")}>Approve clearance</button><button className="secondary-button" type="button" disabled={busy} onClick={() => void decide(row, "HOLD")}>Place on hold</button></div>
        </>}
        {row.status === "APPROVED" && <p className="clearance-meta">Approved. The student can print the clearance slip.</p>}
      </article>)}</div>}
    </>}

    {tab === "payments" && user.can_verify_payment && <>
      <div className="section-toolbar"><div><strong>Separate receipt verification</strong><small>Verifying a receipt does not approve the property clearance.</small></div></div>
      {openClearances.length === 0 ? <div className="empty-panel">No open clearance cases.</div> : <div className="clearance-card-list">{openClearances.map((row) => {
        const related = damages.filter((d) => d.assignment_id === row.assignment);
        const draft = receiptDrafts[row.id] ?? { reference: "", outcome: "VERIFIED" as const, selected: related.map((d) => d.id), remarks: "" };
        return <article className="clearance-card" key={row.id}>
          <div className="inventory-card-head"><div><strong>{row.student_name} · {row.student_id}</strong><small>{row.block_code} / {row.room_number} · {row.academic_year}</small></div><span className="status-chip">{label(row.status)}</span></div>
          {related.length === 0 ? <p className="clearance-meta">No damage or missing-property records are attached to this placement.</p> : <form className="payment-verification-form" onSubmit={(e) => void verify(e, row)}>
            <div className="damage-check-list">{related.map((d) => <label className="damage-check" key={d.id}><input type="checkbox" checked={draft.selected.includes(d.id)} onChange={(e) => setReceiptDrafts((old) => ({ ...old, [row.id]: { ...draft, selected: e.target.checked ? [...draft.selected, d.id] : draft.selected.filter((id) => id !== d.id) } }))} /><span><strong>{d.item_name} · {d.damage_type}</strong><small>Quantity {d.quantity} · {d.remarks}</small></span></label>)}</div>
            <div className="inventory-inline-form"><label><span className="field-label">Receipt reference</span><input className="text-input" required maxLength={120} value={draft.reference} onChange={(e) => setReceiptDrafts((old) => ({ ...old, [row.id]: { ...draft, reference: e.target.value } }))} /></label><label><span className="field-label">Outcome</span><select className="text-input" value={draft.outcome} onChange={(e) => setReceiptDrafts((old) => ({ ...old, [row.id]: { ...draft, outcome: e.target.value as ReceiptDraft["outcome"] } }))}><option value="VERIFIED">Verified</option><option value="REJECTED">Rejected</option></select></label></div>
            <label className="clearance-note-field"><span className="field-label">Verification remarks</span><textarea className="text-input" rows={2} value={draft.remarks} onChange={(e) => setReceiptDrafts((old) => ({ ...old, [row.id]: { ...draft, remarks: e.target.value } }))} /></label>
            <button className="primary-button" type="submit" disabled={busy || !draft.selected.length}>Record verification outcome</button>
          </form>}
        </article>;
      })}</div>}
    </>}
  </section>;
}
