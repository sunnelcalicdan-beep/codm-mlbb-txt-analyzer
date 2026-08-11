# Database migrations

`001_initial.sql` is the production PostgreSQL schema. Apply it once with a migration runner or directly with `psql` before starting the worker:

```bash
psql "$DATABASE_URL" -f migrations/001_initial.sql
```

The application also calls SQLAlchemy metadata creation during startup so a fresh local SQLite database works without a migration command. PostgreSQL deployments should still apply the checked-in schema as part of release setup.