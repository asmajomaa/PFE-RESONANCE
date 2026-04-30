"use client";

import React, { useEffect, useState, use } from 'react';
import Link from 'next/link';
import dynamic from 'next/dynamic';
import UserDropdown from '../../../components/UserDropdown';

// Dynamically import ForceGraph3D to avoid SSR issues
const ForceGraph3D = dynamic(() => import('react-force-graph-3d'), { ssr: false });

interface ClassFile {
  id: string;
  name: string;
  type: 'pdf' | 'json' | 'doc' | 'video';
  size: string;
  url: string;
}

interface Quiz {
  id: string;
  title: string;
  questionsCount: number;
  difficulty: 'Beginner' | 'Intermediate' | 'Advanced';
  duration: string;
}

const MOCK_FILES: Record<string, ClassFile[]> = {
  "1": [
    { id: 'f1', name: 'Neural_Dynamics_Introduction.pdf', type: 'pdf', size: '2.4 MB', url: '#' },
    { id: 'f2', name: 'Synaptic_Weight_dataset.json', type: 'json', size: '1.1 MB', url: '#' },
    { id: 'f3', name: 'Biological_Neural_Systems.pdf', type: 'pdf', size: '4.8 MB', url: '#' },
    { id: 'f4', name: 'Optimization_Algorithms_v2.doc', type: 'doc', size: '850 KB', url: '#' },
  ],
  "2": [
    { id: 'f5', name: 'Quantum_Entanglement_Basics.pdf', type: 'pdf', size: '3.1 MB', url: '#' },
    { id: 'f6', name: 'Qubit_States_Visualization.json', type: 'json', size: '0.5 MB', url: '#' },
  ]
};

const MOCK_QUIZZES: Record<string, Quiz[]> = {
  "1": [
    { id: 'q1', title: 'Module 1: Basic Perceptrons', questionsCount: 10, difficulty: 'Beginner', duration: '15 min' },
    { id: 'q2', title: 'Module 2: Backpropagation Theory', questionsCount: 15, difficulty: 'Intermediate', duration: '25 min' },
    { id: 'q3', title: 'Advanced Gradient Descent', questionsCount: 8, difficulty: 'Advanced', duration: '20 min' },
  ],
  "2": [
    { id: 'q4', title: 'Quantum Superposition Quiz', questionsCount: 5, difficulty: 'Beginner', duration: '10 min' },
  ]
};

export default function ResoclassDetailPage({ params }: { params: Promise<{ id: string }> }) {
  const resolvedParams = use(params);
  const id = resolvedParams.id;
  
  const [classTitle, setClassTitle] = useState("ResoClass Instance");
  const [leftCollapsed, setLeftCollapsed] = useState(false);
  const [rightCollapsed, setRightCollapsed] = useState(false);
  const [grades, setGrades] = useState<Record<string, number>>({});
  const [activeQuiz, setActiveQuiz] = useState<Quiz | null>(null);
  const [quizStep, setQuizStep] = useState(0); // 0: Start, 1: Answering, 2: Result
  const [graphData, setGraphData] = useState({ nodes: [], links: [] });

  useEffect(() => {
    // Load class title
    const saved = localStorage.getItem('reso_classes');
    const initialClasses = [
      { id: 1, title: "Neural Network Synapse Mapping" },
      { id: 2, title: "Quantum Entanglement Study" },
      { id: 3, title: "Biomedical Resonance Analytics" }
    ];

    let foundTitle = "";
    const matchedInitial = initialClasses.find(c => String(c.id) === id);
    if (matchedInitial) {
      foundTitle = matchedInitial.title;
    } else if (saved) {
      try {
        const customClasses = JSON.parse(saved);
        const matchedCustom = customClasses.find((c: any) => String(c.id) === id);
        if (matchedCustom) foundTitle = matchedCustom.title;
      } catch (e) {}
    }
    if (foundTitle) setClassTitle(foundTitle);

    // Load grades
    const savedGrades = localStorage.getItem(`grades_${id}`);
    if (savedGrades) setGrades(JSON.parse(savedGrades));

    // Initialize Graph Data (Mock patterns between files and concepts)
    const currentFiles = MOCK_FILES[id] || MOCK_FILES["1"];
    const nodes = [
      { id: 'central', name: foundTitle || 'Core Concept', val: 20, color: '#4CAE54' },
      ...currentFiles.map(f => ({ id: f.id, name: f.name, val: 10, color: '#2196f3' })),
      { id: 'q_core', name: 'Validation Hub', val: 15, color: '#ff7351' }
    ];
    const links = currentFiles.map(f => ({ source: 'central', target: f.id }));
    links.push({ source: 'central', target: 'q_core' });
    
    setGraphData({ nodes, links } as any);

    // Parallax background
    const bg = document.querySelector('.bg-fixed-image') as HTMLElement;
    const handleMouseMove = (e: MouseEvent) => {
      const moveX = (e.clientX - window.innerWidth / 2) * 0.003;
      const moveY = (e.clientY - window.innerHeight / 2) * 0.003;
      if (bg) bg.style.transform = `translate(${moveX}px, ${moveY}px)`;
    };
    document.addEventListener('mousemove', handleMouseMove);
    return () => document.removeEventListener('mousemove', handleMouseMove);
  }, [id]);

  const handleStartQuiz = (quiz: Quiz) => {
    setActiveQuiz(quiz);
    setQuizStep(1);
  };

  const handleFinishQuiz = () => {
    if (!activeQuiz) return;
    const mockGrade = Math.floor(Math.random() * 41) + 60; // Random grade between 60-100
    const newGrades = { ...grades, [activeQuiz.id]: mockGrade };
    setGrades(newGrades);
    localStorage.setItem(`grades_${id}`, JSON.stringify(newGrades));
    setQuizStep(2);
  };

  const closeQuiz = () => {
    setActiveQuiz(null);
    setQuizStep(0);
  };

  const getFileIcon = (type: ClassFile['type']) => {
    switch (type) {
      case 'pdf': return <span className="material-symbols-outlined text-red-400">picture_as_pdf</span>;
      case 'json': return <span className="material-symbols-outlined text-cyan-400">data_object</span>;
      case 'video': return <span className="material-symbols-outlined text-orange-400">video_library</span>;
      default: return <span className="material-symbols-outlined text-blue-400">description</span>;
    }
  };

  return (
    <div className="bg-surface text-on-surface selection:bg-primary/30 selection:text-primary min-h-screen font-manrope overflow-hidden h-screen flex flex-col">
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
            <Link href="/student/resoclasses" className="flex items-center gap-2 group text-on-surface/50 hover:text-primary transition-colors uppercase tracking-widest text-[10px] font-bold">
              <span className="material-symbols-outlined text-sm group-hover:-translate-x-1 transition-transform">arrow_back</span>
              Back to Classes
            </Link>
          </div>
          <UserDropdown />
        </div>
      </header>

      <div className="flex-1 flex p-6 gap-6 overflow-hidden min-h-0">
        {/* Left Side: Knowledge Repository */}
        <aside className={`glass-panel rounded-3xl flex flex-col overflow-hidden border-white/5 transition-all duration-700 ease-in-out relative ${leftCollapsed ? 'w-20' : 'w-80'}`}>
          <div className={`flex items-center justify-between p-6 border-b border-white/5 ${leftCollapsed ? 'flex-col gap-4' : ''}`}>
            {!leftCollapsed && <h2 className="text-xs font-bold uppercase tracking-widest text-white/40">Repository</h2>}
            <button onClick={() => setLeftCollapsed(!leftCollapsed)} className="size-8 rounded-lg bg-white/5 flex items-center justify-center hover:bg-primary transition-all">
              <span className={`material-symbols-outlined text-white/40 transition-transform duration-500 ${leftCollapsed ? 'rotate-180' : ''}`}>
                {leftCollapsed ? 'chevron_right' : 'chevron_left'}
              </span>
            </button>
          </div>
          
          <div className={`flex-1 overflow-y-auto p-4 space-y-3 custom-scrollbar ${leftCollapsed ? 'hidden' : 'block'}`}>
            {(MOCK_FILES[id] || MOCK_FILES["1"]).map(file => (
              <div key={file.id} className="group p-4 rounded-2xl bg-white/5 border border-white/5 hover:border-primary/30 transition-all flex flex-col gap-2">
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-3 overflow-hidden">
                    {getFileIcon(file.type)}
                    <span className="text-white/80 truncate font-medium text-xs">{file.name}</span>
                  </div>
                  <a href={file.url} download className="size-8 rounded-lg flex items-center justify-center bg-white/5 text-white/30 hover:bg-primary/20 hover:text-primary transition-all">
                    <span className="material-symbols-outlined text-sm">download</span>
                  </a>
                </div>
                <span className="text-[9px] font-bold text-white/20 uppercase tracking-widest">{file.size}</span>
              </div>
            ))}
          </div>
          
          {leftCollapsed && (
            <div className="absolute inset-0 top-20 flex flex-col items-center pt-8 pointer-events-none opacity-20">
              <span className="material-symbols-outlined text-3xl mb-8">inventory_2</span>
              <div className="[writing-mode:vertical-lr] rotate-180 text-[10px] font-black uppercase tracking-[0.5em] text-white/40 whitespace-nowrap">REPOSITORY</div>
            </div>
          )}
        </aside>

        {/* Center: Neural Nexus (Graph) */}
        <main className="flex-1 glass-panel rounded-3xl flex flex-col relative overflow-hidden border-white/5">
          <div className="absolute top-8 left-8 z-10 pointer-events-none">
            <span className="text-primary text-[10px] font-black tracking-[0.3em] uppercase opacity-70">Neural Nexus v1.2</span>
            <h1 className="text-3xl font-headline font-light tracking-tight text-white mt-1 uppercase">
              {classTitle}
            </h1>
          </div>

          <div className="flex-1 bg-black/40">
            <ForceGraph3D
              graphData={graphData}
              backgroundColor="rgba(0,0,0,0)"
              nodeLabel="name"
              nodeColor={node => (node as any).color}
              nodeRelSize={6}
              linkColor={() => 'rgba(255,255,255,0.1)'}
              linkDirectionalParticles={1}
              linkDirectionalParticleSpeed={0.005}
              showNavInfo={false}
            />
          </div>

          <div className="absolute bottom-8 left-8 right-8 flex justify-between items-end pointer-events-none">
            <div className="glass-panel p-4 rounded-xl border-white/5 bg-black/60 pointer-events-auto">
              <div className="flex items-center gap-4">
                <div className="flex items-center gap-2">
                  <div className="size-2 rounded-full bg-primary animate-pulse"></div>
                  <span className="text-[9px] font-bold text-white/40 uppercase tracking-widest">Neural Link Active</span>
                </div>
                <div className="h-4 w-px bg-white/10"></div>
                <span className="text-[9px] font-bold text-white/40 uppercase tracking-widest">{(MOCK_FILES[id] || MOCK_FILES["1"]).length} Nodes Detected</span>
              </div>
            </div>
          </div>
        </main>

        {/* Right Side: Evaluation Clusters */}
        <aside className={`glass-panel rounded-3xl flex flex-col overflow-hidden border-white/5 transition-all duration-700 ease-in-out relative ${rightCollapsed ? 'w-20' : 'w-80'}`}>
          <div className={`flex items-center justify-between p-6 border-b border-white/5 ${rightCollapsed ? 'flex-col gap-4' : ''}`}>
            <button onClick={() => setRightCollapsed(!rightCollapsed)} className="size-8 rounded-lg bg-white/5 flex items-center justify-center hover:bg-primary transition-all">
              <span className={`material-symbols-outlined text-white/40 transition-transform duration-500 ${rightCollapsed ? '' : 'rotate-180'}`}>
                {rightCollapsed ? 'chevron_left' : 'chevron_right'}
              </span>
            </button>
            {!rightCollapsed && <h2 className="text-xs font-bold uppercase tracking-widest text-white/40">Evaluation</h2>}
          </div>

          <div className={`flex-1 overflow-y-auto p-4 space-y-4 custom-scrollbar ${rightCollapsed ? 'hidden' : 'block'}`}>
            {(MOCK_QUIZZES[id] || MOCK_QUIZZES["1"]).map(quiz => (
              <div key={quiz.id} className="glass-panel p-5 rounded-2xl bg-white/5 border border-white/5 hover:border-primary/30 transition-all flex flex-col gap-4 group">
                <div className="flex justify-between items-start">
                  <div className="space-y-1">
                    <h3 className="text-sm font-bold text-white group-hover:text-primary transition-colors">{quiz.title}</h3>
                    <div className="flex items-center gap-2 text-[9px] font-black uppercase tracking-widest text-white/30">
                      <span>{quiz.questionsCount} Questions</span>
                      <span className="size-1 rounded-full bg-white/20"></span>
                      <span>{quiz.difficulty}</span>
                    </div>
                  </div>
                  {grades[quiz.id] !== undefined && (
                    <div className="px-2 py-1 rounded bg-primary/10 border border-primary/20">
                      <span className="text-primary font-bold text-xs">{grades[quiz.id]}%</span>
                    </div>
                  )}
                </div>
                
                <button 
                  onClick={() => handleStartQuiz(quiz)}
                  className="w-full py-3 bg-white/5 hover:bg-primary hover:text-white border border-white/5 text-[10px] font-black uppercase tracking-widest rounded-xl transition-all"
                >
                  {grades[quiz.id] !== undefined ? 'Retake Analysis' : 'Initialize Analysis'}
                </button>
              </div>
            ))}
          </div>

          {rightCollapsed && (
            <div className="absolute inset-0 top-20 flex flex-col items-center pt-8 pointer-events-none opacity-20">
              <span className="material-symbols-outlined text-3xl mb-8">quiz</span>
              <div className="[writing-mode:vertical-lr] text-[10px] font-black uppercase tracking-[0.5em] text-white/40 whitespace-nowrap">EVALUATION</div>
            </div>
          )}
        </aside>
      </div>

      {/* Quiz Modal Overlay */}
      {activeQuiz && (
        <div className="fixed inset-0 z-[100] flex items-center justify-center p-6 animate-in fade-in duration-300">
          <div className="absolute inset-0 bg-black/80 backdrop-blur-xl" onClick={closeQuiz}></div>
          <div className="relative w-full max-w-2xl glass-panel rounded-[2.5rem] border-white/10 overflow-hidden shadow-2xl animate-in zoom-in-95 duration-500">
            {quizStep === 1 ? (
              <div className="p-12 flex flex-col items-center text-center">
                <div className="size-20 rounded-3xl bg-primary/20 flex items-center justify-center border border-primary/30 mb-8 animate-resonance-sphere">
                  <span className="material-symbols-outlined text-4xl text-primary">psychology</span>
                </div>
                <h2 className="text-3xl font-headline font-light text-white mb-2">{activeQuiz.title}</h2>
                <p className="text-white/40 text-sm mb-12 max-w-md">Neural calibration in progress. Answer the following diagnostic patterns to validate your synchronization with the class core.</p>
                
                <div className="w-full space-y-6 mb-12 text-left">
                  <div className="p-6 rounded-2xl bg-white/5 border border-white/5 hover:border-primary/40 transition-all cursor-pointer group">
                    <p className="text-sm text-white/80">Identify the primary synaptic transmitter in high-load coherence operations?</p>
                  </div>
                  <div className="grid grid-cols-2 gap-4">
                    {['Neural Flux', 'Quantum Coherence', 'Resonance Pattern', 'Weight Bias'].map((ans, i) => (
                      <button key={i} className="p-4 rounded-xl border border-white/10 bg-white/5 text-[10px] font-bold uppercase tracking-widest text-white/40 hover:border-primary hover:text-primary transition-all">
                        {ans}
                      </button>
                    ))}
                  </div>
                </div>

                <button onClick={handleFinishQuiz} className="w-full h-14 bg-primary text-white rounded-2xl font-black uppercase tracking-[0.2em] shadow-lg shadow-primary/20 hover:brightness-110 active:scale-[0.98] transition-all">
                  Finalize Synchronization
                </button>
              </div>
            ) : (
              <div className="p-12 flex flex-col items-center text-center">
                <div className="size-24 rounded-full border-4 border-primary/30 flex items-center justify-center mb-8 relative">
                   <div className="absolute inset-0 rounded-full border-4 border-primary animate-ping opacity-20"></div>
                   <span className="text-4xl font-black text-primary">{grades[activeQuiz.id]}%</span>
                </div>
                <h2 className="text-3xl font-headline font-light text-white mb-2">Analysis Complete</h2>
                <p className="text-white/40 text-sm mb-12">Your synchronization level with <span className="text-white font-bold">{activeQuiz.title}</span> has been established.</p>
                
                <div className="w-full glass-panel bg-primary/5 p-6 rounded-2xl border border-primary/20 mb-8">
                  <div className="flex justify-between text-[10px] font-black uppercase tracking-widest text-primary mb-2">
                    <span>Neural Retention</span>
                    <span>{grades[activeQuiz.id]}%</span>
                  </div>
                  <div className="h-2 bg-white/5 rounded-full overflow-hidden">
                    <div className="h-full bg-primary" style={{ width: `${grades[activeQuiz.id]}%` }}></div>
                  </div>
                </div>

                <button onClick={closeQuiz} className="px-12 h-14 bg-white/10 border border-white/10 text-white rounded-2xl font-black uppercase tracking-[0.2em] hover:bg-white/20 transition-all">
                  Return to Hub
                </button>
              </div>
            )}
          </div>
        </div>
      )}

      <style jsx>{`
        .header-glass {
          background: rgba(12, 14, 18, 0.7);
          backdrop-filter: blur(20px);
          border-bottom: 1px solid rgba(255, 255, 255, 0.05);
        }
        @keyframes resonance-sphere {
          0%, 100% { transform: scale(1); filter: brightness(1); }
          50% { transform: scale(1.05); filter: brightness(1.2); }
        }
        .animate-resonance-sphere {
          animation: resonance-sphere 4s ease-in-out infinite;
        }
      `}</style>
    </div>
  );
}
