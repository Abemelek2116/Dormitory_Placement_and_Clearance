import { useEffect, useState, type FormEvent } from "react";
import { BedDouble, Blocks, Building2, Check, Plus, RefreshCw, ShieldCheck, Users, X } from "lucide-react";

import { apiRequest, ApiError } from "../../api/client";
import { apiEndpoints } from "../../api/endpoints";

interface PageResult<T> {
  count: number;
  next: string | null;
  previous: string | null;
  results: T[];
}

interface GenderCategory {
  id: string;
  code: string;
  name: string;
  description: string;
  is_active: boolean;
}

interface Block {
  id: string;
  code: string;
  name: string;
  description: string;
  compatible_gender_categories: GenderCategory[];
  is_active: boolean;
  room_count: number;
  bed_count: number;
  occupied_beds: number;
  available_beds: number;
}

interface Room {
  id: string;
  block: string;
  block_code: string;
  room_number: string;
  department_label: string;
  batch_label: string;
  compatible_gender_categories: GenderCategory[];
  is_active: boolean;
  bed_count: number;
  occupied_beds: number;
  available_beds: number;
}

interface Bed {
  id: string;
  room: string;
  block_code: string;
  room_number: string;
  bed_label: string;
  is_active: boolean;
  is_occupied: boolean;
  active_assignment_count: number;
}

interface GenderMapping {
  id: string;
  roster_value: string;
  category: string;
  category_name: string;
  is_active: boolean;
}

interface StaffUser {
  id: string;
  username: string;
  display_name: string;
  role: string;
  is_active: boolean;
}

interface ProctorAssignment {
  id: string;
  block: string;
  block_code: string;
  block_name: string;
  proctor: string;
  proctor_username: string;
  proctor_name: string;
  assigned_at: string;
  ended_at: string | null;
  is_active: boolean;
  notes: string;
}

const pageQuery = (page: number) => `?page=${page}&page_size=100`;

function errorText(error: unknown, fallback: string): string {
  return error instanceof ApiError ? error.message : error instanceof Error ? error.message : fallback;
}

function PageControls({ page, total, previous, next, onPrevious, onNext }: {
  page: number; total: number; previous: boolean; next: boolean; onPrevious: () => void; onNext: () => void;
}) {
  const first = total === 0 ? 0 : (page - 1) * 100 + 1;
  const last = Math.min(page * 100, total);
  return <div className="dormitory-page-controls"><small>Showing {first}–{last} of {total}</small><div><button className="secondary-button" type="button" disabled={!previous} onClick={onPrevious}>Previous</button><button className="secondary-button" type="button" disabled={!next} onClick={onNext}>Next</button></div></div>;
}

export function DormitoryManagement() {
  const [activeTab, setActiveTab] = useState<"structure" | "compatibility" | "proctors">("structure");
  const [blocks, setBlocks] = useState<PageResult<Block>>({ count: 0, next: null, previous: null, results: [] });
  const [rooms, setRooms] = useState<PageResult<Room>>({ count: 0, next: null, previous: null, results: [] });
  const [beds, setBeds] = useState<PageResult<Bed>>({ count: 0, next: null, previous: null, results: [] });
  const [blockPage, setBlockPage] = useState(1);
  const [roomPage, setRoomPage] = useState(1);
  const [bedPage, setBedPage] = useState(1);
  const [categories, setCategories] = useState<GenderCategory[]>([]);
  const [mappings, setMappings] = useState<GenderMapping[]>([]);
  const [staff, setStaff] = useState<StaffUser[]>([]);
  const [assignments, setAssignments] = useState<PageResult<ProctorAssignment>>({ count: 0, next: null, previous: null, results: [] });
  const [assignmentPage, setAssignmentPage] = useState(1);
  const [search, setSearch] = useState("");
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [editTarget, setEditTarget] = useState<{ kind: "block" | "room" | "bed"; id: string; values: Record<string, string | string[]> } | null>(null);

  const [blockForm, setBlockForm] = useState({ code: "", name: "", description: "", compatible_gender_category_ids: [] as string[] });
  const [roomForm, setRoomForm] = useState({ block: "", room_number: "", department_label: "", batch_label: "", compatible_gender_category_ids: [] as string[] });
  const [bedForm, setBedForm] = useState({ room: "", bed_label: "" });
  const [categoryForm, setCategoryForm] = useState({ code: "", name: "", description: "" });
  const [mappingForm, setMappingForm] = useState({ roster_value: "", category: "" });
  const [assignmentForm, setAssignmentForm] = useState({ block: "", proctor: "", notes: "" });

  async function loadStructure() {
    const [blockData, roomData, bedData] = await Promise.all([
      apiRequest<PageResult<Block>>(`${apiEndpoints.dormitoryBlocks}${pageQuery(blockPage)}`),
      apiRequest<PageResult<Room>>(`${apiEndpoints.dormitoryRooms}${pageQuery(roomPage)}`),
      apiRequest<PageResult<Bed>>(`${apiEndpoints.dormitoryBeds}${pageQuery(bedPage)}`),
    ]);
    setBlocks(blockData); setRooms(roomData); setBeds(bedData);
  }

  async function loadCompatibility() {
    const [categoryData, mappingData] = await Promise.all([
      apiRequest<GenderCategory[]>(apiEndpoints.genderCategories),
      apiRequest<GenderMapping[]>(apiEndpoints.rosterGenderMappings),
    ]);
    setCategories(categoryData); setMappings(mappingData);
  }

  async function loadProctors() {
    const [staffData, assignmentData] = await Promise.all([
      apiRequest<StaffUser[]>(`${apiEndpoints.staff}?role=PROCTOR`),
      apiRequest<PageResult<ProctorAssignment>>(`${apiEndpoints.proctorAssignments}${pageQuery(assignmentPage)}`),
    ]);
    setStaff(staffData.filter((item) => item.role === "PROCTOR" && item.is_active));
    setAssignments(assignmentData);
  }

  async function loadAll() {
    setLoading(true); setError("");
    try { await Promise.all([loadStructure(), loadCompatibility(), loadProctors()]); }
    catch (caught) { setError(errorText(caught, "Could not load dormitory configuration.")); }
    finally { setLoading(false); }
  }

  useEffect(() => { void loadAll(); }, [blockPage, roomPage, bedPage, assignmentPage]);

  async function runAction(action: () => Promise<unknown>, success: string): Promise<boolean> {
    setBusy(true); setError(""); setNotice("");
    try { await action(); setNotice(success); await loadAll(); return true; }
    catch (caught) { setError(errorText(caught, "The dormitory operation could not be completed.")); return false; }
    finally { setBusy(false); }
  }

  async function createBlock(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (await runAction(() => apiRequest(apiEndpoints.dormitoryBlocks, { method: "POST", json: blockForm }), "Dormitory block created.")) {
      setBlockForm({ code: "", name: "", description: "", compatible_gender_category_ids: [] });
    }
  }

  async function createRoom(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (await runAction(() => apiRequest(apiEndpoints.dormitoryRooms, { method: "POST", json: roomForm }), "Room created.")) {
      setRoomForm({ block: "", room_number: "", department_label: "", batch_label: "", compatible_gender_category_ids: [] });
    }
  }

  async function createBed(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (await runAction(() => apiRequest(apiEndpoints.dormitoryBeds, { method: "POST", json: bedForm }), "Individual bed created.")) {
      setBedForm({ room: "", bed_label: "" });
    }
  }

  async function createCategory(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (await runAction(() => apiRequest(apiEndpoints.genderCategories, { method: "POST", json: categoryForm }), "Gender category created.")) {
      setCategoryForm({ code: "", name: "", description: "" });
    }
  }

  async function createMapping(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (await runAction(() => apiRequest(apiEndpoints.rosterGenderMappings, { method: "POST", json: mappingForm }), "Roster gender value mapped.")) {
      setMappingForm({ roster_value: "", category: "" });
    }
  }

  async function createAssignment(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (await runAction(() => apiRequest(apiEndpoints.proctorAssignments, { method: "POST", json: assignmentForm }), "Proctor assigned to block.")) {
      setAssignmentForm({ block: "", proctor: "", notes: "" });
    }
  }

  function beginEditBlock(block: Block) {
    setEditTarget({ kind: "block", id: block.id, values: {
      code: block.code,
      name: block.name,
      description: block.description,
      compatible_gender_category_ids: block.compatible_gender_categories.map((item) => item.id),
    } });
  }

  function beginEditRoom(room: Room) {
    setEditTarget({ kind: "room", id: room.id, values: {
      room_number: room.room_number,
      department_label: room.department_label,
      batch_label: room.batch_label,
      compatible_gender_category_ids: room.compatible_gender_categories.map((item) => item.id),
    } });
  }

  function beginEditBed(bed: Bed) {
    setEditTarget({ kind: "bed", id: bed.id, values: { bed_label: bed.bed_label } });
  }

  async function saveEdit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!editTarget) return;
    const endpoint = editTarget.kind === "block"
      ? `${apiEndpoints.dormitoryBlocks}${editTarget.id}/`
      : editTarget.kind === "room"
        ? `${apiEndpoints.dormitoryRooms}${editTarget.id}/`
        : `${apiEndpoints.dormitoryBeds}${editTarget.id}/`;
    const completed = await runAction(
      () => apiRequest(endpoint, { method: "PATCH", json: editTarget.values }),
      `${editTarget.kind === "block" ? "Block" : editTarget.kind === "room" ? "Room" : "Bed"} details updated.`,
    );
    if (completed) setEditTarget(null);
  }

  async function toggleBlock(block: Block) {
    await runAction(() => apiRequest(`${apiEndpoints.dormitoryBlocks}${block.id}/`, { method: "PATCH", json: { is_active: !block.is_active } }), `Block ${block.code} updated.`);
  }

  async function toggleRoom(room: Room) {
    await runAction(() => apiRequest(`${apiEndpoints.dormitoryRooms}${room.id}/`, { method: "PATCH", json: { is_active: !room.is_active } }), `Room ${room.room_number} updated.`);
  }

  async function toggleBed(bed: Bed) {
    await runAction(() => apiRequest(`${apiEndpoints.dormitoryBeds}${bed.id}/`, { method: "PATCH", json: { is_active: !bed.is_active } }), `Bed ${bed.bed_label} updated.`);
  }

  async function toggleCategory(category: GenderCategory) {
    await runAction(() => apiRequest(`${apiEndpoints.genderCategories}${category.id}/`, { method: "PATCH", json: { is_active: !category.is_active } }), `Category ${category.name} updated.`);
  }

  async function toggleMapping(mapping: GenderMapping) {
    await runAction(() => apiRequest(`${apiEndpoints.rosterGenderMappings}${mapping.id}/`, { method: "PATCH", json: { is_active: !mapping.is_active } }), `Roster mapping ${mapping.roster_value} updated.`);
  }

  async function endAssignment(assignment: ProctorAssignment) {
    if (!window.confirm(`End ${assignment.proctor_name}'s assignment to ${assignment.block_code}?`)) return;
    await runAction(() => apiRequest(`${apiEndpoints.proctorAssignments}${assignment.id}/end/`, { method: "POST", json: {} }), "Proctor assignment ended.");
  }

  const visibleBlocks = blocks.results.filter((block) => `${block.code} ${block.name}`.toLowerCase().includes(search.toLowerCase()));
  const visibleRooms = rooms.results.filter((room) => `${room.block_code} ${room.room_number}`.toLowerCase().includes(search.toLowerCase()));
  const visibleBeds = beds.results.filter((bed) => `${bed.block_code} ${bed.room_number} ${bed.bed_label}`.toLowerCase().includes(search.toLowerCase()));
  const activeBlocks = blocks.results.filter((block) => block.is_active);
  const activeRooms = rooms.results.filter((room) => room.is_active);

  return (
    <section className="panel admin-panel dormitory-management">
      <div className="panel-heading"><div><p className="eyebrow">PHYSICAL DORMITORY CONFIGURATION</p><h2>Blocks, rooms and individual beds</h2></div><span className="panel-icon"><Building2 size={19} /></span></div>
      <p className="panel-description">Create the physical structure one record at a time. Occupancy is calculated from active placement records; bed availability is not stored as a manually editable counter.</p>
      <nav className="dormitory-tabs" aria-label="Dormitory configuration sections">
        <button type="button" className={activeTab === "structure" ? "active" : ""} onClick={() => setActiveTab("structure")}><Blocks size={14} /> Structure</button>
        <button type="button" className={activeTab === "compatibility" ? "active" : ""} onClick={() => setActiveTab("compatibility")}><ShieldCheck size={14} /> Gender compatibility</button>
        <button type="button" className={activeTab === "proctors" ? "active" : ""} onClick={() => setActiveTab("proctors")}><Users size={14} /> Proctor assignments</button>
        <button className="dormitory-refresh" type="button" onClick={() => void loadAll()} disabled={loading}><RefreshCw size={13} /> Refresh</button>
      </nav>
      {error && <div className="form-alert form-alert-error" role="alert">{error}</div>}
      {notice && <div className="form-alert form-alert-success" role="status">{notice}</div>}
      {loading ? <div className="empty-panel">Loading dormitory configuration…</div> : <>
        {activeTab === "structure" && <>
          <div className="dormitory-summary-grid">
            <div><small>Blocks in current page</small><strong>{blocks.results.length}</strong></div>
            <div><small>Rooms in current page</small><strong>{rooms.results.length}</strong></div>
            <div><small>Active beds in current page</small><strong>{beds.results.filter((bed) => bed.is_active).length}</strong></div>
            <div><small>Occupied beds in current page</small><strong>{beds.results.filter((bed) => bed.is_occupied).length}</strong></div>
          </div>
          <div className="dormitory-search-row"><label className="visually-hidden" htmlFor="dormitory-search">Search physical records</label><input id="dormitory-search" className="text-input" placeholder="Search block, room or bed on this page…" value={search} onChange={(event) => setSearch(event.target.value)} /></div>
          <div className="dormitory-forms-grid">
            <form className="staff-form" onSubmit={createBlock}>
              <h3><Blocks size={15} /> Create block</h3>
              <label className="field-label" htmlFor="block-code">Block code</label><input className="text-input" id="block-code" required maxLength={30} value={blockForm.code} onChange={(event) => setBlockForm({ ...blockForm, code: event.target.value })} />
              <label className="field-label" htmlFor="block-name">Block name</label><input className="text-input" id="block-name" required maxLength={120} value={blockForm.name} onChange={(event) => setBlockForm({ ...blockForm, name: event.target.value })} />
              <label className="field-label" htmlFor="block-description">Description</label><input className="text-input" id="block-description" value={blockForm.description} onChange={(event) => setBlockForm({ ...blockForm, description: event.target.value })} />
              <label className="field-label" htmlFor="block-genders">Compatible gender categories</label><select className="text-input dormitory-multi-select" id="block-genders" multiple value={blockForm.compatible_gender_category_ids} onChange={(event) => setBlockForm({ ...blockForm, compatible_gender_category_ids: Array.from(event.target.selectedOptions, (option) => option.value) })}>{categories.filter((category) => category.is_active).map((category) => <option key={category.id} value={category.id}>{category.name}</option>)}</select>
              <button className="primary-button" type="submit" disabled={busy || !categories.some((category) => category.is_active)}><Plus size={14} /> Create block</button>
              {!categories.some((category) => category.is_active) && <small className="muted-copy">Create an approved category in the compatibility tab first.</small>}
            </form>
            <form className="staff-form" onSubmit={createRoom}>
              <h3><Building2 size={15} /> Create room</h3>
              <label className="field-label" htmlFor="room-block">Dormitory block</label><select className="text-input" id="room-block" required value={roomForm.block} onChange={(event) => setRoomForm({ ...roomForm, block: event.target.value })}><option value="">Select block</option>{activeBlocks.map((block) => <option value={block.id} key={block.id}>{block.code} — {block.name}</option>)}</select>
              <label className="field-label" htmlFor="room-number">Room number</label><input className="text-input" id="room-number" required value={roomForm.room_number} onChange={(event) => setRoomForm({ ...roomForm, room_number: event.target.value })} />
              <div className="field-grid"><div><label className="field-label" htmlFor="room-department">Department label (optional)</label><input className="text-input" id="room-department" value={roomForm.department_label} onChange={(event) => setRoomForm({ ...roomForm, department_label: event.target.value })} /></div><div><label className="field-label" htmlFor="room-batch">Batch label (optional)</label><input className="text-input" id="room-batch" value={roomForm.batch_label} onChange={(event) => setRoomForm({ ...roomForm, batch_label: event.target.value })} /></div></div>
              <label className="field-label" htmlFor="room-genders">Narrow room gender compatibility (optional)</label><select className="text-input dormitory-multi-select" id="room-genders" multiple value={roomForm.compatible_gender_category_ids} onChange={(event) => setRoomForm({ ...roomForm, compatible_gender_category_ids: Array.from(event.target.selectedOptions, (option) => option.value) })}>{categories.filter((category) => category.is_active).map((category) => <option key={category.id} value={category.id}>{category.name}</option>)}</select>
              <small className="muted-copy">Leave empty to inherit the block's configured categories. Room settings can only narrow block compatibility.</small>
              <button className="primary-button" type="submit" disabled={busy || !activeBlocks.length}><Plus size={14} /> Create room</button>
            </form>
            <form className="staff-form" onSubmit={createBed}>
              <h3><BedDouble size={15} /> Create individual bed</h3>
              <label className="field-label" htmlFor="bed-room">Room</label><select className="text-input" id="bed-room" required value={bedForm.room} onChange={(event) => setBedForm({ ...bedForm, room: event.target.value })}><option value="">Select room</option>{activeRooms.map((room) => <option value={room.id} key={room.id}>{room.block_code} / {room.room_number}</option>)}</select>
              <label className="field-label" htmlFor="bed-label">Bed label</label><input className="text-input" id="bed-label" required value={bedForm.bed_label} onChange={(event) => setBedForm({ ...bedForm, bed_label: event.target.value })} />
              <p className="muted-copy">Every physical bed is a separate record. Do not enter a room capacity here.</p>
              <button className="primary-button" type="submit" disabled={busy || !activeRooms.length}><Plus size={14} /> Create bed</button>
            </form>
          </div>
          <div className="history-block"><h3>Dormitory blocks</h3><div className="table-scroll"><table className="data-table"><thead><tr><th>Block</th><th>Compatible categories</th><th>Rooms</th><th>Beds</th><th>Occupied</th><th>Available</th><th>Status</th><th>Action</th></tr></thead><tbody>{visibleBlocks.map((block) => <tr key={block.id}><td><strong>{block.code}</strong><small>{block.name}</small></td><td>{block.compatible_gender_categories.map((category) => category.name).join(", ") || "Not configured"}</td><td>{block.room_count}</td><td>{block.bed_count}</td><td>{block.occupied_beds}</td><td>{block.available_beds}</td><td><span className={`status-chip ${block.is_active ? "status-approved" : "status-needs_review"}`}>{block.is_active ? "ACTIVE" : "INACTIVE"}</span></td><td><div className="dormitory-row-actions"><button className="text-button" type="button" disabled={busy} onClick={() => beginEditBlock(block)}>Edit</button><button className="text-button" type="button" disabled={busy} onClick={() => void toggleBlock(block)}>{block.is_active ? "Deactivate" : "Activate"}</button></div></td></tr>)}</tbody></table></div><PageControls page={blockPage} total={blocks.count} previous={Boolean(blocks.previous)} next={Boolean(blocks.next)} onPrevious={() => setBlockPage((value) => Math.max(1, value - 1))} onNext={() => setBlockPage((value) => value + 1)} /></div>
          <div className="history-block"><h3>Rooms</h3><div className="table-scroll"><table className="data-table"><thead><tr><th>Block / Room</th><th>Department label</th><th>Batch label</th><th>Beds</th><th>Occupied</th><th>Available</th><th>Status</th><th>Action</th></tr></thead><tbody>{visibleRooms.map((room) => <tr key={room.id}><td><strong>{room.block_code} / {room.room_number}</strong><small>{room.compatible_gender_categories.length ? `Restricted: ${room.compatible_gender_categories.map((item) => item.name).join(", ")}` : "Inherits block compatibility"}</small></td><td>{room.department_label || "—"}</td><td>{room.batch_label || "—"}</td><td>{room.bed_count}</td><td>{room.occupied_beds}</td><td>{room.available_beds}</td><td>{room.is_active ? "ACTIVE" : "INACTIVE"}</td><td><div className="dormitory-row-actions"><button className="text-button" type="button" disabled={busy} onClick={() => beginEditRoom(room)}>Edit</button><button className="text-button" type="button" disabled={busy} onClick={() => void toggleRoom(room)}>{room.is_active ? "Deactivate" : "Activate"}</button></div></td></tr>)}</tbody></table></div><PageControls page={roomPage} total={rooms.count} previous={Boolean(rooms.previous)} next={Boolean(rooms.next)} onPrevious={() => setRoomPage((value) => Math.max(1, value - 1))} onNext={() => setRoomPage((value) => value + 1)} /></div>
          <div className="history-block"><h3>Individual beds</h3><div className="table-scroll"><table className="data-table"><thead><tr><th>Physical bed</th><th>Current state</th><th>Active assignments</th><th>Action</th></tr></thead><tbody>{visibleBeds.map((bed) => <tr key={bed.id}><td><strong>{bed.block_code} / {bed.room_number} / {bed.bed_label}</strong></td><td>{!bed.is_active ? "INACTIVE" : bed.is_occupied ? "OCCUPIED" : "AVAILABLE"}</td><td>{bed.active_assignment_count}</td><td><div className="dormitory-row-actions"><button className="text-button" type="button" disabled={busy} onClick={() => beginEditBed(bed)}>Edit</button><button className="text-button" type="button" disabled={busy} onClick={() => void toggleBed(bed)}>{bed.is_active ? "Deactivate" : "Activate"}</button></div></td></tr>)}</tbody></table></div><PageControls page={bedPage} total={beds.count} previous={Boolean(beds.previous)} next={Boolean(beds.next)} onPrevious={() => setBedPage((value) => Math.max(1, value - 1))} onNext={() => setBedPage((value) => value + 1)} /></div>
        </>}
        {activeTab === "compatibility" && <>
          <div className="dormitory-forms-grid dormitory-two-columns">
            <form className="staff-form" onSubmit={createCategory}>
              <h3><ShieldCheck size={15} /> Approved gender category</h3>
              <label className="field-label" htmlFor="gender-code">Configuration code</label><input className="text-input" id="gender-code" required value={categoryForm.code} onChange={(event) => setCategoryForm({ ...categoryForm, code: event.target.value })} />
              <label className="field-label" htmlFor="gender-name">Display name</label><input className="text-input" id="gender-name" required value={categoryForm.name} onChange={(event) => setCategoryForm({ ...categoryForm, name: event.target.value })} />
              <label className="field-label" htmlFor="gender-description">Description</label><input className="text-input" id="gender-description" value={categoryForm.description} onChange={(event) => setCategoryForm({ ...categoryForm, description: event.target.value })} />
              <button className="primary-button" type="submit" disabled={busy}><Plus size={14} /> Create category</button>
            </form>
            <form className="staff-form" onSubmit={createMapping}>
              <h3><Check size={15} /> Map official roster value</h3>
              <label className="field-label" htmlFor="roster-gender-value">Exact value appearing in the imported roster</label><input className="text-input" id="roster-gender-value" required value={mappingForm.roster_value} onChange={(event) => setMappingForm({ ...mappingForm, roster_value: event.target.value })} />
              <label className="field-label" htmlFor="roster-gender-category">Approved category</label><select className="text-input" id="roster-gender-category" required value={mappingForm.category} onChange={(event) => setMappingForm({ ...mappingForm, category: event.target.value })}><option value="">Select category</option>{categories.filter((category) => category.is_active).map((category) => <option key={category.id} value={category.id}>{category.name}</option>)}</select>
              <button className="primary-button" type="submit" disabled={busy || !categories.some((category) => category.is_active)}><Plus size={14} /> Save mapping</button>
            </form>
          </div>
          <div className="history-block"><h3>Configured categories</h3><div className="dormitory-card-list">{categories.map((category) => <article className="dormitory-mini-card" key={category.id}><div><strong>{category.name}</strong><small>{category.code} · {category.description || "No description"}</small></div><span>{category.is_active ? "ACTIVE" : "INACTIVE"}</span><button className="text-button" type="button" disabled={busy} onClick={() => void toggleCategory(category)}>{category.is_active ? "Deactivate" : "Reactivate"}</button></article>)}</div></div>
          <div className="history-block"><h3>Official roster value mappings</h3><div className="table-scroll"><table className="data-table"><thead><tr><th>Roster value</th><th>Mapped category</th><th>Status</th><th>Action</th></tr></thead><tbody>{mappings.map((mapping) => <tr key={mapping.id}><td>{mapping.roster_value}</td><td>{mapping.category_name}</td><td>{mapping.is_active ? "ACTIVE" : "INACTIVE"}</td><td><button className="text-button" type="button" disabled={busy} onClick={() => void toggleMapping(mapping)}>{mapping.is_active ? "Deactivate" : "Reactivate"}</button></td></tr>)}</tbody></table></div></div>
          <p className="fine-print">These values must be confirmed against the university's official roster and approved dormitory policy. Unmapped student values are never automatically treated as compatible.</p>
        </>}
        {activeTab === "proctors" && <>
          <form className="staff-form dormitory-assignment-form" onSubmit={createAssignment}>
            <h3><Users size={15} /> Assign a proctor to a block</h3>
            <div className="field-grid"><div><label className="field-label" htmlFor="assignment-block">Dormitory block</label><select className="text-input" id="assignment-block" required value={assignmentForm.block} onChange={(event) => setAssignmentForm({ ...assignmentForm, block: event.target.value })}><option value="">Select block</option>{activeBlocks.map((block) => <option key={block.id} value={block.id}>{block.code} — {block.name}</option>)}</select></div><div><label className="field-label" htmlFor="assignment-proctor">Active proctor account</label><select className="text-input" id="assignment-proctor" required value={assignmentForm.proctor} onChange={(event) => setAssignmentForm({ ...assignmentForm, proctor: event.target.value })}><option value="">Select proctor</option>{staff.map((proctor) => <option key={proctor.id} value={proctor.id}>{proctor.display_name} ({proctor.username})</option>)}</select></div></div>
            <label className="field-label" htmlFor="assignment-notes">Notes (optional)</label><input className="text-input" id="assignment-notes" value={assignmentForm.notes} onChange={(event) => setAssignmentForm({ ...assignmentForm, notes: event.target.value })} />
            <button className="primary-button" type="submit" disabled={busy || !activeBlocks.length || !staff.length}><Plus size={14} /> Assign proctor</button>
          </form>
          <div className="history-block"><h3>Proctor-to-block assignment history</h3><div className="table-scroll"><table className="data-table"><thead><tr><th>Proctor</th><th>Block</th><th>Assigned</th><th>Status</th><th>Notes</th><th>Action</th></tr></thead><tbody>{assignments.results.map((assignment) => <tr key={assignment.id}><td><strong>{assignment.proctor_name}</strong><small>{assignment.proctor_username}</small></td><td>{assignment.block_code} — {assignment.block_name}</td><td>{new Date(assignment.assigned_at).toLocaleString()}</td><td>{assignment.is_active ? "ACTIVE" : "ENDED"}</td><td>{assignment.notes || "—"}</td><td>{assignment.is_active && <button className="text-button danger-text" type="button" disabled={busy} onClick={() => void endAssignment(assignment)}><X size={12} /> End assignment</button>}</td></tr>)}</tbody></table></div><PageControls page={assignmentPage} total={assignments.count} previous={Boolean(assignments.previous)} next={Boolean(assignments.next)} onPrevious={() => setAssignmentPage((value) => Math.max(1, value - 1))} onNext={() => setAssignmentPage((value) => value + 1)} /></div>
        </>}
      </>}
      {editTarget && <div className="dormitory-modal-backdrop" role="presentation" onMouseDown={(event) => { if (event.target === event.currentTarget && !busy) setEditTarget(null); }}>
        <section className="dormitory-edit-modal" role="dialog" aria-modal="true" aria-labelledby="dormitory-edit-title">
          <div className="panel-heading"><div><p className="eyebrow">UPDATE PHYSICAL RECORD</p><h2 id="dormitory-edit-title">Edit {editTarget.kind}</h2></div><button className="icon-button" type="button" aria-label="Close edit dialog" disabled={busy} onClick={() => setEditTarget(null)}><X size={16} /></button></div>
          <form className="staff-form" onSubmit={saveEdit}>
            {Object.entries(editTarget.values).map(([key, value]) => key === "compatible_gender_category_ids" ? <div key={key}>
              <label className="field-label" htmlFor="edit-compatible-genders">Compatible categories {editTarget.kind === "room" ? "(empty inherits block policy)" : ""}</label>
              <select id="edit-compatible-genders" className="text-input" multiple size={Math.min(Math.max(categories.filter((item) => item.is_active).length, 2), 6)} value={value as string[]} onChange={(event) => setEditTarget((current) => current ? { ...current, values: { ...current.values, [key]: Array.from(event.target.selectedOptions, (option) => option.value) } } : current)}>
                {categories.filter((item) => item.is_active).map((category) => <option key={category.id} value={category.id}>{category.name}</option>)}
              </select>
            </div> : <div key={key}>
              <label className="field-label" htmlFor={`edit-${key}`}>{key.replaceAll("_", " ").replace(/^./, (letter) => letter.toUpperCase())}</label>
              <input id={`edit-${key}`} className="text-input" value={value as string} maxLength={key === "description" ? 500 : 150} onChange={(event) => setEditTarget((current) => current ? { ...current, values: { ...current.values, [key]: event.target.value } } : current)} />
            </div>)}
            <div className="dormitory-modal-actions"><button className="secondary-button" type="button" disabled={busy} onClick={() => setEditTarget(null)}>Cancel</button><button className="primary-button" type="submit" disabled={busy}>Save changes</button></div>
          </form>
        </section>
      </div>}
      <p className="fine-print">Changing or deactivating a block, room or bed is restricted when doing so would invalidate active occupancy or rewrite established placement history.</p>
    </section>
  );
}
