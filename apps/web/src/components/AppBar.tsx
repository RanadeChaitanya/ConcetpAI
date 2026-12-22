import { useState } from "react";
import styles from "./AppBar.module.css";
import { BulbIcon, MenuIcon, UserIcon } from "./icons";

export function Logo() {
  return (
    <span className={styles.logo}>
      <span className={styles.mark}>
        <BulbIcon />
      </span>
      Concept Learn
    </span>
  );
}

export function ProfileMenu() {
  const [open, setOpen] = useState(false);
  return (
    <div className={styles.profile}>
      <button
        type="button"
        className={styles.iconButton}
        aria-label="Profile"
        aria-expanded={open}
        aria-controls="profile-menu"
        onClick={() => setOpen(!open)}
      >
        <UserIcon />
      </button>
      {open && (
        <div id="profile-menu" className={styles.menu}>
          Anonymous learner
        </div>
      )}
    </div>
  );
}

export function AppBar({ onMenu }: { onMenu?: () => void }) {
  return (
    <header className={styles.bar}>
      <button type="button" className={styles.iconButton} aria-label="Menu" onClick={onMenu}>
        <MenuIcon />
      </button>
      <Logo />
      <ProfileMenu />
    </header>
  );
}
