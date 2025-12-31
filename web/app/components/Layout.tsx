
"use client";

import React, { useState } from 'react';
import { Menu, Search, Sparkles, BookOpen, Settings } from 'lucide-react';

export default function Layout({ children }: { children: React.ReactNode }) {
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
                <div className="p-4 space-y-2">
                    {/* Placeholder Sources */}
                    <div className="p-3 bg-blue-50 text-blue-700 rounded-lg text-sm font-medium border border-blue-100 cursor-pointer">
                        📄 Machine Learning 101
                    </div>
                    <div className="p-3 bg-white text-gray-600 rounded-lg text-sm font-medium border border-gray-200 hover:bg-gray-50 cursor-pointer">
                        📝 Linear Regression Ex...
                    </div>
                    <div className="flex items-center justify-center p-4 border-2 border-dashed border-gray-200 rounded-lg text-gray-400 text-sm mt-4 hover:border-gray-300 hover:text-gray-500 transition-colors cursor-pointer">
                        + Add Source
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
                        <h1 className="font-medium text-lg text-gray-800">Untitled Notebook</h1>
                    </div>
                    <div className="flex items-center gap-2">
                        <button
                            onClick={() => setIsRightOpen(!isRightOpen)}
                            className="flex items-center gap-2 px-3 py-1.5 bg-indigo-50 text-indigo-600 rounded-full text-sm font-medium hover:bg-indigo-100 transition-colors"
                        >
                            <Sparkles className="w-4 h-4" /> Insights
                        </button>
                        <button className="p-2 hover:bg-gray-100 rounded-full text-gray-400">
                            <div className="w-8 h-8 bg-purple-600 rounded-full flex items-center justify-center text-white text-xs font-bold">RE</div>
                        </button>
                    </div>
                </header>

                {/* Content Area */}
                <main className="flex-1 relative overflow-hidden bg-gray-50/50">
                    {children}

                    {/* Floating Action / Chat Input */}
                    <div className="absolute bottom-6 left-1/2 transform -translate-x-1/2 w-full max-w-2xl px-4">
                        <div className="bg-white rounded-2xl shadow-xl border border-gray-200 p-2 flex items-center gap-2">
                            <div className="p-2 bg-gray-100 rounded-full text-gray-500">
                                <Search className="w-5 h-5" />
                            </div>
                            <input
                                type="text"
                                placeholder="Ask about resonance..."
                                className="flex-1 bg-transparent border-none outline-none text-gray-700 placeholder-gray-400"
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
                    <div className="p-4 bg-gradient-to-br from-indigo-50 to-purple-50 rounded-xl border border-indigo-100">
                        <div className="text-xs font-bold text-indigo-500 uppercase tracking-wide mb-1">Plasticity Update</div>
                        <p className="text-sm text-gray-700">
                            Based on your last interaction, the engine has strengthened the link between <b>Theory</b> and <b>Code</b> by 15%.
                        </p>
                    </div>

                    <div className="p-4 bg-white rounded-xl border border-gray-100 shadow-sm">
                        <div className="text-xs font-bold text-gray-400 uppercase tracking-wide mb-2">Suggested Path</div>
                        <div className="flex items-center gap-2 mb-2">
                            <div className="w-2 h-2 rounded-full bg-green-500"></div>
                            <span className="text-sm font-medium">Linear Regression</span>
                        </div>
                        <div className="w-0.5 h-4 bg-gray-200 ml-1 mb-2"></div>
                        <div className="flex items-center gap-2">
                            <div className="w-2 h-2 rounded-full bg-gray-300"></div>
                            <span className="text-sm text-gray-500">Gradient Descent</span>
                        </div>
                    </div>
                </div>
            </div>
        </div>
    );
}
