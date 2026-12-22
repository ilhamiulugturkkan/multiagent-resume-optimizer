import { Sprite } from "../pixel/Sprite";
import { ROBOT, ROBOT_FACE } from "../pixel/sprites";
import { Show, SignInButton, UserButton } from "@clerk/react";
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
        <Show when="signed-out">
          <SignInButton mode="modal" forceRedirectUrl="/new">
            <button className="btn btn--small">Sign in</button>
          </SignInButton>
        </Show>
        <Show when="signed-in">
          <Link to="/new" className="nav__link">New run</Link>
          <UserButton appearance={{ elements: { avatarBox: "clerk-avatar" } }} />
        </Show>
      </nav>
    </header>
  );
}
