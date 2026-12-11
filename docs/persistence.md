# Persistent state

SQLite uses WAL and foreign keys. Each successful command writes one runtime event inside the same transaction as its domain changes. The audit process appends a deterministic digest to its ordered event chain without storing request bodies.

Command connections are pooled per thread and database, so the WAL stays attached and no request pays the last-connection checkpoint on close. `synchronous=NORMAL` lets commits return without waiting for the WAL fsync; committed rows are visible to every connection at once and survive a process crash, while checkpoints and the snapshot below provide the on-disk durability points.

The storage process creates a consistent SQLite backup and checks its integrity before atomically replacing `latest.snapshot`. Copy it outside the active volume before removing the volume. Restore to a separate database while the service is stopped, open the copy and run `PRAGMA integrity_check` before switching the configured path.

Schema initialization applies the root domain schema once. Ordered migration files are named by their intended application order and are applied under a write lock.
