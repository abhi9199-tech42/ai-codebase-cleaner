'use client';

import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { Badge } from '@/components/ui/badge';
import { GitGraph, RefreshCw, Filter, Search, FileCode2, X } from 'lucide-react';
import { useCallback, useEffect, useMemo, useState } from 'react';
import { api } from '@/lib/api';
import ObsidianGraph, {
  type GraphEdge,
  type GraphNode,
} from '@/components/graph/obsidian-graph';

interface GraphData {
  project_id?: string;
  node_count: number;
  edge_count: number;
  nodes?: GraphNode[];
  edges?: GraphEdge[];
}

const edgeFilters: Array<'All' | 'Certain' | 'Inferred'> = ['All', 'Certain', 'Inferred'];

const TYPE_LABELS: Record<string, string> = {
  project: 'Project',
  folder: 'Folder',
  file: 'File',
  api_endpoint: 'API Endpoint',
  class: 'Class',
  function: 'Function',
  method: 'Method',
  database: 'Database',
  external_service: 'External Service',
  dependency: 'Dependency',
};

const TYPE_COLORS: Record<string, string> = {
  project: 'bg-[#a78bfa]',
  folder: 'bg-[#60a5fa]',
  file: 'bg-[#34d399]',
  api_endpoint: 'bg-[#f472b6]',
  class: 'bg-[#fbbf24]',
  function: 'bg-[#fb923c]',
  method: 'bg-[#22d3ee]',
  database: 'bg-[#f87171]',
  external_service: 'bg-[#94a3b8]',
  dependency: 'bg-[#c084fc]',
};

async function loadGraphData(projectId: string): Promise<GraphData> {
  try {
    return (await api.getGraph(projectId)) as GraphData;
  } catch {
    return { node_count: 0, edge_count: 0, nodes: [], edges: [] };
  }
}

export default function ArchitectureGraph() {
  const [project, setProject] = useState<{ public_id: string; name: string } | null>(
    null,
  );
  const [graph, setGraph] = useState<GraphData>({
    node_count: 0,
    edge_count: 0,
    nodes: [],
    edges: [],
  });
  const [loading, setLoading] = useState(true);
  const [filter, setFilter] = useState<'All' | 'Certain' | 'Inferred'>('All');
  const [refreshing, setRefreshing] = useState(false);
  const [searchQuery, setSearchQuery] = useState('');
  const [openFile, setOpenFile] = useState<{ path: string; full_path?: string; content: string } | null>(null);
  const [fileLoading, setFileLoading] = useState(false);
  const [fileError, setFileError] = useState<string | null>(null);
  const [editors, setEditors] = useState<Array<{ id: string; name: string }> | null>(null);
  const [showEditorPicker, setShowEditorPicker] = useState(false);
  const [editorStatus, setEditorStatus] = useState<string | null>(null);

  const handleAskEditor = async () => {
    setEditorStatus(null);
    setShowEditorPicker((v) => !v);
    if (!editors) {
      try {
        const res = await api.getEditors();
        setEditors(res.editors || []);
      } catch (err) {
        setEditorStatus(`Failed to detect editors: ${(err as Error).message}`);
      }
    }
  };

  const handleLaunchEditor = async (editorId: string) => {
    if (!project || !openFile) return;
    try {
      const res = (await api.openInEditor(project.public_id, openFile.path, editorId)) as {
        editor?: string;
      };
      setEditorStatus(`Opened in ${res.editor || editorId}`);
      setShowEditorPicker(false);
    } catch (err) {
      setEditorStatus(`Failed: ${(err as Error).message}`);
    }
  };

  const handleOpenFile = useCallback(
    async (filePath: string) => {
      if (!project) return;
      setFileLoading(true);
      setFileError(null);
      try {
        const res = await api.getFileContent(project.public_id, filePath);
        setOpenFile(res);
      } catch (err) {
        setFileError((err as Error).message);
      } finally {
        setFileLoading(false);
      }
    },
    [project],
  );

  useEffect(() => {
    api
      .getProjects()
      .then((list: any) => {
        const projects = list.projects || list || [];
        if (projects[0]) {
          setProject({ public_id: projects[0].public_id, name: projects[0].name });
          return loadGraphData(projects[0].public_id);
        }
        return { node_count: 0, edge_count: 0, nodes: [], edges: [] };
      })
      .then((g) => {
        setGraph(g);
        setLoading(false);
      })
      .catch(() => setLoading(false));
  }, []);

  const handleRefresh = async () => {
    if (!project) return;
    setRefreshing(true);
    try {
      await api.runDetection(project.public_id);
      setGraph(await loadGraphData(project.public_id));
    } catch (err) {
      alert(`Detection run failed: ${(err as Error).message}`);
    } finally {
      setRefreshing(false);
    }
  };

  const nodes = useMemo(() => graph.nodes ?? [], [graph]);
  const edges = useMemo(() => graph.edges ?? [], [graph]);

  const countsByType = useMemo(() => {
    const counts = new Map<string, number>();
    for (const n of nodes) counts.set(n.node_type, (counts.get(n.node_type) || 0) + 1);
    return Array.from(counts.entries()).sort((a, b) => b[1] - a[1]);
  }, [nodes]);

  const visibleEdgeCount = useMemo(() => {
    if (filter === 'All') return edges.length;
    return edges.filter(
      (e) =>
        (e.confidence || '').toLowerCase() === (filter === 'Certain' ? 'certain' : 'inferred'),
    ).length;
  }, [edges, filter]);

  return (
    <div className="space-y-6">
      {!project && !loading && (
        <Card className="p-6 border-linear-hairline bg-linear-surface1">
          <CardHeader className="pb-4">
            <CardTitle className="text-sm font-semibold text-linear-ink uppercase tracking-wider">
              No project imported
            </CardTitle>
          </CardHeader>
          <CardContent>
            <p className="text-linear-inkSubtle text-sm">
              Import a Python project first to view its architecture graph.
            </p>
          </CardContent>
        </Card>
      )}

      {project && !loading && (
        <>
          <div className="flex flex-col md:flex-row md:items-start md:justify-between gap-4">
            <div className="min-w-0">
              <h1 className="font-display text-2xl font-semibold text-linear-ink tracking-tight">
                Architecture Graph
              </h1>
              <p className="text-linear-inkMuted text-sm">
                Interactive dependency graph of{' '}
                <span className="font-mono">{project.name}</span> · {graph.node_count} nodes ·{' '}
                {visibleEdgeCount} edges
              </p>
            </div>
            <div className="flex items-center gap-2 flex-wrap">
              <button
                onClick={handleRefresh}
                disabled={refreshing}
                className="btn-secondary size-sm flex items-center whitespace-nowrap shrink-0 w-max"
              >
                <RefreshCw className={`w-4 h-4 mr-1 ${refreshing ? 'animate-spin' : ''}`} />
                {refreshing ? 'Re-scanning…' : 'Re-scan'}
              </button>
              <div className="relative">
                <Search className="w-3.5 h-3.5 text-linear-inkSubtle absolute left-2.5 top-1/2 -translate-y-1/2 pointer-events-none" />
                <input
                  type="text"
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  placeholder="Search file in graph..."
                  className="pl-8 pr-3 py-1 text-xs rounded-md bg-linear-surface1 border border-linear-hairline text-linear-ink placeholder:text-linear-inkSubtle focus:outline-none focus:border-linear-primary w-56"
                />
              </div>
              <div className="flex items-center gap-1 px-2 py-1 rounded-md border border-linear-hairline bg-linear-surface1 shrink-0">
                <Filter className="w-3 h-3 text-linear-inkTertiary mr-1" />
                {edgeFilters.map((f) => (
                  <button
                    key={f}
                    onClick={() => setFilter(f)}
                    className={`px-2 py-0.5 rounded-md text-[10px] font-medium transition-colors ${
                      f === filter
                        ? 'bg-linear-primary text-white'
                        : 'text-linear-inkSubtle hover:text-linear-ink hover:bg-linear-surface2'
                    }`}
                  >
                    {f}
                  </button>
                ))}
              </div>
            </div>
          </div>

          {searchQuery.trim() && (
            <Card className="p-4">
              <div className="text-xs font-semibold text-linear-inkSubtle uppercase tracking-wider mb-2">
                Matching Files ({nodes.filter((n) => (n.node_type || '').toLowerCase() === 'file' && ((n as { file_path?: string }).file_path || n.label || '').toLowerCase().includes(searchQuery.trim().toLowerCase())).length})
              </div>
              <div className="max-h-44 overflow-y-auto divide-y divide-linear-hairline">
                {nodes
                  .filter(
                    (n) =>
                      (n.node_type || '').toLowerCase() === 'file' &&
                      ((n as { file_path?: string }).file_path || n.label || '').toLowerCase().includes(searchQuery.trim().toLowerCase()),
                  )
                  .slice(0, 30)
                  .map((n) => {
                    const filePath = (n as { file_path?: string }).file_path || n.label;
                    return (
                      <button
                        key={n.id}
                        onClick={() => handleOpenFile(filePath)}
                        className="w-full flex items-center justify-between py-2 px-2 text-left text-xs text-linear-ink hover:bg-linear-surface2 rounded transition-colors"
                      >
                        <span className="flex items-center gap-2 font-mono truncate">
                          <FileCode2 className="w-3.5 h-3.5 text-[#34d399] shrink-0" />
                          {filePath}
                        </span>
                        <span className="text-[11px] text-linear-primary shrink-0 ml-2">Open</span>
                      </button>
                    );
                  })}
              </div>
            </Card>
          )}

          <Card className="p-0 overflow-hidden">
            <CardHeader className="px-6 pb-4 border-b border-linear-hairline">
              <div className="flex items-center justify-between flex-wrap gap-2">
                <div className="flex items-center gap-2">
                  <GitGraph className="w-5 h-5 text-linear-primary" />
                  <CardTitle className="text-sm font-semibold text-linear-ink uppercase tracking-wider">
                    Codebase Dependency Graph
                  </CardTitle>
                </div>
                <div className="flex items-center gap-2">
                  <Badge variant="default">Certain: {edges.filter((e) => (e.confidence || '').toLowerCase() === 'certain').length}</Badge>
                  <Badge variant="default">Inferred: {edges.filter((e) => (e.confidence || '').toLowerCase() === 'inferred').length}</Badge>
                </div>
              </div>
            </CardHeader>
            <CardContent className="p-0 relative h-[640px]">
              {nodes.length > 0 ? (
                <ObsidianGraph nodes={nodes} edges={edges} filter={filter} onOpenFile={handleOpenFile} />
              ) : (
                <div className="h-full w-full flex items-center justify-center bg-linear-surface1">
                  <div className="text-center">
                    <GitGraph className="w-8 h-8 text-linear-inkSubtle mx-auto mb-3" />
                    <p className="text-linear-ink text-sm font-medium mb-1">No graph nodes</p>
                    <p className="text-[11px] text-linear-inkSubtle">
                      Re-scan the project to build the dependency graph.
                    </p>
                  </div>
                </div>
              )}
            </CardContent>
          </Card>

          <Card className="p-6">
            <CardHeader className="pb-4 border-b border-linear-hairline">
              <CardTitle className="text-sm font-semibold text-linear-ink uppercase tracking-wider">
                Node Types
              </CardTitle>
            </CardHeader>
            <CardContent>
              {countsByType.length === 0 ? (
                <p className="text-linear-inkSubtle text-sm">No nodes found.</p>
              ) : (
                <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                  {countsByType.map(([type, count]) => (
                    <div
                      key={type}
                      className="flex items-center justify-between p-3 rounded-md bg-linear-surface1 border border-linear-hairline"
                    >
                      <span className="text-sm text-linear-ink">
                        {TYPE_LABELS[type] || type}
                      </span>
                      <div className="flex items-center gap-1.5">
                        <span
                          className={`w-2 h-2 rounded-full ${TYPE_COLORS[type] || 'bg-linear-inkSubtle'}`}
                        />
                        <span className="text-[10px] font-mono text-linear-inkSubtle">
                          {count}
                        </span>
                      </div>
                    </div>
                  ))}
                  <div className="flex items-center justify-between p-3 rounded-md bg-linear-surface1 border border-linear-hairline">
                    <span className="text-sm text-linear-ink">Edges</span>
                    <div className="flex items-center gap-1.5">
                      <span className="w-2 h-2 rounded-full bg-linear-primary" />
                      <span className="text-[10px] font-mono text-linear-inkSubtle">
                        {edges.length}
                      </span>
                    </div>
                  </div>
                </div>
              )}
            </CardContent>
          </Card>
        </>
      )}

      {(openFile || fileLoading || fileError) && (
        <div className="fixed inset-0 z-50 bg-black/70 flex items-center justify-center p-4">
          <div className="bg-linear-surface1 border border-linear-hairline rounded-lg w-full max-w-4xl max-h-[85vh] flex flex-col overflow-hidden shadow-2xl">
            <div className="flex items-center justify-between px-4 py-3 border-b border-linear-hairline">
              <div className="flex items-center gap-2 min-w-0">
                <FileCode2 className="w-4 h-4 text-[#34d399] shrink-0" />
                <span className="text-xs font-mono text-linear-ink truncate">
                  {openFile?.path || 'Loading file...'}
                </span>
              </div>
              <div className="flex items-center gap-2 shrink-0 relative">
                {openFile && (
                  <>
                    <button
                      onClick={handleAskEditor}
                      className="px-2.5 py-1 rounded bg-linear-primary text-white text-xs font-medium hover:opacity-90 transition-opacity"
                    >
                      Open in Editor
                    </button>
                    {showEditorPicker && (
                      <div className="absolute right-8 top-8 z-50 w-48 rounded-md border border-linear-hairline bg-linear-surface1 shadow-xl p-1.5">
                        <p className="text-[10px] uppercase tracking-wider text-linear-inkSubtle px-2 py-1">
                          Select Code Editor
                        </p>
                        {editors === null ? (
                          <p className="text-xs text-linear-inkSubtle px-2 py-1.5">Detecting…</p>
                        ) : editors.length === 0 ? (
                          <p className="text-xs text-red-400 px-2 py-1.5">No supported editors found</p>
                        ) : (
                          editors.map((ed) => (
                            <button
                              key={ed.id}
                              onClick={() => handleLaunchEditor(ed.id)}
                              className="w-full text-left px-2 py-1.5 text-xs text-linear-ink hover:bg-linear-surface2 rounded transition-colors"
                            >
                              {ed.name}
                            </button>
                          ))
                        )}
                      </div>
                    )}
                  </>
                )}
                <button
                  onClick={() => {
                    setOpenFile(null);
                    setFileError(null);
                    setShowEditorPicker(false);
                    setEditorStatus(null);
                  }}
                  className="p-1 rounded hover:bg-linear-surface2 text-linear-inkSubtle hover:text-linear-ink"
                >
                  <X className="w-4 h-4" />
                </button>
              </div>
            </div>
            <div className="flex-1 overflow-auto p-4 bg-[#0d1117]">
              {editorStatus && (
                <p className="text-xs text-linear-primary mb-2">{editorStatus}</p>
              )}
              {fileLoading && <p className="text-xs text-linear-inkSubtle">Loading source code...</p>}
              {fileError && <p className="text-xs text-red-400">{fileError}</p>}
              {openFile && (
                <pre className="text-xs font-mono text-linear-ink leading-relaxed whitespace-pre">
                  {openFile.content}
                </pre>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
