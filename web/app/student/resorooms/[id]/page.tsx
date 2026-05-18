"use client";

import React, { useEffect, useState, useRef, useMemo } from "react";
import Link from "next/link";
import { useParams, useRouter, usePathname } from "next/navigation";
import dynamic from "next/dynamic";
import UserDropdown from "../../../components/UserDropdown";
import ProtectedRoute from "../../../components/Auth/ProtectedRoute";
import { sanitizeAIResponse, extractResponseText } from "../../../utils/sanitizeResponse";
import { useAuth } from "../../../context/AuthContext";
import NodeInfoPanel from "../../../components/NodeInfoPanel";
import { normalizeGraphData } from "../../../utils/normalizeGraph";

const ForceGraph3D = dynamic(() => import('react-force-graph-3d'), { ssr: false });

interface Message {
  role: 'user' | 'assistant' | 'system';
  content: string;
}

interface GeneratedItem {
  id: string;
  title: string;
  type: 'quiz' | 'audio' | 'flashcards' | 'summary' | 'analysis' | 'exercise';
  sourceCount: number;
  date: string;
  data?: any;
}

export default function StudentResoroomResonancePage() {
  const params = useParams();
  const id = params?.id;
  const router = useRouter();
  const pathname = usePathname();
  const { user } = useAuth();
  const API_URL = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';
  
  const [resoroom, setResoroom] = useState<any>(null);
  const [files, setFiles] = useState<any[]>([]);
  const [selectedFiles, setSelectedFiles] = useState<Set<number>>(new Set());
  const [chatInput, setChatInput] = useState('');
  const [messages, setMessages] = useState<Message[]>([
    { role: 'assistant', content: 'Resonance Engine synchronized. Intelligence synthesis is active across your private node. How shall we proceed with the data extraction?' }
  ]);
  
  const [generatedItems, setGeneratedItems] = useState<GeneratedItem[]>([
    { id: '1', title: 'Sécurité des bases de données', type: 'audio', sourceCount: 1, date: 'Il y a 120 j' },
    { id: '4', title: 'Sécurité Quiz', type: 'quiz', sourceCount: 1, date: 'Il y a 120 j' },
    { id: '7', title: 'Cryptographie Flashcards', type: 'flashcards', sourceCount: 1, date: 'Il y a 120 j' }
  ]);

  const [isLeftSidebarOpen, setIsLeftSidebarOpen] = useState(true);
  const [isRightSidebarOpen, setIsRightSidebarOpen] = useState(true);
  const [showGraph, setShowGraph] = useState(false);
  const [isGenerated, setIsGenerated] = useState(false);
  const [isGenerating, setIsGenerating] = useState(false);

  // Interactive Flashcard Player State
  const [showFlashcardPlayer, setShowFlashcardPlayer] = useState(false);
  const [activeDeck, setActiveDeck] = useState<any[]>([]);
  const [currentCardIdx, setCurrentCardIdx] = useState(0);
  const [isCardFlipped, setIsCardFlipped] = useState(false);
  const [isDragOver, setIsDragOver] = useState(false);
  const [graphData, setGraphData] = useState<{ nodes: any[]; links: any[] }>({ nodes: [], links: [] });
  const [selectedNode, setSelectedNode] = useState<any>(null);
  const graphRef = useRef<any>(null);

  // Normalize graph data before rendering to prevent D3 tick crashes
  // on non-sequential node IDs from the backend or localStorage
  const normalizedGraphData = useMemo(() => normalizeGraphData(graphData), [graphData]);

  useEffect(() => {
    if (showGraph && graphRef.current && graphData.links.length > 0) {
      graphRef.current.d3Force('link').distance((link: any) => {
        const baseDist = 150;
        const strength = link.value || 0.5;
        return Math.max(45, baseDist * (1.5 - strength));
      });
      graphRef.current.d3ReheatSimulation();
    }
  }, [showGraph, graphData]);

  const chatEndRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  // Load Resoroom and Assets data
  useEffect(() => {
    if (!id) return;

    const savedRooms = localStorage.getItem('reso_rooms');
    const INITIAL_ROOMS = [
      { id: '1', title: "Neural Network Synapse Mapping", img: "" },
      { id: '2', title: "Quantum Entanglement Study", img: "" }
    ];
    if (savedRooms) {
      try {
        const rooms = JSON.parse(savedRooms);
        const found = [...INITIAL_ROOMS, ...rooms].find(c => String(c.id) === String(id));
        setResoroom(found || { title: "Private Intelligence Node", id: id });
      } catch (e) {
        setResoroom(INITIAL_ROOMS.find(c => String(c.id) === String(id)) || { title: "Private Intelligence Node", id: id });
      }
    } else {
      setResoroom(INITIAL_ROOMS.find(c => String(c.id) === String(id)) || { title: "Private Intelligence Node", id: id });
    }

    // Load user-specific assets and merge with API assets
    if (user?.id) {
      const loadAssets = async () => {
        const assetsKey = `reso_assets_u${user.id}_r${id}`;
        const savedAssetsRaw = localStorage.getItem(assetsKey);
        let localAssets = [];
        if (savedAssetsRaw) {
          try {
            localAssets = JSON.parse(savedAssetsRaw);
          } catch (e) {
            console.error("Failed to parse local assets", e);
          }
        }

        let apiAssets = [];
        try {
          const apiRes = await fetch(`${API_URL}/assets?room_id=${id}`);
          if (apiRes.ok) {
            const data = await apiRes.json();
            apiAssets = (data.assets || []).map((a: any) => ({
              id: a.id,
              name: a.filename,
              size: "Unknown Size", // Backend doesn't seem to return size in list
              type: a.filename.split('.').pop()?.toUpperCase() || 'PDF'
            }));
          }
        } catch (e) {
          console.warn("API assets fetch failed", e);
        }

        // Merge (prefer local for metadata like size/type if available, but ensure API files are present)
        const mergedMap = new Map();
        [...localAssets, ...apiAssets].forEach(a => {
          mergedMap.set(a.name, { ...mergedMap.get(a.name), ...a });
        });
        const finalAssets = Array.from(mergedMap.values());
        setFiles(finalAssets);
        setSelectedFiles(new Set(finalAssets.map((_, i) => i)));
        
        // Sync back to local
        localStorage.setItem(assetsKey, JSON.stringify(finalAssets));
      };

      loadAssets();

      const itemsKey = `reso_items_u${user.id}_r${id}`;
      const savedItems = localStorage.getItem(itemsKey);
      if (savedItems) {
        try {
          const parsed = JSON.parse(savedItems);
          setGeneratedItems(parsed);
        } catch (e) {
          console.error("Failed to parse saved items", e);
        }
      }
    }
  }, [id, user?.id]);

  // Update graph data when files change
  useEffect(() => {
    // Check for persisted graph on mount
    if (!user?.id) return;
    const persistKey = `graph_u${user.id}_r${id}`;
    const savedGraph = localStorage.getItem(persistKey);
    if (savedGraph) {
      try {
        const parsed = JSON.parse(savedGraph);
        if (parsed.nodes && parsed.nodes.length > 0) {
          setGraphData(parsed);
          setIsGenerated(true);
        }
      } catch (e) { /* ignore */ }
    }

    let url = `http://localhost:8000/graph?room_id=${id}`;
    if (selectedFiles.size > 0) {
      const selectedIds = Array.from(selectedFiles).map(idx => files[idx as number]?.id).filter(Boolean).join(',');
      if (selectedIds) {
        url += `&node_ids=${selectedIds}`;
      }
    }
    
    // Fetch the shared graph from the backend using the room_id
    fetch(url)
      .then(res => res.json())
      .then(data => {
        console.log(`Graph data synced for room ${id}:`, data);
        if (data.nodes) {
          setGraphData(data);
          // Persist to localStorage
          localStorage.setItem(persistKey, JSON.stringify(data));
        }
      })
      .catch(e => console.error("Failed to load shared graph for room", e));
  }, [id, selectedFiles, user?.id, files]);

  // Poll for teacher broadcasts
  useEffect(() => {
    if (!id) return;
    
    const pollBroadcasts = async () => {
      try {
        const res = await fetch('http://localhost:8000/broadcasts');
        const data = await res.json();
        // Filter broadcasts for this room that we haven't seen
        const roomBroadcasts = data.filter((b: any) => b.room_id === id);
        if (roomBroadcasts.length > 0) {
          const lastBroadcast = roomBroadcasts[roomBroadcasts.length - 1];
          // Simple way to avoid duplicates: check last message content
          setMessages(prev => {
            const isDuplicate = prev.some(m => m.content === lastBroadcast.message && m.role === 'system');
            if (isDuplicate) return prev;
            return [...prev, { role: 'system', content: lastBroadcast.message }];
          });
        }
      } catch (e) {
        console.error("Failed to poll broadcasts", e);
      }
    };

    const interval = setInterval(pollBroadcasts, 5000);
    return () => clearInterval(interval);
  }, [id]);

  // Persist generated items whenever they change
  useEffect(() => {
    if (user?.id && id) {
      const itemsKey = `reso_items_u${user.id}_r${id}`;
      localStorage.setItem(itemsKey, JSON.stringify(generatedItems));
    }
  }, [generatedItems, user?.id, id]);

  const toggleFile = (idx: number) => {
    const next = new Set(selectedFiles);
    if (next.has(idx)) next.delete(idx);
    else next.add(idx);
    setSelectedFiles(next);
  };

  const selectAll = () => {
    if (selectedFiles.size === files.length) setSelectedFiles(new Set());
    else setSelectedFiles(new Set(files.map((_, i) => i)));
  };

  const handleSendMessage = async () => {
    if (!chatInput.trim()) return;
    const newMessage = { role: 'user' as const, content: chatInput };
    setMessages(prev => [...prev, newMessage]);
    setChatInput('');
    setIsGenerating(true);

    try {
      const selectedIds = Array.from(selectedFiles).map(idx => files[idx as number]?.id).filter(Boolean).join(',');

      const res = await fetch('http://localhost:8000/chat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ 
          message: chatInput, 
          room_id: id,
          ...(selectedIds ? { node_ids: selectedIds } : {})
        })
      });
      const data = await res.json();
      
      // Extract raw text then sanitize — guarantees zero JSON leakage
      const rawText = extractResponseText(data);
      const displayContent = sanitizeAIResponse(rawText);
      
      setMessages(prev => [...prev, { 
        role: 'assistant', 
        content: displayContent
      }]);
    } catch (e) {
      console.error(e);
      setMessages(prev => [...prev, { 
        role: 'system', 
        content: 'Error: Could not connect to Resonance Engine.' 
      }]);
    } finally {
      setIsGenerating(false);
    }
  };

  const handleDeleteFile = (idx: number | string) => {
    const updated = files.filter(f => String(f.id) !== String(idx));
    setFiles(updated);
    const assetsKey = user?.id ? `reso_assets_u${user.id}_r${id}` : `reso_assets_room_${id}`;
    localStorage.setItem(assetsKey, JSON.stringify(updated));
    // Also remove from selection if it was there
    const nextSelection = new Set(selectedFiles);
    nextSelection.delete(Number(idx));
    setSelectedFiles(nextSelection);
  };

  const handleDeleteItem = (itemId: string) => {
    if (confirm('Permanently remove this generated node?')) {
      const updated = generatedItems.filter(item => item.id !== itemId);
      setGeneratedItems(updated);
    }
  };

  const openItem = (item: GeneratedItem) => {
    if (item.type === 'flashcards' && item.data) {
      setActiveDeck(item.data);
      setCurrentCardIdx(0);
      setIsCardFlipped(false);
      setShowFlashcardPlayer(true);
    } else if (item.type === 'quiz') {
      const nodesQuery = Array.from(selectedFiles).map(idx => files[idx as number]?.id).filter(Boolean).join(',');
      router.push(`/student/quiz?node=${id}&node_ids=${nodesQuery}`);
    }
  };

  const nextCard = () => {
    if (currentCardIdx < activeDeck.length - 1) {
      setIsCardFlipped(false);
      setTimeout(() => setCurrentCardIdx(prev => prev + 1), 150);
    }
  };

  const prevCard = () => {
    if (currentCardIdx > 0) {
      setIsCardFlipped(false);
      setTimeout(() => setCurrentCardIdx(prev => prev - 1), 150);
    }
  };

  // Keyboard navigation for flashcards
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (!showFlashcardPlayer) return;
      if (e.code === 'Space') {
        e.preventDefault();
        setIsCardFlipped(prev => !prev);
      } else if (e.code === 'ArrowRight') {
        nextCard();
      } else if (e.code === 'ArrowLeft') {
        prevCard();
      } else if (e.code === 'Escape') {
        setShowFlashcardPlayer(false);
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [showFlashcardPlayer, currentCardIdx, activeDeck.length]);

  const handleGenerate = async (type: 'quiz' | 'summary' | 'flashcards' | 'audio' | 'exercise' | 'graph') => {
    setIsGenerating(true);
    const API_URL = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';

    if (selectedFiles.size === 0) {
      setMessages(prev => [...prev, { role: 'assistant', content: '⚠️ Please select at least one source node to synthesize intelligence.' }]);
      setIsGenerating(false);
      return;
    }

    if (type === 'graph') {
      setShowGraph(true);
      setIsGenerated(true);
      setMessages(prev => [...prev, { role: 'assistant', content: '🌌 **3D Resonance Map Initialized:** The engine has synthesized a spatial visualization based on your selected intelligence nodes. You can now explore the cognitive connections in 3D space.' }]);
      setIsGenerating(false);
      return;
    }

    const nodesQuery = Array.from(selectedFiles).map(idx => files[idx as number]?.id).filter(Boolean).join(',');
    
    try {
      if (type === 'quiz') {
        // Navigate to the quiz page with selected node IDs
        const newItem: GeneratedItem = {
          id: Math.random().toString(),
          title: 'Synthesized Quiz',
          type: 'quiz',
          sourceCount: selectedFiles.size,
          date: new Date().toLocaleTimeString()
        };
        setGeneratedItems([newItem, ...generatedItems]);
        router.push(`/student/quiz?node=${id}&node_ids=${nodesQuery}`);
      } else if (type === 'summary') {
        // Call /chat with a summarization prompt
        const res = await fetch(`${API_URL}/chat`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            message: 'Please provide a comprehensive summary of all the materials in this cluster. Focus on key concepts, main ideas, and their relationships.',
            room_id: String(id),
            node_ids: nodesQuery
          })
        });
        let summaryText = 'Summary generated from selected materials.';
        if (res.ok) {
          const data = await res.json();
          summaryText = sanitizeAIResponse(extractResponseText(data));
        }
        const newItem: GeneratedItem = {
          id: Math.random().toString(),
          title: 'Synthesized Guide',
          type: 'summary',
          sourceCount: selectedFiles.size,
          date: new Date().toLocaleTimeString()
        };
        setGeneratedItems([newItem, ...generatedItems]);
        // Add the summary to chat for visibility
        setMessages(prev => [...prev, { role: 'assistant', content: `📝 **Study Guide Generated:**\n\n${summaryText}` }]);
      } else if (type === 'flashcards') {
        // Use quiz endpoint with fewer questions to create flashcard-style content
        const res = await fetch(`${API_URL}/quiz/0?node_ids=${nodesQuery}&num_questions=8`);
        if (res.ok) {
          const data = await res.json();
          const questions = data.questions || [];
          const flashcardText = questions.map((q: any, i: number) => 
            `**Card ${i + 1}:** ${q.question}\n➜ ${q.correct_answer || q.answer || 'See notes'}`
          ).join('\n\n');
          
          const newItem: GeneratedItem = {
            id: Math.random().toString(),
            title: 'Synthesized Fiches',
            type: 'flashcards',
            sourceCount: selectedFiles.size,
            date: new Date().toLocaleTimeString(),
            data: questions // Store structured data for interactive player
          };
          setGeneratedItems([newItem, ...generatedItems]);
          setMessages(prev => [...prev, { role: 'assistant', content: `🗂️ **Interactive Flashcards Ready:** I have synthesized intelligence cards for your selection. You can launch the player from the Generated Nodes list.\n\n${flashcardText}` }]);
        }
      } else if (type === 'exercise') {
        // Generate exercises using the exercises endpoint
        const res = await fetch(`${API_URL}/exercises/0?node_ids=${nodesQuery}&num_exercises=3`);
        if (res.ok) {
          const data = await res.json();
          const exerciseText = (data.exercises || []).map((ex: any, i: number) => 
            `**Exercise ${i + 1}: ${ex.title || ex.exercise || `Task ${i+1}`}**\n${ex.problem || ex.description || ex.instructions || ex.content || ''}\n*(Difficulty: ${ex.difficulty || 'Standard'})*`
          ).join('\n\n');
          setMessages(prev => [...prev, { role: 'assistant', content: `📋 **Exercises Generated:**\n\n${exerciseText || 'No exercises could be generated from the selected materials.'}` }]);
        } else {
          setMessages(prev => [...prev, { role: 'assistant', content: '📋 **Practice Exercises:** Analyze the selected materials and identify the 3 core concepts. For each concept, write a brief explanation and apply it to a real-world scenario.' }]);
        }
        const newItem: GeneratedItem = {
          id: Math.random().toString(),
          title: 'Synthesized Exercises',
          type: 'analysis',
          sourceCount: selectedFiles.size,
          date: new Date().toLocaleTimeString()
        };
        setGeneratedItems([newItem, ...generatedItems]);
      } else {
        // Audio — placeholder since TTS isn't wired yet
        const newItem: GeneratedItem = {
          id: Math.random().toString(),
          title: 'Audio Synthesis (Pending)',
          type: 'audio',
          sourceCount: selectedFiles.size,
          date: new Date().toLocaleTimeString()
        };
        setGeneratedItems([newItem, ...generatedItems]);
        setMessages(prev => [...prev, { role: 'assistant', content: '🎙️ Audio synthesis is being processed. This feature requires the TTS pipeline to be active.' }]);
      }
    } catch (err) {
      console.error(`Generation failed for ${type}:`, err);
      setMessages(prev => [...prev, { role: 'assistant', content: `⚠️ Could not generate ${type}. The engine may be offline.` }]);
    } finally {
      setIsGenerating(false);
    }
  };

  const handleFileUpload = async (newFiles: FileList | File[]) => {
    const API_URL = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';
    const uploadedAssets: any[] = [];
    
    for (const file of Array.from(newFiles)) {
      const fileMeta: any = {
        name: file.name,
        size: (file.size / (1024 * 1024)).toFixed(1) + " MB",
        date: new Date().toLocaleDateString('en-US', { month: 'short', day: '2-digit', year: 'numeric' }),
        type: file.name.split('.').pop()?.toLowerCase() || 'file'
      };
      
      try {
        // Upload to the actual Resonance Engine backend
        const formData = new FormData();
        formData.append('file', file);
        const res = await fetch(`${API_URL}/upload?room_id=${id}`, { method: 'POST', body: formData });
        if (res.ok) {
          const data = await res.json();
          fileMeta.id = data.node_id ?? data.id ?? Math.random().toString();
          fileMeta.nodeId = fileMeta.id;
        } else {
          // Backend rejected but we still keep file locally
          fileMeta.id = `local_${Date.now()}_${Math.random().toString(36).slice(2)}`;
          console.warn(`Upload to engine failed for ${file.name}: ${res.status}`);
        }
      } catch (err) {
        // Offline — store locally with a temp ID
        fileMeta.id = `local_${Date.now()}_${Math.random().toString(36).slice(2)}`;
        console.warn(`Upload to engine failed for ${file.name}:`, err);
      }
      
      uploadedAssets.push(fileMeta);
    }
    
    const updated = [...files, ...uploadedAssets];
    setFiles(updated);
    const assetsKey = user?.id ? `reso_assets_u${user.id}_r${id}` : `reso_assets_room_${id}`;
    localStorage.setItem(assetsKey, JSON.stringify(updated));
  };

  const onDrop = (e: React.DragEvent) => {
    e.preventDefault();
    setIsDragOver(false);
    if (e.dataTransfer.files) handleFileUpload(e.dataTransfer.files);
  };

  if (!resoroom) return null;

  return (
    <ProtectedRoute allowedRoles={['student']}>
      <div 
        className="bg-surface text-on-surface h-screen flex flex-col overflow-hidden font-display selection:bg-primary/30 relative"
        onDragOver={(e) => { e.preventDefault(); setIsDragOver(true); }}
        onDragLeave={() => setIsDragOver(false)}
        onDrop={onDrop}
      >
        {isDragOver && (
          <div className="absolute inset-0 z-[100] bg-primary/5 backdrop-blur-2xl flex items-center justify-center border-4 border-dashed border-primary/30 animate-in fade-in duration-300 pointer-events-none">
            <div className="text-center animate-float">
              <div className="w-24 h-24 rounded-full bg-primary/10 flex items-center justify-center mx-auto mb-6 border border-primary/20 shadow-[0_0_50px_rgba(76,174,84,0.2)]">
                <span className="material-symbols-outlined text-5xl text-primary">download</span>
              </div>
              <p className="text-3xl font-headline font-bold text-white uppercase tracking-[0.4em]">Initialize Ingestion</p>
              <p className="text-primary text-[10px] font-black uppercase tracking-[0.2em] mt-4 opacity-60">Release to synchronize nodes with the engine</p>
            </div>
          </div>
        )}
        <div className="fixed inset-0 bg-fixed-image -z-20"></div>
        <div className="fixed inset-0 bg-[radial-gradient(circle_at_50%_50%,rgba(76,174,84,0.1),transparent_70%)] pointer-events-none -z-10 animate-pulse-slow"></div>

        {/* Standard Student Header */}
        <header className="sticky top-0 w-full z-50 header-glass border-b border-white/5">
          <div className="flex items-center px-8 md:px-16 py-6 max-w-[1920px] mx-auto w-full justify-between">
            <div className="flex items-center gap-6">
              <Link href="/" className="flex items-center gap-4 cursor-pointer group">
              <div className="w-12 h-12 rounded-xl bg-primary/10 flex items-center justify-center border border-primary/20 shadow-[0_0_20px_rgba(76,174,84,0.3)] group-hover:border-primary/40 transition-all">
                <span className="material-symbols-outlined text-primary text-[28px] animate-spin-slow">hub</span>
              </div>
                <span className="text-[10px] font-black tracking-[0.4em] text-white font-headline drop-shadow-[0_0_8px_rgba(76,174,84,0.4)] leading-tight">RESONANCE ENGINE</span>
              </Link>
            </div>
            <div className="flex items-center gap-8">
              <nav className="hidden md:flex items-center gap-6">
                <Link href="/student" className="text-[10px] font-black uppercase tracking-widest text-white hover:text-primary transition-colors">Resorooms</Link>
                <Link href="/student/resoclasses" className="text-[10px] font-black uppercase tracking-widest text-white/40 hover:text-white transition-colors">Resoclasses</Link>
              </nav>
              <div className="flex items-center gap-4">
                <Link href="/student/neural-map#saved" className="w-10 h-10 rounded-xl bg-white/5 border border-white/10 flex items-center justify-center text-white/40 hover:text-primary hover:border-primary/40 hover:bg-primary/5 transition-all group" title="Saved Connections">
                  <span className="material-symbols-outlined text-[20px] group-hover:animate-pulse">inventory_2</span>
                </Link>
                <UserDropdown />
              </div>
            </div>
          </div>
        </header>

        {/* 3-Column Layout */}
        <div className="flex-1 flex overflow-hidden p-4 gap-4 relative z-10">
          
          {/* Column 1: Sources */}
          <aside className={`transition-all duration-500 ease-in-out flex flex-col glass-panel rounded-[2rem] overflow-hidden border-white/10 ${isLeftSidebarOpen ? 'w-80' : 'w-0 opacity-0 -ml-4'}`}>
            <div className="p-6 border-b border-white/5 flex items-center justify-between shrink-0 bg-white/[0.02]">
              <h2 className="text-[10px] font-black uppercase tracking-widest text-white/60">Source Library</h2>
              <button 
                onClick={() => setIsLeftSidebarOpen(false)}
                className="w-8 h-8 rounded-lg hover:bg-white/5 flex items-center justify-center transition-all text-white/30"
              >
                <span className="material-symbols-outlined text-xl">dock_to_left</span>
              </button>
            </div>
            
            <div className="px-6 py-4 shrink-0">
              <div className="flex items-center justify-between py-2.5 px-4 rounded-xl hover:bg-white/5 cursor-pointer group transition-all" onClick={selectAll}>
                <span className="text-[10px] font-black uppercase tracking-widest text-white/40">Select All</span>
                <div className={`w-4 h-4 rounded border ${selectedFiles.size === files.length && files.length > 0 ? 'bg-primary border-primary' : 'border-white/20'} flex items-center justify-center transition-all`}>
                  {selectedFiles.size === files.length && files.length > 0 && <span className="material-symbols-outlined text-[10px] text-black font-black">check</span>}
                </div>
              </div>
            </div>

            <div className="flex-1 overflow-y-auto px-4 space-y-2 pb-6 custom-scrollbar">
              {files.map((file, idx) => (
                <div key={idx} className={`flex items-start gap-4 p-4 rounded-2xl border transition-all cursor-pointer group ${selectedFiles.has(idx) ? 'bg-white/10 border-white/10 shadow-lg' : 'bg-transparent border-transparent hover:bg-white/5'}`} onClick={() => toggleFile(idx)}>
                  <div className="w-10 h-10 rounded-xl bg-red-500/10 flex items-center justify-center border border-red-500/20 shrink-0">
                    <span className="material-symbols-outlined text-red-400 text-xl">picture_as_pdf</span>
                  </div>
                  <div className="flex-1 min-w-0">
                    <div className="text-[12px] font-bold leading-snug text-white/90 line-clamp-2">{file.name}</div>
                    <div className="text-[9px] text-white/30 font-black uppercase tracking-widest mt-1">PDF Document</div>
                  </div>
                  <div className="flex items-center gap-1">
                    <button 
                      onClick={(e) => {
                        e.stopPropagation();
                        if (confirm('Permanently remove this intelligence node from the cluster?')) handleDeleteFile(idx);
                      }}
                      className="w-10 h-10 rounded-xl hover:bg-red-500/10 flex items-center justify-center text-white/20 hover:text-red-500 transition-all group/del"
                      title="Remove Node"
                    >
                      <span className="material-symbols-outlined text-xl group-hover/del:scale-110 transition-transform">delete_sweep</span>
                    </button>
                    <div className={`w-5 h-5 rounded-lg border shrink-0 ${selectedFiles.has(idx) ? 'bg-primary border-primary shadow-[0_0_10px_#4cae54]' : 'border-white/20'} flex items-center justify-center transition-all`}>
                      {selectedFiles.has(idx) && <span className="material-symbols-outlined text-[12px] text-black font-black">check</span>}
                    </div>
                  </div>
                </div>
              ))}
              <button 
                onClick={() => document.getElementById('resoroom-upload')?.click()}
                className="w-full mt-4 flex items-center justify-center gap-3 py-4 rounded-2xl border-2 border-dashed border-white/5 text-white/30 hover:text-primary hover:border-primary/30 hover:bg-primary/5 transition-all text-[10px] font-black uppercase tracking-widest"
              >
                <span className="material-symbols-outlined text-lg">add</span> Add Source
              </button>
              <input 
                type="file" 
                id="resoroom-upload" 
                multiple 
                className="hidden" 
                onChange={(e) => e.target.files && handleFileUpload(e.target.files)} 
              />
            </div>
          </aside>

          {/* Reveal Left Sidebar */}
          {!isLeftSidebarOpen && (
            <button onClick={() => setIsLeftSidebarOpen(true)} className="w-10 h-24 glass-panel border-white/10 rounded-r-2xl flex items-center justify-center hover:bg-primary/10 transition-all text-white/20 hover:text-primary self-center">
              <span className="material-symbols-outlined">chevron_right</span>
            </button>
          )}

          {/* Column 2: Discussion */}
          <main className="flex-1 flex flex-col glass-panel rounded-[2.5rem] overflow-hidden border-white/10 relative shadow-2xl">
            <div className="p-6 flex items-center justify-between shrink-0 bg-white/[0.03] backdrop-blur-md z-10 border-b border-white/5">
              <div className="flex items-center gap-4">
                <div className="w-2.5 h-2.5 rounded-full bg-primary shadow-[0_0_10px_#4cae54] animate-pulse"></div>
                <h2 className="text-[11px] font-black uppercase tracking-[0.25em] text-white/80">{resoroom.title}</h2>
              </div>
              <div className="flex items-center gap-3">
                <button 
                  onClick={() => setShowGraph(!showGraph)}
                  className={`w-10 h-10 rounded-xl flex items-center justify-center border transition-all ${showGraph ? 'bg-primary text-black border-primary shadow-[0_0_15px_#4cae54]' : 'bg-white/5 border-white/10 text-white/40 hover:text-white'}`}
                  title="Toggle Connection Network"
                >
                  <span className="material-symbols-outlined">hub</span>
                </button>
                <button className="w-10 h-10 rounded-xl bg-white/5 border border-white/10 flex items-center justify-center text-white/40 hover:text-white transition-all">
                  <span className="material-symbols-outlined">more_vert</span>
                </button>
              </div>
            </div>

            <div className="flex-1 overflow-y-auto px-12 pb-32 pt-10 custom-scrollbar relative">
              {showGraph ? (
                <div className="absolute inset-0 z-0 bg-black/20">
                  {!isGenerated ? (
                    <div className="absolute inset-0 flex items-center justify-center backdrop-blur-md z-40">
                      <div className="text-center animate-in zoom-in duration-500">
                        <div className="w-24 h-24 rounded-full bg-primary/10 flex items-center justify-center mx-auto mb-6 border border-primary/20 shadow-[0_0_50px_rgba(76,174,84,0.2)]">
                          <span className="material-symbols-outlined text-5xl text-primary animate-pulse">hub</span>
                        </div>
                        <h2 className="text-3xl font-headline font-bold text-white uppercase tracking-[0.2em] mb-8">Connection Inactive</h2>
                        <button 
                          onClick={() => handleGenerate('graph')}
                          className="px-8 py-4 bg-primary text-on-primary rounded-xl font-black uppercase tracking-widest text-sm hover:scale-105 transition-all shadow-[0_0_30px_rgba(76,174,84,0.4)] neo-button-glow"
                        >
                          Generate Graph
                        </button>
                      </div>
                    </div>
                  ) : (
                    <>
                      {graphData.nodes.length === 0 ? (
                        <div className="absolute inset-0 flex flex-col items-center justify-center bg-black/40 backdrop-blur-sm z-30">
                          <span className="material-symbols-outlined text-white/10 text-6xl mb-4">analytics</span>
                          <p className="text-white/30 font-black uppercase tracking-[0.3em] text-sm">Resonance Nodes not yet mapped</p>
                          <p className="text-white/10 text-[9px] uppercase tracking-widest mt-2">The engine is still synthesizing the spatial connections.</p>
                        </div>
                      ) : (
                        <>
                          <ForceGraph3D
                            ref={graphRef}
                            key={`${id}-${normalizedGraphData.nodes.length}-${selectedFiles.size}`}
                            graphData={normalizedGraphData}
                            backgroundColor="rgba(0,0,0,0)"
                            width={typeof window !== 'undefined' ? (window.innerWidth - (isLeftSidebarOpen ? 320 : 0) - (isRightSidebarOpen ? 320 : 0) - 80) : 800}
                            height={typeof window !== 'undefined' ? window.innerHeight - 250 : 600}
                            nodeColor={(node: any) => {
                              if (selectedNode && node.id === selectedNode.id) return '#FFFFFF';
                              return node.group === 'cluster' ? '#4cae54' : '#ffffff';
                            }}
                            linkColor={() => 'rgba(76, 174, 84, 0.2)'}
                            linkOpacity={0.3}
                            linkDirectionalParticles={2}
                            linkDirectionalParticleSpeed={0.01}
                            linkHoverPrecision={10}
                            nodeLabel={(node: any) => node.label || node.id}
                            linkLabel={(link: any) => {
                              const score = link.value ? (link.value * 100).toFixed(1) : 0;
                              return `Resonance Score: ${score}%`;
                            }}
                            onNodeClick={(node: any) => setSelectedNode(node)}
                          />
                          <NodeInfoPanel 
                            selectedNode={selectedNode}
                            filteredGraphData={normalizedGraphData}
                            onClose={() => setSelectedNode(null)}
                          />
                        </>
                      )}
                      <div className="absolute bottom-8 right-8 glass-panel px-4 py-2 rounded-xl text-[9px] font-black uppercase tracking-widest text-primary border-primary/20">Spatial Map Active</div>
                    </>
                  )}
                </div>
              ) : (
                <div className="max-w-4xl mx-auto space-y-12 relative z-10">
                  <div className="flex flex-col items-center mb-16 animate-in fade-in zoom-in duration-700">
                    <div className="w-20 h-20 rounded-[2rem] bg-primary/10 flex items-center justify-center mb-8 border border-primary/20 shadow-[0_0_30px_rgba(76,174,84,0.15)]">
                      <span className="material-symbols-outlined text-primary text-4xl animate-float">psychology_alt</span>
                    </div>
                    <h1 className="text-5xl font-headline font-extralight tracking-tighter text-white uppercase text-center mb-4">
                      {resoroom.title.split(' ').slice(0, 1).join(' ')} <span className="text-primary font-bold">{resoroom.title.split(' ').slice(1).join(' ')}</span>
                    </h1>
                    <div className="flex items-center gap-3">
                      <span className="text-[10px] font-black text-white/30 uppercase tracking-[0.4em]">{selectedFiles.size} Nodes Synchronized</span>
                    </div>
                  </div>

                  {messages.map((msg, i) => (
                    <div key={i} className={`flex flex-col ${msg.role === 'user' ? 'items-end' : 'items-start'} animate-in fade-in slide-in-from-bottom-4 duration-500`}>
                      <div className={`max-w-[100%] text-[16px] leading-[1.8] text-white/90 whitespace-pre-wrap ${msg.role === 'user' ? 'bg-primary/10 p-6 rounded-[2rem] border border-primary/20 shadow-xl' : 'glass-panel p-8 rounded-[2rem] border-white/10'}`}>
                        {msg.role !== 'system' && (
                          <div className="flex items-center gap-3 mb-4 opacity-40">
                            <span className="material-symbols-outlined text-xs">{msg.role === 'user' ? 'person' : 'auto_awesome'}</span>
                            <span className="text-[9px] font-black uppercase tracking-[0.2em]">{msg.role === 'user' ? 'Research Candidate' : 'Resonance Engine'}</span>
                          </div>
                        )}
                        {msg.content}
                      </div>
                    </div>
                  ))}
                  
                  {isGenerating && (
                    <div className="flex items-center gap-6 glass-panel p-8 rounded-[2rem] border-primary/30 animate-pulse">
                      <div className="flex gap-2">
                        <span className="w-2.5 h-2.5 rounded-full bg-primary animate-bounce"></span>
                        <span className="w-2.5 h-2.5 rounded-full bg-primary animate-bounce delay-150"></span>
                        <span className="w-2.5 h-2.5 rounded-full bg-primary animate-bounce delay-300"></span>
                      </div>
                      <span className="text-[11px] font-black uppercase tracking-widest text-primary/60">Executing {resoroom.title} Synthesis...</span>
                    </div>
                  )}
                  <div ref={chatEndRef} />
                </div>
              )}
            </div>

            {/* Chat Input */}
            <div className="p-8 bg-gradient-to-t from-surface via-surface/80 to-transparent relative z-20">
              <div className="max-w-4xl mx-auto relative group">
                <div className="absolute inset-0 bg-primary/5 blur-3xl rounded-[2rem] opacity-0 group-hover:opacity-100 transition-opacity"></div>
                <textarea 
                  value={chatInput}
                  onChange={(e) => setChatInput(e.target.value)}
                  onKeyDown={(e) => e.key === 'Enter' && !e.shiftKey && (e.preventDefault(), handleSendMessage())}
                  placeholder="Ask the Engine anything about your cluster..."
                  className="w-full bg-white/5 border border-white/10 rounded-[2rem] px-8 py-6 pr-20 text-[16px] text-white placeholder:text-white/20 resize-none h-20 min-h-[80px] max-h-48 custom-scrollbar shadow-2xl focus:border-primary/40 focus:ring-0 transition-all backdrop-blur-3xl relative z-10"
                />
                <button 
                  onClick={handleSendMessage}
                  className="absolute right-6 top-1/2 -translate-y-1/2 w-14 h-14 rounded-2xl bg-primary text-black flex items-center justify-center hover:scale-105 active:scale-95 transition-all shadow-[0_0_30px_rgba(76,174,84,0.4)] z-20"
                >
                  <span className="material-symbols-outlined text-2xl font-black">bolt</span>
                </button>
              </div>
            </div>
          </main>

          {/* Reveal Right Sidebar */}
          {!isRightSidebarOpen && (
            <button onClick={() => setIsRightSidebarOpen(true)} className="w-10 h-24 glass-panel border-white/10 rounded-l-2xl flex items-center justify-center hover:bg-primary/10 transition-all text-white/20 hover:text-primary self-center">
              <span className="material-symbols-outlined">chevron_left</span>
            </button>
          )}

          {/* Column 3: Studio */}
          <aside className={`transition-all duration-500 ease-in-out flex flex-col glass-panel rounded-[2rem] overflow-hidden border-white/10 ${isRightSidebarOpen ? 'w-80' : 'w-0 opacity-0 -mr-4'}`}>
            <div className="p-6 border-b border-white/5 flex items-center justify-between shrink-0 bg-white/[0.02]">
              <h2 className="text-[10px] font-black uppercase tracking-widest text-white/60">Engine Studio</h2>
              <button onClick={() => setIsRightSidebarOpen(false)} className="w-8 h-8 rounded-lg hover:bg-white/5 flex items-center justify-center transition-all text-white/30">
                <span className="material-symbols-outlined text-xl">dock_to_right</span>
              </button>
            </div>

            <div className="px-6 py-6 shrink-0 flex flex-col gap-4">
              <div className="p-5 bg-primary/10 rounded-[1.5rem] border border-primary/20 flex gap-4">
                <span className="material-symbols-outlined text-primary text-2xl shrink-0 animate-float">auto_awesome</span>
                <p className="text-[10px] leading-[1.6] text-primary/80 font-black uppercase tracking-wider">Synthesize custom intelligence nodes from your source cluster.</p>
              </div>
              
              <div className="grid grid-cols-2 gap-3">
                {[
                  { id: 'quiz', icon: 'quiz', label: 'Quiz' },
                  { id: 'summary', icon: 'article', label: 'Guide' },
                  { id: 'flashcards', icon: 'style', label: 'Fiches' },
                  { id: 'exercise', icon: 'assignment', label: 'Exercises' },
                  { id: 'graph', icon: 'hub', label: '3D Map' }
                ].map((btn) => (
                  <button 
                    key={btn.id}
                    onClick={() => handleGenerate(btn.id as any)}
                    disabled={isGenerating}
                    className={`flex flex-col items-center gap-3 p-4 rounded-2xl border transition-all group disabled:opacity-40 disabled:cursor-not-allowed ${btn.id === 'graph' ? 'bg-primary/10 border-primary/30 hover:bg-primary/20' : 'bg-white/5 border-white/10 hover:border-primary/40 hover:bg-primary/[0.02]'}`}
                  >
                    <span className={`material-symbols-outlined text-2xl group-hover:scale-110 transition-all ${btn.id === 'graph' ? 'text-primary' : 'text-white/20 group-hover:text-primary'}`}>{btn.icon}</span>
                    <span className={`text-[9px] font-black uppercase tracking-[0.2em] group-hover:text-white ${btn.id === 'graph' ? 'text-primary/80' : 'text-white/40'}`}>{btn.label}</span>
                  </button>
                ))}
              </div>
            </div>

            <div className="flex-1 overflow-y-auto px-6 space-y-3 pb-8 custom-scrollbar">
              <h3 className="text-[9px] font-black uppercase tracking-[0.3em] text-white/20 mb-4 px-2">Generated Nodes</h3>
              {generatedItems.map((item) => (
                <div 
                  key={item.id} 
                  onClick={() => openItem(item)}
                  className="group p-4 rounded-2xl bg-white/[0.02] border border-white/5 hover:border-white/20 transition-all flex items-center gap-4 cursor-pointer"
                >
                  <div className="w-10 h-10 rounded-xl bg-white/5 flex items-center justify-center shrink-0 border border-white/10 group-hover:border-primary/20">
                    <span className="material-symbols-outlined text-xl text-white/40 group-hover:text-primary transition-colors">
                      {item.type === 'audio' ? 'video_library' : item.type === 'quiz' ? 'quiz' : item.type === 'summary' ? 'article' : 'style'}
                    </span>
                  </div>
                  <div className="flex-1 min-w-0">
                    <div className="text-[12px] font-bold text-white/80 truncate">{item.title}</div>
                    <div className="text-[9px] text-white/20 font-black uppercase tracking-widest mt-1">{item.sourceCount} Nodes • {item.date}</div>
                  </div>
                  <button 
                    onClick={(e) => {
                      e.stopPropagation();
                      handleDeleteItem(item.id);
                    }}
                    className="w-8 h-8 rounded-lg hover:bg-red-500/10 flex items-center justify-center text-white/10 hover:text-red-500 transition-all opacity-0 group-hover:opacity-100"
                    title="Remove Node"
                  >
                    <span className="material-symbols-outlined text-lg">close</span>
                  </button>
                </div>
              ))}
            </div>
          </aside>

        </div>
      </div>

      {/* NotebookLM-style Flashcard Player Overlay */}
      {showFlashcardPlayer && activeDeck.length > 0 && (
        <div className="fixed inset-0 z-[100] flex items-center justify-center bg-[#08090a]/90 backdrop-blur-xl animate-in fade-in duration-300">
          <div className="absolute top-8 right-8 flex items-center gap-4">
             <button 
              onClick={() => setShowFlashcardPlayer(false)}
              className="w-12 h-12 rounded-full bg-white/5 border border-white/10 flex items-center justify-center text-white/40 hover:text-white hover:bg-white/10 transition-all"
            >
              <span className="material-symbols-outlined">close</span>
            </button>
          </div>

          <div className="w-full max-w-2xl px-6 flex flex-col items-center">
            <div className="mb-8 text-center">
              <h2 className="text-primary font-black uppercase tracking-[0.4em] text-[10px] mb-2">Resonance Intelligence Deck</h2>
              <div className="text-white/20 text-[11px] font-bold">
                CARD {currentCardIdx + 1} <span className="mx-2">/</span> {activeDeck.length}
              </div>
            </div>

            <div className="w-full aspect-[4/3] flashcard-perspective group" onClick={() => setIsCardFlipped(!isCardFlipped)}>
              <div className={`flashcard-inner ${isCardFlipped ? 'is-flipped' : ''}`}>
                <div className="flashcard-front">
                  <p className="text-2xl md:text-3xl font-bold text-white/90 leading-relaxed">
                    {activeDeck[currentCardIdx]?.question}
                  </p>
                  <div className="absolute bottom-10 text-white/20 text-[9px] font-black uppercase tracking-[0.2em] flex items-center gap-2">
                    <span className="material-symbols-outlined text-sm">touch_app</span>
                    Click or Space to flip
                  </div>
                </div>
                <div className="flashcard-back">
                  <p className="text-xl md:text-2xl font-medium text-primary/90 leading-relaxed">
                    {activeDeck[currentCardIdx]?.correct_answer || activeDeck[currentCardIdx]?.answer}
                  </p>
                  <div className="absolute bottom-10 flex items-center gap-6">
                    <button className="flex flex-col items-center gap-2 group/btn">
                      <div className="w-10 h-10 rounded-full border border-red-500/20 flex items-center justify-center text-red-500/40 group-hover/btn:bg-red-500 group-hover/btn:text-white transition-all">
                        <span className="material-symbols-outlined">close</span>
                      </div>
                      <span className="text-[8px] font-black uppercase tracking-widest text-white/10 group-hover/btn:text-white/40">Difficult</span>
                    </button>
                    <button className="flex flex-col items-center gap-2 group/btn">
                      <div className="w-10 h-10 rounded-full border border-primary/20 flex items-center justify-center text-primary/40 group-hover/btn:bg-primary group-hover/btn:text-white transition-all">
                        <span className="material-symbols-outlined">check</span>
                      </div>
                      <span className="text-[8px] font-black uppercase tracking-widest text-white/10 group-hover/btn:text-white/40">Mastered</span>
                    </button>
                  </div>
                </div>
              </div>
            </div>

            <div className="mt-12 flex items-center gap-8">
              <button 
                onClick={(e) => { e.stopPropagation(); prevCard(); }}
                disabled={currentCardIdx === 0}
                className="w-14 h-14 rounded-2xl bg-white/5 border border-white/10 flex items-center justify-center text-white/40 hover:text-primary hover:border-primary/30 transition-all disabled:opacity-10"
              >
                <span className="material-symbols-outlined text-3xl">arrow_back</span>
              </button>
              
              <button 
                onClick={(e) => { e.stopPropagation(); setIsCardFlipped(!isCardFlipped); }}
                className="px-8 py-4 bg-white/5 border border-white/10 rounded-2xl text-[10px] font-black uppercase tracking-[0.3em] text-white/40 hover:text-white hover:bg-white/10 transition-all"
              >
                {isCardFlipped ? 'Show Question' : 'Show Answer'}
              </button>

              <button 
                onClick={(e) => { e.stopPropagation(); nextCard(); }}
                disabled={currentCardIdx === activeDeck.length - 1}
                className="w-14 h-14 rounded-2xl bg-white/5 border border-white/10 flex items-center justify-center text-white/40 hover:text-primary hover:border-primary/30 transition-all disabled:opacity-10"
              >
                <span className="material-symbols-outlined text-3xl">arrow_forward</span>
              </button>
            </div>
            
            <div className="mt-8 text-white/10 text-[9px] font-black uppercase tracking-[0.2em] flex items-center gap-4">
              <span>← / → Navigate</span>
              <span className="w-1 h-1 rounded-full bg-white/10"></span>
              <span>Space to Flip</span>
              <span className="w-1 h-1 rounded-full bg-white/10"></span>
              <span>ESC to Close</span>
            </div>
          </div>
        </div>
      )}
    </ProtectedRoute>
  );
}
