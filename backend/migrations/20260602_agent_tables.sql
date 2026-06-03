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
