import { jsx as _jsx } from "react/jsx-runtime";
// Three pages don't need a router library: history API + one hook.
import { useEffect, useState } from "react";
const listeners = new Set();
export function navigate(to) {
    window.history.pushState(null, "", to);
    window.scrollTo(0, 0);
    listeners.forEach((l) => l());
}
export function usePath() {
    const [path, setPath] = useState(window.location.pathname);
    useEffect(() => {
        const update = () => setPath(window.location.pathname);
        listeners.add(update);
        window.addEventListener("popstate", update);
        return () => { listeners.delete(update); window.removeEventListener("popstate", update); };
    }, []);
    return path;
}
export function Link({ to, className, children }) {
    const onClick = (e) => {
        if (e.metaKey || e.ctrlKey || e.shiftKey || e.button !== 0)
            return; // new tab etc.
        e.preventDefault();
        navigate(to);
    };
    return _jsx("a", { href: to, className: className, onClick: onClick, children: children });
}
