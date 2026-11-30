# Alternative platform (prototype)

Infrastructure prototype by Sagi Azuz (login, roles, courses). Evaluated and kept as future work; not part of the delivered app. See [docs/components.md](../docs/components.md).

- The delivered app (all 5 features) is in [`../attendance/`](../attendance/README.md).
- These files were moved here from the repository root with `git mv` (history kept, nothing deleted). All paths in `docker-compose*.yml` are relative to this folder (`./backend`, `./frontend`, `.env`), so `docker compose up` is run from inside `alternative-platform/` (copy `.env.example` to `.env` first).
