import { Header } from "./components/Header";
import { Landing } from "./pages/Landing";
import { NewRun } from "./pages/NewRun";
import { RunPage } from "./pages/RunPage";
import { usePath } from "./router";

export function App() {
  const path = usePath();
  const run = path.match(/^\/runs\/([\w-]+)$/);
  return (
    <>
      <Header />
      <main className="container">
        {path === "/new" ? <NewRun /> : run ? <RunPage id={run[1]} /> : <Landing />}
      </main>
      <footer className="footer container">
        <span>Built with LangGraph, FastAPI and Claude.</span>
        <a href="https://github.com/ilhamiulugturkkan/multiagent-resume-optimizer">Source on GitHub</a>
      </footer>
    </>
  );
}
