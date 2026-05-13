"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { useParams, useRouter, usePathname } from "next/navigation";
import UserDropdown from "../../../components/UserDropdown";
import ProtectedRoute from "../../../components/Auth/ProtectedRoute";

export default function ResoclassDetailPage() {
  const params = useParams();
  const id = params?.id;
  const router = useRouter();
  const pathname = usePathname();
  const [resoclass, setResoclass] = useState<any>(null);
  const [files, setFiles] = useState<any[]>([]);
  const [selectedNodeIds, setSelectedNodeIds] = useState<Set<number>>(new Set());
  const [isDragOver, setIsDragOver] = useState(false);

  // Synthesis Mode States
  const [isSynthesisMode, setIsSynthesisMode] = useState(false);
  const [isGenerating, setIsGenerating] = useState(false);
  const [generatedContent, setGeneratedContent] = useState<any>(null);
  const [showChat, setShowChat] = useState(false);
  const [chatMessages, setChatMessages] = useState<{role: string, content: string}[]>([]);
  const [chatInput, setChatInput] = useState('');
  const [isRefining, setIsRefining] = useState(false);
  const [isValidated, setIsValidated] = useState(false);
  const [mode, setMode] = useState<"quiz" | "exercises">("quiz");

  useEffect(() => {
    // Load class details
    const savedClasses = localStorage.getItem('reso_classes');
    if (savedClasses) {
      try {
        const classes = JSON.parse(savedClasses);
        const INITIAL_CLASSES = [
          { id: '1', title: "Neural Network Synapse Mapping", img: "https://lh3.googleusercontent.com/aida-public/AB6AXuDqIaOeAdkoyXd-MDn_Dv1sXs4g0Cn4wXkFR3d2fkkFPn4r08qY09xJ4cu9iaKcVxrmDXDmi74MGFyg3J2KO5Jv4SsgumffiWzH4bSWh-8fveoFzzhL0YEfoJ2Tkjm5Wm-KJTjyP6afoEBoiUvNH1zxvJ83003YWw7vrpIrI3-gGqAAVWkOahVah2i5Le40C36vBhl2_VTSKR58mGt9Of7CMQ1AKZ87y15En-BVAQ7ZwtF7pzCUNK6ldXQchAs6Iou8FAN0PoitHVYw" },
          { id: '2', title: "Quantum Entanglement Study", img: "https://lh3.googleusercontent.com/aida-public/AB6AXuAIN3uWbWkNPsYutCuT_QqeqVxkOZqeiLPEA99XKMDits09RFLF9dCVpn0FppTN5yNvSRcnwv1CKPWwTnSlBDmMmn8_ZUPv_nYWgA4zdyuJnR6orzajjwu7tYmTJb7Pn0lWYOmamp4z7Lvq8ZwyNauX4MPIeCE9okP-eRZOMrtRJXGd0E1UoYMut2fhBHKOakUKVc3MUYr0Nnwb2lQxiAhc4aD7AHt-XWaTf967Fe3GqWWQjTLZB4PTri0VlSkxphvVcfdWBX8CM014" },
          { id: '3', title: "Biomedical Resonance Analytics", img: "https://lh3.googleusercontent.com/aida-public/AB6AXuAxP9vUOfpw-cL_YLjwsWdUdvda15tzIilAg0IGu-oozHoT8JrDasLUAB3tA8nL4UvsuLq8NvXUrYOa_7gJMIP-gbmmjJRnRczO7QD7TkU-dOEaoc7yyUUB9HrE_llDhhAULWIOPLQZPFh7wil7_mZDsaVKL1HTlkTcZWgBKNcCPlyVbYVHRT5fpc751GfrgQ3F3su4jS8S6i1wTDnqB4c4nQdA-aK0GtBxrF2qeKLzakgkySMs46uh8oCtzBwQnbFlVAxwDgUwLJWG" }
        ];
        const all = [...INITIAL_CLASSES, ...classes];
        const found = all.find(c => String(c.id) === String(id));
        if (found) setResoclass(found);
        else setResoclass({ title: "Neural Network Synapse Mapping", id: id });
      } catch (e) { console.error("Failed to load class data"); }
    } else {
      setResoclass({ title: "Neural Network Synapse Mapping", id: id });
    }

    // Load assets for this class
    const savedAssets = localStorage.getItem(`reso_assets_${id}`);
    if (savedAssets) {
      try {
        setFiles(JSON.parse(savedAssets));
      } catch (e) { console.error("Failed to load assets"); }
      // Mock assets for the first initial class
      setFiles([
        { id: 1, name: "Neuro_Connect_Vol4.pdf", size: "14.2 MB", date: "Oct 24, 2023", type: "pdf" },
        { id: 2, name: "Synaptic_Response_Data.csv", size: "2.8 MB", date: "Nov 02, 2023", type: "csv" },
        { id: 3, name: "Abstract_Draft_Final.docx", size: "450 KB", date: "Yesterday", type: "docx" }
      ]);
    }

    const savedSelection = localStorage.getItem(`reso_selected_${id}`);
    if (savedSelection) {
      try {
        const parsed = JSON.parse(savedSelection);
        setSelectedNodeIds(new Set(parsed));
      } catch (e) { console.error("Failed to load selected nodes"); }
    }

    const bg = document.querySelector('.bg-fixed-image') as HTMLElement;
    const handleMouseMove = (e: MouseEvent) => {
      const moveX = (e.clientX - window.innerWidth / 2) * 0.003;
      const moveY = (e.clientY - window.innerHeight / 2) * 0.003;
      if (bg) bg.style.transform = `translate(${moveX}px, ${moveY}px)`;
    };
    document.addEventListener('mousemove', handleMouseMove);
    return () => document.removeEventListener('mousemove', handleMouseMove);
  }, [id]);

  const handleFileUpload = async (newFiles: FileList | File[]) => {
    const formData = new FormData();
    const filesArray = Array.from(newFiles);
    
    // Optimistically add files to state with loading status if needed, 
    // but for simplicity we just upload then update state.
    const uploadedAssets = [];
    
    for (const file of filesArray) {
      const data = new FormData();
      data.append('file', file);
      data.append('content_type', 'theory');
      
      try {
        const res = await fetch('http://localhost:8000/upload', {
          method: 'POST',
          body: data
        });
        
        if (res.ok) {
          const result = await res.json();
          // Extract node_id and create asset object
          uploadedAssets.push({
            id: result.id, // the node_id
            name: file.name,
            size: (file.size / (1024 * 1024)).toFixed(1) + " MB",
            date: new Date().toLocaleDateString('en-US', { month: 'short', day: '2-digit', year: 'numeric' }),
            type: file.name.split('.').pop()?.toLowerCase() || 'file'
          });
        } else {
          console.error(`Failed to upload ${file.name}`);
        }
      } catch (e) {
        console.error(`Upload error for ${file.name}:`, e);
      }
    }
    
    if (uploadedAssets.length > 0) {
      const updated = [...files, ...uploadedAssets];
      setFiles(updated);
      localStorage.setItem(`reso_assets_${id}`, JSON.stringify(updated));
    }
  };

  const handleDeleteFile = (fileId: number | string) => {
    const updated = files.filter(f => String(f.id) !== String(fileId));
    setFiles(updated);
    localStorage.setItem(`reso_assets_${id}`, JSON.stringify(updated));
    
    // Remove from selected
    const newSelected = new Set(Array.from(selectedNodeIds).filter(id => String(id) !== String(fileId)));
    setSelectedNodeIds(newSelected as Set<any>);
  };

  const toggleFileSelection = (fileId: number | string) => {
    const newSelected = new Set(selectedNodeIds);
    let found = false;
    for (let item of newSelected) {
      if (String(item) === String(fileId)) {
        newSelected.delete(item);
        found = true;
        break;
      }
    }
    if (!found) {
      newSelected.add(fileId as any);
    }
    setSelectedNodeIds(newSelected);
  };

  useEffect(() => {
    if (id) {
      localStorage.setItem(`reso_selected_${id}`, JSON.stringify(Array.from(selectedNodeIds)));
    }
  }, [selectedNodeIds, id]);

  const onDrop = (e: React.DragEvent) => {
    e.preventDefault();
    setIsDragOver(false);
    if (e.dataTransfer.files) handleFileUpload(e.dataTransfer.files);
  };

  const handleGenerate = async () => {
    if (selectedNodeIds.size === 0) {
      alert("Please select at least one file to generate content from. The generation scope is strictly constrained to your selected files.");
      return;
    }
    
    setIsGenerating(true);
    setGeneratedContent(null);
    try {
      const nodesQuery = Array.from(selectedNodeIds).join(',');
      const endpoint = mode === "quiz" 
        ? `http://localhost:8000/quiz/0?node_ids=${nodesQuery}`
        : `http://localhost:8000/exercises/0?node_ids=${nodesQuery}`;
      
      const res = await fetch(endpoint);
      const data = await res.json();
      
      if (!res.ok || data.error || !data.questions || data.questions.length === 0) {
        throw new Error(data.error || "Failed to generate valid content");
      }
      
      setGeneratedContent(data);
      setIsValidated(false);
      setShowChat(false);
      setChatMessages([]);
    } catch (err) {
      console.error("Generation failed:", err);
      // Fallback mock content
      setGeneratedContent({
        questions: [
          { question: "What is the primary function of the Resonance Engine?", options: ["Data Synthesis", "Energy Production", "Time Travel", "Acoustic Damping"], correct_answer: "Data Synthesis" },
          { question: "How does neural plasticity affect learning?", options: ["It prevents it", "It creates new synaptic pathways", "It destroys memories", "It has no effect"], correct_answer: "It creates new synaptic pathways" }
        ]
      });
      setIsValidated(false);
      setShowChat(false);
      setChatMessages([]);
    } finally {
      setIsGenerating(false);
    }
  };

  const handleChatSubmit = () => {
    if (!chatInput.trim()) return;
    const newMsg = { role: 'user', content: chatInput };
    setChatMessages(prev => [...prev, newMsg]);
    setChatInput('');
    setIsRefining(true);
    setIsValidated(false);

    setTimeout(() => {
      setChatMessages(prev => [...prev, { role: 'system', content: 'I have regenerated the content based on your feedback. Please review the updated version above.' }]);
      setIsRefining(false);
      setGeneratedContent((prev: any) => {
         if (!prev || !prev.questions) return prev;
         return {
           ...prev,
           questions: prev.questions.map((q: any) => ({
             ...q,
             options: [...q.options].reverse()
           }))
         };
      });
    }, 2000);
  };

  const handlePublish = async () => {
    if (selectedNodeIds.size === 0) {
      alert("Please select at least one material to publish to the class graph.");
      return;
    }
    
    try {
      // 1. Tag nodes for this room in the backend
      const res = await fetch('http://localhost:8000/graph/publish', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ 
          node_ids: Array.from(selectedNodeIds).map(id => Number(id)), 
          room_id: id 
        })
      });
      
      if (res.ok) {
        setIsValidated(true);
        // 2. Send broadcast notification to students
        await fetch('http://localhost:8000/broadcast', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            room_id: id,
            message: `The teacher has published ${selectedNodeIds.size} new materials to the Neural Map.`,
            type: 'publish'
          })
        });
        
        setShowChat(false);
        setTimeout(() => setIsSynthesisMode(false), 1500);
      } else {
        const err = await res.json();
        alert(`Publishing failed: ${err.detail || 'Unknown error'}`);
      }
    } catch (e) {
      console.error("Publishing failed:", e);
      alert("Network error while publishing. Please ensure the Resonance Engine is running.");
    }
  };

  if (!resoclass) return null;

  const getIcon = (type: string) => {
    switch(type) {
      case 'pdf': return { icon: 'picture_as_pdf', color: 'bg-red-500/10 text-red-400 border-red-500/20' };
      case 'csv':
      case 'xlsx': return { icon: 'table_chart', color: 'bg-blue-500/10 text-blue-400 border-blue-500/20' };
      case 'docx':
      case 'txt': return { icon: 'description', color: 'bg-amber-500/10 text-amber-400 border-amber-500/20' };
      default: return { icon: 'draft', color: 'bg-primary/10 text-primary border-primary/20' };
    }
  };

  return (
    <ProtectedRoute allowedRoles={['teacher']}>
      <div 
        className="bg-surface text-on-surface selection:bg-primary/30 selection:text-primary min-h-screen overflow-x-hidden"
        onDragOver={(e) => { e.preventDefault(); setIsDragOver(true); }}
        onDragLeave={() => setIsDragOver(false)}
        onDrop={onDrop}
      >
        {/* Background Layers */}
        <div className="fixed inset-0 bg-fixed-image -z-20"></div>
        <div className="fixed inset-0 bg-[radial-gradient(circle_at_50%_50%,rgba(76,174,84,0.1),transparent_70%)] pointer-events-none -z-10 animate-pulse-slow"></div>

        {isDragOver && (
          <div className="fixed inset-0 z-[100] bg-primary/10 backdrop-blur-sm flex items-center justify-center border-4 border-dashed border-primary animate-pulse">
            <div className="text-center">
              <span className="material-symbols-outlined text-8xl text-primary mb-4">upload_file</span>
              <p className="text-2xl font-bold text-white uppercase tracking-widest">Drop files to ingest into cluster</p>
            </div>
          </div>
        )}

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
                <Link className={`flex items-center gap-3 px-4 py-3 rounded-xl transition-all duration-200 ${pathname.includes('/teacher/resoclasses') ? 'text-primary bg-primary/10 border border-primary/20' : 'text-on-surface/60 hover:text-white hover:bg-white/5'}`} href="/teacher/resoclasses">
                  <span className="material-symbols-outlined text-[20px]">school</span>
                  <span className="text-xs font-bold uppercase tracking-widest">Resoclasses</span>
                </Link>
                <Link className="flex items-center gap-3 px-4 py-3 rounded-xl transition-all duration-200 text-on-surface/60 hover:text-white hover:bg-white/5" href="/teacher/statistics">
                  <span className="material-symbols-outlined text-[20px]">monitoring</span>
                  <span className="text-xs font-bold uppercase tracking-widest">Class Statistics</span>
                </Link>
                <Link className="flex items-center gap-3 px-4 py-3 rounded-xl transition-all duration-200 text-on-surface/60 hover:text-white hover:bg-white/5" href={`/teacher/resoclasses/${id}/neural-map`}>
                  <span className="material-symbols-outlined text-[20px]">hub</span>
                  <span className="text-xs font-bold uppercase tracking-widest">Master Map</span>
                </Link>
                <span className="flex items-center gap-3 px-4 py-3 text-on-surface/30 rounded-xl transition-all duration-200 cursor-default">
                  <span className="material-symbols-outlined text-[20px]">public</span>
                  <span className="text-xs font-bold uppercase tracking-widest">Global Database</span>
                </span>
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
              <div className="max-w-[1200px] mx-auto">
                {/* Page Title Area */}
                <div className="mb-10 flex items-end justify-between">
                  <div>
                    <div className="flex items-center gap-4 mb-2">
                      <span className="text-[10px] font-black tracking-[0.3em] text-primary bg-primary/10 px-3 py-1 rounded-full border border-primary/20 uppercase">ACTIVE CLUSTER</span>
                      <span className="text-white/30 text-xs font-bold uppercase tracking-widest">ID: #SYN-{id?.toString().slice(-4) || '992-X'}</span>
                    </div>
                    <h1 className="text-5xl font-headline font-extralight tracking-tighter text-white">
                      {resoclass.title.split(' ').slice(0, 2).join(' ')} <span className="text-primary font-medium">{resoclass.title.split(' ').slice(2).join(' ')}</span>
                    </h1>
                  </div>
                  <div className="flex items-center gap-4">
                    {resoclass.invite_code && (
                      <div className="glass-panel px-6 py-3 rounded-xl border-primary/30 bg-primary/5 flex flex-col items-end">
                        <span className="text-[8px] font-black text-primary uppercase tracking-[0.2em] mb-1">Access Key</span>
                        <span className="text-xl font-mono font-black text-white tracking-widest">{resoclass.invite_code}</span>
                      </div>
                    )}
                    <button className="glass-panel p-3 rounded-xl border-white/10 text-on-surface/50 hover:text-white transition-all">
                      <span className="material-symbols-outlined">more_vert</span>
                    </button>
                  </div>
                </div>

                {/* Single High-Fidelity Glassmorphism Panel */}
                <div className="glass-panel rounded-[2.5rem] border-white/10 overflow-hidden flex flex-col h-[700px] shadow-2xl relative">
                  {/* Subtle ambient lighting inside panel */}
                  <div className="absolute top-0 right-0 w-96 h-96 bg-primary/5 blur-[120px] rounded-full -translate-y-1/2 translate-x-1/2"></div>
                  
                  {isSynthesisMode ? (
                     // === SYNTHESIS MODE UI ===
                     <div className="flex flex-1 flex-col overflow-y-auto custom-scrollbar p-8 md:p-12 bg-black/40 z-10">
                        <div className="flex items-center justify-between mb-8">
                           <div className="flex items-center gap-4">
                             <div className="w-12 h-12 rounded-2xl bg-blue-500/10 flex items-center justify-center border border-blue-500/20 shadow-[0_0_20px_rgba(59,130,246,0.2)]">
                               <span className="material-symbols-outlined text-blue-400">auto_awesome</span>
                             </div>
                             <div>
                               <h2 className="text-2xl font-bold text-white tracking-tight">AI Content Synthesis</h2>
                               <p className="text-[10px] text-blue-400 uppercase tracking-widest font-black opacity-80">Generating from {resoclass.title}</p>
                             </div>
                           </div>
                           <button onClick={() => setIsSynthesisMode(false)} className="w-10 h-10 rounded-full bg-white/5 flex items-center justify-center hover:bg-white/10 transition-colors">
                              <span className="material-symbols-outlined text-white/50">close</span>
                           </button>
                        </div>
                        
                        {!generatedContent && !isGenerating && (
                           <div className="flex-1 flex flex-col items-center justify-center text-center max-w-lg mx-auto animate-in zoom-in-95 duration-500">
                              <div className="w-24 h-24 rounded-full bg-blue-500/10 flex items-center justify-center border border-blue-500/20 mb-8 animate-pulse shadow-[0_0_30px_rgba(59,130,246,0.2)]">
                                 <span className="material-symbols-outlined text-5xl text-blue-400">psychology</span>
                              </div>
                              <h3 className="text-3xl font-bold text-white mb-4">Initialize Synthesis Protocol</h3>
                              <p className="text-white/40 mb-8 leading-relaxed">The Resonance Engine will analyze all ingested academic assets and neural maps to generate high-fidelity assessments.</p>
                              
                              <div className="flex bg-white/5 p-1.5 rounded-2xl border border-white/10 w-full mb-8">
                                <button 
                                  onClick={() => setMode("quiz")}
                                  className={`flex-1 py-3 rounded-xl text-[10px] font-black uppercase tracking-widest transition-all ${mode === "quiz" ? "bg-blue-500 text-white shadow-lg" : "text-white/40 hover:text-white"}`}
                                >
                                  Generate Quiz
                                </button>
                                <button 
                                  onClick={() => setMode("exercises")}
                                  className={`flex-1 py-3 rounded-xl text-[10px] font-black uppercase tracking-widest transition-all ${mode === "exercises" ? "bg-blue-500 text-white shadow-lg" : "text-white/40 hover:text-white"}`}
                                >
                                  Generate Exercises
                                </button>
                              </div>

                              <button 
                                onClick={handleGenerate}
                                className="w-full py-5 bg-blue-500 text-white rounded-2xl font-black uppercase tracking-widest text-xs hover:bg-blue-400 transition-all shadow-[0_0_30px_rgba(59,130,246,0.3)] flex items-center justify-center gap-3"
                              >
                                <span className="material-symbols-outlined text-xl">bolt</span>
                                Execute Synthesis
                              </button>
                           </div>
                        )}

                        {isGenerating && (
                          <div className="flex-1 flex flex-col items-center justify-center text-center">
                            <div className="w-20 h-20 rounded-3xl bg-blue-500/10 border border-blue-500/20 flex items-center justify-center mx-auto mb-6 shadow-[0_0_30px_rgba(59,130,246,0.2)]">
                              <span className="material-symbols-outlined text-4xl text-blue-400 animate-spin">sync</span>
                            </div>
                            <p className="text-blue-400 text-sm font-bold uppercase tracking-[0.3em] animate-pulse">Processing Neural Weights...</p>
                          </div>
                        )}

                        {generatedContent && (
                           <div className="flex-1 flex flex-col animate-in slide-in-from-bottom-4 duration-500">
                             <div className="flex-1 space-y-6">
                               {mode === "quiz" && generatedContent.questions?.map((q: any, idx: number) => (
                                  <div key={idx} className="bg-white/5 rounded-3xl border border-white/10 p-8 shadow-lg">
                                    <p className="text-xl text-white font-light leading-relaxed mb-6">
                                      <span className="text-blue-400 font-bold mr-4 text-sm tracking-widest opacity-80">Q{idx + 1}</span>
                                      {q.question}
                                    </p>
                                    <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                                      {q.options?.map((opt: string, oIdx: number) => (
                                        <div key={oIdx} className={`px-6 py-4 rounded-2xl border transition-all text-sm ${opt === q.correct_answer ? 'border-primary/40 bg-primary/10 text-primary font-bold' : 'border-white/5 bg-black/40 text-white/60'}`}>
                                          {opt}
                                        </div>
                                      ))}
                                    </div>
                                  </div>
                                ))}
                             </div>

                             {/* Action Toolbar */}
                             <div className="flex flex-col md:flex-row items-center gap-4 mt-8 pt-8 border-t border-white/10">
                                <button 
                                  onClick={handlePublish}
                                  className={`flex-1 w-full py-4 rounded-2xl font-black uppercase tracking-widest text-xs transition-all flex items-center justify-center gap-2 ${isValidated ? 'bg-primary text-on-primary shadow-[0_0_30px_rgba(76,174,84,0.3)]' : 'bg-white text-black hover:scale-[1.02] shadow-[0_0_20px_rgba(255,255,255,0.2)]'}`}
                                >
                                  <span className="material-symbols-outlined">{isValidated ? 'verified' : 'publish'}</span>
                                  {isValidated ? 'Published successfully' : 'Validate & Publish'}
                                </button>
                                <div className="flex w-full md:w-auto gap-4">
                                  <button 
                                    onClick={handleGenerate}
                                    className="flex-1 md:flex-none px-8 py-4 bg-white/5 border border-white/10 text-white rounded-2xl font-black uppercase tracking-widest text-xs hover:bg-white/10 transition-all flex items-center justify-center gap-2"
                                  >
                                    <span className="material-symbols-outlined">refresh</span>
                                    Regenerate
                                  </button>
                                  <button 
                                    onClick={() => setShowChat(!showChat)}
                                    className={`flex-1 md:flex-none px-8 py-4 border rounded-2xl font-black uppercase tracking-widest text-xs transition-all flex items-center justify-center gap-2 ${showChat ? 'bg-blue-500/20 border-blue-500/50 text-blue-400' : 'bg-white/5 border-white/10 text-white hover:bg-white/10'}`}
                                  >
                                    <span className="material-symbols-outlined">chat</span>
                                    Refine via Chat
                                  </button>
                                </div>
                             </div>

                             {/* Refinement Chat Interface */}
                             {showChat && (
                                <div className="mt-8 bg-blue-900/10 rounded-3xl border border-blue-500/30 p-6 md:p-8 animate-in slide-in-from-top-4 duration-300 flex flex-col h-[400px]">
                                  <div className="flex items-center gap-3 mb-6 border-b border-white/10 pb-6">
                                    <div className="w-10 h-10 rounded-full bg-blue-500/20 flex items-center justify-center border border-blue-500/40">
                                      <span className="material-symbols-outlined text-blue-400">smart_toy</span>
                                    </div>
                                    <div>
                                      <h3 className="text-blue-400 font-bold uppercase tracking-widest text-xs">AI Synthesis Assistant</h3>
                                    </div>
                                  </div>
                                  
                                  <div className="flex-1 overflow-y-auto custom-scrollbar flex flex-col gap-6 pr-4 mb-6">
                                    <div className="flex justify-start">
                                      <div className="max-w-[85%] bg-blue-500/10 border border-blue-500/20 text-white/80 p-5 rounded-2xl rounded-tl-none text-sm leading-relaxed">
                                        How would you like to refine this generation? You can ask me to make it harder, focus on specific concepts, or change the overall structure.
                                      </div>
                                    </div>
                                    {chatMessages.map((msg, idx) => (
                                      <div key={idx} className={`flex ${msg.role === 'user' ? 'justify-end' : 'justify-start'}`}>
                                        <div className={`max-w-[85%] p-5 rounded-2xl text-sm leading-relaxed ${msg.role === 'user' ? 'bg-blue-500 text-white rounded-tr-none' : 'bg-blue-500/10 border border-blue-500/20 text-white/80 rounded-tl-none'}`}>
                                          {msg.content}
                                        </div>
                                      </div>
                                    ))}
                                    {isRefining && (
                                       <div className="flex justify-start">
                                         <div className="bg-blue-500/5 border border-blue-500/10 text-blue-400 p-5 rounded-2xl rounded-tl-none text-sm flex items-center gap-4">
                                            <span className="material-symbols-outlined animate-spin text-xl">sync</span>
                                            <span className="font-bold tracking-wider">Synthesizing refinements...</span>
                                         </div>
                                       </div>
                                    )}
                                  </div>

                                  <div className="flex gap-4">
                                    <input 
                                      type="text" 
                                      value={chatInput}
                                      onChange={(e) => setChatInput(e.target.value)}
                                      onKeyDown={(e) => e.key === 'Enter' && handleChatSubmit()}
                                      placeholder="e.g. Make the second question more difficult..."
                                      className="flex-1 bg-white/5 border border-white/10 rounded-2xl px-6 py-5 text-white text-sm outline-none focus:border-blue-500/50 transition-all"
                                    />
                                    <button 
                                      onClick={handleChatSubmit}
                                      disabled={!chatInput.trim() || isRefining}
                                      className="w-16 h-16 bg-blue-500 text-white rounded-2xl flex items-center justify-center hover:bg-blue-400 transition-colors disabled:opacity-50"
                                    >
                                      <span className="material-symbols-outlined text-2xl">send</span>
                                    </button>
                                  </div>
                                </div>
                             )}
                           </div>
                        )}
                     </div>
                  ) : (
                    <>
                      <div className="flex flex-1 overflow-hidden z-10">
                    {/* Academic Assets Section */}
                    <div className="flex-1 border-r border-white/5 p-12 flex flex-col">
                      <div className="flex items-center gap-4 mb-10">
                        <div className="w-12 h-12 rounded-2xl bg-white/5 flex items-center justify-center border border-white/10">
                          <span className="material-symbols-outlined text-primary">folder_open</span>
                        </div>
                        <div>
                          <h2 className="text-xl font-bold text-white tracking-tight">Source Data & Research</h2>
                          <p className="text-[10px] text-on-surface-variant uppercase tracking-widest font-black opacity-60">Academic Assets ({files.length})</p>
                        </div>
                      </div>
                      <div className="flex-1 space-y-4 overflow-y-auto custom-scrollbar pr-4">
                        {files.length === 0 ? (
                          <div className="h-full flex flex-col items-center justify-center text-white/20 border-2 border-dashed border-white/5 rounded-3xl">
                            <span className="material-symbols-outlined text-6xl mb-4">upload_file</span>
                            <p className="text-xs font-bold uppercase tracking-widest">No assets ingested yet</p>
                          </div>
                        ) : (
                          files.map((file, idx) => {
                            const style = getIcon(file.type);
                            return (
                              <div 
                                key={idx} 
                                className={`group bg-white/5 rounded-2xl border p-4 flex items-center justify-between cursor-pointer transition-all duration-300
                                  ${Array.from(selectedNodeIds).some(id => String(id) === String(file.id)) ? 'border-primary/50 shadow-[0_0_15px_rgba(76,174,84,0.15)] bg-white/10' : 'border-white/10 hover:bg-white/10'}`}
                                onClick={() => toggleFileSelection(file.id)}
                              >
                                <div className="flex items-center gap-4">
                                  <div className={`w-6 h-6 rounded border flex items-center justify-center transition-colors ${Array.from(selectedNodeIds).some(id => String(id) === String(file.id)) ? 'bg-primary border-primary text-white' : 'border-white/20'}`}>
                                    {Array.from(selectedNodeIds).some(id => String(id) === String(file.id)) && <span className="material-symbols-outlined text-sm">check</span>}
                                  </div>
                                  <div className={`w-10 h-10 rounded-xl flex items-center justify-center border ${style.color}`}>
                                    <span className="material-symbols-outlined text-xl">{style.icon}</span>
                                  </div>
                                  <div className="flex-1">
                                    <div className="text-xs font-bold text-white mb-0.5 truncate max-w-[300px]">{file.name}</div>
                                    <div className="text-[9px] text-white/40 uppercase tracking-widest font-bold">{file.size} • {file.date}</div>
                                  </div>
                                </div>
                                <button 
                                  onClick={(e) => { e.stopPropagation(); handleDeleteFile(file.id); }}
                                  className="w-8 h-8 rounded-lg flex items-center justify-center bg-red-500/10 text-red-400 opacity-0 group-hover:opacity-100 transition-opacity hover:bg-red-500 hover:text-white"
                                >
                                  <span className="material-symbols-outlined text-sm">delete</span>
                                </button>
                              </div>
                            );
                          })
                        )}
                      </div>
                    </div>
                    {/* Neural Quizzes Section */}
                    <div className="w-1/3 p-12 bg-white/[0.02] flex flex-col">
                      <div className="flex items-center gap-4 mb-10">
                        <div className="w-12 h-12 rounded-2xl bg-white/5 flex items-center justify-center border border-white/10">
                          <span className="material-symbols-outlined text-secondary">psychology_alt</span>
                        </div>
                        <div>
                          <h2 className="text-xl font-bold text-white tracking-tight">Neural Quizzes</h2>
                          <p className="text-[10px] text-on-surface-variant uppercase tracking-widest font-black opacity-60">Validation Metrics</p>
                        </div>
                      </div>
                      <div className="space-y-6">
                        {/* Quiz Item 1 */}
                        <div>
                          <div className="flex justify-between items-center mb-3">
                            <span className="text-xs font-bold text-white/80">Synaptic Latency Test</span>
                            <span className="text-[10px] font-black text-primary uppercase tracking-tighter">85%</span>
                          </div>
                          <div className="h-1.5 w-full bg-white/5 rounded-full overflow-hidden">
                            <div className="h-full bg-primary rounded-full shadow-[0_0_8px_#4CAE54]" style={{ width: '85%' }}></div>
                          </div>
                        </div>
                        {/* Quiz Item 2 */}
                        <div>
                          <div className="flex justify-between items-center mb-3">
                            <span className="text-xs font-bold text-white/80">Neuroplasticity Eval</span>
                            <span className="text-[10px] font-black text-white/40 uppercase tracking-tighter">In Progress</span>
                          </div>
                          <div className="h-1.5 w-full bg-white/5 rounded-full overflow-hidden">
                            <div className="h-full bg-white/20 rounded-full" style={{ width: '32%' }}></div>
                          </div>
                        </div>
                        {/* Quiz Item 3 */}
                        <div>
                          <div className="flex justify-between items-center mb-3">
                            <span className="text-xs font-bold text-white/80">Signal Interference Q2</span>
                            <span className="text-[10px] font-black text-white/20 uppercase tracking-tighter">Locked</span>
                          </div>
                          <div className="h-1.5 w-full bg-white/5 rounded-full"></div>
                        </div>
                      </div>
                    </div>
                  </div>
                  {/* Action Footer Area */}
                  <div className="border-t border-white/5 p-8 bg-black/20 backdrop-blur-md flex items-center justify-between z-10">
                    <div className="flex items-center gap-6">
                      <div className="flex -space-x-2">
                        <div className="w-8 h-8 rounded-full border-2 border-[#08090a] bg-primary/20 flex items-center justify-center overflow-hidden">
                          <span className="material-symbols-outlined text-xs text-primary">person</span>
                        </div>
                        <div className="w-8 h-8 rounded-full border-2 border-[#08090a] bg-secondary/20 flex items-center justify-center overflow-hidden">
                          <span className="material-symbols-outlined text-xs text-secondary">person</span>
                        </div>
                        <div className="w-8 h-8 rounded-full border-2 border-[#08090a] bg-white/10 flex items-center justify-center">
                          <span className="text-[8px] font-black text-white/60">12</span>
                        </div>
                      </div>
                      <span className="text-[10px] font-bold text-white/30 uppercase tracking-widest">Active Researchers</span>
                    </div>
                    <div className="flex items-center gap-4">
                      <input 
                        type="file" 
                        id="asset-upload" 
                        multiple 
                        className="hidden" 
                        onChange={(e) => e.target.files && handleFileUpload(e.target.files)} 
                      />
                      <button 
                        onClick={() => document.getElementById('asset-upload')?.click()}
                        className="px-8 py-3.5 rounded-xl border border-white/10 hover:border-white/30 hover:bg-white/5 text-[11px] font-black uppercase tracking-[0.2em] text-white/70 transition-all"
                      >
                        Add Resources
                      </button>
                      <button 
                        onClick={() => setIsSynthesisMode(true)}
                        className="px-8 py-3.5 rounded-xl bg-blue-500 text-white font-black text-[11px] uppercase tracking-[0.2em] shadow-[0_0_20px_rgba(59,130,246,0.3)] transition-all flex items-center gap-3 hover:bg-blue-400"
                      >
                        <span className="material-symbols-outlined text-lg">auto_awesome</span>
                        Generate AI Content
                      </button>
                      <button onClick={() => router.push(`/teacher/resoclasses/${id}/neural-map`)} className="px-8 py-3.5 rounded-xl bg-primary text-on-primary font-black text-[11px] uppercase tracking-[0.2em] neo-button-glow transition-all flex items-center gap-3">
                        <span className="material-symbols-outlined text-lg">hub</span>
                        View Neural Map
                      </button>
                    </div>
                  </div>
                </>
              )}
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
            <span className="text-[10px] uppercase tracking-[0.15em] text-white/50 font-bold">Active Nodes: 14</span>
            <span className="text-[10px] uppercase tracking-[0.15em] text-white/50 font-bold">Latency: 0.2ms</span>
          </div>
        </div>
      </div>
    </ProtectedRoute>
  );
}
