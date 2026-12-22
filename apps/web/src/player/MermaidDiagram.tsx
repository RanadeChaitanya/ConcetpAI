import { useEffect, useId, useState } from "react";
import styles from "./Player.module.css";

/** A diagram the server checked (`mermaid_ok`), drawn in the browser (spec 16.4 VisualStage). */
export function MermaidDiagram({
  source,
  valid,
  alt,
}: {
  source: string;
  valid: boolean;
  alt: string;
}) {
  const id = `mermaid-${useId().replace(/[^a-zA-Z0-9]/g, "")}`;
  const [drawn, setDrawn] = useState<{ source: string; svg: string | null } | null>(null);

  useEffect(() => {
    if (!valid) return;
    let live = true;
    // Loaded on first use: Mermaid is large and most segments have no diagram.
    import("mermaid")
      .then(async ({ default: mermaid }) => {
        // "strict" sanitises labels and turns off click handlers and scripts in the diagram.
        mermaid.initialize({ startOnLoad: false, securityLevel: "strict" });
        const { svg } = await mermaid.render(id, source);
        if (live) setDrawn({ source, svg });
      })
      .catch(() => live && setDrawn({ source, svg: null }));
    return () => {
      live = false;
    };
  }, [id, source, valid]);

  const svg = drawn?.source === source ? drawn.svg : undefined;
  if (valid && svg) {
    return (
      <div
        className={styles.diagram}
        role="img"
        aria-label={alt}
        // Mermaid's own output in strict mode, already sanitised by it.
        dangerouslySetInnerHTML={{ __html: svg }}
      />
    );
  }
  if (valid && svg === undefined) return <div className={styles.diagram} aria-busy="true" />;
  return (
    <figure className={styles.diagram}>
      <figcaption className={styles.note}>Diagram source (could not be drawn)</figcaption>
      <pre className={styles.mermaid} role="img" aria-label={alt}>
        {source}
      </pre>
    </figure>
  );
}
