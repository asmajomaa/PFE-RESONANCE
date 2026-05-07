"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import UserDropdown from "../components/UserDropdown";

interface Resoroom {
  id: string | number;
  title: string;
  img: string;
}

const INITIAL_ROOMS: Resoroom[] = [
  { 
    id: 1, 
    title: "Neural Network Synapse Mapping", 
    img: "https://lh3.googleusercontent.com/aida-public/AB6AXuDqIaOeAdkoyXd-MDn_Dv1sXs4g0Cn4wXkFR3d2fkkFPn4r08qY09xJ4cu9iaKcVxrmDXDmi74MGFyg3J2KO5Jv4SsgumffiWzH4bSWh-8fveoFzzhL0YEfoJ2Tkjm5Wm-KJTjyP6afoEBoiUvNH1zxvJ83003YWw7vrpIrI3-gGqAAVWkOahVah2i5Le40C36vBhl2_VTSKR58mGt9Of7CMQ1AKZ87y15En-BVAQ7ZwtF7pzCUNK6ldXQchAs6Iou8FAN0PoitHVYw" 
  },
  { 
    id: 2, 
    title: "Quantum Entanglement Study", 
    img: "https://lh3.googleusercontent.com/aida-public/AB6AXuAIN3uWbWkNPsYutCuT_QqeqVxkOZqeiLPEA99XKMDits09RFLF9dCVpn0FppTN5yNvSRcnwv1CKPWwTnSlBDmMmn8_ZUPv_nYWgA4zdyuJnR6orzajjwu7tYmTJb7Pn0lWYOmamp4z7Lvq8ZwyNauX4MPIeCE9okP-eRZOMrtRJXGd0E1UoYMut2fhBHKOakUKVc3MUYr0Nnwb2lQxiAhc4aD7AHt-XWaTf967Fe3GqWWQjTLZB4PTri0VlSkxphvVcfdWBX8CM014" 
  },
  { 
    id: 3, 
    title: "Biomedical Resonance", 
    img: "https://lh3.googleusercontent.com/aida-public/AB6AXuAxP9vUOfpw-cL_YLjwsWdUdvda15tzIilAg0IGu-oozHoT8JrDasLUAB3tA8nL4UvsuLq8NvXUrYOa_7gJMIP-gbmmjJRnRczO7QD7TkU-dOEaoc7yyUUB9HrE_llDhhAULWIOPLQZPFh7wil7_mZDsaVKL1HTlkTcZWgBKNcCPlyVbYVHRT5fpc751GfrgQ3F3su4jS8S6i1wTDnqB4c4nQdA-aK0GtBxrF2qeKLzakgkySMs46uh8oCtzBwQnbFlVAxwDgUwLJWG" 
  }
];

import { useAuth } from "../app/context/AuthContext";
import { supabase } from "@/lib/supabase";

export default function StudentDashboard() {
  const { user } = useAuth();
  const [activeMenu, setActiveMenu] = useState<string | number | null>(null);
  const [resorooms, setResorooms] = useState<Resoroom[]>([]);
  const [editingId, setEditingId] = useState<string | number | null>(null);
  const [editTitle, setEditTitle] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    async function fetchRooms() {
      if (!user) return;

      try {
        const { data, error } = await supabase
          .from('resorooms')
          .select('*')
          .eq('user_id', user.id);

        if (error) throw error;

        if (data && data.length > 0) {
          setResorooms(data);
        } else {
          // If no saved data, use initial rooms and save them to Supabase
          const roomsToSave = INITIAL_ROOMS.map(r => ({
            user_id: user.id,
            title: r.title,
            img: r.img
          }));
          
          const { data: savedData, error: saveError } = await supabase
            .from('resorooms')
            .insert(roomsToSave)
            .select();
          
          if (saveError) throw saveError;
          if (savedData) setResorooms(savedData);
        }
      } catch (err) {
        console.error("Failed to load ResoRooms:", err);
      } finally {
        setLoading(false);
      }
    }

    fetchRooms();

    const handleClickOutside = (e: MouseEvent) => {
      const target = e.target as HTMLElement;
      if (!target.closest('.context-menu-container')) {
        setActiveMenu(null);
      }
    };
    document.addEventListener('mousedown', handleClickOutside);
    
    const handleMouseMove = (e: MouseEvent) => {
      const moveX = (e.clientX - window.innerWidth / 2) * 0.003;
      const moveY = (e.clientY - window.innerHeight / 2) * 0.003;
      const bg = document.querySelector('.bg-fixed-image') as HTMLElement;
      if (bg) bg.style.transform = `translate(${moveX}px, ${moveY}px)`;
    };
    document.addEventListener('mousemove', handleMouseMove);

    return () => {
      document.removeEventListener('mousedown', handleClickOutside);
      document.removeEventListener('mousemove', handleMouseMove);
    };
  }, [user]);

  const toggleMenu = (e: React.MouseEvent, id: string | number) => {
    e.preventDefault();
    e.stopPropagation();
    setActiveMenu(activeMenu === id ? null : id);
  };

  const handleDelete = async (id: string | number) => {
    if (!window.confirm("Are you sure you want to delete this ResoRoom? This action cannot be undone.")) return;
    
    try {
      const { error } = await supabase
        .from('resorooms')
        .delete()
        .eq('id', id);
      
      if (error) throw error;
      
      setResorooms(resorooms.filter(r => r.id !== id));
      setActiveMenu(null);
    } catch (err) {
      console.error("Failed to delete ResoRoom:", err);
      alert("Failed to delete ResoRoom. Sync integrity compromised.");
    }
  };

  const startRename = (id: string | number, currentTitle: string) => {
    setEditingId(id);
    setEditTitle(currentTitle);
    setActiveMenu(null);
  };

  const saveRename = async () => {
    if (editingId && editTitle.trim()) {
      try {
        const { error } = await supabase
          .from('resorooms')
          .update({ title: editTitle.trim() })
          .eq('id', editingId);
        
        if (error) throw error;

        setResorooms(resorooms.map(r => 
          r.id === editingId ? { ...r, title: editTitle.trim() } : r
        ));
      } catch (err) {
        console.error("Failed to rename ResoRoom:", err);
        alert("Failed to establish rename sync.");
      }
    }
    setEditingId(null);
    setEditTitle("");
  };

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter') saveRename();
    if (e.key === 'Escape') setEditingId(null);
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
            <div className="flex items-center gap-4 px-8 mb-10">
              <div className="w-10 h-10 rounded-xl bg-primary/10 flex items-center justify-center border border-primary/20 shadow-[0_0_15px_rgba(76,174,84,0.2)]">
                <span className="material-symbols-outlined text-primary text-2xl animate-float">blur_on</span>
              </div>
              <span className="text-[10px] font-black tracking-[0.4em] text-white font-headline drop-shadow-[0_0_8px_rgba(76,174,84,0.4)] leading-tight">RESONANCE ENGINE</span>
            </div>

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
            <div className="max-w-[1600px] mx-auto">
              {/* Page Title Area */}
              <div className="mb-12">
                <h1 className="text-5xl font-headline font-extralight tracking-tighter text-white mb-3">
                  Reso<span className="text-[#4cae54] font-bold">Room</span>
                </h1>
                <p className="text-on-surface-variant text-lg font-light tracking-wide opacity-80">Explore and manage your synthesized intelligence clusters in the observatory.</p>
              </div>

              {/* Control Bar */}
              <div className="flex flex-col md:flex-row items-center gap-6 mb-16">
                <div className="flex-1 w-full relative">
                  <span className="material-symbols-outlined absolute left-6 top-1/2 -translate-y-1/2 text-primary text-xl">search</span>
                  <input 
                    className="w-full bg-white/5 rounded-2xl px-16 py-5 border border-white/10 focus:border-primary/40 focus:ring-0 transition-all text-sm text-white placeholder:text-white/20 backdrop-blur-xl outline-none" 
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
                  <div 
                    key={card.id} 
                    className="glass-panel glass-panel-hover rounded-[2.5rem] group cursor-pointer flex flex-col overflow-hidden aspect-square relative"
                  >
                    {/* Background Link - Covers the card but lower z-index */}
                    <Link href={`/student/resoroom/${card.id}`} className="absolute inset-0 z-0">
                      <div className="absolute inset-0">
                        <img 
                          alt={card.title}
                          className="w-full h-full object-cover grayscale opacity-40 transition-all duration-700 group-hover:scale-110 group-hover:grayscale-0 group-hover:opacity-60" 
                          src={card.img}
                        />
                        <div className="absolute inset-0 bg-gradient-to-t from-[#08090a] via-[#08090a]/40 to-transparent"></div>
                      </div>
                    </Link>

                    {/* Content Overlay - High z-index to stay above Link */}
                    <div className="relative z-10 flex flex-col h-full p-12 pointer-events-none context-menu-container">
                      <div className="flex justify-end items-start mb-auto relative pointer-events-auto">
                        <button 
                          onClick={(e) => toggleMenu(e, card.id)}
                          className={`w-10 h-10 rounded-full flex items-center justify-center transition-all border border-white/10 relative z-50 ${activeMenu === card.id ? 'bg-primary text-white border-primary shadow-[0_0_15px_rgba(76,174,84,0.4)]' : 'bg-white/5 text-white/50 hover:bg-white/20'}`}
                        >
                          <span className="material-symbols-outlined text-xl">more_horiz</span>
                        </button>
                        
                        {activeMenu === card.id && (
                          <div className="absolute top-12 right-0 w-48 glass-panel border-white/10 rounded-2xl overflow-hidden z-[100] animate-in fade-in slide-in-from-top-2 duration-200 shadow-2xl shadow-black/50 pointer-events-auto">
                            <div className="p-2 space-y-1">
                              <button 
                                onClick={(e) => { e.stopPropagation(); startRename(card.id, card.title); }}
                                className="w-full flex items-center gap-3 px-4 py-2.5 rounded-xl hover:bg-white/10 text-white/70 hover:text-white transition-all text-left"
                              >
                                <span className="material-symbols-outlined text-sm">edit</span>
                                <span className="text-[10px] font-black uppercase tracking-widest">Rename</span>
                              </button>
                              <button 
                                onClick={(e) => e.stopPropagation()}
                                className="w-full flex items-center gap-3 px-4 py-2.5 rounded-xl hover:bg-white/10 text-white/70 hover:text-white transition-all text-left"
                              >
                                <span className="material-symbols-outlined text-sm">add</span>
                                <span className="text-[10px] font-black uppercase tracking-widest">Add Node</span>
                              </button>
                              <div className="h-px bg-white/10 my-1 mx-2"></div>
                              <button 
                                onClick={(e) => { e.stopPropagation(); handleDelete(card.id); }}
                                className="w-full flex items-center gap-3 px-4 py-2.5 rounded-xl hover:bg-red-500/20 text-red-400 transition-all text-left"
                              >
                                <span className="material-symbols-outlined text-sm">delete</span>
                                <span className="text-[10px] font-black uppercase tracking-widest">Delete</span>
                              </button>
                            </div>
                          </div>
                        )}
                      </div>
                      
                      <div className="mt-auto pointer-events-auto">
                        {editingId === card.id ? (
                          <input
                            autoFocus
                            className="w-full bg-white/10 border border-primary/40 rounded-lg px-4 py-2 text-white text-xl font-headline font-bold outline-none focus:ring-2 focus:ring-primary/20 relative z-50"
                            value={editTitle}
                            onChange={(e) => setEditTitle(e.target.value)}
                            onBlur={saveRename}
                            onKeyDown={handleKeyDown}
                            onClick={(e) => e.stopPropagation()}
                          />
                        ) : (
                          <h3 className="font-headline font-bold text-white leading-tight group-hover:text-primary transition-colors tracking-tight text-xl">{card.title}</h3>
                        )}
                      </div>
                    </div>
                  </div>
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
