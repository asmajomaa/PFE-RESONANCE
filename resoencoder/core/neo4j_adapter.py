"""
resoencoder/core/neo4j_adapter.py
===================================
Stateless async adapter for the Neo4j prerequisite knowledge graph.

Responsibilities:
  - Create and retrieve concept nodes with metadata
  - Write REQUIRES (prerequisite) and ILLUSTRATES (visual) edges
  - Query prerequisite chains for learning-path routing
  - Return ANN candidate nodes for graph stitching

Environment variables required:
  NEO4J_URI           — e.g. neo4j+s://xxxx.databases.neo4j.io (AuraDB) or bolt://localhost:7687
  NEO4J_USERNAME      — typically "neo4j"
  NEO4J_PASSWORD      — your AuraDB or local password
"""

import logging
import os
from contextlib import asynccontextmanager
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger("neo4j_adapter")

try:
    from neo4j import AsyncGraphDatabase, AsyncDriver
    NEO4J_AVAILABLE = True
except ImportError:
    NEO4J_AVAILABLE = False
    logger.warning(
        "neo4j driver not installed. Run: pip install neo4j\n"
        "Neo4jAdapter will be unavailable until then."
    )


class Neo4jAdapter:
    """
    Async-first adapter wrapping the official neo4j Python driver.

    All methods are safe to call concurrently — the driver manages its
    own connection pool internally.
    """

    def __init__(
        self,
        uri: Optional[str] = None,
        username: Optional[str] = None,
        password: Optional[str] = None,
    ):
        self._uri      = uri      or os.getenv("NEO4J_URI",      "bolt://localhost:7687")
        self._username = username or os.getenv("NEO4J_USERNAME",  "neo4j")
        self._password = password or os.getenv("NEO4J_PASSWORD",  "")
        self._driver: Optional["AsyncDriver"] = None

    # ─────────────────────────────────────────────────────────────────────────
    # Connection lifecycle
    # ─────────────────────────────────────────────────────────────────────────

    async def connect(self) -> None:
        """Open the driver connection pool. Call once at startup."""
        if not NEO4J_AVAILABLE:
            raise RuntimeError("neo4j package not installed. Run: pip install neo4j")
        self._driver = AsyncGraphDatabase.driver(
            self._uri,
            auth=(self._username, self._password),
            max_connection_lifetime=3600,
            connection_acquisition_timeout=30,
        )
        await self._driver.verify_connectivity()
        logger.info(f"Neo4jAdapter connected to: {self._uri}")

    async def close(self) -> None:
        """Close the driver and all pooled connections."""
        if self._driver:
            await self._driver.close()
            self._driver = None
            logger.info("Neo4jAdapter: connection closed.")

    @asynccontextmanager
    async def _session(self):
        """Yield an async Neo4j session, automatically closed on exit."""
        if self._driver is None:
            raise RuntimeError("Call await adapter.connect() before using the adapter.")
        async with self._driver.session() as session:
            yield session

    # ─────────────────────────────────────────────────────────────────────────
    # Schema bootstrap
    # ─────────────────────────────────────────────────────────────────────────

    async def create_indexes(self) -> None:
        """
        Idempotently create Neo4j indexes and vector search indexes.
        Run once during deployment / first startup.
        """
        async with self._session() as session:
            # Unique constraint on node_id per tenant
            await session.run(
                "CREATE CONSTRAINT concept_id IF NOT EXISTS "
                "FOR (n:Concept) REQUIRE (n.node_id, n.tenant_id) IS UNIQUE"
            )
            # Node lookup indexes
            await session.run(
                "CREATE INDEX concept_tenant IF NOT EXISTS "
                "FOR (n:Concept) ON (n.tenant_id)"
            )
            await session.run(
                "CREATE INDEX concept_taxonomy IF NOT EXISTS "
                "FOR (n:Concept) ON (n.taxonomy)"
            )
            # Vector search index on the 768d semantic vector (Neo4j 5.11+)
            try:
                await session.run(
                    "CREATE VECTOR INDEX semantic_vector_idx IF NOT EXISTS "
                    "FOR (n:Concept) ON n.semantic_vector "
                    "OPTIONS {indexConfig: {`vector.dimensions`: 768, `vector.similarity_function`: 'cosine'}}"
                )
                await session.run(
                    "CREATE VECTOR INDEX projected_vector_idx IF NOT EXISTS "
                    "FOR (n:Concept) ON n.projected_vector "
                    "OPTIONS {indexConfig: {`vector.dimensions`: 256, `vector.similarity_function`: 'cosine'}}"
                )
                logger.info("Neo4j vector indexes created (or already exist).")
            except Exception as e:
                logger.warning(f"Vector index creation failed (may need Neo4j 5.11+): {e}")
        logger.info("Neo4j schema indexes created.")

    # ─────────────────────────────────────────────────────────────────────────
    async def course_has_visuals(self, tenant_id: str, course_id: str) -> bool:
        """Check if any Concept nodes in a course are marked as visual."""
        if not NEO4J_AVAILABLE or self._driver is None:
            return False
        try:
            async with self._session() as session:
                result = await session.run(
                    "MATCH (n:Concept {tenant_id: $tid, course_id: $cid, source_type: 'visual'}) "
                    "RETURN count(n) AS cnt",
                    tid=tenant_id, cid=course_id
                )
                record = await result.single()
                if record:
                    return record["cnt"] > 0
                return False
        except Exception as e:
            logger.warning(f"Error checking course_has_visuals: {e}")
            return False

    async def upsert_concept_node(
        self,
        node_id: str,
        tenant_id: str,
        text: str,
        label: str,
        taxonomy: str,
        difficulty: float,
        semantic_vector: List[float],
        projected_vector: List[float],
        source_type: str = "text",
        node_type: str = "chunk",
        extra_metadata: Optional[Dict[str, Any]] = None,
    ) -> str:
        """
        MERGE a Concept node into Neo4j. If it already exists (same node_id +
        tenant_id), all properties are updated. Returns the node_id.

        Parameters
        ----------
        node_id          : Stable UUID for this concept chunk.
        tenant_id        : Teacher/organisation UUID for multi-tenant isolation.
        text             : Raw text content of the chunk.
        label            : Resonance band (fundamental / procedural / ...).
        taxonomy         : Subject taxonomy tag (e.g. "database_systems").
        difficulty       : Float in [1, 10].
        semantic_vector  : 768-dim Nomic embedding.
        projected_vector : 256-dim ResonanceProjectorV3 output.
        source_type      : "text" | "visual".
        node_type        : "chapter" | "section" | "chunk" | "visual".
        extra_metadata   : Any extra key-value pairs to store on the node.
        """
        props = {
            "node_id":          node_id,
            "tenant_id":        tenant_id,
            "text":             text[:4000],   # truncate to stay within Neo4j property limits
            "label":            label,
            "taxonomy":         taxonomy,
            "difficulty":       difficulty,
            "semantic_vector":  semantic_vector,
            "projected_vector": projected_vector,
            "source_type":      source_type,
            "node_type":        node_type,
        }
        if extra_metadata:
            props.update(extra_metadata)

        async with self._session() as session:
            if node_type == "section":
                await session.run(
                    """
                    MERGE (n:Concept {node_id: $node_id, tenant_id: $tenant_id})
                    SET n:Section
                    SET n += $props
                    """,
                    node_id=node_id,
                    tenant_id=tenant_id,
                    props=props,
                )
            elif node_type == "chapter":
                await session.run(
                    """
                    MERGE (n:Concept {node_id: $node_id, tenant_id: $tenant_id})
                    SET n:Chapter
                    SET n += $props
                    """,
                    node_id=node_id,
                    tenant_id=tenant_id,
                    props=props,
                )
            else:
                await session.run(
                    """
                    MERGE (n:Concept {node_id: $node_id, tenant_id: $tenant_id})
                    SET n:Chunk
                    SET n += $props
                    """,
                    node_id=node_id,
                    tenant_id=tenant_id,
                    props=props,
                )
        logger.debug(f"Upserted Concept node ({node_type}): {node_id}")
        return node_id

    async def get_concept_node(
        self, node_id: str, tenant_id: str
    ) -> Optional[Dict[str, Any]]:
        """Fetch a single concept node by ID. Returns None if not found."""
        async with self._session() as session:
            result = await session.run(
                "MATCH (n:Concept {node_id: $node_id, tenant_id: $tenant_id}) RETURN n",
                node_id=node_id,
                tenant_id=tenant_id,
            )
            record = await result.single()
            return dict(record["n"]) if record else None

    # ─────────────────────────────────────────────────────────────────────────
    # Edge operations
    # ─────────────────────────────────────────────────────────────────────────

    async def create_prerequisite_edge(
        self,
        source_node_id: str,
        target_node_id: str,
        tenant_id: str,
        resonance_weight: float,
        relation_type: str = "REQUIRES",
    ) -> None:
        """
        Create a directed prerequisite edge:
            (source)-[:REQUIRES {weight}]->(target)

        Semantics: source REQUIRES target as a prerequisite.
        Idempotent — safe to call multiple times.
        """
        async with self._session() as session:
            await session.run(
                """
                MATCH (a:Concept {node_id: $src, tenant_id: $tid})
                MATCH (b:Concept {node_id: $tgt, tenant_id: $tid})
                MERGE (a)-[r:REQUIRES]->(b)
                SET r.weight = $weight, r.relation_type = $rel_type
                """,
                src=source_node_id,
                tgt=target_node_id,
                tid=tenant_id,
                weight=resonance_weight,
                rel_type=relation_type,
            )
        logger.debug(f"Edge: {source_node_id} -[{relation_type}]-> {target_node_id} (w={resonance_weight:.3f})")

    async def create_illustrates_edge(
        self,
        visual_node_id: str,
        concept_node_id: str,
        tenant_id: str,
        similarity: float,
    ) -> None:
        """
        Create a visual → concept link:
            (visual_node)-[:ILLUSTRATES {similarity}]->(concept_node)
        """
        async with self._session() as session:
            await session.run(
                """
                MATCH (v:Concept {node_id: $vid, tenant_id: $tid})
                MATCH (c:Concept {node_id: $cid, tenant_id: $tid})
                MERGE (v)-[r:ILLUSTRATES]->(c)
                SET r.similarity = $sim
                """,
                vid=visual_node_id,
                cid=concept_node_id,
                tid=tenant_id,
                sim=similarity,
            )

    async def create_part_of_edge(
        self,
        child_id: str,
        parent_id: str,
        tenant_id: str,
    ) -> None:
        """
        Create a directed containment link:
            (child)-[:PART_OF]->(parent)
        """
        async with self._session() as session:
            await session.run(
                """
                MATCH (child:Concept {node_id: $child_id, tenant_id: $tid})
                MATCH (parent:Concept {node_id: $parent_id, tenant_id: $tid})
                MERGE (child)-[:PART_OF]->(parent)
                """,
                child_id=child_id,
                parent_id=parent_id,
                tid=tenant_id,
            )
        logger.debug(f"Edge (PART_OF): {child_id} -> {parent_id}")

    async def create_next_edge(
        self,
        from_id: str,
        to_id: str,
        tenant_id: str,
    ) -> None:
        """
        Create a directed sequence link:
            (a)-[:NEXT]->(b)
        """
        async with self._session() as session:
            await session.run(
                """
                MATCH (a:Concept {node_id: $from_id, tenant_id: $tid})
                MATCH (b:Concept {node_id: $to_id, tenant_id: $tid})
                MERGE (a)-[:NEXT]->(b)
                """,
                from_id=from_id,
                to_id=to_id,
                tid=tenant_id,
            )
        logger.debug(f"Edge (NEXT): {from_id} -> {to_id}")

    async def batch_create_edges(
        self,
        edges: List[Tuple[str, str, float]],
        tenant_id: str,
        relation_type: str = "REQUIRES",
    ) -> int:
        """
        Efficiently create multiple edges in a single transaction.
        edges: list of (source_node_id, target_node_id, resonance_weight)
        Returns the number of edges created/merged.
        """
        if not edges:
            return 0
        edge_params = [
            {"src": s, "tgt": t, "weight": w} for s, t, w in edges
        ]
        async with self._session() as session:
            await session.run(
                """
                UNWIND $edges AS e
                MATCH (a:Concept {node_id: e.src, tenant_id: $tid})
                MATCH (b:Concept {node_id: e.tgt, tenant_id: $tid})
                MERGE (a)-[r:REQUIRES]->(b)
                SET r.weight = e.weight, r.relation_type = $rel_type
                """,
                edges=edge_params,
                tid=tenant_id,
                rel_type=relation_type,
            )
        logger.info(f"Batch created {len(edges)} {relation_type} edges for tenant {tenant_id}")
        return len(edges)

    # ─────────────────────────────────────────────────────────────────────────
    # Graph traversal queries
    # ─────────────────────────────────────────────────────────────────────────

    async def get_prerequisites(
        self, node_id: str, tenant_id: str, depth: int = 3
    ) -> List[Dict[str, Any]]:
        """
        Fetch all prerequisite ancestors up to `depth` hops.
        Returns list of {node_id, label, taxonomy, difficulty, distance}.
        """
        async with self._session() as session:
            result = await session.run(
                """
                MATCH (start:Concept {node_id: $node_id, tenant_id: $tid})
                MATCH path = (start)-[:REQUIRES*1..$depth]->(prereq:Concept)
                WHERE prereq.tenant_id = $tid
                RETURN DISTINCT
                    prereq.node_id    AS node_id,
                    prereq.label      AS label,
                    prereq.taxonomy   AS taxonomy,
                    prereq.difficulty AS difficulty,
                    length(path)      AS distance
                ORDER BY distance ASC
                """,
                node_id=node_id,
                tid=tenant_id,
                depth=depth,
            )
            return [dict(record) async for record in result]

    async def get_learning_path(
        self, start_node_id: str, target_node_id: str, tenant_id: str
    ) -> List[Dict[str, Any]]:
        """
        Find the shortest prerequisite path from start → target using Dijkstra
        weighted by the inverse of resonance_weight (lower weight = shorter path).
        Returns ordered list of concept nodes.
        """
        async with self._session() as session:
            result = await session.run(
                """
                MATCH (start:Concept {node_id: $start, tenant_id: $tid})
                MATCH (target:Concept {node_id: $target, tenant_id: $tid})
                CALL apoc.algo.dijkstra(start, target, 'REQUIRES>', 'weight')
                YIELD path, weight
                UNWIND nodes(path) AS n
                RETURN
                    n.node_id    AS node_id,
                    n.label      AS label,
                    n.taxonomy   AS taxonomy,
                    n.difficulty AS difficulty
                """,
                start=start_node_id,
                target=target_node_id,
                tid=tenant_id,
            )
            return [dict(record) async for record in result]

    async def get_tenant_graph_summary(
        self, tenant_id: str
    ) -> Dict[str, Any]:
        """
        Return lightweight summary stats for a tenant's knowledge graph.
        Used for the graph_snapshots JSON payload.
        """
        async with self._session() as session:
            result = await session.run(
                """
                MATCH (n:Concept {tenant_id: $tid})
                OPTIONAL MATCH (n)-[r:REQUIRES]->(:Concept {tenant_id: $tid})
                RETURN
                    count(DISTINCT n) AS node_count,
                    count(r)          AS edge_count,
                    collect(DISTINCT n.taxonomy) AS taxonomies
                """,
                tid=tenant_id,
            )
            record = await result.single()
            return dict(record) if record else {"node_count": 0, "edge_count": 0}

    async def semantic_search(
        self,
        query_vector: List[float],
        tenant_id: str,
        top_k: int = 10,
        vector_index: str = "semantic_vector_idx",
    ) -> List[Dict[str, Any]]:
        """
        ANN similarity search using Neo4j's native vector index.
        Returns top_k concept nodes sorted by cosine similarity.
        """
        async with self._session() as session:
            result = await session.run(
                """
                CALL db.index.vector.queryNodes($index, $top_k, $query_vector)
                YIELD node, score
                WHERE node.tenant_id = $tid
                RETURN
                    node.node_id          AS node_id,
                    node.text             AS text,
                    node.label            AS label,
                    node.taxonomy         AS taxonomy,
                    node.semantic_vector  AS semantic_vector,
                    node.projected_vector AS projected_vector,
                    score
                ORDER BY score DESC
                """,
                index=vector_index,
                top_k=top_k,
                query_vector=query_vector,
                tid=tenant_id,
            )
            return [dict(record) async for record in result]
