"use client";

import React, { useState, useEffect, Suspense } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import dynamic from "next/dynamic";
import { useAuth } from "../../../context/AuthContext";
import UserDropdown from "../../../components/UserDropdown";
import ProtectedRoute from "../../../components/Auth/ProtectedRoute";
import StudentSidebar from "../../../components/StudentSidebar";

const ForceGraph3D = dynamic(() => import('react-force-graph-3d'), { ssr: false });

interface GraphNode {
  id: string | number;
  name?: string;
  label?: string;
  val?: number;
  color?: string;
  [key: string]: unknown;
}

interface GraphLink {
  source: string | number;
  target: string | number;
  resonance?: number;
  [key: string]: unknown;
}

interface GraphData {
  nodes: GraphNode[];
  links: GraphLink[];
}

function CombinedNeuralMapContent() {
  const searchParams = useSearchParams();
  const idsParam = searchParams.get('ids') || '';
  const selectedIds = idsParam.split(',').filter(Boolean);
  
  const { user } = useAuth();
  const [graphData, setGraphData] = useState<GraphData>({ nodes: [], links: [] });
  const [masteryData, setMasteryData] = useState<Record<string, number>>({});
  const [loading, setLoading] = useState(false); // Don't start loading automatically
  const [isSynthesized, setIsSynthesized] = useState(false);
  const [error, setError] = useState('');
  const [selectedNode, setSelectedNode] = useState<GraphNode | null>(null);

  const [status, setStatus] = useState({ online: true, nodes: 0, latency: 0.2 });
  const API_URL = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';

  useEffect(() => {
    // 1. Check if we are loading a specific saved map
    const mapId = searchParams.get('map_id');
    if (mapId) {
      const saved = localStorage.getItem(`student_saved_map_${mapId}`);
      if (saved) {
        try {
          const parsed = JSON.parse(saved);
          setGraphData(parsed.graph);
          setIsSynthesized(true);
          return;
        } catch (e) {
          setError('Failed to load saved multiresoclass connection.');
        }
      }
    }

    // 2. Parallax effect
    const bg = document.querySelector('.bg-fixed-image') as HTMLElement;
    const handleMouseMove = (e: MouseEvent) => {
      const moveX = (e.clientX - window.innerWidth / 2) * 0.003;
      const moveY = (e.clientY - window.innerHeight / 2) * 0.003;
      if (bg) bg.style.transform = `translate(${moveX}px, ${moveY}px)`;
    };
    document.addEventListener('mousemove', handleMouseMove);
    return () => document.removeEventListener('mousemove', handleMouseMove);
  }, [searchParams]);

  const handleSynthesize = async () => {
    if (selectedIds.length < 2) {
      setError('Select at least 2 classes to synthesize cross-resonance.');
      return;
    }

    setLoading(true);
    setError('');

    try {
      // STEP 1: Extract node IDs from each selected class's assets
      // This mirrors the teacher flow: teacher stores file node IDs in reso_assets_{classId}
      const allNodeIds: (string | number)[] = [];
      const classAssetMap: Record<string, any[]> = {};

      selectedIds.forEach(classId => {
        const assetsRaw = localStorage.getItem(`reso_assets_${classId}`);
        if (assetsRaw) {
          try {
            const assets = JSON.parse(assetsRaw);
            if (Array.isArray(assets)) {
              classAssetMap[classId] = assets;
              assets.forEach((asset: any) => {
                if (asset.id !== undefined && asset.id !== null) {
                  allNodeIds.push(asset.id);
                }
              });
            }
          } catch (e) { /* skip corrupt entries */ }
        }

        // Also check if teacher had specific selections for this class
        const selectedRaw = localStorage.getItem(`reso_selected_${classId}`);
        if (selectedRaw) {
          try {
            const selected = JSON.parse(selectedRaw);
            if (Array.isArray(selected)) {
              selected.forEach((nid: any) => {
                if (!allNodeIds.includes(nid)) allNodeIds.push(nid);
              });
            }
          } catch (e) { /* skip */ }
        }
      });

      // STEP 2: Call the EXACT SAME graph endpoint the teacher uses
      // GET /graph?node_ids=... — identical pipeline, zero divergence
      let queryParams = '';
      if (allNodeIds.length > 0) {
        queryParams = `?node_ids=${allNodeIds.join(',')}`;
      } else {
        // Fallback: if no specific node IDs found, fetch full graph
        // This matches teacher behavior when no files are selected
        queryParams = '';
      }

      const graphRes = await fetch(`${API_URL}/graph${queryParams}`);
      if (!graphRes.ok) throw new Error('Engine Synthesis Failed');
      
      const rawGraph = await graphRes.json();
      
      // STEP 3: Deduplication — same logic as teacher neural-map page
      const uniqueNodesMap = new Map();
      rawGraph.nodes.forEach((node: any) => {
        const key = (node.label || node.name || String(node.id)).toLowerCase().trim();
        if (!uniqueNodesMap.has(key)) uniqueNodesMap.set(key, node);
      });
      
      const nodes = Array.from(uniqueNodesMap.values());
      const validIds = new Set(nodes.map((n: any) => n.id));
      
      // STEP 4: Use engine-generated links as-is — NO artificial cross-links
      const links = rawGraph.links.filter((l: any) => 
        validIds.has(l.source) && validIds.has(l.target)
      );

      const finalGraph = { nodes, links };
      setGraphData(finalGraph);
      setIsSynthesized(true);

      // STEP 5: Persist — same storage format as teacher graphs
      const mapId = Date.now().toString();
      
      const joinedClasses = JSON.parse(localStorage.getItem('student_joined_classes') || '[]');
      const selectedClassNames = joinedClasses
        .filter((c: any) => selectedIds.includes(String(c.id)))
        .map((c: any) => c.title);

      const savedMap = {
        id: mapId,
        name: `Connection Network: ${selectedClassNames.slice(0, 2).join(' & ')}${selectedClassNames.length > 2 ? '...' : ''}`,
        classes: selectedClassNames,
        classIds: selectedIds,
        graph: finalGraph,
        timestamp: Date.now()
      };

      localStorage.setItem(`student_saved_map_${mapId}`, JSON.stringify(savedMap));
      
    } catch (err) {
      setError('Synthesis Engine timed out. Please retry.');
    } finally {
      setLoading(false);
    }
  };

  const nodeCount = graphData.nodes.length;

  return (
    <ProtectedRoute allowedRoles={['student']}>
      <div className="bg-surface text-on-surface selection:bg-primary/30 selection:text-primary min-h-screen overflow-hidden">
        <div className="fixed inset-0 bg-fixed-image -z-20"></div>
        <div className="fixed inset-0 bg-[radial-gradient(circle_at_50%_50%,rgba(76,174,84,0.1),transparent_70%)] pointer-events-none -z-10 animate-pulse-slow"></div>

        <div className="flex h-screen overflow-hidden">
          <StudentSidebar />

          <main className="flex-1 flex flex-col min-w-0 relative h-full">
            <header className="sticky top-0 w-full z-50 header-glass">
              <div className="flex items-center px-8 md:px-16 py-6 max-w-[1920px] mx-auto w-full justify-between">
                <div className="flex items-center gap-4">
                  <span className="text-[10px] font-black tracking-[0.3em] text-[#00E5FF] bg-[#00E5FF]/10 px-3 py-1 rounded-full border border-[#00E5FF]/20 uppercase">COMBINED SYNTHESIS</span>
                  <span className="text-white/30 text-xs font-bold uppercase tracking-widest">MERGING {selectedIds.length} CLUSTERS</span>
                </div>
                <div className="flex items-center gap-4">
                  <Link href="/student/neural-map#saved" className="w-10 h-10 rounded-xl bg-white/5 border border-white/10 flex items-center justify-center text-white/40 hover:text-primary hover:border-primary/40 hover:bg-primary/5 transition-all group" title="Saved Connections">
                    <span className="material-symbols-outlined text-[20px] group-hover:animate-pulse">inventory_2</span>
                  </Link>
                  <UserDropdown />
                </div>
              </div>
            </header>

            <div className="flex-1 relative">
              {/* REQUIREMENT 4: Explicit Student Request Trigger */}
              {!isSynthesized && !loading && !error && (
                <div className="absolute inset-0 flex items-center justify-center bg-black/40 backdrop-blur-md z-40">
                  <div className="glass-panel p-16 rounded-[3rem] border-primary/20 text-center max-w-2xl mx-auto shadow-2xl">
                    <div className="w-24 h-24 rounded-3xl bg-primary/10 flex items-center justify-center mx-auto mb-10 shadow-[0_0_40px_rgba(76,174,84,0.2)]">
                      <span className="material-symbols-outlined text-5xl text-primary animate-pulse">hub</span>
                    </div>
                    <h2 className="text-3xl font-bold text-white mb-6 uppercase tracking-tighter">Initialize Neural Synthesis</h2>
                    <p className="text-on-surface-variant mb-10 leading-relaxed font-light">
                      The Resonance Engine will aggregate published concepts and shared resonance patterns across <span className="text-primary font-bold">{selectedIds.length} resoclasses</span> to build a unified cross-resonance 3D map.
                    </p>
                    <button 
                      onClick={handleSynthesize}
                      className="px-12 py-5 bg-primary text-on-primary rounded-2xl font-black uppercase tracking-[0.2em] shadow-[0_0_50px_rgba(76,174,84,0.4)] hover:scale-105 active:scale-95 transition-all neo-button-glow flex items-center gap-4 mx-auto"
                    >
                      <span className="material-symbols-outlined text-2xl">bolt</span>
                      Trigger Synthesis
                    </button>
                  </div>
                </div>
              )}

              {/* LIVE 3D GRAPH */}
              {loading ? (
                <div className="absolute inset-0 flex items-center justify-center bg-black/20 backdrop-blur-sm z-40">
                  <div className="text-center">
                    <div className="animate-spin rounded-full h-16 w-16 border-t-2 border-b-2 border-[#00E5FF] mx-auto mb-4"></div>
                    <span className="text-[10px] font-black uppercase tracking-[0.3em] text-[#00E5FF]">Synthesizing {selectedIds.length} Data Clusters...</span>
                  </div>
                </div>
              ) : error ? (
                <div className="absolute inset-0 flex items-center justify-center z-40">
                  <div className="glass-panel p-10 rounded-[2.5rem] border-red-500/20 bg-red-500/5 text-center">
                    <span className="material-symbols-outlined text-red-500 text-6xl mb-4 block animate-pulse">error</span>
                    <span className="text-sm font-bold text-red-400 uppercase tracking-widest">{error}</span>
                  </div>
                </div>
              ) : isSynthesized ? (
                <ForceGraph3D
                  graphData={graphData}
                  nodeLabel={(node: any) => {
                    const score = masteryData[String(node.id)] || 0;
                    return `${node.name || node.label || `Node ${node.id}`} — Sync: ${Math.round(score * 100)}%`;
                  }}
                  linkLabel={(link: any) => {
                    return `Cross-Resonance: <span style="color: #00E5FF; font-weight: bold;">${link.resonance}%</span>`;
                  }}
                  nodeColor={(node: any) => {
                    if (selectedNode && node.id === selectedNode.id) return '#FFFFFF'; 
                    const score = masteryData[String(node.id)] || 0;
                    if (score >= 0.8) return '#39FF14'; 
                    if (score > 0) return '#00E5FF';   
                    return '#ffffff';                 
                  }}
                  nodeVal={(node: any) => {
                    const score = masteryData[String(node.id)] || 0;
                    return 12 + (score * 24); 
                  }}
                  nodeOpacity={0.9}
                  linkColor={() => '#00E5FF'}
                  linkOpacity={0.25}
                  linkWidth={2}
                  linkDirectionalParticles={4}
                  linkDirectionalParticleSpeed={0.005}
                  linkDirectionalParticleWidth={3}
                  linkDirectionalParticleColor={() => '#39FF14'}
                  backgroundColor="rgba(0,0,0,0)"
                  width={typeof window !== 'undefined' ? window.innerWidth - (window.innerWidth > 768 ? 288 : 0) : 1000}
                  height={typeof window !== 'undefined' ? window.innerHeight - 80 : 800}
                  onNodeClick={(node: any) => {
                    setSelectedNode(node);
                  }}
                />
              ) : null}
              
              {/* LEGEND Overlay */}
              <div className="absolute bottom-10 left-10 flex flex-col gap-3 z-10">
                <div className="flex items-center gap-3 bg-black/60 px-5 py-2.5 rounded-xl border border-[#39FF14]/30 backdrop-blur-xl">
                  <span className="w-2.5 h-2.5 rounded-full bg-[#39FF14] shadow-[0_0_10px_#39FF14] animate-pulse"></span>
                  <span className="text-[10px] font-black uppercase text-[#39FF14] tracking-[0.2em]">Active Sync</span>
                </div>
                <div className="flex items-center gap-3 bg-black/60 px-5 py-2.5 rounded-xl border border-[#00E5FF]/30 backdrop-blur-xl">
                  <span className="w-2.5 h-2.5 rounded-full bg-[#00E5FF] shadow-[0_0_10px_#00E5FF]"></span>
                  <span className="text-[10px] font-black uppercase text-[#00E5FF] tracking-[0.2em]">Cross-Link Established</span>
                </div>
              </div>

              {/* FLOATING NODE DETAIL PANEL */}
              {selectedNode && (
                <div className="absolute top-24 right-10 w-80 bg-black/80 backdrop-blur-2xl border border-[#00E5FF]/30 rounded-3xl p-8 z-30 shadow-2xl animate-in fade-in slide-in-from-right-4 duration-300">
                  <div className="flex items-center justify-between mb-8">
                    <div className="flex items-center gap-2">
                      <div className="w-2 h-2 rounded-full bg-[#00E5FF] animate-pulse"></div>
                      <h3 className="text-[10px] font-black uppercase tracking-[0.2em] text-[#00E5FF]">Synthesized Node</h3>
                    </div>
                    <button onClick={() => setSelectedNode(null)} className="text-white/30 hover:text-white transition-colors">
                      <span className="material-symbols-outlined text-sm">close</span>
                    </button>
                  </div>

                  <h2 className="text-2xl font-bold text-white mb-3 leading-tight tracking-tight">
                    {selectedNode.name || selectedNode.label || `Concept ${selectedNode.id}`}
                  </h2>
                  
                  <div className="flex items-center gap-2 mb-8">
                    <span className="text-[10px] font-black uppercase tracking-wider text-white/40">Combined Resonance:</span>
                    <span className="text-xs font-black text-[#00E5FF]">
                      {Math.round((masteryData[String(selectedNode.id)] || 0) * 100)}%
                    </span>
                  </div>

                  <Link 
                    href={`/student/quiz?node=${selectedNode.id}`} 
                    className="w-full flex items-center justify-center gap-3 py-4 bg-[#00E5FF]/20 text-[#00E5FF] rounded-xl font-black uppercase tracking-widest text-[10px] hover:bg-[#00E5FF]/30 transition-all border border-[#00E5FF]/50"
                  >
                    <span className="material-symbols-outlined text-lg">bolt</span>
                    Initialize Deep Sync
                  </Link>
                </div>
              )}
            </div>
          </main>
        </div>

        {/* Global Node Status Bar */}
        <div className="fixed bottom-8 left-1/2 -translate-x-1/2 glass-panel border-white/10 px-10 py-3.5 rounded-2xl flex items-center gap-8 z-40 bg-black/40 backdrop-blur-md">
          <div className="flex items-center gap-3">
            <div className={`w-2.5 h-2.5 rounded-full ${status.online ? 'bg-[#00E5FF] shadow-[0_0_10px_#00E5FF] animate-pulse' : 'bg-red-500'}`}></div>
            <span className={`text-[11px] uppercase tracking-[0.25em] font-black ${status.online ? 'text-[#00E5FF]' : 'text-red-500'}`}>
              {status.online ? 'Synthesis Engine Active' : 'Engine Offline'}
            </span>
          </div>
          <div className="h-5 w-px bg-white/10"></div>
          <div className="flex items-center gap-6">
            <span className="text-[10px] uppercase tracking-[0.15em] text-white/50 font-bold">Total Nodes: {nodeCount}</span>
            <span className="text-[10px] uppercase tracking-[0.15em] text-white/50 font-bold">Cross-Links: {graphData.links.length}</span>
          </div>
        </div>
      </div>
    </ProtectedRoute>
  );
}

export default function CombinedNeuralMapPage() {
  return (
    <Suspense fallback={<div className="h-screen w-screen bg-black flex items-center justify-center text-white">Loading map...</div>}>
      <CombinedNeuralMapContent />
    </Suspense>
  );
}
