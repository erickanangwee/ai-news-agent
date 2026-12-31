import { Route, Routes } from "react-router-dom";
import { ReadingStateProvider } from "./ReadingStateContext";
import Masthead from "./components/Masthead";
import Archive from "./pages/Archive";
import Bookmarks from "./pages/Bookmarks";
import EditionPage from "./pages/EditionPage";
import SearchPage from "./pages/SearchPage";

export default function App() {
  return (
    <div className="paper">
      <Masthead />
      <ReadingStateProvider>
        <Routes>
          <Route path="/" element={<EditionPage />} />
          <Route path="/edition/:date" element={<EditionPage />} />
          <Route path="/archive" element={<Archive />} />
          <Route path="/bookmarks" element={<Bookmarks />} />
          <Route path="/search" element={<SearchPage />} />
        </Routes>
      </ReadingStateProvider>
      <footer className="footer">
        The AI Times · assembled by a multi-agent pipeline · sources credited on every story
      </footer>
    </div>
  );
}
