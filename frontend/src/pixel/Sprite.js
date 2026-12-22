import { jsx as _jsx, jsxs as _jsxs } from "react/jsx-runtime";
import { memo } from "react";
import { COLORS } from "./palette";
// Neighbouring same-color pixels in a row become one rect: fewer SVG nodes.
const runsCache = new WeakMap();
function runsOf(grid) {
    const cached = runsCache.get(grid);
    if (cached)
        return cached;
    const runs = [];
    grid.forEach((row, y) => {
        let x = 0;
        while (x < row.length) {
            const ch = row[x];
            let w = 1;
            while (row[x + w] === ch)
                w++;
            if (ch !== ".")
                runs.push({ x, y, w, ch });
            x += w;
        }
    });
    runsCache.set(grid, runs);
    return runs;
}
export const Sprite = memo(function Sprite({ grid, x = 0, y = 0, recolor, overlay, className }) {
    const fill = (ch) => COLORS[recolor?.[ch] ?? ch] ?? "transparent";
    return (_jsx("g", { transform: `translate(${x} ${y})`, children: _jsxs("g", { className: className, children: [runsOf(grid).map((r) => (_jsx("rect", { x: r.x, y: r.y, width: r.w, height: 1, fill: fill(r.ch) }, `${r.x},${r.y}`))), overlay?.map(([px, py, ch]) => (_jsx("rect", { x: px, y: py, width: 1, height: 1, fill: fill(ch) }, `o${px},${py}`)))] }) }));
});
