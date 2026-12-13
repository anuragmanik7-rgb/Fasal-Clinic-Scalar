import { useEffect, useState, type RefObject } from "react";
import type { ResultData } from "@/lib/api";
import { useUi } from "@/lib/ui";
import { cn } from "@/lib/utils";
import { LeafReport } from "./LeafReport";

type Leaf = { id: string; title: string; credit: string; image: string };
type Data = { leaves: Leaf[]; results: Record<string, Record<string, ResultData>> };

const LANGS: [string, string][] = [
  ["en", "English"], ["hi", "हिन्दी"], ["hne", "छत्तीसगढ़ी"], ["mr", "मराठी"], ["bn", "বাংলা"], ["or", "ଓଡ଼ିଆ"],
  ["pa", "ਪੰਜਾਬੀ"], ["gu", "ગુજરાતી"], ["kn", "ಕನ್ನಡ"], ["te", "తెలుగు"], ["ta", "தமிழ்"],
];

/** Real reports: each sample leaf photo was run through the live leaf check once in every language. */
export function SamplesSection({ headingRef }: { headingRef: RefObject<HTMLHeadingElement | null> }) {
  const { t, lang: uiLang } = useUi();
  const [data, setData] = useState<Data | null>(null);
  const [err, setErr] = useState(false);
  const [leaf, setLeaf] = useState<string | null>(null);
  const [lang, setLang] = useState<string>(LANGS.some(([c]) => c === uiLang) ? uiLang : "en");

  useEffect(() => {
    fetch("/static/samples/data.json")
      .then((r) => (r.ok ? r.json() : Promise.reject()))
      .then((d: Data) => {
        setData(d);
        setLeaf(d.leaves[0]?.id ?? null);
      })
      .catch(() => setErr(true));
  }, []);

  const cur = data && leaf ? data.leaves.find((l) => l.id === leaf) : null;
  const res = data && leaf ? data.results[leaf]?.[lang] : null;

  return (
    <section className="mx-auto max-w-5xl px-4 pb-24 pt-6 md:px-8" aria-labelledby="samples-title">
      <h1 id="samples-title" ref={headingRef} tabIndex={-1} className="t-display-s outline-none">
        {t("nav_samples")}
      </h1>
      <p className="mt-2 max-w-[70ch] text-ink-soft">
        Real analysis reports: five leaf photos, each checked by the live Fasal Clinic leaf doctor in all 11 languages, 55 reports in all. Pick a leaf and a language to
        see exactly what a farmer gets, then download it as a PDF. Two leaves are named with confidence; three come back “not sure,
        send a clearer photo”. That is the app refusing to guess rather than give wrong spray advice.
      </p>

      {err && <p className="mt-6 text-laterite">Samples could not load. Please refresh.</p>}

      {data && (
        <>
          <h2 className="t-label mt-6 font-semibold uppercase tracking-wide text-haldi">1 · Pick a leaf</h2>
          <div className="mt-2 grid grid-cols-2 gap-3 sm:grid-cols-5">
            {data.leaves.map((l) => (
              <button
                key={l.id}
                type="button"
                onClick={() => setLeaf(l.id)}
                aria-pressed={leaf === l.id}
                className={cn(
                  "overflow-hidden rounded-xl border-2 bg-card text-left transition",
                  leaf === l.id ? "border-haldi shadow-md" : "border-rule hover:border-ink-soft",
                )}
              >
                <img src={l.image} alt={l.title} className="aspect-[4/3] w-full object-cover" loading="lazy" />
                <span className="block px-2 py-1.5 text-[15px] font-semibold">{l.title}</span>
              </button>
            ))}
          </div>

          <h2 className="t-label mt-6 font-semibold uppercase tracking-wide text-haldi">2 · Pick a language</h2>
          <div className="mt-2 flex flex-wrap gap-2">
            {LANGS.map(([c, name]) => (
              <button
                key={c}
                type="button"
                onClick={() => setLang(c)}
                aria-pressed={lang === c}
                lang={c}
                className={cn(
                  "rounded-full border px-3.5 py-1.5 text-[15px]",
                  lang === c ? "border-ink bg-ink text-paper" : "border-rule bg-card hover:border-ink-soft",
                )}
              >
                {name}
              </button>
            ))}
          </div>

          <h2 className="t-label mt-6 font-semibold uppercase tracking-wide text-haldi">3 · The report</h2>
          <div className="mt-2">
            {res && cur ? (
              <LeafReport key={`${leaf}-${lang}`} result={res} image={cur.image} />
            ) : (
              <p className="text-ink-soft">—</p>
            )}
            {cur && <p className="mt-2 text-[13px] text-ink-soft">Photo: {cur.credit}</p>}
          </div>
        </>
      )}
    </section>
  );
}
