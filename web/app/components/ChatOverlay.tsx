"use client";

import React, { useEffect, useRef } from "react";

interface Message {
  role: string;
  content: string;
}

interface ChatOverlayProps {
  isOpen: boolean;
  onClose: () => void;
  messages: Message[];
  onSendMessage: () => void;
  isRefining: boolean;
  input: string;
  onInputChange: (value: string) => void;
}

/**
 * ChatOverlay Component
 * Renders a high-fidelity modal overlay for AI refinement chat.
 */
export default function ChatOverlay({
  isOpen,
  onClose,
  messages,
  onSendMessage,
  isRefining,
  input,
  onInputChange
}: ChatOverlayProps) {
  const scrollRef = useRef<HTMLDivElement>(null);

  // Auto-scroll to bottom on new messages
  useEffect(() => {
    if (scrollRef.current) {
      scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
    }
  }, [messages, isRefining, isOpen]);

  // Handle ESC key to close
  useEffect(() => {
    const handleEsc = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", handleEsc);
    return () => window.removeEventListener("keydown", handleEsc);
  }, [onClose]);

  if (!isOpen) return null;

  return (
    <div className="fixed inset-0 z-[100] flex items-center justify-center p-4 md:p-8">
      {/* Backdrop with Blur */}
      <div 
        className="absolute inset-0 bg-black/80 backdrop-blur-md animate-in fade-in duration-300"
        onClick={onClose}
      ></div>

      {/* Chat Panel - Modal Style */}
      <div className="relative w-full max-w-2xl bg-[#0a0a0a] border border-white/10 rounded-[2.5rem] shadow-3xl overflow-hidden flex flex-col h-[650px] max-h-[90vh] animate-in zoom-in-95 slide-in-from-bottom-12 duration-500">
        {/* Decorative background glow */}
        <div className="absolute -top-24 -right-24 w-64 h-64 bg-blue-500/10 blur-[100px] rounded-full pointer-events-none"></div>
        <div className="absolute -bottom-24 -left-24 w-64 h-64 bg-primary/5 blur-[100px] rounded-full pointer-events-none"></div>

        {/* Header */}
        <div className="flex items-center justify-between p-8 border-b border-white/5 bg-white/[0.02] relative z-10">
          <div className="flex items-center gap-4">
            <div className="w-14 h-14 rounded-2xl bg-blue-500/10 flex items-center justify-center border border-blue-500/20 shadow-[0_0_30px_rgba(59,130,246,0.15)]">
              <span className="material-symbols-outlined text-blue-400 text-3xl">smart_toy</span>
            </div>
            <div>
              <h2 className="text-2xl font-bold text-white tracking-tight leading-none mb-1">Synthesis Assistant</h2>
              <div className="flex items-center gap-2">
                <div className="w-1.5 h-1.5 rounded-full bg-blue-400 animate-pulse"></div>
                <p className="text-[9px] text-blue-400 uppercase tracking-[0.2em] font-black opacity-80">Refinement Protocol Active</p>
              </div>
            </div>
          </div>
          <button 
            onClick={onClose}
            className="w-12 h-12 rounded-full bg-white/5 flex items-center justify-center hover:bg-white/10 transition-all border border-white/5 hover:border-white/10 group"
          >
            <span className="material-symbols-outlined text-white/40 group-hover:text-white transition-colors">close</span>
          </button>
        </div>

        {/* Message Thread */}
        <div 
          ref={scrollRef}
          className="flex-1 overflow-y-auto p-8 space-y-8 custom-scrollbar relative z-10"
        >
          {/* Welcome Message */}
          <div className="flex justify-start">
            <div className="max-w-[85%] bg-white/5 border border-white/10 text-white/70 p-6 rounded-3xl rounded-tl-none text-sm leading-relaxed shadow-xl backdrop-blur-sm">
              <p>Greetings, researcher. I am ready to refine your generated content.</p>
              <p className="mt-3 opacity-60">You can specify difficulty adjustments, concept focus, or structural changes. What shall we optimize first?</p>
            </div>
          </div>

          {messages.map((msg, idx) => (
            <div key={idx} className={`flex ${msg.role === 'user' ? 'justify-end' : 'justify-start'} animate-in fade-in slide-in-from-bottom-2 duration-300`}>
              <div className={`max-w-[85%] p-6 rounded-3xl text-sm leading-relaxed shadow-2xl ${
                msg.role === 'user' 
                ? 'bg-blue-600 text-white rounded-tr-none border border-blue-400/30' 
                : 'bg-blue-500/10 border border-blue-500/20 text-white/90 rounded-tl-none backdrop-blur-sm'
              }`}>
                {msg.content}
              </div>
            </div>
          ))}

          {isRefining && (
            <div className="flex justify-start">
              <div className="bg-blue-500/5 border border-blue-500/10 text-blue-400 p-6 rounded-3xl rounded-tl-none text-sm flex items-center gap-4 animate-pulse">
                <span className="material-symbols-outlined animate-spin">sync</span>
                <span className="font-black tracking-[0.2em] uppercase text-[10px]">Processing Synaptic Refinements...</span>
              </div>
            </div>
          )}
        </div>

        {/* Input Area */}
        <div className="p-8 bg-white/[0.02] border-t border-white/5 relative z-10">
          <div className="flex gap-4">
            <div className="flex-1 relative group">
              <input 
                type="text" 
                value={input}
                onChange={(e) => onInputChange(e.target.value)}
                onKeyDown={(e) => e.key === 'Enter' && onSendMessage()}
                placeholder="Describe your refinements (e.g. 'Make it harder')"
                className="w-full bg-black/60 border border-white/10 rounded-2xl px-8 py-6 text-white text-sm outline-none focus:border-blue-500/50 transition-all placeholder:text-white/10 shadow-inner"
              />
              <div className="absolute inset-0 rounded-2xl bg-blue-500/5 opacity-0 group-focus-within:opacity-100 pointer-events-none transition-opacity"></div>
            </div>
            <button 
              onClick={onSendMessage}
              disabled={!input.trim() || isRefining}
              className="w-20 h-20 bg-blue-500 text-white rounded-2xl flex items-center justify-center hover:bg-blue-400 active:scale-95 transition-all shadow-[0_0_30px_rgba(59,130,246,0.3)] hover:shadow-[0_0_50px_rgba(59,130,246,0.5)] disabled:opacity-50 disabled:grayscale disabled:scale-100"
            >
              <span className="material-symbols-outlined text-3xl">send</span>
            </button>
          </div>
          <p className="mt-4 text-[9px] text-white/20 text-center font-bold uppercase tracking-[0.3em]">Resonance Engine v4.2 // Refinement Protocol</p>
        </div>
      </div>
    </div>
  );
}
