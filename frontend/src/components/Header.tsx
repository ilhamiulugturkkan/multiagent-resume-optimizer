import { Sprite } from "../pixel/Sprite";
import { ROBOT, ROBOT_FACE } from "../pixel/sprites";
import { Link } from "../router";

export function Header() {
  return (
    <header className="header container">
      <Link to="/" className="brand">
        <svg viewBox="0 0 16 10" className="brand__icon" shapeRendering="crispEdges" aria-hidden="true">
          <Sprite grid={ROBOT.slice(0, 10)} overlay={ROBOT_FACE.happy} />
        </svg>
        <span>RESUME OPTIMIZER</span>
      </Link>
      <nav className="nav">
        <a href="/#how" className="nav__link">How it works</a>
        <a href="/#about" className="nav__link">Who am I</a>
        <a href="https://github.com/ilhamiulugturkkan/multiagent-resume-optimizer" className="nav__link">GitHub</a>
        <Link to="/new" className="btn btn--small">Sign in</Link>
      </nav>
    </header>
  );
}
