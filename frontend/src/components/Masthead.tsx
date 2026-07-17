import { Link, NavLink } from "react-router-dom";
import GenerateButton from "./GenerateButton";

const today = new Date().toLocaleDateString("en-US", {
  weekday: "long",
  year: "numeric",
  month: "long",
  day: "numeric",
});

export default function Masthead() {
  const nav = ({ isActive }: { isActive: boolean }) => (isActive ? "active" : "");
  return (
    <header className="masthead">
      <div className="masthead-topline">
        <span>{today}</span>
        <span>Worldwide AI Coverage</span>
      </div>
      <h1>
        <Link to="/">The AI Times</Link>
      </h1>
      <hr className="masthead-rule" />
      <hr className="masthead-rule thin" />
      <nav className="masthead-nav">
        <NavLink to="/" end className={nav}>
          Today
        </NavLink>
        <NavLink to="/archive" className={nav}>
          Archive
        </NavLink>
        <NavLink to="/bookmarks" className={nav}>
          Bookmarks
        </NavLink>
        <NavLink to="/search" className={nav}>
          Search
        </NavLink>
        <GenerateButton />
      </nav>
    </header>
  );
}
