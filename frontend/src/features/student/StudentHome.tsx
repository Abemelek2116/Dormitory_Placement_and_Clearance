import { useEffect, useState, type FormEvent } from "react";
import { ArrowRightLeft, BedDouble, FileCheck2, GraduationCap, Package, ShieldCheck } from "lucide-react";

import { apiRequest, ApiError } from "../../api/client";
import { apiEndpoints } from "../../api/endpoints";
import type { StudentProfile } from "../auth/types";

interface BedSummary {
  id: string;
  block_code: string;
  block_name: string;
  room_number: string;
  bed_label: string;
  display_label: string;
}
interface BedAssignment {
  id: string;
  student_id: string;
  student_name: string;
  academic_year: string;
  academic_year_name: string;
  bed: BedSummary;
  status: string;
  assigned_at: string;
  released_at: string | null;
}
interface TransferRequest {
  id: string;
  student_id: string;
  academic_year_name: string;
  current_bed: BedSummary;
  requested_bed: BedSummary;
  reason: string;
  status: string;
  decision_note: string;
  submitted_at: string;
}
interface ClearanceEvent { id: string; actor_name: string; event_type: string; note: string; created_at: string; }
interface ClearanceRequest {
  id: string;
  public_reference: string;
  assignment: string;
  student_id: string;
  academic_year: string;
  block_code: string;
  block_name: string;
  room_number: string;
  status: "SUBMITTED" | "ON_HOLD" | "APPROVED";
  hold_reason: string;
  decision_note: string;
  submitted_at: string;
  approved_at: string | null;
  events: ClearanceEvent[];
}
interface ClearanceSlip {
  reference: string;
  student_name: string;
  student_id: string;
  block_code: string;
  block_name: string;
  room_number: string;
  bed_label: string;
  status: string;
  approved_by: string;
  approved_at: string;
  academic_year: string;
}
interface StudentIssuedItem {
  id: string;
  assignment: string;
  academic_year: string;
  block_name: string;
  block_code: string;
  room_number: string;
  bed_label: string;
  item: { id: string; code: string; name: string; must_return: boolean };
  quantity: number;
  must_return_at_issue: boolean;
  returned_quantity: number;
  outstanding_quantity: number;
  condition_at_issue: string;
  issued_at: string;
}
interface PageResult<T> { count: number; results: T[]; next: string | null; previous: string | null; }

function errorText(error: unknown): string {
  if (error instanceof ApiError) {
    const details = (error.payload as { detail?: string } | null)?.detail;
    return details || error.message;
  }
  return error instanceof Error ? error.message : "The request could not be completed.";
}

const clearanceLabel = (status: ClearanceRequest["status"]) => status === "ON_HOLD" ? "On hold" : status === "APPROVED" ? "Approved" : "Submitted";

export function StudentHome() {
  const [profile, setProfile] = useState<StudentProfile | null>(null);
  const [placements, setPlacements] = useState<BedAssignment[]>([]);
  const [issuedItems, setIssuedItems] = useState<StudentIssuedItem[]>([]);
  const [transfers, setTransfers] = useState<TransferRequest[]>([]);
  const [clearances, setClearances] = useState<ClearanceRequest[]>([]);
  const [selectedYear, setSelectedYear] = useState("");
  const [beds, setBeds] = useState<BedSummary[]>([]);
  const [selectedBed, setSelectedBed] = useState("");
  const [transferReason, setTransferReason] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [slip, setSlip] = useState<ClearanceSlip | null>(null);

  async function loadStudentWorkspace() {
    setError("");
    const [profileData, placementData, transferData, clearanceData, issuedItemData] = await Promise.all([
      apiRequest<StudentProfile>(apiEndpoints.studentProfile),
      apiRequest<BedAssignment[]>(apiEndpoints.myPlacement),
      apiRequest<PageResult<TransferRequest>>(`${apiEndpoints.transfers}?page_size=100`),
      apiRequest<PageResult<ClearanceRequest>>(`${apiEndpoints.clearanceRequests}?page_size=100`),
      apiRequest<PageResult<StudentIssuedItem>>(`${apiEndpoints.inventoryIssues}?page_size=100`),
    ]);
    setProfile(profileData);
    setPlacements(placementData);
    setIssuedItems(issuedItemData.results);
    setTransfers(transferData.results);
    setClearances(clearanceData.results);
    if (!selectedYear && placementData.length) setSelectedYear(placementData[0].academic_year);
  }

  useEffect(() => {
    loadStudentWorkspace()
      .catch((caught: unknown) => setError(errorText(caught)))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    if (slip) window.print();
  }, [slip]);

  const selectedPlacement = placements.find((placement) => placement.academic_year === selectedYear) ?? null;
  const currentClearance = selectedPlacement
    ? clearances.find((clearance) => clearance.assignment === selectedPlacement.id) ?? null
    : null;

  async function loadTransferBeds() {
    if (!selectedYear) return;
    setBusy(true); setError(""); setNotice(""); setBeds([]); setSelectedBed("");
    try {
      const options = await apiRequest<BedSummary[]>(`${apiEndpoints.transferOptions}?academic_year=${selectedYear}`);
      setBeds(options);
      if (!options.length) setNotice("No compatible available destination bed is currently listed.");
    } catch (caught) { setError(errorText(caught)); }
    finally { setBusy(false); }
  }

  async function submitTransfer(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selectedYear || !selectedBed || !transferReason.trim()) return;
    setBusy(true); setError(""); setNotice("");
    try {
      await apiRequest<TransferRequest>(apiEndpoints.transfers, {
        method: "POST",
        json: { academic_year: selectedYear, requested_bed: selectedBed, reason: transferReason.trim() },
      });
      setTransferReason(""); setSelectedBed(""); setBeds([]);
      setNotice("Your transfer request has been submitted for coordinator review.");
      const requestData = await apiRequest<PageResult<TransferRequest>>(`${apiEndpoints.transfers}?page_size=100`);
      setTransfers(requestData.results);
    } catch (caught) { setError(errorText(caught)); }
    finally { setBusy(false); }
  }

  async function submitClearance(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selectedYear || !selectedPlacement) return;
    setBusy(true); setError(""); setNotice("");
    try {
      const created = await apiRequest<ClearanceRequest>(apiEndpoints.clearanceRequests, {
        method: "POST", json: { academic_year: selectedYear },
      });
      setNotice(created.status === "SUBMITTED" ? "Your clearance request has been submitted to the responsible proctor." : "Clearance request updated.");
      await loadStudentWorkspace();
    } catch (caught) { setError(errorText(caught)); }
    finally { setBusy(false); }
  }

  async function printClearanceSlip(clearance: ClearanceRequest) {
    setBusy(true); setError(""); setNotice(""); setSlip(null);
    try {
      const data = await apiRequest<ClearanceSlip>(`${apiEndpoints.clearanceRequests}${clearance.id}/slip/`);
      setSlip(data);
    } catch (caught) { setError(errorText(caught)); }
    finally { setBusy(false); }
  }

  if (loading) return <div className="empty-panel">Loading your verified student profile…</div>;
  if (error && !profile) return <div className="form-alert form-alert-error" role="alert">{error}</div>;
  if (!profile) return <div className="empty-panel">No verified student profile is linked to this account.</div>;

  const record = profile.official_record;
  return <>
    <section id="student-profile" className="panel student-profile-panel no-print">
      <div className="panel-heading"><div><p className="eyebrow">VERIFIED STUDENT PROFILE</p><h2>Welcome, {record.full_name}.</h2></div><span className="panel-icon"><GraduationCap size={20} /></span></div>
      <div className="student-info-grid">
        <div><small>Official student ID</small><strong>{record.student_id}</strong></div>
        <div><small>Department</small><strong>{record.department_value}</strong></div>
        <div><small>Batch</small><strong>{record.batch_value}</strong></div>
        <div><small>Roster gender value</small><strong>{record.gender_value}</strong></div>
      </div>
      <div className="form-note"><ShieldCheck size={16} /> These fields come from the administrator-imported roster and cannot be edited by students.</div>
    </section>

    <div className="no-print">
      {error && <div className="form-alert form-alert-error" role="alert">{error}</div>}
      {notice && <div className="form-alert form-alert-success" role="status">{notice}</div>}

      <section id="student-placement" className="panel admin-panel">
        <div className="panel-heading"><div><p className="eyebrow">YOUR CURRENT DORMITORY</p><h2>Room and bed assignment</h2><p className="panel-description">Your placement information is retrieved from active database assignments.</p></div><span className="panel-icon"><BedDouble size={19} /></span></div>
        {placements.length === 0 ? <div className="empty-panel">You do not have an active dormitory placement yet.</div> : <div className="student-placement-grid">{placements.map((placement) => <article className="student-placement-card" key={placement.id}><small>{placement.academic_year_name}</small><strong>{placement.bed.display_label}</strong><span>{placement.bed.block_name}</span><small>Assigned {new Date(placement.assigned_at).toLocaleDateString()}</small></article>)}</div>}
      </section>

      <section id="student-property" className="panel admin-panel">
        <div className="panel-heading"><div><p className="eyebrow">DORMITORY PROPERTY</p><h2>Your issued property</h2><p className="panel-description">These records show the property issued to your placements, including the return requirement recorded when each item was issued.</p></div><span className="panel-icon"><Package size={19} /></span></div>
        {issuedItems.length === 0 ? <div className="empty-panel">No property has been recorded as issued to your placements.</div> : <div className="inventory-card-list">{issuedItems.map((item) => <article className="inventory-card" key={item.id}>
          <div className="inventory-card-head"><div><strong>{item.item.name}</strong><small>{item.block_code} / {item.room_number} / {item.bed_label} · {item.academic_year}</small><small>Issued {new Date(item.issued_at).toLocaleDateString()}</small></div><span className={`status-chip ${!item.must_return_at_issue || item.outstanding_quantity === 0 ? "status-approved" : "status-pending_activation"}`}>{!item.must_return_at_issue ? "No return required" : item.outstanding_quantity === 0 ? "Fully returned" : `${item.outstanding_quantity} outstanding`}</span></div>
          <div className="inventory-quantity-row"><span>Issued <b>{item.quantity}</b></span><span>Returned <b>{item.returned_quantity}</b></span><span>Return required <b>{item.must_return_at_issue ? "Yes" : "No"}</b></span><span>Condition at issue <b>{item.condition_at_issue}</b></span></div>
        </article>)}</div>}
      </section>

      <section id="student-transfers" className="panel admin-panel">
        <div className="panel-heading"><div><p className="eyebrow">ROOM CHANGE REQUEST</p><h2>Request a room transfer</h2><p className="panel-description">Select an available compatible bed and explain why you are requesting a transfer. A coordinator must approve it.</p></div><span className="panel-icon"><ArrowRightLeft size={19} /></span></div>
        {placements.length === 0 ? <div className="empty-panel">A transfer request is available after a current placement has been made.</div> : <form className="student-transfer-form" onSubmit={(event) => void submitTransfer(event)}>
          <label><span className="field-label">Academic year</span><select className="text-input" value={selectedYear} onChange={(event) => { setSelectedYear(event.target.value); setBeds([]); setSelectedBed(""); }} required>{placements.map((placement) => <option key={placement.academic_year} value={placement.academic_year}>{placement.academic_year_name}</option>)}</select></label>
          <button className="secondary-button" type="button" onClick={() => void loadTransferBeds()} disabled={busy || !selectedYear}>Find compatible available beds</button>
          <label><span className="field-label">Destination bed</span><select className="text-input" value={selectedBed} onChange={(event) => setSelectedBed(event.target.value)} required disabled={!beds.length}><option value="">Select a destination bed</option>{beds.map((bed) => <option key={bed.id} value={bed.id}>{bed.display_label}</option>)}</select></label>
          <label className="transfer-reason-field"><span className="field-label">Reason for transfer</span><textarea className="text-input" value={transferReason} onChange={(event) => setTransferReason(event.target.value)} rows={3} maxLength={1000} required placeholder="Explain your transfer request." /></label>
          <button className="primary-button" type="submit" disabled={busy || !selectedBed || !transferReason.trim()}>Submit transfer request</button>
        </form>}
      </section>

      <section id="student-transfer-history" className="panel admin-panel">
        <div className="panel-heading"><div><p className="eyebrow">REQUEST HISTORY</p><h2>Your transfer requests</h2></div><span className="panel-icon"><ArrowRightLeft size={19} /></span></div>
        {transfers.length === 0 ? <div className="empty-panel">You have not submitted a transfer request.</div> : <div className="table-scroll"><table className="data-table"><thead><tr><th>Academic year</th><th>Current bed</th><th>Requested bed</th><th>Status</th><th>Submitted</th><th>Decision note</th></tr></thead><tbody>{transfers.map((transfer) => <tr key={transfer.id}><td>{transfer.academic_year_name}</td><td>{transfer.current_bed.display_label}</td><td>{transfer.requested_bed.display_label}</td><td><span className={`status-chip ${transfer.status === "APPROVED" ? "status-approved" : transfer.status === "REJECTED" ? "status-needs_review" : "status-pending_activation"}`}>{transfer.status}</span></td><td>{new Date(transfer.submitted_at).toLocaleDateString()}</td><td>{transfer.decision_note || "Awaiting coordinator review"}</td></tr>)}</tbody></table></div>}
      </section>

      <section id="student-clearance" className="panel admin-panel">
        <div className="panel-heading"><div><p className="eyebrow">PROPERTY AND CLEARANCE</p><h2>Your clearance status</h2><p className="panel-description">Submit a request, follow inspection progress and review hold remarks. Only an approved clearance can generate a final slip.</p></div><span className="panel-icon"><FileCheck2 size={19} /></span></div>
        {!selectedPlacement ? <div className="empty-panel">You need an active placement for an academic year before requesting clearance.</div> : <>
          <label><span className="field-label">Academic year</span><select className="text-input" value={selectedYear} onChange={(event) => setSelectedYear(event.target.value)}>{placements.map((placement) => <option key={placement.academic_year} value={placement.academic_year}>{placement.academic_year_name}</option>)}</select></label>
          {!currentClearance ? <form className="clearance-request-form" onSubmit={(event) => void submitClearance(event)}>
            <p className="clearance-meta">Current placement: <strong>{selectedPlacement.bed.display_label}</strong> · {selectedPlacement.bed.block_name}</p>
            <p className="panel-description">The request will be sent to the proctor assigned to your dormitory block. Submitting it does not automatically approve clearance.</p>
            <button className="primary-button" type="submit" disabled={busy}>Submit clearance request</button>
          </form> : <article className="student-clearance-card">
            <div className="inventory-card-head"><div><strong>Clearance · {currentClearance.public_reference.slice(0, 8).toUpperCase()}</strong><small>{currentClearance.block_code} / {currentClearance.room_number} · {currentClearance.academic_year}</small><small>Submitted {new Date(currentClearance.submitted_at).toLocaleString()}</small></div><span className={`status-chip ${currentClearance.status === "APPROVED" ? "status-approved" : currentClearance.status === "ON_HOLD" ? "status-needs_review" : "status-pending_activation"}`}>{clearanceLabel(currentClearance.status)}</span></div>
            {currentClearance.hold_reason && <div className="form-alert form-alert-warning">Proctor remarks: {currentClearance.hold_reason}</div>}
            {currentClearance.decision_note && currentClearance.status === "APPROVED" && <p className="clearance-meta">Decision note: {currentClearance.decision_note}</p>}
            {currentClearance.status === "SUBMITTED" && <p className="clearance-meta">Your request is waiting for inspection and review by the assigned proctor.</p>}
            {currentClearance.status === "ON_HOLD" && <form className="clearance-request-form" onSubmit={(event) => void submitClearance(event)}><p className="clearance-meta">Resolve the matters in the proctor's remarks, then resubmit the request for review.</p><button className="primary-button" type="submit" disabled={busy}>Resubmit clearance request</button></form>}
            {currentClearance.status === "APPROVED" && <div className="approved-slip-action"><p className="clearance-meta">Your clearance is approved. The final document is now available.</p><button className="primary-button" type="button" disabled={busy} onClick={() => void printClearanceSlip(currentClearance)}>Print clearance slip</button></div>}
            {currentClearance.events.length > 0 && <div className="verification-history"><strong>Clearance history</strong>{currentClearance.events.map((event) => <p key={event.id}>{event.event_type.replaceAll("_", " ")} · {event.actor_name || "System"} · {new Date(event.created_at).toLocaleString()}{event.note ? ` · ${event.note}` : ""}</p>)}</div>}
          </article>}
        </>}
      </section>
    </div>

    {slip && <article className="clearance-print-document" aria-label="Approved dormitory clearance slip">
      <header className="clearance-slip-header"><p>ADIGRAT UNIVERSITY</p><h1>DORMITORY CLEARANCE SLIP</h1><small>Student Services · Dormitory Administration</small></header>
      <div className="clearance-slip-status">CLEARANCE APPROVED</div>
      <dl className="clearance-slip-fields">
        <div><dt>Student name</dt><dd>{slip.student_name}</dd></div>
        <div><dt>Student ID</dt><dd>{slip.student_id}</dd></div>
        <div><dt>Academic year</dt><dd>{slip.academic_year}</dd></div>
        <div><dt>Dormitory block</dt><dd>{slip.block_code} · {slip.block_name}</dd></div>
        <div><dt>Room</dt><dd>{slip.room_number}</dd></div>
        <div><dt>Bed</dt><dd>{slip.bed_label}</dd></div>
        <div><dt>Clearance status</dt><dd>{slip.status}</dd></div>
        <div><dt>Approved by</dt><dd>{slip.approved_by}</dd></div>
        <div><dt>Approval date</dt><dd>{new Date(slip.approved_at).toLocaleString()}</dd></div>
        <div><dt>Verification reference</dt><dd>{slip.reference}</dd></div>
      </dl>
      <footer className="clearance-slip-footer"><span>Generated by the Adigrat University Dormitory Management System</span><span>Retain this reference for verification.</span></footer>
    </article>}
  </>;
}
