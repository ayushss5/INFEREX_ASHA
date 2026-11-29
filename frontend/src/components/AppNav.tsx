import { BellIcon, ClipboardListIcon, GlobeIcon, HeartPulseIcon, HomeIcon, MicIcon, RupeeIcon, UserIcon } from "./Icons";
import { uiCopy } from "../shared/copy";

export type AshaTab = "home" | "visits" | "record" | "incentives" | "profile";

/**
 * Top navigation bar — follows the shared reference:
 * Left: indigo rounded-square heart-pulse emblem + Bolo ASHA brand.
 * Center: airy borderless links (Home, My Visits, Incentives) + prominent compact New Visit action.
 * Right: language switch, minimalist Bell (status/reminders), and Profile icon.
 */
export function TopNavbar({
  appName,
  lang,
  changeLangLabel,
  active,
  showLinks,
  hasAlert,
  onSelect,
  onChangeLanguage,
  onToggleNotifications,
}: {
  appName: string;
  lang: string;
  changeLangLabel: string;
  active: AshaTab;
  showLinks: boolean;
  hasAlert: boolean;
  onSelect: (tab: AshaTab) => void;
  onChangeLanguage: () => void;
  onToggleNotifications: () => void;
}) {
  const navLinks: { id: AshaTab; label: string }[] = [
    { id: "home", label: uiCopy(lang, "nav_home") },
    { id: "visits", label: uiCopy(lang, "nav_my_visits") },
    { id: "incentives", label: uiCopy(lang, "nav_incentives") },
  ];

  return (
    <header className="top-nav-shell">
      <div className="top-nav-bar" data-testid="top-navbar">
        <div className="top-nav-brand">
          <button
            type="button"
            className="brand-home-btn"
            onClick={() => showLinks && onSelect("home")}
            aria-label={appName}
          >
            <span className="brand-mark" aria-hidden="true">
              <HeartPulseIcon size={20} />
            </span>
            <h1 className="app-name">{appName}</h1>
          </button>
        </div>

        {showLinks && (
          <nav className="top-nav-links" aria-label="Primary navigation" data-testid="desktop-nav">
            {navLinks.map((item) => {
              const isCurrent = active === item.id;
              return (
                <button
                  key={item.id}
                  type="button"
                  className={`top-nav-link${isCurrent ? " is-active" : ""}`}
                  aria-current={isCurrent ? "page" : undefined}
                  onClick={() => onSelect(item.id)}
                  data-nav={item.id}
                >
                  {item.label}
                </button>
              );
            })}
            <button
              type="button"
              className={`top-nav-new-visit${active === "record" ? " is-active" : ""}`}
              onClick={() => onSelect("record")}
              data-nav="record"
            >
              <MicIcon size={15} />
              <span>{uiCopy(lang, "nav_record")}</span>
            </button>
          </nav>
        )}

        <div className="top-nav-utilities">
          {showLinks && <span className="top-nav-divider" aria-hidden="true" />}
          <button
            type="button"
            className="nav-lang-btn change-lang"
            onClick={onChangeLanguage}
            aria-label={changeLangLabel}
            title={changeLangLabel}
          >
            <GlobeIcon size={15} />
            <span className="nav-lang-text">{changeLangLabel}</span>
          </button>

          {showLinks && (
            <>
              <button
                type="button"
                className="nav-icon-btn"
                onClick={onToggleNotifications}
                aria-label={uiCopy(lang, "nav_notifications")}
                data-testid="nav-bell"
              >
                <BellIcon size={19} />
                {hasAlert && <span className="nav-icon-dot" aria-hidden="true" />}
              </button>

              <button
                type="button"
                className={`nav-icon-btn nav-profile-desktop${active === "profile" ? " is-active" : ""}`}
                aria-current={active === "profile" ? "page" : undefined}
                aria-label={uiCopy(lang, "nav_profile")}
                onClick={() => onSelect("profile")}
                data-nav="profile"
              >
                <UserIcon size={19} />
              </button>
            </>
          )}
        </div>
      </div>
    </header>
  );
}

/**
 * Mobile bottom navigation bar — follows the shared reference:
 * Warm ivory bar with 5 even items on a calm horizontal baseline, crisp outline icons above labels,
 * and centered "New visit" (mic icon + bold label) as the primary action.
 */
export function MobileBottomNav({
  active,
  lang,
  onSelect,
  visitCount,
}: {
  active: AshaTab;
  lang: string;
  onSelect: (tab: AshaTab) => void;
  visitCount?: number;
}) {
  const items: { id: AshaTab; label: string; icon: typeof HomeIcon; primary?: boolean }[] = [
    { id: "home", label: uiCopy(lang, "nav_home"), icon: HomeIcon },
    { id: "visits", label: uiCopy(lang, "nav_visits"), icon: ClipboardListIcon },
    { id: "record", label: uiCopy(lang, "nav_record"), icon: MicIcon, primary: true },
    { id: "incentives", label: uiCopy(lang, "nav_incentives"), icon: RupeeIcon },
    { id: "profile", label: uiCopy(lang, "nav_profile"), icon: UserIcon },
  ];

  return (
    <div className="mobile-nav-slot">
      <nav className="mobile-nav-bar" aria-label="Mobile navigation" data-testid="mobile-nav">
        <ul className="mobile-nav-list">
          {items.map((item) => {
            const Icon = item.icon;
            const isCurrent = active === item.id;
            return (
              <li key={item.id} className="mobile-nav-item">
                <button
                  type="button"
                  className={`mobile-nav-btn${isCurrent ? " is-active" : ""}${item.primary ? " is-primary" : ""}`}
                  aria-current={isCurrent ? "page" : undefined}
                  onClick={() => onSelect(item.id)}
                  data-nav={item.id}
                >
                  <span className="mobile-nav-icon">
                    <Icon size={20} strokeWidth={item.primary || isCurrent ? 2.1 : 1.7} />
                    {item.id === "visits" && typeof visitCount === "number" && visitCount > 0 && (
                      <span className="mobile-nav-badge" aria-hidden="true">{visitCount > 99 ? "99+" : visitCount}</span>
                    )}
                  </span>
                  <span className="mobile-nav-label">{item.label}</span>
                </button>
              </li>
            );
          })}
        </ul>
      </nav>
    </div>
  );
}
