import { useEffect } from "react";

import { Sidebar } from "./components/Sidebar";
import { Topbar } from "./components/Topbar";
import { getModule } from "./lib/modules";
import { DashboardPage } from "./pages/DashboardPage";
import { ModulePage } from "./pages/ModulePage";
import { AudioStudioPage } from "./pages/AudioStudioPage";
import { LyricsPage } from "./pages/LyricsPage";
import { PlaylistManagerPage } from "./pages/PlaylistManagerPage";
import { ProjectsPage } from "./pages/ProjectsPage";
import { RenderQueuePage } from "./pages/RenderQueuePage";
import { SettingsPage } from "./pages/SettingsPage";
import { TimelineEditorPage } from "./pages/TimelineEditorPage";
import { VisualStudioPage } from "./pages/VisualStudioPage";
import { YouTubePage } from "./pages/YouTubePage";
import { useUiStore } from "./stores/ui";

export default function App() {
  const activeModuleId = useUiStore((state) => state.activeModule);
  const activeModule = getModule(activeModuleId);

  // Each module is a full page in a single-page shell. Start it at the top.
  useEffect(() => {
    window.scrollTo(0, 0);
  }, [activeModuleId]);

  return (
    <div className="min-h-screen lg:pl-[272px]">
      <Sidebar />
      <div className="flex min-h-screen min-w-0 flex-col">
        <Topbar module={activeModule} />
        <main className="flex-1 px-4 pb-12 pt-5 sm:px-6 lg:px-8 lg:pt-7">
          <div className="mx-auto w-full max-w-[1440px]">
            {activeModuleId === "dashboard" ? (
              <DashboardPage />
            ) : activeModuleId === "projects" ? (
              <ProjectsPage />
            ) : activeModuleId === "audio-studio" ? (
              <AudioStudioPage />
            ) : activeModuleId === "playlists" ? (
              <PlaylistManagerPage />
            ) : activeModuleId === "lyrics" ? (
              <LyricsPage />
            ) : activeModuleId === "timeline" ? (
              <TimelineEditorPage />
            ) : activeModuleId === "render-queue" ? (
              <RenderQueuePage />
            ) : activeModuleId === "video-studio" ? (
              <VisualStudioPage key="visual" section="visual" />
            ) : activeModuleId === "looper-studio" ? (
              <VisualStudioPage key="looper" section="looper" />
            ) : activeModuleId === "visualizer" ? (
              <VisualStudioPage key="visualizer" section="visualizer" />
            ) : activeModuleId === "youtube" ? (
              <YouTubePage />
            ) : activeModuleId === "settings" ? (
              <SettingsPage />
            ) : (
              <ModulePage module={activeModule} />
            )}
          </div>
        </main>
      </div>
    </div>
  );
}
