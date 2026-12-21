# Phase 3 — Milestone E: Inventory and clearance

**Status:** Source implementation added; runtime verification pending.

## Scope delivered

Milestone E adds the property inventory and student clearance workflows required by the academic proposal and selected project decisions.

### Inventory domain

- `InventoryItem` is an administrator-managed catalog of approved property types.
- `IssuedItem` records the original issue against a `BedAssignment`, including quantity, issue condition, issuing proctor and a snapshot of whether that item was returnable at issue time (`must_return_at_issue`).
- `ItemReturn` is an append-only event, so partial returns remain individually traceable.
- `DamageRecord` is an append-only damaged/missing-property finding with quantity, remarks, recorder and timestamp.
- The item code, name and return policy cannot be changed once an item type has issue history. Administrators deactivate the old type and create a new one instead.
- Issue, return and damage operations lock the placement first and validate the active proctor's block assignment. Returns cannot exceed the outstanding quantity; missing and damaged quantities are bounded by the issued quantity rules.
- A catalog's current return rule does not rewrite historical issue obligations.

### Clearance domain

- `ClearanceRequest` provides one traceable case for each placement. No row represents the original user-facing status **Not requested**; stored cases use **Submitted**, **On hold** or **Approved**.
- `ClearanceInspection` stores the proctor's summary and a serialized inventory snapshot.
- Approval requires a completed inspection after the latest submission and the current inventory snapshot must still match that inspection. Any intervening issue, return or damage event requires a fresh inspection.
- `PaymentVerificationRecord` is a separate authorized staff action. It records receipt reference, result, verifier, timestamp, remarks and the specific damage/missing findings covered.
- The `clearance.verify_payment` permission is independent of the four user roles. A proctor role alone does not grant it. Detailed receipt references and verifier remarks are redacted from ordinary student/proctor clearance representations unless the requester has this permission. An authorized system administrator can grant/revoke the permission through staff account management.
- `ClearanceEvent` stores submission, resubmission, inspection, payment verification, hold and approval history.
- Only an approved clearance can produce a printable slip. The slip uses a unique public reference and contains the student, ID, block, room, bed, academic year, status, approving proctor and approval timestamp.

## Clearance policy configuration

`ClearancePolicy` is configured per academic year. It includes:

- `require_returnable_property_returned` — whether the university requires returnable property to be returned or formally recorded as missing before clearance approval.
- `payment_verification_required_for_damage_or_missing` — `true` means receipt verification is required for each relevant finding; `false` means it is not required; `null` means the university has not confirmed the rule. When there are damage/missing findings and the value is `null`, approval is blocked with `PAYMENT_POLICY_UNCONFIRMED`.
- `release_bed_on_approval` — `true` releases the placement's bed on approval; `false` keeps the assignment active; `null` means the university has not confirmed bed-release behavior and the system does not release it implicitly.
- `policy_notes` — administrator-entered confirmation notes.

The system never calculates a fee or connects to a payment gateway. A receipt reference is not considered verified until a separately authorized user records an explicit result.

## Transaction and history protections

- Inventory operations serialize on the placement row before locking the specific issued-item row.
- Inspection and final decision operations use a consistent lock order: placement, clearance request, then issued-item rows.
- Payment verification uses the placement then clearance lock order before locking the selected findings.
- Clearance approval locks the academic-year policy row before evaluating policy blockers; the same locked policy values are used for the decision and saved in the approval event and audit metadata.
- New inventory issues, returns and damage/missing records are rejected after clearance approval.
- Inventory snapshots convert UUID and timestamp values to JSON-safe strings.
- Important inventory catalog and clearance-policy changes create audit entries with before/after values where relevant.
- Django admin is read-only for inventory and clearance operational records, so admin forms cannot bypass the service-layer workflow. Supported changes occur through authorized application APIs.

## API endpoints

| Method | Endpoint | Purpose / permission |
|---|---|---|
| GET/POST | `/api/v1/inventory/item-types/` | Read active catalog / system administrator creates item types |
| PATCH | `/api/v1/inventory/item-types/{item_id}/` | System administrator updates/deactivates a catalog item |
| GET/POST | `/api/v1/inventory/issues/` | Scoped inventory read / assigned proctor issues property |
| GET/POST | `/api/v1/inventory/returns/` | Scoped return history / assigned proctor records returns |
| GET/POST | `/api/v1/inventory/damages/` | Scoped findings / assigned proctor records damage or missing items |
| GET/POST | `/api/v1/clearance/requests/` | Role-scoped queue / student submits or resubmits own request |
| GET | `/api/v1/clearance/requests/{clearance_id}/` | Authorized clearance detail |
| POST | `/api/v1/clearance/requests/{clearance_id}/inspection/` | Assigned block proctor records inspection |
| POST | `/api/v1/clearance/requests/{clearance_id}/decision/` | Assigned block proctor approves or holds |
| GET | `/api/v1/clearance/requests/{clearance_id}/slip/` | Authorized scope; approved only |
| GET/POST | `/api/v1/clearance/payment-verifications/` | Separate `clearance.verify_payment` permission |
| GET/PATCH | `/api/v1/clearance/policies/{academic_year_id}/` | Staff read / system administrator update and audit |
| POST | `/api/v1/admin/staff/{user_id}/` | Administrator grants/revokes `set_payment_verification` permission action |

## Frontend screens

- Administrator: **Inventory & clearance** manages the property catalog and academic-year clearance policies.
- Administrator and other authorized verifiers: **Receipt verification** selects unresolved findings, records receipt reference and outcome, and sees verification history.
- Proctor: assigned-block **Inventory and clearance** workspace issues/returns property, records findings, inspects requests, and makes final decisions. Receipt verification is shown only where the user separately has that permission.
- Student: **Your clearance status** submits/resubmits, tracks events and hold remarks, and prints the approved clearance slip.

## Important limitations

- No actual university property catalog, fee schedule, receipt validation integration or approval policy has been supplied. Demonstration settings and records must be clearly fictional.
- The system does not independently establish whether a physical receipt is genuine; it records the decision of a separately authorized verifier under the university's process.
- The source implementation has not been run against PostgreSQL in the current workspace. Model checks, migrations, service/API tests, frontend typecheck/build and browser journeys remain pending runtime verification.


## Additional lifecycle and student visibility rules

- End-of-year clearance is permitted for an existing active placement even when its academic year is no longer open for new allocations. Closing an academic year for new placement must not make the prior occupants unable to complete clearance.
- Student inventory reads are scoped to the authenticated student's own placement records. The student portal displays issue-time property policy, quantities, returns and outstanding balances without exposing another student's issue history.
- A `DAMAGED` record applies to an item that has been returned and inspected in damaged condition. A `MISSING` record applies to an item that remains outstanding. This prevents the same units from being simultaneously represented as returned-damaged and still missing.
