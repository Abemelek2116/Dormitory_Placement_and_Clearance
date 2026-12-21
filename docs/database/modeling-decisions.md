# Database modeling decisions

The complete logical model is maintained in the Phase 2 design record and will be converted into Django models in the relevant Phase 3 domain milestones.

Key invariants:

1. Every physical bed is its own record under exactly one room.
2. A room's allocatable capacity is derived from active beds, not a second manually maintained counter.
3. A bed has no more than one active assignment.
4. A student has no more than one active placement in the same academic year.
5. Historical assignments are retained after transfer.
6. Proctor-to-block scope is represented as a historical assignment relation.
7. Receipt verification and proctor clearance decisions are separate records and permissions.
8. Referenced historical records are protected from destructive deletion.

Conditional unique constraints will be implemented with Django `UniqueConstraint(condition=...)` and verified against PostgreSQL.


## Milestone C dormitory and occupancy decisions (11 December 2026)

- `DormitoryBlock` contains `Room`; `Room` contains physical `Bed` rows. Each bed has an identifier unique within its room.
- Room and bed foreign keys use `PROTECT` so referenced physical records cannot be cascade-deleted. Deactivation is the normal lifecycle operation.
- `GenderCategory` holds university-approved compatibility categories; `RosterGenderMapping` maps the literal official roster value to a category. Unmapped values fail closed.
- A block must have explicitly configured gender categories before its beds can be compatible. An optional room-level category list narrows the block's categories; an empty room list inherits the block's categories.
- `BlockProctorAssignment` has active/end timestamps, unique active block/proctor pair constraint, and audit history.
- `AcademicYear` and `BedAssignment` provide the occupancy relationship. `BedAssignment` keeps ACTIVE, RELEASED and CANCELLED rows.
- PostgreSQL conditional unique constraints enforce one active assignment per bed and one active assignment per student/academic year.
- Bed occupancy is annotated from active assignments. Room and block counts are derived from active bed and room records plus active assignments; no editable occupancy counters are stored.
- A room or bed cannot be moved or relabelled after assignment history exists. Deactivation cannot invalidate active occupancy; a block cannot be deactivated while active proctor assignments remain.
- The automatic placement preview/commit service is intentionally not implemented in this milestone; it will consume these models and the fail-closed gender-compatibility service in the placement milestone.
