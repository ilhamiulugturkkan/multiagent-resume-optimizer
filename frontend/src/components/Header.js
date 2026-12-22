import { jsx as _jsx, jsxs as _jsxs } from "react/jsx-runtime";
import { Sprite } from "../pixel/Sprite";
import { ROBOT, ROBOT_FACE } from "../pixel/sprites";
import { Show, SignInButton, UserButton } from "@clerk/react";
import { Link } from "../router";
export function Header() {
    return (_jsxs("header", { className: "header container", children: [_jsxs(Link, { to: "/", className: "brand", children: [_jsx("svg", { viewBox: "0 0 16 10", className: "brand__icon", shapeRendering: "crispEdges", "aria-hidden": "true", children: _jsx(Sprite, { grid: ROBOT.slice(0, 10), overlay: ROBOT_FACE.happy }) }), _jsx("span", { children: "RESUME OPTIMIZER" })] }), _jsxs("nav", { className: "nav", children: [_jsx("a", { href: "/#how", className: "nav__link", children: "How it works" }), _jsx("a", { href: "/#about", className: "nav__link", children: "Who am I" }), _jsx("a", { href: "https://github.com/ilhamiulugturkkan/multiagent-resume-optimizer", className: "nav__link", children: "GitHub" }), _jsx(Show, { when: "signed-out", children: _jsx(SignInButton, { mode: "modal", forceRedirectUrl: "/new", children: _jsx("button", { className: "btn btn--small", children: "Sign in" }) }) }), _jsxs(Show, { when: "signed-in", children: [_jsx(Link, { to: "/new", className: "nav__link", children: "My runs" }), _jsx(UserButton, { appearance: { elements: { avatarBox: "clerk-avatar" } } })] })] })] }));
}
