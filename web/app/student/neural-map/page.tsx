"use client";

import React, { useState, useEffect } from "react";
import Link from "next/link";
import dynamic from "next/dynamic";
import { useAuth } from "../../context/AuthContext";
import UserDropdown from "../../components/UserDropdown";
import StudentSidebar from "../../components/StudentSidebar";
import { supabase } from "../../../lib/supabase";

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

interface SavedMap {
  id: string;
  name: string;
  classes: string[];
  classIds: string[];
  graph: GraphData;
  timestamp: number;
  orphaned?: boolean;
}

export default function StudentNeuralMapPage() {
  const { user, token } = useAuth();
  const [graphData, setGraphData] = useState<GraphData>({ nodes: [], links: [] });
  const [masteryData, setMasteryData] = useState<Record<string, number>>({});
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [selectedNode, setSelectedNode] = useState<GraphNode | null>(null);
  const [filter, setFilter] = useState('all');
  const [broadcastAlert, setBroadcastAlert] = useState<{label: string, teacher: string} | null>(null);
  const [savedMaps, setSavedMaps] = useState<SavedMap[]>([]);
  const [activeMapId, setActiveMapId] = useState<string | null>(null);

  const [status, setStatus] = useState({ online: false, nodes: 0, latency: 0.2 });
  const API_URL = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';

  const fetchStatus = async () => {
    try {
      const res = await fetch(`${API_URL}/`);
      if (res.ok) {
        const data = await res.json();
        setStatus({
          online: data.status === 'online',
          nodes: data.nodes || 0,
          latency: 0.2
        });
      }
    } catch {
      setStatus(prev => ({ ...prev, online: false }));
    }
  };

  useEffect(() => {
    const fetchData = async () => {
      try {
        // Removed fetch to global teacher graph to ensure student view isolation
        let graph = { nodes: [], links: [] };

        let mastery: Record<string, number> = {};
        if (user?.id) {
          const masteryRes = await fetch(`${API_URL}/mastery/${user.id}`);
          if (masteryRes.ok) {
            const mData = await masteryRes.json();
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
    fetchStatus();

    // FIX 3: Load saved personal maps from localStorage
    const deletedIds = JSON.parse(localStorage.getItem('reso_deleted_classes') || '[]');
    const joinedClasses = JSON.parse(localStorage.getItem('student_joined_classes') || '[]');
    const joinedIds = new Set(joinedClasses.map((c: any) => String(c.id)));
    const maps: SavedMap[] = [];
    for (let i = 0; i < localStorage.length; i++) {
      const key = localStorage.key(i);
      if (key && key.startsWith('student_saved_map_')) {
        try {
          const raw = JSON.parse(localStorage.getItem(key) || '');
          // FIX 4: Flag maps whose source classes were deleted
          const orphaned = raw.classIds?.some((cid: string) => 
            deletedIds.includes(cid) || (joinedIds.size > 0 && !joinedIds.has(cid))
          ) || false;
          maps.push({ ...raw, orphaned });
        } catch (e) { /* skip corrupt entries */ }
      }
    }
    maps.sort((a, b) => b.timestamp - a.timestamp);
    setSavedMaps(maps);
    
    // Poll status every 30s
    const statusInterval = setInterval(fetchStatus, 30000);

    // Fetch missed broadcasts for offline sync
    const fetchBroadcasts = async () => {
      try {
        const res = await fetch(`${API_URL}/broadcasts`);
        if (res.ok) {
          const broadcasts = await res.json();
          if (broadcasts.length > 0) {
            const latest = broadcasts[broadcasts.length - 1];
            setBroadcastAlert({ label: latest.label, teacher: latest.teacher });
            
            // If the broadcast has node data, merge it
            if (latest.node_data) {
              setGraphData(current => {
                const exists = current.nodes.find(n => n.id === latest.node_id);
                if (exists) {
                  setSelectedNode(exists);
                  return current;
                }
                const newNode: GraphNode = {
                  id: latest.node_id,
                  name: latest.node_data.name || latest.node_data.label,
                  label: latest.node_data.label || latest.node_data.name,
                  val: latest.node_data.val || 12,
                  color: '#00bfff',
                  ...latest.node_data
                };
                setSelectedNode(newNode);
                return {
                  nodes: [...current.nodes, newNode],
                  links: current.links
                };
              });
            }
            
            setTimeout(() => setBroadcastAlert(null), 8000);
          }
        }
      } catch { /* non-critical */ }
    };
    fetchBroadcasts();

    // Subscribe to Realtime Broadcasts
    const channel = supabase.channel('pedagogical-broadcasts')
      .on('broadcast', { event: 'node-highlight' }, (payload) => {
        console.log('Received Broadcast:', payload);
        const { node_id, label, teacher, node_data } = payload.payload;
        
        // Merge node into graph if missing, then highlight
        setGraphData(current => {
          const existingNode = current.nodes.find(n => n.id === node_id);
          
          if (existingNode) {
            // Node exists — just highlight it
            setSelectedNode(existingNode);
          } else if (node_data) {
            // Node doesn't exist locally — inject it into the graph
            const newNode: GraphNode = {
              id: node_data.id,
              name: node_data.name || node_data.label,
              label: node_data.label || node_data.name,
              val: node_data.val || 12,
              color: '#00bfff', // Broadcast nodes get a distinct cyan color
              ...node_data
            };
            const updated = {
              nodes: [...current.nodes, newNode],
              links: current.links
            };
            setSelectedNode(newNode);
            setBroadcastAlert({ label, teacher });
            setTimeout(() => setBroadcastAlert(null), 8000);
            return updated;
          }
          
          setBroadcastAlert({ label, teacher });
          setTimeout(() => setBroadcastAlert(null), 8000);
          return current;
        });
      })
      .subscribe();

    return () => {
      supabase.removeChannel(channel);
      clearInterval(statusInterval);
    };
  }, [API_URL, user]);

  // Parallax effect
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

  // FIX 3: Load a saved personal map into the viewer
  const handleLoadSavedMap = (map: SavedMap) => {
    setGraphData(map.graph);
    setActiveMapId(map.id);
    setError('');
    setLoading(false);
  };

  // FIX: Delete a saved personal map
  const handleDeleteMap = (e: React.MouseEvent, mapId: string) => {
    e.preventDefault();
    e.stopPropagation();
    
    if (confirm('Are you sure you want to delete this synthesized map?')) {
      localStorage.removeItem(`student_saved_map_${mapId}`);
      setSavedMaps(prev => prev.filter(m => m.id !== mapId));
      if (activeMapId === mapId) {
        setActiveMapId(null);
      }
    }
  };

  const nodeCount = graphData.nodes.length;
  const linkCount = graphData.links.length;

  return (
    <div className="bg-surface text-on-surface selection:bg-primary/30 selection:text-primary min-h-screen">
      <div className="fixed inset-0 bg-fixed-image -z-20"></div>
      <div className="fixed inset-0 bg-[radial-gradient(circle_at_50%_50%,rgba(76,174,84,0.1),transparent_70%)] pointer-events-none -z-10 animate-pulse-slow"></div>

      <div className="flex min-h-screen">
        <StudentSidebar />

        <main className="flex-1 flex flex-col min-w-0 min-h-screen relative">
          {/* Realtime Broadcast Alert */}
          {broadcastAlert && (
            <div className="fixed top-24 left-1/2 -translate-x-1/2 z-[100] animate-in fade-in slide-in-from-top-4 duration-500">
              <div className="bg-blue-600/20 backdrop-blur-xl border border-blue-400/50 p-4 rounded-2xl shadow-2xl flex items-center gap-4 max-w-md">
                <div className="w-12 h-12 rounded-full bg-blue-500 flex items-center justify-center animate-pulse">
                  <span className="material-symbols-outlined text-white">campaign</span>
                </div>
                <div>
                  <p className="text-[10px] text-blue-300 uppercase font-bold tracking-widest">Faculty Broadcast</p>
                  <h3 className="text-white font-bold">{broadcastAlert.teacher} is highlighting:</h3>
                  <p className="text-blue-100 text-sm">{broadcastAlert.label}</p>
                </div>
                <button 
                  onClick={() => setBroadcastAlert(null)}
                  className="ml-2 text-white/50 hover:text-white"
                >
                  <span className="material-symbols-outlined">close</span>
                </button>
              </div>
            </div>
          )}

          <header className="sticky top-0 w-full z-50 header-glass">
            <div className="flex items-center px-8 md:px-16 py-6 max-w-[1920px] mx-auto w-full justify-end relative">
              <div className="flex items-center gap-6">
                <Link href="/student/neural-map#saved" className="w-10 h-10 rounded-xl bg-white/5 border border-white/10 flex items-center justify-center text-white/40 hover:text-primary hover:border-primary/40 hover:bg-primary/5 transition-all group" title="Saved Connections">
                  <span className="material-symbols-outlined text-[20px] group-hover:animate-pulse">inventory_2</span>
                </Link>
                <UserDropdown />
              </div>
            </div>
          </header>

          <div className="flex-1 px-8 md:px-12 pt-16 pb-32">
            <div className="max-w-6xl w-full mx-auto">
              <div className="flex justify-between items-start mb-10 flex-wrap gap-6">
                <div>
                  <h1 className="text-5xl font-headline font-extralight tracking-tighter text-white mb-3">
                    Multiresoclass <span className="text-primary font-bold">Connection Network</span>
                  </h1>
                  <p className="text-on-surface-variant text-lg font-light tracking-wide opacity-80">
                    High-fidelity interaction graph — nodes & links with electric pulse visualization
                  </p>
                </div>
              </div>

              {/* LIVE 3D GRAPH - RE-SKINNED FOR NEON DESIGN */}
              {activeMapId ? (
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
                ) : (
                  <ForceGraph3D
                    graphData={graphData}
                    nodeLabel={(node: any) => {
                      const score = masteryData[String(node.id)] || 0;
                      return `${node.name || node.label || `Node ${node.id}`} — Progress: ${Math.round(score * 100)}%`;
                    }}
                    linkLabel={(link: any) => {
                      return `Resonance: <span style="color: #39FF14; font-weight: bold;">${link.resonance || 0}%</span>`;
                    }}
                    nodeColor={(node: any) => {
                      if (selectedNode && node.id === selectedNode.id) return '#FFFFFF';
                      const score = masteryData[String(node.id)] || 0;
                      if (score >= 0.8) return '#39FF14'; 
                      if (score > 0) return '#00E5FF';   
                      return '#FFFFFF';                 
                    }}
                    nodeVal={(node: any) => {
                      const score = masteryData[String(node.id)] || 0;
                      return 12 + (score * 24); 
                    }}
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
             
                <div className="absolute top-6 right-6 flex gap-4 z-10">
                  <div className="bg-black/60 px-4 py-2 rounded-lg border border-white/10 backdrop-blur-xl">
                    <span className="text-[10px] font-black uppercase tracking-widest text-white/50">Nodes: </span>
                    <span className="text-[10px] font-black text-[#39FF14]">{nodeCount}</span>
                  </div>
                </div>

                {/* FLOATING NODE DETAIL PANEL - inside graph container for proper absolute positioning */}
                {selectedNode && (
                  <div className="absolute top-24 right-8 w-80 bg-black/80 backdrop-blur-2xl border border-[#39FF14]/30 rounded-3xl p-6 z-30 shadow-2xl animate-in fade-in slide-in-from-right-4 duration-300">
                    <div className="flex items-center justify-between mb-6">
                      <div className="flex items-center gap-2">
                        <div className="w-2 h-2 rounded-full bg-[#39FF14] animate-pulse"></div>
                        <h3 className="text-[10px] font-black uppercase tracking-[0.2em] text-[#39FF14]">Node Inspection</h3>
                      </div>
                      <button onClick={() => setSelectedNode(null)} className="text-white/30 hover:text-white transition-colors">
                        <span className="material-symbols-outlined text-sm">close</span>
                      </button>
                    </div>

                    <h2 className="text-xl font-bold text-white mb-2 leading-tight">
                      {selectedNode.name || selectedNode.label || `Concept ${selectedNode.id}`}
                    </h2>
                    
                    <div className="flex items-center gap-2 mb-6">
                      <span className="text-[10px] font-black uppercase tracking-wider text-white/40">Resonance Level:</span>
                      <span className="text-[10px] font-black text-[#39FF14]">
                        {Math.round((masteryData[String(selectedNode.id)] || 0) * 100)}%
                      </span>
                    </div>

                    <div className="space-y-3 mb-8">
                      <div className="p-3 bg-white/5 rounded-xl border border-white/10">
                        <p className="text-[10px] text-white/50 uppercase tracking-widest mb-1">Pedagogical Type</p>
                        <p className="text-xs font-bold text-white uppercase">{String(selectedNode.type || 'Theory')}</p>
                      </div>
                    </div>

                    <div className="grid grid-cols-2 gap-3">
                      <Link 
                        href={`/student/quiz?node=${selectedNode.id}`} 
                        className="flex flex-col items-center justify-center p-4 bg-[#39FF14]/10 border border-[#39FF14]/30 rounded-2xl hover:bg-[#39FF14]/20 transition-all group"
                      >
                        <span className="material-symbols-outlined text-[#39FF14] mb-2 group-hover:scale-110 transition-transform">quiz</span>
                        <span className="text-[9px] font-black uppercase tracking-widest text-white">Quiz</span>
                      </Link>
                      <Link 
                        href={`/student/exercises?node=${selectedNode.id}`}
                        className="flex flex-col items-center justify-center p-4 bg-[#00E5FF]/10 border border-[#00E5FF]/30 rounded-2xl hover:bg-[#00E5FF]/20 transition-all group"
                      >
                        <span className="material-symbols-outlined text-[#00E5FF] mb-2 group-hover:scale-110 transition-transform">exercise</span>
                        <span className="text-[9px] font-black uppercase tracking-widest text-white">Practice Exercises</span>
                      </Link>
                    </div>
                  </div>
                )}
                </div>
              ) : (
                <div className="glass-panel rounded-[2.5rem] p-12 flex flex-col items-center justify-center border-white/10 shadow-3xl bg-black/20 min-h-[400px]">
                  <div className="w-20 h-20 rounded-full bg-primary/10 flex items-center justify-center mb-6 border border-primary/20">
                    <span className="material-symbols-outlined text-4xl text-primary animate-pulse">hub</span>
                  </div>
                  <h2 className="text-2xl font-bold text-white mb-2">Select a Connection Network</h2>
                  <p className="text-white/50 text-center max-w-md">
                    Choose one of your synthesized multi-resoclass maps from the grid below to visualize its cross-resonance field.
                  </p>
                </div>
              )}

              {/* Saved Personal Connections Grid */}
              <div className="mt-10" id="saved">
                <h2 className="text-2xl font-headline font-bold text-white mb-6 tracking-tight">
                  Saved <span className="text-primary">Connections</span>
                </h2>
              {savedMaps.length > 0 ? (
                <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
                  {savedMaps.map((map) => (
                    <div
                      key={map.id}
                      onClick={() => handleLoadSavedMap(map)}
                      className={`glass-panel p-6 rounded-2xl border text-left transition-all duration-300 hover:scale-[1.02] group cursor-pointer ${
                        activeMapId === map.id
                          ? 'border-primary/50 bg-primary/10 shadow-[0_0_20px_rgba(76,174,84,0.2)]'
                          : map.orphaned
                            ? 'border-orange-500/30 bg-orange-500/5 hover:border-orange-500/50'
                            : 'border-white/10 hover:border-primary/30 hover:bg-white/5'
                      }`}
                    >
                      <div className="flex items-start justify-between mb-3">
                        <div className="flex items-center gap-3">
                          <div className="w-10 h-10 rounded-xl bg-primary/10 flex items-center justify-center border border-primary/20">
                            <span className="material-symbols-outlined text-primary text-xl">hub</span>
                          </div>
                          <div className="flex flex-col gap-1">
                            {map.orphaned && (
                              <span className="text-[8px] font-black uppercase tracking-widest text-orange-400 bg-orange-500/10 px-2 py-1 rounded-full border border-orange-500/20 w-fit">
                                Source Unavailable
                              </span>
                            )}
                            {activeMapId === map.id && (
                              <span className="text-[8px] font-black uppercase tracking-widest text-primary bg-primary/10 px-2 py-1 rounded-full border border-primary/20 w-fit">
                                Active
                              </span>
                            )}
                          </div>
                        </div>
                        
                        <button 
                          onClick={(e) => handleDeleteMap(e, map.id)}
                          className="w-8 h-8 rounded-lg flex items-center justify-center bg-red-500/10 hover:bg-red-500/20 text-red-400 border border-red-500/20 transition-all opacity-0 group-hover:opacity-100 relative z-10"
                        >
                          <span className="material-symbols-outlined text-sm">delete</span>
                        </button>
                      </div>
                      <h3 className="text-sm font-bold text-white group-hover:text-primary transition-colors mb-2 truncate">{map.name}</h3>
                      <div className="flex items-center gap-4 text-[10px] text-white/40 font-bold uppercase tracking-widest">
                        <span>{map.graph.nodes.length} nodes</span>
                        <span>{map.graph.links.length} links</span>
                      </div>
                      <div className="mt-3 flex flex-wrap gap-1">
                        {map.classes.slice(0, 3).map((cls, i) => (
                          <span key={i} className="text-[8px] font-bold uppercase tracking-wider text-white/30 bg-white/5 px-2 py-0.5 rounded-full truncate max-w-[120px]">{cls}</span>
                        ))}
                        {map.classes.length > 3 && (
                          <span className="text-[8px] font-bold text-white/20">+{map.classes.length - 3}</span>
                        )}
                      </div>
                      <div className="mt-3 text-[9px] text-white/20 font-bold">
                        {new Date(map.timestamp).toLocaleDateString()} • {new Date(map.timestamp).toLocaleTimeString()}
                      </div>
                    </div>
                  ))}
                </div>
              ) : (
                <div className="glass-panel rounded-2xl p-10 flex flex-col items-center justify-center border-white/10 bg-white/[0.02]">
                  <span className="material-symbols-outlined text-4xl text-white/20 mb-4">inventory_2</span>
                  <p className="text-white/40 text-sm font-bold uppercase tracking-widest mb-4">No Saved Connections Yet</p>
                  <p className="text-white/25 text-xs text-center max-w-sm mb-6">
                    Go to your Resoclasses, select multiple classes, and trigger a cross-resonance synthesis to create your first connection map.
                  </p>
                  <Link href="/student/resoclasses" className="px-6 py-3 bg-primary/10 border border-primary/30 rounded-xl text-primary text-xs font-bold uppercase tracking-widest hover:bg-primary/20 transition-all">
                    Browse Resoclasses
                  </Link>
                </div>
              )}
              </div>
            </div>
          </div>
        </main>
      </div>

   
    </div>
  );
}
