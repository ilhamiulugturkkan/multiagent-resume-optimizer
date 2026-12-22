import { memo } from "react";
import { COLORS } from "./palette";
import type { Grid, Pixel } from "./sprites";

type Run = { x: number; y: number; w: number; ch: string };

// Neighbouring same-color pixels in a row become one rect: fewer SVG nodes.
const runsCache = new WeakMap<Grid, Run[]>();
function runsOf(grid: Grid): Run[] {
  const cached = runsCache.get(grid);
  if (cached) return cached;
  const runs: Run[] = [];
  grid.forEach((row, y) => {
    let x = 0;
    while (x < row.length) {
      const ch = row[x];
      let w = 1;
      while (row[x + w] === ch) w++;
      if (ch !== ".") runs.push({ x, y, w, ch });
      x += w;
    }
  });
  runsCache.set(grid, runs);
  return runs;
}

type Props = {
  grid: Grid;
  x?: number;
  y?: number;
  /** Swaps palette characters, e.g. { B: "g", D: "G" } colors a robot's body. */
  recolor?: Record<string, string>;
  overlay?: Pixel[];
  className?: string;
};

export const Sprite = memo(function Sprite({ grid, x = 0, y = 0, recolor, overlay, className }: Props) {
  const fill = (ch: string) => COLORS[recolor?.[ch] ?? ch] ?? "transparent";
  return (
    // className on an inner group: a CSS transform there must not replace the position
    <g transform={`translate(${x} ${y})`}>
      <g className={className}>
        {runsOf(grid).map((r) => (
          <rect key={`${r.x},${r.y}`} x={r.x} y={r.y} width={r.w} height={1} fill={fill(r.ch)} />
        ))}
        {overlay?.map(([px, py, ch]) => (
          <rect key={`o${px},${py}`} x={px} y={py} width={1} height={1} fill={fill(ch)} />
        ))}
      </g>
    </g>
  );
});
