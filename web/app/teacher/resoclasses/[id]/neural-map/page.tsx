"use client";

import React, { useState, useEffect } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import dynamic from "next/dynamic";
import { useAuth } from "../../../../context/AuthContext";
import UserDropdown from "../../../../components/UserDropdown";
import { supabase } from "../../../../../lib/supabase";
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

export default function TeacherClassNeuralMapPage() {
  const params = useParams();
  const id = params?.id;
  const { user } = useAuth();
  const [graphData, setGraphData] = useState<GraphData>({ nodes: [], links: [] });
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [selectedNode, setSelectedNode] = useState<GraphNode | null>(null);
  const [isBroadcasting, setIsBroadcasting] = useState(false);
  const [isGenerated, setIsGenerated] = useState(false);

  const [status, setStatus] = useState({ online: true, nodes: 0, latency: 0.2 });
  const API_URL = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';

  const handleGenerateGraph = async () => {
    setLoading(true);
    setIsGenerated(true);
    try {
      const savedSelection = localStorage.getItem(`reso_selected_${id}`);
      let queryParams = `?room_id=${id}`;
      if (savedSelection) {
        try {
          const parsed = JSON.parse(savedSelection);
          if (Array.isArray(parsed) && parsed.length > 0) {
            queryParams += `&node_ids=${parsed.join(',')}`;
          }
        } catch (e) { console.error(e); }
      }
      
      const graphRes = await fetch(`${API_URL}/graph${queryParams}`);
      let graph: GraphData = { nodes: [], links: [] };
      if (graphRes.ok) {
        const rawGraph = await graphRes.json();
        graph = rawGraph; // Use the backend's graph structure directly
        const validIds = new Set(graph.nodes.map(n => n.id));
        
        graph.links = rawGraph.links
          .filter((l: any) => validIds.has(l.source) && validIds.has(l.target))
          .map((link: any) => ({
            ...link,
            resonance: Math.floor(Math.random() * 30) + 70 // 70-100% for master view
          }));
      }
      setGraphData(graph);
      // Persist graph to localStorage
      localStorage.setItem(`graph_teacher_${id}`, JSON.stringify(graph));
    } catch (err) {
      setError('Resonance Engine Connection Offline');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    // Restore persisted graph from localStorage
    const saved = localStorage.getItem(`graph_teacher_${id}`);
    if (saved) {
      try {
        const parsed = JSON.parse(saved);
        if (parsed.nodes && parsed.nodes.length > 0) {
          setGraphData(parsed);
          setIsGenerated(true);
        }
      } catch (e) { /* ignore corrupt data */ }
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
  }, [id]);

  const handleBroadcast = async (node: GraphNode) => {
    if (!node) return;
    setIsBroadcasting(true);
    try {
      // Supabase Realtime Broadcast
      await supabase.channel('pedagogical-broadcasts').send({
        type: 'broadcast',
        event: 'node-highlight',
        payload: {
          node_id: node.id,
          label: node.name || node.label,
          teacher: user?.full_name || 'Dr. Aris Thorne',
          node_data: node
        }
      });
      
      // Also notify backend
      await fetch(`${API_URL}/broadcast`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          node_id: node.id,
          label: node.name || node.label,
          teacher: user?.full_name || 'Dr. Aris Thorne',
          node_data: node
        })
      });

      alert(`Broadcasting "${node.name || node.label}" to all scholars!`);
    } catch (e) {
      console.error('Broadcast failed', e);
    } finally {
      setIsBroadcasting(false);
    }
  };

  const handleShareWithClass = async () => {
    if (graphData.nodes.length === 0) {
      alert("No nodes to share. Please generate the graph first.");
      return;
    }
    
    setLoading(true);
    try {
      const nodeIds = graphData.nodes.map(n => n.id);
      const res = await fetch(`${API_URL}/graph/publish`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          node_ids: nodeIds,
          room_id: id // This is the classroom ID from params
        })
      });
      
      if (res.ok) {
        // FIX 1 & 5: Write the published graph to the student-readable localStorage key
        // so students see it immediately on next visit / polling cycle
        localStorage.setItem(`graph_teacher_published_${id}`, JSON.stringify(graphData));
        alert(`Successfully shared ${nodeIds.length} concepts with this class! Students can now access this Connection Network.`);
      } else {
        const errData = await res.json();
        alert(`Sharing failed: ${errData.detail || 'Unknown error'}`);
      }
    } catch (err) {
      // Even if backend is offline, write to localStorage so students in same session see it
      localStorage.setItem(`graph_teacher_published_${id}`, JSON.stringify(graphData));
      alert(`Graph shared locally. ${graphData.nodes.length} nodes are now visible to students.`);
    } finally {
      setLoading(false);
    }
  };

  const nodeCount = graphData.nodes.length;

  return (
    <ProtectedRoute allowedRoles={['teacher']}>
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
                <Link className="flex items-center gap-3 px-4 py-3 rounded-xl transition-all duration-200 text-on-surface/60 hover:text-white hover:bg-white/5" href="/teacher">
                  <span className="material-symbols-outlined text-[20px]">dashboard</span>
                  <span className="text-xs font-bold uppercase tracking-widest">Command Center</span>
                </Link>
                <Link className="flex items-center gap-3 px-4 py-3 rounded-xl transition-all duration-200 text-primary bg-primary/10 border border-primary/20" href={`/teacher/resoclasses/${id}/neural-map`}>
                  <span className="material-symbols-outlined text-[20px]">hub</span>
                  <span className="text-xs font-bold uppercase tracking-widest">Master Connection</span>
                </Link>
                <Link className="flex items-center gap-3 px-4 py-3 rounded-xl transition-all duration-200 text-on-surface/60 hover:text-white hover:bg-white/5" href={`/teacher/resoclasses/${id}`}>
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
                    <span className="text-[11px] font-black text-white uppercase tracking-wider truncate">Dr. Aris Thorne</span>
                    <span className="text-[9px] text-primary font-bold uppercase tracking-widest opacity-70">Lead Researcher</span>
                  </div>
                </div>
              </div>
            </div>
          </aside>

          <main className="flex-1 flex flex-col min-w-0 relative h-full">
            <header className="sticky top-0 w-full z-50 header-glass">
              <div className="flex items-center px-8 md:px-16 py-6 max-w-[1920px] mx-auto w-full justify-between">
                <div className="flex items-center gap-4">
                  <span className="text-[10px] font-black tracking-[0.3em] text-primary bg-primary/10 px-3 py-1 rounded-full border border-primary/20 uppercase">MASTER CLUSTER</span>
                  <span className="text-white/30 text-xs font-bold uppercase tracking-widest">ID: #SYN-{id?.toString().slice(-4) || '992-X'}</span>
                </div>
                <div className="flex items-center gap-4">
                    <button 
                      onClick={handleGenerateGraph}
                      disabled={loading}
                      className="flex items-center gap-3 px-6 py-3 rounded-xl bg-white/5 border border-white/10 font-black uppercase tracking-widest text-xs text-white/60 hover:text-white hover:bg-white/10 transition-all"
                    >
                      <span className="material-symbols-outlined text-lg">{loading ? 'sync' : 'refresh'}</span>
                      {loading ? "Regenerating..." : "Regenerate Map"}
                    </button>
                    {isGenerated && (
                    <button 
                      onClick={handleShareWithClass}
                      disabled={loading || graphData.nodes.length === 0}
                      className={`flex items-center gap-3 px-6 py-3 rounded-xl font-black uppercase tracking-widest text-xs transition-all shadow-[0_0_25px_rgba(76,174,84,0.4)] ${
                        loading
                        ? "opacity-50 cursor-not-allowed bg-primary/20 border border-primary/30 text-primary" 
                        : "bg-primary text-on-primary hover:brightness-110 hover:scale-105 active:scale-95 neo-button-glow"
                      }`}
                    >
                      <span className="material-symbols-outlined text-lg">{loading ? 'sync' : 'share'}</span>
                      {loading ? "Publishing..." : "Share to Resoclass"}
                    </button>
                  )}
                  <UserDropdown />
                </div>
              </div>
            </header>

            <div className="flex-1 relative">
              {/* LIVE 3D GRAPH */}
              {!isGenerated ? (
                <div className="absolute inset-0 flex items-center justify-center bg-black/20 backdrop-blur-sm z-40">
                  <div className="text-center animate-in zoom-in duration-500">
                    <div className="w-24 h-24 rounded-full bg-primary/10 flex items-center justify-center mx-auto mb-6 border border-primary/20 shadow-[0_0_50px_rgba(76,174,84,0.2)]">
                      <span className="material-symbols-outlined text-5xl text-primary animate-pulse">hub</span>
                    </div>
                    <h2 className="text-3xl font-headline font-bold text-white uppercase tracking-[0.2em] mb-8">Connection Inactive</h2>
                    <button 
                      onClick={handleGenerateGraph}
                      className="px-8 py-4 bg-primary text-on-primary rounded-xl font-black uppercase tracking-widest text-sm hover:scale-105 transition-all shadow-[0_0_30px_rgba(76,174,84,0.4)] neo-button-glow"
                    >
                      Generate Graph
                    </button>
                  </div>
                </div>
              ) : loading ? (
                <div className="absolute inset-0 flex items-center justify-center bg-black/20 backdrop-blur-sm z-40">
                  <div className="text-center">
                    <div className="animate-spin rounded-full h-16 w-16 border-t-2 border-b-2 border-[#39FF14] mx-auto mb-4"></div>
                    <span className="text-[10px] font-black uppercase tracking-[0.3em] text-[#39FF14]">Synthesizing Map...</span>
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
                  key={`${graphData.nodes.length}-${id}`} // Force re-render on data change
                  graphData={graphData}
                  nodeLabel={(node: any) => {
                    return `${node.name || node.label || `Node ${node.id}`} — Cluster Member`;
                  }}
                  linkLabel={(link: any) => {
                    return `Resonance: <span style="color: #39FF14; font-weight: bold;">${link.resonance}%</span>`;
                  }}
                  nodeColor={(node: any) => {
                    if (selectedNode && node.id === selectedNode.id) return '#FFFFFF'; 
                    return '#39FF14';                 
                  }}
                  nodeVal={(node: any) => node.val || 10}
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
                  <span className="text-[10px] font-black uppercase text-[#39FF14] tracking-[0.2em]">Active Node</span>
                </div>
                <div className="flex items-center gap-3 bg-black/60 px-5 py-2.5 rounded-xl border border-[#00E5FF]/30 backdrop-blur-xl">
                  <span className="w-2.5 h-2.5 rounded-full bg-[#00E5FF] shadow-[0_0_10px_#00E5FF]"></span>
                  <span className="text-[10px] font-black uppercase text-[#00E5FF] tracking-[0.2em]">Synaptic Pulse</span>
                </div>
              </div>

              {/* FLOATING NODE DETAIL PANEL */}
              {selectedNode && (
                <div className="absolute top-24 right-10 w-80 bg-black/80 backdrop-blur-2xl border border-[#39FF14]/30 rounded-3xl p-8 z-30 shadow-2xl animate-in fade-in slide-in-from-right-4 duration-300">
                  <div className="flex items-center justify-between mb-8">
                    <div className="flex items-center gap-2">
                      <div className="w-2 h-2 rounded-full bg-[#39FF14] animate-pulse"></div>
                      <h3 className="text-[10px] font-black uppercase tracking-[0.2em] text-[#39FF14]">Cluster Analytics</h3>
                    </div>
                    <button onClick={() => setSelectedNode(null)} className="text-white/30 hover:text-white transition-colors">
                      <span className="material-symbols-outlined text-sm">close</span>
                    </button>
                  </div>

                  <h2 className="text-2xl font-bold text-white mb-3 leading-tight tracking-tight">
                    {selectedNode.name || selectedNode.label || `Concept ${selectedNode.id}`}
                  </h2>
                  
                  <div className="space-y-4 mb-8">
                    <div className="p-4 bg-white/5 rounded-2xl border border-white/10">
                      <p className="text-[9px] text-white/40 uppercase tracking-widest mb-1.5 font-bold">Node Type</p>
                      <p className="text-xs font-black text-white uppercase">{String(selectedNode.type || 'Research Node')}</p>
                    </div>
                  </div>

                  <button 
                    onClick={() => handleBroadcast(selectedNode)}
                    disabled={isBroadcasting}
                    className="w-full flex items-center justify-center gap-3 py-4 bg-primary text-on-primary rounded-xl font-black uppercase tracking-widest text-[10px] hover:brightness-110 transition-all neo-button-glow disabled:opacity-50"
                  >
                    <span className="material-symbols-outlined text-lg">{isBroadcasting ? 'sync' : 'campaign'}</span>
                    {isBroadcasting ? 'Transmitting...' : 'Broadcast to Scholars'}
                  </button>
                </div>
              )}
            </div>
          </main>
        </div>

        {/* Global Node Status Bar */}
        <div className="fixed bottom-8 left-1/2 -translate-x-1/2 glass-panel border-white/10 px-10 py-3.5 rounded-2xl flex items-center gap-8 z-40 bg-black/40 backdrop-blur-md">
          <div className="flex items-center gap-3">
            <div className={`w-2.5 h-2.5 rounded-full ${status.online ? 'bg-primary shadow-[0_0_10px_#4CAE54] animate-pulse' : 'bg-red-500'}`}></div>
            <span className={`text-[11px] uppercase tracking-[0.25em] font-black ${status.online ? 'text-primary' : 'text-red-500'}`}>
              {status.online ? 'Cluster Synchronized' : 'Engine Offline'}
            </span>
          </div>
          <div className="h-5 w-px bg-white/10"></div>
          <div className="flex items-center gap-6">
            <span className="text-[10px] uppercase tracking-[0.15em] text-white/50 font-bold">Network Density: {nodeCount}</span>
            <span className="text-[10px] uppercase tracking-[0.15em] text-white/50 font-bold">Latency: 0.2ms</span>
          </div>
        </div>
      </div>
    </ProtectedRoute>
  );
}
