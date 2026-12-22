import { Fragment as _Fragment, jsx as _jsx, jsxs as _jsxs } from "react/jsx-runtime";
import { Header } from "./components/Header";
import { Landing } from "./pages/Landing";
import { NewRun } from "./pages/NewRun";
import { RunPage } from "./pages/RunPage";
import { usePath } from "./router";
export function App() {
    const path = usePath();
    const run = path.match(/^\/runs\/([\w-]+)$/);
    return (_jsxs(_Fragment, { children: [_jsx(Header, {}), _jsx("main", { className: "container", children: path === "/new" ? _jsx(NewRun, {}) : run ? _jsx(RunPage, { id: run[1] }) : _jsx(Landing, {}) }), _jsxs("footer", { className: "footer container", children: [_jsx("span", { children: "Built with LangGraph, FastAPI and Claude." }), _jsx("a", { href: "https://github.com/ilhamiulugturkkan/multiagent-resume-optimizer", children: "Source on GitHub" })] })] }));
}
