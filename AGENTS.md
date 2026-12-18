# DustForcast instructions for future sessions

> **WARNING — Person 1 only.** Read [PLAN.md](PLAN.md) first. It is the only active project plan. [LATER.md](LATER.md) is inactive and must not be used as the current work queue.

- Follow the five milestones in `PLAN.md` for satellite and ground data acquisition, preprocessing, spatial alignment, temporal alignment and dataset delivery. Use its “Where to resume” section for general requests to continue. Update progress there when verified work changes the next step.
- Treat [DATA_CONTRACT.md](DATA_CONTRACT.md) as the technical reference and [AUDIT.md](AUDIT.md) as evidence for the December 15 snapshot. References to other team members' tasks in those documents are context only.
- Do not start model training, forecasting experiments, dashboard expansion, scheduling, automated backups, alerts, report production or submission based on the previous roadmap, its dates or a generic request to continue. Only an explicit user request activates deferred work. A request for one deferred item applies to that item alone.
- Preserve the frozen team ZIP and its audit evidence. Use a new release ID for changed grid, timing, mask or station conventions. Keep station readings tied to their original IDs and record the native resolution of resampled data.
- The monitor reads saved data. `collect.py` can upload to Drive by default. Opening or reviewing the project does not authorize uploads, sharing or scheduling.
