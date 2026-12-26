# Database backup

`nuvela_backup.sql` is a plain-SQL `pg_dump` (PostgreSQL 16) of the database after
`python manage.py migrate` and `python manage.py seed_demo`: the site content in English,
Turkish and Arabic, 4 doctors with working hours, demo staff and patient accounts,
appointments, reviews and contact messages.

Restore into an empty database:

```bash
createdb nuvela
psql -d nuvela -f nuvela_backup.sql
```

Create a fresh backup:

```bash
pg_dump --no-owner --no-privileges -d nuvela -f nuvela_backup.sql
```
