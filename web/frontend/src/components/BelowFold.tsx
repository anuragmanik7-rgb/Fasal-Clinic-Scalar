import { Phone, TriangleAlert } from "lucide-react";
import { useEffect, useState, type Ref } from "react";
import type { Helpline } from "@/lib/api";
import { cap } from "@/lib/text";
import { useUi } from "@/lib/ui";

/** The "Help" section: people to call first, then what to watch for this season. */
export function HelpSection({ stateName, district, headingRef }: { stateName: string; district: string; headingRef: Ref<HTMLHeadingElement> }) {
  const { t } = useUi();
  return (
    <section aria-labelledby="sec-help" className="pt-6 lg:pt-10">
      <h1 id="sec-help" ref={headingRef} tabIndex={-1} className="t-display focus-quiet">
        {t("nav_help")}
      </h1>
      <div className="mt-8 grid grid-cols-1 gap-x-6 gap-y-12 lg:grid-cols-12">
        <div className="min-w-0 lg:col-span-5">
          <TalkToPerson stateName={stateName} district={district} />
        </div>
        <div className="min-w-0 lg:col-span-7 lg:pl-8">
          <SeasonStrip />
        </div>
      </div>
    </section>
  );
}

/** "This season": a quiet ruled strip of crops with their sowing window and what to watch for. */
export function SeasonStrip() {
  const { t, meta } = useUi();
  const s = meta.season;
  if (!s || !s.crops?.length) return null;
  return (
    <section aria-labelledby="season-title" className="min-w-0">
      <div className="flex flex-wrap items-baseline gap-x-3">
        <h2 id="season-title" className="t-h2">
          {t("season_title")}
        </h2>
        <span className="t-h3 text-ink-soft" lang="en">
          {s.name}
        </span>
      </div>
      <ul className="ruled mt-3 border-y border-rule">
        {s.crops.map((c) => (
          <li key={c.crop} className="py-3">
            <div className="flex flex-wrap items-baseline justify-between gap-x-4">
              <span className="t-h3" lang="en">
                {cap(c.crop)}
              </span>
              {c.sowing && (
                <span className="text-[15px] leading-snug">
                  <span className="text-ink-soft">{t("season_sow")}</span>{" "}
                  <span className="t-num font-medium" lang="en">
                    {c.sowing}
                  </span>
                </span>
              )}
            </div>
            {c.watch && c.watch.length > 0 && (
              <p className="mt-1 text-[15px] leading-snug">
                <span className="text-ink-soft">{t("season_watch")}</span>{" "}
                <span lang="en">{c.watch.join(" · ")}</span>
              </p>
            )}
          </li>
        ))}
      </ul>
    </section>
  );
}

/** "Talk to a person": national helplines and the nearest KVK, refetched when the state changes. */
export function TalkToPerson({ stateName, district }: { stateName: string; district: string }) {
  const { t, lang, backend } = useUi();
  const [data, setData] = useState<Helpline | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    let live = true;
    setFailed(false);
    backend
      .helpline(stateName, district, lang)
      .then((h) => live && setData(h))
      .catch(() => live && setFailed(true));
    return () => {
      live = false;
    };
  }, [backend, stateName, district, lang]);

  const tel = (n: string) => `tel:${n.replace(/[^\d+]/g, "")}`;
  const seen = new Set<string>();
  const lines = (data?.national ?? []).filter((h) => {
    const k = `${h.number}|${h.desc}`;
    if (seen.has(k)) return false;
    seen.add(k);
    return true;
  });

  return (
    <section aria-labelledby="help-title" className="min-w-0">
      <h2 id="help-title" className="t-h2">
        {t("help_title")}
      </h2>
      {failed && (
        <p className="mt-3 flex items-start gap-2 text-ink-soft">
          <TriangleAlert className="mt-1 size-5 shrink-0" aria-hidden="true" />
          {t("error_generic")}
        </p>
      )}
      <ul className="ruled mt-3 border-y border-rule">
        {lines.map((h) => (
          <li key={h.key + h.number}>
            <a href={tel(h.number)} className="flex min-h-12 items-center gap-3 py-2.5">
              <Phone className="size-5 shrink-0 text-ink-soft" aria-hidden="true" />
              <span className="min-w-0 flex-1">{h.desc}</span>
              <span className="t-num shrink-0 underline decoration-rule decoration-1 underline-offset-4">{h.number}</span>
            </a>
          </li>
        ))}
      </ul>
      {data?.kvk && (
        <div className="mt-4">
          <p className="text-[15px] leading-snug text-ink-soft">{t("help_kvk")}</p>
          <p className="t-h3 mt-0.5">{data.kvk.name}</p>
          {data.kvk.district && <p className="text-ink-soft">{data.kvk.district}</p>}
          {data.kvk.phone && (
            <a href={tel(data.kvk.phone)} className="btn btn-line mt-2">
              <Phone className="size-5" aria-hidden="true" />
              <span className="t-num">{data.kvk.phone}</span>
            </a>
          )}
        </div>
      )}
    </section>
  );
}
