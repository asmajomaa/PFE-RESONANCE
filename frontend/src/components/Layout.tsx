import React, { useState } from 'react';
import { Menu, Search, Sparkles, BookOpen, Settings, Plus, FileText } from 'lucide-react';

interface LayoutProps {
    children: React.ReactNode;
    sources: any[];
    selectedNode?: any;
    onNodeSelect: (id: number) => void;
    onUpload: () => void;
}

export default function Layout({ children, sources, selectedNode, onNodeSelect, onUpload }: LayoutProps) {
    const [isLeftOpen, setIsLeftOpen] = useState(true);
    const [isRightOpen, setIsRightOpen] = useState(true);

    return (
        <div className="flex h-screen bg-[#08090a] text-white/90 overflow-hidden font-sans">
            {/* LEFT SIDEBAR: Sources */}
            <div
                className={`bg-[#0c121a] border-r border-white/5 flex-shrink-0 transition-all duration-300 ${isLeftOpen ? 'w-64' : 'w-0 opacity-0 overflow-hidden'
                    }`}
            >
                <div className="p-4 border-b border-white/5 flex items-center justify-between">
                    <h2 className="font-semibold text-white/70 flex items-center gap-2 text-sm uppercase tracking-widest">
                        <BookOpen className="w-4 h-4 text-primary" /> Sources
                    </h2>
                </div>
                <div className="p-4 space-y-2 overflow-y-auto h-[calc(100vh-120px)] custom-scrollbar">
                    {sources.reduce((acc: any[], current) => {
                        if (!acc.find(item => item.label === current.label)) {
                            acc.push(current);
                        }
                        return acc;
                    }, []).map(source => (
                        <div
                            key={source.id}
                            onClick={() => onNodeSelect(source.id)}
                            className={`p-3 rounded-xl text-xs font-semibold border cursor-pointer transition-colors flex items-center gap-2 ${selectedNode?.id === source.id
                                ? 'bg-primary/10 text-primary border-primary/20 shadow-[0_0_15px_rgba(76,174,84,0.15)]'
                                : 'bg-white/5 text-white/55 border-transparent hover:bg-white/10 hover:border-white/10'
                                }`}
                        >
                            <FileText className="w-4 h-4 opacity-70" />
                            <span className="truncate">{source.label}</span>
                        </div>
                    ))}

                    <div
                        onClick={onUpload}
                        className="flex items-center justify-center p-4 border-2 border-dashed border-white/10 rounded-xl text-white/40 text-xs mt-4 hover:border-primary/40 hover:text-primary transition-colors cursor-pointer"
                    >
                        <Plus className="w-4 h-4 mr-2" /> Add Source
                    </div>
                </div>
            </div>

            {/* CENTER: Main Canvas (Resonance Field) */}
            <div className="flex-1 flex flex-col min-w-0 bg-[#08090a] relative">
                {/* Header */}
                <header className="h-16 border-b border-white/5 flex items-center justify-between px-6 bg-[#08090a] z-10">
                    <div className="flex items-center gap-4">
                        <button
                            onClick={() => setIsLeftOpen(!isLeftOpen)}
                            className="p-2 hover:bg-white/5 rounded-xl text-white/40 hover:text-white transition-all"
                        >
                            <Menu className="w-5 h-5" />
                        </button>
                        <h1 className="font-headline font-bold text-sm tracking-widest uppercase text-white/80">Resonance Workspace</h1>
                    </div>
                    <div className="flex items-center gap-2">
                        <button
                            onClick={() => setIsRightOpen(!isRightOpen)}
                            className={`flex items-center gap-2 px-4 py-2 rounded-xl text-xs font-bold uppercase tracking-widest transition-all ${isRightOpen ? 'bg-primary/15 border border-primary/30 text-primary' : 'bg-white/5 text-white/60 hover:bg-white/10 hover:text-white'
                                }`}
                        >
                            <Sparkles className="w-4 h-4" /> Insights
                        </button>
                    </div>
                </header>

                {/* Content Area */}
                <main className="flex-1 relative overflow-hidden bg-black/20">
                    {children}

                    {/* Floating Action / Chat Input */}
                    <div className="absolute bottom-6 left-1/2 transform -translate-x-1/2 w-full max-w-2xl px-4 z-20">
                        <div className="glass-panel rounded-2xl shadow-2xl border-white/10 p-2 flex items-center gap-2">
                            <div className="p-2 bg-primary/10 rounded-xl text-primary">
                                <Search className="w-5 h-5" />
                            </div>
                            <input
                                type="text"
                                placeholder="Ask about resonance across sources..."
                                className="flex-1 bg-transparent border-none outline-none text-white placeholder-white/20 text-xs py-2"
                            />
                        </div>
                    </div>
                </main>
            </div>

            {/* RIGHT SIDEBAR: Insights */}
            <div
                className={`bg-[#0c121a] border-l border-white/5 flex-shrink-0 transition-all duration-300 ${isRightOpen ? 'w-80' : 'w-0 opacity-0 overflow-hidden'
                    }`}
            >
                <div className="p-5 border-b border-white/5">
                    <h2 className="font-semibold text-white/70 flex items-center gap-2 text-sm uppercase tracking-widest">
                        <Sparkles className="w-4 h-4 text-primary" /> Insights
                    </h2>
                </div>

                <div className="p-5 space-y-5 overflow-y-auto h-[calc(100vh-64px)] custom-scrollbar">
                    {!selectedNode ? (
                        <div className="h-full flex flex-col items-center justify-center text-center p-8 text-white/20 italic">
                            <Sparkles className="w-12 h-12 mb-4 opacity-10" />
                            <p className="text-xs font-bold uppercase tracking-widest leading-relaxed">Select a node in the Resonance Field to reveal its cognitive profile.</p>
                        </div>
                    ) : (
                        <>
                            {/* Summary Section */}
                            <div className="p-4 bg-white/5 rounded-2xl border border-white/10 shadow-lg">
                                <div className="text-[9px] font-black text-white/30 uppercase tracking-widest mb-2">Cognitive Summary</div>
                                <p className="text-xs text-white/80 leading-relaxed font-medium">
                                    {selectedNode.summary || "Generating summary based on resonance patterns..."}
                                </p>
                            </div>

                            {/* Frequency Bands */}
                            {selectedNode.analysis && (
                                <div className="p-4 bg-primary/5 rounded-2xl border border-primary/20 shadow-inner">
                                    <div className="text-[9px] font-black text-primary uppercase tracking-widest mb-3">Frequency Spectrum</div>
                                    <div className="space-y-3">
                                        {Object.entries(selectedNode.analysis.band_energies || {}).map(([band, value]: [string, any]) => (
                                            <div key={band} className="space-y-1">
                                                <div className="flex justify-between text-[9px] font-bold">
                                                    <span className="capitalize text-white/60">{band}</span>
                                                    <span className="text-primary">{Math.round(value * 100)}%</span>
                                                </div>
                                                <div className="h-1.5 w-full bg-white/5 rounded-full overflow-hidden border border-white/5">
                                                    <div
                                                        className="h-full bg-primary transition-all duration-1000"
                                                        style={{ width: `${value * 100}%` }}
                                                    />
                                                </div>
                                            </div>
                                        ))}
                                    </div>
                                    <div className="mt-4 pt-3 border-t border-white/5 flex justify-between items-center text-xs">
                                        <span className="text-white/40 italic uppercase font-semibold text-[8px]">Dominant Mode</span>
                                        <span className="px-2 py-0.5 bg-primary text-on-primary rounded-md text-[9px] uppercase font-bold tracking-widest">
                                            {selectedNode.analysis.primary_type || "N/A"}
                                        </span>
                                    </div>
                                </div>
                            )}

                            {/* Difficulty Metric */}
                            <div className="p-4 bg-white/5 rounded-2xl border border-white/10 shadow-lg flex items-center justify-between">
                                <div className="text-[9px] font-black text-white/30 uppercase tracking-widest">Cognitive Load</div>
                                <div className="flex items-center gap-1.5">
                                    <div className={`w-3 h-3 rounded-full ${(selectedNode.analysis?.estimated_difficulty || 0) > 0.7 ? 'bg-rose-500 animate-pulse' :
                                        (selectedNode.analysis?.estimated_difficulty || 0) > 0.4 ? 'bg-amber-500' : 'bg-emerald-500'
                                        }`} />
                                    <span className="text-xs font-black text-white/80">
                                        {selectedNode.analysis?.estimated_difficulty ? (selectedNode.analysis.estimated_difficulty * 10).toFixed(1) : "?.?"}
                                    </span>
                                </div>
                            </div>
                        </>
                    )}
                </div>
            </div>
        </div>
    );
}
