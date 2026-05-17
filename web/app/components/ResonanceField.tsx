
"use client";

import React, { useEffect, useRef, useState } from 'react';
import dynamic from 'next/dynamic';

// Dynamically import graphics to avoid SSR issues
const ForceGraph3D = dynamic(() => import('react-force-graph-3d'), {
    ssr: false
});

interface ResonanceFieldProps {
    data: { nodes: any[], links: any[] };
    onNodeSelect: (id: number) => void;
}

export default function ResonanceField({ data, onNodeSelect }: ResonanceFieldProps) {
    const graphRef = useRef<any>(null);
    const [cullingDistance, setCullingDistance] = useState(200);

    // Lumina Spectrum Mapping
    const LUMINA_COLORS: Record<string, string> = {
        "fundamental": "#38bdf8", // Sky
        "procedural": "#818cf8",  // Indigo
        "analytical": "#10b981",  // Emerald
        "applicative": "#f59e0b", // Amber
        "creative": "#ef4444"     // Rose
    };

    useEffect(() => {
        if (graphRef.current && data.links.length > 0) {
            graphRef.current.d3Force('link').distance((link: any) => {
                const baseDist = 150;
                const strength = link.weight || (link.resonance ? link.resonance / 100 : 0.5);
                return Math.max(45, baseDist * (1.5 - strength));
            });
            graphRef.current.d3ReheatSimulation();
        }
    }, [data]);

    return (
        <div className="w-full h-full bg-[#0b0f1a] relative overflow-hidden">
            <ForceGraph3D
                ref={graphRef}
                graphData={data}
                nodeLabel={(node: any) => `${node.label || node.name} [${node.primary_concept || 'Unknown'}]`}
                nodeColor={(node: any) => {
                    const band = node.primary_concept?.toLowerCase() || "";
                    return LUMINA_COLORS[band] || "#64748b";
                }}
                nodeVal={(node: any) => (node.confidence || 0.5) * 10}
                nodeOpacity={0.9}
                
                // Spatial Culling (Phase 3)
                nodeVisibility={(node: any) => {
                    if (!graphRef.current) return true;
                    const { x, y, z } = graphRef.current.cameraPosition();
                    const dist = Math.hypot(node.x - x, node.y - y, node.z - z);
                    return dist < cullingDistance;
                }}
                linkVisibility={(link: any) => {
                    if (!graphRef.current) return true;
                    const { x, y, z } = graphRef.current.cameraPosition();
                    // Average distance of both ends
                    const dist1 = Math.hypot(link.source.x - x, link.source.y - y, link.source.z - z);
                    const dist2 = Math.hypot(link.target.x - x, link.target.y - y, link.target.z - z);
                    return (dist1 + dist2) / 2 < cullingDistance;
                }}
                
                // Edge Stress Logic
                linkWidth={(link: any) => (link.weight || 0.5) * 2}
                linkColor={(link: any) => {
                    const weight = link.weight || 0.5;
                    return weight > 0.7 ? "rgba(56, 189, 248, 0.4)" : "rgba(239, 68, 68, 0.3)";
                }}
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

            {/* Lumina Legend */}
            <div className="absolute top-4 left-4 flex flex-col gap-2 bg-black/40 p-3 rounded-lg border border-white/10 backdrop-blur-md">
                {Object.entries(LUMINA_COLORS).map(([band, color]) => (
                    <div key={band} className="flex items-center gap-2 text-[10px] uppercase tracking-widest text-white/70">
                        <div className="w-2 h-2 rounded-full" style={{ backgroundColor: color }} />
                        {band}
                    </div>
                ))}
            </div>

            {/* Overlay Controls */}
            <div className="absolute bottom-4 right-4 bg-black/40 p-2 rounded-lg border border-white/10 backdrop-blur-md text-[10px] uppercase tracking-widest text-white/50">
                Resonance Field v4.1 • Lumina Mode
            </div>
        </div>
    );
}
