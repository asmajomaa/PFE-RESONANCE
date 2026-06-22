-- =============================================================================
-- RLS hardening migration (2026-06-20)
-- Fixes the per-user isolation holes found in the RBAC audit.
--
-- Run this AFTER the existing schema.sql / mastery.sql have been applied.
-- It is idempotent: safe to re-run.
-- =============================================================================

-- -----------------------------------------------------------------------------
-- 1. student_mastery: kill the world-open "FOR ALL USING(true)" policy.
--    Writes now go exclusively through the backend service_role key (which
--    bypasses RLS by design). Authenticated end users may only READ their own
--    rows; they get NO direct insert/update/delete path.
-- -----------------------------------------------------------------------------
alter table if exists student_mastery enable row level security;

drop policy if exists "System can update mastery" on student_mastery;
drop policy if exists "Students can view own mastery" on student_mastery;

-- Read-own only for authenticated users.
-- Cast both sides to text: the deployed student_id column may be text (schema.sql)
-- or uuid (mastery.sql); ::text makes the comparison work either way and avoids
-- "operator does not exist: uuid = text".
create policy "mastery_select_own"
  on student_mastery for select
  to authenticated
  using ( auth.uid()::text = student_id::text );

-- No insert/update/delete policies for authenticated users => denied by default.
-- service_role bypasses RLS, so the FastAPI backend can still write mastery.

-- -----------------------------------------------------------------------------
-- 2. Legacy duplicate / unprotected tables.
--    schema.sql defines a second `student_mastery` (text student_id, no RLS)
--    via IF NOT EXISTS, making the deployed shape ambiguous. We cannot DROP it
--    blindly (data loss risk), so we at minimum force RLS on whatever exists.
--    The mastery.sql (uuid + RLS) definition is the canonical one.
-- -----------------------------------------------------------------------------
-- (No structural change here — step 1 already enabled RLS + locked policies on
--  the live table. If a stray text-typed copy exists under another name, secure
--  it manually after confirming which physical table holds production data.)

-- -----------------------------------------------------------------------------
-- 3. resonance_documents (legacy): enable RLS and deny all authenticated access.
--    Only the service_role backend should touch it. If the table is truly dead,
--    prefer dropping it after a backup.
-- -----------------------------------------------------------------------------
do $$
begin
  if exists (
    select 1 from information_schema.tables
    where table_schema = 'public' and table_name = 'resonance_documents'
  ) then
    execute 'alter table resonance_documents enable row level security';
    -- Remove any permissive policies, then leave the table with no policies
    -- => authenticated users are denied; service_role still bypasses RLS.
    execute (
      select coalesce(string_agg(format('drop policy if exists %I on resonance_documents;', policyname), ' '), '')
      from pg_policies
      where schemaname = 'public' and tablename = 'resonance_documents'
    );
  end if;
end$$;

-- -----------------------------------------------------------------------------
-- Verification (run manually):
--   select tablename, policyname, cmd, roles
--     from pg_policies
--    where tablename in ('student_mastery','resonance_documents');
--   -- expect: student_mastery -> only mastery_select_own (SELECT, {authenticated})
--   --         resonance_documents -> no rows
-- =============================================================================
