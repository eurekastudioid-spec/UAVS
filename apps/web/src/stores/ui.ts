import type { StudioModuleId } from "@satset/shared-types";
import { create } from "zustand";

interface UiState {
  activeModule: StudioModuleId;
  sidebarOpen: boolean;
  setActiveModule: (moduleId: StudioModuleId) => void;
  setSidebarOpen: (open: boolean) => void;
}

export const useUiStore = create<UiState>()((set) => ({
  activeModule: "dashboard",
  sidebarOpen: false,
  setActiveModule: (moduleId) => set({ activeModule: moduleId, sidebarOpen: false }),
  setSidebarOpen: (open) => set({ sidebarOpen: open }),
}));
