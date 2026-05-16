"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useAuth } from "../context/AuthContext";
import UserDropdown from "../components/UserDropdown";
import StudentSidebar from "../components/StudentSidebar";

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
  const [editingRoomId, setEditingRoomId] = useState<string | number | null>(null);
  const [editTitle, setEditTitle] = useState("");
  const [status, setStatus] = useState({ online: false, nodes: 0, latency: 0 });
  const [isLoading, setIsLoading] = useState(true);
  const [savedMaps, setSavedMaps] = useState<any[]>([]);
  const [isMounted, setIsMounted] = useState(false);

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
            latency: 0.2 
          });
        }

        // 2. Fetch Rooms from Backend
        let apiRooms: Resoroom[] = [];
        try {
          const roomsRes = await fetch(`${API_URL}/rooms`);
          if (roomsRes.ok) {
            const roomsData = await roomsRes.json();
            apiRooms = (roomsData.rooms || []).map((r: any) => ({
              id: r.id,
              title: r.name,
              img: "https://lh3.googleusercontent.com/aida-public/AB6AXuBDeRzAMRfTTSFSjYv4BCw1n1mtlbF8Er5MwZst6wPSx_CD16FDTA6FqFejCmS7HltuHecRgIj_e8Y-yz9YfkzvH0pTO7aUsRTAXqzVhUsvy-XiQC5d4fDwkYqPAmFGAVBvw1NqMxGT2Rr5tGqCzNU6Q9CkYha34kZPi3l5cGtumbgjEDDHwEzubJ13YWzjLd4qjX3ieT5rkw7DsyajmB2SBm0UMPQGVkQe2gi0Z7rzIHYM-bkqjJs-6LzAR7mUYT1bXw3_ioxmcYop",
              mastery: 0
            }));
          }
        } catch (e) {
          console.warn("API rooms fetch failed, falling back to local:", e);
        }

        // 3. Load Private Resorooms from LocalStorage and Merge
        const savedRoomsRaw = localStorage.getItem('reso_rooms');
        let localRooms: Resoroom[] = savedRoomsRaw ? JSON.parse(savedRoomsRaw) : INITIAL_ROOMS;
        
        // Merge rooms (prefer API data for same IDs, then local, then INITIAL_ROOMS)
        const mergedMap = new Map<string | number, Resoroom>();
        
        // Add initial rooms first
        INITIAL_ROOMS.forEach(r => mergedMap.set(String(r.id), r));
        // Add local rooms (overwrite initials)
        localRooms.forEach(r => mergedMap.set(String(r.id), r));
        // Add API rooms (overwrite both)
        apiRooms.forEach(r => mergedMap.set(String(r.id), r));
        
        const finalRooms = Array.from(mergedMap.values());
        setResorooms(finalRooms);
        
        // Sync back to local storage
        localStorage.setItem('reso_rooms', JSON.stringify(finalRooms));

        // 4. Load Saved Multiresoclass Connections
        const maps: any[] = [];
        for (let i = 0; i < localStorage.length; i++) {
          const key = localStorage.key(i);
          if (key?.startsWith('student_saved_map_')) {
            try {
              maps.push(JSON.parse(localStorage.getItem(key) || '{}'));
            } catch (e) {}
          }
        }
        setSavedMaps(maps.sort((a, b) => (b.timestamp || 0) - (a.timestamp || 0)));
        setIsMounted(true);

      } catch (err) {
        console.error("Dashboard sync failed:", err);
        setResorooms(INITIAL_ROOMS);
      } finally {
        setIsLoading(false);
      }
    };

    fetchDashboardData();
  }, [authLoading, API_URL]);

  // Parallax effect
  useEffect(() => {
    const bg = document.querySelector('.bg-fixed-image') as HTMLElement;
    const handleMouseMove = (e: MouseEvent) => {
      const moveX = (e.clientX - window.innerWidth / 2) * 0.003;
      const moveY = (e.clientY - window.innerHeight / 2) * 0.003;
      if (bg) bg.style.transform = `translate(${moveX}px, ${moveY}px)`;
    };
    document.addEventListener('mousemove', handleMouseMove);
    return () => {
      document.removeEventListener('mousemove', handleMouseMove);
    };
  }, []);

  const toggleMenu = (e: React.MouseEvent, id: string | number) => {
    e.preventDefault();
    e.stopPropagation();
    setActiveMenu(activeMenu === id ? null : id);
  };

  const handleDelete = (id: string | number) => {
    const updated = resorooms.filter(r => r.id !== id);
    setResorooms(updated);
    localStorage.setItem('reso_rooms', JSON.stringify(updated));
  };

  const handleDoubleTap = (e: React.MouseEvent, room: Resoroom) => {
    e.preventDefault();
    e.stopPropagation();
    setEditingRoomId(room.id);
    setEditTitle(room.title);
  };

  const handleRenameSave = (e: React.SyntheticEvent, id: string | number) => {
    e.preventDefault();
    e.stopPropagation();
    const updated = resorooms.map(r => r.id === id ? { ...r, title: editTitle } : r);
    setResorooms(updated);
    localStorage.setItem('reso_rooms', JSON.stringify(updated));
    setEditingRoomId(null);
  };

  const handleRenameKeyDown = (e: React.KeyboardEvent, id: string | number) => {
    e.stopPropagation();
    if (e.key === 'Enter') {
      handleRenameSave(e, id);
    } else if (e.key === 'Escape') {
      setEditingRoomId(null);
    }
  };

  return (
    <div className="bg-surface text-on-surface selection:bg-primary/30 selection:text-primary min-h-screen">
      <div className="fixed inset-0 bg-fixed-image -z-20"></div>
      <div className="fixed inset-0 bg-[radial-gradient(circle_at_50%_50%,rgba(76,174,84,0.1),transparent_70%)] pointer-events-none -z-10 animate-pulse-slow"></div>

      <div className="flex min-h-screen">
        <StudentSidebar />

        <main className="flex-1 flex flex-col min-w-0 min-h-screen relative">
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

          <div className="flex-1 px-8 md:px-12 pt-16 pb-32">
            <div className="max-w-[1600px] mx-auto">
              <div className="mb-12">
                <h1 className="text-5xl font-headline font-extralight tracking-tighter text-white mb-3">
                  Reso<span className="text-primary font-bold">Room</span>
                </h1>
                <p className="text-on-surface-variant text-lg font-light tracking-wide opacity-80">Explore and manage your synthesized intelligence clusters in the observatory.</p>
              </div>

              {/* Grid - EXACT FRONTEND DESIGN */}
              <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-2 xl:grid-cols-3 gap-10">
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
                    onClick={() => router.push(`/student/resorooms/${card.id}`)} 
                    className="glass-panel glass-panel-hover rounded-[2.5rem] group cursor-pointer flex flex-col overflow-hidden aspect-square relative"
                  >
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
                          onClick={(e) => { e.preventDefault(); e.stopPropagation(); toggleMenu(e, card.id); }}
                          className="w-10 h-10 rounded-full flex items-center justify-center bg-white/5 hover:bg-white/20 transition-colors border border-white/10 relative z-30"
                        >
                          <span className="material-symbols-outlined text-xl text-white/50">more_horiz</span>
                        </button>
                        
                        {activeMenu === card.id && (
                          <div 
                            className="absolute top-12 right-0 w-48 glass-panel border-white/10 rounded-2xl overflow-hidden z-40 animate-in fade-in slide-in-from-top-2 duration-200"
                            onClick={(e) => e.stopPropagation()}
                          >
                            <div className="p-2 space-y-1">
                              <button 
                                onClick={(e) => { e.preventDefault(); e.stopPropagation(); setEditingRoomId(card.id); setEditTitle(card.title); setActiveMenu(null); }}
                                className="w-full flex items-center gap-3 px-4 py-2.5 rounded-xl hover:bg-white/10 text-white/70 hover:text-white transition-all text-left"
                              >
                                <span className="material-symbols-outlined text-sm">edit</span>
                                <span className="text-[10px] font-black uppercase tracking-widest">Rename</span>
                              </button>
                              <button 
                                onClick={(e) => { e.preventDefault(); e.stopPropagation(); router.push(`/student/quiz?node=${card.id}`); }}
                                className="w-full flex items-center gap-3 px-4 py-2.5 rounded-xl hover:bg-white/10 text-white/70 hover:text-white transition-all text-left"
                              >
                                <span className="material-symbols-outlined text-sm">quiz</span>
                                <span className="text-[10px] font-black uppercase tracking-widest">Take Assessment</span>
                              </button>
                              <div className="h-px bg-white/10 my-1 mx-2"></div>
                              <button 
                                onClick={(e) => { e.preventDefault(); e.stopPropagation(); handleDelete(card.id); }}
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
                        {editingRoomId === card.id ? (
                          <input 
                            autoFocus
                            className="bg-black/40 border border-primary/50 text-white rounded-lg px-2 py-1 w-full font-headline font-bold text-xl outline-none focus:ring-2 focus:ring-primary/50 relative z-30"
                            value={editTitle}
                            onChange={(e) => setEditTitle(e.target.value)}
                            onBlur={(e) => handleRenameSave(e, card.id)}
                            onKeyDown={(e) => handleRenameKeyDown(e, card.id)}
                            onClick={(e) => { e.preventDefault(); e.stopPropagation(); }}
                          />
                        ) : (
                          <h3 
                            onClick={(e) => e.stopPropagation()}
                            onDoubleClick={(e) => handleDoubleTap(e, card)}
                            className="font-headline font-bold text-white leading-tight group-hover:text-primary transition-colors tracking-tight text-xl cursor-text relative z-20"
                          >
                            {card.title}
                          </h3>
                        )}
                      </div>
                    </div>
                  </div>
                ))}
              </div>
              {/* Saved Multiresoclass Connections Section */}
              <div className="mt-24 mb-12">
                <h2 className="text-3xl font-headline font-extralight tracking-tighter text-white mb-3">
                  Saved <span className="text-primary font-bold">Multiresoclass Connections</span>
                </h2>
                <p className="text-on-surface-variant text-sm font-light tracking-wide opacity-60">Your persistent cross-class synthesized intelligence structures.</p>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-8 mb-20">
                {!isMounted ? (
                  <div className="col-span-full h-32 flex items-center justify-center">
                    <div className="w-8 h-8 border-2 border-primary/20 border-t-primary rounded-full animate-spin"></div>
                  </div>
                ) : savedMaps.length === 0 ? (
                  <div className="col-span-full glass-panel p-12 rounded-[2rem] border-white/5 text-center bg-white/2">
                    <span className="material-symbols-outlined text-white/20 text-4xl mb-4">account_tree</span>
                    <p className="text-xs font-black uppercase tracking-[0.2em] text-white/30">No cross-class maps synthesized yet.</p>
                  </div>
                ) : (
                  savedMaps.map((map: any) => (
                    <Link 
                      key={map.id}
                      href={`/student/resoclasses/combined-map?map_id=${map.id}`}
                      className="glass-panel glass-panel-hover p-8 rounded-3xl border-white/10 hover:border-primary/30 group relative overflow-hidden"
                    >
                      <div className="absolute top-0 right-0 p-4">
                        <span className="material-symbols-outlined text-primary/30 group-hover:text-primary transition-colors">hub</span>
                      </div>
                      <div className="flex flex-col gap-4">
                        <h4 className="text-lg font-bold text-white group-hover:text-primary transition-colors">{map.name}</h4>
                        <div className="flex flex-wrap gap-2">
                          {(map.classes || []).map((cName: string, idx: number) => (
                            <span key={idx} className="text-[9px] font-black uppercase tracking-widest px-2 py-1 bg-white/5 rounded-md text-white/40 border border-white/10">
                              {cName}
                            </span>
                          ))}
                        </div>
                        <div className="flex items-center justify-between mt-4">
                          <span className="text-[10px] font-bold text-white/30 uppercase tracking-widest">
                            {new Date(map.timestamp).toLocaleDateString()}
                          </span>
                          <span className="text-[10px] font-black text-primary uppercase tracking-widest opacity-0 group-hover:opacity-100 transition-opacity">Open Map →</span>
                        </div>
                      </div>
                    </Link>
                  ))
                )}
              </div>
            </div>
          </div>

          <Link href="/student/new-resoroom" className="fixed bottom-12 right-12 w-16 h-16 rounded-2xl bg-primary text-on-primary shadow-[0_0_30px_rgba(76,174,84,0.4)] hover:shadow-[0_0_50px_rgba(76,174,84,0.6)] flex items-center justify-center transition-all duration-300 z-50 group hover:scale-110 active:scale-95">
            <span className="material-symbols-outlined text-3xl group-hover:rotate-90 transition-transform">add</span>
          </Link>
        </main>
      </div>

    </div>
  );
}