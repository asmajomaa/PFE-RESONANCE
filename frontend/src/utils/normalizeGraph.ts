export interface GraphNode {
  id: string;
  label?: string;
  title?: string;
  group?: string;
  [key: string]: any;
}

export interface GraphLink {
  source: string;
  target: string;
  value?: number;
  [key: string]: any;
}

export interface GraphData {
  nodes: GraphNode[];
  links: GraphLink[];
}

/**
 * Normalizes, deep-clones, and sanitizes graph data.
 * Crucial for react-force-graph-3d / D3 force simulation to prevent:
 * 1. Rendering crashes caused by orphan links (links referencing missing nodes).
 * 2. Mutations to React state directly during D3 tick cycles.
 * 3. Type mismatches or invalid IDs.
 */
export function normalizeGraphData(data: any): GraphData {
  if (!data || !Array.isArray(data.nodes)) {
    return { nodes: [], links: [] };
  }

  // Clone nodes and ensure standard string IDs
  const nodes: GraphNode[] = data.nodes
    .map((node: any) => {
      const id = node.id !== undefined && node.id !== null ? String(node.id) : "";
      return {
        ...node,
        id,
        label: node.label || node.title || `Node ${id}`,
      };
    })
    .filter((node: GraphNode) => node.id !== "");

  const nodeIds = new Set(nodes.map((n) => n.id));

  // Clone links and filter out any orphan connections to prevent D3 layout errors
  const links: GraphLink[] = Array.isArray(data.links)
    ? data.links
        .map((link: any) => {
          const source =
            link.source && typeof link.source === "object" && link.source.id !== undefined
              ? String(link.source.id)
              : link.source !== undefined && link.source !== null
              ? String(link.source)
              : "";
          
          const target =
            link.target && typeof link.target === "object" && link.target.id !== undefined
              ? String(link.target.id)
              : link.target !== undefined && link.target !== null
              ? String(link.target)
              : "";

          return {
            ...link,
            source,
            target,
          };
        })
        .filter(
          (link: GraphLink) =>
            link.source &&
            link.target &&
            nodeIds.has(link.source) &&
            nodeIds.has(link.target)
        )
    : [];

  return { nodes, links };
}
