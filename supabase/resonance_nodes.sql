-- =============================================================================
-- resonance_nodes — Supabase mirror of the ingested knowledge graph nodes.
--
-- This is the table the ingestion pipeline (resoencoder/tasks/ingest_task.py)
-- actually writes to. Its schema is richer than the legacy resonance_documents
-- table: it carries multi-tenant isolation, taxonomy, difficulty, the SetFit
-- label, the 256-d projected vector, and the TurboQuant archival compression.
--
-- The HNSW index on semantic_vector makes the mirrored 768-d vectors searchable
-- via pgvector (cosine), matching the similarity function used everywhere else.
-- =============================================================================

create extension if not exists vector;

create table if not exists resonance_nodes (
  id                          uuid primary key default gen_random_uuid(),
  node_id                     text,                              -- SHA-256 hash; links to Neo4j + local graph
  tenant_id                   text not null,                     -- multi-tenant isolation key
  text                        text,                              -- node text content (breadcrumb-prefixed)
  label                       text,                              -- SetFit taxonomy band (fundamental … creative)
  taxonomy                    text,                              -- subject domain identifier
  difficulty                  float default 0.0,                 -- computed difficulty score
  confidence                  float default 0.0,                 -- classification confidence
  semantic_vector             vector(768),                       -- original nomic-embed-text-v1.5 embedding
  projected_vector            vector(256),                       -- ResonanceProjectorV3 output
  semantic_vector_compressed  text,                              -- TurboQuant 8-byte archival (hex). NOT for search.
  source_type                 text,                              -- text | visual
  metadata                    jsonb default '{}'::jsonb,
  created_at                  timestamp with time zone default timezone('utc'::text, now()) not null,
  updated_at                  timestamp with time zone default timezone('utc'::text, now()) not null
);

-- HNSW index for ANN similarity search over the ORIGINAL 768-d vectors (cosine).
-- The compressed column is archival only and is intentionally NOT indexed.
create index if not exists resonance_nodes_semantic_hnsw
  on resonance_nodes using hnsw (semantic_vector vector_cosine_ops);

-- Common lookup indexes
create index if not exists resonance_nodes_tenant_idx on resonance_nodes (tenant_id);
create index if not exists resonance_nodes_node_id_idx on resonance_nodes (node_id);
create index if not exists resonance_nodes_metadata_gin on resonance_nodes using gin (metadata);

-- Keep updated_at fresh (handle_updated_at() is defined in schema.sql / agent_tables.sql)
create or replace function handle_updated_at()
returns trigger as $$
begin
  new.updated_at = now();
  return new;
end;
$$ language plpgsql;

drop trigger if exists set_updated_at_resonance_nodes on resonance_nodes;
create trigger set_updated_at_resonance_nodes
before update on resonance_nodes
for each row
execute function handle_updated_at();

-- Row-Level Security: tenants can read only their own nodes; the service-role
-- key used by the Celery ingest worker bypasses RLS for writes.
alter table resonance_nodes enable row level security;

drop policy if exists "tenants_read_own_nodes" on resonance_nodes;
create policy "tenants_read_own_nodes"
  on resonance_nodes for select
  using (tenant_id = auth.uid()::text);
