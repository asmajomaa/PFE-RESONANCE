"use client";

import React, { useEffect } from "react";
import Link from "next/link";
import UserDropdown from "../../components/UserDropdown";

export default function NeuralMapPage() {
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
              <Link className="flex items-center gap-3 px-4 py-3 rounded-xl transition-all duration-200 text-on-surface/60 hover:text-white hover:bg-white/5" href="/teacher/resoclasses">
                <span className="material-symbols-outlined text-[20px]">school</span>
                <span className="text-xs font-bold uppercase tracking-widest">Resoclasses</span>
              </Link>
              <Link className="flex items-center gap-3 px-4 py-3 rounded-xl transition-all duration-200 text-on-surface/60 hover:text-white hover:bg-white/5" href="/teacher/statistics">
                <span className="material-symbols-outlined text-[20px]">monitoring</span>
                <span className="text-xs font-bold uppercase tracking-widest">Class Statistics</span>
              </Link>
              <Link className="flex items-center gap-3 px-4 py-3 rounded-xl transition-all duration-200 text-primary bg-primary/10 border border-primary/20" href="/teacher/neural-map">
                <span className="material-symbols-outlined text-[20px]">hub</span>
                <span className="text-xs font-bold uppercase tracking-widest">Neural Maps</span>
              </Link>
              <a className="flex items-center gap-3 px-4 py-3 rounded-xl transition-all duration-200 text-on-surface/60 hover:text-white hover:bg-white/5" href="#">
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
                  <p className="text-on-surface-variant text-lg font-light tracking-wide opacity-80">High-fidelity interaction graph — nodes & links with electric pulse visualization</p>
                </div>
                <div className="flex gap-4">
                  <button className="glass-panel px-6 py-3 rounded-xl text-xs font-bold hover:bg-white/10 text-white transition-all border border-white/5">
                    Filter: Calculus
                  </button>
                  <button className="bg-primary text-on-primary px-6 py-3 rounded-xl text-xs font-black uppercase tracking-widest hover:brightness-110 transition-all shadow-lg shadow-primary/20">
                    Export SVG
                  </button>
                </div>
              </div>

              {/* MAIN SVG GRAPH: NODES + LINKS */}
              <div className="glass-panel rounded-[2.5rem] p-4 relative overflow-hidden border-white/10 shadow-3xl bg-black/40 h-[600px]">
                <div className="absolute inset-0 flex items-center justify-center">
                  <svg className="w-full h-full" viewBox="0 0 800 450">
                    {/* ***** ELECTRIC LINKS (connections between nodes) ***** */}
                    <g className="line-electric pulse-neon" fill="none">
                      {/* Central hub "Multivariable Calculus" to surrounding nodes */}
                      <line x1="400" x2="200" y1="225" y2="120"></line>
                      <line x1="400" x2="600" y1="225" y2="120"></line>
                      <line x1="400" x2="300" y1="225" y2="350"></line>
                      <line x1="400" x2="500" y1="225" y2="350"></line>
                    </g>
                    
                    {/* ***** INTERACTIVE NODES (circles + labels) ***** */}
                    <g className="cursor-pointer">
                      {/* CENTRAL NODE: Main concept */}
                      <circle className="node-neon" cx="400" cy="225" fill="#39FF14" r="28"></circle>
                      <circle className="fill-none" cx="400" cy="225" r="45" strokeWidth="1.5" stroke="#39FF14" opacity="0.3"></circle>
                      <text className="text-[12px] font-bold fill-white uppercase tracking-[0.1em]" textAnchor="middle" x="400" y="282">Multivariable Calculus</text>
                      
                      {/* NODE 1: Algebra Foundations */}
                      <circle className="node-neon" cx="200" cy="120" fill="#39FF14" r="18"></circle>
                      <text className="text-[10px] font-bold fill-white/70 uppercase tracking-widest" textAnchor="middle" x="200" y="88">Algebra Foundations</text>
                      
                      {/* NODE 2: Kinematics */}
                      <circle className="node-neon opacity-80" cx="600" cy="120" fill="#39FF14" r="16"></circle>
                      <text className="text-[10px] font-bold fill-white/70 uppercase tracking-widest" textAnchor="middle" x="600" y="87">Kinematics</text>
                      
                      {/* NODE 3: Statics (lower activity, low opacity) */}
                      <circle className="node-neon opacity-40" cx="300" cy="350" fill="#39FF14" r="14"></circle>
                      <text className="text-[10px] font-bold fill-white/30 uppercase tracking-widest" textAnchor="middle" x="300" y="382">Statics</text>
                      
                      {/* NODE 4: Optics (lower activity) */}
                      <circle className="node-neon opacity-40" cx="500" cy="350" fill="#39FF14" r="14"></circle>
                      <text className="text-[10px] font-bold fill-white/30 uppercase tracking-widest" textAnchor="middle" x="500" y="382">Optics</text>
                    </g>
                  </svg>
                </div>
                
                {/* LEGEND: Active Resonance & Data Stream */}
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
              </div>

              {/* Status Footer */}
              <div className="mt-8 flex justify-center gap-10 flex-wrap opacity-50">
                <div className="flex items-center gap-2">
                  <span className="w-2 h-2 rounded-full bg-[#39FF14] shadow-[0_0_5px_#39FF14]"></span>
                  <span className="text-[10px] font-black uppercase tracking-widest">High Resonance</span>
                </div>
                <div className="flex items-center gap-2">
                  <span className="w-2 h-2 rounded-full bg-[#39FF14]/40"></span>
                  <span className="text-[10px] font-black uppercase tracking-widest">Lower Activity</span>
                </div>
                <div className="flex items-center gap-2">
                  <span className="w-6 h-0.5 bg-[#00E5FF] shadow-[0_0_5px_#00E5FF]"></span>
                  <span className="text-[10px] font-black uppercase tracking-widest">Pulse Connection</span>
                </div>
              </div>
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
          <span className="text-[10px] uppercase tracking-[0.15em] text-white/50 font-bold">Nodes Connected: 1,422</span>
          <span className="text-[10px] uppercase tracking-[0.15em] text-white/50 font-bold">Sync: 99.8%</span>
        </div>
      </div>
    </div>
  );
}
