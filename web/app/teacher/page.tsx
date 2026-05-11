'use client';

import React, { useState, useEffect } from 'react';
import ProtectedRoute from '../components/Auth/ProtectedRoute';
import { useAuth } from '../context/AuthContext';
import Link from 'next/link';
import dynamic from 'next/dynamic';
import UserDropdown from '../components/UserDropdown';

const ForceGraph3D = dynamic(() => import('react-force-graph-3d'), { ssr: false });

export default function TeacherDashboard() {
  const { user, logout, token } = useAuth();
  const [graphData, setGraphData] = useState({ nodes: [], links: [] });
  const [activeTab, setActiveTab] = useState('command');
  const [heatmapEnabled, setHeatmapEnabled] = useState(true);
  const [activeMenu, setActiveMenu] = useState<string | null>(null);
  const [showIngestPanel, setShowIngestPanel] = useState(false);
  const [ingestText, setIngestText] = useState('');
  const [ingestType, setIngestType] = useState('theory');
  const [ingestTitle, setIngestTitle] = useState('');
  const [isIngesting, setIsIngesting] = useState(false);
  const [engineStats, setEngineStats] = useState({ nodes: 0, edges: 0, status: 'offline' });

  const API_URL = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';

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

  const fetchStats = async () => {
    try {
      const response = await fetch(`${API_URL}/`);
      if (response.ok) {
        const data = await response.json();
        setEngineStats({
          nodes: data.nodes || 0,
          edges: data.edges || 0,
          status: data.status
        });
      }
    } catch (err) {}
  };

  useEffect(() => {
    if (token) {
      fetchGraph();
      fetchStats();
    }

    const handleClickOutside = () => setActiveMenu(null);
    document.addEventListener('click', handleClickOutside);
    return () => document.removeEventListener('click', handleClickOutside);
  }, [token, API_URL]);

  const handleQuickIngest = async () => {
    if (!ingestText || isIngesting) return;
    setIsIngesting(true);
    try {
      const response = await fetch(`${API_URL}/ingest`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'Authorization': `Bearer ${token}`,
          'X-Jules-Token': process.env.NEXT_PUBLIC_JULES_TOKEN || ''
        },
        body: JSON.stringify({
          text: ingestText,
          content_type: ingestType,
          title: ingestTitle
        })
      });
      
      if (response.ok) {
        setIngestText('');
        setIngestTitle('');
        setShowIngestPanel(false);
        fetchGraph();
        fetchStats();
      }
    } catch (err) {
      console.error('Ingestion failed:', err);
    } finally {
      setIsIngesting(false);
    }
  };

  const toggleMenu = (e: React.MouseEvent, id: string) => {
    e.stopPropagation();
    setActiveMenu(activeMenu === id ? null : id);
  };

  return (
    <ProtectedRoute allowedRoles={['teacher']}>
      <div className="font-display bg-[#0a0c10] text-slate-100 h-screen overflow-hidden flex">
        {/* Sidebar */}
        <aside className="w-72 flex flex-col border-r border-[#4cae54]/20 bg-[#11211d]/40 backdrop-blur-xl h-full z-20">
          <div className="p-6 border-b border-[#4cae54]/20">
            <div className="flex items-center gap-3">
              <div className="size-10 bg-[#4cae54] rounded-lg flex items-center justify-center text-white shadow-lg shadow-[#4cae54]/20">
                <span className="material-symbols-outlined">waves</span>
              </div>
              <div>
                <h1 className="text-lg font-bold leading-none">Resonance</h1>
                <p className="text-[#4cae54] text-[10px] font-black uppercase tracking-widest mt-1">Moderator v1.0</p>
              </div>
            </div>
          </div>

          <nav className="flex-1 overflow-y-auto p-4 space-y-6">
            <div className="space-y-1">
              <button className="w-full flex items-center gap-3 px-3 py-2.5 rounded-lg bg-[#4cae54] text-white shadow-lg shadow-[#4cae54]/10">
                <span className="material-symbols-outlined">dashboard</span>
                <span className="text-sm font-semibold">Command Center</span>
              </button>
              <Link href="/teacher/upload" className="w-full flex items-center gap-3 px-3 py-2.5 rounded-lg text-slate-400 hover:bg-[#4cae54]/10 hover:text-[#4cae54] transition-all">
                <span className="material-symbols-outlined">upload_file</span>
                <span className="text-sm font-semibold">Upload Materials</span>
              </Link>
              <Link href="/teacher/new-resoclass" className="w-full flex items-center gap-3 px-3 py-2.5 rounded-lg text-slate-400 hover:bg-[#4cae54]/10 hover:text-[#4cae54] transition-all">
                <span className="material-symbols-outlined">add_circle</span>
                <span className="text-sm font-semibold">New Resoclass</span>
              </Link>
              <Link href="/teacher/statistics" className="w-full flex items-center gap-3 px-3 py-2.5 rounded-lg text-slate-400 hover:bg-[#4cae54]/10 hover:text-[#4cae54] transition-all">
                <span className="material-symbols-outlined">monitoring</span>
                <span className="text-sm font-semibold">Class Statistics</span>
              </Link>
              <Link href="/teacher/neural-map" className="w-full flex items-center gap-3 px-3 py-2.5 rounded-lg text-slate-400 hover:bg-[#4cae54]/10 hover:text-[#4cae54] transition-all">
                <span className="material-symbols-outlined">hub</span>
                <span className="text-sm font-semibold">Neural Maps</span>
              </Link>
            </div>

            {/* AI Insights Panel */}
            <div className="bg-[#4cae54]/5 rounded-xl p-4 border border-[#4cae54]/20">
              <div className="flex items-center justify-between mb-3">
                <h3 className="text-[10px] font-black uppercase tracking-wider text-[#4cae54]">AI Insights</h3>
                <span className="flex h-2 w-2 rounded-full bg-orange-500 animate-pulse"></span>
              </div>
              <div className="space-y-3">
                <div className="p-2 bg-black/40 rounded border border-orange-500/30">
                  <p className="text-[11px] leading-tight text-slate-300">
                    <span className="text-orange-400 font-bold">Low Resonance:</span> Student &quot;Aris T.&quot; stuck on Quantum Node.
                  </p>
                </div>
                <div className="p-2 bg-black/40 rounded border border-[#4cae54]/30">
                  <p className="text-[11px] leading-tight text-slate-300">
                    <span className="text-[#4cae54] font-bold">Pattern:</span> 80% class moving toward &quot;Dark Matter&quot;.
                  </p>
                </div>
              </div>
            </div>

            {/* Student Roster */}
            <div>
              <h3 className="px-3 mb-3 text-[10px] font-black uppercase tracking-wider text-slate-500">Student Roster (2)</h3>
              <div className="space-y-2">
                {[
                  { id: '1', name: 'Alex Rivera', status: 'Active • Node 4A', color: 'green' },
                  { id: '2', name: 'Sarah Chen', status: 'Asking Question', color: 'orange' }
                ].map((student) => (
                  <div key={student.id} className="relative group">
                    <div className={`flex items-center justify-between p-2 rounded-lg hover:bg-[#4cae54]/5 transition-all border border-transparent hover:border-[#4cae54]/20 cursor-pointer`}>
                      <div className="flex items-center gap-3">
                        <div className={`size-8 rounded-full ${student.color === 'orange' ? 'bg-orange-500/20' : 'bg-[#4cae54]/20'} flex items-center justify-center`}>
                          <span className={`material-symbols-outlined text-xs ${student.color === 'orange' ? 'text-orange-500' : 'text-[#4cae54]'}`}>person</span>
                        </div>
                        <div>
                          <p className={`text-xs font-bold ${student.color === 'orange' ? 'text-orange-400' : ''}`}>{student.name}</p>
                          <p className={`text-[10px] ${student.color === 'orange' ? 'text-orange-400/70' : 'text-slate-500'}`}>{student.status}</p>
                        </div>
                      </div>
                      <div className="flex items-center gap-2">
                        {student.color === 'orange' ? (
                          <span className="material-symbols-outlined text-orange-500 text-sm">contact_support</span>
                        ) : (
                          <span className="size-2 rounded-full bg-green-500 shadow-[0_0_8px_rgba(34,197,94,0.6)]"></span>
                        )}
                        <button 
                          onClick={(e) => toggleMenu(e, student.id)}
                          className="opacity-0 group-hover:opacity-100 p-1 hover:bg-white/10 rounded transition-all"
                        >
                          <span className="material-symbols-outlined text-xs text-slate-400">more_vert</span>
                        </button>
                      </div>
                    </div>

                    {activeMenu === student.id && (
                      <div className="absolute top-0 right-[-140px] w-32 glass-panel border border-[#4cae54]/20 rounded-xl overflow-hidden z-30 animate-in fade-in slide-in-from-left-2 duration-200">
                        <div className="p-1.5 space-y-0.5">
                          <button className="w-full flex items-center gap-2 px-3 py-1.5 rounded-lg hover:bg-[#4cae54]/10 text-slate-300 hover:text-white transition-all text-left">
                            <span className="material-symbols-outlined text-xs">edit</span>
                            <span className="text-[9px] font-black uppercase tracking-widest">Edit</span>
                          </button>
                          <button className="w-full flex items-center gap-2 px-3 py-1.5 rounded-lg hover:bg-[#4cae54]/10 text-slate-300 hover:text-white transition-all text-left">
                            <span className="material-symbols-outlined text-xs">add</span>
                            <span className="text-[9px] font-black uppercase tracking-widest">Add Node</span>
                          </button>
                          <div className="h-px bg-white/5 my-1 mx-1"></div>
                          <button className="w-full flex items-center gap-2 px-3 py-1.5 rounded-lg hover:bg-red-500/20 text-red-400 transition-all text-left">
                            <span className="material-symbols-outlined text-xs">delete</span>
                            <span className="text-[9px] font-black uppercase tracking-widest">Delete</span>
                          </button>
                        </div>
                      </div>
                    )}
                  </div>
                ))}
              </div>
            </div>
          </nav>

            <div className="p-4 border-t border-[#4cae54]/20 mt-auto">
              <button onClick={logout} className="w-full py-2.5 bg-red-600/10 hover:bg-red-600/20 text-red-500 text-xs font-black rounded-xl transition-all flex items-center justify-center gap-2 uppercase tracking-widest">
                <span className="material-symbols-outlined text-sm">logout</span>
                Logout
              </button>
            </div>
          </aside>

        {/* Main Content */}
        <main className="flex-1 flex flex-col relative overflow-hidden bg-black/20">
          <header className="h-16 flex items-center justify-between px-8 bg-[#11211d]/60 backdrop-blur-md border-b border-[#4cae54]/20 z-10 shrink-0">
            <div className="flex items-center gap-6">
              <div className="flex items-center gap-2">
                <span className={`material-symbols-outlined ${engineStats.status === 'online' ? 'text-[#4cae54]' : 'text-red-500'}`}>sensors</span>
                <h2 className="text-xs font-black tracking-[0.2em] text-white">ENGINE: {engineStats.status.toUpperCase()}</h2>
              </div>
              <div className="h-4 w-px bg-[#4cae54]/20"></div>
              <div className="flex gap-4">
                <div className="flex flex-col">
                  <span className="text-[9px] text-slate-500 font-black uppercase">Active Nodes</span>
                  <span className="text-sm font-bold text-[#4cae54]">{engineStats.nodes}</span>
                </div>
                <div className="flex flex-col">
                  <span className="text-[9px] text-slate-500 font-black uppercase">Synaptic Edges</span>
                  <span className="text-sm font-bold text-[#4cae54]">{engineStats.edges}</span>
                </div>
              </div>
            </div>
            <div className="flex items-center gap-6">
              <div className="flex bg-black/40 rounded-xl p-1 border border-[#4cae54]/20">
                <button 
                  onClick={() => setHeatmapEnabled(true)}
                  className={`px-4 py-1.5 text-[10px] font-black uppercase rounded-lg transition-all ${heatmapEnabled ? 'bg-[#4cae54] text-white' : 'text-slate-500 hover:text-white'}`}
                >
                  Heatmap
                </button>
                <button 
                  onClick={() => setHeatmapEnabled(false)}
                  className={`px-4 py-1.5 text-[10px] font-black uppercase rounded-lg transition-all ${!heatmapEnabled ? 'bg-[#4cae54] text-white' : 'text-slate-500 hover:text-white'}`}
                >
                  Nodes
                </button>
              </div>
              <UserDropdown />
            </div>
          </header>

          <div className="flex-1 relative bg-[#090e0c]">
             <ForceGraph3D
                graphData={graphData}
                nodeLabel="label"
                nodeAutoColorBy="group"
                backgroundColor="rgba(0,0,0,0)"
                linkColor={() => 'rgba(76, 174, 84, 0.2)'}
                nodeVal={(node: any) => node.val}
              />
              
              {/* Overlay Search */}
              <div className="absolute top-8 left-8 flex gap-3 w-full max-w-2xl px-4 z-10">
                <div className="flex-1 flex items-center gap-3 bg-black/80 backdrop-blur-xl border border-[#4cae54]/30 rounded-2xl px-4 h-12 shadow-2xl">
                  <span className="material-symbols-outlined text-[#4cae54]">search</span>
                  <input className="bg-transparent border-none focus:ring-0 text-sm w-full placeholder:text-slate-600 outline-none text-white" placeholder="Search concept or student..." type="text"/>
                </div>
              </div>

              {/* Action Bar */}
              <div className="absolute bottom-8 left-1/2 -translate-x-1/2 flex items-center gap-2 p-2 bg-black/80 backdrop-blur-3xl border border-[#4cae54]/30 rounded-[2rem] shadow-2xl z-20">
                <button 
                  onClick={() => setShowIngestPanel(true)}
                  className="flex items-center gap-2 px-6 py-3.5 bg-[#4cae54] hover:bg-[#4cae54]/80 text-white rounded-2xl transition-all group shadow-lg shadow-[#4cae54]/20"
                >
                  <span className="material-symbols-outlined group-hover:scale-110 transition-transform">add_circle</span>
                  <span className="text-sm font-black uppercase tracking-widest">Inject Node</span>
                </button>
                <div className="h-8 w-px bg-[#4cae54]/20 mx-1"></div>
                <button className="flex items-center gap-2 px-6 py-3.5 bg-white/5 hover:bg-white/10 border border-[#4cae54]/30 text-white rounded-2xl transition-all group">
                  <span className="material-symbols-outlined text-[#4cae54] group-hover:rotate-12 transition-transform">campaign</span>
                  <span className="text-sm font-black uppercase tracking-widest">Broadcast</span>
                </button>
              </div>

              {/* Ingestion Panel Overlay */}
              {showIngestPanel && (
                <div className="absolute inset-0 z-50 flex items-center justify-center p-6 bg-black/60 backdrop-blur-md animate-in fade-in duration-300">
                  <div className="w-full max-w-2xl glass-panel rounded-[2.5rem] p-10 border-[#4cae54]/30 shadow-2xl relative overflow-hidden">
                    <button 
                      onClick={() => setShowIngestPanel(false)}
                      className="absolute top-8 right-8 size-10 flex items-center justify-center rounded-full hover:bg-white/10 text-slate-400 hover:text-white transition-all"
                    >
                      <span className="material-symbols-outlined">close</span>
                    </button>

                    <div className="mb-8">
                      <h3 className="text-2xl font-black tracking-tight text-white mb-2 uppercase">Knowledge Ingestion</h3>
                      <p className="text-slate-400 text-sm">Paste theory, code, or exercises to update the neural map.</p>
                    </div>

                    <div className="space-y-6">
                      <div>
                        <label className="block text-[10px] font-black uppercase tracking-widest text-[#4cae54] mb-2">Node Title</label>
                        <input 
                          className="w-full bg-white/5 border border-white/10 rounded-xl px-4 py-3 text-sm outline-none focus:border-[#4cae54]/50 transition-all"
                          placeholder="e.g. Advanced Quantum Resonance"
                          value={ingestTitle}
                          onChange={(e) => setIngestTitle(e.target.value)}
                        />
                      </div>

                      <div className="grid grid-cols-4 gap-2">
                        {['theory', 'exercise', 'code', 'example'].map((type) => (
                          <button
                            key={type}
                            onClick={() => setIngestType(type)}
                            className={`py-2 px-2 rounded-lg text-[9px] font-black uppercase tracking-widest border transition-all ${ingestType === type ? 'bg-[#4cae54] border-[#4cae54] text-white' : 'bg-white/5 border-white/10 text-slate-500 hover:border-white/20'}`}
                          >
                            {type}
                          </button>
                        ))}
                      </div>

                      <div>
                        <label className="block text-[10px] font-black uppercase tracking-widest text-[#4cae54] mb-2">Source Content</label>
                        <textarea 
                          className="w-full h-48 bg-white/5 border border-white/10 rounded-xl px-4 py-4 text-sm outline-none focus:border-[#4cae54]/50 transition-all resize-none font-mono"
                          placeholder="Initialize source resonance data here..."
                          value={ingestText}
                          onChange={(e) => setIngestText(e.target.value)}
                        />
                      </div>

                      <button 
                        onClick={handleQuickIngest}
                        disabled={!ingestText || isIngesting}
                        className="w-full py-5 bg-[#4cae54] hover:bg-[#4cae54]/80 text-white rounded-2xl font-black uppercase tracking-[0.2em] text-xs transition-all shadow-xl shadow-[#4cae54]/20 disabled:opacity-50 flex items-center justify-center gap-3"
                      >
                        {isIngesting ? 'Synchronizing...' : 'Establish Resonance'}
                        <span className="material-symbols-outlined text-sm">bolt</span>
                      </button>
                    </div>
                  </div>
                </div>
              )}
          </div>
        </main>
      </div>
    </ProtectedRoute>
  );
}
