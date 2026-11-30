import { euro } from "../format";

export type SankeyNode = { nom: string; montant: number; famille: string; categorie: number | null };

const WIDTH = 760;
const NODE = 14;
const GAP = 10;
const LABEL = 170;

/** Fill by family; every band also carries its name and amount, so colour is never the only cue. */
const FILL: Record<string, string> = {
  revenu: "var(--accent)",
  depense: "var(--muted)",
  investissement: "var(--ink)",
  a_categoriser: "var(--line)",
  reste: "var(--accent-soft)",
  epargne: "var(--line)",
};

function stack(nodes: SankeyNode[], scale: number) {
  let y = 0;
  return nodes.map((n) => {
    const height = Math.max(n.montant * scale, 2);
    const top = y;
    y += height + GAP;
    return { ...n, top, height };
  });
}

/** Income on the left, spending and investment on the right, through one total. */
export function Sankey({
  sources,
  uses,
  total,
  onPick,
}: {
  sources: SankeyNode[];
  uses: SankeyNode[];
  total: number;
  onPick?: (node: SankeyNode) => void;
}) {
  if (total <= 0) return <p className="text-muted">Aucun mouvement sur la période.</p>;
  const rows = Math.max(sources.length, uses.length);
  const height = Math.max(240, rows * 34);
  const scale = (height - GAP * (rows - 1)) / total;
  const left = stack(sources, scale);
  const right = stack(uses, scale);
  const center = { x: WIDTH / 2 - NODE / 2, height: total * scale };
  const leftX = LABEL;
  const rightX = WIDTH - LABEL - NODE;

  let inOffset = 0;
  let outOffset = 0;
  const band = (x1: number, y1: number, x2: number, y2: number, h: number) => {
    const mid = (x1 + x2) / 2;
    return `M${x1},${y1} C${mid},${y1} ${mid},${y2} ${x2},${y2} L${x2},${y2 + h} C${mid},${y2 + h} ${mid},${y1 + h} ${x1},${y1 + h} Z`;
  };

  return (
    <div className="overflow-x-auto">
      <svg
        role="img"
        aria-label={`Flux de la période : ${euro(total)} au total`}
        viewBox={`0 0 ${WIDTH} ${height + 10}`}
        className="min-w-[640px]"
      >
        {left.map((n) => {
          const h = n.montant * scale;
          const path = band(leftX + NODE, n.top, center.x, inOffset, h);
          inOffset += h;
          return <path key={`l-${n.nom}`} d={path} fill={FILL[n.famille] ?? "var(--line)"} opacity={0.35} />;
        })}
        {right.map((n) => {
          const h = n.montant * scale;
          const path = band(center.x + NODE, outOffset, rightX, n.top, h);
          outOffset += h;
          return <path key={`r-${n.nom}`} d={path} fill={FILL[n.famille] ?? "var(--line)"} opacity={0.35} />;
        })}
        <rect x={center.x} y={0} width={NODE} height={center.height} fill="var(--ink)" />
        {left.map((n) => (
          <g key={`ln-${n.nom}`}>
            <rect x={leftX} y={n.top} width={NODE} height={n.height} fill={FILL[n.famille] ?? "var(--line)"} stroke="var(--ink)" strokeWidth={0.5} />
            <text x={leftX - 6} y={n.top + n.height / 2} textAnchor="end" dominantBaseline="middle" fontSize={12} fill="var(--ink)">
              {n.nom} · {euro(n.montant)}
            </text>
          </g>
        ))}
        {right.map((n) => (
          <g
            key={`rn-${n.nom}`}
            onClick={() => n.categorie != null && onPick?.(n)}
            className={n.categorie != null && onPick ? "cursor-pointer" : undefined}
          >
            <rect x={rightX} y={n.top} width={NODE} height={n.height} fill={FILL[n.famille] ?? "var(--line)"} stroke="var(--ink)" strokeWidth={0.5} />
            <text x={rightX + NODE + 6} y={n.top + n.height / 2} dominantBaseline="middle" fontSize={12} fill="var(--ink)">
              {n.nom} · {euro(n.montant)}
            </text>
          </g>
        ))}
      </svg>
    </div>
  );
}
