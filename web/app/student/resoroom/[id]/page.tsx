"use client";

import React, { useEffect, useState, useRef, use } from 'react';
import Link from 'next/link';
import UserDropdown from '../../../components/UserDropdown';

interface Source {
  id: string;
  name: string;
  type: 'pdf' | 'json' | 'video' | 'other';
  progress: number;
}

const INITIAL_SOURCES: Source[] = [
  { id: '1', name: 'Neural_Mapping_v4.pdf', type: 'pdf', progress: 100 },
  { id: '2', name: 'Coherence_Matrices.json', type: 'json', progress: 75 },
  { id: '3', name: 'Synapse_Collision.mp4', type: 'video', progress: 50 },
];

export default function ResoroomDetailPage({ params }: { params: Promise<{ id: string }> }) {
  const resolvedParams = use(params);
  const id = resolvedParams.id;
  const [sources, setSources] = useState<Source[]>(INITIAL_SOURCES);
  const [roomTitle, setRoomTitle] = useState("Research Core");
  const [isExpanded, setIsExpanded] = useState(false);
  const [leftCollapsed, setLeftCollapsed] = useState(false);
  const [rightCollapsed, setRightCollapsed] = useState(false);
  const fileInputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    // Load room title
    const saved = localStorage.getItem('reso_rooms');
    const initialRooms = [
      { id: "1", title: "Neural Network Synapse Mapping" },
      { id: "2", title: "Quantum Entanglement Study" },
      { id: "3", title: "Biomedical Resonance" }
    ];

    let foundTitle = "";
    const matchedInitial = initialRooms.find(r => r.id === id);
    if (matchedInitial) {
      foundTitle = matchedInitial.title;
    } else if (saved) {
      try {
        const customRooms = JSON.parse(saved);
        const matchedCustom = customRooms.find((r: any) => String(r.id) === id);
        if (matchedCustom) foundTitle = matchedCustom.title;
      } catch (e) {}
    }
    if (foundTitle) setRoomTitle(foundTitle);

    // Parallax background effect
    const bg = document.querySelector('.bg-fixed-image') as HTMLElement;
    const handleMouseMove = (e: MouseEvent) => {
      const moveX = (e.clientX - window.innerWidth / 2) * 0.003;
      const moveY = (e.clientY - window.innerHeight / 2) * 0.003;
      if (bg) bg.style.transform = `translate(${moveX}px, ${moveY}px)`;
    };
    document.addEventListener('mousemove', handleMouseMove);
    return () => document.removeEventListener('mousemove', handleMouseMove);
  }, [id]);

  const handleAddSourceClick = () => {
    fileInputRef.current?.click();
  };

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (file) {
      const extension = file.name.split('.').pop()?.toLowerCase();
      let type: Source['type'] = 'other';
      if (extension === 'pdf') type = 'pdf';
      else if (extension === 'json') type = 'json';
      else if (['mp4', 'mov', 'avi'].includes(extension || '')) type = 'video';

      const newSource: Source = {
        id: Math.random().toString(36).substr(2, 9),
        name: file.name,
        type,
        progress: 0
      };

      setSources(prev => [...prev, newSource]);

      let p = 0;
      const interval = setInterval(() => {
        p += 10;
        setSources(prev => prev.map(s => s.id === newSource.id ? { ...s, progress: p } : s));
        if (p >= 100) clearInterval(interval);
      }, 200);
    }
  };

  const getIcon = (type: Source['type']) => {
    switch (type) {
      case 'pdf': return <span className="material-symbols-outlined text-primary text-lg">picture_as_pdf</span>;
      case 'json': return <span className="material-symbols-outlined text-[#8dedec] text-lg">data_object</span>;
      case 'video': return <span className="material-symbols-outlined text-[#ff7351] text-lg">video_library</span>;
      default: return <span className="material-symbols-outlined text-on-surface/50 text-lg">description</span>;
    }
  };

  return (
    <div className="bg-surface text-on-surface selection:bg-primary/30 selection:text-primary min-h-screen font-manrope overflow-hidden h-screen flex flex-col">
      <input type="file" ref={fileInputRef} className="hidden" onChange={handleFileChange} />
      
      {/* Background Layers */}
      <div className="fixed inset-0 bg-fixed-image -z-20"></div>
      <div className="fixed inset-0 bg-[radial-gradient(circle_at_50%_50%,rgba(76,174,84,0.1),transparent_70%)] pointer-events-none -z-10 animate-pulse-slow"></div>

      <header className="sticky top-0 w-full z-50 header-glass">
        <div className="flex items-center px-8 md:px-16 py-6 max-w-[1920px] mx-auto w-full justify-between">
          <div className="flex items-center gap-4">
            <Link href="/student" className="flex items-center gap-4 group cursor-pointer mr-8">
              <div className="w-10 h-10 rounded-xl bg-primary/10 flex items-center justify-center border border-primary/20 shadow-[0_0_15px_rgba(76,174,84,0.2)]">
                <span className="material-symbols-outlined text-primary text-2xl animate-float">blur_on</span>
              </div>
              <span className="text-[10px] font-black tracking-[0.4em] text-white font-headline leading-tight uppercase">RESONANCE ENGINE</span>
            </Link>
            <Link href="/student" className="flex items-center gap-2 group text-on-surface/50 hover:text-primary transition-colors">
              <span className="material-symbols-outlined text-sm group-hover:-translate-x-1 transition-transform">arrow_back</span>
              <span className="text-[10px] font-bold uppercase tracking-widest">Dashboard</span>
            </Link>
          </div>
          <UserDropdown />
        </div>
      </header>

      <div className="flex-1 flex p-6 gap-6 overflow-hidden min-h-0">
        {/* Left Pane: Research Core (Collapsible) */}
        <aside className={`glass-panel rounded-3xl flex flex-col overflow-hidden border-white/5 transition-all duration-700 ease-in-out relative ${leftCollapsed ? 'w-20' : 'w-80'}`}>
          <div className={`flex items-center justify-between p-6 border-b border-white/5 ${leftCollapsed ? 'flex-col gap-4' : ''}`}>
            {!leftCollapsed && <h2 className="text-xs font-bold uppercase tracking-widest text-white/40">Research Core</h2>}
            <button 
              onClick={() => setLeftCollapsed(!leftCollapsed)}
              className="size-8 rounded-lg bg-white/5 flex items-center justify-center hover:bg-primary transition-all group/btn"
            >
              <span className={`material-symbols-outlined text-white/40 group-hover/btn:text-white transition-transform duration-500 ${leftCollapsed ? 'rotate-180' : ''}`}>
                {leftCollapsed ? 'chevron_right' : 'chevron_left'}
              </span>
            </button>
          </div>
          
          <div className={`flex-1 overflow-y-auto p-4 space-y-3 custom-scrollbar transition-opacity duration-300 ${leftCollapsed ? 'opacity-0 pointer-events-none' : 'opacity-100'}`}>
            {sources.map(source => (
              <div key={source.id} className="group p-4 rounded-2xl bg-white/5 border border-white/5 hover:border-primary/30 transition-all cursor-pointer">
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-3">
                    {getIcon(source.type)}
                    <span className="text-white/80 truncate font-medium text-sm">{source.name}</span>
                  </div>
                  {source.progress < 100 && (
                    <span className="text-[9px] font-bold text-primary animate-pulse">{source.progress}%</span>
                  )}
                </div>
              </div>
            ))}
            <button 
              onClick={handleAddSourceClick}
              className="w-full py-4 rounded-2xl border border-dashed border-white/10 text-white/30 hover:text-primary hover:border-primary/40 transition-all flex items-center justify-center gap-2 text-sm mt-4 group"
            >
              <span className="material-symbols-outlined text-sm group-hover:rotate-90 transition-transform">add</span>
              Add Source
            </button>
          </div>

          {leftCollapsed && (
            <div className="absolute inset-0 top-20 flex flex-col items-center pt-8 pointer-events-none opacity-20">
              <span className="material-symbols-outlined text-3xl mb-8">science</span>
              <div className="[writing-mode:vertical-lr] rotate-180 text-[10px] font-black uppercase tracking-[0.5em] text-white/40 whitespace-nowrap">RESEARCH CORE</div>
            </div>
          )}
        </aside>

        {/* Center Pane: AI Assistant */}
        <main className="flex-1 glass-panel rounded-3xl flex flex-col relative overflow-hidden border-white/5">
          <div className="p-8 border-b border-white/5 bg-white/[0.02] backdrop-blur-md sticky top-0 z-10">
            <span className="text-primary text-[10px] font-bold tracking-[0.3em] uppercase opacity-70">Investigation Node</span>
            <h1 className="text-4xl font-headline font-light tracking-tight text-white mt-1">
              {roomTitle.split(' ').slice(0, -1).join(' ')} <span className="text-primary font-bold">{roomTitle.split(' ').slice(-1)}</span>
            </h1>
          </div>
          
          <div className="flex-1 overflow-y-auto p-12 space-y-12 custom-scrollbar">
            <div className="max-w-3xl mx-auto">
              <div className="space-y-8 animate-in fade-in slide-in-from-bottom-4 duration-700">
                <div className="flex gap-6">
                  <div className="w-10 h-10 rounded-full bg-primary/20 flex items-center justify-center flex-shrink-0 border border-primary/30">
                    <span className="material-symbols-outlined text-primary text-xl">psychology</span>
                  </div>
                  <div className="space-y-6">
                    <p className="text-lg leading-relaxed text-white/80 font-light font-headline">
                      Synthesis active for <span className="text-primary font-bold">{roomTitle}</span>. Detecting cross-layer resonance patterns in the synaptic boundaries.
                    </p>
                    <div className="glass-panel bg-black/30 rounded-2xl p-6 border-l-4 border-l-primary/50">
                      <h4 className="text-xs font-bold uppercase tracking-widest text-primary mb-3">Neural Summary</h4>
                      <p className="text-white/60 text-sm leading-relaxed">
                        Quantum interference patterns are emerging in high-load coherence operations. Suggesting immediate recalibration of the stability model.
                      </p>
                    </div>
                  </div>
                </div>
              </div>
            </div>
          </div>

          <div className="p-6 border-t border-white/5 bg-white/[0.02]">
            <div className="max-w-3xl mx-auto relative">
              <input 
                className="w-full bg-white/5 border border-white/10 rounded-full py-4 px-6 pr-14 text-sm focus:outline-none focus:border-primary/40 placeholder:text-white/20 transition-all text-white outline-none" 
                placeholder="Inquire about your findings..." 
                type="text"
              />
              <button className="absolute right-2 top-2 w-10 h-10 bg-primary rounded-full flex items-center justify-center text-on-primary hover:scale-105 active:scale-95 transition-all shadow-lg shadow-primary/20">
                <span className="material-symbols-outlined text-sm">arrow_upward</span>
              </button>
            </div>
          </div>
        </main>

        {/* Right Pane: Insights (Collapsible) */}
        <aside className={`glass-panel rounded-3xl flex flex-col overflow-hidden border-white/5 transition-all duration-700 ease-in-out relative ${rightCollapsed ? 'w-20' : 'w-96'}`}>
          <div className={`flex items-center justify-between p-6 border-b border-white/5 ${rightCollapsed ? 'flex-col gap-4' : ''}`}>
            <button 
              onClick={() => setRightCollapsed(!rightCollapsed)}
              className="size-8 rounded-lg bg-white/5 flex items-center justify-center hover:bg-primary transition-all group/btn"
            >
              <span className={`material-symbols-outlined text-white/40 group-hover/btn:text-white transition-transform duration-500 ${rightCollapsed ? '' : 'rotate-180'}`}>
                {rightCollapsed ? 'chevron_left' : 'chevron_right'}
              </span>
            </button>
            {!rightCollapsed && <h2 className="text-xs font-bold uppercase tracking-widest text-white/40">Neural Studio</h2>}
            {!rightCollapsed && <span className="material-symbols-outlined text-primary/70 scale-90">auto_awesome</span>}
          </div>

          <div className={`flex-1 overflow-y-auto p-6 space-y-6 custom-scrollbar transition-opacity duration-300 ${rightCollapsed ? 'opacity-0 pointer-events-none' : 'opacity-100'}`}>
            <div className="glass-panel bg-primary/5 rounded-2xl p-5 border border-primary/20">
              <h4 className="text-sm font-bold mb-1 text-white">Validation Quiz</h4>
              <p className="text-xs text-white/40 mb-4">Stability V1 parameters test.</p>
              <button className="w-full py-2 bg-primary text-on-primary rounded-lg text-[10px] font-bold uppercase tracking-widest hover:brightness-110 transition-all">Resume</button>
            </div>
            
            {/* Collapsible Section Inside Panel */}
            <div className="glass-panel bg-white/5 rounded-2xl border border-white/10 overflow-hidden transition-all duration-500">
              <button 
                onClick={() => setIsExpanded(!isExpanded)}
                className="w-full p-5 flex items-center justify-between group/collapse"
              >
                <h4 className="text-sm font-bold text-white flex items-center gap-2">
                  <span className="material-symbols-outlined text-primary text-sm">analytics</span>
                  Advanced Metrics
                </h4>
                <span className={`material-symbols-outlined text-white/30 transition-transform duration-500 ${isExpanded ? 'rotate-180' : ''}`}>expand_more</span>
              </button>
              <div className={`overflow-hidden transition-all duration-700 ease-in-out ${isExpanded ? 'max-h-96 opacity-100' : 'max-h-0 opacity-0'}`}>
                <div className="p-5 pt-0 space-y-4">
                  <div className="space-y-2">
                    <div className="flex justify-between text-[10px] font-bold uppercase tracking-widest text-white/40">
                      <span>Sync Stability</span>
                      <span className="text-primary">98.2%</span>
                    </div>
                    <div className="h-1 bg-white/5 rounded-full overflow-hidden">
                      <div className="h-full bg-primary/40 w-[98%] shadow-[0_0_8px_#4CAE54]"></div>
                    </div>
                  </div>
                </div>
              </div>
            </div>

            <div className="glass-panel bg-white/5 rounded-2xl p-5 border border-white/10">
              <h4 className="text-sm font-bold mb-4 text-white">Distillations</h4>
              <ul className="space-y-3">
                <li className="text-[11px] flex gap-2 text-white/50">
                  <span className="text-primary">•</span> Non-linear synaptic decay detected.
                </li>
              </ul>
            </div>
          </div>

          {rightCollapsed && (
            <div className="absolute inset-0 top-20 flex flex-col items-center pt-8 pointer-events-none opacity-20">
              <span className="material-symbols-outlined text-3xl mb-8">auto_awesome</span>
              <div className="[writing-mode:vertical-lr] text-[10px] font-black uppercase tracking-[0.5em] text-white/40 whitespace-nowrap">NEURAL STUDIO</div>
            </div>
          )}

          {/* Padding for fixed button area if not collapsed */}
          {!rightCollapsed && <div className="h-24"></div>}
        </aside>
      </div>

      {/* Fixed Floating Action Button - Generate 3D Graph */}
      <div className="fixed bottom-12 right-12 z-50">
        <button className="group relative flex items-center gap-4 bg-primary text-on-primary px-10 py-5 rounded-2xl font-black shadow-2xl hover:shadow-primary/40 transition-all hover:scale-[1.05] active:scale-95 neon-primary-glow overflow-hidden">
          <div className="absolute inset-0 bg-gradient-to-r from-primary via-white/20 to-primary opacity-0 group-hover:opacity-100 transition-opacity duration-500"></div>
          <span className="material-symbols-outlined text-2xl relative z-10 group-hover:rotate-180 transition-transform duration-700">schema</span>
          <div className="flex flex-col items-start relative z-10">
            <span className="text-[9px] font-black uppercase tracking-[0.3em] opacity-70 mb-0.5 leading-none">Initialize Visualization</span>
            <span className="text-sm font-black uppercase tracking-widest leading-none">Generate 3D Graph</span>
          </div>
        </button>
      </div>
    </div>
  );
}
