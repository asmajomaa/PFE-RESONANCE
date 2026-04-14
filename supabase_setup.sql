-- RESONANCE ENGINE: Supabase Setup Script
-- Run this in your Supabase SQL Editor (https://supabase.com/dashboard/project/_/sql)

-- 1. Enable Vector Extension
CREATE EXTENSION IF NOT EXISTS vector;

-- 2. Create Profiles Table (for Teacher/Student roles)
CREATE TABLE IF NOT EXISTS public.profiles (
  id UUID REFERENCES auth.users ON DELETE CASCADE PRIMARY KEY,
  username TEXT UNIQUE,
  email TEXT,
  role TEXT DEFAULT 'student' CHECK (role IN ('teacher', 'student', 'admin')),
  created_at TIMESTAMP WITH TIME ZONE DEFAULT timezone('utc'::text, now()) NOT NULL
);

-- Enable RLS for profiles
ALTER TABLE public.profiles ENABLE ROW LEVEL SECURITY;

CREATE POLICY "Public profiles are viewable by everyone" ON public.profiles
  FOR SELECT USING (true);

CREATE POLICY "Users can insert their own profile." ON public.profiles
  FOR INSERT WITH CHECK (auth.uid() = id);

CREATE POLICY "Users can update own profile." ON public.profiles
  FOR UPDATE USING (auth.uid() = id);

-- 3. Create Nodes Table (Knowledge units)
CREATE TABLE IF NOT EXISTS public.nodes (
  id BIGSERIAL PRIMARY KEY,
  title TEXT,
  content TEXT,
  content_type TEXT DEFAULT 'theory',
  metadata JSONB DEFAULT '{}'::jsonb,
  embedding VECTOR(384), -- Match the dimension of your model (all-MiniLM-L6-v2 uses 384)
  created_at TIMESTAMP WITH TIME ZONE DEFAULT timezone('utc'::text, now()) NOT NULL
);

-- 4. Create Edges Table (Pedagogical connections)
CREATE TABLE IF NOT EXISTS public.edges (
  id BIGSERIAL PRIMARY KEY,
  source_id BIGINT REFERENCES public.nodes(id) ON DELETE CASCADE,
  target_id BIGINT REFERENCES public.nodes(id) ON DELETE CASCADE,
  strength FLOAT DEFAULT 0.0,
  resonance_type TEXT DEFAULT 'semantic',
  metadata JSONB DEFAULT '{}'::jsonb,
  created_at TIMESTAMP WITH TIME ZONE DEFAULT timezone('utc'::text, now()) NOT NULL
);

-- 5. Create Match Nodes RPC (Vector Similarity Search)
CREATE OR REPLACE FUNCTION match_nodes (
  query_embedding VECTOR(384),
  match_threshold FLOAT,
  match_count INT
)
RETURNS TABLE (
  id BIGINT,
  title TEXT,
  content TEXT,
  content_type TEXT,
  metadata JSONB,
  similarity FLOAT
)
LANGUAGE plpgsql
AS $$
BEGIN
  RETURN QUERY
  SELECT
    nodes.id,
    nodes.title,
    nodes.content,
    nodes.content_type,
    nodes.metadata,
    1 - (nodes.embedding <=> query_embedding) AS similarity
  FROM nodes
  WHERE 1 - (nodes.embedding <=> query_embedding) > match_threshold
  ORDER BY nodes.embedding <=> query_embedding
  LIMIT match_count;
END;
$$;

-- 6. Trigger for profile creation on signup
CREATE OR REPLACE FUNCTION public.handle_new_user()
RETURNS TRIGGER AS $$
BEGIN
  INSERT INTO public.profiles (id, username, email, role)
  VALUES (new.id, new.raw_user_meta_data->>'username', new.email, COALESCE(new.raw_user_meta_data->>'role', 'student'));
  RETURN NEW;
END;
$$ LANGUAGE plpgsql SECURITY DEFINER;

CREATE OR REPLACE TRIGGER on_auth_user_created
  AFTER INSERT ON auth.users
  FOR EACH ROW EXECUTE PROCEDURE public.handle_new_user();
