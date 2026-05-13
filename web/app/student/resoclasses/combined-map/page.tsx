"use client";

import React, { useState, useEffect } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import dynamic from "next/dynamic";
import { useAuth } from "../../../context/AuthContext";
import UserDropdown from "../../../components/UserDropdown";
import ProtectedRoute from "../../../components/Auth/ProtectedRoute";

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

export default function CombinedNeuralMapPage() {
  const searchParams = useSearchParams();
  const idsParam = searchParams.get('ids') || '';
  const selectedIds = idsParam.split(',').filter(Boolean);
  
  const { user } = useAuth();
  const [graphData, setGraphData] = useState<GraphData>({ nodes: [], links: [] });
  const [masteryData, setMasteryData] = useState<Record<string, number>>({});
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [selectedNode, setSelectedNode] = useState<GraphNode | null>(null);

  const [status, setStatus] = useState({ online: true, nodes: 0, latency: 0.2 });
  const API_URL = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:5000';

  useEffect(() => {
    const fetchData = async () => {
      try {
        // In a real application, you would pass the selected IDs to the backend
        // e.g. fetch(`${API_URL}/graph?classes=${selectedIds.join(',')}`)
        const graphRes = await fetch(`${API_URL}/graph?room_id=${selectedIds.join(',')}`);
        let graph: GraphData = { nodes: [], links: [] };
        if (graphRes.ok) {
          const rawGraph = await graphRes.json();
          
          // Strict Deduplication by content/label
          const uniqueNodesMap = new Map();
          rawGraph.nodes.forEach((node: any) => {
            const key = (node.label || node.name || String(node.id)).toLowerCase().trim();
            if (!uniqueNodesMap.has(key)) {
              uniqueNodesMap.set(key, node);
            }
          });
          
          graph.nodes = Array.from(uniqueNodesMap.values());
          const validIds = new Set(graph.nodes.map(n => n.id));
          
          // To simulate multi-class complexity, we boost the connections 
          // between disparate nodes based on the number of classes merged
          const complexityMultiplier = Math.min(selectedIds.length, 5);
          
          graph.links = rawGraph.links
            .filter((l: any) => validIds.has(l.source) && validIds.has(l.target))
            .map((link: any) => ({
              ...link,
              resonance: Math.min(100, Math.floor((Math.random() * 40) + 50 + (complexityMultiplier * 2)))
            }));
        }

        let mastery: Record<string, number> = {};
        if (user?.id) {
          const masteryRes = await fetch(`${API_URL}/mastery/${user.id}`);
          if (masteryRes.ok) {
            mastery = await masteryRes.json();
          }
        }

        setMasteryData(mastery);
        setGraphData(graph);
      } catch (err) {
        setError('Resonance Engine Connection Offline');
      } finally {
        setLoading(false);
      }
    };

    if (selectedIds.length > 0) {
      fetchData();
    } else {
      setError('No classes selected to merge.');
      setLoading(false);
    }

    // Parallax effect
    const bg = document.querySelector('.bg-fixed-image') as HTMLElement;
    const handleMouseMove = (e: MouseEvent) => {
      const moveX = (e.clientX - window.innerWidth / 2) * 0.003;
      const moveY = (e.clientY - window.innerHeight / 2) * 0.003;
      if (bg) bg.style.transform = `translate(${moveX}px, ${moveY}px)`;
    };
    document.addEventListener('mousemove', handleMouseMove);
    return () => document.removeEventListener('mousemove', handleMouseMove);
  }, [idsParam, user, API_URL]);

  const nodeCount = graphData.nodes.length;

  return (
    <ProtectedRoute allowedRoles={['student']}>
      <div className="bg-surface text-on-surface selection:bg-primary/30 selection:text-primary min-h-screen overflow-hidden">
        <div className="fixed inset-0 bg-fixed-image -z-20"></div>
        <div className="fixed inset-0 bg-[radial-gradient(circle_at_50%_50%,rgba(76,174,84,0.1),transparent_70%)] pointer-events-none -z-10 animate-pulse-slow"></div>

        <div className="flex h-screen overflow-hidden">
          {/* SideNavBar */}
          <aside className="hidden md:flex flex-col w-72 bg-black/20 border-r border-white/5 relative z-20 backdrop-blur-xl h-full">
            <div className="flex flex-col h-full py-8">
              <Link href="/" className="flex items-center gap-4 px-8 mb-10 cursor-pointer group">
                <div className="w-10 h-10 rounded-xl bg-primary/10 flex items-center justify-center border border-primary/20 shadow-[0_0_15px_rgba(76,174,84,0.2)] group-hover:border-primary/40 transition-all">
                  <span className="material-symbols-outlined text-primary text-2xl animate-float">blur_on</span>
                </div>
                <span className="text-[10px] font-black tracking-[0.4em] text-white font-headline drop-shadow-[0_0_8px_rgba(76,174,84,0.4)] leading-tight">RESONANCE ENGINE</span>
              </Link>

              <nav className="flex-1 space-y-1 px-6 overflow-y-auto custom-scrollbar">
                <Link className="flex items-center gap-3 px-4 py-3 rounded-xl transition-all duration-200 text-on-surface/60 hover:text-white hover:bg-white/5" href="/student">
                  <span className="material-symbols-outlined text-[20px]">biotech</span>
                  <span className="text-xs font-bold uppercase tracking-widest">Dashboard</span>
                </Link>
                <div className="flex items-center gap-3 px-4 py-3 rounded-xl transition-all duration-200 text-primary bg-primary/10 border border-primary/20">
                  <span className="material-symbols-outlined text-[20px]">hub</span>
                  <span className="text-xs font-bold uppercase tracking-widest">Combined Map</span>
                </div>
                <Link className="flex items-center gap-3 px-4 py-3 rounded-xl transition-all duration-200 text-on-surface/60 hover:text-white hover:bg-white/5" href={`/student/resoclasses`}>
                  <span className="material-symbols-outlined text-[20px]">school</span>
                  <span className="text-xs font-bold uppercase tracking-widest">Back to Classes</span>
                </Link>
              </nav>

              <div className="px-6 absolute bottom-0 left-0 w-full p-6">
                <div className="glass-panel p-4 rounded-xl border-white/10 flex items-center gap-4 hover:bg-white/5 transition-all duration-300 cursor-pointer group">
                  <div className="w-10 h-10 rounded-full bg-primary/10 flex items-center justify-center border border-primary/20">
                    <span className="material-symbols-outlined text-primary text-xl">account_circle</span>
                  </div>
                  <div className="flex flex-col min-w-0">
                    <span className="text-[11px] font-black text-white uppercase tracking-wider truncate">Research Candidate</span>
                    <span className="text-[9px] text-primary font-bold uppercase tracking-widest opacity-70">Scholar</span>
                  </div>
                </div>
              </div>
            </div>
          </aside>

          <main className="flex-1 flex flex-col min-w-0 relative h-full">
            <header className="sticky top-0 w-full z-50 header-glass">
              <div className="flex items-center px-8 md:px-16 py-6 max-w-[1920px] mx-auto w-full justify-between">
                <div className="flex items-center gap-4">
                  <span className="text-[10px] font-black tracking-[0.3em] text-[#00E5FF] bg-[#00E5FF]/10 px-3 py-1 rounded-full border border-[#00E5FF]/20 uppercase">COMBINED SYNTHESIS</span>
                  <span className="text-white/30 text-xs font-bold uppercase tracking-widest">MERGING {selectedIds.length} CLUSTERS</span>
                </div>
                <div className="flex items-center gap-4">
                  <UserDropdown />
                </div>
              </div>
            </header>

            <div className="flex-1 relative">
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
              ) : (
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
              )}
              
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
