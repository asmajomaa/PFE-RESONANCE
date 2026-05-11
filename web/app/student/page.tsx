"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useAuth } from "../context/AuthContext";
import UserDropdown from "../components/UserDropdown";

interface Resoroom {
  id: string | number;
  title: string;
  img: string;
  mastery?: number;
}

const INITIAL_ROOMS: Resoroom[] = [
  { id: 1, title: "Neural Network Synapse Mapping", img: "https://lh3.googleusercontent.com/aida-public/AB6AXuBDeRzAMRfTTSFSjYv4BCw1n1mtlbF8Er5MwZst6wPSx_CD16FDTA6FqFejCmS7HltuHecRgIj_e8Y-yz9YfkzvH0pTO7aUsRTAXqzVhUsvy-XiQC5d4fDwkYqPAmFGAVBvw1NqMxGT2Rr5tGqCzNU6Q9CkYha34kZPi3l5cGtumbgjEDDHwEzubJ13YWzjLd4qjX3ieT5rkw7DsyajmB2SBm0UMPQGVkQe2gi0Z7rzIHYM-bkqjJs-6LzAR7mUYT1bXw3_ioxmcYop" },
  { id: 2, title: "Quantum Entanglement Study", img: "https://lh3.googleusercontent.com/aida-public/AB6AXuBDeRzAMRfTTSFSjYv4BCw1n1mtlbF8Er5MwZst6wPSx_CD16FDTA6FqFejCmS7HltuHecRgIj_e8Y-yz9YfkzvH0pTO7aUsRTAXqzVhUsvy-XiQC5d4fDwkYqPAmFGAVBvw1NqMxGT2Rr5tGqCzNU6Q9CkYha34kZPi3l5cGtumbgjEDDHwEzubJ13YWzjLd4qjX3ieT5rkw7DsyajmB2SBm0UMPQGVkQe2gi0Z7rzIHYM-bkqjJs-6LzAR7mUYT1bXw3_ioxmcYop" },
  { id: 3, title: "Biomedical Resonance Analytics", img: "https://lh3.googleusercontent.com/aida-public/AB6AXuBDeRzAMRfTTSFSjYv4BCw1n1mtlbF8Er5MwZst6wPSx_CD16FDTA6FqFejCmS7HltuHecRgIj_e8Y-yz9YfkzvH0pTO7aUsRTAXqzVhUsvy-XiQC5d4fDwkYqPAmFGAVBvw1NqMxGT2Rr5tGqCzNU6Q9CkYha34kZPi3l5cGtumbgjEDDHwEzubJ13YWzjLd4qjX3ieT5rkw7DsyajmB2SBm0UMPQGVkQe2gi0Z7rzIHYM-bkqjJs-6LzAR7mUYT1bXw3_ioxmcYop" }
];

export default function StudentDashboard() {
  const { user, token, isLoading: authLoading } = useAuth();
  const router = useRouter();
  const [activeMenu, setActiveMenu] = useState<string | number | null>(null);
  const [resorooms, setResorooms] = useState<Resoroom[]>([]);
  const [status, setStatus] = useState({ online: false, nodes: 0, latency: 0 });
  const [isLoading, setIsLoading] = useState(true);

  const API_URL = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';

  // Auth Guard
  useEffect(() => {
    if (!authLoading && !user) {
      router.push('/login-student');
    }
  }, [user, authLoading, router]);

  // Data Fetching
  useEffect(() => {
    const fetchDashboardData = async () => {
      if (authLoading) return;
      
      try {
        // 1. Fetch Engine Status
        const statusRes = await fetch(`${API_URL}/`);
        if (statusRes.ok) {
          const statusData = await statusRes.json();
          setStatus({
            online: statusData.status === 'online',
            nodes: statusData.nodes || 0,
            latency: 0.2 // Simulated for aesthetic, but real node count
          });
        }

        // 2. Fetch Mastery Data
        let masteries: Record<string, number> = {};
        if (user?.id) {
          const masteryRes = await fetch(`${API_URL}/mastery/${user.id}`);
          if (masteryRes.ok) {
            const responseData = await masteryRes.json();
            // Handle both legacy array response and current object response
            const masteryItems = Array.isArray(responseData) ? responseData : (responseData.mastery || []);
            masteryItems.forEach((m: any) => {
              masteries[m.node_id] = m.mastery_score;
            });
          }
        }

        // 3. Fetch Graph Nodes as Resorooms
        const graphRes = await fetch(`${API_URL}/graph`);
        if (graphRes.ok) {
          const graphData = await graphRes.json();
          if (graphData.nodes && graphData.nodes.length > 0) {
            const mapped = graphData.nodes.map((node: any) => ({
              id: node.id,
              title: node.label || `Intelligence Node ${node.id}`,
              mastery: masteries[node.id] || 0,
              img: "https://lh3.googleusercontent.com/aida-public/AB6AXuBDeRzAMRfTTSFSjYv4BCw1n1mtlbF8Er5MwZst6wPSx_CD16FDTA6FqFejCmS7HltuHecRgIj_e8Y-yz9YfkzvH0pTO7aUsRTAXqzVhUsvy-XiQC5d4fDwkYqPAmFGAVBvw1NqMxGT2Rr5tGqCzNU6Q9CkYha34kZPi3l5cGtumbgjEDDHwEzubJ13YWzjLd4qjX3ieT5rkw7DsyajmB2SBm0UMPQGVkQe2gi0Z7rzIHYM-bkqjJs-6LzAR7mUYT1bXw3_ioxmcYop"
            }));
            setResorooms(mapped);
          } else {
            setResorooms(INITIAL_ROOMS);
          }
        }
      } catch (err) {
        console.error("Dashboard sync failed:", err);
        setResorooms(INITIAL_ROOMS);
      } finally {
        setIsLoading(false);
      }
    };

    fetchDashboardData();
  }, [authLoading, API_URL, user?.id]);

  // Parallax effect and loading from localStorage
  useEffect(() => {
    // Load custom rooms
    const saved = localStorage.getItem('reso_rooms');
    if (saved) {
      try {
        const customRooms = JSON.parse(saved);
        setResorooms([...INITIAL_ROOMS, ...customRooms]);
      } catch (e) {
        console.error("Failed to parse saved rooms");
      }
    }

    const bg = document.querySelector('.bg-fixed-image') as HTMLElement;
    const handleMouseMove = (e: MouseEvent) => {
      const moveX = (e.clientX - window.innerWidth / 2) * 0.003;
      const moveY = (e.clientY - window.innerHeight / 2) * 0.003;
      if (bg) bg.style.transform = `translate(${moveX}px, ${moveY}px)`;
    };
    document.addEventListener('mousemove', handleMouseMove);

    // Close menu when clicking outside
    const handleClickOutside = () => setActiveMenu(null);
    document.addEventListener('click', handleClickOutside);

    return () => {
      document.removeEventListener('mousemove', handleMouseMove);
      document.removeEventListener('click', handleClickOutside);
    };
  }, []);

  const toggleMenu = (e: React.MouseEvent, id: string | number) => {
    e.stopPropagation();
    setActiveMenu(activeMenu === id ? null : id);
  };

  const handleDelete = (id: string | number) => {
    const updated = resorooms.filter(r => r.id !== id);
    setResorooms(updated);
    // Also update localStorage if it was a custom one
    const saved = localStorage.getItem('reso_rooms');
    if (saved) {
      try {
        const customRooms = JSON.parse(saved);
        const filteredCustom = customRooms.filter((r: any) => r.id !== id);
        localStorage.setItem('reso_rooms', JSON.stringify(filteredCustom));
      } catch (e) {}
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
              <Link className="flex items-center gap-3 px-4 py-3 text-primary bg-primary/10 rounded-xl transition-all duration-200 border border-primary/20" href="/student">
                <span className="material-symbols-outlined text-[20px]">biotech</span>
                <span className="text-xs font-bold uppercase tracking-widest">Current Resoroom</span>
              </Link>
              <Link className="flex items-center gap-3 px-4 py-3 text-on-surface/60 hover:text-white hover:bg-white/5 rounded-xl transition-all duration-200" href="/student/neural-map">
                <span className="material-symbols-outlined text-[20px]">hub</span>
                <span className="text-xs font-bold uppercase tracking-widest">Neural Maps</span>
              </Link>
              <a className="flex items-center gap-3 px-4 py-3 text-on-surface/60 hover:text-white hover:bg-white/5 rounded-xl transition-all duration-200" href="#">
                <span className="material-symbols-outlined text-[20px]">public</span>
                <span className="text-xs font-bold uppercase tracking-widest">Global Database</span>
              </a>
              <Link className="flex items-center gap-3 px-4 py-3 text-on-surface/60 hover:text-white hover:bg-white/5 rounded-xl transition-all duration-200" href="/student/resoclasses">
                <span className="material-symbols-outlined text-[20px]">school</span>
                <span className="text-xs font-bold uppercase tracking-widest">Resoclasses</span>
              </Link>

              <div className="pt-10 pb-4 px-4">
                <p className="text-[10px] font-black text-white/30 uppercase tracking-[0.3em] mb-6">Categories</p>
                <div className="space-y-4">
                  <a className="flex items-center gap-3 text-on-surface/50 hover:text-primary text-xs transition-colors font-bold uppercase tracking-wider" href="#">
                    <span className="w-1.5 h-1.5 rounded-full bg-primary shadow-[0_0_8px_#4CAE54]"></span>
                    All Sources
                  </a>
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
                  <span className="text-[11px] font-black text-white uppercase tracking-wider truncate">{user?.full_name || 'Scholar'}</span>
                  <span className="text-[9px] text-primary font-bold uppercase tracking-widest opacity-70">Research Candidate</span>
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
            <div className="max-w-[1600px] mx-auto">
              {/* Page Title Area */}
              <div className="mb-12">
                <h1 className="text-5xl font-headline font-extralight tracking-tighter text-white mb-3">
                  Reso<span className="text-primary font-bold">Room</span>
                </h1>
                <p className="text-on-surface-variant text-lg font-light tracking-wide opacity-80">Explore and manage your synthesized intelligence clusters in the observatory.</p>
              </div>

              {/* Control Bar */}
              <div className="flex flex-col md:flex-row items-center gap-6 mb-16">
                <div className="flex-1 w-full relative">
                  <span className="material-symbols-outlined absolute left-6 top-1/2 -translate-y-1/2 text-primary text-xl">search</span>
                  <input 
                    className="w-full bg-white/5 rounded-2xl px-16 py-5 border border-white/10 focus:border-primary/40 focus:ring-0 transition-all text-sm text-white placeholder:text-white/20 backdrop-blur-xl" 
                    placeholder="Search across your intelligence network..." 
                    type="text" 
                  />
                </div>
                <div className="flex items-center gap-6">
                  <div className="flex glass-panel p-1.5 rounded-xl border-white/10">
                    <button className="p-2.5 bg-primary text-on-primary rounded-lg shadow-lg">
                      <span className="material-symbols-outlined block text-[22px]">grid_view</span>
                    </button>
                    <button className="p-2.5 text-white/40 hover:text-white transition-colors">
                      <span className="material-symbols-outlined block text-[22px]">list</span>
                    </button>
                  </div>
                  <Link href="/student/join-resoclass">
                    <button className="glass-panel py-4 px-10 flex items-center gap-3 text-primary border border-primary/20 bg-primary/5 rounded-xl hover:bg-primary/10 hover:border-primary/40 transition-all duration-300 text-[11px] font-bold uppercase tracking-widest whitespace-nowrap">
                      <span className="material-symbols-outlined text-lg">group_add</span>
                      <span>Join Resoclass</span>
                    </button>
                  </Link>
                </div>
              </div>

              {/* Workspace Grid - Enlarged Cards */}
              <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-2 xl:grid-cols-3 gap-10">
                {/* New Resoroom Action */}
                <Link href="/student/new-resoroom" className="glass-panel glass-panel-hover rounded-[2.5rem] group cursor-pointer flex flex-col items-center justify-center aspect-square border-dashed border-primary/30 bg-primary/[0.03]">
                  <div className="flex flex-col items-center gap-8">
                    <div className="w-24 h-24 rounded-3xl bg-primary/10 flex items-center justify-center group-hover:bg-primary/20 transition-all duration-300 shadow-[0_0_30px_rgba(76,174,84,0.15)]">
                      <span className="material-symbols-outlined text-5xl text-primary">add</span>
                    </div>
                    <span className="text-[13px] font-bold uppercase tracking-[0.4em] text-primary">New Resoroom</span>
                  </div>
                </Link>

                {resorooms.map((card) => (
                  <Link href={`/student/quiz?node=${card.id}`} key={card.id} className="glass-panel glass-panel-hover rounded-[2.5rem] group cursor-pointer flex flex-col overflow-hidden aspect-square relative">
                    <div className="absolute inset-0 z-0">
                      <img 
                        alt={card.title}
                        className="w-full h-full object-cover grayscale opacity-40 transition-all duration-700 group-hover:scale-110 group-hover:grayscale-0 group-hover:opacity-60" 
                        src={card.img}
                      />
                      <div className="absolute inset-0 bg-gradient-to-t from-[#08090a] via-[#08090a]/40 to-transparent"></div>
                    </div>
                    <div className="relative z-10 flex flex-col h-full p-12">
                      <div className="flex justify-end items-start mb-auto relative">
                        <button 
                          onClick={(e) => toggleMenu(e, card.id)}
                          className="w-10 h-10 rounded-full flex items-center justify-center bg-white/5 hover:bg-white/20 transition-colors border border-white/10"
                        >
                          <span className="material-symbols-outlined text-xl text-white/50">more_horiz</span>
                        </button>
                        
                        {activeMenu === card.id && (
                          <div className="absolute top-12 right-0 w-48 glass-panel border-white/10 rounded-2xl overflow-hidden z-20 animate-in fade-in slide-in-from-top-2 duration-200">
                            <div className="p-2 space-y-1">
                              <button className="w-full flex items-center gap-3 px-4 py-2.5 rounded-xl hover:bg-white/10 text-white/70 hover:text-white transition-all text-left">
                                <span className="material-symbols-outlined text-sm">edit</span>
                                <span className="text-[10px] font-black uppercase tracking-widest">Edit</span>
                              </button>
                              <button className="w-full flex items-center gap-3 px-4 py-2.5 rounded-xl hover:bg-white/10 text-white/70 hover:text-white transition-all text-left">
                                <span className="material-symbols-outlined text-sm">add</span>
                                <span className="text-[10px] font-black uppercase tracking-widest">Add Node</span>
                              </button>
                              <Link href={`/student/quiz?node=${card.id}`} className="w-full flex items-center gap-3 px-4 py-2.5 rounded-xl hover:bg-white/10 text-white/70 hover:text-white transition-all text-left">
                                <span className="material-symbols-outlined text-sm">quiz</span>
                                <span className="text-[10px] font-black uppercase tracking-widest">Take Assessment</span>
                              </Link>
                              <div className="h-px bg-white/10 my-1 mx-2"></div>
                              <button 
                                onClick={() => handleDelete(card.id)}
                                className="w-full flex items-center gap-3 px-4 py-2.5 rounded-xl hover:bg-red-500/20 text-red-400 transition-all text-left"
                              >
                                <span className="material-symbols-outlined text-sm">delete</span>
                                <span className="text-[10px] font-black uppercase tracking-widest">Delete</span>
                              </button>
                            </div>
                          </div>
                        )}
                      </div>
                      <div className="mt-auto">
                        <div className="flex justify-between items-end mb-3">
                          <span className="text-[9px] font-black uppercase tracking-[0.2em] text-white/40">Resonance Level</span>
                          <span className="text-xs font-bold text-primary">{Math.round((card.mastery || 0) * 100)}%</span>
                        </div>
                        <div className="h-1 w-full bg-white/5 rounded-full overflow-hidden mb-4 border border-white/5">
                          <div 
                            className="h-full bg-primary shadow-[0_0_10px_rgba(76,174,84,0.5)] transition-all duration-1000" 
                            style={{ width: `${(card.mastery || 0) * 100}%` }}
                          ></div>
                        </div>
                        <h3 className="font-headline font-bold text-white leading-tight group-hover:text-primary transition-colors tracking-tight text-xl">{card.title}</h3>
                      </div>
                    </div>
                  </Link>
                ))}
              </div>
            </div>
          </div>

          {/* Floating Action Button */}
          <Link href="/student/new-resoroom" className="fixed bottom-12 right-12 w-16 h-16 rounded-2xl bg-primary text-on-primary shadow-[0_0_30px_rgba(76,174,84,0.4)] hover:shadow-[0_0_50px_rgba(76,174,84,0.6)] flex items-center justify-center transition-all duration-300 z-50 group hover:scale-110 active:scale-95">
            <span className="material-symbols-outlined text-3xl group-hover:rotate-90 transition-transform">add</span>
          </Link>
        </main>
      </div>

      {/* Resonance Node Status Bar */}
      <div className="fixed bottom-8 left-1/2 -translate-x-1/2 glass-panel border-white/10 px-10 py-3.5 rounded-2xl flex items-center gap-8 z-40 bg-black/40">
        <div className="flex items-center gap-3">
          <div className={`w-2.5 h-2.5 rounded-full ${status.online ? 'bg-primary shadow-[0_0_10px_#4CAE54] animate-pulse' : 'bg-red-500 shadow-[0_0_10px_#ef4444]'}`}></div>
          <span className={`text-[11px] uppercase tracking-[0.25em] font-black ${status.online ? 'text-primary' : 'text-red-500'}`}>
            {status.online ? 'Engine Online' : 'Engine Offline'}
          </span>
        </div>
        <div className="h-5 w-px bg-white/10"></div>
        <div className="flex items-center gap-6">
          <span className="text-[10px] uppercase tracking-[0.15em] text-white/50 font-bold">Active Nodes: {status.nodes}</span>
          <span className="text-[10px] uppercase tracking-[0.15em] text-white/50 font-bold">Latency: {status.latency}ms</span>
        </div>
      </div>
    </div>
  );
}
