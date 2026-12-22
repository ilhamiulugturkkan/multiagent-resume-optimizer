import { useEffect, useState } from "react";
export function useReducedMotion() {
    const query = "(prefers-reduced-motion: reduce)";
    const [reduced, setReduced] = useState(() => window.matchMedia(query).matches);
    useEffect(() => {
        const mq = window.matchMedia(query);
        const onChange = () => setReduced(mq.matches);
        mq.addEventListener("change", onChange);
        return () => mq.removeEventListener("change", onChange);
    }, []);
    return reduced;
}
/** One shared clock for sprite animation frames. */
export function useTicker(ms, running = true) {
    const [tick, setTick] = useState(0);
    useEffect(() => {
        if (!running)
            return;
        const id = window.setInterval(() => setTick((t) => t + 1), ms);
        return () => clearInterval(id);
    }, [ms, running]);
    return tick;
}
