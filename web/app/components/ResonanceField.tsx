
"use client";

import React, { useEffect, useRef, useState } from 'react';
import dynamic from 'next/dynamic';

// Dynamically import graphics to avoid SSR issues
const ForceGraph3D = dynamic(() => import('react-force-graph-3d'), {
    ssr: false
});

export default function ResonanceField() {
    const [data, setData] = useState<{ nodes: any[], links: any[] }>({ nodes: [], links: [] });
    const graphRef = useRef<any>(null);

    useEffect(() => {
        // Determine API URL (localhost in dev)
        const API_URL = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';

        // Fetch Graph Data
        fetch(`${API_URL}/graph`)
            .then(res => res.json())
            .then(graphData => {
                setData(graphData);
            })
            .catch(err => {
                console.error("Failed to fetch graph:", err);
                // Fallback dummy data for demo
                setData({
                    nodes: [
                        { id: 0, label: "Machine Learning 101", group: 1, val: 20 },
                        { id: 1, label: "Linear Regression Ex", group: 2, val: 10 },
                        { id: 2, label: "Gradient Descent", group: 1, val: 15 },
                        { id: 3, label: "Python Code", group: 3, val: 10 }
                    ],
                    links: [
                        { source: 0, target: 1 },
                        { source: 2, target: 1 },
                        { source: 2, target: 3 },
                        { source: 0, target: 2 }
                    ]
                })
            });
    }, []);

    return (
        <div className="w-full h-full bg-white relative">
            <ForceGraph3D
                ref={graphRef}
                graphData={data}
                nodeLabel="label"
                nodeColor={node => {
                    if (node.group === 1) return "#4F46E5"; // Theory (Indigo)
                    if (node.group === 2) return "#EC4899"; // Exercise (Pink)
                    if (node.group === 3) return "#10B981"; // Code (Green)
                    return "#6B7280";
                }}
                nodeVal={node => node.val || 5}
                linkColor={() => "rgba(200, 200, 200, 0.5)"}
                backgroundColor="#ffffff"
                showNavInfo={false}
                onNodeClick={(node: any) => {
                    // Focus camera on node
                    if (graphRef.current) {
                        const distance = 40;
                        const distRatio = 1 + distance / Math.hypot(node.x, node.y, node.z);
                        // @ts-ignore
                        graphRef.current.cameraPosition(
                            { x: node.x * distRatio, y: node.y * distRatio, z: node.z * distRatio }, // new position
                            node, // lookAt ({ x, y, z })
                            3000  // ms transition duration
                        );
                    }
                }}
            />

            {/* Overlay Controls */}
            <div className="absolute bottom-4 right-4 bg-white/90 p-2 rounded-lg shadow-sm border border-gray-200 text-xs text-gray-500">
                Resonance Field v1.0 • 3D Mode
            </div>
        </div>
    );
}
