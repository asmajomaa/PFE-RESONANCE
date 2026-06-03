-- Create teacher_commands table for auditing history
CREATE TABLE IF NOT EXISTS teacher_commands (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    teacher_id TEXT NOT NULL DEFAULT 'default-teacher',
    cohort_id TEXT NOT NULL,
    command_type TEXT NOT NULL,
    payload JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT timezone('utc'::text, now()) NOT NULL
);

-- Index for quick lookups by cohort or teacher
CREATE INDEX IF NOT EXISTS idx_teacher_commands_cohort ON teacher_commands(cohort_id);
CREATE INDEX IF NOT EXISTS idx_teacher_commands_created ON teacher_commands(created_at DESC);

-- Create student_sessions table mapping active nodes, cohorts, and priorities
CREATE TABLE IF NOT EXISTS student_sessions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    student_id TEXT NOT NULL,
    cohort_id TEXT NOT NULL,
    active_node_id TEXT,
    path TEXT[] DEFAULT '{}'::TEXT[],
    priority_concepts JSONB NOT NULL DEFAULT '[]'::jsonb,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT timezone('utc'::text, now()) NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT timezone('utc'::text, now()) NOT NULL,
    UNIQUE(student_id, cohort_id)
);

-- Index for query optimization
CREATE INDEX IF NOT EXISTS idx_student_sessions_lookup ON student_sessions(student_id, cohort_id);
CREATE INDEX IF NOT EXISTS idx_student_sessions_cohort ON student_sessions(cohort_id);

-- Setup trigger to handle updated_at automatically
CREATE OR REPLACE FUNCTION handle_updated_at()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = now();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS set_updated_at_student_sessions ON student_sessions;
CREATE TRIGGER set_updated_at_student_sessions
BEFORE UPDATE ON student_sessions
FOR EACH ROW
EXECUTE FUNCTION handle_updated_at();

-- ── Row-Level Security ───────────────────────────────────────────────────────
-- Enables per-tenant isolation so students/teachers can only access their own data.

ALTER TABLE teacher_commands ENABLE ROW LEVEL SECURITY;
ALTER TABLE student_sessions  ENABLE ROW LEVEL SECURITY;

-- Teachers can read and insert their own commands only
CREATE POLICY "teachers_own_commands_select"
    ON teacher_commands FOR SELECT
    USING (teacher_id = auth.uid()::text);

CREATE POLICY "teachers_own_commands_insert"
    ON teacher_commands FOR INSERT
    WITH CHECK (teacher_id = auth.uid()::text);

-- Service role (backend) bypasses RLS — needed for StudentAgent writing on behalf of users
-- (Supabase service_role key automatically bypasses RLS)

-- Students can read and update only their own sessions
CREATE POLICY "students_own_session_select"
    ON student_sessions FOR SELECT
    USING (student_id = auth.uid()::text);

CREATE POLICY "students_own_session_insert"
    ON student_sessions FOR INSERT
    WITH CHECK (student_id = auth.uid()::text);

CREATE POLICY "students_own_session_update"
    ON student_sessions FOR UPDATE
    USING (student_id = auth.uid()::text)
    WITH CHECK (student_id = auth.uid()::text);

-- graph_snapshots table (referenced in ingest_task.py — ensure it exists)
CREATE TABLE IF NOT EXISTS graph_snapshots (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id TEXT NOT NULL,
    course_id TEXT NOT NULL,
    version INTEGER NOT NULL DEFAULT 1,
    snapshot JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT timezone('utc'::text, now()) NOT NULL,
    UNIQUE(tenant_id, course_id, version)
);

CREATE INDEX IF NOT EXISTS idx_graph_snapshots_lookup ON graph_snapshots(tenant_id, course_id, version DESC);

ALTER TABLE graph_snapshots ENABLE ROW LEVEL SECURITY;

-- Tenants can read their own snapshots; only service role can write
CREATE POLICY "tenants_own_snapshots_select"
    ON graph_snapshots FOR SELECT
    USING (tenant_id = auth.uid()::text);
