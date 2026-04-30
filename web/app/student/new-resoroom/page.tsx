"use client";

import React, { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import UserDropdown from "../../components/UserDropdown";

export default function NewResoroomPage() {
  const [resoroomName, setResoroomName] = useState("");
  const [selectedFiles, setSelectedFiles] = useState<File[]>([]);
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
    const files = e.target.files;
    if (files) {
      const newFiles = Array.from(files);
      setSelectedFiles(prev => [...prev, ...newFiles]);
    }
  };

  const removeFile = (index: number) => {
    setSelectedFiles(prev => prev.filter((_, i) => i !== index));
  };

  const handleSubmit = () => {
    if (!resoroomName || selectedFiles.length === 0) return;
    
    setIsSubmitting(true);
    
    // Simulate API call and save to localStorage
    setTimeout(() => {
      const newRoom = {
        id: Date.now(),
        title: resoroomName,
        img: "https://lh3.googleusercontent.com/aida-public/AB6AXuBDeRzAMRfTTSFSjYv4BCw1n1mtlbF8Er5MwZst6wPSx_CD16FDTA6FqFejCmS7HltuHecRgIj_e8Y-yz9YfkzvH0pTO7aUsRTAXqzVhUsvy-XiQC5d4fDwkYqPAmFGAVBvw1NqMxGT2Rr5tGqCzNU6Q9CkYha34kZPi3l5cGtumbgjEDDHwEzubJ13YWzjLd4qjX3ieT5rkw7DsyajmB2SBm0UMPQGVkQe2gi0Z7rzIHYM-bkqjJs-6LzAR7mUYT1bXw3_ioxmcYop"
      };

      const saved = localStorage.getItem('reso_rooms');
      const rooms = saved ? JSON.parse(saved) : [];
      rooms.push(newRoom);
      localStorage.setItem('reso_rooms', JSON.stringify(rooms));

      router.push('/student');
    }, 1500);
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
              <Link className="flex items-center gap-3 px-4 py-3 rounded-xl transition-all duration-200 text-on-surface/60 hover:text-white hover:bg-white/5" href="/student">
                <span className="material-symbols-outlined text-[20px]">biotech</span>
                <span className="text-xs font-bold uppercase tracking-widest">Current Resoroom</span>
              </Link>
              <Link className="flex items-center gap-3 px-4 py-3 rounded-xl transition-all duration-200 text-on-surface/60 hover:text-white hover:bg-white/5" href="/student/neural-map">
                <span className="material-symbols-outlined text-[20px]">hub</span>
                <span className="text-xs font-bold uppercase tracking-widest">Neural Maps</span>
              </Link>
              <a className="flex items-center gap-3 px-4 py-3 text-on-surface/60 hover:text-white hover:bg-white/5 rounded-xl transition-all duration-200" href="#">
                <span className="material-symbols-outlined text-[20px]">public</span>
                <span className="text-xs font-bold uppercase tracking-widest">Global Database</span>
              </a>
              <Link className="flex items-center gap-3 px-4 py-3 rounded-xl transition-all duration-200 text-on-surface/60 hover:text-white hover:bg-white/5" href="/student/resoclasses">
                <span className="material-symbols-outlined text-[20px]">school</span>
                <span className="text-xs font-bold uppercase tracking-widest">Resoclasses</span>
              </Link>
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
              {/* Back Link */}
              <Link href="/student" className="inline-flex items-center gap-2 text-white/40 hover:text-primary transition-colors uppercase tracking-[0.2em] text-[10px] font-black mb-12 group">
                <span className="material-symbols-outlined text-sm group-hover:-translate-x-1 transition-transform">arrow_back</span>
                Back to Observatory
              </Link>

              {/* Title Section */}
              <div className="mb-16">
                <h1 className="text-5xl font-headline font-extralight tracking-tighter text-white mb-4">
                  Initialize <span className="text-primary font-bold">Resoroom</span>
                </h1>
                <p className="text-on-surface-variant text-lg font-light tracking-wide max-w-2xl opacity-80">
                  Configure a new synthetic intelligence environment to start mapping neural relationships and knowledge flows.
                </p>
              </div>

              {/* Configuration Form */}
              <div className="glass-panel rounded-[2.5rem] p-1 border-white/10 shadow-3xl overflow-hidden bg-black/40">
                <div className="p-8 md:p-16 space-y-12">
                  <div className="grid grid-cols-1 gap-12">
                    {/* Name Input */}
                    <div className="space-y-4">
                      <label className="text-[11px] font-black text-primary uppercase tracking-[0.3em] block ml-1">name:</label>
                      <div className="relative group">
                        <span className="material-symbols-outlined absolute left-6 top-1/2 -translate-y-1/2 text-white/30 group-focus-within:text-primary transition-colors">fingerprint</span>
                        <input 
                          className="w-full bg-white/5 rounded-2xl px-16 py-6 border border-white/10 focus:border-primary/40 focus:ring-0 transition-all text-xl font-light text-white placeholder:text-white/10 backdrop-blur-md outline-none" 
                          placeholder="Name Resoroom" 
                          type="text" 
                          value={resoroomName}
                          onChange={(e) => setResoroomName(e.target.value)}
                        />
                      </div>
                    </div>

                    {/* Neural Ingestion Zone */}
                    <div className="space-y-4">
                      <label className="text-[11px] font-black text-primary uppercase tracking-[0.3em] block ml-1">Neural Ingestion Zone</label>
                      <input 
                        type="file" 
                        ref={fileInputRef} 
                        onChange={handleFileChange} 
                        className="hidden" 
                        accept=".json,.ndata,.csv"
                        multiple
                      />
                      <div 
                        onClick={handleZoneClick}
                        className="ingestion-zone rounded-[2rem] p-16 flex flex-col items-center justify-center text-center cursor-pointer transition-all duration-500 group overflow-hidden relative min-h-[300px]"
                      >
                        <div className="relative z-10 flex flex-col items-center">
                          <div className={`w-20 h-20 rounded-full bg-primary/10 flex items-center justify-center mb-8 border border-primary/20 group-hover:scale-110 transition-transform duration-500 shadow-[0_0_30px_rgba(76,174,84,0.1)] ${isSubmitting ? 'animate-spin' : ''}`}>
                            <span className="material-symbols-outlined text-4xl text-primary animate-pulse">
                              {isSubmitting ? 'sync' : (selectedFiles.length > 0 ? 'check_circle' : 'cloud_upload')}
                            </span>
                          </div>
                          
                          {selectedFiles.length > 0 ? (
                            <div className="w-full max-w-md">
                              <h3 className="text-xl font-headline font-medium text-white mb-6 group-hover:text-primary transition-colors">
                                {isSubmitting ? 'Synthesizing Intelligence...' : `${selectedFiles.length} Sources Ready for Ingestion`}
                              </h3>
                              <div className="space-y-3 max-h-[200px] overflow-y-auto custom-scrollbar pr-2">
                                {selectedFiles.map((file, idx) => (
                                  <div key={idx} className="flex items-center justify-between bg-white/5 p-4 rounded-xl border border-white/5 hover:border-primary/20 transition-all group/file">
                                    <div className="flex items-center gap-3 min-w-0">
                                      <span className="material-symbols-outlined text-primary text-lg">description</span>
                                      <span className="text-xs text-white/70 truncate font-medium">{file.name}</span>
                                    </div>
                                    <button 
                                      onClick={(e) => { e.stopPropagation(); removeFile(idx); }}
                                      className="text-white/20 hover:text-red-400 transition-colors"
                                    >
                                      <span className="material-symbols-outlined text-sm">close</span>
                                    </button>
                                  </div>
                                ))}
                              </div>
                            </div>
                          ) : (
                            <>
                              <h3 className="text-2xl font-headline font-medium text-white mb-4 transition-colors group-hover:text-primary">
                                {isSubmitting ? 'Synthesizing Intelligence...' : "Stream Data Into Observatory"}
                              </h3>
                              <p className="text-on-surface-variant max-w-sm mx-auto font-light leading-relaxed">
                                Drag and drop neural data files, knowledge graphs, or research datasets here to begin ingestion.
                              </p>
                              {!isSubmitting && (
                                <div className="mt-8 flex items-center gap-2 text-[10px] font-black text-white/20 uppercase tracking-widest">
                                  <span className="w-12 h-px bg-white/10"></span>
                                  <span>Supported formats: .JSON, .NDATA, .CSV</span>
                                  <span className="w-12 h-px bg-white/10"></span>
                                </div>
                              )}
                            </>
                          )}
                        </div>
                        {/* Scanning Animation Overlay */}
                        <div className="absolute inset-0 opacity-0 group-hover:opacity-100 transition-opacity duration-700 pointer-events-none">
                          <div className="absolute top-0 left-0 w-full h-[2px] bg-gradient-to-r from-transparent via-primary/50 to-transparent animate-[scan_3s_linear_infinite]"></div>
                        </div>
                      </div>

                      {/* Add Source Button */}
                      {selectedFiles.length > 0 && !isSubmitting && (
                        <div className="flex justify-center pt-4">
                          <button 
                            onClick={handleZoneClick}
                            className="glass-panel py-3 px-8 flex items-center gap-3 text-primary border border-primary/20 bg-primary/5 rounded-xl hover:bg-primary/10 hover:border-primary/40 transition-all duration-300 text-[10px] font-black uppercase tracking-[0.2em]"
                          >
                            <span className="material-symbols-outlined text-lg">add</span>
                            <span>Add Source</span>
                          </button>
                        </div>
                      )}
                    </div>
                  </div>

                  {/* Submit Button */}
                  <div className="pt-6">
                    <button 
                      onClick={handleSubmit}
                      disabled={!resoroomName || isSubmitting || selectedFiles.length === 0}
                      className={`w-full py-6 bg-primary hover:bg-primary-dim text-on-primary rounded-2xl font-black uppercase tracking-[0.4em] text-sm shadow-[0_10px_40px_-10px_rgba(76,174,84,0.5)] transition-all duration-300 hover:-translate-y-1 flex items-center justify-center gap-3 disabled:opacity-50 disabled:hover:translate-y-0`}
                    >
                      <span className="material-symbols-outlined text-xl">{isSubmitting ? 'hourglass_empty' : 'rocket_launch'}</span>
                      {isSubmitting ? 'CONSTRUCTING...' : 'Construct Intelligence Cluster'}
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
  );
}
