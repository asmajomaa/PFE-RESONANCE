"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import UserDropdown from "../../components/UserDropdown";

export default function ManagedClassesPage() {
  const [resoclasses, setResoclasses] = useState<any[]>([]);
  const [activeMenu, setActiveMenu] = useState<number | null>(null);

  useEffect(() => {
    // Load classes from localStorage
    const saved = localStorage.getItem('reso_classes');
    if (saved) {
      setResoclasses(JSON.parse(saved));
    } else {
      const initialClasses = [
        { id: 1, title: "Advanced Quantum Mechanics", img: "https://images.unsplash.com/photo-1635070041078-e363dbe005cb?auto=format&fit=crop&q=80&w=800" },
        { id: 2, title: "Neural Network Synthesis", img: "https://images.unsplash.com/photo-1677442136019-21780ecad995?auto=format&fit=crop&q=80&w=800" }
      ];
      setResoclasses(initialClasses);
      localStorage.setItem('reso_classes', JSON.stringify(initialClasses));
    }

    const handleClickOutside = (e: MouseEvent) => {
      const target = e.target as HTMLElement;
      if (!target.closest('.context-menu-container')) {
        setActiveMenu(null);
      }
    };
    document.addEventListener('mousedown', handleClickOutside);

    // Parallax effect
    const bg = document.querySelector('.bg-fixed-image') as HTMLElement;
    const handleMouseMove = (e: MouseEvent) => {
      const moveX = (e.clientX - window.innerWidth / 2) * 0.003;
      const moveY = (e.clientY - window.innerHeight / 2) * 0.003;
      if (bg) bg.style.transform = `translate(${moveX}px, ${moveY}px)`;
    };
    document.addEventListener('mousemove', handleMouseMove);
    return () => {
      document.removeEventListener('mousedown', handleClickOutside);
      document.removeEventListener('mousemove', handleMouseMove);
    };
  }, []);

  const toggleMenu = (e: React.MouseEvent, id: number) => {
    e.preventDefault();
    e.stopPropagation();
    setActiveMenu(activeMenu === id ? null : id);
  };

  const deleteClass = (id: number) => {
    if (!window.confirm("Are you sure you want to destroy this ResoClass? This action is irreversible.")) return;
    const updated = resoclasses.filter(c => c.id !== id);
    setResoclasses(updated);
    localStorage.setItem('reso_classes', JSON.stringify(updated));
    setActiveMenu(null);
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
              <Link className="flex items-center gap-3 px-4 py-3 rounded-xl transition-all duration-200 text-on-surface/60 hover:text-white hover:bg-white/5" href="/teacher">
                <span className="material-symbols-outlined text-[20px]">dashboard</span>
                <span className="text-xs font-bold uppercase tracking-widest">Command Center</span>
              </Link>
              <Link className="flex items-center gap-3 px-4 py-3 text-primary bg-primary/10 rounded-xl transition-all duration-200 border border-primary/20" href="/teacher/resoclasses">
                <span className="material-symbols-outlined text-[20px]">school</span>
                <span className="text-xs font-bold uppercase tracking-widest">Managed Classes</span>
              </Link>
              <Link className="flex items-center gap-3 px-4 py-3 text-on-surface/60 hover:text-white hover:bg-white/5 rounded-xl transition-all duration-200" href="/teacher/upload">
                <span className="material-symbols-outlined text-[20px]">upload_file</span>
                <span className="text-xs font-bold uppercase tracking-widest">Upload Materials</span>
              </Link>
              <Link className="flex items-center gap-3 px-4 py-3 text-on-surface/60 hover:text-white hover:bg-white/5 rounded-xl transition-all duration-200" href="/teacher/statistics">
                <span className="material-symbols-outlined text-[20px]">monitoring</span>
                <span className="text-xs font-bold uppercase tracking-widest">Analytics</span>
              </Link>
              <Link className="flex items-center gap-3 px-4 py-3 rounded-xl transition-all duration-200 text-on-surface/60 hover:text-white hover:bg-white/5" href="/teacher/neural-map">
                <span className="material-symbols-outlined text-[20px]">hub</span>
                <span className="text-xs font-bold uppercase tracking-widest">Neural Maps</span>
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
                  <span className="text-[9px] text-primary font-bold uppercase tracking-widest opacity-70">Faculty Moderator</span>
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
          <div className="flex-1 px-8 md:px-12 pt-16 pb-32 overflow-y-auto custom-scrollbar">
            <div className="max-w-[1600px] mx-auto">
              <div className="flex flex-col md:flex-row md:items-end justify-between mb-16 gap-8">
                <div>
                  <h1 className="text-6xl font-headline font-extralight tracking-tighter text-white mb-4">
                    Managed <span className="text-primary font-bold">Resoclasses</span>
                  </h1>
                  <p className="text-on-surface-variant text-lg font-light tracking-wide max-w-2xl opacity-80">
                    Oversee synthetic intelligence clusters and monitor knowledge distribution across your academic network.
                  </p>
                </div>
                
                <Link href="/teacher/new-resoclass" className="group relative bg-primary/10 hover:bg-primary/20 border border-primary/20 rounded-2xl px-10 py-5 transition-all duration-300 hover:-translate-y-1 shadow-lg shadow-primary/5">
                   <div className="flex items-center gap-4">
                      <span className="material-symbols-outlined text-primary text-2xl group-hover:rotate-90 transition-transform duration-500">add_circle</span>
                      <div className="flex flex-col">
                         <span className="text-[10px] font-black text-primary uppercase tracking-[0.3em] mb-0.5">Initialize</span>
                         <span className="text-xs font-bold text-white uppercase tracking-widest">New Resoclass</span>
                      </div>
                   </div>
                </Link>
              </div>

              {/* Grid System */}
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-8">
                {resoclasses.map((item) => (
                  <div key={item.id} className="group relative animate-in fade-in slide-in-from-bottom-4 duration-500">
                    <div className="glass-panel h-full rounded-[2.5rem] border-white/5 overflow-hidden transition-all duration-500 group-hover:border-primary/30 group-hover:-translate-y-2 group-hover:shadow-[0_20px_50px_-20px_rgba(76,174,84,0.3)] bg-black/40 context-menu-container">
                      {/* Card Media */}
                      <div className="h-56 w-full relative overflow-hidden">
                        <img className="w-full h-full object-cover grayscale opacity-40 group-hover:grayscale-0 group-hover:opacity-100 group-hover:scale-110 transition-all duration-700 ease-out" src={item.img} alt={item.title}/>
                        <div className="absolute inset-0 bg-gradient-to-t from-black via-black/20 to-transparent opacity-60 group-hover:opacity-20 transition-opacity"></div>
                         <div className="absolute top-6 right-6 z-50">
                            <button 
                              onClick={(e) => toggleMenu(e, item.id)}
                              className={`size-10 rounded-xl backdrop-blur-md border border-white/10 flex items-center justify-center transition-all group/btn ${activeMenu === item.id ? 'bg-primary border-primary shadow-[0_0_15px_rgba(76,174,84,0.4)]' : 'bg-black/40 hover:bg-white/10'}`}
                            >
                              <span className="material-symbols-outlined text-white text-xl group-hover/btn:scale-110 transition-transform">more_vert</span>
                            </button>
                         </div>
 
                         {/* Menu Overlay */}
                         {activeMenu === item.id && (
                           <div className="absolute top-20 right-6 w-48 glass-panel border border-white/10 rounded-2xl overflow-hidden z-[100] shadow-2xl animate-in fade-in zoom-in-95 duration-200 pointer-events-auto bg-black/60 backdrop-blur-2xl">
                             <div className="p-2 space-y-1">
                               <button className="w-full flex items-center gap-3 px-4 py-3 rounded-xl hover:bg-white/5 text-white/60 hover:text-white transition-all text-left">
                                 <span className="material-symbols-outlined text-sm">edit</span>
                                 <span className="text-[10px] font-black uppercase tracking-widest">Edit Node</span>
                               </button>
                               <button className="w-full flex items-center gap-3 px-4 py-3 rounded-xl hover:bg-white/5 text-white/60 hover:text-white transition-all text-left">
                                 <span className="material-symbols-outlined text-sm">add</span>
                                 <span className="text-[10px] font-black uppercase tracking-widest">Add Node</span>
                               </button>
                               <div className="h-px bg-white/5 my-1 mx-2"></div>
                               <button 
                                 onClick={() => deleteClass(item.id)}
                                 className="w-full flex items-center gap-3 px-4 py-3 rounded-xl hover:bg-red-500/10 text-red-400/60 hover:text-red-400 transition-all text-left"
                               >
                                 <span className="material-symbols-outlined text-sm">delete</span>
                                 <span className="text-[10px] font-black uppercase tracking-widest">Destroy</span>
                               </button>
                             </div>
                           </div>
                         )}
                      </div>

                      {/* Card Content */}
                      <div className="p-10 relative">
                        <div className="flex items-center gap-3 mb-4">
                           <div className="w-2 h-2 rounded-full bg-primary shadow-[0_0_8px_#4CAE54] animate-pulse"></div>
                           <span className="text-[10px] font-black text-primary uppercase tracking-[0.3em]">Resoclass Online</span>
                        </div>
                        <h3 className="text-2xl font-headline font-bold text-white mb-8 group-hover:text-primary transition-colors line-clamp-2 leading-tight">
                          {item.title}
                        </h3>
                        
                        <div className="flex items-center justify-between mt-auto pt-6 border-t border-white/5">
                           <div className="flex flex-col">
                              <span className="text-[9px] font-black text-white/20 uppercase tracking-widest mb-1">Students</span>
                              <span className="text-xs font-bold text-white">42 Active</span>
                           </div>
                           <Link href={`/teacher/statistics`} className="size-12 rounded-2xl bg-white/5 flex items-center justify-center border border-white/10 group-hover:bg-primary transition-all duration-500 group/btn">
                             <span className="material-symbols-outlined text-white/40 group-hover:text-white group-hover:scale-125 transition-all">monitoring</span>
                           </Link>
                        </div>
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </main>
      </div>

      {/* Global Status Bar */}
      <div className="fixed bottom-8 left-1/2 -translate-x-1/2 glass-panel border-white/10 px-10 py-3.5 rounded-2xl flex items-center gap-8 z-40 bg-black/40">
        <div className="flex items-center gap-3">
          <div className="w-2.5 h-2.5 rounded-full bg-primary shadow-[0_0_10px_#4CAE54] animate-pulse"></div>
          <span className="text-[11px] uppercase tracking-[0.25em] font-black text-primary">Engine Online</span>
        </div>
        <div className="h-5 w-px bg-white/10"></div>
        <div className="flex items-center gap-6">
          <span className="text-[10px] uppercase tracking-[0.15em] text-white/50 font-bold">Connections: 1,422</span>
          <span className="text-[10px] uppercase tracking-[0.15em] text-white/50 font-bold">Sync: 99.8%</span>
        </div>
      </div>
    </div>
  );
}
