# Portable Database Setup (`db_init`)

Run these steps on a new machine to start **PostgreSQL 16 + Redis + MongoDB** and initialize the schema via Django migrations:

1. **Start PostgreSQL 16 + Redis + MongoDB (Docker):**
   ```powershell
   cd db_init
   docker compose up -d
   ```
   - `postgres:16-alpine` creates the `autoriders` database (`svc_migrate` owner) and runs `postgres_init.sql` to create the `svc_app` runtime user (DML + sequence usage only).
   - `mongo:7` runs `mongo_init.js`. *(If using native local MongoDB instead of Docker, run `mongosh < db_init\mongo_init.js`.)*
   - *(If using native local PostgreSQL instead of Docker, create the `autoriders` database, optionally run `db_init\postgres_init.sql`, and set `DATABASE_URL` in `backend\.env`.)*

2. **Apply Django Migrations & Seed RBAC + Initial Super Admin:**
   ```powershell
   cd ..\backend
   python manage.py migrate
   ```
   - Creates all tables, `PL/pgSQL` payroll immutability triggers, the 5 RBAC Groups, and the initial `super_admin` (`admin@autoriders.in`).
   - In production, run `migrate` with `svc_migrate` and run the app (`gunicorn`) with `svc_app`.
