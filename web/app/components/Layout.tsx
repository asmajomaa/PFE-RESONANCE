
"use client";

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
        <div className="flex h-screen bg-gray-50 text-gray-900 overflow-hidden font-sans">
            {/* LEFT SIDEBAR: Sources */}
            <div
                className={`bg-white border-r border-gray-200 flex-shrink-0 transition-all duration-300 ${isLeftOpen ? 'w-64' : 'w-0 opacity-0 overflow-hidden'
                    }`}
            >
                <div className="p-4 border-b border-gray-100 flex items-center justify-between">
                    <h2 className="font-semibold text-gray-700 flex items-center gap-2">
                        <BookOpen className="w-4 h-4" /> Sources
                    </h2>
                </div>
                <div className="p-4 space-y-2 overflow-y-auto h-[calc(100vh-120px)]">
                    {sources.reduce((acc: any[], current) => {
                        if (!acc.find(item => item.label === current.label)) {
                            acc.push(current);
                        }
                        return acc;
                    }, []).map(source => (
                        <div
                            key={source.id}
                            onClick={() => onNodeSelect(source.id)}
                            className={`p-3 rounded-lg text-sm font-medium border cursor-pointer transition-colors flex items-center gap-2 ${selectedNode?.id === source.id
                                ? 'bg-indigo-50 text-indigo-700 border-indigo-100 shadow-sm'
                                : 'bg-white text-gray-600 border-gray-200 hover:bg-gray-50'
                                }`}
                        >
                            <FileText className="w-4 h-4 opacity-70" />
                            <span className="truncate">{source.label}</span>
                        </div>
                    ))}

                    <div
                        onClick={onUpload}
                        className="flex items-center justify-center p-4 border-2 border-dashed border-gray-200 rounded-lg text-gray-400 text-sm mt-4 hover:border-gray-300 hover:text-gray-500 transition-colors cursor-pointer"
                    >
                        <Plus className="w-4 h-4 mr-2" /> Add Source
                    </div>
                </div>
            </div>

            {/* CENTER: Main Canvas (Resonance Field) */}
            <div className="flex-1 flex flex-col min-w-0 bg-white relative">
                {/* Header */}
                <header className="h-14 border-b border-gray-100 flex items-center justify-between px-4 bg-white z-10">
                    <div className="flex items-center gap-4">
                        <button
                            onClick={() => setIsLeftOpen(!isLeftOpen)}
                            className="p-2 hover:bg-gray-100 rounded-md text-gray-500"
                        >
                            <Menu className="w-5 h-5" />
                        </button>
                        <h1 className="font-medium text-lg text-gray-800">Resonance Workspace</h1>
                    </div>
                    <div className="flex items-center gap-2">
                        <button
                            onClick={() => setIsRightOpen(!isRightOpen)}
                            className={`flex items-center gap-2 px-3 py-1.5 rounded-full text-sm font-medium transition-colors ${isRightOpen ? 'bg-indigo-100 text-indigo-700' : 'bg-gray-100 text-gray-600 hover:bg-gray-200'
                                }`}
                        >
                            <Sparkles className="w-4 h-4" /> Insights
                        </button>
                        <button className="p-2 hover:bg-gray-100 rounded-full text-gray-400 ml-2">
                            <div className="w-8 h-8 bg-indigo-600 rounded-full flex items-center justify-center text-white text-xs font-bold ring-2 ring-indigo-100 italic">RE</div>
                        </button>
                    </div>
                </header>

                {/* Content Area */}
                <main className="flex-1 relative overflow-hidden bg-gray-50/50">
                    {children}

                    {/* Floating Action / Chat Input */}
                    <div className="absolute bottom-6 left-1/2 transform -translate-x-1/2 w-full max-w-2xl px-4">
                        <div className="bg-white/80 backdrop-blur-md rounded-2xl shadow-xl border border-gray-100 p-2 flex items-center gap-2 ring-1 ring-black/5">
                            <div className="p-2 bg-indigo-50 rounded-full text-indigo-600">
                                <Search className="w-5 h-5" />
                            </div>
                            <input
                                type="text"
                                placeholder="Ask about resonance across sources..."
                                className="flex-1 bg-transparent border-none outline-none text-gray-700 placeholder-gray-400 text-sm py-2"
                            />
                        </div>
                    </div>
                </main>
            </div>

            {/* RIGHT SIDEBAR: Insights */}
            <div
                className={`bg-white border-l border-gray-200 flex-shrink-0 transition-all duration-300 ${isRightOpen ? 'w-80' : 'w-0 opacity-0 overflow-hidden'
                    }`}
            >
                <div className="p-5 border-b border-gray-100">
                    <h2 className="font-semibold text-gray-800 flex items-center gap-2">
                        <Sparkles className="w-4 h-4 text-indigo-500" /> Resonance Insights
                    </h2>
                </div>

                <div className="p-4 space-y-4 overflow-y-auto h-[calc(100vh-64px)]">
                    {!selectedNode ? (
                        <div className="h-full flex flex-col items-center justify-center text-center p-8 text-gray-400 italic">
                            <Sparkles className="w-12 h-12 mb-4 opacity-20" />
                            <p className="text-sm">Select a node in the Resonance Field to reveal its cognitive profile.</p>
                        </div>
                    ) : (
                        <>
                            {/* Summary Section */}
                            <div className="p-4 bg-white rounded-xl border border-gray-100 shadow-sm">
                                <div className="text-[10px] font-bold text-gray-400 uppercase tracking-widest mb-2">Cognitive Summary</div>
                                <p className="text-sm text-gray-700 leading-relaxed">
                                    {selectedNode.summary || "Generating summary based on resonance patterns..."}
                                </p>
                            </div>

                            {/* Frequency Bands */}
                            {selectedNode.analysis && (
                                <div className="p-4 bg-indigo-50/50 rounded-xl border border-indigo-100">
                                    <div className="text-[10px] font-bold text-indigo-500 uppercase tracking-widest mb-3">Frequency Spectrum</div>
                                    <div className="space-y-3">
                                        {Object.entries(selectedNode.analysis.band_energies || {}).map(([band, value]: [string, any]) => (
                                            <div key={band} className="space-y-1">
                                                <div className="flex justify-between text-[10px] font-medium">
                                                    <span className="capitalize text-gray-600">{band}</span>
                                                    <span className="text-indigo-600">{Math.round(value * 100)}%</span>
                                                </div>
                                                <div className="h-1.5 w-full bg-indigo-100 rounded-full overflow-hidden">
                                                    <div
                                                        className="h-full bg-indigo-500 transition-all duration-1000"
                                                        style={{ width: `${value * 100}%` }}
                                                    />
                                                </div>
                                            </div>
                                        ))}
                                    </div>
                                    <div className="mt-4 pt-3 border-t border-indigo-100 flex justify-between items-center text-xs">
                                        <span className="text-gray-500 italic uppercase font-semibold text-[9px]">Dominant Mode</span>
                                        <span className="px-2 py-0.5 bg-indigo-600 text-white rounded-full text-[10px] uppercase font-bold tracking-tighter shadow-sm">
                                            {selectedNode.analysis.primary_type || "N/A"}
                                        </span>
                                    </div>
                                </div>
                            )}

                            {/* Difficulty Metric */}
                            <div className="p-4 bg-white rounded-xl border border-gray-100 shadow-sm flex items-center justify-between">
                                <div className="text-[10px] font-bold text-gray-400 uppercase tracking-widest">Cognitive Load</div>
                                <div className="flex items-center gap-1.5">
                                    <div className={`w-3 h-3 rounded-full ${(selectedNode.analysis?.estimated_difficulty || 0) > 0.7 ? 'bg-rose-500' :
                                        (selectedNode.analysis?.estimated_difficulty || 0) > 0.4 ? 'bg-amber-500' : 'bg-emerald-500'
                                        }`} />
                                    <span className="text-sm font-bold text-gray-700">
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
