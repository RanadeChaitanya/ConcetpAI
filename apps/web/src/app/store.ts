import { create } from "zustand";

type Depth = 1 | 2 | 3;

type AppState = {
  run: { id: string; depth: Depth } | null;
  startRun: (id: string, depth: Depth) => void;
  reset: () => void;
};

/** Local UI state: the run the learner is following and the depth they chose. */
export const useAppStore = create<AppState>((set) => ({
  run: null,
  startRun: (id, depth) => set({ run: { id, depth } }),
  reset: () => set({ run: null }),
}));
