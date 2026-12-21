# Placements app

The placements domain contains academic years, coordinator-controlled matching rules, active/historical bed assignments, placement runs/results and transfer requests.

## Business rules

- Gender compatibility is mandatory and unresolved official roster mappings fail closed.
- Batch and department matching are independent switches per academic year.
- Students and beds are considered in a deterministic first-fit order.
- Preview is non-reserving and commit revalidates eligibility and current availability.
- Manual placement uses the same validation service as automatic placement.
- Transfer approval atomically releases the old assignment and creates the new one.
- Active physical beds are unique across all academic years; active student placements are unique within an academic year.
- Placement, transfer and rule changes serialize on the academic-year row before acquiring further locks.

## Services

- `services/eligibility.py`: shared rule evaluation and bed context.
- `services/placement.py`: preview, configuration snapshot, commit and manual placement.
- `services/rules.py`: safe coordinator rule updates.
- `services/transfers.py`: student transfer submission and coordinator decisions.

See `docs/architecture/phase3-milestone-d.md` for the workflow and API contract. Run tests only after configuring PostgreSQL; see `docs/testing/phase3-milestone-d-status.md`.
