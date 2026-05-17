'use client';

import React, { useState, useEffect, useRef } from 'react';
import ProtectedRoute from '../components/Auth/ProtectedRoute';
import { useAuth } from '../context/AuthContext';
import { useRouter, usePathname } from 'next/navigation';
import Link from 'next/link';
import dynamic from 'next/dynamic';
import UserDropdown from '../components/UserDropdown';
import { supabase } from '../../lib/supabase';

import TeacherSidebar from '../components/TeacherSidebar';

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

  const API_URL = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:5000';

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
      const API_URL = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:5000';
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

  const graphRef = useRef<any>(null);

  useEffect(() => {
    if (graphRef.current && filteredGraphData.links.length > 0) {
      graphRef.current.d3Force('link').distance((link: any) => {
        const baseDist = 150;
        const strength = link.value || 0.5;
        // Make distance even bigger: High resonance ~45, Low resonance ~180
        return Math.max(45, baseDist * (1.5 - strength));
      });
      graphRef.current.d3ReheatSimulation();
    }
  }, [filteredGraphData]);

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
      <div className="bg-surface text-on-surface selection:bg-primary/30 selection:text-primary min-h-screen overflow-x-hidden">
        {/* Background Layers */}
        <div className="fixed inset-0 bg-fixed-image -z-20"></div>
        <div className="fixed inset-0 bg-[radial-gradient(circle_at_50%_50%,rgba(76,174,84,0.1),transparent_70%)] pointer-events-none -z-10 animate-pulse-slow"></div>

        <div className="flex min-h-screen">
          {/* SideNavBar */}
          <TeacherSidebar />

          {/* Main Workspace */}
          <main className="flex-1 flex flex-col min-w-0 min-h-screen relative">
            {/* TopAppBar */}
            <header className="sticky top-0 w-full z-50 header-glass">
              <div className="flex items-center px-8 md:px-16 py-6 max-w-[1920px] mx-auto w-full justify-between">
                <div className="flex items-center gap-6">
                   <div className="flex items-center gap-2">
                    <span className={`w-2 h-2 rounded-full ${engineStats.status === 'online' ? 'bg-primary shadow-[0_0_10px_#4cae54]' : 'bg-red-500'} animate-pulse`}></span>
                    <h2 className="text-[10px] font-black tracking-[0.2em] text-white uppercase">ENGINE: {engineStats.status}</h2>
                  </div>
                </div>
                <div className="flex items-center gap-8">
                  <nav className="hidden md:flex items-center gap-6">
                    <div className="flex flex-col items-end">
                      <span className="text-[8px] text-white/30 font-black uppercase tracking-widest">Active Nodes</span>
                      <span className="text-xs font-bold text-primary">{engineStats.nodes}</span>
                    </div>
                  </nav>
                  <UserDropdown />
                </div>
              </div>
            </header>

          <div className="flex-1 relative overflow-hidden" style={{ height: 'calc(100vh - 88px)' }}>
            <ForceGraph3D
              ref={graphRef}
              graphData={filteredGraphData}
              nodeLabel={(node: any) => node.label || node.name || `Node ${node.id}`}
              nodeColor={(node: any) => {
                if (selectedNode && node.id === selectedNode.id) return '#ffffff';
                return node.group === 1 ? '#4cae54' : '#00e5ff';
              }}
              backgroundColor="rgba(0,0,0,0)"
              linkColor={() => 'rgba(76, 174, 84, 0.2)'}
              linkLabel={(link: any) => {
                const score = link.value ? (link.value * 100).toFixed(1) : 0;
                return `Resonance Score: ${score}%`;
              }}
              linkHoverPrecision={10}
              nodeVal={(node: any) => node.val || 12}
              linkDirectionalParticles={4}
              linkDirectionalParticleSpeed={0.005}
              linkDirectionalParticleWidth={2}
              linkDirectionalParticleColor={() => '#4cae54'}
              onNodeClick={(node: any) => setSelectedNode(node)}
              width={typeof window !== 'undefined' ? window.innerWidth - 288 : 800}
              height={typeof window !== 'undefined' ? window.innerHeight - 88 : 700}
            />

            {/* Floating Selection Panel */}
            {selectedNode && (
              <div className="absolute top-24 right-8 w-80 glass-panel p-6 z-30 shadow-2xl animate-in fade-in zoom-in duration-300">
                <div className="flex items-center justify-between mb-4">
                  <div className="flex items-center gap-2">
                    <div className="w-2 h-2 rounded-full bg-primary shadow-[0_0_10px_#4cae54] animate-pulse"></div>
                    <h3 className="text-[10px] font-black uppercase tracking-widest text-primary">Intelligence Node</h3>
                  </div>
                  <button onClick={() => setSelectedNode(null)} className="text-white/20 hover:text-white transition-colors">
                    <span className="material-symbols-outlined text-xl">close</span>
                  </button>
                </div>
                <h2 className="text-xl font-headline font-bold text-white mb-6 leading-tight">{selectedNode.label || selectedNode.name}</h2>
                <div className="space-y-4 mb-8">
                  <div className="p-4 bg-white/5 rounded-2xl border border-white/10">
                    <p className="text-[9px] text-white/30 uppercase tracking-widest mb-1.5 font-black">Origin Asset</p>
                    <p className="text-xs font-bold text-white truncate">{selectedNode.filename || 'Direct Ingestion'}</p>
                  </div>
                  <div className="p-4 bg-white/5 rounded-2xl border border-white/10">
                    <p className="text-[9px] text-white/30 uppercase tracking-widest mb-1.5 font-black">Resonance Vector</p>
                    <p className="text-xs font-bold text-primary uppercase tracking-wider">{selectedNode.type || 'Theoretical'}</p>
                  </div>
                  <div className="p-4 bg-white/5 rounded-2xl border border-white/10">
                     <p className="text-[9px] text-white/30 uppercase tracking-widest mb-1.5 font-black">Connected Nodes</p>
                     <div className="max-h-32 overflow-y-auto custom-scrollbar pr-2 mt-2 space-y-2">
                       {(() => {
                         const connections = new Map();
                         filteredGraphData.links.forEach((l: any) => {
                           const sId = l.source && typeof l.source === 'object' ? l.source.id : l.source;
                           const tId = l.target && typeof l.target === 'object' ? l.target.id : l.target;
                           if (String(sId) === String(selectedNode.id)) {
                             connections.set(String(tId), l.value);
                           } else if (String(tId) === String(selectedNode.id)) {
                             connections.set(String(sId), l.value);
                           }
                         });
                         
                         const uniqueConns = Array.from(connections.entries());
                         
                         if (uniqueConns.length === 0) {
                           return <span className="text-[10px] text-white/40 italic">No strong connections yet.</span>;
                         }

                         return uniqueConns.map(([otherNodeId, value], idx) => {
                           const otherNode = filteredGraphData.nodes.find((n: any) => String(n.id) === String(otherNodeId));
                           const score = value ? (value * 100).toFixed(1) : 0;
                           return (
                             <div key={idx} className="flex flex-col gap-1 pb-2 border-b border-white/5 last:border-0 last:pb-0">
                                <span className="text-[10px] text-white/80 font-medium truncate">{otherNode?.label || otherNode?.name || `Node ${otherNodeId}`}</span>
                                <span className="text-[9px] text-primary font-black tracking-widest uppercase">Score: {score}%</span>
                             </div>
                           );
                         });
                       })()}
                     </div>
                  </div>
                </div>
                <button 
                  id="broadcast-btn"
                  onClick={() => handleBroadcast(selectedNode)}
                  className="w-full py-4 bg-primary hover:bg-primary/90 text-on-primary text-[10px] font-black uppercase tracking-[0.3em] rounded-xl transition-all flex items-center justify-center gap-3 shadow-[0_0_20px_rgba(76,174,84,0.3)]"
                >
                  <span className="material-symbols-outlined text-lg">broadcast_on_home</span>
                  Broadcast Node
                </button>
              </div>
            )}

            {/* Search Overlay */}
            <div className="absolute top-8 left-8 flex gap-3 w-full max-w-xl z-10">
              <div className="flex-1 flex items-center gap-4 bg-black/40 backdrop-blur-3xl border border-white/10 rounded-2xl px-6 h-14 shadow-2xl group focus-within:border-primary/40 transition-all">
                <span className="material-symbols-outlined text-primary/40 group-focus-within:text-primary transition-colors">search</span>
                <input 
                  className="bg-transparent border-none focus:ring-0 text-sm w-full placeholder:text-white/10 outline-none text-white font-medium" 
                  placeholder="Search Neural Network..." 
                  type="text"
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                />
              </div>
            </div>

            {/* Bottom Global Actions */}
            <div className="absolute bottom-8 left-1/2 -translate-x-1/2 flex items-center gap-3 p-2.5 bg-black/40 backdrop-blur-3xl border border-white/10 rounded-3xl shadow-2xl z-30">
              <button 
                onClick={() => setShowUploadPanel(!showUploadPanel)}
                className="flex items-center gap-3 px-8 py-4 bg-primary hover:bg-primary/90 text-on-primary rounded-2xl transition-all group shadow-[0_0_30px_rgba(76,174,84,0.2)]"
              >
                <span className="material-symbols-outlined text-xl group-hover:scale-110 transition-transform">upload_file</span>
                <span className="text-[11px] font-black uppercase tracking-[0.2em]">Ingest Assets</span>
              </button>
              <div className="h-8 w-px bg-white/10 mx-1"></div>
              <button 
                onClick={() => setShowIngestPanel(!showIngestPanel)}
                className="flex items-center gap-3 px-8 py-4 bg-white/5 hover:bg-white/10 border border-white/10 text-white rounded-2xl transition-all group"
              >
                <span className="material-symbols-outlined text-primary/60 group-hover:rotate-12 transition-transform text-xl">edit_note</span>
                <span className="text-[11px] font-black uppercase tracking-[0.2em]">Synthesis</span>
              </button>
            </div>

            {/* Modals - Polished Glassmorphism */}
            {showUploadPanel && (
              <div className="absolute top-28 left-8 w-[420px] glass-panel border-primary/30 p-8 z-40 shadow-2xl animate-in fade-in slide-in-from-left-4 duration-300">
                <div className="flex items-center justify-between mb-6">
                  <h3 className="text-[11px] font-black uppercase tracking-widest text-primary">Asset Ingestion Pipeline</h3>
                  <button onClick={() => { setShowUploadPanel(false); setUploadResults([]); }} className="text-white/20 hover:text-white transition-colors">
                    <span className="material-symbols-outlined text-xl">close</span>
                  </button>
                </div>
                
                <div
                  onDragOver={(e) => { e.preventDefault(); setIsDragOver(true); }}
                  onDragLeave={() => setIsDragOver(false)}
                  onDrop={handleDrop}
                  className={`border-2 border-dashed rounded-[1.5rem] p-10 text-center transition-all cursor-pointer mb-6
                    ${isDragOver ? 'border-primary bg-primary/10 scale-[0.98]' : 'border-white/10 hover:border-primary/40 bg-white/[0.03]'}`}
                  onClick={() => document.getElementById('file-input-teacher')?.click()}
                >
                  <span className="material-symbols-outlined text-5xl text-primary/40 mb-4 block animate-float">{isDragOver ? 'download' : 'cloud_upload'}</span>
                  <p className="text-[11px] text-white/70 font-black uppercase tracking-widest">{isDragOver ? 'Release to Ingest' : 'Drag & Drop Data Nodes'}</p>
                  <input id="file-input-teacher" type="file" multiple onChange={handleFileSelect} className="hidden" />
                </div>

                {uploadFiles.length > 0 && (
                  <div className="mb-6 space-y-2 max-h-40 overflow-y-auto custom-scrollbar px-2">
                    {uploadFiles.map((f, i) => (
                      <div key={i} className="flex items-center justify-between bg-white/5 rounded-xl px-4 py-3 border border-white/10">
                        <div className="flex items-center gap-3 min-w-0">
                          <span className="material-symbols-outlined text-primary/60">description</span>
                          <span className="text-xs text-white/80 font-medium truncate">{f.name}</span>
                        </div>
                        <button onClick={() => setUploadFiles(uploadFiles.filter((_, j) => j !== i))} className="text-white/20 hover:text-red-500 transition-colors">
                          <span className="material-symbols-outlined text-sm font-black">close</span>
                        </button>
                      </div>
                    ))}
                  </div>
                )}

                <button
                  onClick={handleFileUpload}
                  disabled={uploadFiles.length === 0 || isUploading}
                  className="w-full py-4 bg-primary hover:bg-primary/90 disabled:opacity-30 disabled:cursor-not-allowed text-on-primary text-[10px] font-black uppercase tracking-[0.3em] rounded-xl transition-all flex items-center justify-center gap-3"
                >
                  {isUploading ? <span className="animate-spin material-symbols-outlined">sync</span> : <span className="material-symbols-outlined">rocket_launch</span>}
                  {isUploading ? 'SYNCHRONIZING...' : `INITIALIZE INGESTION (${uploadFiles.length})`}
                </button>
              </div>
            )}

            {showIngestPanel && (
              <div className="absolute top-28 left-8 w-[420px] glass-panel border-primary/30 p-8 z-40 shadow-2xl animate-in fade-in slide-in-from-left-4 duration-300">
                <div className="flex items-center justify-between mb-6">
                  <h3 className="text-[11px] font-black uppercase tracking-widest text-primary">Knowledge Synthesis</h3>
                  <button onClick={() => setShowIngestPanel(false)} className="text-white/20 hover:text-white transition-colors">
                    <span className="material-symbols-outlined text-xl">close</span>
                  </button>
                </div>
                <div className="space-y-4">
                  <input
                    value={ingestTitle}
                    onChange={(e) => setIngestTitle(e.target.value)}
                    placeholder="Synthesis Title..."
                    className="w-full bg-white/5 border border-white/10 rounded-xl px-4 py-3.5 text-sm text-white placeholder:text-white/20 outline-none focus:border-primary/40 transition-all"
                  />
                  <textarea
                    value={ingestText}
                    onChange={(e) => setIngestText(e.target.value)}
                    placeholder="Enter raw knowledge for extraction..."
                    rows={8}
                    className="w-full bg-white/5 border border-white/10 rounded-2xl px-4 py-4 text-sm text-white placeholder:text-white/20 outline-none focus:border-primary/40 resize-none custom-scrollbar"
                  />
                  <button
                    onClick={handleQuickIngest}
                    disabled={!ingestText || isIngesting}
                    className="w-full py-4 bg-primary hover:bg-primary/90 disabled:opacity-30 text-on-primary text-[10px] font-black uppercase tracking-[0.3em] rounded-xl transition-all"
                  >
                    {isIngesting ? 'EXTRACTING...' : 'INITIALIZE EXTRACTION'}
                  </button>
                </div>
              </div>
            )}
          </div>
        </main>
        </div>
      </div>
    </ProtectedRoute>
  );
}
