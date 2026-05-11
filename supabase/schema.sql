-- Enable the pgvector extension to work with embeddings
create extension if not exists vector;

-- Create the multimodal documents table
create table if not exists resonance_documents (
  id uuid primary key default gen_random_uuid(),
  node_id text unique not null, -- Links to local graph node_id
  content text,
  embedding vector(768), -- Matches nomic-ai/nomic-embed-text-v1.5
  metadata jsonb default '{}'::jsonb,
  source_type text,
  local_path text, -- Path on the laptop for raw asset retrieval
  created_at timestamp with time zone default timezone('utc'::text, now()) not null,
  updated_at timestamp with time zone default timezone('utc'::text, now()) not null
);

-- Index for vector search (HNSW for high-performance approximate nearest neighbor)
create index on resonance_documents 
using hnsw (embedding vector_cosine_ops);

-- Index for common metadata queries
create index on resonance_documents using gin (metadata);
create index on resonance_documents (source_type);

-- Function to handle timestamp updates
create or replace function handle_updated_at()
returns trigger as $$
begin
  new.updated_at = now();
  return new;
end;
$$ language plpgsql;

drop trigger if exists set_updated_at on resonance_documents;
create trigger set_updated_at
before update on resonance_documents
for each row
execute function handle_updated_at();

-- Create the student mastery table
create table if not exists student_mastery (
  id uuid primary key default gen_random_uuid(),
  student_id text not null, 
  node_id text not null, -- Links to resonance_documents.node_id
  mastery_score float default 0.0,
  interaction_count int default 0,
  last_resonance float,
  created_at timestamp with time zone default timezone('utc'::text, now()) not null,
  updated_at timestamp with time zone default timezone('utc'::text, now()) not null,
  unique(student_id, node_id)
);

drop trigger if exists set_updated_at_mastery on student_mastery;
create trigger set_updated_at_mastery
before update on student_mastery
for each row
execute function handle_updated_at();

