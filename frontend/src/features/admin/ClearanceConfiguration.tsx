import { useEffect, useState, type FormEvent } from "react";
import { AlertCircle, Package, Save, ShieldCheck } from "lucide-react";
import { apiRequest, ApiError } from "../../api/client";
import { apiEndpoints } from "../../api/endpoints";

interface Page<T> { count: number; results: T[]; next: string | null; previous: string | null; }
interface AcademicYear { id: string; name: string; is_active: boolean; }
interface ItemType { id: string; code: string; name: string; description: string; must_return: boolean; is_active: boolean; }
interface ClearancePolicy {
  id: string; academic_year: string; academic_year_name: string; require_returnable_property_returned: boolean;
  payment_verification_required_for_damage_or_missing: boolean | null; release_bed_on_approval: boolean | null; policy_notes: string;
}
const message = (error: unknown) => error instanceof ApiError ? error.message : error instanceof Error ? error.message : "The operation could not be completed.";

export function ClearanceConfiguration() {
  const [years, setYears] = useState<AcademicYear[]>([]);
  const [items, setItems] = useState<ItemType[]>([]);
  const [yearId, setYearId] = useState("");
  const [policy, setPolicy] = useState<ClearancePolicy | null>(null);
  const [code, setCode] = useState("");
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [mustReturn, setMustReturn] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);

  async function loadBase() {
    const [yearPage, itemPage] = await Promise.all([
      apiRequest<Page<AcademicYear>>(`${apiEndpoints.academicYears}?page_size=100`),
      apiRequest<Page<ItemType>>(`${apiEndpoints.inventoryItemTypes}?page_size=100`),
    ]);
    setYears(yearPage.results); setItems(itemPage.results);
    if (!yearId && yearPage.results.length) setYearId(yearPage.results[0].id);
  }

  async function loadPolicy(id: string) {
    if (!id) { setPolicy(null); return; }
    const data = await apiRequest<ClearancePolicy>(`/api/v1/clearance/policies/${id}/`);
    setPolicy(data);
  }

  useEffect(() => { loadBase().catch((e: unknown) => setError(message(e))); }, []);
  useEffect(() => { if (yearId) loadPolicy(yearId).catch((e: unknown) => setError(message(e))); }, [yearId]);

  async function createItem(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setBusy(true); setError(""); setNotice("");
    try {
      await apiRequest(apiEndpoints.inventoryItemTypes, { method: "POST", json: { code, name, description, must_return: mustReturn, is_active: true } });
      setCode(""); setName(""); setDescription(""); setNotice("Property type created."); await loadBase();
    } catch (e) { setError(message(e)); }
    finally { setBusy(false); }
  }

  async function toggleItem(item: ItemType) {
    setBusy(true); setError(""); setNotice("");
    try {
      await apiRequest(`${apiEndpoints.inventoryItemTypes}${item.id}/`, { method: "PATCH", json: { is_active: !item.is_active } });
      setNotice(`${item.name} ${item.is_active ? "deactivated" : "reactivated"}.`); await loadBase();
    } catch (e) { setError(message(e)); }
    finally { setBusy(false); }
  }

  async function savePolicy(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); if (!policy) return;
    setBusy(true); setError(""); setNotice("");
    try {
      const saved = await apiRequest<ClearancePolicy>(`/api/v1/clearance/policies/${yearId}/`, { method: "PATCH", json: {
        require_returnable_property_returned: policy.require_returnable_property_returned,
        payment_verification_required_for_damage_or_missing: policy.payment_verification_required_for_damage_or_missing,
        release_bed_on_approval: policy.release_bed_on_approval,
        policy_notes: policy.policy_notes,
      } });
      setPolicy(saved); setNotice("Clearance policy saved. Decisions will use the current academic-year policy.");
    } catch (e) { setError(message(e)); }
    finally { setBusy(false); }
  }

  return <section className="clearance-config-workspace">
    {error && <div className="form-alert form-alert-error" role="alert"><AlertCircle size={14} /> {error}</div>}
    {notice && <div className="form-alert form-alert-success" role="status">{notice}</div>}
    <section className="panel admin-panel">
      <div className="panel-heading"><div><p className="eyebrow">PROPERTY CATALOG</p><h2>Configurable dormitory items</h2><p className="panel-description">Manage item types such as keys, mattresses, pillows and other university-approved property. Historical issue records are preserved when an item type is deactivated.</p></div><span className="panel-icon"><Package size={19} /></span></div>
      <form className="inventory-issue-form" onSubmit={(event) => void createItem(event)}>
        <label><span className="field-label">Item code</span><input className="text-input" required maxLength={40} value={code} onChange={(e) => setCode(e.target.value)} placeholder="e.g. KEY" /></label>
        <label><span className="field-label">Item name</span><input className="text-input" required maxLength={120} value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g. Room key" /></label>
        <label className="wide-field"><span className="field-label">Description</span><input className="text-input" maxLength={500} value={description} onChange={(e) => setDescription(e.target.value)} /></label>
        <label className="switch-row"><input type="checkbox" checked={mustReturn} onChange={(e) => setMustReturn(e.target.checked)} /><span><strong>Return required</strong><small>Outstanding quantities are considered during clearance.</small></span></label>
        <button className="primary-button" type="submit" disabled={busy}>Create property type</button>
      </form>
      <div className="table-scroll"><table className="data-table"><thead><tr><th>Code</th><th>Item</th><th>Return required</th><th>Status</th><th>Action</th></tr></thead><tbody>
        {items.map((item) => <tr key={item.id}><td>{item.code}</td><td><strong>{item.name}</strong><small>{item.description}</small></td><td>{item.must_return ? "Yes" : "No"}</td><td>{item.is_active ? "Active" : "Inactive"}</td><td><button className="secondary-button" type="button" disabled={busy} onClick={() => void toggleItem(item)}>{item.is_active ? "Deactivate" : "Reactivate"}</button></td></tr>)}
        {!items.length && <tr><td colSpan={5}>No property types configured yet.</td></tr>}
      </tbody></table></div>
    </section>

    <section className="panel admin-panel">
      <div className="panel-heading"><div><p className="eyebrow">CLEARANCE POLICY</p><h2>Academic-year clearance settings</h2><p className="panel-description">Unconfirmed university rules remain explicitly unconfirmed. When damage or missing property is recorded, approval is blocked until the payment requirement is configured.</p></div><span className="panel-icon"><ShieldCheck size={19} /></span></div>
      <label><span className="field-label">Academic year</span><select className="text-input" value={yearId} onChange={(e) => setYearId(e.target.value)}><option value="">Select academic year</option>{years.map((year) => <option key={year.id} value={year.id}>{year.name}{year.is_active ? " · Active" : " · Inactive"}</option>)}</select></label>
      {policy && <form className="clearance-policy-form" onSubmit={(event) => void savePolicy(event)}>
        <label className="switch-row"><input type="checkbox" checked={policy.require_returnable_property_returned} onChange={(e) => setPolicy({ ...policy, require_returnable_property_returned: e.target.checked })} /><span><strong>Require returnable property to be returned or formally recorded missing</strong><small>Based on the documented clearance workflow.</small></span></label>
        <label><span className="field-label">Receipt verification when damage or missing property exists</span><select className="text-input" value={policy.payment_verification_required_for_damage_or_missing === null ? "UNCONFIRMED" : policy.payment_verification_required_for_damage_or_missing ? "REQUIRED" : "NOT_REQUIRED"} onChange={(e) => setPolicy({ ...policy, payment_verification_required_for_damage_or_missing: e.target.value === "UNCONFIRMED" ? null : e.target.value === "REQUIRED" })}><option value="UNCONFIRMED">Not confirmed by university</option><option value="REQUIRED">Required</option><option value="NOT_REQUIRED">Not required</option></select></label>
        <label><span className="field-label">Release the bed when clearance is approved</span><select className="text-input" value={policy.release_bed_on_approval === null ? "UNCONFIRMED" : policy.release_bed_on_approval ? "YES" : "NO"} onChange={(e) => setPolicy({ ...policy, release_bed_on_approval: e.target.value === "UNCONFIRMED" ? null : e.target.value === "YES" })}><option value="UNCONFIRMED">Not confirmed by university</option><option value="YES">Yes, release the bed</option><option value="NO">No, keep assignment active</option></select></label>
        <label><span className="field-label">Policy confirmation notes</span><textarea className="text-input" rows={3} maxLength={1500} value={policy.policy_notes} onChange={(e) => setPolicy({ ...policy, policy_notes: e.target.value })} placeholder="Record the approved policy source or meeting/decision reference." /></label>
        <button className="primary-button" type="submit" disabled={busy}><Save size={14} /> Save clearance policy</button>
      </form>}
    </section>
  </section>;
}
