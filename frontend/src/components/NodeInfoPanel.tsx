import React from 'react';

interface NodeInfoPanelProps {
  selectedNode: any;
  filteredGraphData: { nodes: any[]; links: any[] };
  onClose: () => void;
  onBroadcast?: (node: any) => void;
  children?: React.ReactNode;
}

export default function NodeInfoPanel({ selectedNode, filteredGraphData, onClose, onBroadcast, children }: NodeInfoPanelProps) {
  if (!selectedNode) return null;

  return (
    <div className="absolute top-24 right-8 w-80 glass-panel p-6 z-30 shadow-2xl animate-in fade-in zoom-in duration-300">
      <div className="flex items-center justify-between mb-4">
        <div className="flex items-center gap-2">
          <div className="w-2 h-2 rounded-full bg-primary shadow-[0_0_10px_#4cae54] animate-pulse"></div>
          <h3 className="text-[10px] font-black uppercase tracking-widest text-primary">Intelligence Node</h3>
        </div>
        <button onClick={onClose} className="text-white/20 hover:text-white transition-colors">
          <span className="material-symbols-outlined text-xl">close</span>
        </button>
      </div>
      
      <h2 className="text-xl font-headline font-bold text-white mb-6 leading-tight">
        {selectedNode.label || selectedNode.name || `Node ${selectedNode.id}`}
      </h2>
      
      <div className="space-y-4 mb-8">
        <div className="p-4 bg-white/5 rounded-2xl border border-white/10">
          <p className="text-[9px] text-white/30 uppercase tracking-widest mb-1.5 font-black">Origin Asset</p>
          <p className="text-xs font-bold text-white truncate">{selectedNode.filename || 'Direct Ingestion'}</p>
        </div>
        
        <div className="p-4 bg-white/5 rounded-2xl border border-white/10">
          <p className="text-[9px] text-white/30 uppercase tracking-widest mb-1.5 font-black">Resonance Vector</p>
          <p className="text-xs font-bold text-primary uppercase tracking-wider">{selectedNode.type || 'Theoretical'}</p>
        </div>

        {selectedNode.band && (
          <div className="p-4 bg-white/5 rounded-2xl border border-white/10">
            <p className="text-[9px] text-white/30 uppercase tracking-widest mb-1.5 font-black">Cognitive Band</p>
            <p className="text-xs font-bold text-white uppercase tracking-wider">{selectedNode.band}</p>
          </div>
        )}

        {/* Concept-centric: figures/formulas are ATTRIBUTES of this concept node. */}
        {Array.isArray(selectedNode.figures) && selectedNode.figures.length > 0 && (
          <div className="p-4 bg-white/5 rounded-2xl border border-fuchsia-400/20">
            <p className="text-[9px] text-fuchsia-300/60 uppercase tracking-widest mb-2 font-black">
              {selectedNode.figures.length} Figure{selectedNode.figures.length > 1 ? 's' : ''} / Formula in this concept
            </p>
            <div className="space-y-2 max-h-40 overflow-y-auto custom-scrollbar pr-2">
              {selectedNode.figures.map((f: any, i: number) => (
                <div key={i} className="pb-2 border-b border-white/5 last:border-0">
                  <span className="text-[8px] text-fuchsia-300/50 uppercase tracking-widest font-black">
                    {(f.kind || 'figure')} · p.{f.page}
                  </span>
                  <p className="text-[11px] font-medium text-white/80 break-words leading-relaxed">{f.caption}</p>
                </div>
              ))}
            </div>
          </div>
        )}

        <div className="p-4 bg-white/5 rounded-2xl border border-white/10">
          <p className="text-[9px] text-white/30 uppercase tracking-widest mb-1.5 font-black">Connected Nodes</p>
          <div className="max-h-32 overflow-y-auto custom-scrollbar pr-2 mt-2 space-y-2">
            {(() => {
              const connections = new Map();
              filteredGraphData.links.forEach((l: any) => {
                const sId = l.source && typeof l.source === 'object' ? l.source.id : l.source;
                const tId = l.target && typeof l.target === 'object' ? l.target.id : l.target;
                if (String(sId) === String(selectedNode.id)) {
                  connections.set(String(tId), l.value);
                } else if (String(tId) === String(selectedNode.id)) {
                  connections.set(String(sId), l.value);
                }
              });
              
              const uniqueConns = Array.from(connections.entries());
              
              if (uniqueConns.length === 0) {
                return <span className="text-[10px] text-white/40 italic">No strong connections yet.</span>;
              }

              return uniqueConns.map(([otherNodeId, value], idx) => {
                const otherNode = filteredGraphData.nodes.find((n: any) => String(n.id) === String(otherNodeId));
                const score = value ? (value * 100).toFixed(1) : 0;
                return (
                  <div key={idx} className="flex flex-col gap-1 pb-2 border-b border-white/5 last:border-0 last:pb-0">
                    <span className="text-[10px] text-white/80 font-medium truncate">
                      {otherNode?.label || otherNode?.name || `Node ${otherNodeId}`}
                    </span>
                    <span className="text-[9px] text-primary font-black tracking-widest uppercase">
                      Score: {score}%
                    </span>
                  </div>
                );
              });
            })()}
          </div>
        </div>
      </div>
      
      {children}
      {!children && onBroadcast && (
        <button 
          id="broadcast-btn"
          onClick={() => onBroadcast(selectedNode)}
          className="w-full py-4 bg-primary hover:bg-primary/90 text-on-primary text-[10px] font-black uppercase tracking-[0.3em] rounded-xl transition-all flex items-center justify-center gap-3 shadow-[0_0_20px_rgba(76,174,84,0.3)]"
        >
          <span className="material-symbols-outlined text-lg">broadcast_on_home</span>
          Broadcast Node
        </button>
      )}
    </div>
  );
}
