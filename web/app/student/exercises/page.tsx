'use client';

import React, { useState, useEffect, Suspense } from 'react';
import { useAuth } from '../../context/AuthContext';
import Link from 'next/link';
import { useSearchParams } from 'next/navigation';

interface Exercise {
  id: number;
  title: string;
  description: string;
  type: string;
  difficulty: number;
  hints: string[];
  solution?: string;
}

function ExercisesContent() {
  const { token, user } = useAuth();
  const searchParams = useSearchParams();
  const nodeId = searchParams.get('node') || '0';
  const roomId = searchParams.get('id') || '';
  const sourceParam = searchParams.get('source') || '';

  const [exercises, setExercises] = useState<Exercise[]>([]);
  const [loading, setLoading] = useState(true);
  const [fetchError, setFetchError] = useState('');
  const [activeExercise, setActiveExercise] = useState(0);
  const [userAnswer, setUserAnswer] = useState('');
  const [showHint, setShowHint] = useState(false);
  const [showSolution, setShowSolution] = useState(false);
  const [completed, setCompleted] = useState<Set<number>>(new Set());

  const API_URL = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';

  const fallbackExercises: Exercise[] = [
    {
      id: 1,
      title: "Linear Regression Cost Function",
      description: "Given a dataset with features X = [[1,2],[3,4],[5,6]] and targets y = [3,7,11], compute the Mean Squared Error (MSE) for the weight vector w = [1, 1] with bias b = 0. Show your work step by step.",
      type: "calculation",
      difficulty: 3,
      hints: ["First compute predictions: ŷ = X·w + b", "MSE = (1/n) × Σ(yi - ŷi)²"],
      solution: "Predictions: [3, 7, 11]. MSE = (1/3)×[(3-3)² + (7-7)² + (11-11)²] = 0.0"
    },
    {
      id: 2,
      title: "Gradient Descent Step",
      description: "For a simple function f(x) = x² - 4x + 4, calculate one step of gradient descent starting from x₀ = 0 with learning rate α = 0.1. What is the new value of x after one iteration?",
      type: "calculation",
      difficulty: 4,
      hints: ["The gradient is f'(x) = 2x - 4", "Update rule: x_new = x_old - α × f'(x_old)"],
      solution: "f'(0) = 2(0) - 4 = -4. x₁ = 0 - 0.1×(-4) = 0.4"
    },
    {
      id: 3,
      title: "Bias-Variance Tradeoff Analysis",
      description: "A model achieves 98% accuracy on training data but only 62% on test data. Another model achieves 75% on training and 73% on test data. For each model, identify whether it suffers from high bias, high variance, or neither. Justify your reasoning.",
      type: "analysis",
      difficulty: 5,
      hints: ["High variance = large gap between training and test performance", "High bias = poor performance on both training and test"],
      solution: "Model 1: High variance (overfitting) — 36% gap. Model 2: Slight high bias but good generalization — only 2% gap."
    }
  ];

  useEffect(() => {
    const fetchExercises = async () => {
      try {
        let data: any = null;
        if (sourceParam === 'published' && roomId) {
          try {
            const response = await fetch(`${API_URL}/published_content/${roomId}`, {
              headers: token ? { 'Authorization': `Bearer ${token}` } : {},
            });
            if (response.ok) {
              const pubData = await response.json();
              if (pubData && pubData.exercise) data = pubData.exercise;
            }
          } catch (e) {
            console.warn("Failed to fetch published exercises from API", e);
          }
          if (!data) {
            const local = localStorage.getItem(`reso_published_exercise_${roomId}`);
            if (local) data = JSON.parse(local);
          }
        } else {
          const response = await fetch(`${API_URL}/exercises/${nodeId}`, {
            headers: token ? { 'Authorization': `Bearer ${token}` } : {},
          });
          if (response.ok) data = await response.json();
        }

        if (data && data.exercises && data.exercises.length > 0) {
          const mapped: Exercise[] = data.exercises.map((ex: any, idx: number) => ({
            id: idx + 1,
            title: ex.title || ex.exercise?.title || `Exercise ${idx + 1}`,
            description: ex.description || ex.exercise?.description || ex.problem || '',
            type: ex.type || ex.exercise?.type || 'problem',
            difficulty: ex.difficulty || ex.exercise?.difficulty || 3,
            hints: ex.hints || ex.exercise?.hints || [],
            solution: ex.solution || ex.exercise?.solution || ''
          }));
          setExercises(mapped);
        } else {
          setExercises(fallbackExercises);
        }
      } catch (err) {
        setExercises(fallbackExercises);
        setFetchError('Using offline exercise data');
      } finally {
        setLoading(false);
      }
    };
    fetchExercises();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [nodeId, roomId, sourceParam]);

  const handleSubmit = async () => {
    if (!userAnswer.trim()) return;
    const newCompleted = new Set(completed);
    newCompleted.add(activeExercise);
    setCompleted(newCompleted);
    setShowSolution(true);

    // Mastery loopback
    try {
      const resonanceScore = Math.min(1.0, (newCompleted.size / exercises.length) * 1.1);
      await fetch(`${API_URL}/mastery/update`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          ...(token ? { 'Authorization': `Bearer ${token}` } : {}),
        },
        body: JSON.stringify({
          student_id: token || 'anonymous',
          node_id: nodeId,
          score: resonanceScore
        })
      });
    } catch (err) {
      console.warn('Mastery sync failed:', err);
    }
  };

  const nextExercise = () => {
    if (activeExercise < exercises.length - 1) {
      setActiveExercise(activeExercise + 1);
      setUserAnswer('');
      setShowHint(false);
      setShowSolution(false);
    }
  };

  if (loading) {
    return (
      <div className="font-display bg-[#111117] text-white min-h-screen flex items-center justify-center">
        <div className="text-center">
          <div className="animate-spin rounded-full h-16 w-16 border-t-2 border-b-2 border-[#00E5FF] mx-auto mb-4"></div>
          <span className="text-[10px] font-black uppercase tracking-[0.3em] text-[#00E5FF]">Generating Exercises...</span>
        </div>
      </div>
    );
  }

  if (exercises.length === 0) {
    return (
      <div className="font-display bg-[#111117] text-white min-h-screen flex items-center justify-center">
        <div className="text-center max-w-md">
          <span className="material-symbols-outlined text-[#00E5FF]/40 text-6xl mb-4 block">exercise</span>
          <h2 className="text-2xl font-bold mb-2">No Exercises Available</h2>
          <p className="text-white/40 mb-6">Upload course materials first to generate practice exercises.</p>
          <Link href="/student" className="px-6 py-3 bg-[#00E5FF]/10 border border-[#00E5FF]/30 rounded-xl text-[#00E5FF] text-xs font-bold uppercase tracking-widest">
            Return to ResoRoom
          </Link>
        </div>
      </div>
    );
  }

  const current = exercises[activeExercise];
  const progress = ((completed.size) / exercises.length) * 100;

  const difficultyLabel = (d: number) => {
    if (d <= 2) return { text: 'Fundamental', color: 'text-green-400' };
    if (d <= 4) return { text: 'Procedural', color: 'text-yellow-400' };
    if (d <= 6) return { text: 'Strategic', color: 'text-orange-400' };
    return { text: 'Extended', color: 'text-red-400' };
  };

  const diff = difficultyLabel(current.difficulty);

  return (
    <div className="font-display bg-[#111117] text-white min-h-screen flex flex-col relative overflow-hidden">
      <div className="absolute inset-0 z-0 bg-[radial-gradient(circle_at_center,_#0a1a2e_0%,_#111117_100%)]"></div>

      {/* Header */}
      <header className="flex items-center justify-between border-b border-white/10 px-10 py-5 bg-[#111117]/80 backdrop-blur-md sticky top-0 z-50">
        <Link href="/" className="flex items-center gap-4 cursor-pointer group">
          <div className="w-12 h-12 rounded-xl bg-primary/10 flex items-center justify-center border border-primary/20 shadow-[0_0_20px_rgba(76,174,84,0.3)] group-hover:border-primary/40 transition-all">
            <span className="material-symbols-outlined text-primary text-[28px] animate-spin-slow">hub</span>
          </div>
          <span className="font-headline font-extrabold text-xl tracking-tight text-white uppercase drop-shadow-[0_0_8px_rgba(76,174,84,0.4)]">
            Resonance <span className="text-primary text-glow-primary">Engine</span>
          </span>
        </Link>
        <div className="flex flex-1 justify-center">
          <nav className="flex items-center gap-10">
            <span className="text-[#00E5FF] text-sm font-black border-b-2 border-[#00E5FF] pb-1 uppercase tracking-widest">Practice Lab</span>
            <Link href="/student" className="text-white/60 hover:text-[#00E5FF] text-sm font-bold transition-colors uppercase tracking-widest">Library</Link>
            <Link href={`/student/quiz?node=${nodeId}`} className="text-white/60 hover:text-[#0df259] text-sm font-bold transition-colors uppercase tracking-widest">Quiz</Link>
          </nav>
        </div>
        <div className="flex items-center gap-4">
          {fetchError && (
            <span className="text-[9px] font-bold text-yellow-500/70 uppercase tracking-widest">{fetchError}</span>
          )}
          <div className="flex items-center gap-3 bg-white/5 pl-2 pr-4 py-1.5 rounded-full border border-white/10 ring-1 ring-white/5">
            <div className="size-8 rounded-full bg-[#00E5FF]/20 flex items-center justify-center">
              <span className="material-symbols-outlined text-[#00E5FF] text-sm">person</span>
            </div>
            <span className="text-sm font-black tracking-tight">{user?.full_name || 'Scholar'}</span>
          </div>
        </div>
      </header>

      <main className="max-w-[1100px] mx-auto py-12 px-6 w-full relative z-10">
        {/* Title */}
        <div className="grid grid-cols-12 gap-8 mb-12 items-end">
          <div className="col-span-8">
            <h1 className="text-4xl font-black mb-2 tracking-tighter">Practice Lab <span className="text-[#00E5FF] font-light">#{String(activeExercise + 1).padStart(2, '0')}</span></h1>
            <p className="text-white/50 text-lg font-medium tracking-tight">Node {nodeId} — Hands-on Problem Solving</p>
          </div>
          <div className="col-span-4 flex justify-end">
            <div className="flex gap-6 glass-panel p-5 rounded-2xl border-[#00E5FF]/30 shadow-[0_0_20px_rgba(0,229,255,0.2)]">
              <div className="flex flex-col items-center">
                <div className="text-2xl font-black text-[#00E5FF] tabular-nums">{completed.size}</div>
                <div className="text-[10px] uppercase font-black tracking-[0.2em] text-white/40">Done</div>
              </div>
              <div className="text-2xl font-black text-white/20 self-center pb-3">/</div>
              <div className="flex flex-col items-center">
                <div className="text-2xl font-black text-white/60 tabular-nums">{exercises.length}</div>
                <div className="text-[10px] uppercase font-black tracking-[0.2em] text-white/40">Total</div>
              </div>
            </div>
          </div>
        </div>

        {/* Progress */}
        <div className="mb-12 px-2">
          <div className="flex justify-between items-center mb-4">
            <span className="text-[11px] font-black tracking-[0.3em] uppercase text-white/40">Practice Completion</span>
            <span className="text-sm font-black text-[#00E5FF]">{Math.round(progress)}% Complete</span>
          </div>
          <div className="h-2 w-full bg-white/5 rounded-full overflow-hidden p-0.5 border border-white/5">
            <div className="h-full bg-gradient-to-r from-[#00E5FF] to-[#0df259] rounded-full shadow-[0_0_15px_#00E5FF] transition-all duration-700" style={{ width: `${progress}%` }}></div>
          </div>
        </div>

        {/* Exercise selector tabs */}
        <div className="flex gap-3 mb-8 overflow-x-auto pb-2">
          {exercises.map((ex, idx) => (
            <button
              key={idx}
              onClick={() => { setActiveExercise(idx); setUserAnswer(''); setShowHint(false); setShowSolution(false); }}
              className={`flex items-center gap-2 px-5 py-3 rounded-xl text-xs font-black uppercase tracking-widest transition-all whitespace-nowrap
                ${activeExercise === idx
                  ? 'bg-[#00E5FF]/20 border border-[#00E5FF]/50 text-[#00E5FF]'
                  : completed.has(idx)
                    ? 'bg-[#0df259]/10 border border-[#0df259]/30 text-[#0df259]'
                    : 'bg-white/5 border border-white/10 text-white/50 hover:text-white hover:bg-white/10'}`}
            >
              {completed.has(idx) && <span className="material-symbols-outlined text-sm">check_circle</span>}
              Ex {idx + 1}
            </button>
          ))}
        </div>

        {/* Main Exercise Card */}
        <div className="glass-panel rounded-[2.5rem] p-12 overflow-hidden relative border border-white/10 shadow-2xl">
          {/* Exercise Header */}
          <div className="flex items-start justify-between mb-8">
            <div>
              <div className="inline-flex items-center gap-2 px-4 py-1.5 rounded-full bg-[#00E5FF]/10 border border-[#00E5FF]/20 text-[#00E5FF] text-[9px] font-black uppercase tracking-widest mb-4">
                <span className="size-2 rounded-full bg-[#00E5FF] animate-pulse shadow-[0_0_8px_#00E5FF]"></span>
                {current.type.toUpperCase()}
              </div>
              <h2 className="text-2xl font-black tracking-tight text-white mb-2">{current.title}</h2>
              <span className={`text-xs font-bold ${diff.color}`}>Difficulty: {diff.text} ({current.difficulty}/10)</span>
            </div>
            {completed.has(activeExercise) && (
              <div className="px-4 py-2 rounded-xl bg-[#0df259]/10 border border-[#0df259]/30">
                <span className="text-[#0df259] text-xs font-black uppercase tracking-widest flex items-center gap-2">
                  <span className="material-symbols-outlined text-sm">verified</span> Completed
                </span>
              </div>
            )}
          </div>

          {/* Problem Description */}
          <div className="bg-white/5 rounded-2xl p-8 mb-8 border border-white/10">
            <p className="text-white/90 text-base leading-relaxed whitespace-pre-wrap">{current.description}</p>
          </div>

          {/* Hint Section */}
          {current.hints && current.hints.length > 0 && (
            <div className="mb-8">
              <button
                onClick={() => setShowHint(!showHint)}
                className="flex items-center gap-3 px-6 py-3 bg-yellow-500/10 border border-yellow-500/20 rounded-xl text-yellow-400 text-xs font-black uppercase tracking-widest hover:bg-yellow-500/20 transition-all"
              >
                <span className="material-symbols-outlined text-lg">lightbulb</span>
                {showHint ? 'Hide Hints' : 'Show Hints'}
              </button>
              {showHint && (
                <div className="mt-4 p-6 bg-yellow-500/5 border border-yellow-500/10 rounded-xl">
                  {current.hints.map((hint, idx) => (
                    <p key={idx} className="text-yellow-200/80 text-sm mb-2 flex items-start gap-3">
                      <span className="text-yellow-400 font-black">💡</span> {hint}
                    </p>
                  ))}
                </div>
              )}
            </div>
          )}

          {/* Answer Area */}
          <div className="mb-8">
            <label className="text-[10px] font-black uppercase tracking-[0.3em] text-white/40 mb-3 block">Your Solution</label>
            <textarea
              value={userAnswer}
              onChange={(e) => setUserAnswer(e.target.value)}
              placeholder="Type your answer here..."
              rows={5}
              className="w-full bg-white/5 border border-white/10 rounded-2xl p-6 text-white text-sm focus:outline-none focus:border-[#00E5FF]/50 focus:ring-1 focus:ring-[#00E5FF]/30 transition-all resize-none placeholder:text-white/20"
            />
          </div>

          {/* Solution Reveal */}
          {showSolution && current.solution && (
            <div className="mb-8 p-6 bg-[#0df259]/5 border border-[#0df259]/20 rounded-2xl">
              <h4 className="text-[#0df259] text-xs font-black uppercase tracking-widest mb-3 flex items-center gap-2">
                <span className="material-symbols-outlined text-sm">school</span> Reference Solution
              </h4>
              <p className="text-white/80 text-sm leading-relaxed whitespace-pre-wrap">{current.solution}</p>
            </div>
          )}

          {/* Actions */}
          <div className="flex items-center justify-between pt-8 border-t border-white/10">
            <button
              onClick={() => { if (activeExercise > 0) { setActiveExercise(activeExercise - 1); setUserAnswer(''); setShowHint(false); setShowSolution(false); }}}
              disabled={activeExercise === 0}
              className="text-white/30 hover:text-[#00E5FF] flex items-center gap-2 text-xs font-black uppercase tracking-widest transition-all disabled:opacity-30"
            >
              <span className="material-symbols-outlined text-lg">arrow_back</span>
              Previous
            </button>
            <div className="flex items-center gap-4">
              {!completed.has(activeExercise) ? (
                <button
                  onClick={handleSubmit}
                  disabled={!userAnswer.trim()}
                  className={`px-12 py-4 rounded-2xl font-black text-sm uppercase tracking-[0.2em] transition-all flex items-center gap-3 shadow-2xl
                    ${!userAnswer.trim() ? 'bg-slate-800 text-slate-500 cursor-not-allowed shadow-none' : 'bg-[#00E5FF] text-[#111117] hover:scale-105 active:scale-95 shadow-[#00E5FF]/30'}`}
                >
                  Submit Solution
                  <span className="material-symbols-outlined font-black">check</span>
                </button>
              ) : (
                <button
                  onClick={nextExercise}
                  disabled={activeExercise >= exercises.length - 1}
                  className="px-12 py-4 rounded-2xl font-black text-sm uppercase tracking-[0.2em] bg-[#0df259] text-[#111117] hover:scale-105 active:scale-95 shadow-2xl shadow-[#0df259]/30 transition-all flex items-center gap-3 disabled:opacity-40 disabled:cursor-not-allowed"
                >
                  Next Exercise
                  <span className="material-symbols-outlined font-black">arrow_forward</span>
                </button>
              )}
            </div>
          </div>
        </div>
      </main>

      {/* Footer */}
      <footer className="mt-auto py-8 px-10 border-t border-white/5 flex items-center justify-between text-white/20 text-[9px] font-black uppercase tracking-[0.5em]">
        <div className="flex items-center gap-8">
          <div className="flex items-center gap-2">
            <span className="size-1.5 rounded-full bg-[#00E5FF] shadow-[0_0_8px_#00E5FF]"></span>
            PRACTICE_ENGINE: ACTIVE
          </div>
          <div className="flex items-center gap-2">
            <span className="size-1.5 rounded-full bg-[#0df259] shadow-[0_0_8px_#0df259]"></span>
            COMPLETED: {completed.size}/{exercises.length}
          </div>
        </div>
        <div>CORE_V_2.4.0_RESONANCE</div>
      </footer>
    </div>
  );
}

export default function StudentExercises() {
  return (
    <Suspense fallback={
      <div className="font-display bg-[#111117] text-white min-h-screen flex items-center justify-center">
        <div className="text-center">
          <div className="animate-spin rounded-full h-16 w-16 border-t-2 border-b-2 border-[#00E5FF] mx-auto mb-4"></div>
          <span className="text-[10px] font-black uppercase tracking-[0.3em] text-[#00E5FF]">Loading Exercises...</span>
        </div>
      </div>
    }>
      <ExercisesContent />
    </Suspense>
  );
}
