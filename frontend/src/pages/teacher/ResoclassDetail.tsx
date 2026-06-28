import React, { useEffect, useState, useRef } from "react";
import { Link, useParams, useNavigate, useLocation } from "react-router-dom";
import UserDropdown from "@/components/UserDropdown";
import ProtectedRoute from "@/components/Auth/ProtectedRoute";
import ChatOverlay from "@/components/ChatOverlay";
import { sanitizeAIResponse } from "@/utils/sanitizeResponse";
import ForceGraph3D from "react-force-graph-3d";
import NodeInfoPanel from "@/components/NodeInfoPanel";
import TeacherSidebar from "@/components/TeacherSidebar";
import ErrorBoundary from "@/components/ErrorBoundary";

// Coerce any generated-content value into a renderable string. The LLM/validator
// sometimes returns a field (or a whole nested exercise) as an object; rendering
// that object directly throws "Objects are not valid as a React child". This never
// throws: strings pass through, objects fall back to their first text-bearing key.
const safeText = (v: any): string => {
  if (v == null) return '';
  if (typeof v === 'string') return v;
  if (typeof v === 'number' || typeof v === 'boolean') return String(v);
  if (Array.isArray(v)) return v.map(safeText).filter(Boolean).join('\n');
  if (typeof v === 'object') {
    for (const k of ['title', 'name', 'statement', 'text', 'question', 'problem', 'description', 'answer', 'explanation', 'content', 'value']) {
      if (typeof v[k] === 'string' && v[k].trim()) return v[k];
    }
    try { return JSON.stringify(v); } catch { return String(v); }
  }
  return String(v);
};

// An exercise occasionally arrives double-nested ({ title: { ...real exercise } }).
// Unwrap so the real fields render.
const normalizeExercise = (ex: any): any =>
  (ex && typeof ex === 'object' && ex.title && typeof ex.title === 'object') ? ex.title : (ex || {});

export default function ResoclassDetailPage() {
  const { id } = useParams();
  const navigate = useNavigate();
  const location = useLocation();
  const pathname = location.pathname;

  const [resoclass, setResoclass] = useState<any>(null);
  const [studentCount, setStudentCount] = useState<number>(0);
  const [files, setFiles] = useState<any[]>([]);
  const [selectedNodeIds, setSelectedNodeIds] = useState<Set<number>>(new Set());
  const [selectedEdges, setSelectedEdges] = useState<Set<string>>(new Set()); // "source-target"
  const [isDragOver, setIsDragOver] = useState(false);

  // Staging: files uploaded but not yet committed to the graph
  const [stagedFiles, setStagedFiles] = useState<any[]>([]);
  const [selectedStageIds, setSelectedStageIds] = useState<Set<string>>(new Set());
  const [isStaging, setIsStaging] = useState(false);
  const [isCommitting, setIsCommitting] = useState(false);

  const [isSynthesisMode, setIsSynthesisMode] = useState(false);
  const [isGeneratingQuiz, setIsGeneratingQuiz] = useState(false);
  const [isGeneratingExercise, setIsGeneratingExercise] = useState(false);
  const [isGeneratingSummary, setIsGeneratingSummary] = useState(false);
  const [generatedQuiz, setGeneratedQuiz] = useState<any>(null);
  const [generatedExercise, setGeneratedExercise] = useState<any>(null);
  const [generatedSummary, setGeneratedSummary] = useState<any>(null);
  const [activeTab, setActiveTab] = useState<'quiz' | 'exercise' | 'summary'>('quiz');
  const [showChat, setShowChat] = useState(false);
  const [chatMessages, setChatMessages] = useState<{role: string, content: string, actions?: {label: string, instruction: string, guidance?: string}[]}[]>([]);
  const [chatInput, setChatInput] = useState('');
  const [isRefining, setIsRefining] = useState(false);
  const [isValidated, setIsValidated] = useState(false);
  const [mode, setMode] = useState<"quiz" | "exercises" | "summary">("quiz");

  const [showGraph, setShowGraph] = useState(false);
  const [isGraphLoading, setIsGraphLoading] = useState(false);
  const [graphData, setGraphData] = useState<{ nodes: any[]; links: any[] }>({ nodes: [], links: [] });
  const [selectedNode, setSelectedNode] = useState<any>(null);
  const graphRef = useRef<any>(null);
  const [engineStats, setEngineStats] = useState<{ nodes: number; edges: number; status: string }>({ nodes: 0, edges: 0, status: 'offline' });
  // Window-based fixed dimensions — IDENTICAL to the dashboard graph. Auto-size
  // (no width/height) uses an internal ResizeObserver whose re-render churn races
  // the force-layout init and leaves it undefined → the tick crash. Fixed window
  // dimensions (like the dashboard) avoid that and let the engine run live.
  const [dimensions, setDimensions] = useState({
    width: window.innerWidth - 288,
    height: window.innerHeight - 88,
  });
  const modalRef = useRef<HTMLDivElement>(null);

  const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000';

  // Poll engine status for live node/edge counts
  useEffect(() => {
    const fetchStatus = async () => {
      try {
        const res = await fetch(`${API_URL}/`);
        if (res.ok) {
          const data = await res.json();
          setEngineStats({ nodes: data.nodes || 0, edges: data.edges || 0, status: data.engine === 'active' ? 'online' : 'offline' });
        }
      } catch { setEngineStats(prev => ({ ...prev, status: 'offline' })); }
    };
    fetchStatus();
    const interval = setInterval(fetchStatus, 10000);
    return () => clearInterval(interval);
  }, [API_URL]);

  // Tune link distance once the graph instance is mounted AND the library's
  // graphData digest has run (which initialises the force layout / state.layout).
  // We DEFER to the next frames and DO NOT call d3ReheatSimulation on first paint:
  // a fresh mount is already energised (alpha=1) by the digest, so reheating early
  // would set engineRunning=true before state.layout exists → the tick loop crashes
  // (the blank-graph bug). Setting distance on the already-running engine is enough.
  useEffect(() => {
    if (!showGraph || graphData.links.length === 0) return;
    let raf = 0;
    let tries = 0;
    const tune = () => {
      const g: any = graphRef.current;
      if (!g || typeof g.d3Force !== 'function') {
        if (tries++ < 120) raf = requestAnimationFrame(tune);
        return;
      }
      try {
        const linkForce = g.d3Force('link');
        if (linkForce) {
          linkForce.distance((link: any) => {
            const baseDist = 150;
            const strength = link.value || 0.5;
            return Math.max(45, baseDist * (1.5 - strength));
          });
        }
      } catch { /* layout not ready yet — engine runs with default spacing */ }
    };
    // Two frames so the kapsule graphData digest commits before we touch forces.
    raf = requestAnimationFrame(() => { raf = requestAnimationFrame(tune); });
    return () => cancelAnimationFrame(raf);
  }, [showGraph, graphData]);

  // Keep the graph canvas sized to the viewport like the dashboard graph.
  // react-force-graph-3d defaults to window.innerWidth/Height when width/height
  // are omitted (it does NOT fit its container), so explicit dimensions are required.
  useEffect(() => {
    const onResize = () => setDimensions({ width: window.innerWidth - 288, height: window.innerHeight - 88 });
    window.addEventListener('resize', onResize);
    return () => window.removeEventListener('resize', onResize);
  }, []);

  // ── Learning path (prerequisite order) ─────────────────────────────────────
  // The vital teaching guideline: which concept to start with and the order to
  // follow. Topological sort of the PREREQUISITE edges (prereq → dependent), with
  // cognitive band (fundamental → creative) as the tie-breaker, and any nodes left
  // by cycles appended by band. order[0] is where to begin.
  const learningPath = React.useMemo(() => {
    const nodes = graphData.nodes;
    if (!nodes || nodes.length === 0) return [] as any[];
    const bandRank: Record<string, number> = { fundamental: 0, foundational: 1, applied: 2, analytical: 3, creative: 4 };
    const rankOf = (n: any) => bandRank[(n?.band || n?.primary_concept || '').toLowerCase()] ?? 1.5;
    const byId = new Map(nodes.map((n: any) => [String(n.id), n]));
    const endId = (e: any) => String(e && typeof e === 'object' ? e.id : e);
    const dependents = new Map<string, Set<string>>();
    const indeg = new Map<string, number>(nodes.map((n: any) => [String(n.id), 0]));
    graphData.links.forEach((l: any) => {
      if (l?.relation !== 'PREREQUISITE') return;
      const s = endId(l.source), t = endId(l.target);
      const prereq = String(l.prerequisite_node ?? s);
      const dep = prereq === s ? t : s;
      if (!byId.has(prereq) || !byId.has(dep) || prereq === dep) return;
      if (!dependents.has(prereq)) dependents.set(prereq, new Set());
      if (!dependents.get(prereq)!.has(dep)) {
        dependents.get(prereq)!.add(dep);
        indeg.set(dep, (indeg.get(dep) || 0) + 1);
      }
    });
    const order: any[] = [];
    const done = new Set<string>();
    while (order.length < nodes.length) {
      const ready = nodes
        .filter((n: any) => !done.has(String(n.id)) && (indeg.get(String(n.id)) || 0) === 0)
        .sort((a: any, b: any) => rankOf(a) - rankOf(b));
      if (ready.length === 0) break; // cycle remainder handled below
      const n = ready[0];
      const id = String(n.id);
      done.add(id);
      order.push(n);
      (dependents.get(id) || []).forEach((d) => indeg.set(d, (indeg.get(d) || 0) - 1));
    }
    nodes
      .filter((n: any) => !done.has(String(n.id)))
      .sort((a: any, b: any) => rankOf(a) - rankOf(b))
      .forEach((n: any) => order.push(n));
    return order;
  }, [graphData]);


  useEffect(() => {
    const API = import.meta.env.VITE_API_URL || 'http://localhost:8000';

    const fetchRoomDetails = async () => {
      try {
        const res = await fetch(`${API}/room/${id}`);
        if (res.ok) {
          const roomData = await res.json();
          const normRoom = {
            ...roomData,
            title: roomData.name || roomData.title || "Class",
          };
          setResoclass(normRoom);
          setStudentCount((roomData.students || []).length);
          return;
        }
      } catch (err) {
        console.error("Failed to fetch room details from server:", err);
      }

      // Fallback to localStorage if server is offline or fails
      const savedClasses = localStorage.getItem('reso_classes');
      if (savedClasses) {
        try {
          const classes = JSON.parse(savedClasses);
          const found = classes.find((c: any) => String(c.id) === String(id));
          if (found) {
            const normRoom = {
              ...found,
              title: found.title || found.name || "Class",
            };
            setResoclass(normRoom);
            return;
          }
        } catch {}
      }
      setResoclass({ title: "Class", id });
    };

    fetchRoomDetails();

    // Fetch real assets from backend for this room
    const fetchAssets = async () => {
      try {
        const res = await fetch(`${API_URL}/assets?room_id=${id}`);
        if (res.ok) {
          const data = await res.json();
          if (data.assets && data.assets.length > 0) {
            const backendFiles = data.assets.map((a: any) => ({
              id: a.id,
              name: a.filename,
              size: a.section_count ? `${a.section_count} concept${a.section_count > 1 ? 's' : ''}` : '',
              date: new Date().toLocaleDateString('en-US', { month: 'short', day: '2-digit', year: 'numeric' }),
              type: a.filename?.split('.').pop()?.toLowerCase() || 'file',
              band: a.band,
              // Concept-centric: a file expands into many concept nodes. Carry them
              // all so selecting the file selects the whole document for generation.
              nodeIds: a.node_ids && a.node_ids.length ? a.node_ids : [a.id],
            }));
            setFiles(backendFiles);
            localStorage.setItem(`reso_assets_${id}`, JSON.stringify(backendFiles));
            return;
          }
        }
      } catch (e) {
        console.error('Failed to fetch assets from backend:', e);
      }
      // NO localStorage fallback: the asset list must reflect the BACKEND truth.
      // The old cache outlived server data (e.g. after a graph reset), so it
      // showed phantom files that don't exist server-side. Empty backend = empty list.
      setFiles([]);
    };
    fetchAssets();
    loadStagedFiles();

    const savedSelection = localStorage.getItem(`reso_selected_${id}`);
    if (savedSelection) {
      try {
        const parsed = JSON.parse(savedSelection);
        setSelectedNodeIds(new Set(parsed));
      } catch (e) { console.error("Failed to load selected nodes"); }
    }

    const bg = document.querySelector('.bg-fixed-image') as HTMLElement;
    const handleMouseMove = (e: MouseEvent) => {
      const moveX = (e.clientX - window.innerWidth / 2) * 0.003;
      const moveY = (e.clientY - window.innerHeight / 2) * 0.003;
      if (bg) bg.style.transform = `translate(${moveX}px, ${moveY}px)`;
    };
    document.addEventListener('mousemove', handleMouseMove);
    return () => document.removeEventListener('mousemove', handleMouseMove);
  }, [id]);

  // Upload now STAGES files (extracts + previews) without building the graph.
  // Teacher reviews the staging area, selects files, then commits to build the graph.
  const handleFileUpload = async (newFiles: FileList | File[]) => {
    const filesArray = Array.from(newFiles);
    setIsStaging(true);
    try {
      for (const file of filesArray) {
        const data = new FormData();
        data.append('file', file);
        data.append('content_type', 'theory');
        if (id) data.append('room_id', String(id));

        try {
          const res = await fetch(`${API_URL}/upload/stage`, {
            method: 'POST',
            headers: { 'X-Jules-Token': import.meta.env.VITE_JULES_TOKEN || '' },
            body: data,
          });
          if (!res.ok) {
            const errorData = await res.json().catch(() => ({}));
            alert(`Failed to stage ${file.name}: ${errorData.detail || `Server returned ${res.status}`}`);
          }
        } catch {
          alert(`Failed to connect to backend for ${file.name}.`);
        }
      }
      const staged = await loadStagedFiles();
      // Auto-build: a teacher who uploads expects a graph, not a file parked in a
      // staging limbo they have to discover and commit. Commit everything that's
      // staged right after upload. (The manual "Build Graph" button stays as a
      // fallback for any files left staged from a previous session.)
      if (staged.length > 0) {
        await handleCommitStaged(staged.map((s: any) => s.stage_id));
      }
    } finally {
      setIsStaging(false);
    }
  };

  const loadStagedFiles = async (): Promise<any[]> => {
    try {
      const res = await fetch(`${API_URL}/stage?room_id=${id}`);
      if (res.ok) {
        const data = await res.json();
        const staged = data.staged || [];
        setStagedFiles(staged);
        return staged;
      }
    } catch { /* backend offline — staging area stays empty */ }
    return [];
  };

  const toggleStageSelection = (stageId: string) => {
    setSelectedStageIds(prev => {
      const next = new Set(prev);
      if (next.has(stageId)) next.delete(stageId);
      else next.add(stageId);
      return next;
    });
  };

  const handleDiscardStaged = async (stageId: string) => {
    try {
      await fetch(`${API_URL}/stage/${stageId}`, { method: 'DELETE' });
    } catch { /* ignore */ }
    setSelectedStageIds(prev => {
      const next = new Set(prev);
      next.delete(stageId);
      return next;
    });
    await loadStagedFiles();
  };

  const handleCommitStaged = async (idsOverride?: string[]) => {
    const ids = idsOverride && idsOverride.length > 0
      ? idsOverride
      : selectedStageIds.size > 0
        ? Array.from(selectedStageIds)
        : stagedFiles.map(s => s.stage_id); // commit all if none explicitly selected
    if (ids.length === 0) {
      alert("No staged files to build the graph from. Upload a file first.");
      return;
    }
    setIsCommitting(true);
    try {
      const res = await fetch(`${API_URL}/stage/commit`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ stage_ids: ids, room_id: id }),
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || `Server returned ${res.status}`);
      }
      const result = await res.json();
      // Reload assets from backend (authoritative, no duplicates)
      setSelectedStageIds(new Set());
      await loadStagedFiles();
      try {
        const assetsRes = await fetch(`${API_URL}/assets?room_id=${id}`);
        if (assetsRes.ok) {
          const assetsData = await assetsRes.json();
          const backendFiles = (assetsData.assets || []).map((a: any) => ({
            id: a.id,
            name: a.filename,
            size: a.section_count ? `${a.section_count} concept${a.section_count > 1 ? 's' : ''}` : '—',
            date: new Date().toLocaleDateString('en-US', { month: 'short', day: '2-digit', year: 'numeric' }),
            type: a.filename?.split('.').pop()?.toLowerCase() || 'file',
            band: a.band,
            nodeIds: a.node_ids && a.node_ids.length ? a.node_ids : [a.id],
          }));
          setFiles(backendFiles);
          localStorage.setItem(`reso_assets_${id}`, JSON.stringify(backendFiles));
        }
      } catch { /* keep current list on fetch error */ }
      if (result.total_nodes_created > 0) {
        alert(`Graph built: ${result.total_nodes_created} nodes created from ${result.committed_count} file(s).`);
        // Auto-reveal the freshly built map so ingestion immediately shows a graph
        // (no separate "show graph" click needed). selectedNodeIds was just cleared,
        // so this fetches the full room scope.
        await fetchGraph();
      } else {
        // No nodes were created — tell the teacher explicitly instead of leaving an
        // empty modal. This is the only path that yields an empty room graph.
        alert(
          `No graph nodes were created from ${result.committed_count} file(s). ` +
          `The text may have been too short to parse into sections, or every ` +
          `section was a near-duplicate of existing material. Check the file ` +
          `content and try again.`
        );
      }
    } catch (e: any) {
      alert(`Failed to build graph: ${e.message}`);
    } finally {
      setIsCommitting(false);
    }
  };

  const handleDeleteFile = async (fileId: number | string) => {
    const fileToDelete = files.find(f => String(f.id) === String(fileId));
    if (!fileToDelete) return;
    
    const confirmDelete = window.confirm(`Are you sure you want to delete "${fileToDelete.name}" from this classroom?`);
    if (!confirmDelete) return;

    try {
      const res = await fetch(`${API_URL}/assets/delete`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          room_id: id,
          node_ids: fileToDelete.nodeIds || [fileToDelete.id]
        })
      });
      if (res.ok) {
        const updated = files.filter(f => String(f.id) !== String(fileId));
        setFiles(updated);
        localStorage.setItem(`reso_assets_${id}`, JSON.stringify(updated));
        
        // Remove from selectedNodeIds if any of the file's nodes were selected
        const nodeIdsToRemove = new Set((fileToDelete.nodeIds || [fileToDelete.id]).map(String));
        const newSelected = new Set(Array.from(selectedNodeIds).filter(sid => !nodeIdsToRemove.has(String(sid))));
        setSelectedNodeIds(newSelected as Set<any>);
        
        // Also refresh the graph if it was visible
        if (showGraph) {
          await fetchGraph();
        }
      } else {
        alert("Failed to delete the asset from the server.");
      }
    } catch (err) {
      console.error("Failed to delete file:", err);
      alert("Error contacting the backend to delete the asset.");
    }
  };

  // A file expands into many concept nodes (concept-centric). Selecting a file
  // toggles its WHOLE concept group in/out of the generation set.
  const fileNodeIds = (file: any): (number | string)[] =>
    (file?.nodeIds && file.nodeIds.length ? file.nodeIds : [file?.id]).filter((x: any) => x != null);

  const isFileSelected = (file: any) => {
    const ids = fileNodeIds(file);
    return ids.length > 0 && ids.every(nid => isNodeSelected(nid));
  };

  const toggleFileSelection = (file: any) => {
    const ids = fileNodeIds(file);
    const allSelected = ids.every(nid => isNodeSelected(nid));
    const newSelected = new Set(selectedNodeIds);
    if (allSelected) {
      // Remove every node of this file.
      for (const item of Array.from(newSelected)) {
        if (ids.some(nid => String(nid) === String(item))) newSelected.delete(item);
      }
    } else {
      ids.forEach(nid => newSelected.add(nid as any));
    }
    setSelectedNodeIds(newSelected);
  };

  useEffect(() => {
    if (id) {
      localStorage.setItem(`reso_selected_${id}`, JSON.stringify(Array.from(selectedNodeIds)));
    }
  }, [selectedNodeIds, id]);

  const toggleEdgeSelection = (link: any) => {
    // NB: typeof null === 'object', so the null check is required — react-force-graph
    // can leave an endpoint null/unresolved, and null.id would crash the whole view.
    const src = link.source && typeof link.source === 'object' ? link.source.id : link.source;
    const tgt = link.target && typeof link.target === 'object' ? link.target.id : link.target;
    const key = `${src}-${tgt}`;
    setSelectedEdges(prev => {
      const next = new Set(prev);
      if (next.has(key)) next.delete(key);
      else next.add(key);
      return next;
    });
  };

  // Toggle a graph node in/out of the generation selection set (mirrors edge select).
  const toggleNodeSelection = (nodeId: number | string) => {
    setSelectedNodeIds(prev => {
      const next = new Set(prev);
      let found = false;
      for (let item of next) {
        if (String(item) === String(nodeId)) { next.delete(item); found = true; break; }
      }
      if (!found) next.add(nodeId as any);
      return next;
    });
  };

  const isNodeSelected = (nodeId: number | string) =>
    Array.from(selectedNodeIds).some(sid => String(sid) === String(nodeId));

  // Generate from a SINGLE clicked node, independent of the multi-select set.
  const handleGenerateFromNode = async (node: any, type: 'quiz' | 'exercise') => {
    if (!node) return;
    const query = `node_ids=${node.id}`;
    // Surface the result + agent panel (only present in the synthesis view).
    setShowGraph(false); setIsSynthesisMode(true);
    if (type === 'quiz') {
      setIsGeneratingQuiz(true); setActiveTab('quiz'); setMode('quiz');
      try {
        const res = await fetch(`${API_URL}/quiz/0?${query}`);
        const data = await res.json();
        if (!res.ok || data.error) throw new Error(data.error || 'Quiz generation failed');
        setGeneratedQuiz(data); setIsValidated(false);
      } catch (err) {
        console.error('Quiz generation failed:', err);
        setGeneratedQuiz(null);
        alert(`Quiz generation failed: ${err instanceof Error ? err.message : 'Unknown error'}.\nMake sure the backend is running, then try again.`);
      } finally { setIsGeneratingQuiz(false); }
    } else {
      setIsGeneratingExercise(true); setActiveTab('exercise'); setMode('exercises');
      try {
        const res = await fetch(`${API_URL}/exercises/0?${query}`);
        const data = await res.json();
        if (!res.ok || data.error) throw new Error(data.error || 'Exercise generation failed');
        setGeneratedExercise(data); setIsValidated(false);
      } catch (err) {
        console.error('Exercise generation failed:', err);
        setGeneratedExercise(null);
        alert(`Exercise generation failed: ${err instanceof Error ? err.message : 'Unknown error'}.\nMake sure the backend is running, then try again.`);
      } finally { setIsGeneratingExercise(false); }
    }
  };

  const onDrop = (e: React.DragEvent) => {
    e.preventDefault();
    setIsDragOver(false);
    if (e.dataTransfer.files) handleFileUpload(e.dataTransfer.files);
  };

  // Build the generation query from the teacher's selection: concepts (nodes)
  // AND relationships (edges) together — the backend merges both into one quiz/exercise.
  const buildGenQuery = (): string | null => {
    const parts: string[] = [];
    if (selectedNodeIds.size > 0) parts.push(`node_ids=${Array.from(selectedNodeIds).join(',')}`);
    if (selectedEdges.size > 0) parts.push(`edge_ids=${Array.from(selectedEdges).join(',')}`);
    return parts.length ? parts.join('&') : null;
  };

  // After a graph-initiated generation, surface the result + agent panel (which
  // only live in the synthesis view) so the output is actually visible.
  const revealResultView = () => { setShowGraph(false); setIsSynthesisMode(true); };

  const handleGenerateQuiz = async () => {
    const query = buildGenQuery();
    if (!query) {
      alert("Select concepts and/or relationships in the graph (or a file) to generate a quiz.");
      return;
    }
    setIsGeneratingQuiz(true);
    setActiveTab('quiz');
    setMode('quiz');
    revealResultView();
    try {
      const res = await fetch(`${API_URL}/quiz/0?${query}`);
      const data = await res.json();
      if (!res.ok || data.error) throw new Error(data.error || 'Quiz generation failed');
      setGeneratedQuiz(data);
      setIsValidated(false);
    } catch (err) {
      // No fabricated placeholders — surface the real failure so the teacher
      // never publishes content that isn't grounded in their material.
      console.error('Quiz generation failed:', err);
      setGeneratedQuiz(null);
      alert(`Quiz generation failed: ${err instanceof Error ? err.message : 'Unknown error'}.\nMake sure the backend is running, then try again.`);
    } finally {
      setIsGeneratingQuiz(false);
    }
  };

  const handleGenerateExercise = async () => {
    const query = buildGenQuery();
    if (!query) {
      alert("Select concepts and/or relationships in the graph (or a file) to generate exercises.");
      return;
    }
    setIsGeneratingExercise(true);
    setActiveTab('exercise');
    setMode('exercises');
    revealResultView();
    try {
      const res = await fetch(`${API_URL}/exercises/0?${query}`);
      const data = await res.json();
      if (!res.ok || data.error) throw new Error(data.error || 'Exercise generation failed');
      setGeneratedExercise(data);
      setIsValidated(false);
    } catch (err) {
      console.error('Exercise generation failed:', err);
      setGeneratedExercise(null);
      alert(`Exercise generation failed: ${err instanceof Error ? err.message : 'Unknown error'}.\nMake sure the backend is running, then try again.`);
    } finally {
      setIsGeneratingExercise(false);
    }
  };

  const handleGenerateSummary = async () => {
    const useEdges = selectedEdges.size > 0;
    if (!useEdges && selectedNodeIds.size === 0) {
      alert("Select at least one file (concept) to generate a study summary.");
      return;
    }
    setIsGeneratingSummary(true);
    setActiveTab('summary');
    setMode('summary');
    try {
      // Summaries are concept-based (edges describe relationships, not material to summarise).
      const ids = Array.from(selectedNodeIds);
      const query = `node_ids=${ids.join(',')}`;
      const res = await fetch(`${API_URL}/summary/0?${query}`);
      const data = await res.json();
      if (!res.ok || data.error) throw new Error(data.error || 'Summary generation failed');
      setGeneratedSummary(data);
      setIsValidated(false);
    } catch (err) {
      console.error('Summary generation failed:', err);
      setGeneratedSummary(null);
      alert(`Summary generation failed: ${err instanceof Error ? err.message : 'Unknown error'}.\nMake sure the backend is running, then try again.`);
    } finally {
      setIsGeneratingSummary(false);
    }
  };

  // react-force-graph nulls a link endpoint when it references a node that isn't
  // in the node set, and the render accessors then hit null.id and crash the whole
  // view ("Cannot read properties of null"). Drop any node without an id and any
  // link whose endpoints aren't both present, so the graph data is always coherent.
  const sanitizeGraph = (g: any): { nodes: any[]; links: any[] } => {
    const nodes = (Array.isArray(g?.nodes) ? g.nodes : []).filter((n: any) => n && n.id != null);
    const ids = new Set(nodes.map((n: any) => String(n.id)));
    const endId = (e: any) => (e && typeof e === 'object' ? e.id : e);
    const links = (Array.isArray(g?.links) ? g.links : []).filter((l: any) => {
      if (!l) return false;
      const s = endId(l.source), t = endId(l.target);
      return s != null && t != null && ids.has(String(s)) && ids.has(String(t));
    });
    return { nodes, links };
  };

  const fetchGraph = async () => {
    setIsGraphLoading(true);
    setShowGraph(true);
    try {
      // Always load the full class (room) graph first — this is the source of truth.
      const roomUrl = `${API_URL}/graph?room_id=${id}`;
      const roomRes = await fetch(roomUrl);
      const roomData = roomRes.ok ? await roomRes.json() : { nodes: [], links: [] };

      // If the teacher has a node selection, try to focus the view on it — but
      // NEVER let a stale/mismatched selection collapse the graph to empty.
      // (Node ids are reassigned on re-ingest, so a persisted selection from an
      // earlier state can silently filter out every node.)
      if (selectedNodeIds.size > 0) {
        try {
          const narrowUrl = `${roomUrl}&node_ids=${Array.from(selectedNodeIds).join(',')}`;
          const nRes = await fetch(narrowUrl);
          const nData = nRes.ok ? await nRes.json() : { nodes: [] };
          if (nData.nodes && nData.nodes.length > 0) {
            setGraphData(sanitizeGraph(nData));
            return;
          }
          // Selection no longer matches this room — drop it and show the full class.
          setSelectedNodeIds(new Set());
          localStorage.removeItem(`reso_selected_${id}`);
        } catch { /* fall through to the full room graph */ }
      }

      setGraphData(sanitizeGraph(roomData));
    } catch (err) {
      console.error('Failed to fetch graph:', err);
      setGraphData({ nodes: [], links: [] });
    } finally {
      setIsGraphLoading(false);
    }
  };

  const handleShareGraph = async () => {
    if (graphData.nodes.length === 0) return;
    setIsGraphLoading(true);
    try {
      const nodeIds = graphData.nodes.map(n => n.id);
      const res = await fetch(`${API_URL}/graph/publish`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          node_ids: nodeIds,
          room_id: id
        })
      });
      if (res.ok) {
        alert(`Successfully published the Connection Map to all scholars in ${resoclass.title}!`);
      }
    } catch (err) {
      console.error('Failed to share graph:', err);
    } finally {
      setIsGraphLoading(false);
    }
  };

  // Core refine call, shared by the chat box and the agent's action buttons.
  // Handles all three backend outcomes: surgical/regen edit (applied), the agent
  // DEFENDING its work (argued — shown with its position, rationale, recommendation
  // and one-click actions), or unrecognized input.
  const runRefine = async (instruction: string, guidance?: string) => {
    const trimmed = instruction.trim();
    if (!trimmed) return;
    const currentContent = mode === 'quiz' ? generatedQuiz : generatedExercise;
    if (!currentContent) {
      setChatMessages(prev => [...prev, { role: 'system', content: 'Generate content first, then I can refine it.' }]);
      return;
    }
    setIsRefining(true);
    setIsValidated(false);
    try {
      const res = await fetch(`${API_URL}/content/refine`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          mode: mode === 'quiz' ? 'quiz' : 'exercises',
          instruction: trimmed,
          content: currentContent,
          guidance: guidance || undefined,
        }),
      });
      if (!res.ok) {
        setChatMessages(prev => [...prev, { role: 'system', content: 'Refinement service unavailable. Please try again.' }]);
        return;
      }
      const result = await res.json();
      if (result.applied) {
        if (mode === 'quiz') setGeneratedQuiz(result.content);
        else setGeneratedExercise(result.content);
        setChatMessages(prev => [...prev, { role: 'system', content: `✅ ${result.message || (result.regenerated ? 'Regenerated.' : 'Updated.')}` }]);
      } else if (result.argued) {
        // The agent is defending / reasoning about its work. Present its position,
        // rationale and recommendation, plus a one-click way to act on it.
        const agrees = result.position === 'agree';
        const header = agrees ? '✅ I agree with you.' : '🤔 I’d push back here.';
        const body = `${header}\n\n${result.rationale || ''}${result.recommendation ? `\n\n💡 Recommendation: ${result.recommendation}` : ''}`;
        setChatMessages(prev => [...prev, {
          role: 'agent',
          content: body,
          actions: [{
            label: agrees ? 'Apply suggestion' : 'Apply my change anyway',
            instruction: 'regenerate following the recommendation',
            // Pass the agent's exact recommendation so regeneration carries it out
            // verbatim (not just a generic difficulty bump).
            guidance: result.recommendation || result.rationale || '',
          }],
        }]);
      } else {
        setChatMessages(prev => [...prev, { role: 'system', content: `⚠️ ${result.message}` }]);
      }
    } catch (err) {
      console.error("Content refinement failed:", err);
      setChatMessages(prev => [...prev, { role: 'system', content: 'Could not reach the refinement service — please try again.' }]);
    } finally {
      setIsRefining(false);
    }
  };

  const handleChatSubmit = async () => {
    const userFeedback = chatInput.trim();
    if (!userFeedback) return;
    setChatMessages(prev => [...prev, { role: 'user', content: userFeedback }]);
    setChatInput('');
    await runRefine(userFeedback);
  };

  // Teacher clicked an action button on the agent's argument (e.g. "Apply suggestion").
  const handleQuickAction = async (instruction: string, guidance?: string) => {
    setChatMessages(prev => [...prev, { role: 'user', content: '✓ ' + instruction }]);
    await runRefine(instruction, guidance);
  };

  const handlePublish = async () => {
    if (selectedNodeIds.size === 0) {
      alert("Please select at least one material to publish to the class graph.");
      return;
    }
    
    try {
      const res = await fetch(`${API_URL}/graph/publish`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ 
          node_ids: Array.from(selectedNodeIds).map(nid => Number(nid)), 
          room_id: id 
        })
      });
      
      if (res.ok) {
        setIsValidated(true);
        
        await fetch(`${API_URL}/published_content/${id}`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            quiz: generatedQuiz,
            exercise: generatedExercise,
            timestamp: Date.now()
          })
        });

        await fetch(`${API_URL}/broadcast`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            room_id: id,
            message: `The teacher has published new assessments and materials to the class.`,
            type: 'publish'
          })
        });
        
        setShowChat(false);
        setTimeout(() => setIsSynthesisMode(false), 1500);
      } else {
        const err = await res.json();
        alert(`Publishing failed: ${err.detail || 'Unknown error'}`);
      }
    } catch (e) {
      console.error("Publishing failed:", e);
      if (generatedQuiz) localStorage.setItem(`reso_published_quiz_${id}`, JSON.stringify(generatedQuiz));
      if (generatedExercise) localStorage.setItem(`reso_published_exercise_${id}`, JSON.stringify(generatedExercise));
      setIsValidated(true);
      alert("Published locally (Backend Offline). Students in this session will see the updates.");
    }
  };

  if (!resoclass) return null;

  const getIcon = (type: string) => {
    switch(type) {
      case 'pdf': return { icon: 'picture_as_pdf', color: 'bg-red-500/10 text-red-400 border-red-500/20' };
      case 'csv':
      case 'xlsx': return { icon: 'table_chart', color: 'bg-blue-500/10 text-blue-400 border-blue-500/20' };
      case 'docx':
      case 'txt': return { icon: 'description', color: 'bg-amber-500/10 text-amber-400 border-amber-500/20' };
      default: return { icon: 'draft', color: 'bg-primary/10 text-primary border-primary/20' };
    }
  };

  return (
    <ProtectedRoute allowedRoles={['teacher']}>
      <div 
        className="bg-surface text-on-surface selection:bg-primary/30 selection:text-primary min-h-screen overflow-x-hidden"
        onDragOver={(e) => { e.preventDefault(); setIsDragOver(true); }}
        onDragLeave={() => setIsDragOver(false)}
        onDrop={onDrop}
      >
        <div className="fixed inset-0 bg-fixed-image -z-20"></div>
        <div className="fixed inset-0 bg-[radial-gradient(circle_at_50%_50%,rgba(76,174,84,0.1),transparent_70%)] pointer-events-none -z-10 animate-pulse-slow"></div>

        {isDragOver && (
          <div className="fixed inset-0 z-[100] bg-primary/10 backdrop-blur-sm flex items-center justify-center border-4 border-dashed border-primary animate-pulse">
            <div className="text-center">
              <span className="material-symbols-outlined text-8xl text-primary mb-4">upload_file</span>
              <p className="text-2xl font-bold text-white uppercase tracking-widest">Drop files to ingest into cluster</p>
            </div>
          </div>
        )}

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
              <div className="max-w-[1200px] mx-auto">
                <div className="mb-10 flex items-end justify-between">
                  <div>
                    <div className="flex items-center gap-4 mb-2">
                      <span className="text-[10px] font-black tracking-[0.3em] text-primary bg-primary/10 px-3 py-1 rounded-full border border-primary/20 uppercase">ACTIVE CLUSTER</span>
                      <span className="text-white/30 text-xs font-bold uppercase tracking-widest">ID: #SYN-{id?.toString().slice(-4) || '992-X'}</span>
                    </div>
                    <h1 className="text-5xl font-headline font-extralight tracking-tighter text-white">
                      {resoclass.title.split(' ').slice(0, 2).join(' ')} <span className="text-primary font-medium">{resoclass.title.split(' ').slice(2).join(' ')}</span>
                    </h1>
                  </div>
                  <div className="flex items-center gap-4">
                    {resoclass.invite_code && (
                      <div className="glass-panel px-6 py-3 rounded-xl border-primary/30 bg-primary/5 flex flex-col items-end">
                        <span className="text-[8px] font-black text-primary uppercase tracking-[0.2em] mb-1">Access Key</span>
                        <span className="text-xl font-mono font-black text-white tracking-widest">{resoclass.invite_code}</span>
                      </div>
                    )}
                    <button className="glass-panel p-3 rounded-xl border-white/10 text-on-surface/50 hover:text-white transition-all">
                      <span className="material-symbols-outlined">more_vert</span>
                    </button>
                  </div>
                </div>

                <div className="glass-panel rounded-[2.5rem] border-white/10 overflow-hidden flex flex-col h-[700px] shadow-2xl relative">
                  <div className="absolute top-0 right-0 w-96 h-96 bg-primary/5 blur-[120px] rounded-full -translate-y-1/2 translate-x-1/2"></div>
                  
                  {isSynthesisMode ? (
                     <div className="flex flex-1 flex-col overflow-y-auto custom-scrollbar p-8 md:p-12 bg-black/40 z-10">
                        <div className="flex items-center justify-between mb-8">
                           <div className="flex items-center gap-4">
                             <div className="w-12 h-12 rounded-2xl bg-blue-500/10 flex items-center justify-center border border-blue-500/20 shadow-[0_0_20px_rgba(59,130,246,0.2)]">
                               <span className="material-symbols-outlined text-blue-400">auto_awesome</span>
                             </div>
                             <div>
                               <h2 className="text-2xl font-bold text-white tracking-tight">AI Content Synthesis</h2>
                               <p className="text-[10px] text-blue-400 uppercase tracking-widest font-black opacity-80">Generating from {resoclass.title}</p>
                             </div>
                           </div>
                           <button onClick={() => setIsSynthesisMode(false)} className="w-10 h-10 rounded-full bg-white/5 flex items-center justify-center hover:bg-white/10 transition-colors">
                              <span className="material-symbols-outlined text-white/50">close</span>
                           </button>
                        </div>
                        
                        {!generatedQuiz && !generatedExercise && !generatedSummary && !isGeneratingQuiz && !isGeneratingExercise && !isGeneratingSummary && (
                           <div className="flex-1 flex flex-col items-center justify-center text-center max-w-lg mx-auto animate-in zoom-in-95 duration-500">
                              <div className="w-24 h-24 rounded-full bg-blue-500/10 flex items-center justify-center border border-blue-500/20 mb-8 animate-pulse shadow-[0_0_30px_rgba(59,130,246,0.2)]">
                                 <span className="material-symbols-outlined text-5xl text-blue-400">psychology</span>
                              </div>
                              <h3 className="text-3xl font-bold text-white mb-4">Initialize Synthesis Protocol</h3>
                              <p className="text-white/40 mb-8 leading-relaxed">The Resonance Engine will analyze all ingested academic assets and connections to generate high-fidelity assessments.</p>
                              
                               <div className="grid grid-cols-2 gap-4 w-full">
                                 <button 
                                   onClick={handleGenerateQuiz}
                                   disabled={isGeneratingQuiz}
                                   className="py-5 bg-blue-500 text-white rounded-2xl font-black uppercase tracking-widest text-xs hover:bg-blue-400 transition-all shadow-[0_0_30px_rgba(59,130,246,0.3)] flex items-center justify-center gap-3 disabled:opacity-60"
                                 >
                                   {isGeneratingQuiz ? <span className="material-symbols-outlined animate-spin text-xl">sync</span> : <span className="material-symbols-outlined text-xl">quiz</span>}
                                   {isGeneratingQuiz ? 'Generating...' : 'Generate Quiz'}
                                 </button>
                                 <button 
                                   onClick={handleGenerateExercise}
                                   disabled={isGeneratingExercise}
                                   className="py-5 bg-primary/80 text-white rounded-2xl font-black uppercase tracking-widest text-xs hover:bg-primary transition-all shadow-[0_0_30px_rgba(76,174,84,0.3)] flex items-center justify-center gap-3 disabled:opacity-60"
                                 >
                                   {isGeneratingExercise ? <span className="material-symbols-outlined animate-spin text-xl">sync</span> : <span className="material-symbols-outlined text-xl">assignment</span>}
                                   {isGeneratingExercise ? 'Generating...' : 'Generate Exercises'}
                                 </button>
                                 <button
                                   onClick={handleGenerateSummary}
                                   disabled={isGeneratingSummary}
                                   className="col-span-2 py-5 bg-white/5 border border-white/10 text-white rounded-2xl font-black uppercase tracking-widest text-xs hover:bg-white/10 transition-all flex items-center justify-center gap-3 disabled:opacity-60"
                                 >
                                   {isGeneratingSummary ? <span className="material-symbols-outlined animate-spin text-xl">sync</span> : <span className="material-symbols-outlined text-xl">summarize</span>}
                                   {isGeneratingSummary ? 'Generating...' : 'Generate Study Summary'}
                                 </button>
                               </div>
                           </div>
                        )}

                        {(isGeneratingQuiz || isGeneratingExercise || isGeneratingSummary) && (
                           <div className="flex flex-col items-center justify-center text-center py-12">
                             <div className="w-20 h-20 rounded-3xl bg-blue-500/10 border border-blue-500/20 flex items-center justify-center mx-auto mb-6">
                               <span className="material-symbols-outlined text-4xl text-blue-400 animate-spin">sync</span>
                             </div>
                             <p className="text-blue-400 text-sm font-bold uppercase tracking-[0.3em] animate-pulse">
                               {isGeneratingQuiz ? 'Generating Quiz...' : isGeneratingExercise ? 'Generating Exercises...' : 'Generating Summary...'}
                             </p>
                           </div>
                          )}

                        {(generatedQuiz || generatedExercise || generatedSummary) && (
                            <div className="flex-1 flex flex-col animate-in slide-in-from-bottom-4 duration-500">
                              {[generatedQuiz, generatedExercise, generatedSummary].filter(Boolean).length > 1 && (
                                <div className="flex bg-white/5 p-1 rounded-xl border border-white/10 mb-6">
                                  {generatedQuiz && <button onClick={() => setActiveTab('quiz')} className={`flex-1 py-2 rounded-lg text-[10px] font-black uppercase tracking-widest transition-all ${activeTab === 'quiz' ? 'bg-blue-500 text-white' : 'text-white/40 hover:text-white'}`}>Quiz</button>}
                                  {generatedExercise && <button onClick={() => setActiveTab('exercise')} className={`flex-1 py-2 rounded-lg text-[10px] font-black uppercase tracking-widest transition-all ${activeTab === 'exercise' ? 'bg-primary text-white' : 'text-white/40 hover:text-white'}`}>Exercises</button>}
                                  {generatedSummary && <button onClick={() => setActiveTab('summary')} className={`flex-1 py-2 rounded-lg text-[10px] font-black uppercase tracking-widest transition-all ${activeTab === 'summary' ? 'bg-white/80 text-black' : 'text-white/40 hover:text-white'}`}>Summary</button>}
                                </div>
                              )}
                              <div className="flex-1 space-y-6 overflow-y-auto custom-scrollbar">
                                {(activeTab === 'quiz' || (!generatedExercise && !generatedSummary)) && generatedQuiz?.questions?.map((q: any, idx: number) => (
                                   <div key={idx} className="bg-white/5 rounded-3xl border border-white/10 p-8 shadow-lg">
                                     <p className="text-xl text-white font-light leading-relaxed mb-6">
                                       <span className="text-blue-400 font-bold mr-4 text-sm tracking-widest opacity-80">Q{idx + 1}</span>
                                       {safeText(q.question)}
                                     </p>
                                     <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                                       {q.options?.map((opt: any, oIdx: number) => (
                                         <div key={oIdx} className={`px-6 py-4 rounded-2xl border transition-all text-sm ${opt === q.correct_answer ? 'border-primary/40 bg-primary/10 text-primary font-bold' : 'border-white/5 bg-black/40 text-white/60'}`}>{safeText(opt)}</div>
                                       ))}
                                     </div>
                                   </div>
                                ))}
                                {(activeTab === 'exercise' || (!generatedQuiz && !generatedSummary)) && generatedExercise?.exercises?.map((rawEx: any, idx: number) => {
                                   const ex = normalizeExercise(rawEx);
                                   const body = safeText(ex.problem ?? ex.description ?? ex.instructions ?? ex.content);
                                   const solution = safeText(ex.solution ?? ex.answer);
                                   return (
                                   <div key={idx} className="bg-white/5 rounded-3xl border border-white/10 p-8 shadow-lg">
                                     <div className="flex items-center justify-between mb-4">
                                       <span className="text-primary font-bold text-sm tracking-widest opacity-80">EX{idx + 1}</span>
                                       {ex.difficulty && <span className="text-[10px] font-black uppercase tracking-wider text-white/30 bg-white/5 px-3 py-1 rounded-full">{safeText(ex.difficulty)}</span>}
                                     </div>
                                     <h3 className="text-xl text-white font-semibold mb-4">{safeText(ex.title || ex.exercise) || `Exercise ${idx + 1}`}</h3>
                                     {body && <p className="text-white/60 text-sm leading-relaxed whitespace-pre-line">{body}</p>}
                                     {solution && (
                                       <details className="mt-4 group">
                                         <summary className="cursor-pointer text-[10px] font-black uppercase tracking-widest text-primary/70 hover:text-primary">Show solution</summary>
                                         <p className="mt-2 text-white/70 text-sm leading-relaxed whitespace-pre-line border-l-2 border-primary/30 pl-4">{solution}</p>
                                       </details>
                                     )}
                                   </div>
                                   );
                                })}
                                {(activeTab === 'summary' || (!generatedQuiz && !generatedExercise)) && generatedSummary?.summaries?.map((s: any, idx: number) => (
                                   <div key={idx} className="bg-white/5 rounded-3xl border border-white/10 p-8 shadow-lg">
                                     <div className="flex items-center justify-between mb-4">
                                       <h3 className="text-lg text-white font-semibold">{safeText(s.title) || `Concept ${idx + 1}`}</h3>
                                       {s.fallback && <span className="text-[9px] font-black uppercase tracking-wider text-amber-300/70 bg-amber-500/10 px-3 py-1 rounded-full" title="Generated locally from the source text (LLM unavailable)">Extractive</span>}
                                     </div>
                                     <p className="text-white/70 text-sm leading-relaxed whitespace-pre-line">{safeText(s.summary) || 'No summary could be produced for this concept.'}</p>
                                   </div>
                                ))}
                              </div>

                              <div className="flex flex-col md:flex-row items-center gap-3 mt-6 pt-6 border-t border-white/10">
                                 <button onClick={handlePublish} className={`flex-1 w-full py-4 rounded-2xl font-black uppercase tracking-widest text-xs transition-all flex items-center justify-center gap-2 ${isValidated ? 'bg-primary text-on-primary' : 'bg-white text-black hover:scale-[1.02]'}`}>
                                   <span className="material-symbols-outlined">{isValidated ? 'verified' : 'publish'}</span>
                                   {isValidated ? 'Published' : 'Validate & Publish'}
                                 </button>
                                 <div className="flex w-full md:w-auto gap-3">
                                   <button onClick={handleGenerateQuiz} disabled={isGeneratingQuiz} className="flex-1 md:flex-none px-5 py-4 bg-blue-500/10 border border-blue-500/30 text-blue-400 rounded-2xl font-black uppercase tracking-widest text-xs hover:bg-blue-500/20 transition-all flex items-center justify-center gap-2 disabled:opacity-50">
                                     {isGeneratingQuiz ? <span className="material-symbols-outlined animate-spin text-sm">sync</span> : <span className="material-symbols-outlined text-sm">quiz</span>}
                                     {isGeneratingQuiz ? '...' : 'Regen Quiz'}
                                   </button>
                                   <button onClick={handleGenerateExercise} disabled={isGeneratingExercise} className="flex-1 md:flex-none px-5 py-4 bg-primary/10 border border-primary/30 text-primary rounded-2xl font-black uppercase tracking-widest text-xs hover:bg-primary/20 transition-all flex items-center justify-center gap-2 disabled:opacity-50">
                                     {isGeneratingExercise ? <span className="material-symbols-outlined animate-spin text-sm">sync</span> : <span className="material-symbols-outlined text-sm">assignment</span>}
                                     {isGeneratingExercise ? '...' : 'Regen Ex'}
                                   </button>
                                   <button onClick={handleGenerateSummary} disabled={isGeneratingSummary} className="flex-1 md:flex-none px-5 py-4 bg-white/5 border border-white/10 text-white rounded-2xl font-black uppercase tracking-widest text-xs hover:bg-white/10 transition-all flex items-center justify-center gap-2 disabled:opacity-50">
                                     {isGeneratingSummary ? <span className="material-symbols-outlined animate-spin text-sm">sync</span> : <span className="material-symbols-outlined text-sm">summarize</span>}
                                     {isGeneratingSummary ? '...' : 'Regen Sum'}
                                   </button>
                                   <button onClick={() => setShowChat(!showChat)} className={`flex-1 md:flex-none px-5 py-4 border rounded-2xl font-black uppercase tracking-widest text-xs transition-all flex items-center justify-center gap-2 ${showChat ? 'bg-blue-500/20 border-blue-500/50 text-blue-400' : 'bg-white/5 border-white/10 text-white hover:bg-white/10'}`}>
                                     <span className="material-symbols-outlined">chat</span>Refine
                                   </button>
                                 </div>
                              </div>
                            </div>
                        )}
                        
                        <ChatOverlay
                          isOpen={showChat}
                          onClose={() => setShowChat(false)}
                          messages={chatMessages}
                          onSendMessage={handleChatSubmit}
                          isRefining={isRefining}
                          input={chatInput}
                          onInputChange={(val) => setChatInput(val)}
                          onQuickAction={handleQuickAction}
                        />
                     </div>
                  ) : (
                    <>
                      <div className="flex flex-1 overflow-hidden z-10">
                    <div className="flex-1 border-r border-white/5 p-12 flex flex-col">
                      <div className="flex items-center gap-4 mb-10">
                        <div className="w-12 h-12 rounded-2xl bg-white/5 flex items-center justify-center border border-white/10">
                          <span className="material-symbols-outlined text-primary">folder_open</span>
                        </div>
                        <div>
                          <h2 className="text-xl font-bold text-white tracking-tight">Source Data & Research</h2>
                          <p className="text-[10px] text-on-surface-variant uppercase tracking-widest font-black opacity-60">Academic Assets ({files.length})</p>
                        </div>
                      </div>

                      {/* Staging Area — files awaiting graph build */}
                      {(stagedFiles.length > 0 || isStaging) && (
                        <div className="mb-6 rounded-3xl border border-amber-500/30 bg-amber-500/[0.06] p-5">
                          <div className="flex items-center justify-between mb-4">
                            <div className="flex items-center gap-3">
                              <span className="material-symbols-outlined text-amber-400">inventory_2</span>
                              <div>
                                <h3 className="text-sm font-black text-amber-300 uppercase tracking-widest">Staging Area</h3>
                                <p className="text-[9px] text-amber-200/50 uppercase tracking-widest font-bold">
                                  {isStaging ? 'Extracting…' : `${stagedFiles.length} file(s) awaiting graph build`}
                                </p>
                              </div>
                            </div>
                            {stagedFiles.length > 0 && (
                              <button
                                onClick={() => handleCommitStaged()}
                                disabled={isCommitting}
                                className="px-5 py-2.5 rounded-xl bg-amber-500 text-black font-black text-[10px] uppercase tracking-widest hover:brightness-110 transition-all flex items-center gap-2 disabled:opacity-50"
                              >
                                {isCommitting
                                  ? <span className="material-symbols-outlined animate-spin text-sm">sync</span>
                                  : <span className="material-symbols-outlined text-sm">hub</span>}
                                {isCommitting ? 'Building…'
                                  : selectedStageIds.size > 0 ? `Build Graph (${selectedStageIds.size})` : 'Build Graph (All)'}
                              </button>
                            )}
                          </div>
                          <div className="space-y-2 max-h-48 overflow-y-auto custom-scrollbar pr-2">
                            {stagedFiles.map((sf) => {
                              const isSel = selectedStageIds.has(sf.stage_id);
                              return (
                                <div
                                  key={sf.stage_id}
                                  onClick={() => toggleStageSelection(sf.stage_id)}
                                  className={`group flex items-center justify-between gap-3 rounded-xl border p-3 cursor-pointer transition-all
                                    ${isSel ? 'border-amber-400/60 bg-amber-500/10' : 'border-white/10 hover:bg-white/5'}`}
                                >
                                  <div className="flex items-center gap-3 min-w-0">
                                    <div className={`w-5 h-5 rounded border flex items-center justify-center shrink-0 ${isSel ? 'bg-amber-400 border-amber-400 text-black' : 'border-white/20'}`}>
                                      {isSel && <span className="material-symbols-outlined text-xs">check</span>}
                                    </div>
                                    <div className="min-w-0">
                                      <div className="text-xs font-bold text-white truncate max-w-[220px]">{sf.filename}</div>
                                      <div className="text-[9px] text-amber-200/40 uppercase tracking-widest font-bold">
                                        {sf.section_count} section{sf.section_count !== 1 ? 's' : ''} • {(sf.chars / 1000).toFixed(1)}k chars
                                      </div>
                                    </div>
                                  </div>
                                  <button
                                    onClick={(e) => { e.stopPropagation(); handleDiscardStaged(sf.stage_id); }}
                                    className="w-7 h-7 rounded-lg flex items-center justify-center bg-red-500/10 text-red-400 opacity-0 group-hover:opacity-100 transition-opacity hover:bg-red-500 hover:text-white shrink-0"
                                    title="Discard"
                                  >
                                    <span className="material-symbols-outlined text-sm">close</span>
                                  </button>
                                </div>
                              );
                            })}
                          </div>
                        </div>
                      )}

                      <div className="flex-1 space-y-4 overflow-y-auto custom-scrollbar pr-4">
                        {files.length === 0 ? (
                           <div className="h-full flex flex-col items-center justify-center text-white/20 border-2 border-dashed border-white/5 rounded-3xl p-8">
                            <span className="material-symbols-outlined text-6xl mb-4">upload_file</span>
                            <p className="text-xs font-bold uppercase tracking-widest">No assets ingested yet</p>
                          </div>
                        ) : (
                          files.map((file, idx) => {
                            const style = getIcon(file.type);
                            return (
                              <div
                                key={idx}
                                className={`group bg-white/5 rounded-2xl border p-4 flex items-center justify-between cursor-pointer transition-all duration-300
                                  ${isFileSelected(file) ? 'border-primary/50 shadow-[0_0_15px_rgba(76,174,84,0.15)] bg-white/10' : 'border-white/10 hover:bg-white/10'}`}
                                onClick={() => toggleFileSelection(file)}
                              >
                                <div className="flex items-center gap-4">
                                  <div className={`w-6 h-6 rounded border flex items-center justify-center transition-colors ${isFileSelected(file) ? 'bg-primary border-primary text-white' : 'border-white/20'}`}>
                                    {isFileSelected(file) && <span className="material-symbols-outlined text-sm">check</span>}
                                  </div>
                                  <div className={`w-10 h-10 rounded-xl flex items-center justify-center border ${style.color}`}>
                                    <span className="material-symbols-outlined text-xl">{style.icon}</span>
                                  </div>
                                  <div className="flex-1">
                                    <div className="text-xs font-bold text-white mb-0.5 truncate max-w-[300px]">{file.name}</div>
                                    <div className="text-[9px] text-white/40 uppercase tracking-widest font-bold">{file.size} • {file.date}</div>
                                  </div>
                                </div>
                                <button 
                                  onClick={(e) => { e.stopPropagation(); handleDeleteFile(file.id); }}
                                  className="w-8 h-8 rounded-lg flex items-center justify-center bg-red-500/10 text-red-400 opacity-0 group-hover:opacity-100 transition-opacity hover:bg-red-500 hover:text-white"
                                >
                                  <span className="material-symbols-outlined text-sm">delete</span>
                                </button>
                              </div>
                            );
                          })
                        )}
                      </div>
                    </div>
                    <div className="w-1/3 p-12 bg-white/[0.02] flex flex-col">
                      <div className="flex items-center gap-4 mb-10">
                        <div className="w-12 h-12 rounded-2xl bg-white/5 flex items-center justify-center border border-white/10">
                          <span className="material-symbols-outlined text-secondary">psychology_alt</span>
                        </div>
                        <div>
                          <h2 className="text-xl font-bold text-white tracking-tight">Neural Quizzes</h2>
                          <p className="text-[10px] text-on-surface-variant uppercase tracking-widest font-black opacity-60">Validation Metrics</p>
                        </div>
                      </div>
                      <div className="space-y-6">
                        {/* Real class content status (not mock) */}
                        <div>
                          <div className="flex justify-between items-center mb-3">
                            <span className="text-xs font-bold text-white/80">Source Assets Ingested</span>
                            <span className="text-[10px] font-black text-primary uppercase tracking-tighter">{files.length}</span>
                          </div>
                          <div className="h-1.5 w-full bg-white/5 rounded-full overflow-hidden">
                            <div className="h-full bg-primary rounded-full shadow-[0_0_8px_#4CAE54]" style={{ width: files.length > 0 ? '100%' : '0%' }}></div>
                          </div>
                        </div>
                        <div>
                          <div className="flex justify-between items-center mb-3">
                            <span className="text-xs font-bold text-white/80">Quiz Generated</span>
                            <span className="text-[10px] font-black text-white/60 uppercase tracking-tighter">{generatedQuiz?.questions?.length ? `${generatedQuiz.questions.length} Questions` : 'None yet'}</span>
                          </div>
                          <div className="h-1.5 w-full bg-white/5 rounded-full overflow-hidden">
                            <div className="h-full bg-primary rounded-full" style={{ width: generatedQuiz?.questions?.length ? '100%' : '0%' }}></div>
                          </div>
                        </div>
                        <div>
                          <div className="flex justify-between items-center mb-3">
                            <span className="text-xs font-bold text-white/80">Published to Class</span>
                            <span className={`text-[10px] font-black uppercase tracking-tighter ${isValidated ? 'text-primary' : 'text-white/30'}`}>{isValidated ? 'Published' : 'Draft'}</span>
                          </div>
                          <div className="h-1.5 w-full bg-white/5 rounded-full overflow-hidden">
                            <div className="h-full bg-primary rounded-full" style={{ width: isValidated ? '100%' : (generatedQuiz || generatedExercise ? '50%' : '0%') }}></div>
                          </div>
                        </div>
                      </div>
                    </div>
                  </div>
                  <div className="border-t border-white/5 p-8 bg-black/20 backdrop-blur-md flex items-center justify-between z-10">
                    <div className="flex items-center gap-6">
                      <div className="flex -space-x-2">
                        <div className="w-8 h-8 rounded-full border-2 border-[#08090a] bg-primary/20 flex items-center justify-center overflow-hidden">
                          <span className="material-symbols-outlined text-xs text-primary">person</span>
                        </div>
                        <div className="w-8 h-8 rounded-full border-2 border-[#08090a] bg-secondary/20 flex items-center justify-center overflow-hidden">
                          <span className="material-symbols-outlined text-xs text-secondary">person</span>
                        </div>
                        <div className="w-8 h-8 rounded-full border-2 border-[#08090a] bg-white/10 flex items-center justify-center">
                          <span className="text-[8px] font-black text-white/60">{studentCount}</span>
                        </div>
                      </div>
                      <span className="text-[10px] font-bold text-white/30 uppercase tracking-widest">{studentCount} Enrolled Student{studentCount === 1 ? '' : 's'}</span>
                    </div>
                    <div className="flex items-center gap-4">
                      <input 
                        type="file" 
                        id="asset-upload" 
                        multiple 
                        className="hidden" 
                        onChange={(e) => e.target.files && handleFileUpload(e.target.files)} 
                      />
                      <button 
                        onClick={() => document.getElementById('asset-upload')?.click()}
                        className="px-8 py-3.5 rounded-xl border border-white/10 hover:border-white/30 hover:bg-white/5 text-[11px] font-black uppercase tracking-[0.2em] text-white/70 transition-all"
                      >
                        Add Resources
                      </button>
                      <button 
                        onClick={() => setIsSynthesisMode(true)}
                        className="px-8 py-3.5 rounded-xl bg-blue-500 text-white font-black text-[11px] uppercase tracking-[0.2em] shadow-[0_0_20px_rgba(59,130,246,0.3)] transition-all flex items-center gap-3 hover:bg-blue-400"
                      >
                        <span className="material-symbols-outlined text-lg">auto_awesome</span>
                        Generate AI Content
                      </button>
                      <button onClick={() => fetchGraph()} className="px-8 py-3.5 rounded-xl bg-primary text-on-primary font-black text-[11px] uppercase tracking-[0.2em] neo-button-glow transition-all flex items-center gap-3">
                        <span className="material-symbols-outlined text-lg">hub</span>
                        View Master Connection
                      </button>
                    </div>
                  </div>
                  
                  {showGraph && (
                    <div ref={modalRef} className="absolute inset-0 z-50 bg-black/80 backdrop-blur-xl animate-in fade-in duration-300 rounded-[2.5rem] overflow-hidden">
                      <div className="absolute top-8 right-8 z-[60] flex items-center gap-4">
                        {!isGraphLoading && graphData.nodes.length > 0 && (
                          <button 
                            onClick={handleShareGraph}
                            className="px-6 py-3 rounded-xl bg-primary text-on-primary font-black text-[10px] uppercase tracking-widest flex items-center gap-2 hover:brightness-110 transition-all neo-button-glow shadow-[0_0_20px_rgba(76,174,84,0.4)]"
                          >
                            <span className="material-symbols-outlined text-lg">share</span>
                            Publish to Scholars
                          </button>
                        )}
                        <button 
                          onClick={() => setShowGraph(false)}
                          className="w-12 h-12 rounded-full bg-white/10 border border-white/20 flex items-center justify-center text-white/40 hover:text-white hover:bg-white/20 transition-all"
                        >
                          <span className="material-symbols-outlined">close</span>
                        </button>
                      </div>

                      {isGraphLoading ? (
                        <div className="h-full flex flex-col items-center justify-center">
                          <div className="w-20 h-20 rounded-3xl bg-primary/10 border border-primary/20 flex items-center justify-center mb-6 animate-pulse">
                            <span className="material-symbols-outlined text-4xl text-primary animate-spin">sync</span>
                          </div>
                          <p className="text-primary text-[10px] font-black uppercase tracking-[0.4em] animate-pulse">Engine is mapping nodes...</p>
                        </div>
                      ) : graphData.nodes.length === 0 ? (
                        <div className="h-full flex flex-col items-center justify-center text-center px-12">
                           <div className="w-16 h-16 rounded-full bg-white/5 flex items-center justify-center mb-6">
                            <span className="material-symbols-outlined text-white/20 text-3xl">cloud_off</span>
                          </div>
                          <h3 className="text-xl font-bold text-white mb-2 uppercase tracking-widest">Resonance Nodes not yet mapped</h3>
                          <p className="text-white/40 text-xs max-w-xs">Ingest more materials or select valid nodes to synthesize the spatial map.</p>
                          <button onClick={() => setShowGraph(false)} className="mt-8 px-6 py-3 bg-white/5 border border-white/10 rounded-xl text-[10px] font-black uppercase tracking-widest text-white/60 hover:text-white transition-all">Back to Dashboard</button>
                        </div>
                      ) : (
                        <>
                          <div className="absolute top-10 left-10 z-[60] pointer-events-none">
                            <div className="flex items-center gap-4 mb-2">
                              <div className="w-2 h-2 rounded-full bg-primary shadow-[0_0_10px_#4CAE54] animate-pulse"></div>
                              <span className="text-[10px] font-black tracking-[0.3em] text-primary uppercase">Master Spatial Map</span>
                            </div>
                            <h2 className="text-3xl font-black text-white/90 tracking-tighter uppercase">{resoclass.title}</h2>
                          </div>

                          <ErrorBoundary scope="connection map">
                          {/* Auto-size to this container like the dashboard's ResonanceField
                              (no measured width/height props — those re-renders are what
                              destabilised the force layout). Engine runs normally for a
                              fluid, spread-out, interactive graph. */}
                          <div className="absolute inset-0">
                          <ForceGraph3D
                            ref={graphRef}
                            graphData={graphData}
                            width={dimensions.width}
                            height={dimensions.height}
                            nodeLabel={(node: any) => `${node.label || node.id} — click to select for generation`}
                            nodeColor={(node: any) => {
                              if (selectedNode && node.id === selectedNode.id) return '#FFFFFF';
                              // Cyan = picked for content generation (matches edge-selection colour).
                              if (isNodeSelected(node.id)) return '#00E5FF';
                              // Global student-performance traffic light from the backend:
                              // red = high wrong-answer rate, yellow = shaky, green = healthy.
                              if (node.status === 'red') return '#FF3B30';
                              if (node.status === 'yellow') return '#FFD60A';
                              return '#39FF14';
                            }}
                            nodeVal={(node: any) => node.val || 10}
                            nodeOpacity={0.9}
                            linkColor={(link: any) => {
                              const key = `${link.source && typeof link.source === 'object' ? link.source.id : link.source}-${link.target && typeof link.target === 'object' ? link.target.id : link.target}`;
                              if (selectedEdges.has(key)) return '#00E5FF';
                              // Prerequisite edges (the learning order) stand out in amber;
                              // related/same-level links are a quiet sky tone.
                              if (link.relation === 'PREREQUISITE') return 'rgba(245, 158, 11, 0.7)';
                              if (link.relation === 'RELATED') return 'rgba(56, 189, 248, 0.3)';
                              return '#39FF14';
                            }}
                            linkOpacity={0.5}
                            // Directional arrow on each PREREQUISITE edge, pointing from the
                            // prerequisite concept to the one that depends on it — so the
                            // "learn this first → then that" order reads straight off the graph.
                            linkDirectionalArrowLength={(link: any) => {
                              const srcId = link.source && typeof link.source === 'object' ? link.source.id : link.source;
                              return (link.relation === 'PREREQUISITE' && String(srcId) === String(link.prerequisite_node)) ? 4.5 : 0;
                            }}
                            linkDirectionalArrowRelPos={1}
                            linkDirectionalArrowColor={() => 'rgba(245, 158, 11, 0.95)'}
                            linkWidth={(link: any) => {
                              const key = `${link.source && typeof link.source === 'object' ? link.source.id : link.source}-${link.target && typeof link.target === 'object' ? link.target.id : link.target}`;
                              return selectedEdges.has(key) ? 4 : 1.5;
                            }}
                            linkLabel={(link: any) => {
                              const score = link.value ? (link.value * 100).toFixed(1) : 0;
                              return `Resonance Score: ${score}% — click to select for relationship quiz`;
                            }}
                            linkDirectionalParticles={2}
                            linkDirectionalParticleSpeed={0.005}
                            linkDirectionalParticleWidth={2}
                            linkHoverPrecision={10}
                            backgroundColor="rgba(0,0,0,0)"
                            onNodeClick={(node: any) => { setSelectedNode(node); toggleNodeSelection(node.id); }}
                            onLinkClick={(link: any) => toggleEdgeSelection(link)}
                            onEngineStop={() => { try { graphRef.current?.zoomToFit(600, 120); } catch { /* graph may have unmounted */ } }}
                          />
                          </div>
                          </ErrorBoundary>

                          <NodeInfoPanel
                            selectedNode={selectedNode}
                            filteredGraphData={graphData}
                            onClose={() => setSelectedNode(null)}
                          >
                            {/* These children read selectedNode.id at RENDER time, but
                                React evaluates them in THIS parent before NodeInfoPanel
                                can bail on a null node — so guard here or null.id crashes
                                the whole view the moment the graph opens with nothing
                                selected. */}
                            {selectedNode && (
                            <div className="space-y-2">
                              <div className="flex items-center gap-2">
                                <button
                                  onClick={() => handleGenerateFromNode(selectedNode, 'quiz')}
                                  disabled={isGeneratingQuiz}
                                  className="flex-1 py-3 bg-blue-500/15 border border-blue-500/40 text-blue-300 text-[9px] font-black uppercase tracking-[0.2em] rounded-xl hover:bg-blue-500/25 transition-all disabled:opacity-50"
                                >
                                  Quiz
                                </button>
                                <button
                                  onClick={() => handleGenerateFromNode(selectedNode, 'exercise')}
                                  disabled={isGeneratingExercise}
                                  className="flex-1 py-3 bg-primary/15 border border-primary/40 text-primary text-[9px] font-black uppercase tracking-[0.2em] rounded-xl hover:bg-primary/25 transition-all disabled:opacity-50"
                                >
                                  Exercise
                                </button>
                              </div>
                              <button
                                onClick={() => toggleNodeSelection(selectedNode.id)}
                                className={`w-full py-2.5 text-[9px] font-black uppercase tracking-[0.2em] rounded-xl border transition-all ${isNodeSelected(selectedNode.id) ? 'bg-[#00E5FF]/15 border-[#00E5FF]/40 text-[#00E5FF]' : 'bg-white/5 border-white/15 text-white/50 hover:text-white/80'}`}
                              >
                                {isNodeSelected(selectedNode.id) ? '✓ In Selection — Remove' : 'Add to Selection'}
                              </button>
                            </div>
                            )}
                          </NodeInfoPanel>

                          <div className="absolute bottom-10 left-10 z-[60] flex items-center gap-6">
                            <div className="flex items-center gap-3 bg-black/40 px-4 py-2 rounded-full border border-white/5 backdrop-blur-md">
                              <span className="w-2.5 h-2.5 rounded-full bg-primary"></span>
                              <span className="text-[9px] font-bold text-white/40 uppercase tracking-widest">Cluster Synchronized</span>
                            </div>
                            <div className="text-[9px] font-bold text-white/20 uppercase tracking-widest">
                              {graphData.nodes.length} Nodes Mapped
                            </div>
                            {/* Performance legend */}
                            <div className="flex items-center gap-4 bg-black/40 px-4 py-2 rounded-full border border-white/5 backdrop-blur-md">
                              <span className="flex items-center gap-1.5"><span className="w-2 h-2 rounded-full bg-[#39FF14]"></span><span className="text-[9px] font-bold text-white/40 uppercase tracking-widest">OK</span></span>
                              <span className="flex items-center gap-1.5"><span className="w-2 h-2 rounded-full bg-[#FFD60A]"></span><span className="text-[9px] font-bold text-white/40 uppercase tracking-widest">Shaky</span></span>
                              <span className="flex items-center gap-1.5"><span className="w-2 h-2 rounded-full bg-[#FF3B30]"></span><span className="text-[9px] font-bold text-white/40 uppercase tracking-widest">Failing</span></span>
                            </div>
                          </div>

                          {/* Learning Path — the prerequisite order: where to start and
                              what to teach next. order[0] is the starting concept. */}
                          {learningPath.length > 0 && (
                            <div className="absolute top-28 left-10 z-[60] w-72 bg-black/50 border border-amber-500/25 rounded-2xl backdrop-blur-md overflow-hidden shadow-2xl">
                              <div className="px-4 py-3 border-b border-white/10 flex items-center gap-2">
                                <span className="material-symbols-outlined text-amber-400 text-base">route</span>
                                <span className="text-[10px] font-black text-white/70 uppercase tracking-widest">Learning Path</span>
                                <span className="ml-auto text-[8px] text-amber-300/50 uppercase tracking-widest font-black">prereq order</span>
                              </div>
                              <div className="max-h-[42vh] overflow-y-auto custom-scrollbar">
                                {learningPath.map((n: any, i: number) => (
                                  <button
                                    key={n.id}
                                    onClick={() => setSelectedNode(n)}
                                    className={`w-full flex items-center gap-3 px-4 py-2.5 text-left border-b border-white/5 last:border-0 transition-colors ${selectedNode && String(selectedNode.id) === String(n.id) ? 'bg-amber-500/10' : 'hover:bg-white/5'}`}
                                  >
                                    <span className={`shrink-0 w-6 h-6 rounded-full flex items-center justify-center text-[10px] font-black ${i === 0 ? 'bg-amber-400 text-black' : 'bg-white/10 text-white/50'}`}>{i + 1}</span>
                                    <span className="min-w-0">
                                      <span className="block text-[11px] text-white/80 truncate">{n.label || `Node ${n.id}`}</span>
                                      <span className="block text-[8px] uppercase tracking-widest font-black text-amber-300/50">{i === 0 ? '★ Start here' : (n.band || 'concept')}</span>
                                    </span>
                                  </button>
                                ))}
                              </div>
                            </div>
                          )}

                          {/* Struggling-concepts panel — global wrong-answer rate per concept */}
                          {(() => {
                            const struggling = graphData.nodes
                              .filter((n: any) => n.status === 'red' || n.status === 'yellow')
                              .sort((a: any, b: any) => (b.wrong_rate || 0) - (a.wrong_rate || 0));
                            if (struggling.length === 0) return null;
                            return (
                              <div className="absolute bottom-28 left-10 z-[60] w-72 bg-black/50 border border-white/10 rounded-2xl backdrop-blur-md overflow-hidden">
                                <div className="px-4 py-3 border-b border-white/10 flex items-center gap-2">
                                  <span className="material-symbols-outlined text-[#FF3B30] text-base">warning</span>
                                  <span className="text-[10px] font-black text-white/70 uppercase tracking-widest">Concepts Needing Attention</span>
                                </div>
                                <div className="max-h-60 overflow-y-auto custom-scrollbar">
                                  {struggling.map((n: any) => (
                                    <button
                                      key={n.id}
                                      onClick={() => setSelectedNode(n)}
                                      className="w-full flex items-center justify-between gap-3 px-4 py-2.5 hover:bg-white/5 transition-colors text-left"
                                    >
                                      <span className="flex items-center gap-2 min-w-0">
                                        <span className={`w-2 h-2 rounded-full shrink-0 ${n.status === 'red' ? 'bg-[#FF3B30]' : 'bg-[#FFD60A]'}`}></span>
                                        <span className="text-[11px] text-white/70 truncate">{n.label || `Node ${n.id}`}</span>
                                      </span>
                                      <span className="text-[10px] font-mono font-bold text-white/40 shrink-0">
                                        {Math.round((n.wrong_rate || 0) * 100)}% · {n.attempts || 0}
                                      </span>
                                    </button>
                                  ))}
                                </div>
                              </div>
                            );
                          })()}

                          {/* Unified selection toolbar — generate from concepts AND
                              relationships together (the backend merges both). */}
                          {(selectedNodeIds.size > 0 || selectedEdges.size > 0) && (
                            <div className="absolute top-10 right-10 z-[60] flex items-center gap-3 bg-[#00E5FF]/10 border border-[#00E5FF]/40 px-5 py-3 rounded-2xl backdrop-blur-md">
                              <span className="material-symbols-outlined text-[#00E5FF] text-lg">hub</span>
                              <span className="text-[10px] font-black text-[#00E5FF] uppercase tracking-widest">
                                {selectedNodeIds.size > 0 && `${selectedNodeIds.size} concept${selectedNodeIds.size > 1 ? 's' : ''}`}
                                {selectedNodeIds.size > 0 && selectedEdges.size > 0 && ' + '}
                                {selectedEdges.size > 0 && `${selectedEdges.size} relationship${selectedEdges.size > 1 ? 's' : ''}`}
                                {' selected'}
                              </span>
                              <button
                                onClick={() => handleGenerateQuiz()}
                                disabled={isGeneratingQuiz}
                                className="ml-2 px-3 py-1.5 bg-[#00E5FF]/20 hover:bg-[#00E5FF]/30 text-[#00E5FF] rounded-lg text-[9px] font-black uppercase tracking-widest transition-all disabled:opacity-50"
                              >
                                {isGeneratingQuiz ? '…' : 'Quiz'}
                              </button>
                              <button
                                onClick={() => handleGenerateExercise()}
                                disabled={isGeneratingExercise}
                                className="px-3 py-1.5 bg-[#00E5FF]/20 hover:bg-[#00E5FF]/30 text-[#00E5FF] rounded-lg text-[9px] font-black uppercase tracking-widest transition-all disabled:opacity-50"
                              >
                                {isGeneratingExercise ? '…' : 'Exercise'}
                              </button>
                              <button
                                onClick={() => { setSelectedNodeIds(new Set()); setSelectedEdges(new Set()); }}
                                className="px-2 py-1.5 text-white/40 hover:text-white/80 text-[9px] font-bold uppercase tracking-widest transition-all"
                              >
                                Clear
                              </button>
                            </div>
                          )}
                        </>
                      )}
                    </div>
                  )}
                </>
              )}
                </div>
              </div>
            </div>
          </main>
        </div>

        <div className="fixed bottom-8 left-1/2 -translate-x-1/2 glass-panel border-white/10 px-10 py-3.5 rounded-2xl flex items-center gap-8 z-40 bg-black/40">
          <div className="flex items-center gap-3">
            <div className={`w-2.5 h-2.5 rounded-full ${engineStats.status === 'online' ? 'bg-primary shadow-[0_0_10px_#4CAE54] animate-pulse' : 'bg-red-500 shadow-[0_0_10px_#ef4444]'}`}></div>
            <span className={`text-[11px] uppercase tracking-[0.25em] font-black ${engineStats.status === 'online' ? 'text-primary' : 'text-red-400'}`}>{engineStats.status === 'online' ? 'Engine Online' : 'Engine Offline'}</span>
          </div>
          <div className="h-5 w-px bg-white/10"></div>
          <div className="flex items-center gap-6">
            {/* THIS room's counts, not the global engine total (which made an empty
                resoclass look populated). Use the loaded room graph when available,
                else derive the concept count from this room's committed assets. */}
            <span className="text-[10px] uppercase tracking-[0.15em] text-white/50 font-bold">Active Nodes: {graphData.nodes.length > 0 ? graphData.nodes.length : files.reduce((acc, f) => acc + (Array.isArray(f.nodeIds) ? f.nodeIds.length : 0), 0)}</span>
            <span className="text-[10px] uppercase tracking-[0.15em] text-white/50 font-bold">Edges: {graphData.links.length}</span>
          </div>
        </div>
      </div>
    </ProtectedRoute>
  );
}
