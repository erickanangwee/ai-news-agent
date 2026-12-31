// Shares one reading state between all story cards and the Bookmarks page.
// The rules live in readingState.ts; this file only connects them to React.

import { createContext, ReactNode, useContext, useState } from "react";
import { EMPTY, loadState, ReadingState, updateState } from "./readingState";

interface ReadingStateValue {
  state: ReadingState;
  /** Save a change. If that fails, the page keeps the old state and says why. */
  update: (change: (state: ReadingState) => ReadingState) => void;
}

const Context = createContext<ReadingStateValue | null>(null);

function tryLoad(): { state: ReadingState; error: string | null } {
  try {
    return { state: loadState(), error: null };
  } catch (e) {
    return { state: EMPTY, error: String(e) };
  }
}

export function ReadingStateProvider({ children }: { children: ReactNode }) {
  const [{ state, error }, setValue] = useState(tryLoad);

  const update: ReadingStateValue["update"] = (change) => {
    try {
      setValue({ state: updateState(change), error: null });
    } catch (e) {
      setValue({ state, error: String(e) });
    }
  };

  return (
    <Context.Provider value={{ state, update }}>
      {error && (
        <p className="error-note" role="alert">
          Read marks and bookmarks could not be loaded or saved in this browser. {error}
        </p>
      )}
      {children}
    </Context.Provider>
  );
}

export function useReadingState(): ReadingStateValue {
  const value = useContext(Context);
  if (!value) throw new Error("useReadingState needs a ReadingStateProvider above it");
  return value;
}
