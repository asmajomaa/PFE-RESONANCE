import React, { useEffect, useRef, useState } from 'react';
import ForceGraph3D from 'react-force-graph-3d';

interface ResonanceFieldProps {
    data: { nodes: any[], links: any[] };
    onNodeSelect: (id: number) => void;
}

export default function ResonanceField({ data, onNodeSelect }: ResonanceFieldProps) {
    const graphRef = useRef<any>(null);
    const [cullingDistance, setCullingDistance] = useState(200);
    // Nodes are uniform (on-theme green) at rest; hovering reveals the band color.
    const [hoveredNode, setHoveredNode] = useState<any>(null);

    // Uniform resting color — the site's signature green, so the field reads
    // calm/on-theme until you interrogate a node by hovering.
    const REST_COLOR = "#0df259";
    const VISUAL_COLOR = "#e879f9"; // figures / visual nodes (revealed on hover)

    // Keys MUST match the backend cognitive bands (graph.py BAND_ORDER):
    // fundamental -> foundational -> applied -> analytical -> creative.
    const LUMINA_COLORS: Record<string, string> = {
        "fundamental": "#38bdf8",
        "foundational": "#818cf8",
        "applied": "#f59e0b",
        "analytical": "#10b981",
        "creative": "#ef4444"
    };

    // Typed-edge colors (relation from the backend) — always on, to convey structure.
    const RELATION_COLORS: Record<string, string> = {
        "PREREQUISITE": "rgba(245, 158, 11, 0.6)", // amber, directional
        "RELATED": "rgba(56, 189, 248, 0.35)",     // sky, symmetric
        "ILLUSTRATES": "rgba(232, 121, 249, 0.5)", // magenta, figure link
    };

    const isVisual = (node: any) => node?.type === 'visual' || node?.group === 5;
    const nodeBand = (node: any) => (node?.band || node?.primary_concept || '').toLowerCase();

    useEffect(() => {
        if (!graphRef.current || data.links.length === 0) return;
        // Guard: the 'link' force may not be initialised the instant this effect
        // runs; an uncaught throw here would unmount the whole app (blank screen).
        try {
            const linkForce = graphRef.current.d3Force?.('link');
            if (linkForce) {
                linkForce.distance((link: any) => {
                    const baseDist = 150;
                    const strength = link.weight || (link.resonance ? link.resonance / 100 : 0.5);
                    return Math.max(45, baseDist * (1.5 - strength));
                });
                graphRef.current.d3ReheatSimulation?.();
            }
        } catch (e) {
            console.warn('Graph link-force tuning skipped:', e);
        }
    }, [data]);

    return (
        <div className="w-full h-full bg-[#0b0f1a] relative overflow-hidden">
            <ForceGraph3D
                ref={graphRef}
                graphData={data}
                nodeLabel={(node: any) => `${node.label || node.name} [${node.band || node.primary_concept || 'Unknown'}]`}
                nodeColor={(node: any) => {
                    // At rest: uniform on-theme green. On hover: reveal the band
                    // (or figure) color so the field is calm until interrogated.
                    if (hoveredNode && node === hoveredNode) {
                        if (isVisual(node)) return VISUAL_COLOR;
                        return LUMINA_COLORS[nodeBand(node)] || "#64748b";
                    }
                    return REST_COLOR;
                }}
                onNodeHover={(node: any) => setHoveredNode(node || null)}
                nodeVal={(node: any) => {
                    // Figures read slightly larger so they're distinguishable at rest.
                    const base = (node.confidence || 0.5) * 10;
                    return isVisual(node) ? base * 1.6 + 4 : base;
                }}
                nodeOpacity={0.9}
                
                nodeVisibility={(node: any) => {
                    if (!graphRef.current) return true;
                    const { x, y, z } = graphRef.current.cameraPosition();
                    const dist = Math.hypot(node.x - x, node.y - y, node.z - z);
                    return dist < cullingDistance;
                }}
                linkVisibility={(link: any) => {
                    if (!graphRef.current) return true;
                    const { x, y, z } = graphRef.current.cameraPosition();
                    const dist1 = Math.hypot(link.source.x - x, link.source.y - y, link.source.z - z);
                    const dist2 = Math.hypot(link.target.x - x, link.target.y - y, link.target.z - z);
                    return (dist1 + dist2) / 2 < cullingDistance;
                }}
                
                linkWidth={(link: any) => (link.weight || 0.5) * 2}
                linkColor={(link: any) => {
                    // Color by pedagogical relation when typed; else weight-based.
                    if (link.relation && RELATION_COLORS[link.relation]) {
                        return RELATION_COLORS[link.relation];
                    }
                    const weight = link.weight || 0.5;
                    return weight > 0.7 ? "rgba(56, 189, 248, 0.4)" : "rgba(148, 163, 184, 0.3)";
                }}
                // Directional arrow only on the prerequisite->dependent edge so a
                // single arrow per pair points from the prerequisite to what needs it.
                linkDirectionalArrowLength={(link: any) => {
                    const srcId = link.source && typeof link.source === 'object' ? link.source.id : link.source;
                    return (link.relation === 'PREREQUISITE' && srcId === link.prerequisite_node) ? 4 : 0;
                }}
                linkDirectionalArrowRelPos={1}
                linkDirectionalArrowColor={() => "rgba(245, 158, 11, 0.9)"}
                linkDirectionalParticles={2}
                linkDirectionalParticleSpeed={(link: any) => (link.weight || 0.5) * 0.01}
                linkHoverPrecision={10}
                
                backgroundColor="#0b0f1a"
                showNavInfo={false}
                onNodeClick={(node: any) => {
                    onNodeSelect(node.id);
                    if (graphRef.current) {
                        const distance = 60;
                        const distRatio = 1 + distance / Math.hypot(node.x, node.y, node.z);
                        graphRef.current.cameraPosition(
                            { x: node.x * distRatio, y: node.y * distRatio, z: node.z * distRatio },
                            node,
                            2000
                        );
                    }
                }}
            />

            <div className="absolute top-4 left-4 flex flex-col gap-2 bg-black/40 p-3 rounded-lg border border-white/10 backdrop-blur-md">
                <div className="text-[9px] uppercase tracking-widest text-white/40 font-black">Bands · hover a node</div>
                {Object.entries(LUMINA_COLORS).map(([band, color]) => (
                    <div key={band} className="flex items-center gap-2 text-[10px] uppercase tracking-widest text-white/70">
                        <div className="w-2 h-2 rounded-full" style={{ backgroundColor: color }} />
                        {band}
                    </div>
                ))}
                <div className="flex items-center gap-2 text-[10px] uppercase tracking-widest text-white/70">
                    <div className="w-2 h-2 rounded-full" style={{ backgroundColor: VISUAL_COLOR }} />
                    figure
                </div>
                <div className="mt-1 pt-2 border-t border-white/10 text-[9px] uppercase tracking-widest text-white/40 font-black">Links</div>
                {Object.entries(RELATION_COLORS).map(([rel, color]) => (
                    <div key={rel} className="flex items-center gap-2 text-[10px] uppercase tracking-widest text-white/70">
                        <div className="w-3 h-[2px] rounded" style={{ backgroundColor: color }} />
                        {rel.toLowerCase()}
                    </div>
                ))}
            </div>

            <div className="absolute bottom-4 right-4 bg-black/40 p-2 rounded-lg border border-white/10 backdrop-blur-md text-[10px] uppercase tracking-widest text-white/50">
                Resonance Field v4.1 • Lumina Mode
            </div>
        </div>
    );
}
