import { useEffect, useState } from "react";
import { listVisits } from "../lib/api";
import type { VisitListItem } from "../lib/types";
import { useI18n } from "../shared/i18n";

/** The worker's own saved visits, from the database (live mode never shows demo records). */
export function MyVisits({ workerId, demo, refresh }: { workerId: string; demo: boolean; refresh: number }) {
  const { t, pack } = useI18n();
  const [items, setItems] = useState<VisitListItem[] | null>(null);
  useEffect(() => {
    let live = true;
    listVisits({ worker_id: workerId, include_synthetic: demo ? undefined : "false" })
      .then((v) => { if (live) setItems(v.slice(0, 20)); })
      .catch(() => { if (live) setItems(null); });
    return () => { live = false; };
  }, [workerId, demo, refresh]);
  if (items === null) return null;
  return (
    <section className="my-visits" data-testid="my-visits" aria-labelledby="my-visits-title">
      <h2 id="my-visits-title">{t("my_visits")}</h2>
      {items.length === 0 ? <p className="no-visits">{t("no_visits")}</p> : (
        <ol>
          {items.map(({ visit, is_complete }) => (
            <li key={visit.id} data-visit-id={visit.id}>
              <span className="mv-when">{visit.confirmed_at ? new Date(visit.confirmed_at).toLocaleString(pack.code === "en" ? "en-IN" : `${pack.code}-IN`, { dateStyle: "medium", timeStyle: "short" }) : ""}</span>
              <span className="mv-what">
                {[visit.village.value, visit.households_visited.value != null ? `${t("field.households_visited")}: ${visit.households_visited.value}` : null,
                  ...visit.entries.map((e) => t(`entry.${e.type}`))].filter(Boolean).join(" · ")}
              </span>
              <span className={`mv-status ${is_complete ? "is-complete" : "needs-check"}`}>
                {is_complete ? t("visit_complete") : t("visit_needs_check")}
              </span>
              {visit.is_synthetic && <span className="mv-demo">{t("demo_data")}</span>}
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}
