import { useEffect, useState, type FormEvent } from "react";
import { BedDouble, Check, ClipboardList, RefreshCw, Search, ShieldCheck, Users, X } from "lucide-react";

import { apiRequest, ApiError } from "../../api/client";
import { apiEndpoints } from "../../api/endpoints";

interface PageResult<T> { count: number; next: string | null; previous: string | null; results: T[]; }
interface AcademicYear { id: string; name: string; start_date: string | null; end_date: string | null; is_active: boolean; }
interface PlacementRule { id: string; academic_year: string; academic_year_name: string; batch_matching_enabled: boolean; department_matching_enabled: boolean; updated_at: string; }
interface EligibleStudent { id: string; student_id: string; full_name: string; gender_value: string; department: string; batch: string; }
interface BedOption { id: string; block_code: string; block_name: string; room_number: string; bed_label: string; display_label: string; }
interface PlacementResult { id: string; student: { student_profile_id: string; student_id: string; full_name: string; department: string; batch: string }; suggested_bed: BedOption | null; bed_assignment_id: string | null; outcome: "SUGGESTED" | "ASSIGNED" | "UNPLACED" | "SKIPPED"; reason_code: string; reason: string; }
interface PlacementRun { id: string; academic_year: string; academic_year_name: string; created_by_name: string; status: "PREVIEWED" | "COMMITTED" | "FAILED"; total_students: number; suggested_count: number; assigned_count: number; unplaced_count: number; skipped_count: number; created_at: string; committed_at: string | null; }
interface TransferRequest { id: string; student_id: string; student_name: string; academic_year_name: string; current_bed: BedOption; requested_bed: BedOption; reason: string; status: string; submitted_at: string; }

function errorMessage(error: unknown): string {
  return error instanceof ApiError ? error.message : error instanceof Error ? error.message : "The request could not be completed.";
}

function statusClass(value: string): string {
  if (value === "ASSIGNED" || value === "APPROVED") return "status-approved";
  if (value === "UNPLACED" || value === "REJECTED") return "status-needs_review";
  if (value === "SKIPPED" || value === "ON_HOLD") return "status-pending_activation";
  return "";
}

export function PlacementWorkspace() {
  const [years, setYears] = useState<AcademicYear[]>([]);
  const [yearId, setYearId] = useState("");
  const [rules, setRules] = useState<PlacementRule | null>(null);
  const [students, setStudents] = useState<EligibleStudent[]>([]);
  const [selectedStudent, setSelectedStudent] = useState("");
  const [beds, setBeds] = useState<BedOption[]>([]);
  const [selectedBed, setSelectedBed] = useState("");
  const [manualRemarks, setManualRemarks] = useState("");
  const [run, setRun] = useState<PlacementRun | null>(null);
  const [runResults, setRunResults] = useState<PageResult<PlacementResult> | null>(null);
  const [runResultsPage, setRunResultsPage] = useState(1);
  const [transfers, setTransfers] = useState<TransferRequest[]>([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [studentSearch, setStudentSearch] = useState("");

  async function loadYears() {
    const response = await apiRequest<PageResult<AcademicYear>>(`${apiEndpoints.academicYears}?page_size=100`);
    const active = response.results.filter((year) => year.is_active);
    setYears(active);
    if (!yearId && active.length) setYearId(active[0].id);
  }

  async function loadRulesAndStudents(selectedYear: string) {
    if (!selectedYear) return;
    const [ruleData, studentData, transferData] = await Promise.all([
      apiRequest<PlacementRule>(`${apiEndpoints.placementRules}${selectedYear}/`),
      apiRequest<PageResult<EligibleStudent>>(`${apiEndpoints.eligibleStudents}?academic_year=${selectedYear}&page_size=100`),
      apiRequest<PageResult<TransferRequest>>(`${apiEndpoints.transfers}?status=PENDING&page_size=100`),
    ]);
    setRules(ruleData);
    setStudents(studentData.results);
    setTransfers(transferData.results);
  }

  async function refresh() {
    setLoading(true); setError("");
    try {
      await loadYears();
      if (yearId) await loadRulesAndStudents(yearId);
    } catch (caught) { setError(errorMessage(caught)); }
    finally { setLoading(false); }
  }

  useEffect(() => { void refresh(); }, []);

  useEffect(() => {
    if (!yearId) return;
    setRun(null); setRunResults(null); setRunResultsPage(1); setSelectedStudent(""); setSelectedBed(""); setBeds([]);
    setLoading(true); setError("");
    loadRulesAndStudents(yearId)
      .catch((caught: unknown) => setError(errorMessage(caught)))
      .finally(() => setLoading(false));
  }, [yearId]);

  async function saveRules() {
    if (!yearId || !rules) return;
    setBusy(true); setError(""); setNotice("");
    try {
      const updated = await apiRequest<PlacementRule>(`${apiEndpoints.placementRules}${yearId}/`, {
        method: "PATCH",
        json: {
          batch_matching_enabled: rules.batch_matching_enabled,
          department_matching_enabled: rules.department_matching_enabled,
        },
      });
      setRules(updated);
      setRun(null);
      setNotice("Placement rules saved. Generate a new preview to use the updated configuration.");
    } catch (caught) { setError(errorMessage(caught)); }
    finally { setBusy(false); }
  }

  async function loadRunResults(runId: string, page = 1) {
    const result = await apiRequest<PageResult<PlacementResult>>(`${apiEndpoints.placementRuns}${runId}/results/?page=${page}&page_size=50`);
    setRunResults(result);
    setRunResultsPage(page);
  }

  async function searchStudents() {
    if (!yearId) return;
    setError("");
    try {
      const query = new URLSearchParams({ academic_year: yearId, page_size: "100" });
      if (studentSearch.trim()) query.set("search", studentSearch.trim());
      const response = await apiRequest<PageResult<EligibleStudent>>(`${apiEndpoints.eligibleStudents}?${query.toString()}`);
      setStudents(response.results);
      if (selectedStudent && !response.results.some((item) => item.id === selectedStudent)) {
        setSelectedStudent(""); setSelectedBed(""); setBeds([]);
      }
    } catch (caught) { setError(errorMessage(caught)); }
  }

  async function createPreview() {
    if (!yearId) return;
    setBusy(true); setError(""); setNotice("");
    try {
      const created = await apiRequest<PlacementRun>(apiEndpoints.placementPreviews, {
        method: "POST", json: { academic_year: yearId },
      });
      setRun(created);
      await loadRunResults(created.id, 1);
      setNotice("Placement preview generated. No beds have been reserved or assigned yet.");
      await loadRulesAndStudents(yearId);
    } catch (caught) { setError(errorMessage(caught)); }
    finally { setBusy(false); }
  }

  async function commitPreview() {
    if (!run) return;
    const accepted = window.confirm(`Commit this preview for ${run.academic_year_name}? The system will recheck all students and beds before saving assignments.`);
    if (!accepted) return;
    setBusy(true); setError(""); setNotice("");
    try {
      const committed = await apiRequest<PlacementRun>(`${apiEndpoints.placementRuns}${run.id}/commit/`, { method: "POST", json: {} });
      setRun(committed);
      await loadRunResults(committed.id, 1);
      setNotice(`Placement run committed: ${committed.assigned_count} assigned, ${committed.unplaced_count} unplaced, ${committed.skipped_count} skipped.`);
      await loadRulesAndStudents(yearId);
    } catch (caught) { setError(errorMessage(caught)); }
    finally { setBusy(false); }
  }

  async function loadEligibleBeds(studentId: string) {
    setSelectedStudent(studentId); setSelectedBed(""); setBeds([]); setError("");
    if (!studentId || !yearId) return;
    try {
      const result = await apiRequest<BedOption[]>(`${apiEndpoints.eligibleBeds}?student=${studentId}&academic_year=${yearId}`);
      setBeds(result);
    } catch (caught) { setError(errorMessage(caught)); }
  }

  async function submitManualPlacement(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selectedStudent || !selectedBed || !yearId) return;
    setBusy(true); setError(""); setNotice("");
    try {
      await apiRequest(apiEndpoints.manualPlacement, {
        method: "POST",
        json: { student: selectedStudent, bed: selectedBed, academic_year: yearId, remarks: manualRemarks },
      });
      setNotice("Manual placement saved successfully.");
      setSelectedStudent(""); setSelectedBed(""); setManualRemarks(""); setBeds([]);
      setRun(null); setRunResults(null);
      await loadRulesAndStudents(yearId);
    } catch (caught) { setError(errorMessage(caught)); }
    finally { setBusy(false); }
  }

  async function decideTransfer(transferId: string, decision: "APPROVE" | "REJECT") {
    const note = decision === "REJECT" ? window.prompt("Enter the reason for rejecting this transfer:") : "Destination bed revalidated at decision time.";
    if (decision === "REJECT" && !note?.trim()) return;
    if (decision === "APPROVE" && !window.confirm("Approve this transfer? The old placement will be released and the new bed assigned atomically.")) return;
    setBusy(true); setError(""); setNotice("");
    try {
      await apiRequest(`${apiEndpoints.transfers}${transferId}/decision/`, {
        method: "POST", json: { decision, decision_note: note || "" },
      });
      setNotice(`Transfer request ${decision.toLowerCase()}d.`);
      const response = await apiRequest<PageResult<TransferRequest>>(`${apiEndpoints.transfers}?status=PENDING&page_size=100`);
      setTransfers(response.results);
    } catch (caught) { setError(errorMessage(caught)); }
    finally { setBusy(false); }
  }

  return <section className="placement-workspace">
    <div className="panel admin-panel">
      <div className="panel-heading"><div><p className="eyebrow">COORDINATOR WORKSPACE</p><h2>Student placement</h2><p className="panel-description">Preview a transparent allocation before committing. Gender compatibility is mandatory; batch and department matching follow the configured rules.</p></div><span className="panel-icon"><BedDouble size={19} /></span></div>
      {error && <div className="form-alert form-alert-error" role="alert">{error}</div>}
      {notice && <div className="form-alert form-alert-success" role="status">{notice}</div>}
      <div className="placement-toolbar">
        <label><span className="field-label">Academic year</span><select className="text-input" value={yearId} onChange={(event) => setYearId(event.target.value)}><option value="">Select academic year</option>{years.map((year) => <option key={year.id} value={year.id}>{year.name}</option>)}</select></label>
        <button className="secondary-button placement-refresh" type="button" onClick={() => void refresh()} disabled={loading || busy}><RefreshCw size={13} /> Refresh</button>
      </div>
      {!loading && years.length === 0 && <div className="empty-panel">No active academic year is configured. Ask the system administrator to create the approved academic-year record in the Academic Years section.</div>}
      {rules && <div className="placement-rule-panel">
        <div><p className="eyebrow">CURRENT ALLOCATION RULES</p><strong>Mandatory gender compatibility</strong><small>Every candidate bed must satisfy the mapped official roster gender category.</small></div>
        <label className="switch-row"><input type="checkbox" checked={rules.batch_matching_enabled} onChange={(event) => setRules({ ...rules, batch_matching_enabled: event.target.checked })} /><span><strong>Match batch</strong><small>Require room batch label to match official student batch.</small></span></label>
        <label className="switch-row"><input type="checkbox" checked={rules.department_matching_enabled} onChange={(event) => setRules({ ...rules, department_matching_enabled: event.target.checked })} /><span><strong>Match department</strong><small>Require room department label to match official department.</small></span></label>
        <button className="secondary-button" type="button" onClick={() => void saveRules()} disabled={busy}>Save placement rules</button>
      </div>}
      <div className="placement-actions">
        <div><p className="eyebrow">AUTOMATIC PLACEMENT</p><strong>Preview before assignment</strong><small>The preview suggests beds but does not reserve them. Commit rechecks current availability.</small></div>
        <button className="primary-button" type="button" onClick={() => void createPreview()} disabled={!yearId || busy || loading}><ClipboardList size={14} /> {busy ? "Processing…" : "Generate placement preview"}</button>
      </div>
    </div>

    {run && <section className="panel admin-panel">
      <div className="panel-heading"><div><p className="eyebrow">PLACEMENT RUN · {run.status}</p><h2>{run.academic_year_name}</h2><p className="panel-description">Generated by {run.created_by_name} · {new Date(run.created_at).toLocaleString()}</p></div><span className="panel-icon"><ShieldCheck size={19} /></span></div>
      <div className="placement-stats"><div><small>Total students</small><strong>{run.total_students}</strong></div><div><small>{run.status === "COMMITTED" ? "Assigned" : "Suggested"}</small><strong>{run.status === "COMMITTED" ? run.assigned_count : run.suggested_count}</strong></div><div><small>Unplaced</small><strong>{run.unplaced_count}</strong></div><div><small>Skipped</small><strong>{run.skipped_count}</strong></div></div>
      {run.status === "PREVIEWED" && <div className="placement-commit-row"><span>Commit only after reviewing student outcomes and unplaced reasons.</span><button className="primary-button" type="button" onClick={() => void commitPreview()} disabled={busy || run.suggested_count === 0}><Check size={14} /> Commit placement run</button></div>}
      {runResults && <><div className="table-scroll"><table className="data-table"><thead><tr><th>Student</th><th>Department / batch</th><th>Suggested bed</th><th>Outcome</th><th>Explanation</th></tr></thead><tbody>{runResults.results.map((result) => <tr key={result.id}><td><strong>{result.student.student_id}</strong><small>{result.student.full_name}</small></td><td>{result.student.department}<small>{result.student.batch}</small></td><td>{result.suggested_bed?.display_label || "—"}</td><td><span className={`status-chip ${statusClass(result.outcome)}`}>{result.outcome}</span></td><td><strong>{result.reason_code || "Ready"}</strong><small>{result.reason}</small></td></tr>)}</tbody></table></div><div className="dormitory-page-controls"><small>Showing {(runResultsPage - 1) * 50 + (runResults.count ? 1 : 0)}–{Math.min(runResultsPage * 50, runResults.count)} of {runResults.count} results</small><div><button className="secondary-button" type="button" disabled={!runResults.previous || busy} onClick={() => void loadRunResults(run.id, runResultsPage - 1)}>Previous</button><button className="secondary-button" type="button" disabled={!runResults.next || busy} onClick={() => void loadRunResults(run.id, runResultsPage + 1)}>Next</button></div></div></>}
      <p className="fine-print">Placement outcomes are paginated. An automatic run preserves a snapshot of eligibility configuration; changed configuration requires a new preview.</p>
    </section>}

    <section className="panel admin-panel">
      <div className="panel-heading"><div><p className="eyebrow">AUTHORIZED EXCEPTION WORKFLOW</p><h2>Manual placement</h2><p className="panel-description">Manual placement uses the same gender, optional matching, active-bed and duplicate-assignment validations.</p></div><span className="panel-icon"><Users size={19} /></span></div>
      <form className="manual-placement-form" onSubmit={(event) => void submitManualPlacement(event)}>
        <label><span className="field-label">Find student</span><div className="input-wrap"><Search size={14} /><input value={studentSearch} onChange={(event) => setStudentSearch(event.target.value)} onKeyDown={(event) => { if (event.key === "Enter") { event.preventDefault(); void searchStudents(); } }} placeholder="Search student ID or name" /></div><button className="secondary-button" type="button" onClick={() => void searchStudents()} disabled={!yearId}>Search official student records</button><select className="text-input" value={selectedStudent} onChange={(event) => void loadEligibleBeds(event.target.value)} required><option value="">Select an eligible student ({students.length} loaded)</option>{students.map((student) => <option key={student.id} value={student.id}>{student.student_id} — {student.full_name}</option>)}</select></label>
        <label><span className="field-label">Compatible available bed</span><select className="text-input" value={selectedBed} onChange={(event) => setSelectedBed(event.target.value)} required disabled={!selectedStudent}><option value="">{selectedStudent ? "Select a compatible bed" : "Select a student first"}</option>{beds.map((bed) => <option key={bed.id} value={bed.id}>{bed.display_label}</option>)}</select><small className="fine-print">Only beds matching the selected student's current rules are shown.</small></label>
        <label className="manual-remarks"><span className="field-label">Reason / remarks (optional)</span><input className="text-input" value={manualRemarks} onChange={(event) => setManualRemarks(event.target.value)} maxLength={500} placeholder="Record why manual placement was used" /></label>
        <button className="primary-button manual-submit" type="submit" disabled={busy || !selectedStudent || !selectedBed}><Check size={14} /> Save manual placement</button>
      </form>
      {students.length === 0 && yearId && <div className="empty-panel">No unplaced verified student accounts are available in the currently loaded search results. Search by student ID or name to find another record.</div>}
    </section>

    <section className="panel admin-panel">
      <div className="panel-heading"><div><p className="eyebrow">TRANSFER APPROVAL QUEUE</p><h2>Pending room transfers</h2><p className="panel-description">Approvals revalidate the requested bed and preserve the previous assignment as history.</p></div><span className="panel-icon"><RefreshCw size={19} /></span></div>
      {transfers.length === 0 ? <div className="empty-panel">There are no pending transfer requests.</div> : <div className="transfer-card-list">{transfers.map((transfer) => <article className="transfer-card" key={transfer.id}><div className="transfer-card-heading"><div><strong>{transfer.student_id} · {transfer.student_name}</strong><small>{transfer.academic_year_name} · Submitted {new Date(transfer.submitted_at).toLocaleString()}</small></div><span className="status-chip">PENDING</span></div><div className="transfer-route"><div><small>Current bed</small><strong>{transfer.current_bed.display_label}</strong></div><div className="transfer-arrow">→</div><div><small>Requested bed</small><strong>{transfer.requested_bed.display_label}</strong></div></div><p>{transfer.reason}</p><div className="form-actions"><button className="primary-button" type="button" onClick={() => void decideTransfer(transfer.id, "APPROVE")} disabled={busy}><Check size={13} /> Approve transfer</button><button className="secondary-button" type="button" onClick={() => void decideTransfer(transfer.id, "REJECT")} disabled={busy}><X size={13} /> Reject</button></div></article>)}</div>}
    </section>
  </section>;
}
