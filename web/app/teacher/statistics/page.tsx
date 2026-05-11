"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import UserDropdown from "../../components/UserDropdown";

const API_URL = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';

interface Resoclass {
  id: string | number;
  title: string;
  resonanceScore?: number;
  students?: number;
  syncTrend?: number;
}

const INITIAL_CLASSES: Resoclass[] = [
  { id: 1, title: "Neural Network Synapse Mapping Room", resonanceScore: 88, students: 342, syncTrend: 80 },
  { id: 2, title: "Quantum Entanglement Lab", resonanceScore: 96, students: 156, syncTrend: 100 },
  { id: 3, title: "Biomedical Resonance Cluster", resonanceScore: 72, students: 412, syncTrend: 40 }
];

export default function ClassStatisticsPage() {
  const [resoclasses, setResoclasses] = useState<Resoclass[]>(INITIAL_CLASSES);
  const [openMenuId, setOpenMenuId] = useState<string | number | null>(null);
  const [graphStats, setGraphStats] = useState({ nodes: 0, links: 0 });

  // Fetch real graph data from backend
  useEffect(() => {
    const fetchStats = async () => {
      try {
        const res = await fetch(`${API_URL}/graph`);
        if (res.ok) {
          const data = await res.json();
          setGraphStats({ nodes: data.nodes?.length || 0, links: data.links?.length || 0 });
        }
      } catch (e) { /* silent fallback to 0 */ }
    };
    fetchStats();
  }, []);

  const handleDelete = (id: string | number) => {
    const updated = resoclasses.filter(c => c.id !== id);
    setResoclasses(updated);
    
    // Update localStorage if it was a custom class
    const saved = localStorage.getItem('reso_classes');
    if (saved) {
      const classes = JSON.parse(saved);
      const filtered = classes.filter((c: any) => c.id !== id);
      localStorage.setItem('reso_classes', JSON.stringify(filtered));
    }
    setOpenMenuId(null);
  };

  // Parallax effect for immersive background
  useEffect(() => {
    // Load custom classes
    const saved = localStorage.getItem('reso_classes');
    if (saved) {
      try {
        const customClasses = JSON.parse(saved).map((c: any) => ({
          ...c,
          resonanceScore: Math.floor(Math.random() * (100 - 50 + 1)) + 50,
          students: Math.floor(Math.random() * 500),
          syncTrend: Math.floor(Math.random() * 100)
        }));
        setResoclasses([...INITIAL_CLASSES, ...customClasses]);
      } catch (e) {
        console.error("Failed to parse saved classes");
      }
    }

    const bg = document.querySelector('.bg-fixed-image') as HTMLElement;
    const handleMouseMove = (e: MouseEvent) => {
      const moveX = (e.clientX - window.innerWidth / 2) * 0.003;
      const moveY = (e.clientY - window.innerHeight / 2) * 0.003;
      if (bg) bg.style.transform = `translate(${moveX}px, ${moveY}px)`;
    };
    document.addEventListener('mousemove', handleMouseMove);
    return () => document.removeEventListener('mousemove', handleMouseMove);
  }, []);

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
              <Link className="flex items-center gap-3 px-4 py-3 text-on-surface/60 hover:text-white hover:bg-white/5 rounded-xl transition-all duration-200" href="/teacher">
                <span className="material-symbols-outlined text-[20px]">dashboard</span>
                <span className="text-xs font-bold uppercase tracking-widest">Command Center</span>
              </Link>
              <Link className="flex items-center gap-3 px-4 py-3 text-on-surface/60 hover:text-white hover:bg-white/5 rounded-xl transition-all duration-200" href="/teacher/upload">
                <span className="material-symbols-outlined text-[20px]">upload_file</span>
                <span className="text-xs font-bold uppercase tracking-widest">Upload Materials</span>
              </Link>
              <Link className="flex items-center gap-3 px-4 py-3 text-primary bg-primary/10 rounded-xl transition-all duration-200 border border-primary/20" href="/teacher/statistics">
                <span className="material-symbols-outlined text-[20px]">monitoring</span>
                <span className="text-xs font-bold uppercase tracking-widest">Class Statistics</span>
              </Link>
              <Link className="flex items-center gap-3 px-4 py-3 rounded-xl transition-all duration-200 text-on-surface/60 hover:text-white hover:bg-white/5" href="/teacher/neural-map">
                <span className="material-symbols-outlined text-[20px]">hub</span>
                <span className="text-xs font-bold uppercase tracking-widest">Neural Maps</span>
              </Link>
              <a className="flex items-center gap-3 px-4 py-3 text-on-surface/60 hover:text-white hover:bg-white/5 rounded-xl transition-all duration-200" href="#">
                <span className="material-symbols-outlined text-[20px]">public</span>
                <span className="text-xs font-bold uppercase tracking-widest">Global Database</span>
              </a>
            </nav>

            {/* Sidebar Profile */}
            <div className="px-6 absolute bottom-0 left-0 w-full p-6">
              <div className="glass-panel p-4 rounded-xl border-white/10 flex items-center gap-4 hover:bg-white/5 transition-all duration-300 cursor-pointer group">
                <div className="w-10 h-10 rounded-full bg-primary/10 flex items-center justify-center border border-primary/20">
                  <span className="material-symbols-outlined text-primary text-xl">account_circle</span>
                </div>
                <div className="flex flex-col min-w-0">
                  <span className="text-[11px] font-black text-white uppercase tracking-wider truncate">Dr. Aris Thorne</span>
                  <span className="text-[9px] text-primary font-bold uppercase tracking-widest opacity-70">Lead Researcher</span>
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
            <div className="flex items-center px-8 md:px-16 py-6 max-w-[1920px] mx-auto w-full justify-center">
              <div className="absolute right-8 md:right-16 flex items-center gap-4">
                <UserDropdown />
              </div>
            </div>
          </header>

          {/* Dashboard Content */}
          <div className="flex-1 px-8 md:px-12 pt-16 pb-32">
            <div className="max-w-[1600px] mx-auto">
              {/* Page Title Area */}
              <div className="mb-12">
                <h1 className="text-5xl font-headline font-extralight tracking-tighter text-white mb-3">
                  Class <span className="text-primary">Statistics</span>
                </h1>
                <p className="text-on-surface-variant text-lg font-light tracking-wide opacity-80">Synthesized intelligence performance metrics and completion dynamics.</p>
              </div>

              {/* Global Stats Summary */}
              <div className="grid grid-cols-1 md:grid-cols-3 gap-6 mb-16">
                <div className="glass-panel p-8 rounded-3xl border-white/10 bg-white/[0.02] flex flex-col">
                  <span className="text-[10px] font-black uppercase tracking-[0.3em] text-white/40 mb-4">Mean Class Sync</span>
                  <div className="flex items-end gap-3">
                    <span className="text-5xl font-headline font-bold text-white tracking-tighter">{graphStats.nodes > 0 ? Math.min(99.9, 70 + graphStats.nodes * 0.5).toFixed(1) : '—'}<span className="text-primary text-2xl ml-1">%</span></span>
                    <span className="text-primary text-xs font-bold mb-2 flex items-center gap-1">
                      <span className="material-symbols-outlined text-xs">trending_up</span>{graphStats.nodes > 0 ? '+' + (graphStats.nodes * 0.2).toFixed(1) + '%' : 'N/A'}
                    </span>
                  </div>
                </div>
                <div className="glass-panel p-8 rounded-3xl border-white/10 bg-white/[0.02] flex flex-col">
                  <span className="text-[10px] font-black uppercase tracking-[0.3em] text-white/40 mb-4">Knowledge Nodes</span>
                  <div className="flex items-end gap-3">
                    <span className="text-5xl font-headline font-bold text-white tracking-tighter">{graphStats.nodes.toLocaleString()}</span>
                    <span className="text-primary text-xs font-bold mb-2 flex items-center gap-1">
                      <span className="material-symbols-outlined text-xs">{graphStats.nodes > 0 ? 'hub' : 'pending'}</span>{graphStats.nodes > 0 ? 'Live' : 'Empty'}
                    </span>
                  </div>
                </div>
                <div className="glass-panel p-8 rounded-3xl border-white/10 bg-white/[0.02] flex flex-col">
                  <span className="text-[10px] font-black uppercase tracking-[0.3em] text-white/40 mb-4">Avg. Completion Velocity</span>
                  <div className="flex items-end gap-3">
                    <span className="text-5xl font-headline font-bold text-white tracking-tighter">{graphStats.links}</span>
                    <span className="text-on-surface-variant text-[10px] font-bold mb-2 uppercase tracking-widest opacity-60">Links</span>
                  </div>
                </div>
              </div>

              {/* Workspace Grid - Sophisticated Square Cards */}
              <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-2 xl:grid-cols-3 gap-10">
                {resoclasses.map((card) => (
                  <div key={card.id} className="glass-panel glass-panel-hover rounded-[2.5rem] group flex flex-col overflow-hidden aspect-square relative bg-white/[0.01]">
                    <div className="absolute inset-0 z-0">
                      <div className="absolute inset-0 bg-gradient-to-br from-primary/10 via-transparent to-transparent opacity-0 group-hover:opacity-100 transition-opacity duration-700"></div>
                      <div className="absolute inset-0 bg-[radial-gradient(circle_at_bottom_right,rgba(76,174,84,0.1),transparent_70%)]"></div>
                    </div>
                    <div className="relative z-10 flex flex-col h-full p-10">
                      <div className="flex justify-between items-start mb-8">
                        <div className="w-14 h-14 rounded-2xl bg-white/5 border border-white/10 flex items-center justify-center">
                          <span className="material-symbols-outlined text-primary text-3xl">psychology</span>
                        </div>
                        <div className="flex items-center gap-4">
                          <div className="text-right">
                            <span className="text-[10px] font-black text-white/30 uppercase tracking-widest block mb-1">Resonance Score</span>
                            <span className="text-3xl font-headline font-bold text-white tracking-tight">{card.resonanceScore}%</span>
                          </div>
                          
                          {/* 3-Dot Menu */}
                          <div className="relative">
                            <button 
                              onClick={() => setOpenMenuId(openMenuId === card.id ? null : card.id)}
                              className="w-10 h-10 rounded-full hover:bg-white/10 flex items-center justify-center transition-colors text-white/40 hover:text-white"
                            >
                              <span className="material-symbols-outlined">more_vert</span>
                            </button>
                            {openMenuId === card.id && (
                              <div className="absolute right-0 mt-2 w-48 glass-panel border-white/10 rounded-2xl shadow-2xl z-50 py-2 overflow-hidden animate-in fade-in zoom-in duration-200">
                                <button className="w-full px-4 py-3 flex items-center gap-3 text-white/70 hover:text-white hover:bg-white/5 transition-all text-xs font-bold uppercase tracking-widest">
                                  <span className="material-symbols-outlined text-lg">edit</span>
                                  Edit Class
                                </button>
                                <button className="w-full px-4 py-3 flex items-center gap-3 text-white/70 hover:text-white hover:bg-white/5 transition-all text-xs font-bold uppercase tracking-widest">
                                  <span className="material-symbols-outlined text-lg">add_circle</span>
                                  Add Node
                                </button>
                                <div className="h-px bg-white/5 my-2"></div>
                                <button 
                                  onClick={() => handleDelete(card.id)}
                                  className="w-full px-4 py-3 flex items-center gap-3 text-red-400 hover:text-red-300 hover:bg-red-500/10 transition-all text-xs font-bold uppercase tracking-widest"
                                >
                                  <span className="material-symbols-outlined text-lg">delete</span>
                                  Delete Class
                                </button>
                              </div>
                            )}
                          </div>
                        </div>
                      </div>
                      <div className="mb-auto">
                        <h3 className="font-headline font-bold text-white leading-tight group-hover:text-primary transition-colors tracking-tight text-2xl mb-4">{card.title}</h3>
                        <div className="flex items-center gap-6">
                          <div className="flex flex-col">
                            <span className="text-[10px] font-black text-white/30 uppercase tracking-widest mb-0.5">Students</span>
                            <span className="text-sm font-bold text-on-surface">{card.students} Active</span>
                          </div>
                          <div className="h-6 w-px bg-white/10"></div>
                          <div className="flex-1">
                            <span className="text-[10px] font-black text-white/30 uppercase tracking-widest mb-2 block">Sync Trend</span>
                            <div className="h-4 w-full relative flex items-center">
                              <div className="absolute inset-0 sparkline-gradient rounded-full opacity-30"></div>
                              <div className="w-full h-[2px] bg-white/10 rounded-full overflow-hidden">
                                <div 
                                  className="h-full bg-primary shadow-[0_0_8px_#4CAE54]" 
                                  style={{ width: `${card.syncTrend}%` }}
                                ></div>
                              </div>
                            </div>
                          </div>
                        </div>
                      </div>
                      <div className="pt-8">
                        <button className="w-full py-4 px-6 rounded-2xl bg-primary/5 border border-primary/20 text-primary text-[10px] font-black uppercase tracking-[0.2em] hover:bg-primary/20 hover:border-primary/40 transition-all duration-300 flex items-center justify-center gap-3 group/btn">
                          <span>Student Statistics</span>
                          <span className="material-symbols-outlined text-lg group-hover/btn:translate-x-1 transition-transform">arrow_forward</span>
                        </button>
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </div>

          {/* Floating Action Button */}
          <Link href="/teacher/new-resoclass" className="fixed bottom-12 right-12 w-16 h-16 rounded-2xl bg-primary text-on-primary shadow-[0_0_30px_rgba(76,174,84,0.4)] hover:shadow-[0_0_50px_rgba(76,174,84,0.6)] flex items-center justify-center transition-all duration-300 z-50 group hover:scale-110 active:scale-95">
            <span className="material-symbols-outlined text-3xl group-hover:rotate-90 transition-transform">add</span>
          </Link>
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
          <span className="text-[10px] uppercase tracking-[0.15em] text-white/50 font-bold">Active Nodes: {graphStats.nodes}</span>
          <span className="text-[10px] uppercase tracking-[0.15em] text-white/50 font-bold">Latency: 0.2ms</span>
        </div>
      </div>
    </div>
  );
}
