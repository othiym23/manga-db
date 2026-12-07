-- Passwords for the roles this stack's services log in as, from
-- POSTGRES_PASSWORD (runs once, when the data directory is created).
-- Upstream's roles.sql also sets pgbouncer and supabase_functions_admin; this
-- stack runs neither supavisor nor Edge Functions, and supabase_functions_admin
-- does not exist without upstream's webhooks.sql, which would fail init.
\set pgpass `echo "$POSTGRES_PASSWORD"`

ALTER USER authenticator WITH PASSWORD :'pgpass';
ALTER USER supabase_auth_admin WITH PASSWORD :'pgpass';
ALTER USER supabase_storage_admin WITH PASSWORD :'pgpass';
