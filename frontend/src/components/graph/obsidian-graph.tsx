'use client';

import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Minus, Plus, RotateCcw, X } from 'lucide-react';

export interface GraphNode {
  id: number;
  node_type: string;
  label: string;
  node_key?: string;
  properties?: Record<string, any>;
}

export interface GraphEdge {
  id: number;
  source_node_id: number;
  target_node_id: number;
  edge_type: string;
  confidence?: string;
  evidence?: string | null;
  analysis_method?: string | null;
}

export interface ObsidianGraphProps {
  nodes: GraphNode[];
  edges: GraphEdge[];
  filter?: 'All' | 'Certain' | 'Inferred';
  onOpenFile?: (filePath: string) => void;
}

const TYPE_COLORS: Record<string, string> = {
  project: '#a78bfa',
  folder: '#60a5fa',
  file: '#34d399',
  class: '#fbbf24',
  function: '#fb923c',
  method: '#22d3ee',
  api_endpoint: '#f472b6',
  database: '#f87171',
  external_service: '#94a3b8',
  dependency: '#c084fc',
};

const TYPE_LABELS: Record<string, string> = {
  project: 'Project',
  folder: 'Folder',
  file: 'File',
  class: 'Class',
  function: 'Function',
  method: 'Method',
  api_endpoint: 'API Endpoint',
  database: 'Database',
  external_service: 'External Service',
  dependency: 'Dependency',
};

const BASE_RADIUS: Record<string, number> = {
  project: 13,
  folder: 9,
  file: 8,
  class: 8,
  api_endpoint: 8.5,
  function: 5.5,
  method: 4.5,
};

interface SimNode {
  id: number;
  node_type: string;
  label: string;
  display: string;
  properties: Record<string, any>;
  x: number;
  y: number;
  vx: number;
  vy: number;
  degree: number;
  r: number;
  color: string;
}

interface NeighborInfo {
  neighbors: Map<number, Set<number>>;
  edges: GraphEdge[];
}

function displayLabel(nodeType: string, label: string): string {
  // Obsidian shows note titles, not full paths — use the basename for files/folders.
  if (nodeType === 'file' || nodeType === 'folder') {
    const parts = label.split('/');
    return parts[parts.length - 1] || label;
  }
  return label;
}

function buildSimulation(nodes: GraphNode[], edges: GraphEdge[]) {
  const degree = new Map<number, number>();
  const neighborMap = new Map<number, Set<number>>();
  for (const n of nodes) {
    neighborMap.set(n.id, new Set());
  }
  for (const e of edges) {
    if (e.source_node_id === e.target_node_id) continue;
    if (!neighborMap.has(e.source_node_id) || !neighborMap.has(e.target_node_id)) continue;
    degree.set(e.source_node_id, (degree.get(e.source_node_id) || 0) + 1);
    degree.set(e.target_node_id, (degree.get(e.target_node_id) || 0) + 1);
    neighborMap.get(e.source_node_id)!.add(e.target_node_id);
    neighborMap.get(e.target_node_id)!.add(e.source_node_id);
  }

  // Deterministic golden-angle spiral seeding so layout is stable across renders.
  const golden = Math.PI * (3 - Math.sqrt(5));
  const sim: SimNode[] = nodes.map((n, i) => {
    const deg = degree.get(n.id) || 0;
    const radius = Math.sqrt(i + 1) * 62;
    const angle = i * golden;
    const base = BASE_RADIUS[n.node_type] ?? 6;
    return {
      id: n.id,
      node_type: n.node_type,
      label: n.label,
      display: displayLabel(n.node_type, n.label),
      properties: n.properties || {},
      x: Math.cos(angle) * radius + (i === 0 ? 0 : 0),
      y: Math.sin(angle) * radius,
      vx: 0,
      vy: 0,
      degree: deg,
      r: base + Math.min(7, deg * 0.55),
      color: TYPE_COLORS[n.node_type] || '#8a8f98',
    };
  });

  return { sim, neighborMap };
}

const REPULSION = 7200;
const SPRING_LENGTH = 104;
const SPRING_K = 0.026;
const GRAVITY = 0.0055;
const DAMPING = 0.86;

function tickSimulation(
  sim: SimNode[],
  edges: GraphEdge[],
  alpha: number,
  pinnedId: number | null,
  pinnedPos: { x: number; y: number } | null,
) {
  const n = sim.length;
  if (n === 0) return;

  // Repulsion between all pairs (clamped to avoid explosions on overlap).
  for (let i = 0; i < n; i++) {
    const a = sim[i];
    for (let j = i + 1; j < n; j++) {
      const b = sim[j];
      let dx = b.x - a.x;
      let dy = b.y - a.y;
      let dist2 = dx * dx + dy * dy;
      if (dist2 < 1) {
        dx = (Math.random() - 0.5) * 2;
        dy = (Math.random() - 0.5) * 2;
        dist2 = dx * dx + dy * dy + 0.01;
      }
      const dist = Math.sqrt(dist2);
      const f = (REPULSION / Math.max(dist2, 64)) * alpha;
      const fx = (dx / dist) * f;
      const fy = (dy / dist) * f;
      a.vx -= fx;
      a.vy -= fy;
      b.vx += fx;
      b.vy += fy;
    }
  }

  // Spring attraction along edges.
  const byId = new Map<number, SimNode>();
  for (const node of sim) byId.set(node.id, node);
  for (const e of edges) {
    const a = byId.get(e.source_node_id);
    const b = byId.get(e.target_node_id);
    if (!a || !b || a === b) continue;
    const dx = b.x - a.x;
    const dy = b.y - a.y;
    const dist = Math.max(Math.sqrt(dx * dx + dy * dy), 1);
    const f = (dist - SPRING_LENGTH) * SPRING_K * alpha;
    const fx = (dx / dist) * f;
    const fy = (dy / dist) * f;
    a.vx += fx;
    a.vy += fy;
    b.vx -= fx;
    b.vy -= fy;
  }

  // Gentle gravity toward the origin.
  const maxSpeed = 12;
  for (const node of sim) {
    if (pinnedId !== null && node.id === pinnedId && pinnedPos) {
      node.x = pinnedPos.x;
      node.y = pinnedPos.y;
      node.vx = 0;
      node.vy = 0;
      continue;
    }
    node.vx -= node.x * GRAVITY * alpha;
    node.vy -= node.y * GRAVITY * alpha;
    node.vx *= DAMPING;
    node.vy *= DAMPING;
    const speed = Math.sqrt(node.vx * node.vx + node.vy * node.vy);
    if (speed > maxSpeed) {
      node.vx = (node.vx / speed) * maxSpeed;
      node.vy = (node.vy / speed) * maxSpeed;
    }
    node.x += node.vx;
    node.y += node.vy;
  }
}

function edgeColor(edge: GraphEdge): string {
  if (edge.edge_type === 'imports') return 'rgba(122, 162, 255, 0.55)';
  if (edge.edge_type === 'inheritance') return 'rgba(244, 114, 182, 0.5)';
  if (edge.edge_type === 'function_calls') return 'rgba(251, 146, 60, 0.5)';
  return 'rgba(160, 170, 190, 0.16)';
}

function matchesFilter(edge: GraphEdge, filter: string): boolean {
  if (filter === 'All') return true;
  if (filter === 'Certain') return (edge.confidence || '').toLowerCase() === 'certain';
  if (filter === 'Inferred') return (edge.confidence || '').toLowerCase() === 'inferred';
  return true;
}

export default function ObsidianGraph({ nodes, edges, filter = 'All', onOpenFile }: ObsidianGraphProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const simRef = useRef<SimNode[]>([]);
  const alphaRef = useRef(1);
  const neighborRef = useRef<Map<number, Set<number>>>(new Map());
  const edgesRef = useRef<GraphEdge[]>(edges);
  const filterRef = useRef(filter);
  const viewRef = useRef({ offsetX: 0, offsetY: 0, scale: 1 });
  const hoveredRef = useRef<number | null>(null);
  const selectedIdRef = useRef<number | null>(null);
  const dragRef = useRef<{
    nodeId: number | null;
    moved: boolean;
    lastX: number;
    lastY: number;
    panning: boolean;
    pointerId: number | null;
  }>({ nodeId: null, moved: false, lastX: 0, lastY: 0, panning: false, pointerId: null });
  const sizeRef = useRef({ w: 0, h: 0, dpr: 1 });
  const rafRef = useRef<number | null>(null);
  const runningRef = useRef(false);
  const [selectedId, setSelectedId] = useState<number | null>(null);

  // Cap nodes/edges to prevent O(n²) force-simulation exhaustion on attacker-sized graphs.
  const MAX_GRAPH_NODES = 2000;
  const MAX_GRAPH_EDGES = 4000;
  const cappedNodes = useMemo(
    () => nodes.slice(0, MAX_GRAPH_NODES),
    [nodes],
  );
  const cappedEdges = useMemo(
    () => edges.slice(0, MAX_GRAPH_EDGES),
    [edges],
  );

  edgesRef.current = edges;
  filterRef.current = filter;
  selectedIdRef.current = selectedId;

  // (Re)build simulation when nodes/edges change.
  useEffect(() => {
    const { sim, neighborMap } = buildSimulation(cappedNodes, cappedEdges);
    simRef.current = sim;
    neighborRef.current = neighborMap;
    alphaRef.current = 1;
    // Pre-settle synchronously so the first paint is already organized.
    for (let i = 0; i < 260; i++) {
      tickSimulation(sim, edges, alphaRef.current, null, null);
      alphaRef.current *= 0.975;
    }
    alphaRef.current = 0.35;
    startSimulation();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [nodes, edges]);

  const scheduleDraw = useCallback(() => {
    if (rafRef.current !== null) return;
    rafRef.current = requestAnimationFrame(() => {
      rafRef.current = null;
      draw();
    });
  }, []);

  const startSimulation = useCallback(() => {
    if (runningRef.current) return;
    runningRef.current = true;
    const loop = () => {
      const sim = simRef.current;
      const dragging = dragRef.current;
      const pinned =
        dragging.nodeId !== null
          ? {
              x: dragging.nodeId !== null ? sim.find((n) => n.id === dragging.nodeId)?.x ?? 0 : 0,
              y: dragging.nodeId !== null ? sim.find((n) => n.id === dragging.nodeId)?.y ?? 0 : 0,
            }
          : null;
      tickSimulation(sim, edgesRef.current, alphaRef.current, dragging.nodeId, pinned);
      alphaRef.current *= 0.955;
      draw();
      if (alphaRef.current > 0.012) {
        requestAnimationFrame(loop);
      } else {
        runningRef.current = false;
        alphaRef.current = 0;
      }
    };
    requestAnimationFrame(loop);
  }, []);

  const draw = useCallback(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;
    const { w, h, dpr } = sizeRef.current;
    if (w === 0 || h === 0) return;

    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, w, h);

    // Obsidian-like dark radial backdrop.
    const bg = ctx.createRadialGradient(w / 2, h / 2, 0, w / 2, h / 2, Math.max(w, h) * 0.75);
    bg.addColorStop(0, '#15161b');
    bg.addColorStop(0.55, '#0f1014');
    bg.addColorStop(1, '#090a0c');
    ctx.fillStyle = bg;
    ctx.fillRect(0, 0, w, h);

    // Faint dot grid.
    const grid = 36;
    ctx.fillStyle = 'rgba(255,255,255,0.035)';
    for (let gx = (w / 2) % grid; gx < w; gx += grid) {
      for (let gy = (h / 2) % grid; gy < h; gy += grid) {
        ctx.fillRect(gx, gy, 1, 1);
      }
    }

    const sim = simRef.current;
    const { offsetX, offsetY, scale } = viewRef.current;
    const cx = w / 2 + offsetX;
    const cy = h / 2 + offsetY;

    // Determine active node (hovered takes precedence over selected).
    const activeId = hoveredRef.current ?? selectedIdRef.current;
    const neighborSet = activeId !== null ? neighborRef.current.get(activeId) : undefined;
    const isActive = (id: number) =>
      activeId === null || id === activeId || (neighborSet?.has(id) ?? false);

    // Screen positions cache.
    const screenPos = new Map<number, { x: number; y: number }>();
    for (const n of sim) {
      screenPos.set(n.id, { x: cx + n.x * scale, y: cy + n.y * scale });
    }

    // Draw edges first.
    for (const e of edgesRef.current) {
      if (!matchesFilter(e, filterRef.current)) continue;
      if (e.source_node_id === e.target_node_id) continue;
      const a = screenPos.get(e.source_node_id);
      const b = screenPos.get(e.target_node_id);
      if (!a || !b) continue;
      const touchesActive =
        activeId !== null &&
        (e.source_node_id === activeId || e.target_node_id === activeId);
      const dimmed = activeId !== null && !touchesActive;

      ctx.beginPath();
      ctx.moveTo(a.x, a.y);
      ctx.lineTo(b.x, b.y);
      ctx.strokeStyle = touchesActive ? '#8b9dff' : edgeColor(e);
      ctx.globalAlpha = dimmed ? 0.18 : touchesActive ? 0.95 : 1;
      ctx.lineWidth = touchesActive ? 1.6 : e.edge_type === 'imports' ? 1.15 : 0.85;
      ctx.stroke();
    }
    ctx.globalAlpha = 1;

    // Draw nodes.
    for (const n of sim) {
      const p = screenPos.get(n.id);
      if (!p) continue;
      // Skip if far outside viewport (with margin).
      if (p.x < -80 || p.x > w + 80 || p.y < -80 || p.y > h + 80) continue;

      const active = isActive(n.id);
      const hovered = hoveredRef.current === n.id;
      const selected = selectedIdRef.current === n.id;
      const radius = Math.max(2.6, Math.min(30, n.r * scale));

      if (hovered || selected) {
        ctx.beginPath();
        ctx.arc(p.x, p.y, radius + 5, 0, Math.PI * 2);
        ctx.fillStyle = n.color + '22';
        ctx.fill();
      }

      ctx.globalAlpha = active ? 1 : 0.22;
      ctx.beginPath();
      ctx.arc(p.x, p.y, radius, 0, Math.PI * 2);
      ctx.fillStyle = n.color;
      ctx.fill();

      if (selected || hovered) {
        ctx.lineWidth = 1.6;
        ctx.strokeStyle = '#f7f8f8';
        ctx.stroke();
      } else {
        ctx.lineWidth = 1;
        ctx.strokeStyle = 'rgba(8, 9, 11, 0.9)';
        ctx.stroke();
      }

      // Labels: show at higher zoom, for active/hovered/selected nodes, or important types.
      const important =
        n.node_type === 'project' || n.node_type === 'folder' || n.node_type === 'api_endpoint';
      const showLabel =
        active &&
        (hovered || selected || scale >= 0.72 || important || n.degree >= 7);

      if (showLabel) {
        const fontSize = Math.max(10, Math.min(13, 11.5 * Math.sqrt(scale)));
        ctx.font = `500 ${fontSize}px Inter, system-ui, sans-serif`;
        ctx.textAlign = 'center';
        ctx.textBaseline = 'top';
        ctx.globalAlpha = active ? 1 : 0.25;
        const text = n.display.length > 32 ? n.display.slice(0, 29) + '…' : n.display;
        const ly = p.y + radius + 5;
        ctx.lineWidth = 3;
        ctx.strokeStyle = 'rgba(8, 9, 12, 0.85)';
        ctx.strokeText(text, p.x, ly);
        ctx.fillStyle = hovered || selected ? '#ffffff' : 'rgba(214, 220, 232, 0.86)';
        ctx.fillText(text, p.x, ly);
      }
      ctx.globalAlpha = 1;
    }
  }, []);

  // Keep size + Redraw on resize.
  useEffect(() => {
    const container = containerRef.current;
    const canvas = canvasRef.current;
    if (!container || !canvas) return;

    const resize = () => {
      const rect = container.getBoundingClientRect();
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      sizeRef.current = { w: rect.width, h: rect.height, dpr };
      canvas.width = Math.max(1, Math.floor(rect.width * dpr));
      canvas.height = Math.max(1, Math.floor(rect.height * dpr));
      canvas.style.width = `${rect.width}px`;
      canvas.style.height = `${rect.height}px`;
      draw();
    };

    resize();
    const observer = new ResizeObserver(resize);
    observer.observe(container);
    return () => observer.disconnect();
  }, [draw]);

  // Redraw when filter or selection changes.
  useEffect(() => {
    draw();
  }, [filter, selectedId, draw]);

  // Convert client coords to canvas CSS coords.
  const localPoint = (clientX: number, clientY: number) => {
    const canvas = canvasRef.current!;
    const rect = canvas.getBoundingClientRect();
    return { x: clientX - rect.left, y: clientY - rect.top };
  };

  const toWorld = (x: number, y: number) => {
    const { w, h } = sizeRef.current;
    const { offsetX, offsetY, scale } = viewRef.current;
    return {
      x: (x - w / 2 - offsetX) / scale,
      y: (y - h / 2 - offsetY) / scale,
    };
  };

  const findNodeAt = (sx: number, sy: number): SimNode | null => {
    const { w, h } = sizeRef.current;
    const { offsetX, offsetY, scale } = viewRef.current;
    const cx = w / 2 + offsetX;
    const cy = h / 2 + offsetY;
    const sim = simRef.current;
    for (let i = sim.length - 1; i >= 0; i--) {
      const n = sim[i];
      const px = cx + n.x * scale;
      const py = cy + n.y * scale;
      const radius = Math.max(10, Math.min(30, n.r * scale) + 6);
      const dx = sx - px;
      const dy = sy - py;
      if (dx * dx + dy * dy <= radius * radius) return n;
    }
    return null;
  };

  // Pointer + wheel handlers.
  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;

    const onPointerDown = (ev: PointerEvent) => {
      if (ev.button !== 0) return;
      const p = localPoint(ev.clientX, ev.clientY);
      const hit = findNodeAt(p.x, p.y);
      canvas.setPointerCapture(ev.pointerId);
      dragRef.current = {
        nodeId: hit ? hit.id : null,
        moved: false,
        lastX: p.x,
        lastY: p.y,
        panning: !hit,
        pointerId: ev.pointerId,
      };
    };

    const onPointerMove = (ev: PointerEvent) => {
      const p = localPoint(ev.clientX, ev.clientY);
      const drag = dragRef.current;

      if (drag.pointerId !== null) {
        const dx = p.x - drag.lastX;
        const dy = p.y - drag.lastY;
        if (Math.abs(p.x - drag.lastX) > 1 || Math.abs(p.y - drag.lastY) > 1) {
          drag.moved = drag.moved || Math.abs(dx) + Math.abs(dy) > 2;
        }
        drag.lastX = p.x;
        drag.lastY = p.y;

        if (drag.nodeId !== null) {
          const node = simRef.current.find((n) => n.id === drag.nodeId);
          if (node) {
            const world = toWorld(p.x, p.y);
            node.x = world.x;
            node.y = world.y;
            node.vx = 0;
            node.vy = 0;
            alphaRef.current = Math.max(alphaRef.current, 0.32);
            startSimulation();
          }
        } else if (drag.panning) {
          viewRef.current.offsetX += dx;
          viewRef.current.offsetY += dy;
          scheduleDraw();
        }
        return;
      }

      // Hover detection.
      const hit = findNodeAt(p.x, p.y);
      const next = hit ? hit.id : null;
      if (next !== hoveredRef.current) {
        hoveredRef.current = next;
        scheduleDraw();
      }
      canvas.style.cursor = hit ? 'pointer' : 'grab';
    };

    const onPointerUp = (ev: PointerEvent) => {
      const drag = dragRef.current;
      if (drag.pointerId !== null && canvas.hasPointerCapture(ev.pointerId)) {
        canvas.releasePointerCapture(ev.pointerId);
      }
      if (drag.nodeId !== null && !drag.moved) {
        // Click (not drag) selects / deselects the node.
        setSelectedId((prev) => (prev === drag.nodeId ? null : drag.nodeId));
      } else if (drag.panning && !drag.moved) {
        setSelectedId(null);
      }
      dragRef.current = {
        nodeId: null,
        moved: false,
        lastX: 0,
        lastY: 0,
        panning: false,
        pointerId: null,
      };
      if (alphaRef.current > 0.012) startSimulation();
      scheduleDraw();
    };

    const onPointerLeave = () => {
      if (dragRef.current.pointerId === null) {
        if (hoveredRef.current !== null) {
          hoveredRef.current = null;
          scheduleDraw();
        }
        canvas.style.cursor = 'grab';
      }
    };

    const onWheel = (ev: WheelEvent) => {
      ev.preventDefault();
      const p = localPoint(ev.clientX, ev.clientY);
      const { w, h } = sizeRef.current;
      const view = viewRef.current;
      const factor = Math.exp(-ev.deltaY * 0.0015);
      const nextScale = Math.min(4, Math.max(0.2, view.scale * factor));
      const ratio = nextScale / view.scale;
      view.offsetX = p.x - w / 2 - (p.x - w / 2 - view.offsetX) * ratio;
      view.offsetY = p.y - h / 2 - (p.y - h / 2 - view.offsetY) * ratio;
      view.scale = nextScale;
      scheduleDraw();
    };

    canvas.addEventListener('pointerdown', onPointerDown);
    canvas.addEventListener('pointermove', onPointerMove);
    canvas.addEventListener('pointerup', onPointerUp);
    canvas.addEventListener('pointercancel', onPointerUp);
    canvas.addEventListener('pointerleave', onPointerLeave);
    canvas.addEventListener('wheel', onWheel, { passive: false });

    return () => {
      canvas.removeEventListener('pointerdown', onPointerDown);
      canvas.removeEventListener('pointermove', onPointerMove);
      canvas.removeEventListener('pointerup', onPointerUp);
      canvas.removeEventListener('pointercancel', onPointerUp);
      canvas.removeEventListener('pointerleave', onPointerLeave);
      canvas.removeEventListener('wheel', onWheel);
    };
  }, [draw, scheduleDraw, startSimulation]);

  // Cleanup rAF on unmount.
  useEffect(() => {
    return () => {
      if (rafRef.current !== null) cancelAnimationFrame(rafRef.current);
    };
  }, []);

  const zoomBy = (factor: number) => {
    const view = viewRef.current;
    const nextScale = Math.min(4, Math.max(0.2, view.scale * factor));
    const ratio = nextScale / view.scale;
    view.offsetX *= ratio;
    view.offsetY *= ratio;
    view.scale = nextScale;
    scheduleDraw();
  };

  const resetView = () => {
    viewRef.current = { offsetX: 0, offsetY: 0, scale: 1 };
    scheduleDraw();
  };

  // Legend counts by node type.
  const typeCounts = useMemo(() => {
    const counts = new Map<string, number>();
    for (const n of nodes) counts.set(n.node_type, (counts.get(n.node_type) || 0) + 1);
    return Array.from(counts.entries()).sort((a, b) => b[1] - a[1]);
  }, [nodes]);

  const selectedNode = selectedId !== null ? nodes.find((n) => n.id === selectedId) : null;
  const selectedConnections = useMemo(() => {
    if (selectedId === null) return [];
    const ids = neighborRef.current.get(selectedId);
    if (!ids) return [];
    const connectedEdges = edges.filter(
      (e) => e.source_node_id === selectedId || e.target_node_id === selectedId,
    );
    return connectedEdges.map((e) => {
      const otherId = e.source_node_id === selectedId ? e.target_node_id : e.source_node_id;
      const other = nodes.find((n) => n.id === otherId);
      return {
        id: e.id,
        label: other ? displayLabel(other.node_type, other.label) : `#${otherId}`,
        type: other?.node_type ?? 'unknown',
        edgeType: e.edge_type,
        confidence: e.confidence,
      };
    });
  }, [selectedId, edges, nodes]);

  return (
    <div ref={containerRef} className="relative h-full w-full overflow-hidden">
      <canvas
        ref={canvasRef}
        className="block h-full w-full touch-none select-none"
        aria-label="Interactive dependency graph"
        role="img"
      />

      {/* Zoom controls */}
      <div className="absolute top-3 right-3 flex flex-col gap-1 rounded-md border border-linear-hairline bg-linear-surface1/90 p-1 backdrop-blur">
        <button
          onClick={() => zoomBy(1.25)}
          aria-label="Zoom in"
          title="Zoom in"
          className="p-1.5 rounded hover:bg-linear-surface2 text-linear-inkSubtle hover:text-linear-ink transition-colors"
        >
          <Plus className="w-4 h-4" />
        </button>
        <button
          onClick={() => zoomBy(0.8)}
          aria-label="Zoom out"
          title="Zoom out"
          className="p-1.5 rounded hover:bg-linear-surface2 text-linear-inkSubtle hover:text-linear-ink transition-colors"
        >
          <Minus className="w-4 h-4" />
        </button>
        <button
          onClick={resetView}
          aria-label="Reset view"
          title="Reset view"
          className="p-1.5 rounded hover:bg-linear-surface2 text-linear-inkSubtle hover:text-linear-ink transition-colors"
        >
          <RotateCcw className="w-4 h-4" />
        </button>
      </div>

      {/* Legend (Obsidian-style groups) */}
      <div className="absolute bottom-3 left-3 rounded-md border border-linear-hairline bg-linear-surface1/85 px-3 py-2 backdrop-blur">
        <div className="flex flex-wrap gap-x-3 gap-y-1 max-w-[520px]">
          {typeCounts.map(([type, count]) => (
            <span key={type} className="flex items-center gap-1.5 text-[10px] text-linear-inkSubtle">
              <span
                className="inline-block w-2 h-2 rounded-full"
                style={{ backgroundColor: TYPE_COLORS[type] || '#8a8f98' }}
              />
              {TYPE_LABELS[type] || type}
              <span className="font-mono text-linear-inkTertiary">{count}</span>
            </span>
          ))}
        </div>
      </div>

      {/* Hint */}
      <div className="absolute bottom-3 right-3 text-[10px] text-linear-inkTertiary pointer-events-none">
        Drag background to pan · Scroll to zoom · Drag nodes · Click a node for details
      </div>

      {/* Selected node details */}
      {selectedNode && (
        <div className="absolute top-3 left-3 w-72 max-h-[calc(100%-24px)] overflow-auto rounded-md border border-linear-hairline bg-linear-surface1/95 p-3 backdrop-blur shadow-lg">
          <div className="flex items-start justify-between gap-2 mb-2">
            <div className="min-w-0">
              <div className="flex items-center gap-1.5 mb-1">
                <span
                  className="inline-block w-2 h-2 rounded-full shrink-0"
                  style={{ backgroundColor: TYPE_COLORS[selectedNode.node_type] || '#8a8f98' }}
                />
                <span className="text-[10px] uppercase tracking-wider text-linear-inkSubtle">
                  {TYPE_LABELS[selectedNode.node_type] || selectedNode.node_type}
                </span>
              </div>
              <p className="text-xs font-medium text-linear-ink break-words">
                {displayLabel(selectedNode.node_type, selectedNode.label)}
              </p>
              {displayLabel(selectedNode.node_type, selectedNode.label) !== selectedNode.label && (
                <p className="text-[10px] font-mono text-linear-inkTertiary break-all mt-0.5">
                  {selectedNode.label}
                </p>
              )}
            </div>
            <button
              onClick={() => setSelectedId(null)}
              aria-label="Close details"
              className="p-1 rounded hover:bg-linear-surface2 text-linear-inkSubtle hover:text-linear-ink"
            >
              <X className="w-3.5 h-3.5" />
            </button>
          </div>

          {Object.keys(selectedNode.properties || {}).length > 0 && (
            <div className="mb-2 space-y-1">
              {Object.entries(selectedNode.properties || {})
                .filter(([, v]) => v !== null && v !== undefined && v !== false && v !== '')
                .map(([k, v]) => (
                  <div key={k} className="flex items-start justify-between gap-2 text-[10px]">
                    <span className="text-linear-inkTertiary shrink-0">{k}</span>
                    <span className="font-mono text-linear-inkSubtle text-right break-all">
                      {typeof v === 'object' ? JSON.stringify(v) : String(v)}
                    </span>
                  </div>
                ))}
            </div>
          )}

          {(selectedNode.node_type || '').toLowerCase() === 'file' && onOpenFile && (
            <button
              onClick={() => onOpenFile((selectedNode as { file_path?: string }).file_path || selectedNode.label)}
              className="w-full mb-2 px-2.5 py-1.5 rounded bg-linear-primary text-white text-[11px] font-medium hover:opacity-90 transition-opacity"
            >
              Open Code
            </button>
          )}

          {selectedConnections.length > 0 && (
            <div className="border-t border-linear-hairline pt-2">
              <p className="text-[10px] uppercase tracking-wider text-linear-inkTertiary mb-1.5">
                Connections · {selectedConnections.length}
              </p>
              <div className="space-y-1">
                {selectedConnections.slice(0, 20).map((c) => (
                  <div key={c.id} className="flex items-center justify-between gap-2 text-[10px]">
                    <span className="flex items-center gap-1.5 min-w-0">
                      <span
                        className="inline-block w-1.5 h-1.5 rounded-full shrink-0"
                        style={{ backgroundColor: TYPE_COLORS[c.type] || '#8a8f98' }}
                      />
                      <span className="text-linear-inkSubtle truncate">{c.label}</span>
                    </span>
                    <span className="font-mono text-linear-inkTertiary shrink-0">
                      {c.edgeType.replace('_', ' ')}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
