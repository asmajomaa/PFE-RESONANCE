import React, { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import UserDropdown from "@/components/UserDropdown";
import StudentSidebar from "@/components/StudentSidebar";

interface Resoclass {
  id: string | number;
  title: string;
  img: string;
}

const INITIAL_CLASSES: Resoclass[] = [
  { id: 1, title: "Neural Network Synapse Mapping", img: "https://lh3.googleusercontent.com/aida-public/AB6AXuDqIaOeAdkoyXd-MDn_Dv1sXs4g0Cn4wXkFR3d2fkkFPn4r08qY09xJ4cu9iaKcVxrmDXDmi74MGFyg3J2KO5Jv4SsgumffiWzH4bSWh-8fveoFzzhL0YEfoJ2Tkjm5Wm-KJTjyP6afoEBoiUvNH1zxvJ83003YWw7vrpIrI3-gGqAAVWkOahVah2i5Le40C36vBhl2_VTSKR58mGt9Of7CMQ1AKZ87y15En-BVAQ7ZwtF7pzCUNK6ldXQchAs6Iou8FAN0PoitHVYw" },
  { id: 2, title: "Quantum Entanglement Study", img: "https://lh3.googleusercontent.com/aida-public/AB6AXuAIN3uWbWkNPsYutCuT_QqeqVxkOZqeiLPEA99XKMDits09RFLF9dCVpn0FppTN5yNvSRcnwv1CKPWwTnSlBDmMmn8_ZUPv_nYWgA4zdyuJnR6orzajjwu7tYmTJb7Pn0lWYOmamp4z7Lvq8ZwyNauX4MPIeCE9okP-eRZOMrtRJXGd0E1UoYMut2fhBHKOakUKVc3MUYr0Nnwb2lQxiAhc4aD7AHt-XWaTf967Fe3GqWWQjTLZB4PTri0VlSkxphvVcfdWBX8CM014" },
  { id: 3, title: "Biomedical Resonance Analytics", img: "https://lh3.googleusercontent.com/aida-public/AB6AXuAxP9vUOfpw-cL_YLjwsWdUdvda15tzIilAg0IGu-oozHoT8JrDasLUAB3tA8nL4UvsuLq8NvXUrYOa_7gJMIP-gbmmjJRnRczO7QD7TkU-dOEaoc7yyUUB9HrE_llDhhAULWIOPLQZPFh7wil7_mZDsaVKL1HTlkTcZWgBKNcCPlyVbYVHRT5fpc751GfrgQ3F3su4jS8S6i1wTDnqB4c4nQdA-aK0GtBxrF2qeKLzakgkySMs46uh8oCtzBwQnbFlVAxwDgUwLJWG" }
];

export default function ResoclassesList() {
  const navigate = useNavigate();
  const [activeMenu, setActiveMenu] = useState<string | number | null>(null);
  const [resoclasses, setResoclasses] = useState<Resoclass[]>(INITIAL_CLASSES);
  const [selectedIds, setSelectedIds] = useState<(string | number)[]>([]);

  useEffect(() => {
    const savedJoined = localStorage.getItem('student_joined_classes');
    if (savedJoined) {
      try {
        let joined = JSON.parse(savedJoined);

        const deletedIds = JSON.parse(localStorage.getItem('reso_deleted_classes') || '[]');
        const masterClasses = JSON.parse(localStorage.getItem('reso_classes') || '[]');
        const masterIds = new Set(masterClasses.map((c: any) => String(c.id)));

        const beforeCount = joined.length;
        joined = joined.filter((c: any) => {
          const cid = String(c.id);
          if (deletedIds.includes(cid)) return false;
          if (masterIds.size > 0 && !masterIds.has(cid)) return false;
          return true;
        });

        if (joined.length !== beforeCount) {
          localStorage.setItem('student_joined_classes', JSON.stringify(joined));
          const removedIds = JSON.parse(savedJoined)
            .filter((c: any) => !joined.find((j: any) => String(j.id) === String(c.id)))
            .map((c: any) => String(c.id));
          removedIds.forEach((rid: string) => {
            localStorage.removeItem(`graph_teacher_published_${rid}`);
          });
        }

        setResoclasses(joined);
      } catch (e) {
        console.error("Failed to parse joined classes");
        setResoclasses(INITIAL_CLASSES);
        localStorage.setItem('student_joined_classes', JSON.stringify(INITIAL_CLASSES));
      }
    } else {
      setResoclasses(INITIAL_CLASSES);
      localStorage.setItem('student_joined_classes', JSON.stringify(INITIAL_CLASSES));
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

  const toggleSelect = (e: React.MouseEvent, id: string | number) => {
    e.preventDefault();
    e.stopPropagation();
    setSelectedIds(prev => 
      prev.includes(id) ? prev.filter(selected => selected !== id) : [...prev, id]
    );
  };

  const toggleMenu = (e: React.MouseEvent, id: string | number) => {
    e.preventDefault();
    e.stopPropagation();
    setActiveMenu(activeMenu === id ? null : id);
  };

  const handleUnjoin = (e: React.MouseEvent, id: string | number) => {
    e.preventDefault();
    e.stopPropagation();
    const updated = resoclasses.filter(c => c.id !== id);
    setResoclasses(updated);
    localStorage.setItem('student_joined_classes', JSON.stringify(updated));
    setActiveMenu(null);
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
                <Link to="/student/neural-map#saved" className="w-10 h-10 rounded-xl bg-white/5 border border-white/10 flex items-center justify-center text-white/40 hover:text-primary hover:border-primary/40 hover:bg-primary/5 transition-all group" title="Saved Connections">
                  <span className="material-symbols-outlined text-[20px] group-hover:animate-pulse">inventory_2</span>
                </Link>
                <UserDropdown />
              </div>
            </div>
          </header>

          <div className="flex-1 px-8 md:px-12 pt-16 pb-32">
            <div className="max-w-[1600px] mx-auto">
              <div className="mb-12">
                <h1 className="text-5xl font-headline tracking-tighter text-white mb-3 font-bold">
                  Reso<span className="text-primary">classes</span>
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
                  <Link to="/student/join-resoclass">
                    <button className="glass-panel py-4 px-10 flex items-center gap-3 text-primary border border-primary/20 bg-primary/5 rounded-xl hover:bg-primary/10 hover:border-primary/40 transition-all duration-300 text-[11px] font-bold uppercase tracking-widest whitespace-nowrap">
                      <span className="material-symbols-outlined text-lg">group_add</span>
                      <span>Join Resoclass</span>
                    </button>
                  </Link>
                </div>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-2 xl:grid-cols-3 gap-10">
                {resoclasses.map((card) => (
                  <div 
                    key={card.id} 
                    onClick={() => navigate(`/student/resoclasses/${card.id}`)}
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
                      <div className="flex justify-between items-start mb-auto relative">
                        <button 
                          onClick={(e) => toggleSelect(e, card.id)}
                          className={`w-8 h-8 rounded-full border-2 flex items-center justify-center transition-all z-30 ${selectedIds.includes(card.id) ? 'bg-primary border-primary shadow-[0_0_15px_rgba(76,174,84,0.5)]' : 'bg-black/20 border-white/20 hover:border-white/50'}`}
                        >
                          {selectedIds.includes(card.id) && <span className="material-symbols-outlined text-[16px] text-black font-bold">check</span>}
                        </button>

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
                                onClick={(e) => { e.preventDefault(); e.stopPropagation(); navigate(`/student/resoclasses/${card.id}`); }}
                                className="w-full flex items-center gap-3 px-4 py-2.5 rounded-xl hover:bg-white/10 text-white/70 hover:text-white transition-all text-left"
                              >
                                <span className="material-symbols-outlined text-sm">visibility</span>
                                <span className="text-[10px] font-black uppercase tracking-widest">View Details</span>
                              </button>
                              <div className="h-px bg-white/10 my-1 mx-2"></div>
                              <button 
                                onClick={(e) => { e.preventDefault(); e.stopPropagation(); handleUnjoin(e, card.id); }}
                                className="w-full flex items-center gap-3 px-4 py-2.5 rounded-xl hover:bg-orange-500/20 text-orange-400 transition-all text-left"
                              >
                                <span className="material-symbols-outlined text-sm">exit_to_app</span>
                                <span className="text-[10px] font-black uppercase tracking-widest">Unjoin</span>
                              </button>
                            </div>
                          </div>
                        )}
                      </div>
                      <div className="mt-auto">
                        <h3 className="font-headline font-bold text-white leading-tight group-hover:text-primary transition-colors tracking-tight text-xl">{card.title}</h3>
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </div>

          {selectedIds.length > 1 && (
            <div className="fixed bottom-32 left-1/2 -translate-x-1/2 z-50 animate-in slide-in-from-bottom-8 duration-500">
              <button 
                onClick={() => navigate(`/student/resoclasses/combined-map?ids=${selectedIds.join(',')}`)}
                className="px-10 py-5 bg-primary text-on-primary rounded-2xl font-black uppercase tracking-[0.2em] shadow-[0_0_40px_rgba(76,174,84,0.5)] hover:scale-105 active:scale-95 transition-all neo-button-glow flex items-center gap-4"
              >
                <span className="material-symbols-outlined text-2xl animate-pulse">hub</span>
                Generate Combined Map ({selectedIds.length})
              </button>
            </div>
          )}

          <Link to="/student/new-resoroom" className="fixed bottom-12 right-12 w-16 h-16 rounded-2xl bg-primary text-on-primary shadow-[0_0_30px_rgba(76,174,84,0.4)] hover:shadow-[0_0_50px_rgba(76,174,84,0.6)] flex items-center justify-center transition-all duration-300 z-50 group hover:scale-110 active:scale-95">
            <span className="material-symbols-outlined text-3xl group-hover:rotate-90 transition-transform">add</span>
          </Link>
        </main>
      </div>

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
