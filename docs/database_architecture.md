# Database Architecture

## 3.X — Polyglot Persistence Architecture

The Resonance Engine employs a **polyglot persistence** strategy, distributing data across specialised database systems. Each system is selected for its optimal fit with a specific data access pattern:

| Database | Role | Data Model | Persistence |
|---|---|---|---|
| **Neo4j AuraDB** | Prerequisite knowledge graph + ANN vector search | Property graph with vector indexes | Cloud-persistent |
| **FAISS (in-memory)** | Local node dedup + resonance scoring in `ResonanceGraph` | Flat inner-product index (`IndexFlatIP`) | In-process (persisted to `.resonance_graph/`) |
| **LanceDB** | Local high-throughput vector search (RAG retrieval) | Columnar (Apache Arrow) with IVF-PQ index | Local disk (versioned) |
| **Supabase (PostgreSQL + pgvector)** | Relational persistence — sessions, mastery, audit trail, node mirror | Relational tables with HNSW vector index | Cloud-persistent |
| **Redis (Upstash)** | LLM result caching, API budget counters, teacher command queue | Key–value / list structures | Volatile (in-memory) |

> **Design rationale.** No single database engine excels at graph traversal, approximate nearest-neighbour (ANN) vector search, relational queries, and low-latency caching simultaneously. The polyglot approach allows each subsystem to operate within its optimal performance envelope while maintaining data consistency through the ingestion pipeline.

> **Two ingestion paths exist.** The synchronous `POST /upload` path (`resoencoder/server/main.py`) routes through `engine.process_educational_content()` → **FAISS graph + LanceDB**. The asynchronous Celery dual-layer pipeline (`resoencoder/tasks/ingest_task.py`) routes to **Neo4j + Supabase**. The unified flow diagram in §3.X.5 is an idealised composite of both.

---

## 3.X.1 — Neo4j: Knowledge Graph and Vector Search

Neo4j serves as the **prerequisite knowledge graph**, storing educational concepts as nodes and their pedagogical relationships as directed, weighted edges.

### Node Schema

Every ingested document section, chunk, or visual element is stored as a `:Concept` node with the following properties:

| Property | Type | Description |
|---|---|---|
| `node_id` | `string` | Deterministic SHA-256 hash. **16 hex chars** on the section/chunk ingest path (`encoder.py:233`); **12 hex chars** on the `encode_documents` path (`encoder.py:910`). |
| `tenant_id` | `string` | Multi-tenant isolation key |
| `text` | `string` | Full text content (breadcrumb-prefixed for sections) |
| `label` | `string` | SetFit taxonomy classification (e.g., `fundamental`, `analytical`) |
| `taxonomy` | `string` | Subject domain identifier |
| `difficulty` | `float` | Computed difficulty score |
| `semantic_vector` | `float[768]` | Original `nomic-embed-text-v1.5` embedding |
| `projected_vector` | `float[256]` | Dimensionality-reduced vector via `ResonanceProjectorV3` |
| `source_type` | `string` | `text` or `visual` |
| `node_type` | `string` | `section`, `chunk`, or `visual` |

Nodes carry additional labels (`:Section`, `:Chunk`, `:Chapter`) applied via `SET n:Section` during upsert, enabling label-filtered queries.

### Vector Indexes

Two native Neo4j vector indexes (requiring Neo4j 5.11+) are created idempotently at startup:

```cypher
CREATE VECTOR INDEX semantic_vector_idx IF NOT EXISTS
  FOR (n:Concept) ON n.semantic_vector
  OPTIONS {indexConfig: {
    `vector.dimensions`: 768,
    `vector.similarity_function`: 'cosine'
  }}

CREATE VECTOR INDEX projected_vector_idx IF NOT EXISTS
  FOR (n:Concept) ON n.projected_vector
  OPTIONS {indexConfig: {
    `vector.dimensions`: 256,
    `vector.similarity_function`: 'cosine'
  }}
```

**Usage distinction:** The `semantic_vector_idx` (768d) is actively used for ANN candidate retrieval during graph stitching, invoked via `db.index.vector.queryNodes('semantic_vector_idx', ...)`. The `projected_vector_idx` (256d) is indexed for future use but is **not currently queried** — the 256d projected vectors are instead retrieved as node properties and compared in-memory during the ω weight calculation. (Verified: no `queryNodes` call references `projected_vector_idx`.)

### Edge Types

| Edge | Direction | Weight | Semantics |
|---|---|---|---|
| `REQUIRES` | `(A)-[:REQUIRES]->(B)` | `ω ∈ [0.55, 1.0]` | A requires B as a prerequisite |
| `ILLUSTRATES` | `(Visual)-[:ILLUSTRATES]->(Concept)` | Cosine similarity | Visual explains a concept |
| `PART_OF` | `(Chunk)-[:PART_OF]->(Section)` | — | Containment hierarchy |
| `NEXT` | `(Chunk_n)-[:NEXT]->(Chunk_{n+1})` | — | Sequential reading order |

### Graph Stitching Algorithm

Prerequisite edges are generated automatically during document ingestion using ANN-based graph stitching:

1. For each newly ingested **section** node, retrieve the top-50 ANN candidates using `semantic_vector_idx` (768d cosine similarity).
2. Filter candidates to section-type nodes only.
3. For each candidate, compute the **prerequisite weight ω**:

$$\omega = 0.45 \cdot \cos_{sem}(A, B) + 0.45 \cdot \cos_{proj}(A, B) + 0.10 \cdot \text{band\_proximity}(A, B)$$

Where:
- $\cos_{sem}$ = cosine similarity of the 768d semantic vectors
- $\cos_{proj}$ = cosine similarity of the 256d projected vectors (fallback to $\cos_{sem}$ if unavailable)
- $\text{band\_proximity}$ = $1 - \frac{|b_A - b_B|}{5}$, where $b_A, b_B$ are the ordinal positions of the SetFit taxonomy bands `[fundamental, procedural, analytical, applicative, creative]`

4. If $\omega \geq 0.55$, a `REQUIRES` edge is created.

Edges are committed in a single batched transaction using `UNWIND` for efficiency.

### Graph Traversal

Prerequisite chains are resolved via variable-length path queries up to a configurable depth (default 3 hops). Learning paths between two concepts are computed using Dijkstra's algorithm (via `apoc.algo.dijkstra`) weighted by inverse resonance weight.

---

## 3.X.2 — FAISS + LanceDB: Local Vector Stores

### FAISS (in-memory graph index)

`ResonanceGraph` (`resoencoder/core/graph.py`) maintains an in-process **FAISS** index for node deduplication and resonance scoring over the original 768-d vectors:

- Default index: `faiss.IndexFlatIP(768)` (inner product over L2-normalised vectors = cosine).
- Alternative index types: `IndexHNSWFlat` and `IndexIVFFlat` (config-selectable).
- The index is **always built on the original 768-d float vectors** — TurboQuant compression is for storage only and never enters this index.
- Persisted to `.resonance_graph/` via `faiss.write_index`.

### LanceDB (RAG retrieval)

LanceDB provides the **local, high-throughput vector search** backend, primarily used for RAG (Retrieval-Augmented Generation) retrieval pipelines.

- **Storage format:** Apache Arrow columnar format with native LanceDB versioning (atomic snapshots).
- **Schema:** Each record is validated via the `VectorRecord` Pydantic model before insertion:

| Field | Type | Description |
|---|---|---|
| `id` | `string` | Record identifier (regex-validated: `^[A-Za-z0-9_-]+$`) |
| `vector` | `float32[768]` | Embedding vector (dimension validated dynamically) |
| `text` | `string` | Source text (max 500,000 chars) |
| `created_at` | `string` (ISO 8601) | Timestamp |
| `meta_subject` | `string` | Subject metadata |
| `meta_title` | `string` | Title metadata |
| `meta_type` | `string` | Content type |
| `meta_difficulty` | `float32` | Difficulty score [0.0, 10.0] |
| `resonance_signature` | `string` (JSON) | Serialised resonance band scores |
| `embedding_model_version` | `string` | Model version tag |

### LanceDB Index Configuration

LanceDB uses an **IVF-PQ (Inverted File with Product Quantisation)** index for ANN search:

```python
table.create_index(
    metric="cosine",
    config=IvfPq(num_partitions=256, num_sub_vectors=96)
)
```

| Parameter | Value | Rationale |
|---|---|---|
| `metric` | `cosine` | Consistent with semantic similarity across all subsystems |
| `num_partitions` | 256 | Balances recall vs. search speed for corpora up to ~1M vectors |
| `num_sub_vectors` | 96 | 768d ÷ 96 = 8 dimensions per sub-vector; standard PQ granularity |

### Backend Abstraction

The `VectorDBManager` implements a `VectorBackend` Protocol pattern, supporting swappable backends (LanceDB, FAISS+Parquet, pgvector). This enables deployment-specific backend selection without modifying application logic.

---

## 3.X.3 — Supabase (PostgreSQL + pgvector): Relational Persistence

Supabase provides **cloud-persistent relational storage** for structured data and pgvector indexes for similarity search.

### Table Schema

The Supabase schema is defined across several SQL migration files:

**`schema.sql` — legacy core tables:**

| Table | Primary Key | Key Columns | Purpose |
|---|---|---|---|
| `resonance_documents` | `id` (UUID) | `node_id` (TEXT, UNIQUE), `content`, `embedding` vector(768), `metadata` (JSONB), `source_type`, `local_path` | Legacy document mirror with HNSW. **Not written to by the current ingest pipeline.** |
| `student_mastery` | `id` (UUID) | `student_id` (TEXT), `node_id` (TEXT), `mastery_score`, `interaction_count`, `last_resonance` | Per-student mastery tracking |

**`resonance_nodes.sql` — live ingest mirror (the table the pipeline writes to):**

| Table | Primary Key | Key Columns | Purpose |
|---|---|---|---|
| `resonance_nodes` | `id` (UUID) | `node_id` (TEXT), `tenant_id`, `text`, `label`, `taxonomy`, `difficulty`, `semantic_vector` vector(768), `projected_vector` vector(256), `semantic_vector_compressed` (TEXT hex), `source_type`, `metadata` (JSONB) | **Live ingest mirror.** Written by `ingest_task.py`; HNSW index on `semantic_vector`. |

**`20260602_agent_tables.sql` — agent and session tables:**

| Table | Primary Key | Key Columns | Purpose |
|---|---|---|---|
| `teacher_commands` | `id` (UUID) | `teacher_id`, `cohort_id`, `command_type`, `payload` (JSONB) | Persistent audit log of teacher commands |
| `student_sessions` | `id` (UUID) | `student_id` (TEXT), `cohort_id`, `active_node_id`, `path` (TEXT[]), `priority_concepts` (JSONB) | Active student state and navigation history |
| `graph_snapshots` | `id` (UUID) | `tenant_id`, `course_id`, `version` (INT), `snapshot` (JSONB) | Versioned knowledge graph snapshots |

> **Important — the live mirror is `resonance_nodes`, not `resonance_documents`.** The ingestion pipeline (`ingest_task.py:380`) upserts into `resonance_nodes`. The `resonance_nodes.sql` migration creates this table with an HNSW index on `semantic_vector`, so the mirrored 768-d vectors are searchable. The legacy `resonance_documents` table (also HNSW-indexed) exists from an earlier design but is **not** part of the current ingest path.

### Vector Index

Both `resonance_nodes` and the legacy `resonance_documents` include an **HNSW (Hierarchical Navigable Small World)** index on their 768-d embedding column:

```sql
-- resonance_nodes (live)
CREATE INDEX resonance_nodes_semantic_hnsw
  ON resonance_nodes USING hnsw (semantic_vector vector_cosine_ops);

-- resonance_documents (legacy)
CREATE INDEX ON resonance_documents
  USING hnsw (embedding vector_cosine_ops);
```

### Archival Compression

During ingestion, the 768-dimensional float32 embedding is additionally compressed using `TurboQuantizer` (4-bit product quantisation with 16 groups) for archival storage:

- **Input:** 768 × float32 = 3,072 bytes per vector
- **Output:** 16 group indices × 4 bits = 8 bytes per vector (384× compression)
- **Storage:** Stored as `semantic_vector_compressed` (hex string) in the `resonance_nodes` table
- **Usage:** Archival/snapshot cost reduction only. **Never** used for similarity search; the original `semantic_vector` vector(768) column with its HNSW index is always used for queries.

### Row-Level Security (RLS)

Agent tables and `resonance_nodes` enforce RLS via `auth.uid()`:
- **Teachers** can read/insert only their own commands.
- **Students** can read/update only their own sessions.
- **Tenants** can read only their own `resonance_nodes`.
- **Service role** (backend / Celery ingest worker) bypasses RLS for cross-user operations (e.g., StudentAgent writing on behalf of the system, ingest writing tenant nodes).

---

## 3.X.4 — Redis (Upstash): Volatile Caching and Command Queue

Redis provides **low-latency volatile storage** for three distinct use cases.

### 1. LLM Result Caching

Embedding and taxonomy classification results are cached using SHA-256 content hashes as keys:

| Parameter | Value |
|---|---|
| Cache key | `llm_cache:{SHA256(text)}` |
| TTL | 30 days (2,592,000 seconds) |
| Purpose | Avoid redundant API calls for identical text inputs |

### 2. Per-Tenant API Budget Counters

Daily API call budgets per tenant are enforced using Redis `INCR` with TTL-based automatic reset:

| Parameter | Value |
|---|---|
| Key pattern | `llm_budget:{tenant_id}` (no date in key) |
| Default daily limit | 100 calls per tenant |
| Reset mechanism | 24-hour TTL applied on first `INCR` of the day — the key auto-expires, resetting the counter |

> The counter resets purely via the 24-hour TTL on the key; there is **no date component in the key itself**.

### 3. Teacher Command Queue

The `StudentAgent` consumes real-time teacher commands from a Redis list:

```python
# Producer (Teacher API)
await redis_client.lpush("teacher:commands", json.dumps(command))

# Consumer (StudentAgent.run_loop)
raw_cmd = await redis_client.rpop("teacher:commands")
```

| Property | Detail |
|---|---|
| Queue key | `teacher:commands` |
| Semantics | FIFO via `LPUSH` / `RPOP` |
| Durability | **Volatile** — commands are lost on Redis restart |
| Persistence backup | Commands are additionally logged to the `teacher_commands` Supabase table for audit |
| Poll interval | 1 second (`asyncio.sleep(1.0)`) |
| Error recovery | 5-second backoff on exceptions |

> **Note on durability:** The Redis command queue is intentionally volatile. Real-time responsiveness is prioritised over guaranteed delivery. The Supabase `teacher_commands` table serves as the persistent audit trail, ensuring no command is permanently lost even if the Redis instance restarts.

---

## 3.X.5 — Data Flow Summary

> Idealised composite of both ingest paths (see note in §3.X). The synchronous
> `/upload` path writes to FAISS + LanceDB; the Celery `ingest_task.py` path
> writes to Neo4j + Supabase `resonance_nodes`.

### Document Ingestion Flow

```
PDF/Document
    │
    ▼
[Document Parser] ──► Text sections + Visual blocks
    │
    ▼
[ResonanceEncoder] ──► 768d semantic embeddings (nomic-embed-text-v1.5)
    │                   + SetFit taxonomy labels
    ▼
[ResonanceProjectorV3] ──► 256d projected embeddings
    │
    ├──► Neo4j: Upsert :Concept nodes (768d + 256d vectors)
    │         ├── PART_OF edges (chunk → section)
    │         ├── NEXT edges (sequential chunks)
    │         ├── REQUIRES edges (ANN stitching, ω ≥ 0.55)
    │         └── ILLUSTRATES edges (visual → concept, top-5)
    │
    ├──► FAISS / LanceDB: in-memory graph index + RAG vector records (768d)
    │
    ├──► Supabase resonance_nodes: 768d semantic_vector (HNSW indexed)
    │         └── Archive compressed vectors (8 bytes via TurboQuantizer)
    │
    └──► Supabase graph_snapshots: versioned JSON summary
```

### Runtime Student Interaction Flow

```
Teacher Dashboard
    │
    ▼
[Redis LPUSH] ──► teacher:commands queue
    │
    ▼
[StudentAgent.run_loop] ──► RPOP (1s polling)
    │
    ├──► Supabase: student_sessions (update active_node_id, path)
    ├──► Supabase: teacher_commands (audit log INSERT)
    └──► Neo4j: get_prerequisites / get_learning_path (Dijkstra)
```

---

## 3.X.6 — Known Schema Discrepancies

The following inconsistencies were identified during architecture validation and are documented for transparency:

| Issue | Detail | Status |
|---|---|---|
| Live mirror vs. legacy table | Ingest writes to `resonance_nodes` (created by `resonance_nodes.sql`, HNSW-indexed). The legacy `resonance_documents` table is no longer part of the ingest path. | **Resolved** — `resonance_nodes.sql` migration added with HNSW + RLS. |
| `node_id` length | 16 hex chars on the section/chunk path (`encoder.py:233`); 12 hex chars on the `encode_documents` path (`encoder.py:910`). | Cosmetic; both are stable SHA-256 prefixes. Unify if cross-path collisions matter. |
| `projected_vector_idx` usage | Index is created but not directly queried via `db.index.vector.queryNodes`. | Storage overhead without current query benefit; reserved for future optimisation. |
| Redis budget key | Counter key is `llm_budget:{tenant_id}` (no date); reset is via 24h TTL. | Working as implemented. |
| Two ingest paths | `/upload` → FAISS + LanceDB; Celery `ingest_task.py` → Neo4j + Supabase. | By design; the §3.X.5 diagram is a composite. |
