import React, { useEffect, useState, useRef } from "react";
import UserDropdown from "@/components/UserDropdown";
import TeacherSidebar from "@/components/TeacherSidebar";

interface GraphNode {
  id: number;
  label: string;
  type?: string;
  metadata?: Record<string, any>;
}

interface GraphEdge {
  source: number;
  target: number;
  weight?: number;
}

interface GraphData {
  nodes: GraphNode[];
  edges: GraphEdge[];
  stats?: Record<string, any>;
}

export default function NeuralMapPage() {
  const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000';
  const [graph, setGraph] = useState<GraphData>({ nodes: [], edges: [] });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [selectedNode, setSelectedNode] = useState<GraphNode | null>(null);
  const svgRef = useRef<SVGSVGElement>(null);

  useEffect(() => {
    const bg = document.querySelector('.bg-fixed-image') as HTMLElement;
    const handleMouseMove = (e: MouseEvent) => {
      const moveX = (e.clientX - window.innerWidth / 2) * 0.003;
      const moveY = (e.clientY - window.innerHeight / 2) * 0.003;
      if (bg) bg.style.transform = `translate(${moveX}px, ${moveY}px)`;
    };
    document.addEventListener('mousemove', handleMouseMove);
    return () => document.removeEventListener('mousemove', handleMouseMove);
  }, []);

  useEffect(() => {
    setLoading(true);
    fetch(`${API_URL}/graph`)
      .then(r => r.json())
      .then(data => {
        setGraph({ nodes: data.nodes || [], edges: data.edges || [], stats: data.stats });
        setError(null);
      })
      .catch(() => setError('Could not load graph. Make sure the backend is running.'))
      .finally(() => setLoading(false));
  }, [API_URL]);

  // Simple force-layout: distribute nodes in a circle for display
  const nodePositions = React.useMemo(() => {
    const positions: Record<number, { x: number; y: number }> = {};
    const { nodes } = graph;
    const cx = 400, cy = 225, r = 160;
    nodes.forEach((n, i) => {
      const angle = (2 * Math.PI * i) / Math.max(nodes.length, 1) - Math.PI / 2;
      positions[n.id] = {
        x: cx + r * Math.cos(angle),
        y: cy + r * Math.sin(angle),
      };
    });
    return positions;
  }, [graph.nodes]);

  const nodeCount = graph.nodes.length;
  const edgeCount = graph.edges.length;

  return (
    <div className="bg-surface text-on-surface selection:bg-primary/30 selection:text-primary min-h-screen">
      <div className="fixed inset-0 bg-fixed-image -z-20"></div>
      <div className="fixed inset-0 bg-[radial-gradient(circle_at_50%_50%,rgba(76,174,84,0.1),transparent_70%)] pointer-events-none -z-10 animate-pulse-slow"></div>

      <div className="flex min-h-screen">
        <TeacherSidebar />
        <main className="flex-1 flex flex-col min-w-0 min-h-screen relative">
          <header className="sticky top-0 w-full z-50 header-glass">
            <div className="flex items-center px-8 md:px-16 py-6 max-w-[1920px] mx-auto w-full justify-end">
              <UserDropdown />
            </div>
          </header>

          <div className="flex-1 px-8 md:px-12 pt-16 pb-32">
            <div className="max-w-6xl w-full mx-auto">
              <div className="flex justify-between items-start mb-10 flex-wrap gap-6">
                <div>
                  <h1 className="text-5xl font-headline font-extralight tracking-tighter text-white mb-3">
                    Knowledge <span className="text-primary font-bold">Connection Network</span>
                  </h1>
                  <p className="text-on-surface-variant text-lg font-light tracking-wide opacity-80">
                    Live view of your graph — {nodeCount} nodes, {edgeCount} edges
                  </p>
                </div>
                <button
                  onClick={() => {
                    setLoading(true);
                    fetch(`${API_URL}/graph`).then(r => r.json()).then(d => {
                      setGraph({ nodes: d.nodes || [], edges: d.edges || [], stats: d.stats });
                    }).finally(() => setLoading(false));
                  }}
                  className="bg-primary text-on-primary px-6 py-3 rounded-xl text-xs font-black uppercase tracking-widest hover:brightness-110 transition-all shadow-lg shadow-primary/20"
                >
                  Refresh
                </button>
              </div>

              <div className="glass-panel rounded-[2.5rem] p-4 relative overflow-hidden border-white/10 shadow-3xl bg-black/40 h-[600px]">
                {loading && (
                  <div className="absolute inset-0 flex items-center justify-center text-primary animate-pulse text-sm font-bold tracking-widest uppercase">
                    Loading graph…
                  </div>
                )}
                {error && !loading && (
                  <div className="absolute inset-0 flex items-center justify-center text-red-400 text-sm font-bold tracking-wide px-12 text-center">
                    {error}
                  </div>
                )}
                {!loading && !error && nodeCount === 0 && (
                  <div className="absolute inset-0 flex flex-col items-center justify-center gap-4 text-white/40">
                    <span className="text-5xl">⬡</span>
                    <span className="text-sm font-bold uppercase tracking-widest">
                      No nodes yet — upload a document to build your graph
                    </span>
                  </div>
                )}
                {!loading && !error && nodeCount > 0 && (
                  <svg ref={svgRef} className="w-full h-full" viewBox="0 0 800 450">
                    {/* Edges */}
                    <g fill="none" stroke="#00e5ff" strokeOpacity="0.25" strokeWidth="1">
                      {graph.edges.map((e, i) => {
                        const s = nodePositions[e.source];
                        const t = nodePositions[e.target];
                        if (!s || !t) return null;
                        return <line key={i} x1={s.x} y1={s.y} x2={t.x} y2={t.y} />;
                      })}
                    </g>
                    {/* Nodes */}
                    <g>
                      {graph.nodes.map(n => {
                        const pos = nodePositions[n.id];
                        if (!pos) return null;
                        const isSelected = selectedNode?.id === n.id;
                        const label = n.label || n.metadata?.section_title || `Node ${n.id}`;
                        return (
                          <g key={n.id} className="cursor-pointer" onClick={() => setSelectedNode(isSelected ? null : n)}>
                            <circle
                              cx={pos.x} cy={pos.y} r={isSelected ? 14 : 9}
                              fill={isSelected ? "#4cae54" : "#39FF14"}
                              opacity={isSelected ? 1 : 0.7}
                              style={{ filter: `drop-shadow(0 0 ${isSelected ? 8 : 4}px #39FF14)` }}
                            />
                            <text
                              x={pos.x} y={pos.y + 22}
                              textAnchor="middle"
                              className="text-[8px] fill-white/60 uppercase tracking-widest"
                              fontSize="8"
                            >
                              {label.length > 18 ? label.slice(0, 18) + '…' : label}
                            </text>
                          </g>
                        );
                      })}
                    </g>
                  </svg>
                )}

                {/* Node detail panel */}
                {selectedNode && (
                  <div className="absolute top-6 right-6 glass-panel bg-black/70 rounded-2xl p-5 w-64 text-xs border border-white/10">
                    <div className="font-bold text-primary uppercase tracking-widest mb-2">
                      {selectedNode.label || `Node ${selectedNode.id}`}
                    </div>
                    <div className="text-white/50">ID: {selectedNode.id}</div>
                    {selectedNode.type && <div className="text-white/50">Type: {selectedNode.type}</div>}
                    {selectedNode.metadata?.section_title && (
                      <div className="text-white/50 mt-1">Section: {selectedNode.metadata.section_title}</div>
                    )}
                    <button onClick={() => setSelectedNode(null)} className="mt-3 text-white/30 hover:text-white/60 text-[10px] uppercase tracking-widest">
                      Dismiss
                    </button>
                  </div>
                )}
              </div>

              <div className="mt-8 flex justify-center gap-10 flex-wrap opacity-50">
                <div className="flex items-center gap-2">
                  <span className="w-2 h-2 rounded-full bg-[#39FF14] shadow-[0_0_5px_#39FF14]"></span>
                  <span className="text-[10px] font-black uppercase tracking-widest">Knowledge Node</span>
                </div>
                <div className="flex items-center gap-2">
                  <span className="w-6 h-0.5 bg-[#00E5FF] shadow-[0_0_5px_#00E5FF]"></span>
                  <span className="text-[10px] font-black uppercase tracking-widest">Prerequisite Edge</span>
                </div>
              </div>
            </div>
          </div>
        </main>
      </div>

      <div className="fixed bottom-8 left-1/2 -translate-x-1/2 glass-panel border-white/10 px-10 py-3.5 rounded-2xl flex items-center gap-8 z-40 bg-black/40">
        <div className="flex items-center gap-3">
          <div className={`w-2.5 h-2.5 rounded-full ${loading ? 'bg-yellow-400 shadow-[0_0_10px_yellow]' : 'bg-primary shadow-[0_0_10px_#4CAE54]'} animate-pulse`}></div>
          <span className="text-[11px] uppercase tracking-[0.25em] font-black text-primary">
            {loading ? 'Loading…' : 'Engine Online'}
          </span>
        </div>
        <div className="h-5 w-px bg-white/10"></div>
        <div className="flex items-center gap-6">
          <span className="text-[10px] uppercase tracking-[0.15em] text-white/50 font-bold">Nodes: {nodeCount}</span>
          <span className="text-[10px] uppercase tracking-[0.15em] text-white/50 font-bold">Edges: {edgeCount}</span>
        </div>
      </div>
    </div>
  );
}
