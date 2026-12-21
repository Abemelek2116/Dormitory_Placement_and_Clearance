import { useState, type ChangeEvent } from "react";
import { CheckCircle2, Download, FileSpreadsheet, RefreshCw, UploadCloud } from "lucide-react";

import { apiRequest, ApiError } from "../../api/client";
import { apiEndpoints } from "../../api/endpoints";

interface ImportRow {
  row_number: number;
  student_id: string;
  normalized_data: Record<string, string>;
  errors: string[];
  status: string;
}

interface ImportBatch {
  id: string;
  original_filename: string;
  status: string;
  total_rows: number;
  valid_rows: number;
  rejected_rows: number;
  imported_rows: number;
  committed_at: string | null;
  created_at?: string;
  preview_rows: ImportRow[];
  preview_truncated?: boolean;
}

interface ColumnMapping {
  student_id: string;
  full_name: string;
  first_name: string;
  father_name: string;
  grandfather_name: string;
  gender: string;
  department: string;
  batch: string;
  academic_year: string;
  student_status: string;
  official_email: string;
  compose_full_name: boolean;
}

interface RosterInspection {
  filename: string;
  headers: string[];
  suggested_mapping: ColumnMapping;
  missing_fields: string[];
  sample_rows: Array<Record<string, string>>;
}

const EMPTY_MAPPING: ColumnMapping = {
  student_id: "",
  full_name: "",
  first_name: "",
  father_name: "",
  grandfather_name: "",
  gender: "",
  department: "",
  batch: "",
  academic_year: "",
  student_status: "",
  official_email: "",
  compose_full_name: false,
};

const MAPPING_FIELDS: Array<{ key: keyof ColumnMapping; label: string }> = [
  { key: "student_id", label: "Student ID" },
  { key: "gender", label: "Gender" },
  { key: "department", label: "Department" },
  { key: "batch", label: "Batch" },
  { key: "academic_year", label: "Academic year (optional)" },
  { key: "student_status", label: "Student status (optional)" },
  { key: "official_email", label: "Official email (optional)" },
];

function missingFields(mapping: ColumnMapping): string[] {
  const missing = ["student_id", "gender", "department", "batch"].filter((field) => !mapping[field as keyof ColumnMapping]);
  if (mapping.compose_full_name) {
    if (!mapping.first_name) missing.push("first_name");
  } else if (!mapping.full_name) {
    missing.push("full_name");
  }
  return missing;
}

async function downloadAuthenticated(path: string, filename: string) {
  const response = await fetch(path, { credentials: "same-origin" });
  if (!response.ok) {
    const payload: unknown = await response.json().catch(() => null);
    const detail = payload && typeof payload === "object" && "detail" in payload ? String((payload as { detail: unknown }).detail) : "";
    throw new ApiError(response.status, detail || "The file could not be downloaded.", payload);
  }
  const blob = await response.blob();
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  URL.revokeObjectURL(url);
}

export function RosterImportPanel() {
  const [file, setFile] = useState<File | null>(null);
  const [inspection, setInspection] = useState<RosterInspection | null>(null);
  const [mapping, setMapping] = useState<ColumnMapping>(EMPTY_MAPPING);
  const [batch, setBatch] = useState<ImportBatch | null>(null);
  const [batches, setBatches] = useState<ImportBatch[]>([]);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);

  const unresolved = missingFields(mapping);

  async function refreshBatches() {
    try {
      const data = await apiRequest<ImportBatch[]>(apiEndpoints.rosterImports);
      setBatches(data);
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Could not load import history.");
    }
  }

  async function inspectFile(selected: File) {
    setBusy(true);
    setError("");
    setMessage("");
    setBatch(null);
    try {
      const formData = new FormData();
      formData.append("file", selected);
      const result = await apiRequest<RosterInspection>(`${apiEndpoints.rosterImports}inspect/`, {
        method: "POST",
        body: formData,
      });
      setInspection(result);
      setMapping({ ...EMPTY_MAPPING, ...result.suggested_mapping });
      setMessage(result.missing_fields.length
        ? "Headers were read. Map the remaining required columns before previewing."
        : "Headers were read and the columns were detected. Review the mapping, then preview the roster.");
    } catch (caught) {
      setInspection(null);
      setMapping(EMPTY_MAPPING);
      setError(caught instanceof ApiError ? caught.message : "The roster headers could not be read.");
    } finally {
      setBusy(false);
    }
  }

  async function handleFileChange(event: ChangeEvent<HTMLInputElement>) {
    const selected = event.target.files?.[0] ?? null;
    setFile(selected);
    setInspection(null);
    setMapping(EMPTY_MAPPING);
    setBatch(null);
    setError("");
    setMessage("");
    if (selected) await inspectFile(selected);
  }

  function updateMapping(field: keyof ColumnMapping, value: string) {
    setMapping((current) => ({ ...current, [field]: value }));
    setBatch(null);
  }

  async function preview() {
    if (!file || unresolved.length) return;
    setBusy(true);
    setError("");
    setMessage("");
    try {
      const formData = new FormData();
      formData.append("file", file);
      formData.append("column_mapping", JSON.stringify(mapping));
      const result = await apiRequest<ImportBatch>(apiEndpoints.rosterImports, {
        method: "POST",
        body: formData,
      });
      setBatch(result);
      setMessage("Preview created. No official student records have been imported yet.");
      await refreshBatches();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Roster preview failed.");
    } finally {
      setBusy(false);
    }
  }

  async function commit() {
    if (!batch) return;
    setBusy(true);
    setError("");
    try {
      const result = await apiRequest<ImportBatch>(`${apiEndpoints.rosterImports}${batch.id}/commit/`, {
        method: "POST",
        json: {},
      });
      const refreshed = await apiRequest<ImportBatch>(`${apiEndpoints.rosterImports}${batch.id}/`);
      setBatch(refreshed);
      setMessage(`${result.imported_rows} official student records imported. Existing records were left unchanged. Rejected rows were not saved as students.`);
      await refreshBatches();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Roster import could not be committed.");
    } finally {
      setBusy(false);
    }
  }

  async function downloadRejected() {
    if (!batch) return;
    setError("");
    try {
      await downloadAuthenticated(`${apiEndpoints.rosterImports}${batch.id}/rejected/`, `rejected-${batch.original_filename}.csv`);
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Rejected rows could not be downloaded.");
    }
  }

  async function downloadTemplate() {
    setError("");
    try {
      await downloadAuthenticated(`${apiEndpoints.rosterImports}template/`, "adigrat-roster-template.xlsx");
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "The template could not be downloaded.");
    }
  }

  return (
    <section className="panel admin-panel">
      <div className="panel-heading">
        <div><p className="eyebrow">OFFICIAL STUDENT DATA</p><h2>Roster import</h2></div>
        <span className="panel-icon gold-icon"><FileSpreadsheet size={19} /></span>
      </div>
      <p className="panel-description">Upload an authorized student roster, confirm the detected columns, inspect every row, then explicitly commit accepted records. Importing a roster does not create or activate login accounts.</p>
      <div className="upload-zone">
        <UploadCloud size={25} />
        <strong>Select a CSV or Excel workbook</strong>
        <span>Use the first worksheet. A full name column is optional when first, father, and grandfather names are present.</span>
        <input aria-label="Choose roster file" type="file" accept=".csv,.xlsx" onChange={(event) => void handleFileChange(event)} />
        {file && <small className="selected-file">{file.name} · {(file.size / 1024).toFixed(1)} KB</small>}
      </div>
      <div className="form-actions import-actions">
        <button className="secondary-button" type="button" onClick={() => void downloadTemplate()}><Download size={14} /> Download template</button>
        <button className="secondary-button" type="button" onClick={() => void refreshBatches()}><RefreshCw size={14} /> Refresh history</button>
      </div>
      {inspection && <div className="staff-form mapping-field">
        <h3>Detected columns</h3>
        <p className="fine-print">The first row was read as headers. Correct any mapping before previewing. Choose “Combine name columns” when the spreadsheet has first_name, father_name, and grandfather_name instead of full_name.</p>
        <div className="field-grid">
          <div className="field-full">
            <label className="field-label" htmlFor="map-full-name">Full name</label>
            <select className="text-input" id="map-full-name" value={mapping.compose_full_name ? "__compose__" : mapping.full_name} onChange={(event) => {
              const value = event.target.value;
              setMapping((current) => ({ ...current, compose_full_name: value === "__compose__", full_name: value === "__compose__" ? "" : value }));
              setBatch(null);
            }}>
              <option value="">Not mapped</option>
              <option value="__compose__">Combine first name, father name, and grandfather name</option>
              {inspection.headers.map((header) => <option key={`full-${header}`} value={header}>{header}</option>)}
            </select>
          </div>
          {mapping.compose_full_name && <>
            <div><label className="field-label" htmlFor="map-first-name">First name</label><HeaderSelect id="map-first-name" headers={inspection.headers} value={mapping.first_name} onChange={(value) => updateMapping("first_name", value)} /></div>
            <div><label className="field-label" htmlFor="map-father-name">Father name</label><HeaderSelect id="map-father-name" headers={inspection.headers} value={mapping.father_name} onChange={(value) => updateMapping("father_name", value)} /></div>
            <div><label className="field-label" htmlFor="map-grandfather-name">Grandfather name</label><HeaderSelect id="map-grandfather-name" headers={inspection.headers} value={mapping.grandfather_name} onChange={(value) => updateMapping("grandfather_name", value)} /></div>
          </>}
          {MAPPING_FIELDS.map((field) => <div key={field.key}>
            <label className="field-label" htmlFor={`map-${field.key}`}>{field.label}</label>
            <HeaderSelect id={`map-${field.key}`} headers={inspection.headers} value={String(mapping[field.key] ?? "")} onChange={(value) => updateMapping(field.key, value)} />
          </div>)}
        </div>
        {unresolved.length > 0 && <div className="form-alert form-alert-error" role="alert">Required mappings still missing: {unresolved.join(", ")}.</div>}
        {inspection.sample_rows.length > 0 && <div className="table-scroll">
          <table className="data-table">
            <thead><tr>{inspection.headers.map((header) => <th key={header}>{header}</th>)}</tr></thead>
            <tbody>{inspection.sample_rows.map((sample, index) => <tr key={`sample-${index}`}>{inspection.headers.map((header) => <td key={`${index}-${header}`}>{sample[header] || "—"}</td>)}</tr>)}</tbody>
          </table>
        </div>}
        <p className="fine-print">Sample rows are shown before validation. M and F become Male and Female. A batch stored as 2024.0 becomes 2024.</p>
      </div>}
      <div className="form-actions import-actions">
        <button className="primary-button" type="button" onClick={() => void preview()} disabled={!file || busy || unresolved.length > 0 || !inspection}>{busy ? "Processing…" : "Preview roster"}<UploadCloud size={16} /></button>
      </div>
      {error && <div className="form-alert form-alert-error" role="alert">{error}</div>}
      {message && <div className="form-alert form-alert-success" role="status"><CheckCircle2 size={15} /> {message}</div>}
      {batch && <div className="import-preview">
        <div className="preview-summary">
          <div><small>File</small><strong>{batch.original_filename}</strong></div>
          <div><small>Total rows</small><strong>{batch.total_rows}</strong></div>
          <div><small>Valid rows</small><strong className="text-emerald">{batch.valid_rows}</strong></div>
          <div><small>Rejected</small><strong className="text-warning">{batch.rejected_rows}</strong></div>
        </div>
        <div className="table-scroll"><table className="data-table"><thead><tr><th>Row</th><th>Student ID</th><th>Full name</th><th>Gender</th><th>Batch</th><th>Result</th><th>Validation</th></tr></thead><tbody>
          {batch.preview_rows.map((row) => <tr key={`${batch.id}-${row.row_number}`}><td>{row.row_number}</td><td>{row.student_id || "—"}</td><td>{row.normalized_data.full_name || "—"}</td><td>{row.normalized_data.gender_value || "—"}</td><td>{row.normalized_data.batch_value || "—"}</td><td><span className={`status-chip ${row.status === "VALID" || row.status === "IMPORTED" ? "status-approved" : "status-needs_review"}`}>{row.status.replaceAll("_", " ")}</span></td><td>{row.errors.length ? row.errors.join(" ") : "Ready"}</td></tr>)}
        </tbody></table></div>
        {batch.preview_truncated && <p className="fine-print">Only the first 100 rows are displayed here. All rows are retained in the import report.</p>}
        {batch.rejected_rows > 0 && <button className="secondary-button" type="button" onClick={() => void downloadRejected()}><Download size={14} /> Download rejected rows</button>}
        {batch.status === "PREVIEWED" && <button className="primary-button commit-button" type="button" onClick={() => void commit()} disabled={busy || batch.valid_rows === 0}>Commit {batch.valid_rows} valid records<CheckCircle2 size={16} /></button>}
        {batch.status === "COMMITTED" && <p className="form-note"><CheckCircle2 size={15} /> Import committed. {batch.imported_rows} new official records were created. No student accounts were activated.</p>}
      </div>}
      <div className="history-block">
        <h3>Recent import batches</h3>
        {batches.length === 0 ? <p className="muted-copy">No roster imports have been recorded.</p> : batches.slice(0, 8).map((item) => <div className="history-row" key={item.id}><span><strong>{item.original_filename}</strong><small>{new Date(item.committed_at ?? item.created_at ?? Date.now()).toLocaleString()}</small></span><span className="status-chip">{item.status}</span><span>{item.imported_rows}/{item.total_rows}</span></div>)}
      </div>
    </section>
  );
}

function HeaderSelect({ id, headers, value, onChange }: { id: string; headers: string[]; value: string; onChange: (value: string) => void }) {
  return (
    <select className="text-input" id={id} value={value} onChange={(event) => onChange(event.target.value)}>
      <option value="">Not mapped</option>
      {headers.map((header) => <option key={`${id}-${header}`} value={header}>{header}</option>)}
    </select>
  );
}
