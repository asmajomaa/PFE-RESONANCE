"use client";

import React, { useState, useEffect } from "react";
import Link from "next/link";
import dynamic from "next/dynamic";
import UserDropdown from "../components/UserDropdown";

// Using dynamic import for the 3D graph as it's heavy and requires client-side only
const ForceGraph3D = dynamic(() => import("react-force-graph-3d"), { ssr: false });

import { useAuth } from "../app/context/AuthContext";
import { supabase } from "@/lib/supabase";

export default function TeacherDashboard() {
  const { user, token } = useAuth();
  const [resoclasses, setResoclasses] = useState<any[]>([]);
  const [activeMenu, setActiveMenu] = useState<number | null>(null);
  const [heatmapEnabled, setHeatmapEnabled] = useState(true);
  const [graphData, setGraphData] = useState({ nodes: [], links: [] });
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    async function fetchData() {
      if (!user) return;

      try {
        // 1. Fetch Classes from Supabase
        const { data: classesData, error: classesError } = await supabase
          .from('resoclasses')
          .select('*')
          .eq('teacher_id', user.id);

        if (classesError) throw classesError;

        if (classesData && classesData.length > 0) {
          setResoclasses(classesData);
        } else {
          const initialClasses = [
            { teacher_id: user.id, title: "Advanced Quantum Mechanics", img: "https://images.unsplash.com/photo-1635070041078-e363dbe005cb?auto=format&fit=crop&q=80&w=800" },
            { teacher_id: user.id, title: "Neural Network Synthesis", img: "https://images.unsplash.com/photo-1677442136019-21780ecad995?auto=format&fit=crop&q=80&w=800" }
          ];
          const { data: savedClasses, error: saveError } = await supabase
            .from('resoclasses')
            .insert(initialClasses)
            .select();
          
          if (saveError) throw saveError;
          if (savedClasses) setResoclasses(savedClasses);
        }

        // 2. Fetch Graph Data from FastAPI
        const graphResponse = await fetch('http://localhost:8000/graph', {
          headers: {
            'Authorization': `Bearer ${token}`
          }
        });
        if (graphResponse.ok) {
          const gData = await graphResponse.json();
          setGraphData(gData);
        }
      } catch (err) {
        console.error("Failed to load Teacher Dashboard data:", err);
      } finally {
        setLoading(false);
      }
    }

    fetchData();

    // Parallax effect
    const bg = document.querySelector('.bg-fixed-image') as HTMLElement;
    const handleMouseMove = (e: MouseEvent) => {
      const moveX = (e.clientX - window.innerWidth / 2) * 0.003;
      const moveY = (e.clientY - window.innerHeight / 2) * 0.003;
      if (bg) bg.style.transform = `translate(${moveX}px, ${moveY}px)`;
    };
    document.addEventListener('mousemove', handleMouseMove);
    return () => document.removeEventListener('mousemove', handleMouseMove);
  }, [user, token]);

  const toggleMenu = (e: React.MouseEvent, id: number) => {
    e.stopPropagation();
    setActiveMenu(activeMenu === id ? null : id);
  };

  const deleteClass = async (id: number) => {
    try {
      const { error } = await supabase
        .from('resoclasses')
        .delete()
        .eq('id', id);
      
      if (error) throw error;
      
      setResoclasses(resoclasses.filter(c => c.id !== id));
      setActiveMenu(null);
    } catch (err) {
      console.error("Failed to delete ResoClass:", err);
      alert("Failed to delete ResoClass.");
    }
  };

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
              <Link className="flex items-center gap-3 px-4 py-3 text-primary bg-primary/10 rounded-xl transition-all duration-200 border border-primary/20" href="/teacher">
                <span className="material-symbols-outlined text-[20px]">dashboard</span>
                <span className="text-xs font-bold uppercase tracking-widest">Command Center</span>
              </Link>
              <Link className="flex items-center gap-3 px-4 py-3 text-on-surface/60 hover:text-white hover:bg-white/5 rounded-xl transition-all duration-200" href="/teacher/resoclasses">
                <span className="material-symbols-outlined text-[20px]">school</span>
                <span className="text-xs font-bold uppercase tracking-widest">Managed Classes</span>
              </Link>
              <Link className="flex items-center gap-3 px-4 py-3 text-on-surface/60 hover:text-white hover:bg-white/5 rounded-xl transition-all duration-200" href="/teacher/upload">
                <span className="material-symbols-outlined text-[20px]">upload_file</span>
                <span className="text-xs font-bold uppercase tracking-widest">Upload Materials</span>
              </Link>
              <Link className="flex items-center gap-3 px-4 py-3 text-on-surface/60 hover:text-white hover:bg-white/5 rounded-xl transition-all duration-200" href="/teacher/statistics">
                <span className="material-symbols-outlined text-[20px]">monitoring</span>
                <span className="text-xs font-bold uppercase tracking-widest">Analytics</span>
              </Link>
              <Link className="flex items-center gap-3 px-4 py-3 rounded-xl transition-all duration-200 text-on-surface/60 hover:text-white hover:bg-white/5" href="/teacher/neural-map">
                <span className="material-symbols-outlined text-[20px]">hub</span>
                <span className="text-xs font-bold uppercase tracking-widest">Neural Maps</span>
              </Link>
            </nav>

            {/* AI Insights Panel */}
            <div className="mx-6 mb-8 bg-primary/5 rounded-2xl p-5 border border-primary/10">
              <div className="flex items-center justify-between mb-4">
                <h3 className="text-[10px] font-black uppercase tracking-widest text-primary">Neural Insights</h3>
                <span className="flex h-2 w-2 rounded-full bg-orange-500 animate-pulse"></span>
              </div>
              <div className="space-y-3">
                <div className="p-2 bg-black/20 rounded-lg border border-orange-500/20">
                  <p className="text-[10px] leading-tight text-white/60">
                    <span className="text-orange-400 font-bold">Low Resonance:</span> 4 students stuck on Node 4A.
                  </p>
                </div>
              </div>
            </div>

            {/* Sidebar Profile */}
            <div className="px-6 pb-8">
              <div className="glass-panel p-4 rounded-xl border-white/10 flex items-center gap-4 hover:bg-white/5 transition-all duration-300 cursor-pointer group">
                <div className="w-10 h-10 rounded-full bg-primary/10 flex items-center justify-center border border-primary/20">
                  <span className="material-symbols-outlined text-primary text-xl">account_circle</span>
                </div>
                <div className="flex flex-col min-w-0">
                  <span className="text-[11px] font-black text-white uppercase tracking-wider truncate">Dr. Aris Thorne</span>
                  <span className="text-[9px] text-primary font-bold uppercase tracking-widest opacity-70">Faculty Moderator</span>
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
            <div className="flex items-center px-8 md:px-16 py-6 max-w-[1920px] mx-auto w-full justify-between">
              <div className="flex items-center gap-6">
                <div className="flex items-center gap-2">
                  <span className="material-symbols-outlined text-primary text-lg animate-pulse">sensors</span>
                  <span className="text-[10px] font-black tracking-[0.3em] text-white uppercase">Class Pulse: Active</span>
                </div>
                <div className="h-4 w-px bg-white/10"></div>
                <div className="flex items-center gap-4">
                   <div className="flex flex-col">
                      <span className="text-[9px] font-black text-white/40 uppercase tracking-widest">Resonance</span>
                      <span className="text-xs font-bold text-primary">84.2%</span>
                   </div>
                </div>
              </div>
              <div className="flex items-center gap-6">
                <div className="flex bg-black/40 rounded-xl p-1 border border-white/5">
                  <button 
                    onClick={() => setHeatmapEnabled(true)}
                    className={`px-4 py-1.5 text-[9px] font-black uppercase tracking-widest rounded-lg transition-all ${heatmapEnabled ? 'bg-primary text-on-primary' : 'text-white/40 hover:text-white'}`}
                  >
                    Heatmap
                  </button>
                  <button 
                    onClick={() => setHeatmapEnabled(false)}
                    className={`px-4 py-1.5 text-[9px] font-black uppercase tracking-widest rounded-lg transition-all ${!heatmapEnabled ? 'bg-primary text-on-primary' : 'text-white/40 hover:text-white'}`}
                  >
                    Nodes
                  </button>
                </div>
                <UserDropdown />
              </div>
            </div>
          </header>

          {/* 3D Visualizer Context */}
          <div className="flex-1 relative bg-black/20">
             <div className="absolute inset-0 z-0">
               <ForceGraph3D
                  graphData={graphData}
                  nodeLabel="label"
                  nodeAutoColorBy="group"
                  backgroundColor="rgba(0,0,0,0)"
                  linkColor={() => 'rgba(76, 174, 84, 0.2)'}
                  nodeVal={(node: any) => node.val}
                />
             </div>

             {/* HUD Overlays */}
             <div className="relative z-10 p-12 h-full flex flex-col pointer-events-none">
                <div className="max-w-[400px] pointer-events-auto">
                   <h1 className="text-6xl font-headline font-extralight tracking-tighter text-white mb-6">
                      Command <span className="text-primary font-bold">Center</span>
                   </h1>
                   <p className="text-on-surface-variant text-lg font-light tracking-wide opacity-80 mb-12">
                      Monitoring real-time neural resonance across all active intelligence clusters.
                   </p>

                   <div className="flex gap-3 mb-12">
                      <div className="flex-1 flex items-center gap-3 bg-black/60 backdrop-blur-xl border border-white/10 rounded-2xl px-6 h-14 shadow-2xl">
                        <span className="material-symbols-outlined text-primary">search</span>
                        <input className="bg-transparent border-none focus:ring-0 text-xs w-full placeholder:text-white/20 outline-none text-white font-bold uppercase tracking-widest" placeholder="LOCATE NODE OR STUDENT..." type="text"/>
                      </div>
                   </div>
                </div>

                <div className="mt-auto flex justify-between items-end">
                   <div className="glass-panel p-6 rounded-3xl border-white/10 bg-black/40 backdrop-blur-2xl pointer-events-auto max-w-sm">
                      <h3 className="text-[10px] font-black uppercase tracking-[0.3em] text-primary mb-4">Class Performance</h3>
                      <div className="space-y-4">
                         <div className="flex justify-between items-end">
                            <span className="text-xs font-bold text-white/60">Focus Depth</span>
                            <span className="text-2xl font-black text-white tracking-tighter">A-</span>
                         </div>
                         <div className="w-full h-1 bg-white/5 rounded-full overflow-hidden">
                            <div className="h-full bg-primary w-[85%]"></div>
                         </div>
                      </div>
                   </div>

                   <div className="flex gap-3 pointer-events-auto">
                      <button className="flex items-center gap-3 px-8 py-4 bg-primary hover:bg-primary-dim text-on-primary rounded-2xl font-black uppercase tracking-[0.2em] text-[10px] shadow-2xl transition-all hover:-translate-y-1">
                        <span className="material-symbols-outlined text-lg">campaign</span>
                        Broadcast Concept
                      </button>
                      <button className="flex items-center gap-3 px-8 py-4 bg-white/5 border border-white/10 text-white rounded-2xl font-black uppercase tracking-[0.2em] text-[10px] backdrop-blur-xl transition-all hover:bg-white/10">
                        <span className="material-symbols-outlined text-lg text-primary">center_focus_strong</span>
                        Sync Class
                      </button>
                   </div>
                </div>
             </div>
          </div>
        </main>
      </div>

      {/* Global Status Bar */}
      <div className="fixed bottom-8 left-1/2 -translate-x-1/2 glass-panel border-white/10 px-10 py-3.5 rounded-2xl flex items-center gap-8 z-40 bg-black/40">
        <div className="flex items-center gap-3">
          <div className="w-2.5 h-2.5 rounded-full bg-primary shadow-[0_0_10px_#4CAE54] animate-pulse"></div>
          <span className="text-[11px] uppercase tracking-[0.25em] font-black text-primary">Engine Online</span>
        </div>
        <div className="h-5 w-px bg-white/10"></div>
        <div className="flex items-center gap-6">
          <span className="text-[10px] uppercase tracking-[0.15em] text-white/50 font-bold">Active Connections: 142</span>
          <span className="text-[10px] uppercase tracking-[0.15em] text-white/50 font-bold">Latency: 0.1ms</span>
        </div>
      </div>
    </div>
  );
}
