import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useState } from "react";
import { AppBar } from "../components/AppBar";
import { EntryScreen } from "../screens/EntryScreen";
import { GeneratingScreen } from "../screens/GeneratingScreen";
import styles from "./App.module.css";
import { useAppStore } from "./store";

function Screens() {
  const run = useAppStore((state) => state.run);
  return run ? <GeneratingScreen key={run.id} runId={run.id} depth={run.depth} /> : <EntryScreen />;
}

export function App() {
  const [client] = useState(() => new QueryClient({ defaultOptions: { queries: { retry: 1 } } }));
  return (
    <QueryClientProvider client={client}>
      <AppBar />
      <main className={styles.main}>
        <Screens />
      </main>
    </QueryClientProvider>
  );
}
