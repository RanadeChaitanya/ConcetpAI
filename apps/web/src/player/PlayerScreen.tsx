// Screen 4: the concept player (spec 16.3). It plays a package; loading one is outside this screen.
import type { ConceptPackage } from "../../../../packages/contracts/typescript/contracts";
import { Card, CardHeader } from "../components/Card";
import { AtomIcon, BulbIcon } from "../components/icons";
import { SegmentedControl } from "../components/SegmentedControl";
import styles from "./Player.module.css";

const DEPTHS = [
  { value: 1, label: "1" },
  // shortcut: one depth is generated until Phase 9, so the others cannot be chosen yet
  { value: 2, label: "2", disabled: true },
  { value: 3, label: "3", disabled: true },
] as const;
const DEPTH_NAMES = { 1: "Simple", 2: "Detailed", 3: "Full" } as const;
const DOMAIN_ICONS: Record<string, () => JSX.Element> = { mechanics: AtomIcon };

export function PlayerScreen({ pkg, domain }: { pkg: ConceptPackage; domain: string }) {
  const DomainIcon = DOMAIN_ICONS[domain.toLowerCase()] ?? BulbIcon;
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
    </div>
  );
}
