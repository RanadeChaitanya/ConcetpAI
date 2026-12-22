import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useState } from "react";
import { ApiFailure } from "../api/client";
import { AppBar } from "../components/AppBar";
import { EntryScreen } from "../screens/EntryScreen";
import { ConceptScreen } from "../player/ConceptScreen";
import { GeneratingScreen } from "../screens/GeneratingScreen";
import styles from "./App.module.css";
import { conceptRoute, usePath } from "./route";
import { useAppStore } from "./store";

// An answer the API gave on purpose (not found, not ready, refused) is not tried again.
const retryOnce = (failures: number, error: Error) =>
  failures < 1 && !(error instanceof ApiFailure && error.body.code !== "internal");

function Screens() {
  const run = useAppStore((state) => state.run);
  const conceptId = conceptRoute(usePath());
  if (conceptId) return <ConceptScreen key={conceptId} conceptId={conceptId} />;
  return run ? <GeneratingScreen key={run.id} runId={run.id} depth={run.depth} /> : <EntryScreen />;
}

export function App() {
  const [client] = useState(
    () => new QueryClient({ defaultOptions: { queries: { retry: retryOnce } } }),
  );
  return (
    <QueryClientProvider client={client}>
      <AppBar />
      <main className={styles.main}>
        <Screens />
      </main>
    </QueryClientProvider>
  );
}
