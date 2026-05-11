"use client";

import React, { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import UserDropdown from "../../components/UserDropdown";

export default function NewResoclassPage() {
  const [className, setClassName] = useState("");
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const router = useRouter();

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

  const handleZoneClick = () => {
    fileInputRef.current?.click();
  };

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (file) {
      setSelectedFile(file);
    }
  };

  const [inviteCode, setInviteCode] = useState("");
  const [createdRoom, setCreatedRoom] = useState<any>(null);

  const handleSubmit = async () => {
    if (!className) return;
    
    setIsSubmitting(true);
    
    try {
      const res = await fetch("http://localhost:8000/room/create", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          name: className,
          description: `Resoclass created for ${className}`,
          teacher_id: "default-teacher"
        })
      });
      
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      
      const data = await res.json();
      const room = data.room;
      
      // Also upload file if one was selected
      if (selectedFile) {
        const formData = new FormData();
        formData.append("file", selectedFile);
        await fetch("http://localhost:8000/upload?content_type=theory", {
          method: "POST",
          body: formData
        });
      }
      
      // Save to localStorage for frontend cache
      const saved = localStorage.getItem('reso_classes');
      const classes = saved ? JSON.parse(saved) : [];
      classes.push({
        id: room.id,
        title: className,
        invite_code: room.invite_code,
        img: "https://lh3.googleusercontent.com/aida-public/AB6AXuBDeRzAMRfTTSFSjYv4BCw1n1mtlbF8Er5MwZst6wPSx_CD16FDTA6FqFejCmS7HltuHecRgIj_e8Y-yz9YfkzvH0pTO7aUsRTAXqzVhUsvy-XiQC5d4fDwkYqPAmFGAVBvw1NqMxGT2Rr5tGqCzNU6Q9CkYha34kZPi3l5cGtumbgjEDDHwEzubJ13YWzjLd4qjX3ieT5rkw7DsyajmB2SBm0UMPQGVkQe2gi0Z7rzIHYM-bkqjJs-6LzAR7mUYT1bXw3_ioxmcYop"
      });
      localStorage.setItem('reso_classes', JSON.stringify(classes));
      
      setInviteCode(room.invite_code);
      setCreatedRoom(room);
    } catch (err) {
      console.error("Room creation failed:", err);
      alert("Failed to create room. Is the backend running?");
    } finally {
      setIsSubmitting(false);
    }
  };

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
              <Link className="flex items-center gap-3 px-4 py-3 text-primary bg-primary/10 rounded-xl transition-all duration-200 border border-primary/20" href="/teacher">
                <span className="material-symbols-outlined text-[20px]">dashboard</span>
                <span className="text-xs font-bold uppercase tracking-widest">Command Center</span>
              </Link>
              <Link className="flex items-center gap-3 px-4 py-3 text-on-surface/60 hover:text-white hover:bg-white/5 rounded-xl transition-all duration-200" href="/teacher/upload">
                <span className="material-symbols-outlined text-[20px]">upload_file</span>
                <span className="text-xs font-bold uppercase tracking-widest">Upload Materials</span>
              </Link>
              <Link className="flex items-center gap-3 px-4 py-3 text-on-surface/60 hover:text-white hover:bg-white/5 rounded-xl transition-all duration-200" href="/teacher/statistics">
                <span className="material-symbols-outlined text-[20px]">monitoring</span>
                <span className="text-xs font-bold uppercase tracking-widest">Class Statistics</span>
              </Link>
              <Link className="flex items-center gap-3 px-4 py-3 rounded-xl transition-all duration-200 text-on-surface/60 hover:text-white hover:bg-white/5" href="/teacher/neural-map">
                <span className="material-symbols-outlined text-[20px]">hub</span>
                <span className="text-xs font-bold uppercase tracking-widest">Neural Maps</span>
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
            <div className="flex items-center px-8 md:px-16 py-6 max-w-[1920px] mx-auto w-full justify-between">
              <div className="flex-1"></div>
              <div className="flex items-center gap-4">
                <UserDropdown />
              </div>
            </div>
          </header>

          {/* Dashboard Content */}
          <div className="flex-1 px-8 md:px-12 pt-16 pb-32">
            <div className="max-w-[1200px] mx-auto">
              {/* Page Title Area */}
              <div className="mb-12 text-center">
                <h1 className="text-5xl font-headline font-extralight tracking-tighter text-white mb-3">
                  Initialize New <span className="text-primary font-bold">Resoclass</span>
                </h1>
                <p className="text-on-surface-variant text-lg font-light tracking-wide opacity-80">Feed raw data into the Resonance Engine to synthesize a new intelligence cluster.</p>
              </div>

              {/* High Fidelity Ingestion Box */}
              <div className="glass-panel rounded-[2.5rem] border-white/10 p-10 md:p-16 max-w-4xl mx-auto shadow-2xl relative overflow-hidden">
                {/* Glow Decor */}
                <div className="absolute -top-24 -right-24 w-64 h-64 bg-primary/10 blur-[100px] rounded-full"></div>
                <div className="absolute -bottom-24 -left-24 w-64 h-64 bg-primary/5 blur-[80px] rounded-full"></div>
                <div className="relative z-10 space-y-12">
                  {/* Input Field */}
                  <div className="space-y-4">
                    <label className="block text-[10px] font-black text-white/40 uppercase tracking-[0.4em] ml-2">Resoclass Identifier</label>
                    <div className="relative">
                      <span className="material-symbols-outlined absolute left-6 top-1/2 -translate-y-1/2 text-primary/60 text-xl">label</span>
                      <input 
                        className="w-full bg-white/[0.03] rounded-2xl px-16 py-6 border border-white/10 focus:border-primary/40 focus:ring-1 focus:ring-primary/20 transition-all text-xl text-white placeholder:text-white/10 font-light" 
                        placeholder="e.g. Neural Synapse Mapping V2" 
                        type="text" 
                        value={className}
                        onChange={(e) => setClassName(e.target.value)}
                      />
                    </div>
                  </div>

                  {/* Neural Ingestion Zone */}
                  <div className="space-y-4">
                    <label className="block text-[10px] font-black text-white/40 uppercase tracking-[0.4em] ml-2">Neural Ingestion Zone</label>
                    <input 
                      type="file" 
                      className="hidden" 
                      ref={fileInputRef}
                      onChange={handleFileChange}
                    />
                    <div 
                      onClick={handleZoneClick}
                      className="group relative flex flex-col items-center justify-center border-2 border-dashed border-white/10 hover:border-primary/40 rounded-[2rem] bg-white/[0.02] hover:bg-primary/[0.03] transition-all duration-500 py-20 px-8 cursor-pointer overflow-hidden"
                    >
                      <div className="relative z-10 flex flex-col items-center text-center">
                        <div className={`w-20 h-20 rounded-2xl bg-primary/10 flex items-center justify-center mb-8 border border-primary/20 group-hover:scale-110 transition-transform duration-500 shadow-[0_0_30px_rgba(76,174,84,0.1)] ${isSubmitting ? 'animate-spin' : ''}`}>
                          <span className="material-symbols-outlined text-4xl text-primary animate-pulse">
                            {isSubmitting ? 'sync' : (selectedFile ? 'check_circle' : 'upload_file')}
                          </span>
                        </div>
                        <h3 className="text-xl font-headline font-bold text-white mb-2 tracking-tight">
                          {isSubmitting ? 'Synthesizing...' : (selectedFile ? selectedFile.name : "Drop data streams here")}
                        </h3>
                        <p className="text-on-surface-variant text-sm font-light max-w-xs leading-relaxed">
                          {selectedFile ? `File size: ${(selectedFile.size / 1024).toFixed(2)} KB` : "Drag and drop your research files, datasets, or neural logs to begin the synthesis process."}
                        </p>
                        {!selectedFile && !isSubmitting && (
                          <div className="mt-8 flex gap-4">
                            <span className="px-4 py-2 rounded-lg bg-white/5 border border-white/10 text-[10px] font-bold text-white/40 uppercase tracking-widest">CSV</span>
                            <span className="px-4 py-2 rounded-lg bg-white/5 border border-white/10 text-[10px] font-bold text-white/40 uppercase tracking-widest">JSON</span>
                            <span className="px-4 py-2 rounded-lg bg-white/5 border border-white/10 text-[10px] font-bold text-white/40 uppercase tracking-widest">LOG</span>
                          </div>
                        )}
                      </div>
                      {/* Scanning Animation Overlay */}
                      <div className="absolute inset-0 opacity-0 group-hover:opacity-100 transition-opacity duration-700 pointer-events-none">
                        <div className="absolute top-0 left-0 w-full h-[2px] bg-gradient-to-r from-transparent via-primary/50 to-transparent animate-[scan_3s_linear_infinite]"></div>
                      </div>
                    </div>
                  </div>

                  {/* Action Button */}
                  <div className="pt-4 flex justify-center">
                    <button 
                      onClick={handleSubmit}
                      disabled={!className || isSubmitting}
                      className="group relative overflow-hidden bg-primary px-16 py-5 rounded-2xl transition-all duration-300 hover:shadow-[0_0_50px_rgba(76,174,84,0.5)] active:scale-95 disabled:opacity-50"
                    >
                      <div className="absolute inset-0 bg-white/10 translate-y-full group-hover:translate-y-0 transition-transform duration-300"></div>
                      <span className="relative flex items-center gap-3 text-on-primary font-black uppercase tracking-[0.2em] text-xs">
                        <span className="material-symbols-outlined text-lg">{isSubmitting ? 'hourglass_empty' : 'bolt'}</span>
                        {isSubmitting ? 'Processing...' : 'Create New Resoclass'}
                      </span>
                    </button>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </main>
      </div>

      {/* Invite Code Success Modal */}
      {createdRoom && (
        <div className="fixed inset-0 z-[100] flex items-center justify-center bg-black/70 backdrop-blur-sm">
          <div className="glass-panel rounded-[2rem] border-white/10 p-12 max-w-md w-full mx-4 text-center relative overflow-hidden">
            <div className="absolute -top-16 -right-16 w-48 h-48 bg-primary/20 blur-[80px] rounded-full"></div>
            <div className="relative z-10">
              <div className="w-16 h-16 rounded-2xl bg-primary/20 flex items-center justify-center mx-auto mb-6 border border-primary/30">
                <span className="material-symbols-outlined text-primary text-3xl">check_circle</span>
              </div>
              <h2 className="text-2xl font-headline font-bold text-white mb-2">Room Created!</h2>
              <p className="text-on-surface-variant text-sm mb-8">Share this invite code with your students:</p>
              <div className="bg-black/40 rounded-2xl p-6 border border-primary/30 mb-8">
                <p className="text-4xl font-mono font-black text-primary tracking-[0.5em]">{inviteCode}</p>
              </div>
              <div className="flex gap-4 justify-center">
                <button
                  onClick={() => { navigator.clipboard.writeText(inviteCode); }}
                  className="px-6 py-3 bg-white/5 border border-white/10 rounded-xl text-xs font-bold uppercase tracking-widest text-white hover:bg-white/10 transition-all"
                >
                  <span className="flex items-center gap-2">
                    <span className="material-symbols-outlined text-sm">content_copy</span>
                    Copy Code
                  </span>
                </button>
                <button
                  onClick={() => router.push('/teacher')}
                  className="px-6 py-3 bg-primary rounded-xl text-xs font-bold uppercase tracking-widest text-on-primary hover:shadow-[0_0_30px_rgba(76,174,84,0.4)] transition-all"
                >
                  Go to Dashboard
                </button>
              </div>
            </div>
          </div>
        </div>
      )}      {/* Resonance Node Status Bar */}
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
