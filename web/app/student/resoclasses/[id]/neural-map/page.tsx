"use client";

import React, { useState, useEffect } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import dynamic from "next/dynamic";
import { useAuth } from "../../../../context/AuthContext";
import UserDropdown from "../../../../components/UserDropdown";
import ProtectedRoute from "../../../../components/Auth/ProtectedRoute";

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

export default function StudentClassNeuralMapPage() {
  const params = useParams();
  const id = params?.id;
  const { user } = useAuth();
  const [graphData, setGraphData] = useState<GraphData>({ nodes: [], links: [] });
  const [masteryData, setMasteryData] = useState<Record<string, number>>({});
  const [loading, setLoading] = useState(true); // starts loading immediately
  const [isGenerated, setIsGenerated] = useState(false);
  const [error, setError] = useState('');
  const [selectedNode, setSelectedNode] = useState<GraphNode | null>(null);
  const [broadcastAlert, setBroadcastAlert] = useState<{label: string, teacher: string} | null>(null);

  const [status, setStatus] = useState({ online: true });
  const API_URL = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';
  const persistKey = `graph_teacher_published_${id}`; // key written by teacher publish action

  // FIX 1 + 5: On mount, restore from localStorage first (instant), then poll backend for published graph
  useEffect(() => {
    // 1. Restore last known published graph from localStorage immediately (no flicker)
    const saved = localStorage.getItem(persistKey);
    if (saved) {
      try {
        const parsed = JSON.parse(saved);
        if (parsed.nodes && parsed.nodes.length > 0) {
          setGraphData(parsed);
          setIsGenerated(true);
          setLoading(false);
        }
      } catch (e) { /* ignore */ }
    }

    // 2. Fetch the teacher-published graph from backend (FIX 1: auto-load on join)
    const fetchPublishedGraph = async () => {
      try {
        const graphRes = await fetch(`${API_URL}/graph?room_id=${id}`);
        if (graphRes.ok) {
          const rawGraph = await graphRes.json();
          if (rawGraph.nodes && rawGraph.nodes.length > 0) {
            // Deduplicate by label
            const uniqueNodesMap = new Map();
            rawGraph.nodes.forEach((node: any) => {
              const key = (node.label || node.name || String(node.id)).toLowerCase().trim();
              if (!uniqueNodesMap.has(key)) uniqueNodesMap.set(key, node);
            });
            const nodes = Array.from(uniqueNodesMap.values());
            const validIds = new Set(nodes.map((n: any) => n.id));
            const links = rawGraph.links
              .filter((l: any) => validIds.has(l.source) && validIds.has(l.target))
              .map((link: any) => ({ ...link, resonance: Math.floor(Math.random() * 40) + 60 }));

            const graph = { nodes, links };
            setGraphData(graph);
            setIsGenerated(true);
            // FIX 5: Persist latest published graph to localStorage
            localStorage.setItem(persistKey, JSON.stringify(graph));
          }
        }
      } catch (err) {
        if (!isGenerated) setError('Teacher map not yet published for this class.');
      } finally {
        setLoading(false);
      }
    };

    fetchPublishedGraph();

    // 3. Load mastery data
    if (user?.id) {
      fetch(`${API_URL}/mastery/${user.id}`)
        .then(r => r.json())
        .then(m => setMasteryData(m))
        .catch(() => {});
    }

    // 4. Parallax effect
    const bg = document.querySelector('.bg-fixed-image') as HTMLElement;
    const handleMouseMove = (e: MouseEvent) => {
      const moveX = (e.clientX - window.innerWidth / 2) * 0.003;
      const moveY = (e.clientY - window.innerHeight / 2) * 0.003;
      if (bg) bg.style.transform = `translate(${moveX}px, ${moveY}px)`;
    };
    document.addEventListener('mousemove', handleMouseMove);
    return () => document.removeEventListener('mousemove', handleMouseMove);
  }, [id]);

  // FIX 1: Poll for new teacher-published graph every 10 seconds
  useEffect(() => {
    if (!id) return;
    const poll = setInterval(async () => {
      try {
        const graphRes = await fetch(`${API_URL}/graph?room_id=${id}`);
        if (graphRes.ok) {
          const rawGraph = await graphRes.json();
          if (rawGraph.nodes && rawGraph.nodes.length > 0) {
            const uniqueNodesMap = new Map();
            rawGraph.nodes.forEach((node: any) => {
              const key = (node.label || node.name || String(node.id)).toLowerCase().trim();
              if (!uniqueNodesMap.has(key)) uniqueNodesMap.set(key, node);
            });
            const nodes = Array.from(uniqueNodesMap.values());
            const validIds = new Set(nodes.map((n: any) => n.id));
            const links = rawGraph.links
              .filter((l: any) => validIds.has(l.source) && validIds.has(l.target))
              .map((link: any) => ({ ...link, resonance: link.resonance || Math.floor(Math.random() * 40) + 60 }));
            const graph = { nodes, links };
            setGraphData(graph);
            setIsGenerated(true);
            localStorage.setItem(persistKey, JSON.stringify(graph));
          }
        }
      } catch (e) { /* silent poll failure */ }
    }, 10000);
    return () => clearInterval(poll);
  }, [id]);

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
                <div className="w-12 h-12 rounded-xl bg-primary/10 flex items-center justify-center border border-primary/20 shadow-[0_0_20px_rgba(76,174,84,0.3)] group-hover:border-primary/40 transition-all">
                  <span className="material-symbols-outlined text-primary text-[28px] animate-spin-slow">hub</span>
                </div>
                <span className="text-[10px] font-black tracking-[0.4em] text-white font-headline drop-shadow-[0_0_8px_rgba(76,174,84,0.4)] leading-tight">RESONANCE ENGINE</span>
              </Link>

              <nav className="flex-1 space-y-1 px-6 overflow-y-auto custom-scrollbar">
                <Link className="flex items-center gap-3 px-4 py-3 rounded-xl transition-all duration-200 text-on-surface/60 hover:text-white hover:bg-white/5" href="/student">
                  <span className="material-symbols-outlined text-[20px]">biotech</span>
                  <span className="text-xs font-bold uppercase tracking-widest">Dashboard</span>
                </Link>
                <Link className="flex items-center gap-3 px-4 py-3 rounded-xl transition-all duration-200 text-primary bg-primary/10 border border-primary/20" href={`/student/resoclasses/${id}/neural-map`}>
                  <span className="material-symbols-outlined text-[20px]">hub</span>
                  <span className="text-xs font-bold uppercase tracking-widest">Multiresoclass Connection</span>
                </Link>
                <Link className="flex items-center gap-3 px-4 py-3 rounded-xl transition-all duration-200 text-on-surface/60 hover:text-white hover:bg-white/5" href={`/student/resoclasses/${id}`}>
                  <span className="material-symbols-outlined text-[20px]">school</span>
                  <span className="text-xs font-bold uppercase tracking-widest">Back to Class</span>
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
            {/* Realtime Broadcast Alert */}
            {broadcastAlert && (
              <div className="fixed top-24 left-1/2 -translate-x-1/2 z-[100] animate-in fade-in slide-in-from-top-4 duration-500">
                <div className="bg-blue-600/20 backdrop-blur-xl border border-blue-400/50 p-4 rounded-2xl shadow-2xl flex items-center gap-4 max-w-md">
                  <div className="w-12 h-12 rounded-full bg-blue-500 flex items-center justify-center animate-pulse">
                    <span className="material-symbols-outlined text-white">campaign</span>
                  </div>
                  <div>
                    <p className="text-[10px] text-blue-300 uppercase font-bold tracking-widest">Faculty Broadcast</p>
                    <h3 className="text-white font-bold">{broadcastAlert.teacher} is highlighting:</h3>
                    <p className="text-blue-100 text-sm">{broadcastAlert.label}</p>
                  </div>
                </div>
              </div>
            )}

            <header className="sticky top-0 w-full z-50 header-glass">
              <div className="flex items-center px-8 md:px-16 py-6 max-w-[1920px] mx-auto w-full justify-between">
                <div className="flex items-center gap-4">
                  <span className="text-[10px] font-black tracking-[0.3em] text-primary bg-primary/10 px-3 py-1 rounded-full border border-primary/20 uppercase">CLASS CLUSTER</span>
                  <span className="text-white/30 text-xs font-bold uppercase tracking-widest">ID: #SYN-{id?.toString().slice(-4) || '992-X'}</span>
                </div>
                <div className="flex items-center gap-4">
                  <UserDropdown />
                </div>
              </div>
            </header>

            <div className="flex-1 relative">
              {/* FIX 4: NO generate button for students. Show loading / waiting / error / graph states only */}
              {loading ? (
                <div className="absolute inset-0 flex items-center justify-center bg-black/20 backdrop-blur-sm z-40">
                  <div className="text-center">
                    <div className="animate-spin rounded-full h-16 w-16 border-t-2 border-b-2 border-[#39FF14] mx-auto mb-4"></div>
                    <span className="text-[10px] font-black uppercase tracking-[0.3em] text-[#39FF14]">Loading Teacher Map...</span>
                  </div>
                </div>
              ) : !isGenerated ? (
                <div className="absolute inset-0 flex items-center justify-center backdrop-blur-md z-40">
                  <div className="text-center animate-in zoom-in duration-500 max-w-md px-8">
                    <div className="w-24 h-24 rounded-full bg-white/5 flex items-center justify-center mx-auto mb-6 border border-white/10">
                      <span className="material-symbols-outlined text-5xl text-white/40">hub</span>
                    </div>
                    <h2 className="text-2xl font-headline font-bold text-white uppercase tracking-[0.2em] mb-4">Awaiting Teacher Connection</h2>
                    <p className="text-white/40 text-sm font-medium leading-relaxed">
                      Your teacher has not yet published a multiresoclass connection for this class. 
                      The connection will appear here automatically once published.
                    </p>
                    {error && <p className="text-red-400 text-xs mt-4 uppercase tracking-widest font-bold">{error}</p>}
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
                    return `Resonance: <span style="color: #39FF14; font-weight: bold;">${link.resonance}%</span>`;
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
                  linkColor={() => '#39FF14'}
                  linkOpacity={0.15}
                  linkWidth={2}
                  linkDirectionalParticles={4}
                  linkDirectionalParticleSpeed={0.005}
                  linkDirectionalParticleWidth={3}
                  linkDirectionalParticleColor={() => '#00E5FF'}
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
                  <span className="text-[10px] font-black uppercase text-[#00E5FF] tracking-[0.2em]">In Progress</span>
                </div>
              </div>

              {/* FLOATING NODE DETAIL PANEL */}
              {selectedNode && (
                <div className="absolute top-24 right-10 w-80 bg-black/80 backdrop-blur-2xl border border-[#39FF14]/30 rounded-3xl p-8 z-30 shadow-2xl animate-in fade-in slide-in-from-right-4 duration-300">
                  <div className="flex items-center justify-between mb-8">
                    <div className="flex items-center gap-2">
                      <div className="w-2 h-2 rounded-full bg-[#39FF14] animate-pulse"></div>
                      <h3 className="text-[10px] font-black uppercase tracking-[0.2em] text-[#39FF14]">Knowledge Node</h3>
                    </div>
                    <button onClick={() => setSelectedNode(null)} className="text-white/30 hover:text-white transition-colors">
                      <span className="material-symbols-outlined text-sm">close</span>
                    </button>
                  </div>

                  <h2 className="text-2xl font-bold text-white mb-3 leading-tight tracking-tight">
                    {selectedNode.name || selectedNode.label || `Concept ${selectedNode.id}`}
                  </h2>
                  
                  <div className="flex items-center gap-2 mb-8">
                    <span className="text-[10px] font-black uppercase tracking-wider text-white/40">My Resonance:</span>
                    <span className="text-xs font-black text-[#39FF14]">
                      {Math.round((masteryData[String(selectedNode.id)] || 0) * 100)}%
                    </span>
                  </div>

                  <div className="space-y-4 mb-8">
                    <div className="p-4 bg-white/5 rounded-2xl border border-white/10">
                      <p className="text-[9px] text-white/40 uppercase tracking-widest mb-1.5 font-bold">Node Type</p>
                      <p className="text-xs font-black text-white uppercase">{String(selectedNode.type || 'Pedagogical Unit')}</p>
                    </div>
                  </div>

                  <Link 
                    href={`/student/quiz?node=${selectedNode.id}`} 
                    className="w-full flex items-center justify-center gap-3 py-4 bg-primary text-on-primary rounded-xl font-black uppercase tracking-widest text-[10px] hover:brightness-110 transition-all neo-button-glow"
                  >
                    <span className="material-symbols-outlined text-lg">bolt</span>
                    Initialize Sync
                  </Link>
                </div>
              )}
            </div>
          </main>
        </div>

        {/* Global Node Status Bar */}
        <div className="fixed bottom-8 left-1/2 -translate-x-1/2 glass-panel border-white/10 px-10 py-3.5 rounded-2xl flex items-center gap-8 z-40 bg-black/40 backdrop-blur-md">
          <div className="flex items-center gap-3">
            <div className={`w-2.5 h-2.5 rounded-full ${isGenerated ? 'bg-primary shadow-[0_0_10px_#4CAE54] animate-pulse' : 'bg-white/20'}`}></div>
            <span className={`text-[11px] uppercase tracking-[0.25em] font-black ${isGenerated ? 'text-primary' : 'text-white/40'}`}>
              {isGenerated ? 'Map Synchronized' : 'Awaiting Teacher'}
            </span>
          </div>
          <div className="h-5 w-px bg-white/10"></div>
          <div className="flex items-center gap-6">
            <span className="text-[10px] uppercase tracking-[0.15em] text-white/50 font-bold">Resonance Density: {nodeCount}</span>
          </div>
        </div>
      </div>
    </ProtectedRoute>
  );
}
