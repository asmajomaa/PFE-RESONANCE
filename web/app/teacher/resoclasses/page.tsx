"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter, usePathname } from "next/navigation";
import UserDropdown from "../../components/UserDropdown";
import ProtectedRoute from "../../components/Auth/ProtectedRoute";
import TeacherSidebar from "../../components/TeacherSidebar";

interface Resoclass {
  id: string | number;
  title: string;
  img: string;
  studentCount?: number;
  resonance?: string;
  status?: string;
}

const INITIAL_CLASSES: Resoclass[] = [
  { id: 1, title: "Neural Network Synapse Mapping", img: "https://lh3.googleusercontent.com/aida-public/AB6AXuDqIaOeAdkoyXd-MDn_Dv1sXs4g0Cn4wXkFR3d2fkkFPn4r08qY09xJ4cu9iaKcVxrmDXDmi74MGFyg3J2KO5Jv4SsgumffiWzH4bSWh-8fveoFzzhL0YEfoJ2Tkjm5Wm-KJTjyP6afoEBoiUvNH1zxvJ83003YWw7vrpIrI3-gGqAAVWkOahVah2i5Le40C36vBhl2_VTSKR58mGt9Of7CMQ1AKZ87y15En-BVAQ7ZwtF7pzCUNK6ldXQchAs6Iou8FAN0PoitHVYw", resonance: "88" },
  { id: 2, title: "Quantum Entanglement Study", img: "https://lh3.googleusercontent.com/aida-public/AB6AXuAIN3uWbWkNPsYutCuT_QqeqVxkOZqeiLPEA99XKMDits09RFLF9dCVpn0FppTN5yNvSRcnwv1CKPWwTnSlBDmMmn8_ZUPv_nYWgA4zdyuJnR6orzajjwu7tYmTJb7Pn0lWYOmamp4z7Lvq8ZwyNauX4MPIeCE9okP-eRZOMrtRJXGd0E1UoYMut2fhBHKOakUKVc3MUYr0Nnwb2lQxiAhc4aD7AHt-XWaTf967Fe3GqWWQjTLZB4PTri0VlSkxphvVcfdWBX8CM014", resonance: "72" },
  { id: 3, title: "Biomedical Resonance Analytics", img: "https://lh3.googleusercontent.com/aida-public/AB6AXuAxP9vUOfpw-cL_YLjwsWdUdvda15tzIilAg0IGu-oozHoT8JrDasLUAB3tA8nL4UvsuLq8NvXUrYOa_7gJMIP-gbmmjJRnRczO7QD7TkU-dOEaoc7yyUUB9HrE_llDhhAULWIOPLQZPFh7wil7_mZDsaVKL1HTlkTcZWgBKNcCPlyVbYVHRT5fpc751GfrgQ3F3su4jS8S6i1wTDnqB4c4nQdA-aK0GtBxrF2qeKLzakgkySMs46uh8oCtzBwQnbFlVAxwDgUwLJWG", resonance: "94" }
];

export default function ResoclassesPage() {
  const [activeMenu, setActiveMenu] = useState<string | number | null>(null);
  const [resoclasses, setResoclasses] = useState<Resoclass[]>(INITIAL_CLASSES);
  const router = useRouter();

  useEffect(() => {
    const saved = localStorage.getItem('reso_classes');
    if (saved) {
      try {
        const customClasses = JSON.parse(saved);
        setResoclasses(customClasses);
      } catch (e) {
        console.error("Failed to parse saved classes");
        setResoclasses(INITIAL_CLASSES);
        localStorage.setItem('reso_classes', JSON.stringify(INITIAL_CLASSES));
      }
    } else {
      setResoclasses(INITIAL_CLASSES);
      localStorage.setItem('reso_classes', JSON.stringify(INITIAL_CLASSES));
    }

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
    if (!confirm('Delete this resoclass? This will remove it from all students\' dashboards.')) return;
    const updated = resoclasses.filter(c => c.id !== id);
    setResoclasses(updated);
    localStorage.setItem('reso_classes', JSON.stringify(updated));

    // FIX 4: Cascade cleanup — remove all published content for this class
    const keysToClean = [
      `reso_assets_${id}`,
      `reso_selected_${id}`,
      `reso_published_quiz_${id}`,
      `reso_published_exercise_${id}`,
      `graph_teacher_${id}`,
      `graph_teacher_published_${id}`,
    ];
    keysToClean.forEach(k => localStorage.removeItem(k));

    // Write a deletion marker so student sessions can detect the removal
    const deletions = JSON.parse(localStorage.getItem('reso_deleted_classes') || '[]');
    if (!deletions.includes(String(id))) {
      deletions.push(String(id));
      localStorage.setItem('reso_deleted_classes', JSON.stringify(deletions));
    }

    setActiveMenu(null);
  };

  return (
    <ProtectedRoute allowedRoles={['teacher']}>
      <div className="bg-surface text-on-surface selection:bg-primary/30 selection:text-primary min-h-screen">
        <div className="fixed inset-0 bg-fixed-image -z-20"></div>
        <div className="fixed inset-0 bg-[radial-gradient(circle_at_50%_50%,rgba(76,174,84,0.1),transparent_70%)] pointer-events-none -z-10 animate-pulse-slow"></div>

        <div className="flex min-h-screen">
          <TeacherSidebar />

          <main className="flex-1 flex flex-col min-w-0 min-h-screen relative">
            <header className="sticky top-0 w-full z-50 header-glass">
              <div className="flex items-center px-8 md:px-16 py-6 max-w-[1920px] mx-auto w-full justify-center">
                <div className="absolute right-8 md:right-16 flex items-center gap-4">
                  <UserDropdown />
                </div>
              </div>
            </header>

            <div className="flex-1 px-8 md:px-12 pt-16 pb-32">
              <div className="max-w-[1600px] mx-auto">
                <div className="mb-12">
                  <h1 className="text-5xl font-headline font-extralight tracking-tighter text-white mb-3">
                    Reso<span className="text-primary font-bold">classes</span>
                  </h1>
                  <p className="text-on-surface-variant text-lg font-light tracking-wide opacity-80">Explore and manage your synthesized intelligence clusters in the observatory.</p>
                </div>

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
                    <Link href="/teacher/new-resoclass">
                      <button className="glass-panel py-4 px-10 flex items-center gap-3 text-primary border border-primary/20 bg-primary/5 rounded-xl hover:bg-primary/10 hover:border-primary/40 transition-all duration-300 text-[11px] font-bold uppercase tracking-widest whitespace-nowrap">
                        <span className="material-symbols-outlined text-lg">group_add</span>
                        <span>create Resoclass</span>
                      </button>
                    </Link>
                  </div>
                </div>

                <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-2 xl:grid-cols-3 gap-10">
                  <Link href="/teacher/new-resoclass" className="glass-panel glass-panel-hover rounded-[2.5rem] group cursor-pointer flex flex-col items-center justify-center aspect-square border-dashed border-primary/30 bg-primary/[0.03]">
                    <div className="flex flex-col items-center gap-8">
                      <div className="w-24 h-24 rounded-3xl bg-primary/10 flex items-center justify-center group-hover:bg-primary/20 transition-all duration-300 shadow-[0_0_30px_rgba(76,174,84,0.15)]">
                        <span className="material-symbols-outlined text-5xl text-primary font-light">add</span>
                      </div>
                      <span className="text-[13px] font-bold uppercase tracking-[0.4em] text-primary">New Resoclass</span>
                    </div>
                  </Link>

                  {resoclasses.map((card) => (
                    <div 
                      key={card.id} 
                      onClick={() => router.push(`/teacher/resoclasses/${card.id}`)}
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
                                  onClick={(e) => { e.preventDefault(); e.stopPropagation(); router.push(`/teacher/resoclasses/${card.id}`); }}
                                  className="w-full flex items-center gap-3 px-4 py-2.5 rounded-xl hover:bg-white/10 text-white/70 hover:text-white transition-all text-left"
                                >
                                  <span className="material-symbols-outlined text-sm">visibility</span>
                                  <span className="text-[10px] font-black uppercase tracking-widest">View Master</span>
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
                            <span className="text-xs font-bold text-primary">{card.resonance}%</span>
                          </div>
                          <div className="h-1 w-full bg-white/5 rounded-full overflow-hidden mb-4 border border-white/5">
                            <div className="h-full bg-primary shadow-[0_0_10px_rgba(76,174,84,0.5)] transition-all duration-1000" style={{ width: `${card.resonance}%` }}></div>
                          </div>
                          <h3 className="font-headline font-bold text-white leading-tight group-hover:text-primary transition-colors tracking-tight text-xl">{card.title}</h3>
                        </div>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            </div>

            {/* Floating Action Button */}
            <Link href="/teacher/new-resoclass" className="fixed bottom-12 right-12 w-16 h-16 rounded-2xl bg-primary text-on-primary shadow-[0_0_30px_rgba(76,174,84,0.4)] hover:shadow-[0_0_50px_rgba(76,174,84,0.6)] flex items-center justify-center transition-all duration-300 z-50 group hover:scale-110 active:scale-95">
              <span className="material-symbols-outlined text-3xl group-hover:rotate-90 transition-transform">add</span>
            </Link>
          </main>
        </div>

       
      </div>
    </ProtectedRoute>
  );
}
