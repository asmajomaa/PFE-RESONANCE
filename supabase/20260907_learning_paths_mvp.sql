-- ============================================================================
-- 20260907_learning_paths_mvp.sql
-- MVP roadmap tables for the AI-only teaching model (4-week launch scope).
--
-- Deliberately simplified vs. the full plan:
--   - No token ledger / subscriptions tables yet — a single `credits` int on
--     profiles stands in until the real economy ships post-launch.
--   - path_nodes.concept_id is a plain stable TEXT key (e.g. "7eme-math-ch1"),
--     not a foreign key into resonance_nodes — keeps content_factory.py free
--     of FAISS-session coupling while the graph pipeline is still per-run.
-- ============================================================================

-- Roadmap: one row per (level, subject), e.g. ('7eme', 'math')
CREATE TABLE IF NOT EXISTS learning_paths (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    level TEXT NOT NULL,               -- '7eme' | '8eme' | '9eme'
    subject TEXT NOT NULL,             -- 'math' | 'physics' | 'svt'
    trimester INT NOT NULL DEFAULT 1,
    created_at TIMESTAMPTZ DEFAULT now(),
    UNIQUE (level, subject, trimester)
);

-- Fixed, ordered stops on a roadmap. Frozen once the content factory runs.
CREATE TABLE IF NOT EXISTS path_nodes (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    path_id UUID NOT NULL REFERENCES learning_paths(id) ON DELETE CASCADE,
    concept_id TEXT NOT NULL,          -- stable key, e.g. '7eme-math-ch1'
    title TEXT NOT NULL,
    order_index INT NOT NULL,
    created_at TIMESTAMPTZ DEFAULT now(),
    UNIQUE (path_id, concept_id),
    UNIQUE (path_id, order_index)
);

-- Batch-generated content per node: summary, exercises, quiz.
-- Populated once by content_factory.py before launch, served free/instant.
CREATE TABLE IF NOT EXISTS precreated_content (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    concept_id TEXT NOT NULL,
    content_type TEXT NOT NULL CHECK (content_type IN ('summary', 'exercise', 'quiz')),
    payload JSONB NOT NULL,
    generated_by TEXT DEFAULT 'content_factory',
    created_at TIMESTAMPTZ DEFAULT now(),
    UNIQUE (concept_id, content_type)
);

CREATE INDEX IF NOT EXISTS idx_path_nodes_path ON path_nodes(path_id);
CREATE INDEX IF NOT EXISTS idx_precreated_concept ON precreated_content(concept_id);

-- Student mastery per roadmap stop (separate from the existing student_mastery
-- table, which is keyed to resonance_nodes — this one is keyed to concept_id
-- so it works without a live graph session).
CREATE TABLE IF NOT EXISTS path_progress (
    student_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    concept_id TEXT NOT NULL,
    mastery_score REAL NOT NULL DEFAULT 0,
    attempts INT NOT NULL DEFAULT 0,
    updated_at TIMESTAMPTZ DEFAULT now(),
    PRIMARY KEY (student_id, concept_id)
);

-- Soft-launch credit balance (stand-in for the full token ledger).
ALTER TABLE profiles ADD COLUMN IF NOT EXISTS credits INT NOT NULL DEFAULT 20;
ALTER TABLE profiles ADD COLUMN IF NOT EXISTS level TEXT;          -- '7eme' | '8eme' | '9eme'
ALTER TABLE profiles ADD COLUMN IF NOT EXISTS locale TEXT DEFAULT 'fr';

-- RLS: path/content tables are public-read (no per-student secrecy needed),
-- progress is self-only, matching the existing student_mastery pattern.
ALTER TABLE learning_paths ENABLE ROW LEVEL SECURITY;
ALTER TABLE path_nodes ENABLE ROW LEVEL SECURITY;
ALTER TABLE precreated_content ENABLE ROW LEVEL SECURITY;
ALTER TABLE path_progress ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "paths_read_all" ON learning_paths;
CREATE POLICY "paths_read_all" ON learning_paths FOR SELECT USING (true);

DROP POLICY IF EXISTS "nodes_read_all" ON path_nodes;
CREATE POLICY "nodes_read_all" ON path_nodes FOR SELECT USING (true);

DROP POLICY IF EXISTS "content_read_all" ON precreated_content;
CREATE POLICY "content_read_all" ON precreated_content FOR SELECT USING (true);

DROP POLICY IF EXISTS "progress_select_own" ON path_progress;
CREATE POLICY "progress_select_own" ON path_progress
    FOR SELECT USING (auth.uid() = student_id);

DROP POLICY IF EXISTS "progress_upsert_own" ON path_progress;
CREATE POLICY "progress_upsert_own" ON path_progress
    FOR ALL USING (auth.uid() = student_id) WITH CHECK (auth.uid() = student_id);
