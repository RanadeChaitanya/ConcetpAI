// Screen 4: the concept player (spec 16.3). It plays a package; loading one is outside this screen.
import { useState } from "react";
import type { ConceptPackage } from "../../../../packages/contracts/typescript/contracts";
import { Card, CardHeader } from "../components/Card";
import { AtomIcon, BulbIcon, ClockIcon, LayersIcon, ShieldCheckIcon } from "../components/icons";
import { PrimaryButton } from "../components/PrimaryButton";
import { StatItem } from "../components/StatItem";
import { SegmentedControl } from "../components/SegmentedControl";
import type { SimBridge } from "../sim-bridge/bridge";
import { BuildUpon } from "./BuildUpon";
import { PlayerBar } from "./PlayerBar";
import { SimControls } from "./SimControls";
import { TermsList } from "./TermsList";
import { TranscriptView } from "./TranscriptView";
import styles from "./Player.module.css";
import { clock, cue } from "./sync";
import { usePlayer } from "./usePlayer";
import { VisualStage } from "./VisualStage";

const DEPTHS = [
  { value: 1, label: "1" },
  // shortcut: one depth is generated until Phase 9, so the others cannot be chosen yet
  { value: 2, label: "2", disabled: true },
  { value: 3, label: "3", disabled: true },
] as const;
const DEPTH_NAMES = { 1: "Simple", 2: "Detailed", 3: "Full" } as const;
const DOMAIN_ICONS: Record<string, () => JSX.Element> = { mechanics: AtomIcon };

// shortcut: the app has no concept route yet, so opening a linked concept is left to the caller
const stay = () => {};

export function PlayerScreen({
  pkg,
  domain,
  onOpenConcept = stay,
}: {
  pkg: ConceptPackage;
  domain: string;
  onOpenConcept?: (conceptId: string) => void;
}) {
  const DomainIcon = DOMAIN_ICONS[domain.toLowerCase()] ?? BulbIcon;
  const [terms, setTerms] = useState(false);
  const player = usePlayer(pkg.audio_mp3_url, pkg.duration_s, () => setTerms(true));
  const [buildUpon, setBuildUpon] = useState(false);
  const [bridge, setBridge] = useState<SimBridge | null>(null);
  const words = pkg.segments.flatMap((segment) => segment.words);
  const now = cue(player.time, words, pkg.segments);
  const segment = pkg.segments.find((item) => item.segment_id === now.segmentId) ?? null;
  const verified = pkg.segments.filter((segment) => segment.status === "passed").length;
  return (
    <div className={styles.player}>
      <Card
        header={
          <CardHeader
            icon={<DomainIcon />}
            title={pkg.title}
            actions={
              <SegmentedControl
                legend="Depth"
                options={DEPTHS}
                value={pkg.depth}
                onChange={() => {}}
              />
            }
          />
        }
      >
        <p className={styles.subtitle}>
          {domain} · Depth {pkg.depth}, {DEPTH_NAMES[pkg.depth]}
        </p>
        <p className={styles.note}>Depths 2 and 3 come in Phase 9.</p>
      </Card>
      <Card header={<CardHeader icon={<BulbIcon />} title="About" />}>
        <p>{pkg.summary}</p>
        <div className={styles.actions}>
          <PrimaryButton onClick={() => void player.play()}>Play story</PrimaryButton>
          <PrimaryButton aria-expanded={buildUpon} onClick={() => setBuildUpon(!buildUpon)}>
            Build upon
          </PrimaryButton>
        </div>
        {buildUpon && <BuildUpon graph={pkg.graph_links} onOpen={onOpenConcept} />}
      </Card>
      <div className={styles.stats}>
        <StatItem icon={<ClockIcon />} label="Duration" value={clock(pkg.duration_s)} />
        <StatItem
          icon={<LayersIcon />}
          label="Depth"
          value={`${pkg.depth}, ${DEPTH_NAMES[pkg.depth]}`}
        />
        <div>
          <StatItem
            icon={<ShieldCheckIcon />}
            label="Verified"
            value={`${verified} of ${pkg.segments.length} segments`}
          />
          {pkg.status === "completed_with_review" && (
            <p className={styles.note}>Some parts are still being reviewed.</p>
          )}
        </div>
      </div>
      <VisualStage
        segment={segment}
        simTimeS={now.simTimeS}
        playing={player.playing}
        seekVersion={player.seekVersion}
        onBridge={setBridge}
      />
      {bridge && segment?.sim && (
        <SimControls
          key={segment.sim.sim_id}
          bridge={bridge}
          controls={segment.sim.controls}
          audioPlaying={player.playing}
        />
      )}
      {player.failed && (
        <div className={styles.notice} role="alert">
          <p>The audio could not be loaded. The transcript below can still be read.</p>
          <button type="button" onClick={player.retry}>
            Retry audio
          </button>
        </div>
      )}
      <PlayerBar player={player} durationS={pkg.duration_s} segments={pkg.segments} />
      <TranscriptView
        segments={pkg.segments}
        activeWord={now.word}
        activeSegment={now.segmentId}
        onSeek={player.seek}
      />
      <button type="button" aria-expanded={terms} onClick={() => setTerms(!terms)}>
        Terms
      </button>
      {terms && <TermsList pkg={pkg} onJump={player.seek} />}
      <audio {...player.audio} />
    </div>
  );
}
