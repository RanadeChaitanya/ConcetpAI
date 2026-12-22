import { useState } from "react";
import type { SimParam } from "../../../../packages/contracts/typescript/contracts";
import { SecondaryButton } from "../components/PrimaryButton";
import type { SimBridge } from "../sim-bridge/bridge";
import styles from "./Player.module.css";

const defaults = (controls: SimParam[]) =>
  Object.fromEntries(controls.map((control) => [control.name, control.default]));

/** One slider per control, sent through the bridge (spec 16.3 item 7). */
export function SimControls({
  bridge,
  controls,
  audioPlaying,
}: {
  bridge: SimBridge;
  controls: SimParam[];
  audioPlaying: boolean;
}) {
  const [values, setValues] = useState(() => defaults(controls));
  const [problem, setProblem] = useState<string | null>(null);
  const send = (op: "setParam" | "reset" | "play" | "pause", args = {}) =>
    bridge.send(op, args).then(
      () => setProblem(null),
      (error: Error) => setProblem(error.message),
    );
  return (
    <section className={styles.controls} aria-label="Simulation controls">
      {controls.map((control) => (
        <label key={control.name} className={styles.slider}>
          <span>
            {control.label}: <output>{values[control.name]}</output>
          </span>
          <input
            type="range"
            aria-label={control.label}
            min={control.min}
            max={control.max}
            step={control.step}
            value={values[control.name]}
            onChange={(event) => {
              const value = Number(event.target.value);
              setValues({ ...values, [control.name]: value });
              void send("setParam", { name: control.name, value });
            }}
          />
        </label>
      ))}
      <div className={styles.actions}>
        <SecondaryButton
          onClick={() => {
            setValues(defaults(controls));
            void send("reset");
          }}
        >
          Reset
        </SecondaryButton>
        {/* While the audio plays, the simulation follows it. */}
        <SecondaryButton disabled={audioPlaying} onClick={() => void send("play")}>
          Play simulation
        </SecondaryButton>
        <SecondaryButton disabled={audioPlaying} onClick={() => void send("pause")}>
          Pause simulation
        </SecondaryButton>
      </div>
      {problem && (
        <p className={styles.error} role="alert">
          {problem}
        </p>
      )}
    </section>
  );
}
