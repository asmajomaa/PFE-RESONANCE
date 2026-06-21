import React, { useEffect, useState, useRef } from "react";
import { Link, useParams, useNavigate, useLocation } from "react-router-dom";
import UserDropdown from "@/components/UserDropdown";
import ProtectedRoute from "@/components/Auth/ProtectedRoute";
import ChatOverlay from "@/components/ChatOverlay";
import { sanitizeAIResponse } from "@/utils/sanitizeResponse";
import ForceGraph3D from "react-force-graph-3d";
import NodeInfoPanel from "@/components/NodeInfoPanel";
import TeacherSidebar from "@/components/TeacherSidebar";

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
  const [chatMessages, setChatMessages] = useState<{role: string, content: string}[]>([]);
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
  const [modalDimensions, setModalDimensions] = useState({ width: 1100, height: 700 });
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

  useEffect(() => {
    if (showGraph && graphRef.current && graphData.links.length > 0) {
      graphRef.current.d3Force('link').distance((link: any) => {
        const baseDist = 150;
        const strength = link.value || 0.5;
        return Math.max(45, baseDist * (1.5 - strength));
      });
      graphRef.current.d3ReheatSimulation();
    }
  }, [showGraph, graphData]);
  
  // Track dynamic dimensions of the absolute container modal
  useEffect(() => {
    if (showGraph && modalRef.current) {
      const updateSize = () => {
        if (modalRef.current) {
          const rect = modalRef.current.getBoundingClientRect();
          setModalDimensions({
            width: rect.width || 1100,
            height: rect.height || 700
          });
        }
      };
      
      // Measure after the open animation finishes (~500ms) so the bounding box
      // is the final, un-scaled size — measuring mid-animation gives a shrunken
      // box that can leave the WebGL canvas effectively zero-area / off-screen.
      const t1 = setTimeout(updateSize, 150);
      const t2 = setTimeout(updateSize, 550);

      window.addEventListener('resize', updateSize);
      return () => {
        clearTimeout(t1);
        clearTimeout(t2);
        window.removeEventListener('resize', updateSize);
      };
    }
  }, [showGraph, isGraphLoading, graphData]);

  useEffect(() => {
    const savedClasses = localStorage.getItem('reso_classes');
    if (savedClasses) {
      try {
        const classes = JSON.parse(savedClasses);
        const found = classes.find((c: any) => String(c.id) === String(id));
        setResoclass(found || { title: "Class", id });
      } catch { setResoclass({ title: "Class", id }); }
    } else {
      setResoclass({ title: "Class", id });
    }

    // Real enrolled-student count from the backend (replaces the hardcoded "12").
    const API = import.meta.env.VITE_API_URL || 'http://localhost:8000';
    fetch(`${API}/rooms`)
      .then(r => r.ok ? r.json() : null)
      .then(d => {
        const room = (d?.rooms || []).find((rm: any) => String(rm.id) === String(id) || (rm.name && resoclass?.title && rm.name === resoclass.title));
        if (room) setStudentCount((room.students || []).length);
      })
      .catch(() => {});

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
              size: '',
              date: new Date().toLocaleDateString('en-US', { month: 'short', day: '2-digit', year: 'numeric' }),
              type: a.filename?.split('.').pop()?.toLowerCase() || 'file',
              band: a.band
            }));
            setFiles(backendFiles);
            localStorage.setItem(`reso_assets_${id}`, JSON.stringify(backendFiles));
            return;
          }
        }
      } catch (e) {
        console.error('Failed to fetch assets from backend:', e);
      }
      // Fallback: load from localStorage if backend returned nothing
      const savedAssets = localStorage.getItem(`reso_assets_${id}`);
      if (savedAssets) {
        try {
          const parsed = JSON.parse(savedAssets);
          if (Array.isArray(parsed) && parsed.length > 0) {
            setFiles(parsed);
          } else {
            setFiles([]);
          }
        } catch (e) {
          console.error('Failed to load assets from localStorage');
          setFiles([]);
        }
      } else {
        setFiles([]);
      }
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
      await loadStagedFiles();
    } finally {
      setIsStaging(false);
    }
  };

  const loadStagedFiles = async () => {
    try {
      const res = await fetch(`${API_URL}/stage?room_id=${id}`);
      if (res.ok) {
        const data = await res.json();
        setStagedFiles(data.staged || []);
      }
    } catch { /* backend offline — staging area stays empty */ }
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

  const handleCommitStaged = async () => {
    const ids = selectedStageIds.size > 0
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
            size: '—',
            date: new Date().toLocaleDateString('en-US', { month: 'short', day: '2-digit', year: 'numeric' }),
            type: a.filename?.split('.').pop()?.toLowerCase() || 'file',
            band: a.band,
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

  const handleDeleteFile = (fileId: number | string) => {
    const updated = files.filter(f => String(f.id) !== String(fileId));
    setFiles(updated);
    localStorage.setItem(`reso_assets_${id}`, JSON.stringify(updated));
    
    const newSelected = new Set(Array.from(selectedNodeIds).filter(sid => String(sid) !== String(fileId)));
    setSelectedNodeIds(newSelected as Set<any>);
  };

  const toggleFileSelection = (fileId: number | string) => {
    const newSelected = new Set(selectedNodeIds);
    let found = false;
    for (let item of newSelected) {
      if (String(item) === String(fileId)) {
        newSelected.delete(item);
        found = true;
        break;
      }
    }
    if (!found) {
      newSelected.add(fileId as any);
    }
    setSelectedNodeIds(newSelected);
  };

  useEffect(() => {
    if (id) {
      localStorage.setItem(`reso_selected_${id}`, JSON.stringify(Array.from(selectedNodeIds)));
    }
  }, [selectedNodeIds, id]);

  const toggleEdgeSelection = (link: any) => {
    const src = typeof link.source === 'object' ? link.source.id : link.source;
    const tgt = typeof link.target === 'object' ? link.target.id : link.target;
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

  const handleGenerateQuiz = async () => {
    const useEdges = selectedEdges.size > 0;
    if (!useEdges && selectedNodeIds.size === 0) {
      alert("Select at least one file (concept) — or click edges in the graph to generate a relationship quiz.");
      return;
    }
    setIsGeneratingQuiz(true);
    setActiveTab('quiz');
    setMode('quiz');
    try {
      // Edge selection takes precedence → relationship-focused quiz
      const query = useEdges
        ? `edge_ids=${Array.from(selectedEdges).join(',')}`
        : `node_ids=${Array.from(selectedNodeIds).join(',')}`;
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
    const useEdges = selectedEdges.size > 0;
    if (!useEdges && selectedNodeIds.size === 0) {
      alert("Select at least one file (concept) — or click edges in the graph to generate relationship exercises.");
      return;
    }
    setIsGeneratingExercise(true);
    setActiveTab('exercise');
    setMode('exercises');
    try {
      const query = useEdges
        ? `edge_ids=${Array.from(selectedEdges).join(',')}`
        : `node_ids=${Array.from(selectedNodeIds).join(',')}`;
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
            setGraphData(nData);
            return;
          }
          // Selection no longer matches this room — drop it and show the full class.
          setSelectedNodeIds(new Set());
          localStorage.removeItem(`reso_selected_${id}`);
        } catch { /* fall through to the full room graph */ }
      }

      setGraphData(roomData);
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

  const handleChatSubmit = async () => {
    if (!chatInput.trim()) return;
    const userFeedback = chatInput.trim();
    const newMsg = { role: 'user', content: userFeedback };
    setChatMessages(prev => [...prev, newMsg]);
    setChatInput('');
    setIsRefining(true);
    setIsValidated(false);

    try {
      // FREE surgical editing — no LLM call. The local regex refiner applies
      // the exact edit (remove/reorder/fix answer/rewrite) to the current artifact.
      const currentContent = mode === 'quiz' ? generatedQuiz : generatedExercise;
      if (!currentContent) {
        setChatMessages(prev => [...prev, { role: 'system', content: 'Generate content first, then I can refine it.' }]);
        return;
      }

      const res = await fetch(`${API_URL}/content/refine`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          mode: mode === 'quiz' ? 'quiz' : 'exercises',
          instruction: userFeedback,
          content: currentContent,
        }),
      });

      if (res.ok) {
        const result = await res.json();
        if (result.applied) {
          if (mode === 'quiz') setGeneratedQuiz(result.content);
          else setGeneratedExercise(result.content);
          setChatMessages(prev => [...prev, { role: 'system', content: `✅ ${result.message}` }]);
        } else {
          // Couldn't parse as a free edit — surface the supported-commands help
          setChatMessages(prev => [...prev, { role: 'system', content: `⚠️ ${result.message}` }]);
        }
      } else {
        setChatMessages(prev => [...prev, { role: 'system', content: 'Refinement service unavailable. Please try again.' }]);
      }
    } catch (err) {
      console.error("Content refinement failed:", err);
      setChatMessages(prev => [...prev, { role: 'system', content: 'Could not reach the refinement service — please try again.' }]);
    } finally {
      setIsRefining(false);
    }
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
                                       {q.question}
                                     </p>
                                     <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                                       {q.options?.map((opt: string, oIdx: number) => (
                                         <div key={oIdx} className={`px-6 py-4 rounded-2xl border transition-all text-sm ${opt === q.correct_answer ? 'border-primary/40 bg-primary/10 text-primary font-bold' : 'border-white/5 bg-black/40 text-white/60'}`}>{opt}</div>
                                       ))}
                                     </div>
                                   </div>
                                ))}
                                {(activeTab === 'exercise' || (!generatedQuiz && !generatedSummary)) && generatedExercise?.exercises?.map((ex: any, idx: number) => (
                                   <div key={idx} className="bg-white/5 rounded-3xl border border-white/10 p-8 shadow-lg">
                                     <div className="flex items-center justify-between mb-4">
                                       <span className="text-primary font-bold text-sm tracking-widest opacity-80">EX{idx + 1}</span>
                                       {ex.difficulty && <span className="text-[10px] font-black uppercase tracking-wider text-white/30 bg-white/5 px-3 py-1 rounded-full">{ex.difficulty}</span>}
                                     </div>
                                     <h3 className="text-xl text-white font-semibold mb-4">{ex.title || ex.exercise || `Exercise ${idx + 1}`}</h3>
                                     <p className="text-white/60 text-sm leading-relaxed">{ex.problem || ex.description || ex.instructions || ex.content}</p>
                                   </div>
                                ))}
                                {(activeTab === 'summary' || (!generatedQuiz && !generatedExercise)) && generatedSummary?.summaries?.map((s: any, idx: number) => (
                                   <div key={idx} className="bg-white/5 rounded-3xl border border-white/10 p-8 shadow-lg">
                                     <div className="flex items-center justify-between mb-4">
                                       <h3 className="text-lg text-white font-semibold">{s.title || `Concept ${idx + 1}`}</h3>
                                       {s.fallback && <span className="text-[9px] font-black uppercase tracking-wider text-amber-300/70 bg-amber-500/10 px-3 py-1 rounded-full" title="Generated locally from the source text (LLM unavailable)">Extractive</span>}
                                     </div>
                                     <p className="text-white/70 text-sm leading-relaxed whitespace-pre-line">{s.summary || 'No summary could be produced for this concept.'}</p>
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
                                onClick={handleCommitStaged}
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
                                  ${Array.from(selectedNodeIds).some(sid => String(sid) === String(file.id)) ? 'border-primary/50 shadow-[0_0_15px_rgba(76,174,84,0.15)] bg-white/10' : 'border-white/10 hover:bg-white/10'}`}
                                onClick={() => toggleFileSelection(file.id)}
                              >
                                <div className="flex items-center gap-4">
                                  <div className={`w-6 h-6 rounded border flex items-center justify-center transition-colors ${Array.from(selectedNodeIds).some(sid => String(sid) === String(file.id)) ? 'bg-primary border-primary text-white' : 'border-white/20'}`}>
                                    {Array.from(selectedNodeIds).some(sid => String(sid) === String(file.id)) && <span className="material-symbols-outlined text-sm">check</span>}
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
                    <div ref={modalRef} className="absolute inset-0 z-50 bg-black/80 backdrop-blur-xl animate-in zoom-in duration-500 rounded-[2.5rem] overflow-hidden">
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

                          <ForceGraph3D
                            ref={graphRef}
                            key={`graph-${id}`}
                            graphData={graphData}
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
                              const key = `${typeof link.source === 'object' ? link.source.id : link.source}-${typeof link.target === 'object' ? link.target.id : link.target}`;
                              return selectedEdges.has(key) ? '#00E5FF' : '#39FF14';
                            }}
                            linkOpacity={0.25}
                            linkWidth={(link: any) => {
                              const key = `${typeof link.source === 'object' ? link.source.id : link.source}-${typeof link.target === 'object' ? link.target.id : link.target}`;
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
                            width={modalDimensions.width}
                            height={modalDimensions.height}
                          />

                          <NodeInfoPanel
                            selectedNode={selectedNode}
                            filteredGraphData={graphData}
                            onClose={() => setSelectedNode(null)}
                          >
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

                          {/* Struggling-concepts panel — global wrong-answer rate per concept */}
                          {(() => {
                            const struggling = graphData.nodes
                              .filter((n: any) => n.status === 'red' || n.status === 'yellow')
                              .sort((a: any, b: any) => (b.wrong_rate || 0) - (a.wrong_rate || 0));
                            if (struggling.length === 0) return null;
                            return (
                              <div className="absolute top-10 left-10 z-[60] w-72 bg-black/50 border border-white/10 rounded-2xl backdrop-blur-md overflow-hidden">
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

                          {/* Node-selection toolbar — concept-based generation from graph picks */}
                          {selectedNodeIds.size > 0 && (
                            <div className="absolute top-10 right-10 z-[60] flex items-center gap-3 bg-[#00E5FF]/10 border border-[#00E5FF]/40 px-5 py-3 rounded-2xl backdrop-blur-md">
                              <span className="material-symbols-outlined text-[#00E5FF] text-lg">hub</span>
                              <span className="text-[10px] font-black text-[#00E5FF] uppercase tracking-widest">
                                {selectedNodeIds.size} node{selectedNodeIds.size > 1 ? 's' : ''} selected
                              </span>
                              <button
                                onClick={() => handleGenerateQuiz()}
                                disabled={isGeneratingQuiz}
                                className="ml-2 px-3 py-1.5 bg-[#00E5FF]/20 hover:bg-[#00E5FF]/30 text-[#00E5FF] rounded-lg text-[9px] font-black uppercase tracking-widest transition-all disabled:opacity-50"
                              >
                                Quiz
                              </button>
                              <button
                                onClick={() => handleGenerateExercise()}
                                disabled={isGeneratingExercise}
                                className="px-3 py-1.5 bg-[#00E5FF]/20 hover:bg-[#00E5FF]/30 text-[#00E5FF] rounded-lg text-[9px] font-black uppercase tracking-widest transition-all disabled:opacity-50"
                              >
                                Exercise
                              </button>
                              <button
                                onClick={() => setSelectedNodeIds(new Set())}
                                className="px-2 py-1.5 text-white/40 hover:text-white/80 text-[9px] font-bold uppercase tracking-widest transition-all"
                              >
                                Clear
                              </button>
                            </div>
                          )}

                          {/* Edge-selection toolbar — relationship-based generation */}
                          {selectedEdges.size > 0 && (
                            <div className={`absolute ${selectedNodeIds.size > 0 ? 'top-28' : 'top-10'} right-10 z-[60] flex items-center gap-3 bg-[#00E5FF]/10 border border-[#00E5FF]/40 px-5 py-3 rounded-2xl backdrop-blur-md`}>
                              <span className="material-symbols-outlined text-[#00E5FF] text-lg">share</span>
                              <span className="text-[10px] font-black text-[#00E5FF] uppercase tracking-widest">
                                {selectedEdges.size} relationship{selectedEdges.size > 1 ? 's' : ''} selected
                              </span>
                              <button
                                onClick={() => handleGenerateQuiz()}
                                disabled={isGeneratingQuiz}
                                className="ml-2 px-3 py-1.5 bg-[#00E5FF]/20 hover:bg-[#00E5FF]/30 text-[#00E5FF] rounded-lg text-[9px] font-black uppercase tracking-widest transition-all disabled:opacity-50"
                              >
                                Quiz
                              </button>
                              <button
                                onClick={() => handleGenerateExercise()}
                                disabled={isGeneratingExercise}
                                className="px-3 py-1.5 bg-[#00E5FF]/20 hover:bg-[#00E5FF]/30 text-[#00E5FF] rounded-lg text-[9px] font-black uppercase tracking-widest transition-all disabled:opacity-50"
                              >
                                Exercise
                              </button>
                              <button
                                onClick={() => setSelectedEdges(new Set())}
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
            <span className="text-[10px] uppercase tracking-[0.15em] text-white/50 font-bold">Active Nodes: {engineStats.nodes}</span>
            <span className="text-[10px] uppercase tracking-[0.15em] text-white/50 font-bold">Edges: {engineStats.edges}</span>
          </div>
        </div>
      </div>
    </ProtectedRoute>
  );
}
