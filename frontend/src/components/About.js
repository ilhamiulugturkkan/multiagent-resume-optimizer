import { jsx as _jsx, jsxs as _jsxs } from "react/jsx-runtime";
import { useEffect, useRef, useState } from "react";
import portrait from "../assets/me-pixel.png";
import { useReducedMotion } from "../scene/motion";
const LINKS = [
    ["Website", "https://ilhamiulugturkkan.com/"],
    ["LinkedIn", "https://www.linkedin.com/in/ilhami-ulugturkkan-27779720b/"],
    ["GitHub", "https://github.com/ilhamiulugturkkan"],
];
const STATS = [
    ["CLASS", "Student"],
    ["GUILD", "University of Maryland"],
    ["BUILT", "A lot of stuff"],
    ["STACK", "LangGraph, FastAPI, React"],
];
export function About() {
    const ref = useRef(null);
    const reduced = useReducedMotion();
    const [seen, setSeen] = useState(false);
    // the portrait "loads" the first time the section scrolls into view
    useEffect(() => {
        if (reduced)
            return setSeen(true);
        const el = ref.current;
        if (!el)
            return;
        const io = new IntersectionObserver(([e]) => {
            if (e.isIntersecting) {
                setSeen(true);
                io.disconnect();
            }
        }, { threshold: 0.35 });
        io.observe(el);
        return () => io.disconnect();
    }, [reduced]);
    return (_jsxs("section", { id: "about", ref: ref, className: `about${seen ? " about--seen" : ""}`, children: [_jsx("div", { className: "stage__caption", children: _jsx("span", { className: "tag", children: "WHO MADE THIS" }) }), _jsxs("div", { className: "about__card px-box", children: [_jsxs("figure", { className: "about__frame", children: [_jsx("img", { src: portrait, width: 104, height: 82, className: "about__img", alt: "Pixel-art portrait of the author in sunglasses on the National Mall, the Capitol behind" }), _jsx("figcaption", { className: "about__plate", children: "PLAYER 1" })] }), _jsxs("div", { className: "about__body", children: [_jsx("h2", { className: "about__name", children: "Ilhami Ulugturkkan" }), _jsx("dl", { className: "about__stats", children: STATS.map(([k, v], i) => (_jsxs("div", { className: "about__stat", style: { animationDelay: `${0.9 + i * 0.18}s` }, children: [_jsx("dt", { children: k }), _jsx("dd", { children: v })] }, k))) }), _jsx("p", { className: "about__bio", children: "I built this because I was sick of other optimizers and their limits. Now I have an unlimited one." }), _jsx("p", { className: "about__bio about__bio--joke", children: "You get 3 runs a day, though. Player 1 has infinite lives; Player 1's credit card does not." }), _jsx("div", { className: "about__links", children: LINKS.map(([label, href]) => (_jsx("a", { className: "btn btn--small btn--ghost", href: href, target: "_blank", rel: "noopener noreferrer", children: label }, label))) })] })] })] }));
}
