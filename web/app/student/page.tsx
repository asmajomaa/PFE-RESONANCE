'use client';

import React, { useState, useEffect } from 'react';
import ProtectedRoute from '../components/Auth/ProtectedRoute';
import { useAuth } from '../context/AuthContext';
import Link from 'next/link';
import dynamic from 'next/dynamic';

// Dynamic import for 3D graph to avoid SSR issues
const ForceGraph3D = dynamic(() => import('react-force-graph-3d'), { ssr: false });

export default function StudentDashboard() {
  const { user, logout, token } = useAuth();
  const [graphData, setGraphData] = useState({ nodes: [], links: [] });
  const [activeNode, setActiveNode] = useState<any>(null);
  const [insights, setInsights] = useState<any>(null);
  const [activeTab, setActiveTab] = useState('summarize');
  const [isGraphVisible, setIsGraphVisible] = useState(false);

  const API_URL = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';

  useEffect(() => {
    const fetchGraph = async () => {
      try {
        const response = await fetch(`${API_URL}/graph`, {
          headers: { 'Authorization': `Bearer ${token}` }
        });
        if (response.ok) {
          const data = await response.json();
          setGraphData(data);
        }
      } catch (err) {
        console.error('Failed to fetch graph:', err);
      }
    };
    if (token) fetchGraph();
  }, [token, API_URL]);

  const handleNodeClick = async (node: any) => {
    setActiveNode(node);
    try {
      const response = await fetch(`${API_URL}/insights/${node.id}`, {
        headers: { 'Authorization': `Bearer ${token}` }
      });
      if (response.ok) {
        const data = await response.json();
        setInsights(data);
      }
    } catch (err) {
      console.error('Failed to fetch node insights:', err);
    }
  };

  return (
    <ProtectedRoute allowedRoles={['student']}>
      <div className="font-display text-slate-100 min-h-screen flex flex-col overflow-hidden bg-fixed bg-gradient-to-br from-[#020c1b] via-[#0a192f] to-[#062016]">
        {/* Header */}
        <header className="flex items-center justify-between border-b border-white/10 bg-[#0A192F]/40 backdrop-blur-2xl px-8 py-4 z-30">
          <div className="flex items-center gap-12">
            <div className="flex items-center gap-3">
              <div className="size-11 flex items-center justify-center bg-gradient-to-br from-[#4CAF50] via-[#00E5FF] to-[#7C4DFF] rounded-xl shadow-lg shadow-[#4CAF50]/20">
                <span className="material-symbols-outlined text-white text-2xl">lens_blur</span>
              </div>
              <h2 className="gradient-text text-2xl font-black tracking-tighter italic">Resonance</h2>
            </div>
            <nav className="hidden md:flex items-center gap-8">
              <button 
                onClick={() => setIsGraphVisible(false)}
                className={`text-sm font-bold transition-colors ${!isGraphVisible ? 'text-[#4CAF50]' : 'text-slate-400 hover:text-[#4CAF50]'}`}
              >
                Pulse
              </button>
              <button 
                onClick={() => setIsGraphVisible(true)}
                className={`text-sm font-bold transition-colors ${isGraphVisible ? 'text-[#4CAF50]' : 'text-slate-400 hover:text-[#4CAF50]'}`}
              >
                Neural Map
              </button>
            </nav>
          </div>
          <div className="flex items-center gap-6">
            <div className="hidden sm:flex items-center bg-white/5 rounded-2xl px-4 py-2.5 w-80 border border-white/10 focus-within:border-[#4CAF50]/50 focus-within:bg-white/10 transition-all">
              <span className="material-symbols-outlined text-slate-500 text-xl">search</span>
              <input className="bg-transparent border-none focus:ring-0 text-sm w-full placeholder:text-slate-500 font-medium text-white outline-none" placeholder="Search patterns..." type="text"/>
            </div>
            <div className="flex items-center gap-2">
              <button onClick={logout} className="p-2.5 text-slate-400 hover:bg-white/10 rounded-full transition-all">
                <span className="material-symbols-outlined">logout</span>
              </button>
              <div className="bg-center bg-no-repeat aspect-square bg-cover rounded-2xl size-10 ring-2 ring-[#4CAF50]/20 shadow-md">
                <img src="https://ui-avatars.com/api/?name=Resonance+Student&background=4CAF50&color=fff" className="rounded-2xl" alt="avatar" />
              </div>
            </div>
          </div>
        </header>

        <div className="flex flex-1 overflow-hidden">
          {/* Sidebar */}
          <aside className="w-20 lg:w-64 border-r border-white/10 bg-[#0A192F]/20 backdrop-blur-xl flex flex-col py-8 shrink-0">
            <div className="px-5 mb-10 hidden lg:block">
              <div className="p-4 bg-gradient-to-br from-[#4CAF50]/10 to-[#00E5FF]/10 rounded-3xl border border-white/10">
                <p className="text-[10px] font-black text-slate-500 uppercase tracking-widest mb-2">Active Node</p>
                <div className="flex items-center gap-3">
                  <div className="size-10 rounded-xl bg-[#4CAF50]/20 flex items-center justify-center text-[#4CAF50] shrink-0">
                    <span className="material-symbols-outlined font-bold">blur_on</span>
                  </div>
                  <p className="text-sm font-black truncate text-slate-200">
                    {activeNode?.label || 'Select a Node'}
                  </p>
                </div>
              </div>
            </div>
            <nav className="flex-1 px-4 space-y-2">
              <button className="w-full flex items-center justify-center lg:justify-start gap-4 px-4 py-3.5 text-[#4CAF50] bg-[#4CAF50]/10 rounded-2xl transition-all">
                <span className="material-symbols-outlined text-[24px]">grid_view</span>
                <span className="text-sm font-black hidden lg:block">Overview</span>
              </button>
              <Link href="/student/quiz" className="w-full flex items-center justify-center lg:justify-start gap-4 px-4 py-3.5 text-slate-400 hover:bg-white/5 rounded-2xl transition-all group">
                <span className="material-symbols-outlined text-[24px] group-hover:text-[#0df259]">quiz</span>
                <span className="text-sm font-bold hidden lg:block">Resonance Quiz</span>
              </Link>
              <button className="w-full flex items-center justify-center lg:justify-start gap-4 px-4 py-3.5 text-slate-400 hover:bg-white/5 rounded-2xl transition-all group">
                <span className="material-symbols-outlined text-[24px] group-hover:text-[#00E5FF]">import_contacts</span>
                <span className="text-sm font-bold hidden lg:block">Study Lab</span>
              </button>
            </nav>
            <div className="px-5 mt-auto hidden lg:block">
              <div className="p-6 bg-gradient-to-br from-[#4CAF50] via-[#00E5FF] to-[#7C4DFF] rounded-3xl text-white shadow-2xl shadow-[#4CAF50]/20 relative overflow-hidden">
                <p className="text-[10px] font-black opacity-80 mb-1 tracking-widest uppercase">Mastery</p>
                <p className="text-xl font-black mb-4">Level 14</p>
                <div className="w-full bg-black/30 h-3 rounded-full overflow-hidden border border-white/20">
                  <div className="bg-white h-full shadow-[0_0_15px_rgba(255,255,255,0.8)]" style={{ width: '74%' }}></div>
                </div>
              </div>
            </div>
          </aside>

          {/* Main Content Area */}
          <main className="flex-1 flex flex-col min-w-0 relative">
            {isGraphVisible ? (
              <div className="flex-1 relative bg-black/40">
                <ForceGraph3D
                  graphData={graphData}
                  nodeLabel="label"
                  nodeAutoColorBy="group"
                  linkColor={() => 'rgba(255,255,255,0.2)'}
                  nodeVal={(node: any) => node.val}
                />
              </div>
            ) : (
              <div className="flex-1 flex flex-col xl:flex-row overflow-hidden p-8 gap-8">
                {/* Document Viewer */}
                <div className="flex-[1.6] flex flex-col bg-[#0A192F]/40 backdrop-blur-2xl rounded-[2.5rem] border border-white/10 overflow-hidden relative group/viewer">
                  <div className="px-8 py-5 bg-white/5 backdrop-blur-md border-b border-white/10 flex items-center justify-between z-10">
                    <span className="text-[11px] font-black text-slate-500 uppercase tracking-widest">Active Material</span>
                    <div className="flex items-center gap-3 bg-white/5 px-4 py-2 rounded-xl border border-white/10">
                      <span className="text-[11px] font-black px-4 text-slate-200 tracking-widest">MODULE 4.1</span>
                    </div>
                  </div>
                  <div className="flex-1 overflow-y-auto p-12 custom-scrollbar bg-black/20 flex justify-center">
                    <div className="max-w-3xl w-full glass-panel p-16 min-h-[1200px] rounded-sm relative shadow-none">
                      <div className="absolute top-0 left-0 w-full h-1.5 bg-gradient-to-r from-[#4CAF50] via-[#00E5FF] to-[#7C4DFF]"></div>
                      <h1 className="text-5xl font-black mb-12 text-white leading-tight tracking-tight">
                        {insights?.filename ? (insights.filename as string).replace(/\.[^/.]+$/, "") : "Resonance Learning Node"}
                      </h1>
                      <div className="space-y-10 text-slate-300 leading-relaxed text-xl font-light">
                        {insights?.summary ? (
                          <div className="space-y-6">
                            {insights.summary.map((sentence: string, idx: number) => (
                              <p key={idx}>{sentence}</p>
                            ))}
                          </div>
                        ) : (
                          <div className="flex flex-col items-center justify-center h-96 border-2 border-dashed border-white/5 rounded-3xl">
                            <span className="material-symbols-outlined text-6xl text-slate-700 animate-pulse">hub</span>
                            <p className="mt-4 text-slate-500 font-bold uppercase tracking-widest">Select a node from the map to synchronize</p>
                          </div>
                        )}
                      </div>
                    </div>
                  </div>
                </div>

                {/* AI Assistant Sidebar */}
                <div className="flex-1 flex flex-col gap-8">
                  <div className="ai-glow-border bg-slate-900/60 backdrop-blur-2xl rounded-[2.5rem] p-6 border border-white/10 shadow-2xl flex items-center justify-between">
                    <div className="flex items-center gap-5">
                      <div className="relative">
                        <div className="size-16 rounded-3xl bg-gradient-to-tr from-[#4CAF50] via-[#00E5FF] to-[#7C4DFF] p-0.5 shadow-xl shadow-[#4CAF50]/20">
                          <div className="w-full h-full bg-slate-900 rounded-[22px] flex items-center justify-center overflow-hidden">
                            <span className="material-symbols-outlined text-4xl gradient-text animate-pulse">auto_awesome</span>
                          </div>
                        </div>
                        <div className="absolute -bottom-1 -right-1 size-5 bg-[#4CAF50] border-[3px] border-slate-900 rounded-full shadow-lg"></div>
                      </div>
                      <div>
                        <h3 className="text-base font-black text-white tracking-tight">AI Assistant</h3>
                        <div className="flex items-center gap-2">
                          <span className="size-2 rounded-full bg-[#4CAF50] animate-ping"></span>
                          <span className="text-[10px] font-black text-[#4CAF50] uppercase tracking-widest">Online</span>
                        </div>
                      </div>
                    </div>
                  </div>

                  <div className="glass-panel rounded-[2.5rem] border-white/10 overflow-hidden flex flex-col flex-1">
                    <div className="flex bg-white/5 px-4 border-b border-white/10">
                      <button 
                        onClick={() => setActiveTab('summarize')}
                        className={`tab-btn ${activeTab === 'summarize' ? 'active' : ''}`}
                      >
                        Summarize
                      </button>
                      <button 
                        onClick={() => setActiveTab('analysis')}
                        className={`tab-btn ${activeTab === 'analysis' ? 'active' : ''}`}
                      >
                        Analysis
                      </button>
                      <button 
                         onClick={() => setActiveTab('profile')}
                         className={`tab-btn ${activeTab === 'profile' ? 'active' : ''}`}
                      >
                        Profile
                      </button>
                    </div>
                    <div className="p-8 overflow-y-auto custom-scrollbar flex-1">
                      {insights ? (
                        <div className="space-y-8">
                          {activeTab === 'summarize' && (
                            <div className="space-y-4">
                              <h4 className="text-[11px] font-black uppercase tracking-[0.2em] text-slate-500">Key Takeaways</h4>
                              <div className="space-y-4">
                                {insights.summary.map((s: string, i: number) => (
                                  <div key={i} className="living-feed-item">
                                    <p className="text-sm text-slate-300">{s}</p>
                                  </div>
                                ))}
                              </div>
                            </div>
                          )}
                          {activeTab === 'analysis' && (
                            <div className="space-y-4">
                              <h4 className="text-[11px] font-black uppercase tracking-[0.2em] text-slate-500">Frequency Analysis</h4>
                              <div className="p-4 rounded-2xl bg-white/5 border border-white/10">
                                <p className="text-sm font-bold text-[#00E5FF] mb-2">Complexity Index: {insights.analysis.complexity_index.toFixed(2)}</p>
                                <div className="space-y-2">
                                  {Object.entries(insights.analysis.ratios as Record<string, number>).map(([key, val]) => (
                                    <div key={key} className="flex flex-col">
                                      <div className="flex justify-between text-[10px] font-black text-slate-400 uppercase">
                                        <span>{key} Resonance</span>
                                        <span>{(val * 100).toFixed(0)}%</span>
                                      </div>
                                      <div className="w-full h-1.5 bg-black/20 rounded-full mt-1 overflow-hidden">
                                        <div className="bg-[#4CAF50] h-full" style={{ width: `${val * 100}%` }}></div>
                                      </div>
                                    </div>
                                  ))}
                                </div>
                              </div>
                            </div>
                          )}
                        </div>
                      ) : (
                        <div className="h-full flex flex-col items-center justify-center opacity-30">
                          <span className="material-symbols-outlined text-6xl mb-4">analytics</span>
                          <p className="text-xs font-black uppercase tracking-widest text-center">Neural data pending synchronization</p>
                        </div>
                      )}
                    </div>
                  </div>
                </div>
              </div>
            )}
          </main>
        </div>
        
        {/* Fixed Player-style bottom bar */}
        <div className="fixed bottom-8 left-1/2 -translate-x-1/2 px-10 py-5 bg-[#0A192F]/80 backdrop-blur-2xl rounded-3xl shadow-[0_20px_50px_rgba(0,0,0,0.5)] border border-white/10 flex items-center gap-12 z-50">
          <div className="flex items-center gap-4">
            <div className="size-3.5 rounded-full bg-[#4CAF50] animate-pulse shadow-[0_0_15px_#4CAF50]"></div>
            <div className="flex flex-col">
              <span className="text-[9px] font-black text-slate-500 uppercase tracking-widest">Focus Level</span>
              <span className="text-base font-black text-white tabular-nums">OPTIMAL</span>
            </div>
          </div>
          <div className="w-px h-10 bg-white/10"></div>
          <div className="flex items-center gap-8">
            <div className="flex flex-col">
              <span className="text-[9px] font-black text-slate-500 uppercase tracking-widest mb-1.5">Resonance Mastery</span>
              <div className="flex items-center gap-4">
                <div className="w-56 h-2.5 bg-black/40 rounded-full overflow-hidden border border-white/10 p-0.5">
                  <div className="bg-gradient-to-r from-[#4CAF50] via-[#00E5FF] to-[#7C4DFF] h-full rounded-full" style={{ width: '74%' }}></div>
                </div>
                <span className="text-xs font-black text-white">74%</span>
              </div>
            </div>
          </div>
        </div>
      </div>
    </ProtectedRoute>
  );
}
