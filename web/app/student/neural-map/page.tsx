"use client";

import React, { useState, useEffect } from "react";
import Link from "next/link";
import dynamic from "next/dynamic";
import { useAuth } from "../../context/AuthContext";
import UserDropdown from "../../components/UserDropdown";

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
  [key: string]: unknown;
}

interface GraphData {
  nodes: GraphNode[];
  links: GraphLink[];
}

export default function StudentNeuralMapPage() {
  const { user, token } = useAuth();
  const [graphData, setGraphData] = useState<GraphData>({ nodes: [], links: [] });
  const [masteryData, setMasteryData] = useState<Record<string, number>>({});
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [selectedNode, setSelectedNode] = useState<GraphNode | null>(null);
  const [filter, setFilter] = useState('all');

  const API_URL = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';

  useEffect(() => {
    const fetchData = async () => {
      try {
        // 1. Fetch Graph
        const graphRes = await fetch(`${API_URL}/graph`);
        let graph = { nodes: [], links: [] };
        if (graphRes.ok) {
          graph = await graphRes.json();
        }

        // 2. Fetch Student Mastery if logged in
        let mastery: Record<string, number> = {};
        if (user?.id) {
          const masteryRes = await fetch(`${API_URL}/mastery/${user.id}`);
          if (masteryRes.ok) {
            const mData = await masteryRes.json();
            // Assuming mData is { node_id: score, ... }
            mastery = mData;
          }
        }

        setMasteryData(mastery);
        setGraphData(graph);
      } catch (err) {
        setError('Cannot connect to Resonance Engine');
      } finally {
        setLoading(false);
      }
    };
    fetchData();
  }, [API_URL, user]);

  // Parallax effect for immersive background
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

  const nodeCount = graphData.nodes.length;
  const linkCount = graphData.links.length;

  return (
    <div className="bg-surface text-on-surface selection:bg-primary/30 selection:text-primary min-h-screen">
      {/* Background Layers */}
      <div className="fixed inset-0 bg-fixed-image -z-20"></div>
      <div className="fixed inset-0 bg-[radial-gradient(circle_at_50%_50%,rgba(76,174,84,0.1),transparent_70%)] pointer-events-none -z-10 animate-pulse-slow"></div>

      <div className="flex min-h-screen">
        {/* SideNavBar */}
        <aside className="hidden md:flex flex-col w-72 bg-black/20 border-r border-white/5 relative z-20 backdrop-blur-xl sticky top-0 h-screen">
          <div className="flex flex-col h-full py-8">
            {/* Logo Branding */}
            <Link href="/" className="flex items-center gap-4 px-8 mb-10 cursor-pointer group">
              <div className="w-10 h-10 rounded-xl bg-primary/10 flex items-center justify-center border border-primary/20 shadow-[0_0_15px_rgba(76,174,84,0.2)] group-hover:border-primary/40 transition-all">
                <span className="material-symbols-outlined text-primary text-2xl animate-float">blur_on</span>
              </div>
              <span className="text-[10px] font-black tracking-[0.4em] text-white font-headline drop-shadow-[0_0_8px_rgba(76,174,84,0.4)] leading-tight">RESONANCE ENGINE</span>
            </Link>

            {/* Navigation */}
            <nav className="flex-1 space-y-1 px-6 overflow-y-auto custom-scrollbar">
              <Link className="flex items-center gap-3 px-4 py-3 rounded-xl transition-all duration-200 text-on-surface/60 hover:text-white hover:bg-white/5" href="/student">
                <span className="material-symbols-outlined text-[20px]">biotech</span>
                <span className="text-xs font-bold uppercase tracking-widest">Current Resoroom</span>
              </Link>
              <Link className="flex items-center gap-3 px-4 py-3 rounded-xl transition-all duration-200 text-primary bg-primary/10 border border-primary/20" href="/student/neural-map">
                <span className="material-symbols-outlined text-[20px]">hub</span>
                <span className="text-xs font-bold uppercase tracking-widest">Neural Maps</span>
              </Link>
              <a className="flex items-center gap-3 px-4 py-3 text-on-surface/60 hover:text-white hover:bg-white/5 rounded-xl transition-all duration-200" href="#">
                <span className="material-symbols-outlined text-[20px]">public</span>
                <span className="text-xs font-bold uppercase tracking-widest">Global Database</span>
              </a>
              <Link className="flex items-center gap-3 px-4 py-3 rounded-xl transition-all duration-200 text-on-surface/60 hover:text-white hover:bg-white/5" href="/student/resoclasses">
                <span className="material-symbols-outlined text-[20px]">school</span>
                <span className="text-xs font-bold uppercase tracking-widest">Resoclasses</span>
              </Link>
            </nav>

            {/* Sidebar Profile */}
            <div className="px-6 absolute bottom-0 left-0 w-full p-6">
              <div className="glass-panel p-4 rounded-xl border-white/10 flex items-center gap-4 hover:bg-white/5 transition-all duration-300 cursor-pointer group">
                <div className="w-10 h-10 rounded-full bg-primary/10 flex items-center justify-center border border-primary/20">
                  <span className="material-symbols-outlined text-primary text-xl">account_circle</span>
                </div>
                <div className="flex flex-col min-w-0">
                  <span className="text-[11px] font-black text-white uppercase tracking-wider truncate">{user?.full_name || 'Scholar'}</span>
                  <span className="text-[9px] text-primary font-bold uppercase tracking-widest opacity-70">Research Candidate</span>
                </div>
                <span className="material-symbols-outlined text-white/20 text-sm ml-auto group-hover:text-primary transition-colors">settings</span>
              </div>
            </div>
          </div>
        </aside>

        {/* Main Workspace */}
        <main className="flex-1 flex flex-col min-w-0 min-h-screen relative">
          {/* TopAppBar */}
          <header className="sticky top-0 w-full z-50 header-glass">
            <div className="flex items-center px-8 md:px-16 py-6 max-w-[1920px] mx-auto w-full justify-end">
              <div className="flex items-center gap-4">
                <UserDropdown />
              </div>
            </div>
          </header>

          {/* Dashboard Content */}
          <div className="flex-1 px-8 md:px-12 pt-16 pb-32">
            <div className="max-w-6xl w-full mx-auto">
              {/* Header Section */}
              <div className="flex justify-between items-start mb-10 flex-wrap gap-6">
                <div>
                  <h1 className="text-5xl font-headline font-extralight tracking-tighter text-white mb-3">
                    Neural <span className="text-primary font-bold">Resonance Map</span>
                  </h1>
                  <p className="text-on-surface-variant text-lg font-light tracking-wide opacity-80">
                    High-fidelity interaction graph — nodes & links with electric pulse visualization
                  </p>
                </div>
                <div className="flex gap-4">
                  <button 
                    onClick={() => setFilter(filter === 'all' ? 'active' : 'all')}
                    className="glass-panel px-6 py-3 rounded-xl text-xs font-bold hover:bg-white/10 text-white transition-all border border-white/5"
                  >
                    Filter: {filter === 'all' ? 'All Concepts' : 'Active Only'}
                  </button>
                </div>
              </div>

              {/* LIVE 3D GRAPH */}
              <div className="glass-panel rounded-[2.5rem] p-4 relative overflow-hidden border-white/10 shadow-3xl bg-black/40 h-[600px]">
                {loading ? (
                  <div className="absolute inset-0 flex items-center justify-center">
                    <div className="text-center">
                      <div className="animate-spin rounded-full h-16 w-16 border-t-2 border-b-2 border-[#39FF14] mx-auto mb-4"></div>
                      <span className="text-[10px] font-black uppercase tracking-[0.3em] text-[#39FF14]">Loading Resonance Field...</span>
                    </div>
                  </div>
                ) : error ? (
                  <div className="absolute inset-0 flex items-center justify-center">
                    <div className="text-center">
                      <span className="material-symbols-outlined text-red-500 text-5xl mb-4 block">error</span>
                      <span className="text-xs font-bold text-red-400">{error}</span>
                    </div>
                  </div>
                ) : graphData.nodes.length === 0 ? (
                  <div className="absolute inset-0 flex items-center justify-center">
                    <div className="text-center max-w-md">
                      <span className="material-symbols-outlined text-[#39FF14]/40 text-6xl mb-4 block">hub</span>
                      <h3 className="text-xl font-bold text-white mb-2">Resonance Field Empty</h3>
                      <p className="text-sm text-white/40 mb-6">No knowledge nodes detected. Ask your teacher to upload course materials to populate the neural map.</p>
                      <Link href="/student" className="inline-flex items-center gap-2 px-6 py-3 bg-[#39FF14]/10 border border-[#39FF14]/30 rounded-xl text-[#39FF14] text-xs font-bold uppercase tracking-widest hover:bg-[#39FF14]/20 transition-all">
                        <span className="material-symbols-outlined text-sm">arrow_back</span>
                        Return to ResoRoom
                      </Link>
                    </div>
                  </div>
                ) : (
                  <ForceGraph3D
                    graphData={graphData}
                    nodeLabel={(node: any) => {
                      const score = masteryData[String(node.id)] || 0;
                      return `${node.name || node.label || `Node ${node.id}`} — Progress: ${Math.round(score * 100)}%`;
                    }}
                    nodeColor={(node: any) => {
                      const score = masteryData[String(node.id)] || 0;
                      if (score >= 0.8) return '#39FF14'; // Mastered (Green)
                      if (score > 0) return '#FFFB00';   // Progressing (Yellow)
                      return '#FFFFFF';                 // Unstarted (White)
                    }}
                    nodeVal={(node: any) => {
                      const score = masteryData[String(node.id)] || 0;
                      return 10 + (score * 20); // Scale based on mastery
                    }}
                    nodeOpacity={0.9}
                    linkColor={() => '#39FF14'}
                    linkOpacity={0.3}
                    linkWidth={1.5}
                    backgroundColor="rgba(0,0,0,0)"
                    width={typeof window !== 'undefined' ? Math.min(window.innerWidth - 400, 1200) : 800}
                    height={560}
                    onNodeClick={(node: any) => setSelectedNode(node)}
                  />
                )}
                
                {/* LEGEND */}
                <div className="absolute bottom-10 left-10 flex flex-col gap-3 z-10">
                  <div className="flex items-center gap-3 bg-black/60 px-5 py-2.5 rounded-xl border border-[#39FF14]/30 backdrop-blur-xl">
                    <span className="w-2.5 h-2.5 rounded-full bg-[#39FF14] shadow-[0_0_10px_#39FF14] animate-pulse"></span>
                    <span className="text-[10px] font-black uppercase text-[#39FF14] tracking-[0.2em]">Active Resonance</span>
                  </div>
                  <div className="flex items-center gap-3 bg-black/60 px-5 py-2.5 rounded-xl border border-[#00E5FF]/30 backdrop-blur-xl">
                    <span className="w-2.5 h-2.5 rounded-full bg-[#00E5FF] shadow-[0_0_10px_#00E5FF]"></span>
                    <span className="text-[10px] font-black uppercase text-[#00E5FF] tracking-[0.2em]">Data Stream</span>
                  </div>
                </div>

                {/* Node count overlay */}
                <div className="absolute top-6 right-6 flex gap-4 z-10">
                  <div className="bg-black/60 px-4 py-2 rounded-lg border border-white/10 backdrop-blur-xl">
                    <span className="text-[10px] font-black uppercase tracking-widest text-white/50">Nodes: </span>
                    <span className="text-[10px] font-black text-[#39FF14]">{nodeCount}</span>
                  </div>
                  <div className="bg-black/60 px-4 py-2 rounded-lg border border-white/10 backdrop-blur-xl">
                    <span className="text-[10px] font-black uppercase tracking-widest text-white/50">Links: </span>
                    <span className="text-[10px] font-black text-[#00E5FF]">{linkCount}</span>
                  </div>
                </div>
              </div>

              {/* Selected Node Detail */}
              {selectedNode && (
                <div className="mt-8 glass-panel rounded-2xl p-8 border-white/10 animate-in fade-in slide-in-from-bottom-4">
                  <div className="flex items-center justify-between mb-4">
                    <h3 className="text-xl font-bold text-white">
                      {selectedNode.name || selectedNode.label || `Node ${selectedNode.id}`}
                    </h3>
                    <button onClick={() => setSelectedNode(null)} className="text-white/30 hover:text-white">
                      <span className="material-symbols-outlined">close</span>
                    </button>
                  </div>
                  <div className="flex gap-4">
                    <Link 
                      href={`/student/quiz?node=${selectedNode.id}`} 
                      className="px-6 py-3 bg-[#39FF14]/10 border border-[#39FF14]/30 rounded-xl text-[#39FF14] text-xs font-bold uppercase tracking-widest hover:bg-[#39FF14]/20 transition-all"
                    >
                      Take Quiz
                    </Link>
                    <button className="px-6 py-3 bg-[#00E5FF]/10 border border-[#00E5FF]/30 rounded-xl text-[#00E5FF] text-xs font-bold uppercase tracking-widest hover:bg-[#00E5FF]/20 transition-all">
                      View Exercises
                    </button>
                  </div>
                </div>
              )}
            </div>
          </div>
        </main>
      </div>

      {/* Resonance Node Status Bar */}
      <div className="fixed bottom-8 left-1/2 -translate-x-1/2 glass-panel border-white/10 px-10 py-3.5 rounded-2xl flex items-center gap-8 z-40 bg-black/40">
        <div className="flex items-center gap-3">
          <div className="w-2.5 h-2.5 rounded-full bg-primary shadow-[0_0_10px_#4CAE54] animate-pulse"></div>
          <span className="text-[11px] uppercase tracking-[0.25em] font-black text-primary">Engine Online</span>
        </div>
        <div className="h-5 w-px bg-white/10"></div>
        <div className="flex items-center gap-6">
          <span className="text-[10px] uppercase tracking-[0.15em] text-white/50 font-bold">Active Nodes: {nodeCount}</span>
          <span className="text-[10px] uppercase tracking-[0.15em] text-white/50 font-bold">Latency: 0.2ms</span>
        </div>
      </div>
    </div>
  );
}
