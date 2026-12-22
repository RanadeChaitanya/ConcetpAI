// /concepts/:conceptId: loads the concept and its depth 1 package, then shows the player.
import { useQuery } from "@tanstack/react-query";
import { ApiFailure, api, userMessage } from "../api/client";
import { navigate } from "../app/route";
import styles from "./Player.module.css";
import { PlayerScreen } from "./PlayerScreen";
import { PlayerSkeleton, StillGenerating } from "./StillGenerating";

// shortcut: depth 1 only until Phase 9 generates the others
const DEPTH = 1;

export function ConceptScreen({ conceptId }: { conceptId: string }) {
  const concept = useQuery({
    queryKey: ["concept", conceptId],
    queryFn: () => api.getConcept(conceptId),
  });
  const pkg = useQuery({
    queryKey: ["package", conceptId, DEPTH],
    queryFn: () => api.getPackage(conceptId, DEPTH),
  });
  const error = pkg.error ?? concept.error;
  if (error) {
    if (error instanceof ApiFailure && error.body.code === "not_ready") {
      return <StillGenerating nearest={null} onOpenDepth={() => {}} />;
    }
    return (
      <p className={styles.error} role="alert">
        {userMessage(error)}
      </p>
    );
  }
  if (!pkg.data || !concept.data) return <PlayerSkeleton />;
  return (
    <PlayerScreen
      pkg={pkg.data}
      domain={concept.data.domain}
      onOpenConcept={(id) => navigate(`/concepts/${encodeURIComponent(id)}`)}
    />
  );
}
