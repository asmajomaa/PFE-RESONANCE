"use client";

import React, { useEffect } from 'react';
import Link from 'next/link';

export default function StudentLoginPage() {
  useEffect(() => {
    // Subtle mouse move effect for background parallax
    const bg = document.querySelector('.bg-fixed-image') as HTMLElement;
    const handleMouseMove = (e: MouseEvent) => {
      const moveX = (e.clientX - window.innerWidth / 2) * 0.005;
      const moveY = (e.clientY - window.innerHeight / 2) * 0.005;
      if (bg) bg.style.transform = `translate(${moveX}px, ${moveY}px) scale(1.02)`;
    };
    document.addEventListener('mousemove', handleMouseMove);
    return () => document.removeEventListener('mousemove', handleMouseMove);
  }, []);

  return (
    <div className="bg-surface text-on-surface h-screen w-screen overflow-hidden relative flex flex-col items-center selection:bg-primary/30 selection:text-primary">
      {/* 3D Network Background */}
      <div className="fixed inset-0 bg-fixed-image -z-20"></div>
      <div className="fixed inset-0 bg-[radial-gradient(circle_at_50%_50%,rgba(76,174,84,0.1),transparent_70%)] pointer-events-none -z-10 animate-pulse-slow"></div>

      {/* Header */}
      <header className="w-full p-6 md:px-12 flex justify-between items-center z-50 shrink-0 bg-transparent border-b border-white/5">
        <div className="flex items-center gap-2.5">
          <Link href="/" className="flex items-center gap-4 cursor-pointer">
            <img 
              alt="Resonance Logo" 
              className="h-12 w-auto object-contain" 
              src="https://lh3.googleusercontent.com/aida/ADBb0ujPO1xV8U8fNtkLCpldjB6htjAn_tM2mVqsSxZdMWzkwI_P4wE-14VP7l6E0JPaAzYWcNjFIgbkMwqvk9fQBxQzHIrpmRNJM6uPQwO4v1_Ls-E0LQ_Od1NRkRHZBx3sASjVh5MMXigci0QkHWTMMM9HJ1K0mrPVTyk_1uP78WdEl7UehFR5F0azbFhHCz_aIMR5Xoo78uRQEEJB766HiXMRrfurVjlNpM-FjEir_wTzFikUokCpjBMnpSCaOtXZWjPemryrtJXkOQ" 
            />
            <span className="font-headline font-extrabold text-lg tracking-tight text-white">
              Resonance <span className="text-primary text-glow-primary">Engine</span>
            </span>
          </Link>
        </div>
        <div className="hidden md:flex gap-10 items-center">
          <nav className="flex gap-8 items-center">
            <a className="text-[10px] uppercase tracking-[0.25em] font-bold text-on-surface/60 hover:text-primary transition-all duration-300" href="#">Documentation</a>
            <a className="text-[10px] uppercase tracking-[0.25em] font-bold text-on-surface/60 hover:text-primary transition-all duration-300" href="#">Network Support</a>
            <div className="h-4 w-[1px] bg-white/10 mx-2"></div>
            <button className="px-4 py-2 rounded-lg bg-white/5 border border-white/10 text-[10px] font-bold uppercase tracking-widest text-white hover:bg-white/10 transition-all">
              System Status
            </button>
          </nav>
        </div>
      </header>

      <main className="flex-1 w-full flex flex-col items-center justify-center p-6 min-h-0 z-10">
        {/* Central Login Card */}
        <div className="glass-panel w-full max-w-lg p-10 md:p-12 rounded-3xl relative overflow-hidden flex flex-col" style={{ backdropFilter: 'blur(40px)', WebkitBackdropFilter: 'blur(40px)' }}>
          {/* Subtle Glow */}
          <div className="absolute -top-24 -right-24 w-64 h-64 bg-primary/10 blur-[100px] rounded-full pointer-events-none"></div>
          
          <div className="relative z-10 flex flex-col h-full">
            <header className="mb-8 text-center">
              <div className="inline-flex items-center gap-2 px-4 py-1.5 rounded-full bg-white/5 border border-white/10 text-primary text-[10px] font-bold uppercase tracking-[0.2em] mb-4">
                <span className="material-symbols-outlined text-sm" style={{ fontVariationSettings: "'FILL' 1" }}>verified_user</span>
                Student Access Portal
              </div>
              <h1 className="text-4xl md:text-5xl font-headline font-extralight tracking-tighter text-on-surface mb-2 leading-tight">
                Welcome back, <br />
                <span className="font-extrabold text-glow-primary text-primary">Scholar</span>
              </h1>
              <p className="text-on-surface-variant text-sm font-light opacity-80">Enter your credentials to synchronize with the observatory.</p>
            </header>

            <form className="space-y-6">
              {/* Institutional Identifier */}
              <div className="group relative">
                <label className="block text-[10px] font-bold uppercase tracking-[0.2em] text-on-surface/40 group-focus-within:text-primary mb-2 transition-colors transition-duration-300">
                  Institutional Identifier
                </label>
                <div className="relative flex items-center border-b border-white/10 group-focus-within:border-primary transition-all duration-500">
                  <span className="material-symbols-outlined text-on-surface/30 group-focus-within:text-primary transition-colors pr-3">alternate_email</span>
                  <input 
                    className="w-full bg-transparent border-none py-2.5 px-0 text-on-surface font-body placeholder:text-on-surface/20 focus:ring-0 transition-all text-sm outline-none" 
                    placeholder="scholar@resonance.edu" 
                    type="email" 
                  />
                </div>
              </div>

              {/* Access Key */}
              <div className="group relative">
                <div className="flex justify-between items-center mb-2">
                  <label className="block text-[10px] font-bold uppercase tracking-[0.2em] text-on-surface/40 group-focus-within:text-primary transition-colors transition-duration-300">
                    Access Key
                  </label>
                  <a className="text-[10px] font-bold uppercase tracking-[0.2em] text-primary/70 hover:text-primary transition-colors" href="#">Forgot key?</a>
                </div>
                <div className="relative flex items-center border-b border-white/10 group-focus-within:border-primary transition-all duration-500">
                  <span className="material-symbols-outlined text-on-surface/30 group-focus-within:text-primary transition-colors pr-3">lock_open</span>
                  <input 
                    className="w-full bg-transparent border-none py-2.5 px-0 text-on-surface font-body placeholder:text-on-surface/20 focus:ring-0 transition-all text-sm outline-none" 
                    placeholder="••••••••••••" 
                    type="password" 
                  />
                </div>
              </div>

              <div className="pt-4">
                <Link href="/student" className="block w-full">
                  <button className="group relative w-full overflow-hidden rounded-xl bg-primary px-8 py-4 transition-all hover:scale-[1.01] active:scale-[0.98] glow-button shadow-lg shadow-primary/20" type="button">
                    <div className="absolute inset-0 bg-gradient-to-r from-primary via-primary-dim to-primary opacity-0 group-hover:opacity-100 transition-opacity duration-500"></div>
                    <span className="relative flex items-center justify-center gap-3 text-on-primary font-black uppercase tracking-[0.2em] text-xs">
                      Enter the Observatory
                      <span className="material-symbols-outlined text-lg font-bold">bolt</span>
                    </span>
                  </button>
                </Link>
              </div>
            </form>

            <div className="mt-8 flex items-center gap-4">
              <div className="flex-grow h-px bg-white/5"></div>
              <span className="text-[10px] font-bold uppercase tracking-widest text-on-surface/30">or</span>
              <div className="flex-grow h-px bg-white/5"></div>
            </div>

            <div className="mt-6">
              <button className="w-full py-4 bg-white/5 hover:bg-white/10 border border-white/10 rounded-2xl flex items-center justify-center gap-3 transition-all duration-300 group">
                <img src="https://www.gstatic.com/images/branding/product/1x/gsa_512dp.png" className="w-5 h-5 group-hover:scale-110 transition-transform" />
                <span className="text-xs font-black uppercase tracking-[0.2em] text-white/70 group-hover:text-white transition-colors">Sign in with Google</span>
              </button>
            </div>

            <footer className="mt-8 text-center">
              <Link className="group inline-flex items-center gap-2 text-on-surface/50 hover:text-on-surface transition-colors" href="/login">
                <span className="text-[10px] font-bold uppercase tracking-[0.15em]">Not a student?</span>
                <span className="text-[10px] font-bold uppercase tracking-[0.15em] text-secondary group-hover:underline">Log in as Teacher</span>
              </Link>
            </footer>
          </div>
        </div>

        {/* System Status Indicator */}
        <div className="mt-8 flex justify-center items-center gap-6 opacity-30 shrink-0">
          <div className="flex items-center gap-2">
            <span className="w-1.5 h-1.5 rounded-full bg-primary animate-pulse"></span>
            <span className="text-[9px] font-bold uppercase tracking-widest">Engine v4.2.0 Active</span>
          </div>
          <div className="w-px h-4 bg-white/10"></div>
          <div className="flex items-center gap-2">
            <span className="material-symbols-outlined text-[14px]">lock</span>
            <span className="text-[9px] font-bold uppercase tracking-widest">Encrypted Protocol</span>
          </div>
        </div>
      </main>

      {/* Visual Polish: Floating Nodes */}
      <div className="fixed top-20 right-[15%] pointer-events-none opacity-20">
        <div className="w-32 h-32 rounded-full bg-secondary blur-[80px]"></div>
      </div>
      <div className="fixed bottom-20 left-[10%] pointer-events-none opacity-10">
        <div className="w-64 h-64 rounded-full bg-primary blur-[100px]"></div>
      </div>
    </div>
  );
}
