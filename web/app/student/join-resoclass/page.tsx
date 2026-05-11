"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import UserDropdown from "../../components/UserDropdown";

export default function JoinResoclassPage() {
  const [code, setCode] = useState("");
  const [isJoining, setIsJoining] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const router = useRouter();

  const handleJoin = async () => {
    if (!code.trim()) return;
    setIsJoining(true);
    setError("");
    try {
      const res = await fetch("http://localhost:8000/room/join", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ invite_code: code.trim(), student_id: "default-student" })
      });
      if (!res.ok) {
        const data = await res.json();
        throw new Error(data.detail || `HTTP ${res.status}`);
      }
      const data = await res.json();
      setSuccess(`Joined "${data.room_name}" successfully!`);
      setTimeout(() => router.push("/student"), 2000);
    } catch (err: any) {
      setError(err.message || "Failed to join room.");
    } finally {
      setIsJoining(false);
    }
  };

  // Parallax effect for immersive background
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

  return (
    <div className="bg-surface text-on-surface selection:bg-primary/30 selection:text-primary min-h-screen">
      {/* Background Layers */}
      <div className="fixed inset-0 bg-fixed-image -z-20"></div>
      <div className="fixed inset-0 bg-[radial-gradient(circle_at_50%_50%,rgba(76,174,84,0.1),transparent_70%)] pointer-events-none -z-10 animate-pulse-slow"></div>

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
              <Link className="flex items-center gap-3 px-4 py-3 rounded-xl transition-all duration-200 text-on-surface/60 hover:text-white hover:bg-white/5" href="/student">
                <span className="material-symbols-outlined text-[20px]">biotech</span>
                <span className="text-xs font-bold uppercase tracking-widest">Current Resoroom</span>
              </Link>
              <Link className="flex items-center gap-3 px-4 py-3 rounded-xl transition-all duration-200 text-on-surface/60 hover:text-white hover:bg-white/5" href="/student/neural-map">
                <span className="material-symbols-outlined text-[20px]">hub</span>
                <span className="text-xs font-bold uppercase tracking-widest">Neural Maps</span>
              </Link>
              <span className="flex items-center gap-3 px-4 py-3 text-on-surface/30 rounded-xl transition-all duration-200 cursor-default">
                <span className="material-symbols-outlined text-[20px]">public</span>
                <span className="text-xs font-bold uppercase tracking-widest">Global Database</span>
              </span>
              <Link className="flex items-center gap-3 px-4 py-3 rounded-xl transition-all duration-200 text-primary bg-primary/10 border border-primary/20" href="/student/resoclasses">
                <span className="material-symbols-outlined text-[20px]">school</span>
                <span className="text-xs font-bold uppercase tracking-widest">Resoclasses</span>
              </Link>

              <div className="pt-10 pb-4 px-4">
                <p className="text-[10px] font-black text-white/30 uppercase tracking-[0.3em] mb-6">Categories</p>
                <div className="space-y-4">
                  <span className="flex items-center gap-3 text-on-surface/30 text-xs transition-colors font-bold uppercase tracking-wider cursor-default">
                    <span className="w-1.5 h-1.5 rounded-full bg-primary/30"></span>
                    All Sources
                  </span>
                </div>
              </div>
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
            <div className="flex items-center px-8 md:px-16 py-6 max-w-[1920px] mx-auto w-full justify-end">
              <div className="flex items-center gap-4">
                <UserDropdown />
              </div>
            </div>
          </header>

          {/* Dashboard Content */}
          <div className="flex-1 px-8 md:px-12 pt-16 pb-32">
            <div className="max-w-[1000px] mx-auto">
              {/* Access Portal Area */}
              <div className="flex flex-col items-center justify-center min-h-[60vh] text-center">
                {/* Portal Header */}
                <div className="mb-12 animate-float">
                  <div className="w-24 h-24 rounded-full bg-primary/10 border border-primary/20 flex items-center justify-center mx-auto mb-8 shadow-[0_0_50px_rgba(76,174,84,0.15)]">
                    <span className="material-symbols-outlined text-5xl text-primary">vpn_key</span>
                  </div>
                  <h1 className="text-5xl font-headline font-extralight tracking-tighter text-white mb-4">
                    Access <span className="text-primary font-bold">Resoclass</span>
                  </h1>
                  <p className="text-on-surface-variant text-lg font-light tracking-wide max-w-md mx-auto opacity-80">
                    Enter your unique neural resonance key to decrypt and initialize the learning sequence.
                  </p>
                </div>

                {/* Access Input Card */}
                <div className="glass-panel rounded-3xl p-1 md:p-2 border-white/10 shadow-2xl w-full max-w-xl">
                  <div className="bg-black/40 rounded-[1.25rem] p-8 md:p-12 space-y-8">
                    <div className="space-y-4 text-left">
                      <label className="text-[10px] font-black text-primary uppercase tracking-[0.3em] block ml-2">Authentication Key</label>
                      <div className="relative group">
                        <span className="material-symbols-outlined absolute left-6 top-1/2 -translate-y-1/2 text-white/30 group-focus-within:text-primary transition-colors">key</span>
                        <input 
                          className="w-full bg-white/5 rounded-2xl px-16 py-6 border border-white/10 focus:border-primary/40 focus:ring-0 transition-all text-xl font-mono tracking-widest text-white placeholder:text-white/10 backdrop-blur-md outline-none uppercase" 
                          placeholder="XXXXXX" 
                          type="text"
                          value={code}
                          onChange={(e) => { setCode(e.target.value.toUpperCase()); setError(""); }}
                          maxLength={6}
                        />
                      </div>
                      {error && (
                        <p className="text-red-400 text-xs font-bold ml-2 flex items-center gap-2">
                          <span className="material-symbols-outlined text-sm">error</span>
                          {error}
                        </p>
                      )}
                      {success && (
                        <p className="text-primary text-xs font-bold ml-2 flex items-center gap-2">
                          <span className="material-symbols-outlined text-sm">check_circle</span>
                          {success}
                        </p>
                      )}
                    </div>
                    <button 
                      onClick={handleJoin}
                      disabled={!code.trim() || isJoining}
                      className="w-full py-6 bg-primary hover:bg-primary-dim text-on-primary rounded-2xl font-black uppercase tracking-[0.4em] text-sm shadow-[0_10px_40px_-10px_rgba(76,174,84,0.5)] transition-all duration-300 hover:-translate-y-1 flex items-center justify-center gap-3 disabled:opacity-50"
                    >
                      <span className="material-symbols-outlined text-xl">{isJoining ? 'sync' : 'lock_open'}</span>
                      {isJoining ? 'Joining...' : 'Access Resoclass'}
                    </button>
                  </div>
                </div>

                {/* Secondary Actions */}
                <div className="mt-12 flex flex-col sm:flex-row items-center gap-8">
                  <button className="group flex items-center gap-2 text-[11px] font-black text-white/40 hover:text-primary uppercase tracking-[0.2em] transition-colors">
                    <span className="material-symbols-outlined text-lg">contact_support</span>
                    Request Access Key
                  </button>
                  <div className="hidden sm:block h-4 w-px bg-white/10"></div>
                  <button className="group flex items-center gap-2 text-[11px] font-black text-white/40 hover:text-white uppercase tracking-[0.2em] transition-colors">
                    <span className="material-symbols-outlined text-lg">help_outline</span>
                    Key Validation Guide
                  </button>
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
  );
}
