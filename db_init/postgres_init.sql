-- PostgreSQL 16 role setup for AutoRiders Django monolith
-- svc_migrate is the database owner (POSTGRES_USER) used only for migrations and trigger DDL.
-- svc_app is the single runtime DB user used by Django (DML + sequence usage only; no DDL/DROP/TRUNCATE/TRIGGER).

DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'svc_app') THEN
        CREATE ROLE svc_app LOGIN PASSWORD 'dev_app_pass';
    END IF;
END
$$;

GRANT CONNECT ON DATABASE autoriders TO svc_app;
GRANT USAGE ON SCHEMA public TO svc_app;

-- Default privileges for tables and sequences created by svc_migrate
ALTER DEFAULT PRIVILEGES FOR ROLE svc_migrate IN SCHEMA public
    GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO svc_app;

ALTER DEFAULT PRIVILEGES FOR ROLE svc_migrate IN SCHEMA public
    GRANT USAGE, SELECT ON SEQUENCES TO svc_app;
