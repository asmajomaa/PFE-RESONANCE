import os

path = r"c:\Users\ROG\OneDrive\resonance_engin\resonance_engin\web\app\student\page.tsx"

with open(path, 'r', encoding='utf-8') as f:
    lines = f.readlines()

new_content = """
              {/* Saved Neural Maps Section */}
              <div className="mt-24 mb-12">
                <h2 className="text-3xl font-headline font-extralight tracking-tighter text-white mb-3">
                  Saved <span className="text-primary font-bold">Neural Maps</span>
                </h2>
                <p className="text-on-surface-variant text-sm font-light tracking-wide opacity-60">Your persistent cross-class synthesized intelligence structures.</p>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-8 mb-20">
                {(() => {
                  if (typeof window === 'undefined') return null;
                  const savedMaps = [];
                  for (let i = 0; i < localStorage.length; i++) {
                    const key = localStorage.key(i);
                    if (key?.startsWith('student_saved_map_')) {
                      try {
                        savedMaps.push(JSON.parse(localStorage.getItem(key) || '{}'));
                      } catch (e) {}
                    }
                  }
                  
                  if (savedMaps.length === 0) {
                    return (
                      <div className="col-span-full glass-panel p-12 rounded-[2rem] border-white/5 text-center bg-white/2">
                        <span className="material-symbols-outlined text-white/20 text-4xl mb-4">account_tree</span>
                        <p className="text-xs font-black uppercase tracking-[0.2em] text-white/30">No cross-class maps synthesized yet.</p>
                      </div>
                    );
                  }

                  return savedMaps.sort((a,b) => b.timestamp - a.timestamp).map((map: any) => (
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
                          {map.classes.map((cName: string, idx: number) => (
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
                  ));
                })()}
              </div>
"""

# Original rooms grid code
resorooms_grid = """              <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-2 xl:grid-cols-3 gap-10">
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
                            style={{ width: f'{ (card.mastery || 0) * 100 }%' }}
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
              </div>"""

full_content = "".join(lines)
# Find the end of the previous section
anchor = '<p className="text-on-surface-variant text-lg font-light tracking-wide opacity-80">Explore and manage your synthesized intelligence clusters in the observatory.</p>\n              </div>\n\n              {/* Grid - EXACT FRONTEND DESIGN */}\n'
if anchor in full_content:
    parts = full_content.split(anchor)
    # Restore grid and add new section
    final_content = parts[0] + anchor + resorooms_grid + new_content + parts[1].split('</div>', 1)[1]
    
    with open(path, 'w', encoding='utf-8') as f:
        f.write(final_content)
    print("Successfully restored grid and added Saved Neural Maps section.")
else:
    print("Could not find anchor.")
