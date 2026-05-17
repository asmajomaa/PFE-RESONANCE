"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { useParams, useRouter, usePathname } from "next/navigation";
import UserDropdown from "../../../components/UserDropdown";
import ProtectedRoute from "../../../components/Auth/ProtectedRoute";
import StudentSidebar from "../../../components/StudentSidebar";

export default function StudentResoclassDetailPage() {
  const params = useParams();
  const id = params?.id;
  const router = useRouter();
  const pathname = usePathname();
  
  const [resoclass, setResoclass] = useState<any>(null);
  const [files, setFiles] = useState<any[]>([]);
  const [mastery, setMastery] = useState<number>(0);
  const [engagement, setEngagement] = useState<number>(0);
  const [publishedQuiz, setPublishedQuiz] = useState<any>(null);
  const [publishedExercise, setPublishedExercise] = useState<any>(null);
  const [activeView, setActiveView] = useState<'assets' | 'assessments'>('assets');

  useEffect(() => {
    // Load class details
    const savedClasses = localStorage.getItem('reso_classes');
    const INITIAL_CLASSES = [
      { id: '1', title: "Neural Network Synapse Mapping", img: "https://lh3.googleusercontent.com/aida-public/AB6AXuDqIaOeAdkoyXd-MDn_Dv1sXs4g0Cn4wXkFR3d2fkkFPn4r08qY09xJ4cu9iaKcVxrmDXDmi74MGFyg3J2KO5Jv4SsgumffiWzH4bSWh-8fveoFzzhL0YEfoJ2Tkjm5Wm-KJTjyP6afoEBoiUvNH1zxvJ83003YWw7vrpIrI3-gGqAAVWkOahVah2i5Le40C36vBhl2_VTSKR58mGt9Of7CMQ1AKZ87y15En-BVAQ7ZwtF7pzCUNK6ldXQchAs6Iou8FAN0PoitHVYw" },
      { id: '2', title: "Quantum Entanglement Study", img: "https://lh3.googleusercontent.com/aida-public/AB6AXuAIN3uWbWkNPsYutCuT_QqeqVxkOZqeiLPEA99XKMDits09RFLF9dCVpn0FppTN5yNvSRcnwv1CKPWwTnSlBDmMmn8_ZUPv_nYWgA4zdyuJnR6orzajjwu7tYmTJb7Pn0lWYOmamp4z7Lvq8ZwyNauX4MPIeCE9okP-eRZOMrtRJXGd0E1UoYMut2fhBHKOakUKVc3MUYr0Nnwb2lQxiAhc4aD7AHt-XWaTf967Fe3GqWWQjTLZB4PTri0VlSkxphvVcfdWBX8CM014" },
      { id: '3', title: "Biomedical Resonance Analytics", img: "https://lh3.googleusercontent.com/aida-public/AB6AXuAxP9vUOfpw-cL_YLjwsWdUdvda15tzIilAg0IGu-oozHoT8JrDasLUAB3tA8nL4UvsuLq8NvXUrYOa_7gJMIP-gbmmjJRnRczO7QD7TkU-dOEaoc7yyUUB9HrE_llDhhAULWIOPLQZPFh7wil7_mZDsaVKL1HTlkTcZWgBKNcCPlyVbYVHRT5fpc751GfrgQ3F3su4jS8S6i1wTDnqB4c4nQdA-aK0GtBxrF2qeKLzakgkySMs46uh8oCtzBwQnbFlVAxwDgUwLJWG" }
    ];

    if (savedClasses) {
      try {
        const classes = JSON.parse(savedClasses);
        const all = [...INITIAL_CLASSES, ...classes];
        const found = all.find(c => String(c.id) === String(id));
        if (found) setResoclass(found);
        else setResoclass({ title: "Neural Network Synapse Mapping", id: id });
      } catch (e) { console.error("Failed to load class data"); }
    } else {
      const found = INITIAL_CLASSES.find(c => String(c.id) === String(id));
      setResoclass(found || { title: "Neural Network Synapse Mapping", id: id });
    }

    // Load assets for this class
    const savedAssets = localStorage.getItem(`reso_assets_${id}`);
    if (savedAssets) {
      try {
        setFiles(JSON.parse(savedAssets));
      } catch (e) { console.error("Failed to load assets"); }
    } else if (id === '1') {
      // Mock assets for the first initial class
      setFiles([
        { name: "Neuro_Connect_Vol4.pdf", size: "14.2 MB", date: "Oct 24, 2023", type: "pdf" },
        { name: "Synaptic_Response_Data.csv", size: "2.8 MB", date: "Nov 02, 2023", type: "csv" },
        { name: "Abstract_Draft_Final.docx", size: "450 KB", date: "Yesterday", type: "docx" }
      ]);
    }

    // Compute mastery from quiz history stored in localStorage
    try {
      const quizHistory = localStorage.getItem(`quiz_results_class_${id}`);
      if (quizHistory) {
        const results = JSON.parse(quizHistory);
        if (Array.isArray(results) && results.length > 0) {
          const avgScore = results.reduce((sum: number, r: any) => sum + (r.score || 0), 0) / results.length;
          setMastery(Math.round(avgScore));
        }
      }
    } catch (e) { /* no quiz data yet */ }

    // Compute engagement from file count + graph generation status
    const hasGraph = !!localStorage.getItem(`graph_student_class_${id}`);
    const fileCount = files.length || 0;
    const engagementScore = Math.min(100, (fileCount > 0 ? 30 : 0) + (hasGraph ? 40 : 0) + (fileCount * 5));
    setEngagement(engagementScore);

    // Load published content from teacher
    const loadPublished = async () => {
      try {
        const API_URL = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';
        const res = await fetch(`${API_URL}/published_content/${id}`);
        if (res.ok) {
          const data = await res.json();
          if (data.quiz) setPublishedQuiz(data.quiz);
          if (data.exercise) setPublishedExercise(data.exercise);
        }
      } catch (err) {
        console.error("Failed to load published content:", err);
      }
    };
    loadPublished();

    const bg = document.querySelector('.bg-fixed-image') as HTMLElement;
    const handleMouseMove = (e: MouseEvent) => {
      const moveX = (e.clientX - window.innerWidth / 2) * 0.003;
      const moveY = (e.clientY - window.innerHeight / 2) * 0.003;
      if (bg) bg.style.transform = `translate(${moveX}px, ${moveY}px)`;
    };
    document.addEventListener('mousemove', handleMouseMove);
    
    // Poll for new published content every 10 seconds (FIX 5)
    const interval = setInterval(loadPublished, 10000);

    return () => {
      document.removeEventListener('mousemove', handleMouseMove);
      clearInterval(interval);
    };
  }, [id]);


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
    <ProtectedRoute allowedRoles={['student']}>
      <div 
        className="bg-surface text-on-surface selection:bg-primary/30 selection:text-primary min-h-screen overflow-x-hidden"
      >
        {/* Background Layers */}
        <div className="fixed inset-0 bg-fixed-image -z-20"></div>
        <div className="fixed inset-0 bg-[radial-gradient(circle_at_50%_50%,rgba(76,174,84,0.1),transparent_70%)] pointer-events-none -z-10 animate-pulse-slow"></div>


        <div className="flex min-h-screen">
          {/* SideNavBar */}
          <StudentSidebar />

          {/* Main Workspace */}
          <main className="flex-1 flex flex-col min-w-0 min-h-screen relative">
            {/* TopAppBar */}
            <header className="sticky top-0 w-full z-50 header-glass">
              <div className="flex items-center px-8 md:px-16 py-6 max-w-[1920px] mx-auto w-full justify-center relative">
                <div className="absolute right-8 md:right-16 flex items-center gap-4">
                  <Link href="/student/neural-map#saved" className="w-10 h-10 rounded-xl bg-white/5 border border-white/10 flex items-center justify-center text-white/40 hover:text-primary hover:border-primary/40 hover:bg-primary/5 transition-all group" title="Saved Connections">
                    <span className="material-symbols-outlined text-[20px] group-hover:animate-pulse">inventory_2</span>
                  </Link>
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
                  <button className="glass-panel p-3 rounded-xl border-white/10 text-on-surface/50 hover:text-white transition-all">
                    <span className="material-symbols-outlined">more_vert</span>
                  </button>
                </div>

                {/* Single High-Fidelity Glassmorphism Panel */}
                <div className="glass-panel rounded-[2.5rem] border-white/10 overflow-hidden flex flex-col h-[700px] shadow-2xl relative">
                  {/* Subtle ambient lighting inside panel */}
                  <div className="absolute top-0 right-0 w-96 h-96 bg-primary/5 blur-[120px] rounded-full -translate-y-1/2 translate-x-1/2"></div>
                  <div className="flex flex-1 overflow-hidden">
                    {/* Academic Assets Section */}
                    <div className="flex-1 border-r border-white/5 p-12 flex flex-col">
                      <div className="flex items-center justify-between mb-10">
                        <div className="flex items-center gap-4">
                          <div className="w-12 h-12 rounded-2xl bg-white/5 flex items-center justify-center border border-white/10">
                            <span className="material-symbols-outlined text-primary">{activeView === 'assets' ? 'folder_open' : 'assignment'}</span>
                          </div>
                          <div>
                            <h2 className="text-xl font-bold text-white tracking-tight">{activeView === 'assets' ? 'Source Data & Research' : 'Teacher Assessments'}</h2>
                            <p className="text-[10px] text-on-surface-variant uppercase tracking-widest font-black opacity-60">
                              {activeView === 'assets' ? `Academic Assets (${files.length})` : 'Published Content'}
                            </p>
                          </div>
                        </div>
                        <div className="flex bg-white/5 p-1 rounded-xl border border-white/10">
                          <button 
                            onClick={() => setActiveView('assets')}
                            className={`px-4 py-1.5 rounded-lg text-[9px] font-black uppercase tracking-widest transition-all ${activeView === 'assets' ? 'bg-primary text-white' : 'text-white/40 hover:text-white'}`}
                          >
                            Assets
                          </button>
                          <button 
                            onClick={() => setActiveView('assessments')}
                            className={`px-4 py-1.5 rounded-lg text-[9px] font-black uppercase tracking-widest transition-all ${activeView === 'assessments' ? 'bg-primary text-white' : 'text-white/40 hover:text-white'}`}
                          >
                            Assessments
                          </button>
                        </div>
                      </div>
                      <div className="flex-1 space-y-4 overflow-y-auto custom-scrollbar pr-4">
                        {activeView === 'assets' ? (
                          files.length === 0 ? (
                            <div className="h-full flex flex-col items-center justify-center text-white/20 border-2 border-dashed border-white/5 rounded-3xl">
                              <span className="material-symbols-outlined text-6xl mb-4">upload_file</span>
                              <p className="text-xs font-bold uppercase tracking-widest">No assets ingested yet</p>
                            </div>
                          ) : (
                            files.map((file, idx) => {
                              const style = getIcon(file.type);
                              return (
                                <div key={idx} className="glass-panel-hover p-4 rounded-2xl border border-white/5 flex items-center gap-4 group cursor-pointer animate-in fade-in slide-in-from-bottom-2 duration-300">
                                  <div className={`w-10 h-10 rounded-xl flex items-center justify-center border ${style.color}`}>
                                    <span className="material-symbols-outlined text-xl">{style.icon}</span>
                                  </div>
                                  <div className="flex-1">
                                    <div className="text-xs font-bold text-white mb-0.5 truncate max-w-[300px]">{file.name}</div>
                                    <div className="text-[9px] text-white/40 uppercase tracking-widest font-bold">{file.size} • {file.date}</div>
                                  </div>
                                  <span className="material-symbols-outlined text-white/20 group-hover:text-primary transition-colors">download</span>
                                </div>
                              );
                            })
                          )
                        ) : (
                          <div className="space-y-6">
                            {!publishedQuiz && !publishedExercise && (
                              <div className="h-full py-20 flex flex-col items-center justify-center text-white/20 border-2 border-dashed border-white/5 rounded-3xl">
                                <span className="material-symbols-outlined text-6xl mb-4">pending_actions</span>
                                <p className="text-xs font-bold uppercase tracking-widest">Waiting for teacher to publish...</p>
                              </div>
                            )}
                            
                            {publishedQuiz && (
                              <div className="bg-blue-500/5 rounded-3xl border border-blue-500/20 p-8">
                                <div className="flex items-center justify-between mb-6">
                                  <div className="flex items-center gap-3">
                                    <span className="material-symbols-outlined text-blue-400">quiz</span>
                                    <h3 className="text-lg font-bold text-white">Neural Synchrony Quiz</h3>
                                  </div>
                                  <Link href={`/student/quiz?id=${id}&source=published`}>
                                    <button className="px-6 py-2 bg-blue-500 text-white rounded-xl text-[10px] font-black uppercase tracking-widest hover:bg-blue-400 transition-all shadow-[0_0_15px_rgba(59,130,246,0.3)]">
                                      Attempt Now
                                    </button>
                                  </Link>
                                </div>
                                <p className="text-white/40 text-xs mb-4">{publishedQuiz.questions?.length || 0} Questions analyzed from multiresoclass connections.</p>
                              </div>
                            )}

                            {publishedExercise && (
                              <div className="bg-primary/5 rounded-3xl border border-primary/20 p-8">
                                <div className="flex items-center justify-between mb-6">
                                  <div className="flex items-center gap-3">
                                    <span className="material-symbols-outlined text-primary">assignment</span>
                                    <h3 className="text-lg font-bold text-white">Conceptual Exercises</h3>
                                  </div>
                                  <Link href={`/student/exercises?id=${id}&source=published`}>
                                    <button className="px-6 py-2 bg-primary text-white rounded-xl text-[10px] font-black uppercase tracking-widest hover:opacity-80 transition-all shadow-[0_0_15px_rgba(76,174,84,0.3)]">
                                      View Workbook
                                    </button>
                                  </Link>
                                </div>
                                <div className="space-y-4">
                                  {publishedExercise.exercises?.slice(0, 2).map((ex: any, i: number) => (
                                    <div key={i} className="bg-black/20 p-4 rounded-xl border border-white/5">
                                      <p className="text-white font-bold text-xs mb-1">{ex.title || ex.exercise || `Exercise ${i + 1}`}</p>
                                      <p className="text-white/40 text-[10px] truncate">{ex.problem || ex.description || ex.content}</p>
                                    </div>
                                  ))}
                                </div>
                              </div>
                            )}
                          </div>
                        )}
                      </div>
                    </div>
                    {/* Neural Progress Section */}
                    <div className="w-1/3 p-12 bg-white/[0.02] flex flex-col">
                      <div className="flex items-center gap-4 mb-10">
                        <div className="w-12 h-12 rounded-2xl bg-white/5 flex items-center justify-center border border-white/10">
                          <span className="material-symbols-outlined text-secondary">psychology_alt</span>
                        </div>
                        <div>
                          <h2 className="text-xl font-bold text-white tracking-tight">My Progress</h2>
                          <p className="text-[10px] text-on-surface-variant uppercase tracking-widest font-black opacity-60">Learning Metrics</p>
                        </div>
                      </div>
                      <div className="space-y-6">
                        {/* Progress Item 1 */}
                        <div>
                          <div className="flex justify-between items-center mb-3">
                            <span className="text-xs font-bold text-white/80">Concept Mastery</span>
                            <span className="text-[10px] font-black text-primary uppercase tracking-tighter">{mastery > 0 ? `${mastery}%` : 'No data yet'}</span>
                          </div>
                          <div className="h-1.5 w-full bg-white/5 rounded-full overflow-hidden">
                            <div className="h-full bg-primary rounded-full shadow-[0_0_8px_#4CAE54] transition-all duration-700" style={{ width: `${mastery}%` }}></div>
                          </div>
                        </div>
                        {/* Progress Item 2 */}
                        <div>
                          <div className="flex justify-between items-center mb-3">
                            <span className="text-xs font-bold text-white/80">Resource Engagement</span>
                            <span className="text-[10px] font-black text-white/40 uppercase tracking-tighter">{engagement > 60 ? 'High' : engagement > 30 ? 'Medium' : engagement > 0 ? 'Low' : 'None'}</span>
                          </div>
                          <div className="h-1.5 w-full bg-white/5 rounded-full overflow-hidden">
                            <div className="h-full bg-white/20 rounded-full transition-all duration-700" style={{ width: `${engagement}%` }}></div>
                          </div>
                        </div>
                      </div>
                      <Link href={`/student/quiz?node=${id}`} className="mt-auto">
                        <button className="w-full py-4 rounded-xl bg-white/5 border border-white/10 hover:border-primary/40 hover:bg-primary/5 text-primary text-[10px] font-black uppercase tracking-widest transition-all">
                          Start Neural Sync
                        </button>
                      </Link>
                    </div>
                  </div>
                  {/* Action Footer Area */}
                  <div className="border-t border-white/5 p-8 bg-black/20 backdrop-blur-md flex items-center justify-between">
                    <div className="flex items-center gap-6">
                      <div className="flex -space-x-2">
                        <div className="w-8 h-8 rounded-full border-2 border-[#08090a] bg-primary/20 flex items-center justify-center overflow-hidden">
                          <span className="material-symbols-outlined text-xs text-primary">person</span>
                        </div>
                        <div className="w-8 h-8 rounded-full border-2 border-[#08090a] bg-secondary/20 flex items-center justify-center overflow-hidden">
                          <span className="material-symbols-outlined text-xs text-secondary">person</span>
                        </div>
                        <div className="w-8 h-8 rounded-full border-2 border-[#08090a] bg-white/10 flex items-center justify-center">
                          <span className="text-[8px] font-black text-white/60">42</span>
                        </div>
                      </div>
                      <span className="text-[10px] font-bold text-white/30 uppercase tracking-widest">Peers Synchronizing</span>
                    </div>
                    <div className="flex items-center gap-4">
                      <button onClick={() => router.push(`/student/resoclasses/${id}/neural-map`)} className="px-8 py-3.5 rounded-xl bg-primary text-on-primary font-black text-[11px] uppercase tracking-[0.2em] neo-button-glow transition-all flex items-center gap-3">
                        <span className="material-symbols-outlined text-lg">hub</span>
                        View Multiresoclass Connection
                      </button>
                    </div>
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
            <span className="text-[10px] uppercase tracking-[0.15em] text-white/50 font-bold">Active Nodes: 14</span>
            <span className="text-[10px] uppercase tracking-[0.15em] text-white/50 font-bold">Latency: 0.2ms</span>
          </div>
        </div>
      </div>
    </ProtectedRoute>
  );
}
