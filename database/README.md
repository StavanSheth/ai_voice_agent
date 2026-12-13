# database

Local PostgreSQL 16 (from conda-forge, no admin needed), port **5433**, user `kvoice`, database `kvoice`,
listening on localhost only with trust auth (a laptop demo; don't expose it).

```
database\db start     # first run creates database\data and applies schema.sql
database\db psql      # SQL shell
database\db stop
```

Tables (see `schema.sql`): `sessions` (one per run, with the dummy application as JSON),
`turns` (masked transcript + timings), `consent_events` (audit of every consent/permission tap).
