'use client';

import React, { useState, useEffect } from 'react';
import ProtectedRoute from '../components/Auth/ProtectedRoute';
import { useAuth } from '../context/AuthContext';
import { useRouter, usePathname } from 'next/navigation';
import Link from 'next/link';
import dynamic from 'next/dynamic';
import UserDropdown from '../components/UserDropdown';
import { supabase } from '../../lib/supabase';

const ForceGraph3D = dynamic(() => import('react-force-graph-3d'), { ssr: false });

export default function TeacherDashboard() {
  const { user, logout, token } = useAuth();
  const pathname = usePathname();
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
  const [showUploadPanel, setShowUploadPanel] = useState(false);
  const [uploadFiles, setUploadFiles] = useState<File[]>([]);
  const [isUploading, setIsUploading] = useState(false);
  const [uploadResults, setUploadResults] = useState<{name: string, status: string, detail: string}[]>([]);
  const [isDragOver, setIsDragOver] = useState(false);
  const [selectedNode, setSelectedNode] = useState<any>(null);
  const [searchQuery, setSearchQuery] = useState('');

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
      // Poll stats every 30s to keep status accurate
      const interval = setInterval(fetchStats, 30000);
      return () => clearInterval(interval);
    }
  }, [token, API_URL]);

  useEffect(() => {
    const handleClickOutside = () => setActiveMenu(null);
    document.addEventListener('click', handleClickOutside);
    return () => document.removeEventListener('click', handleClickOutside);
  }, []);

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

  const handleFileUpload = async () => {
    if (uploadFiles.length === 0 || isUploading) return;
    setIsUploading(true);
    setUploadResults([]);
    const results: {name: string, status: string, detail: string}[] = [];

    for (const file of uploadFiles) {
      try {
        const formData = new FormData();
        formData.append('file', file);
        formData.append('content_type', 'theory');

        const response = await fetch(`${API_URL}/upload`, {
          method: 'POST',
          body: formData,
        });

        if (response.ok) {
          const data = await response.json();
          results.push({ name: file.name, status: 'success', detail: data.message });
        } else {
          const errText = await response.text();
          results.push({ name: file.name, status: 'error', detail: errText.slice(0, 150) });
        }
      } catch (err: any) {
        results.push({ name: file.name, status: 'error', detail: err.message });
      }
    }

    setUploadResults(results);
    setUploadFiles([]);
    setIsUploading(false);
    fetchGraph();
    fetchStats();
  };

  const handleBroadcast = async (node: any) => {
    console.log('Broadcasting node:', node);
    
    // Broadcast via Supabase Realtime — must subscribe before sending
    const channel = supabase.channel('pedagogical-broadcasts');
    
    await new Promise<void>((resolve) => {
      channel.subscribe((status: string) => {
        if (status === 'SUBSCRIBED') resolve();
      });
    });

    await channel.send({
      type: 'broadcast',
      event: 'node-highlight',
      payload: { 
        node_id: node.id, 
        label: node.label || node.name,
        teacher: user?.full_name || 'Faculty Lead',
        // Full node data for graph sync
        node_data: {
          id: node.id,
          label: node.label || node.name,
          name: node.name || node.label,
          val: node.val || 12,
          color: node.color,
          type: node.type,
          filename: node.filename,
          group: node.group
        }
      }
    });

    // Also persist to backend for offline students
    try {
      const API_URL = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';
      await fetch(`${API_URL}/broadcast`, {
        method: 'POST',
        headers: { 
          'Content-Type': 'application/json',
          'Authorization': `Bearer ${token || 'debug-token-768d-resonance'}`
        },
        body: JSON.stringify({
          node_id: node.id,
          label: node.label || node.name,
          teacher: user?.full_name || 'Faculty Lead',
          node_data: node
        })
      });
    } catch (e) {
      console.warn('Backend broadcast persistence failed (non-critical):', e);
    }

    // Cleanup channel after sending
    supabase.removeChannel(channel);

    // Visual feedback
    const btn = document.getElementById('broadcast-btn');
    if (btn) {
      btn.innerHTML = '<span class="material-symbols-outlined text-sm animate-spin">sync</span> Broadcasting...';
      setTimeout(() => {
        if (btn) btn.innerHTML = '<span class="material-symbols-outlined text-sm">check_circle</span> Broadcast Active';
      }, 1000);
    }
  };

  const filteredGraphData = React.useMemo(() => {
    if (!searchQuery) return graphData;
    const q = searchQuery.toLowerCase();
    const filteredNodes = graphData.nodes.filter((n: any) => 
      (n.label || n.name || '').toLowerCase().includes(q)
    );
    return { ...graphData, nodes: filteredNodes };
  }, [graphData, searchQuery]);

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    setIsDragOver(false);
    const droppedFiles = Array.from(e.dataTransfer.files);
    setUploadFiles(prev => [...prev, ...droppedFiles]);
  };

  const handleFileSelect = (e: React.ChangeEvent<HTMLInputElement>) => {
    if (e.target.files) {
      setUploadFiles(prev => [...prev, ...Array.from(e.target.files!)]);
    }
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
              <Link href="/teacher" className={`w-full flex items-center gap-3 px-3 py-2.5 rounded-lg transition-all ${pathname === '/teacher' ? 'bg-[#4cae54] text-white shadow-lg shadow-[#4cae54]/10' : 'text-slate-400 hover:bg-[#4cae54]/10 hover:text-[#4cae54]'}`}>
                <span className="material-symbols-outlined">dashboard</span>
                <span className="text-sm font-semibold">Command Center</span>
              </Link>
              <Link href="/teacher/resoclasses" className="w-full flex items-center gap-3 px-3 py-2.5 rounded-lg text-slate-400 hover:bg-[#4cae54]/10 hover:text-[#4cae54] transition-all">
                <span className="material-symbols-outlined">school</span>
                <span className="text-sm font-semibold">My Resoclasses</span>
              </Link>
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
          </div>

          <div className="mt-auto p-8">
            <button onClick={logout} className="w-full py-3.5 bg-red-600/10 hover:bg-red-600/20 text-red-500 text-[10px] font-black rounded-xl transition-all flex items-center justify-center gap-2 uppercase tracking-widest border border-red-500/10">
              <span className="material-symbols-outlined text-sm">logout</span>
              Logout
            </button>
          </div>
        </aside>

        <main className="flex-1 flex flex-col relative overflow-hidden bg-[#090e0c]">
          <header className="h-16 flex items-center justify-between px-8 bg-[#11211d]/60 backdrop-blur-md border-b border-[#4cae54]/20 z-10 shrink-0">
            <div className="flex items-center gap-6">
              <div className="flex items-center gap-2">
                <span className={`material-symbols-outlined ${engineStats.status === 'online' ? 'text-[#4cae54]' : 'text-red-500'}`}>sensors</span>
                <h2 className="text-xs font-black tracking-[0.2em] text-white uppercase">ENGINE: {engineStats.status}</h2>
              </div>
              <div className="h-4 w-px bg-[#4cae54]/20"></div>
              <div className="flex gap-4">
                <div className="flex flex-col">
                  <span className="text-[9px] text-slate-500 font-black uppercase tracking-wider">Avg Resonance</span>
                  <span className="text-sm font-bold text-[#4cae54]">84.2%</span>
                </div>
                <div className="flex flex-col">
                  <span className="text-[9px] text-slate-500 font-black uppercase tracking-wider">Active Nodes</span>
                  <span className="text-sm font-bold text-[#4cae54]">{engineStats.nodes}</span>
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

          <div className="flex-1 relative">
            <ForceGraph3D
              graphData={filteredGraphData}
              nodeLabel={(node: any) => node.label || node.name || `Node ${node.id}`}
              nodeColor={(node: any) => {
                if (selectedNode && node.id === selectedNode.id) return '#ffffff';
                return node.group === 1 ? '#4cae54' : '#00e5ff';
              }}
              backgroundColor="rgba(0,0,0,0)"
              linkColor={() => 'rgba(76, 174, 84, 0.2)'}
              nodeVal={(node: any) => node.val || 12}
              linkDirectionalParticles={4}
              linkDirectionalParticleSpeed={0.005}
              linkDirectionalParticleWidth={2}
              linkDirectionalParticleColor={() => '#4cae54'}
              onNodeClick={(node: any) => {
                console.log('Teacher clicked node:', node);
                setSelectedNode(node);
              }}
            />

            {selectedNode && (
              <div className="absolute top-24 right-8 w-80 bg-black/90 backdrop-blur-2xl border border-[#4cae54]/30 rounded-2xl p-6 z-30 shadow-2xl">
                <div className="flex items-center justify-between mb-4">
                  <div className="flex items-center gap-2">
                    <div className="w-2 h-2 rounded-full bg-[#4cae54] animate-pulse"></div>
                    <h3 className="text-[10px] font-black uppercase tracking-widest text-[#4cae54]">Node Data</h3>
                  </div>
                  <button onClick={() => setSelectedNode(null)} className="text-slate-500 hover:text-white">
                    <span className="material-symbols-outlined">close</span>
                  </button>
                </div>
                <h2 className="text-lg font-bold text-white mb-4">{selectedNode.label || selectedNode.name || `Node ${selectedNode.id}`}</h2>
                <div className="space-y-3 mb-6">
                  <div className="p-3 bg-white/5 rounded-xl border border-white/10">
                    <p className="text-[9px] text-slate-500 uppercase tracking-widest mb-1">Source</p>
                    <p className="text-xs font-bold text-white truncate">{selectedNode.filename || 'Pasted Content'}</p>
                  </div>
                  <div className="p-3 bg-white/5 rounded-xl border border-white/10">
                    <p className="text-[9px] text-slate-500 uppercase tracking-widest mb-1">Type</p>
                    <p className="text-xs font-bold text-white uppercase">{selectedNode.type || 'Theory'}</p>
                  </div>
                </div>
                <button 
                  id="broadcast-btn"
                  onClick={() => handleBroadcast(selectedNode)}
                  className="w-full py-3 bg-[#4cae54] hover:bg-[#4cae54]/80 text-white text-[10px] font-black uppercase tracking-widest rounded-xl transition-all flex items-center justify-center gap-2 mt-4"
                >
                  <span className="material-symbols-outlined text-sm">broadcast_on_home</span>
                  Broadcast Node
                </button>
              </div>
            )}

            <div className="absolute top-8 left-8 flex gap-3 w-full max-w-2xl px-4 z-10">
              <div className="flex-1 flex items-center gap-3 bg-black/80 backdrop-blur-xl border border-[#4cae54]/30 rounded-2xl px-4 h-12 shadow-2xl">
                <span className="material-symbols-outlined text-[#4cae54]">search</span>
                <input 
                  className="bg-transparent border-none focus:ring-0 text-sm w-full placeholder:text-slate-600 outline-none text-white" 
                  placeholder="Search concept or student..." 
                  type="text"
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                />
              </div>
            </div>
              <div className="absolute bottom-8 left-1/2 -translate-x-1/2 flex items-center gap-2 p-2 bg-black/80 backdrop-blur-3xl border border-[#4cae54]/30 rounded-[2rem] shadow-2xl z-20">
                <button 
                  onClick={() => setShowUploadPanel(!showUploadPanel)}
                  className="flex items-center gap-2 px-6 py-3.5 bg-[#4cae54] hover:bg-[#4cae54]/80 text-white rounded-2xl transition-all group shadow-lg shadow-[#4cae54]/20"
                >
                  <span className="material-symbols-outlined group-hover:scale-110 transition-transform">upload_file</span>
                  <span className="text-sm font-black uppercase tracking-widest">Upload Files</span>
                </button>
                <div className="h-8 w-px bg-[#4cae54]/20 mx-1"></div>
                <button 
                  onClick={() => setShowIngestPanel(!showIngestPanel)}
                  className="flex items-center gap-2 px-6 py-3.5 bg-white/5 hover:bg-white/10 border border-[#4cae54]/30 text-white rounded-2xl transition-all group"
                >
                  <span className="material-symbols-outlined text-[#4cae54] group-hover:rotate-12 transition-transform">edit_note</span>
                  <span className="text-sm font-black uppercase tracking-widest">Paste Text</span>
                </button>
              </div>

              {/* FILE UPLOAD PANEL */}
              {showUploadPanel && (
                <div className="absolute top-8 right-8 w-[420px] bg-black/90 backdrop-blur-2xl border border-[#4cae54]/30 rounded-2xl p-6 z-30 shadow-2xl animate-in fade-in slide-in-from-right-4 duration-300">
                  <div className="flex items-center justify-between mb-4">
                    <h3 className="text-sm font-black uppercase tracking-widest text-[#4cae54]">Upload Course Materials</h3>
                    <button onClick={() => { setShowUploadPanel(false); setUploadResults([]); }} className="text-slate-500 hover:text-white transition-colors">
                      <span className="material-symbols-outlined">close</span>
                    </button>
                  </div>
                  <p className="text-[10px] text-slate-400 mb-4 uppercase tracking-wider">Supports PDF, DOCX, PPTX, TXT, MD, and more</p>

                  {/* Drop Zone */}
                  <div
                    onDragOver={(e) => { e.preventDefault(); setIsDragOver(true); }}
                    onDragLeave={() => setIsDragOver(false)}
                    onDrop={handleDrop}
                    className={`border-2 border-dashed rounded-xl p-8 text-center transition-all cursor-pointer mb-4
                      ${isDragOver ? 'border-[#4cae54] bg-[#4cae54]/10' : 'border-[#4cae54]/20 hover:border-[#4cae54]/50 bg-white/5'}`}
                    onClick={() => document.getElementById('file-input-teacher')?.click()}
                  >
                    <span className="material-symbols-outlined text-4xl text-[#4cae54]/60 mb-2 block">{isDragOver ? 'download' : 'cloud_upload'}</span>
                    <p className="text-xs text-slate-300 font-bold">{isDragOver ? 'Drop files here' : 'Click or drag files here'}</p>
                    <p className="text-[9px] text-slate-500 mt-1">PDF, DOCX, PPTX, TXT, MD</p>
                    <input
                      id="file-input-teacher"
                      type="file"
                      multiple
                      accept=".pdf,.docx,.pptx,.txt,.md,.csv,.tex,.py,.r"
                      onChange={handleFileSelect}
                      className="hidden"
                    />
                  </div>

                  {/* Queued Files */}
                  {uploadFiles.length > 0 && (
                    <div className="mb-4 space-y-2 max-h-40 overflow-y-auto custom-scrollbar">
                      {uploadFiles.map((f, i) => (
                        <div key={i} className="flex items-center justify-between bg-white/5 rounded-lg px-3 py-2 border border-white/10">
                          <div className="flex items-center gap-2 min-w-0">
                            <span className="material-symbols-outlined text-sm text-[#4cae54]">description</span>
                            <span className="text-xs text-white truncate">{f.name}</span>
                            <span className="text-[9px] text-slate-500">{(f.size / 1024).toFixed(0)}KB</span>
                          </div>
                          <button onClick={() => setUploadFiles(uploadFiles.filter((_, j) => j !== i))} className="text-red-400/60 hover:text-red-400">
                            <span className="material-symbols-outlined text-sm">close</span>
                          </button>
                        </div>
                      ))}
                    </div>
                  )}

                  {/* Upload Button */}
                  <button
                    onClick={handleFileUpload}
                    disabled={uploadFiles.length === 0 || isUploading}
                    className="w-full py-3 bg-[#4cae54] hover:bg-[#4cae54]/80 disabled:opacity-30 disabled:cursor-not-allowed text-white text-xs font-black uppercase tracking-widest rounded-xl transition-all flex items-center justify-center gap-2"
                  >
                    {isUploading ? (
                      <><div className="animate-spin rounded-full h-4 w-4 border-t-2 border-b-2 border-white"></div> Processing...</>
                    ) : (
                      <><span className="material-symbols-outlined text-sm">rocket_launch</span> Upload {uploadFiles.length} File{uploadFiles.length !== 1 ? 's' : ''}</>
                    )}
                  </button>

                  {/* Results */}
                  {uploadResults.length > 0 && (
                    <div className="mt-4 space-y-2 max-h-32 overflow-y-auto custom-scrollbar">
                      {uploadResults.map((r, i) => (
                        <div key={i} className={`text-[10px] p-2 rounded-lg border ${r.status === 'success' ? 'bg-[#4cae54]/10 border-[#4cae54]/30 text-[#4cae54]' : 'bg-red-500/10 border-red-500/30 text-red-400'}`}>
                          <span className="font-black">{r.name}:</span> {r.detail}
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              )}

              {/* TEXT INGEST PANEL */}
              {showIngestPanel && (
                <div className="absolute top-8 right-8 w-[420px] bg-black/90 backdrop-blur-2xl border border-[#4cae54]/30 rounded-2xl p-6 z-30 shadow-2xl animate-in fade-in slide-in-from-right-4 duration-300">
                  <div className="flex items-center justify-between mb-4">
                    <h3 className="text-sm font-black uppercase tracking-widest text-[#4cae54]">Quick Text Ingest</h3>
                    <button onClick={() => setShowIngestPanel(false)} className="text-slate-500 hover:text-white transition-colors">
                      <span className="material-symbols-outlined">close</span>
                    </button>
                  </div>
                  <input
                    value={ingestTitle}
                    onChange={(e) => setIngestTitle(e.target.value)}
                    placeholder="Content title..."
                    className="w-full bg-white/5 border border-white/10 rounded-lg px-3 py-2 text-sm text-white placeholder:text-slate-500 outline-none focus:border-[#4cae54]/50 mb-3"
                  />
                  <textarea
                    value={ingestText}
                    onChange={(e) => setIngestText(e.target.value)}
                    placeholder="Paste course content here..."
                    rows={6}
                    className="w-full bg-white/5 border border-white/10 rounded-lg px-3 py-2 text-sm text-white placeholder:text-slate-500 outline-none focus:border-[#4cae54]/50 resize-none mb-3"
                  />
                  <button
                    onClick={handleQuickIngest}
                    disabled={!ingestText || isIngesting}
                    className="w-full py-3 bg-[#4cae54] hover:bg-[#4cae54]/80 disabled:opacity-30 text-white text-xs font-black uppercase tracking-widest rounded-xl transition-all"
                  >
                    {isIngesting ? 'Processing...' : 'Ingest Content'}
                  </button>
                </div>
              )}
          </div>
        </main>
      </div>
    </ProtectedRoute>
  );
}
