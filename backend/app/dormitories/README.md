# Dormitories domain

This Django app owns the physical dormitory structure and the configuration used to determine gender compatibility.

## Models

- `GenderCategory`: university-approved internal compatibility categories. No real university values are seeded.
- `RosterGenderMapping`: case-insensitive mapping from literal official-roster values to a configured category.
- `DormitoryBlock`: physical block and its allowed gender categories.
- `Room`: room within a block, with optional narrower gender categories and optional batch/department labels consumed by the academic-year placement rules.
- `Bed`: one physical bed per database row. Bed availability is not stored on this table.
- `BlockProctorAssignment`: time-bounded proctor-to-block scope; ended assignments remain as history.

## Important rules

1. An unmapped/inactive roster gender value fails closed.
2. Room compatibility may narrow, but never broaden, the block's categories. An empty room override means inherit the block categories.
3. Occupancy and availability are derived from active `placements.BedAssignment` rows.
4. A proctor can read only blocks with their active proctor assignments.
5. A block, room or bed cannot be deactivated if it still has active placements; block deactivation also requires ending active proctor assignments first.
6. Physical block/room/bed identifiers cannot be rewritten after related placement history exists.
7. Structure mutations use the audited API; the Django admin is read-only for these domain models.

## API

See `docs/architecture/phase3-milestone-c.md` and the root README for endpoint tables and UI instructions.

## Testing

Tests cover API role scope, derived occupancy, proctor assignment, gender matching and partial-unique assignment constraints. They must be executed against PostgreSQL before these behaviors are considered verified.
