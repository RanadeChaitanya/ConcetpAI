import { useEffect, useMemo, useState } from "react";
import type { PackageSegment } from "../../../../packages/contracts/typescript/contracts";
import { SIM_IFRAME_SANDBOX, SimBridge, simulationUrl } from "../sim-bridge/bridge";
import { MermaidDiagram } from "./MermaidDiagram";
import styles from "./Player.module.css";

export const reducedMotion = () =>
  typeof window.matchMedia === "function" &&
  window.matchMedia("(prefers-reduced-motion: reduce)").matches;

/** The iframe title (16.7). The package carries no claims, so it is the narration's first sentence. */
export const simTitle = (narration: string) =>
  `Simulation: ${narration.match(/^.*?[.!?](?=\s|$)/)?.[0] ?? narration}`;

const noBridge = () => {};
const ignore = () => {}; // a sim that does not answer is shown as it is; audio keeps going

/** Shows the segment the audio is in (spec 15.3, 16.3 item 5, 16.6). */
export function VisualStage({
  segment,
  simTimeS,
  playing,
  seekVersion,
  onBridge = noBridge,
}: {
  segment: PackageSegment | null;
  simTimeS: number | null;
  playing: boolean;
  seekVersion: number; // changes on every user seek, so the sim is seeked again
  onBridge?: (bridge: SimBridge | null) => void;
}) {
  const [frame, setFrame] = useState<HTMLIFrameElement | null>(null);
  const sim = segment?.sim ?? null;
  const live = sim?.status === "passed" && sim.object_uri !== null;
  const bridge = useMemo(
    () =>
      live && sim && frame?.contentWindow ? new SimBridge(frame.contentWindow, sim.controls) : null,
    [live, sim, frame],
  );

  useEffect(() => {
    if (!bridge) return;
    const detach = bridge.attach(window);
    onBridge(bridge);
    return () => {
      detach();
      onBridge(null);
    };
  }, [bridge, onBridge]);

  // Seek on entry and on every scrub; the sim plays only while the audio plays. With reduced
  // motion it stays paused on its static frame (16.7).
  useEffect(() => {
    if (!bridge || simTimeS === null || !sim) return;
    const still = reducedMotion();
    bridge.send("seek", { t: still ? sim.static_frame_t : simTimeS }).catch(ignore);
    bridge.send(playing && !still ? "play" : "pause").catch(ignore);
    // simTimeS is read on entry, seek and play changes only, not on every frame
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [bridge, segment?.segment_id, seekVersion, playing]);

  if (!segment) return <div className={styles.stage} aria-hidden="true" />;
  const visual = segment.visual;
  const review = segment.status === "human_review" || (sim !== null && sim.status !== "passed");
  let body = null;
  let caption = visual?.alt_text ?? "";
  if (sim && live) {
    body = (
      <iframe
        ref={setFrame}
        className={styles.frame}
        sandbox={SIM_IFRAME_SANDBOX}
        src={simulationUrl(sim.sim_id)}
        title={simTitle(segment.narration)}
      />
    );
  } else if (sim) {
    caption = "Interactive version unavailable";
    body = sim.fallback_visual_uri ? (
      <img className={styles.image} src={sim.fallback_visual_uri} alt={visual?.alt_text ?? ""} />
    ) : null;
  } else if (visual?.image_uri) {
    body = <img className={styles.image} src={visual.image_uri} alt={visual.alt_text} />;
  } else if (visual?.mermaid_source) {
    body = (
      <MermaidDiagram
        source={visual.mermaid_source}
        valid={visual.mermaid_ok === true}
        alt={visual.alt_text}
      />
    );
  }
  return (
    <figure className={styles.figure}>
      <div className={styles.stage}>
        {body}
        {review && <span className={styles.badge}>Under review</span>}
      </div>
      {caption && <figcaption className={styles.note}>{caption}</figcaption>}
    </figure>
  );
}
