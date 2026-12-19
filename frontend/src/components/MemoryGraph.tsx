import { useEffect, useMemo, useRef, useState } from 'react';
import { RefreshCw } from 'lucide-react';
import type { GraphNode, GraphPayload } from '../types';

interface Props {
  graph: GraphPayload;
}

interface PositionedNode extends GraphNode {
  x: number;
  y: number;
}

const WIDTH = 520;
const HEIGHT = 420;

function runForceLayout(graph: GraphPayload): Record<string, { x: number; y: number }> {
  const nodes = graph.nodes;
  const positions: Record<string, { x: number; y: number }> = {};
  if (nodes.length === 0) return positions;

  // Deterministic initial circle placement
  nodes.forEach((n, idx) => {
    const angle = (2 * Math.PI * idx) / nodes.length;
    const radius = n.type === 'user' ? 10 : Math.min(WIDTH, HEIGHT) * 0.34;
    positions[n.id] = {
      x: WIDTH / 2 + Math.cos(angle) * radius,
      y: HEIGHT / 2 + Math.sin(angle) * radius,
    };
  });

  const disp: Record<string, { dx: number; dy: number }> = {};
  const iterations = 90;
  const k = Math.sqrt((WIDTH * HEIGHT) / Math.max(nodes.length, 1)) * 0.72;

  for (let iter = 0; iter < iterations; iter++) {
    nodes.forEach((n) => {
      disp[n.id] = { dx: 0, dy: 0 };
    });

    // Repulsion
    for (let i = 0; i < nodes.length; i++) {
      for (let j = i + 1; j < nodes.length; j++) {
        const u = nodes[i].id;
        const v = nodes[j].id;
        const dx = positions[u].x - positions[v].x;
        const dy = positions[u].y - positions[v].y;
        const dist = Math.max(12, Math.hypot(dx, dy));
        const force = (k * k) / dist;
        const fx = (dx / dist) * force;
        const fy = (dy / dist) * force;
        disp[u].dx += fx;
        disp[u].dy += fy;
        disp[v].dx -= fx;
        disp[v].dy -= fy;
      }
    }

    // Attraction along edges
    for (const edge of graph.edges) {
      const p1 = positions[edge.source];
      const p2 = positions[edge.target];
      if (!p1 || !p2) continue;
      const dx = p1.x - p2.x;
      const dy = p1.y - p2.y;
      const dist = Math.max(1, Math.hypot(dx, dy));
      const force = (dist * dist) / k;
      const fx = (dx / dist) * force * 0.55;
      const fy = (dy / dist) * force * 0.55;
      disp[edge.source].dx -= fx;
      disp[edge.source].dy -= fy;
      disp[edge.target].dx += fx;
      disp[edge.target].dy += fy;
    }

    // Center gravity & position update
    const temp = Math.max(2, 22 * (1 - iter / iterations));
    for (const n of nodes) {
      const d = disp[n.id];
      // gentle pull to center
      d.dx += (WIDTH / 2 - positions[n.id].x) * 0.08;
      d.dy += (HEIGHT / 2 - positions[n.id].y) * 0.08;
      const mag = Math.max(1, Math.hypot(d.dx, d.dy));
      const step = Math.min(mag, temp);
      positions[n.id].x = Math.max(36, Math.min(WIDTH - 36, positions[n.id].x + (d.dx / mag) * step));
      positions[n.id].y = Math.max(36, Math.min(HEIGHT - 36, positions[n.id].y + (d.dy / mag) * step));
    }
  }

  return positions;
}

const NODE_COLORS: Record<GraphNode['type'], { fill: string; stroke: string }> = {
  user: { fill: '#06b6d4', stroke: '#67e8f9' },
  entity: { fill: '#8b5cf6', stroke: '#c4b5fd' },
  memory: { fill: '#10b981', stroke: '#6ee7b7' },
  session: { fill: '#f59e0b', stroke: '#fcd34d' },
};

export function MemoryGraph({ graph }: Props) {
  const [positions, setPositions] = useState<Record<string, { x: number; y: number }>>({});
  const [draggingId, setDraggingId] = useState<string | null>(null);
  const [hovered, setHovered] = useState<PositionedNode | null>(null);
  const svgRef = useRef<SVGSVGElement | null>(null);

  useEffect(() => {
    setPositions(runForceLayout(graph));
  }, [graph]);

  const positionedNodes = useMemo<PositionedNode[]>(() => {
    return graph.nodes.map((n) => ({
      ...n,
      x: positions[n.id]?.x ?? WIDTH / 2,
      y: positions[n.id]?.y ?? HEIGHT / 2,
    }));
  }, [graph.nodes, positions]);

  const nodeById = useMemo(() => {
    const map: Record<string, PositionedNode> = {};
    positionedNodes.forEach((n) => {
      map[n.id] = n;
    });
    return map;
  }, [positionedNodes]);

  const handlePointerMove = (e: React.PointerEvent<SVGSVGElement>) => {
    if (!draggingId || !svgRef.current) return;
    const rect = svgRef.current.getBoundingClientRect();
    const x = ((e.clientX - rect.left) / rect.width) * WIDTH;
    const y = ((e.clientY - rect.top) / rect.height) * HEIGHT;
    setPositions((prev) => ({
      ...prev,
      [draggingId]: {
        x: Math.max(24, Math.min(WIDTH - 24, x)),
        y: Math.max(24, Math.min(HEIGHT - 24, y)),
      },
    }));
  };

  return (
    <div className="flex h-full flex-col p-4 space-y-3">
      <div className="flex items-center justify-between">
        <div className="flex flex-wrap items-center gap-3 text-[10px] text-slate-300">
          <LegendDot color="bg-cyan-400" label="Kullanıcı" />
          <LegendDot color="bg-violet-500" label="Varlık" />
          <LegendDot color="bg-emerald-500" label="Anı" />
          <LegendDot color="bg-amber-500" label="Sohbet" />
        </div>
        <button
          type="button"
          onClick={() => setPositions(runForceLayout(graph))}
          className="inline-flex items-center gap-1 rounded-lg border border-slate-800 bg-slate-900 px-2 py-1 text-[10px] text-slate-300 hover:bg-slate-800 cursor-pointer"
        >
          <RefreshCw className="h-3 w-3" />
          Düzenle
        </button>
      </div>

      {graph.nodes.length === 0 ? (
        <div className="flex flex-1 items-center justify-center rounded-xl border border-dashed border-slate-800 p-6 text-center text-xs text-slate-500">
          Henüz bilgi grafı düğümü yok. İlk mesajını gönderdiğinde varlıklar ve sohbet bağlantıları burada canlı çizilecek.
        </div>
      ) : (
        <div className="relative flex-1 overflow-hidden rounded-xl border border-slate-800 bg-slate-950/80">
          <svg
            ref={svgRef}
            viewBox={`0 0 ${WIDTH} ${HEIGHT}`}
            className="h-full w-full select-none"
            onPointerMove={handlePointerMove}
            onPointerUp={() => setDraggingId(null)}
            onPointerLeave={() => setDraggingId(null)}
          >
            {/* Edges */}
            {graph.edges.map((edge, idx) => {
              const s = nodeById[edge.source];
              const t = nodeById[edge.target];
              if (!s || !t) return null;
              const mx = (s.x + t.x) / 2;
              const my = (s.y + t.y) / 2;
              return (
                <g key={`${edge.source}-${edge.target}-${idx}`}>
                  <line
                    x1={s.x}
                    y1={s.y}
                    x2={t.x}
                    y2={t.y}
                    stroke="#334155"
                    strokeWidth={1.2}
                    strokeOpacity={0.75}
                  />
                  <text
                    x={mx}
                    y={my - 3}
                    textAnchor="middle"
                    fill="#64748b"
                    fontSize="8"
                  >
                    {edge.relation}
                  </text>
                </g>
              );
            })}

            {/* Nodes */}
            {positionedNodes.map((node) => {
              const palette = NODE_COLORS[node.type];
              const radius = node.type === 'user' ? 12 : Math.min(12, 6 + node.degree * 1.1);
              return (
                <g
                  key={node.id}
                  transform={`translate(${node.x}, ${node.y})`}
                  onPointerDown={() => setDraggingId(node.id)}
                  onMouseEnter={() => setHovered(node)}
                  onMouseLeave={() => setHovered(null)}
                  className="cursor-grab active:cursor-grabbing"
                >
                  <circle
                    r={radius}
                    fill={palette.fill}
                    fillOpacity={0.88}
                    stroke={palette.stroke}
                    strokeWidth={1.5}
                  />
                  <text
                    y={radius + 11}
                    textAnchor="middle"
                    fill="#cbd5e1"
                    fontSize="9"
                    fontWeight={500}
                  >
                    {node.label.length > 20 ? `${node.label.slice(0, 19)}…` : node.label}
                  </text>
                </g>
              );
            })}
          </svg>

          {hovered && (
            <div className="pointer-events-none absolute bottom-2 left-2 right-2 rounded-lg border border-slate-700 bg-slate-900/95 px-3 py-2 text-[11px] text-slate-200 shadow-lg">
              <span className="font-semibold text-cyan-300 uppercase">{hovered.type}: </span>
              <span>{hovered.full_content || hovered.label}</span>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

function LegendDot({ color, label }: { color: string; label: string }) {
  return (
    <span className="inline-flex items-center gap-1.5">
      <span className={`h-2 w-2 rounded-full ${color}`} />
      <span>{label}</span>
    </span>
  );
}
