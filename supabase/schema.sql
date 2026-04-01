-- Enable the pgvector extension to work with embeddings
create extension if not exists vector;

-- Create the multimodal documents table
create table if not exists resonance_documents (
  id uuid primary key default gen_random_uuid(),
  node_id text unique not null, -- Links to local graph node_id
  content text,
  embedding vector(384), -- Matches sentence-transformers/all-MiniLM-L6-v2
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

create trigger set_updated_at
before update on resonance_documents
for each row
execute function handle_updated_at();

-- Security: Set up RLS (Row Level Security) if needed
-- alter table resonance_documents enable row level security;
