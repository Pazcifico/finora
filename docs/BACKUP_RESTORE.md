# PostgreSQL backup and restore

`scripts/PostgresArchive.ps1` uses PostgreSQL tools bundled in the selected Compose container. It reads the configured database and role from that service. No password is embedded in command arguments or written into logs by the script.

```powershell
./scripts/PostgresArchive.ps1 -Action Backup -Archive backups/finora-local.dump
./scripts/PostgresArchive.ps1 -Action Restore -Archive backups/finora-local.dump -TargetDatabase finora_restore_review -ConfirmRestore
```

Use a fresh absolute or relative archive path. The backup uses `pg_dump --format=custom`, validates the catalog with `pg_restore --list`, and writes a SHA-256 sidecar. Keep both files in restricted storage. Archive files can contain all persisted application data, including identity records. Keep backups outside Git, build contexts and public hosting artifacts.

Restore accepts only a new destination prefixed `finora_restore_`. An explicit `-ConfirmRestore` switch is required. The script checks the hash and archive catalog, then creates the destination with `createdb`. A destination that already exists is rejected. Restore runs in a single transaction without replacing roles, ownership or grants and leaves the configured application database in place. If restore fails after creation, the new destination can remain for operator inspection. Destructive replacement is outside this utility.

Use archives from a trusted source. SHA-256 detects corruption when the expected hash is trusted. It does not authenticate the archive. Use the PostgreSQL 16 tools provided by the local cluster for the tested same-major workflow. For any cross-major recovery, test with the destination version and inspect object and extension compatibility first. Roles, grants, other databases, host settings and Ollama data require separate procedures. See [pg_dump](https://www.postgresql.org/docs/16/app-pgdump.html) and [pg_restore](https://www.postgresql.org/docs/16/app-pgrestore.html).

## Isolated verification

With the fictitious `finora-release` stack running, pass `-Isolated` to both commands and use a different fresh archive and target. Compare Alembic revision, row counts, exact numeric sums and row fingerprints from the source and destination. The Stage 9 drill matched these checks on 40 fictitious transactions and confirmed existing destinations and corrupted archives are rejected. The original development database was not used. The isolated evidence is under `frontend/qa-artifacts/stage9`.
