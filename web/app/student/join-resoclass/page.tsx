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
    setSuccess("");

    try {
      // Mock Master Database of Classes
      const MASTER_CLASSES = [
        { id: 1, title: "Neural Network Synapse Mapping", img: "https://lh3.googleusercontent.com/aida-public/AB6AXuBDeRzAMRfTTSFSjYv4BCw1n1mtlbF8Er5MwZst6wPSx_CD16FDTA6FqFejCmS7HltuHecRgIj_e8Y-yz9YfkzvH0pTO7aUsRTAXqzVhUsvy-XiQC5d4fDwkYqPAmFGAVBvw1NqMxGT2Rr5tGqCzNU6Q9CkYha34kZPi3l5cGtumbgjEDDHwEzubJ13YWzjLd4qjX3ieT5rkw7DsyajmB2SBm0UMPQGVkQe2gi0Z7rzIHYM-bkqjJs-6LzAR7mUYT1bXw3_ioxmcYop", invite_code: "SYN-992X" },
        { id: 2, title: "Quantum Entanglement Study", img: "https://lh3.googleusercontent.com/aida-public/AB6AXuAIN3uWbWkNPsYutCuT_QqeqVxkOZqeiLPEA99XKMDits09RFLF9dCVpn0FppTN5yNvSRcnwv1CKPWwTnSlBDmMmn8_ZUPv_nYWgA4zdyuJnR6orzajjwu7tYmTJb7Pn0lWYOmamp4z7Lvq8ZwyNauX4MPIeCE9okP-eRZOMrtRJXGd0E1UoYMut2fhBHKOakUKVc3MUYr0Nnwb2lQxiAhc4aD7AHt-XWaTf967Fe3GqWWQjTLZB4PTri0VlSkxphvVcfdWBX8CM014", invite_code: "QUA-112B" }
      ];

      // Also check teacher's created classes in local storage
      const teacherSaved = localStorage.getItem('reso_classes');
      const teacherClasses = teacherSaved ? JSON.parse(teacherSaved) : [];
      
      const allPossibleClasses = [...MASTER_CLASSES, ...teacherClasses];
      const found = allPossibleClasses.find((c: any) => c.invite_code === code.trim().toUpperCase());

      if (found) {
        // Persist to Student's Joined Classes
        const joinedSaved = localStorage.getItem('student_joined_classes');
        const joinedClasses = joinedSaved ? JSON.parse(joinedSaved) : [];
        
        // Prevent duplicates
        if (!joinedClasses.find((c: any) => c.id === found.id)) {
          joinedClasses.push(found);
          localStorage.setItem('student_joined_classes', JSON.stringify(joinedClasses));
        }

        setSuccess(`Decryption Successful: Initializing ${found.title}`);
        setTimeout(() => router.push("/student/resoclasses"), 2000);
      } else {
        setError("Authentication Key Mismatch: Intelligence node not found.");
      }
    } catch (err: any) {
      setError("Synchronization Error: Engine resonance unstable.");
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
    <div className="bg-surface text-on-surface selection:bg-primary/30 selection:text-primary min-h-screen overflow-hidden">
      {/* Background Layers */}
      <div className="fixed inset-0 bg-fixed-image -z-20"></div>
      <div className="fixed inset-0 bg-[radial-gradient(circle_at_50%_50%,rgba(76,174,84,0.1),transparent_70%)] pointer-events-none -z-10 animate-pulse-slow"></div>

      <div className="flex flex-col h-screen overflow-y-auto custom-scrollbar relative z-10">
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
                <Link href="/student" className="text-[10px] font-black uppercase tracking-widest text-white/40 hover:text-white transition-colors">Resorooms</Link>
                <Link href="/student/resoclasses" className="text-[10px] font-black uppercase tracking-widest text-white hover:text-primary transition-colors">Resoclasses</Link>
              </nav>
              <div className="flex items-center gap-6">
                <Link href="/student/neural-map#saved" className="w-10 h-10 rounded-xl bg-white/5 border border-white/10 flex items-center justify-center text-white/40 hover:text-primary hover:border-primary/40 hover:bg-primary/5 transition-all group" title="Saved Connections">
                  <span className="material-symbols-outlined text-[20px] group-hover:animate-pulse">inventory_2</span>
                </Link>
                <UserDropdown />
              </div>
            </div>
          </div>
        </header>

        {/* Access Portal Area */}
        <div className="flex-1 flex flex-col items-center justify-center min-h-[80vh] text-center px-6">
          {/* Portal Header */}
          <div className="mb-12 animate-in fade-in zoom-in duration-1000">
            <div className="w-24 h-24 rounded-full bg-primary/10 border border-primary/20 flex items-center justify-center mx-auto mb-8 shadow-[0_0_50px_rgba(76,174,84,0.15)] group hover:scale-110 transition-transform">
              <span className="material-symbols-outlined text-5xl text-primary group-hover:rotate-12 transition-transform">vpn_key</span>
            </div>
            <h1 className="text-6xl font-headline font-extralight tracking-tighter text-white mb-4">
              Access <span className="text-primary font-bold">Resoclass</span>
            </h1>
            <p className="text-on-surface-variant text-lg font-light tracking-wide max-w-md mx-auto opacity-80 leading-relaxed">
              Enter your unique resonance key to decrypt and initialize the learning sequence.
            </p>
          </div>

          {/* Access Input Card */}
          <div className="glass-panel rounded-[3rem] p-1 border-white/10 shadow-2xl w-full max-w-xl animate-in slide-in-from-bottom-8 duration-700">
            <div className="bg-black/40 rounded-[2.8rem] p-10 md:p-14 space-y-10">
              <div className="space-y-4 text-left">
                <label className="text-[10px] font-black text-primary uppercase tracking-[0.3em] block ml-4 opacity-60">Resonance Authentication Key</label>
                <div className="relative group">
                  <span className="material-symbols-outlined absolute left-8 top-1/2 -translate-y-1/2 text-white/20 group-focus-within:text-primary transition-colors">fingerprint</span>
                  <input 
                    className="w-full bg-white/5 rounded-2xl px-20 py-7 border border-white/10 focus:border-primary/40 focus:ring-0 transition-all text-2xl font-mono tracking-[0.4em] text-white placeholder:text-white/5 backdrop-blur-md outline-none uppercase shadow-inner" 
                    placeholder="SYN-XXXX" 
                    type="text"
                    value={code}
                    onChange={(e) => { setCode(e.target.value.toUpperCase()); setError(""); }}
                    maxLength={12}
                  />
                </div>
                {error && (
                  <div className="flex items-center gap-3 px-4 py-3 bg-red-500/10 border border-red-500/20 rounded-xl animate-in shake duration-300">
                    <span className="material-symbols-outlined text-red-400 text-sm">warning</span>
                    <p className="text-red-400 text-[11px] font-bold uppercase tracking-wider">{error}</p>
                  </div>
                )}
                {success && (
                  <div className="flex items-center gap-3 px-4 py-3 bg-primary/10 border border-primary/20 rounded-xl animate-in fade-in duration-300">
                    <span className="material-symbols-outlined text-primary text-sm animate-pulse">sync</span>
                    <p className="text-primary text-[11px] font-bold uppercase tracking-wider">{success}</p>
                  </div>
                )}
              </div>
              <button 
                onClick={handleJoin}
                disabled={!code.trim() || isJoining}
                className="w-full py-7 bg-primary hover:bg-primary/90 text-on-primary rounded-2xl font-black uppercase tracking-[0.4em] text-xs shadow-[0_15px_40px_-10px_rgba(76,174,84,0.4)] transition-all duration-300 hover:-translate-y-1 flex items-center justify-center gap-4 disabled:opacity-30 group"
              >
                <span className="material-symbols-outlined text-xl group-hover:rotate-45 transition-transform">{isJoining ? 'sync' : 'sensor_occupied'}</span>
                {isJoining ? 'Synchronizing...' : 'Initialize Decryption'}
              </button>
            </div>
          </div>

          {/* Secondary Actions */}
          <div className="mt-16 flex flex-col sm:flex-row items-center gap-10 opacity-40 hover:opacity-100 transition-opacity">
            <button className="group flex items-center gap-3 text-[10px] font-black text-white hover:text-primary uppercase tracking-[0.3em] transition-colors">
              <span className="material-symbols-outlined text-lg">contact_support</span>
              Request Node Access
            </button>
            <div className="hidden sm:block h-5 w-px bg-white/10"></div>
            <button className="group flex items-center gap-3 text-[10px] font-black text-white hover:text-white uppercase tracking-[0.3em] transition-colors">
              <span className="material-symbols-outlined text-lg">shield_lock</span>
              Encryption Protocol
            </button>
          </div>
        </div>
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
