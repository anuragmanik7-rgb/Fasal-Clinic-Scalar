// The crop-loss record: a tear-off stub of the slip that the farmer keeps as evidence for a PMFBY claim.
import { Camera, ChevronDown, ClipboardCheck, FileDown, Info, Phone, Timer } from "lucide-react";
import { useEffect, useState, type Ref } from "react";
import type { LossRecord } from "@/lib/api";
import { REPORT_BY_FORMAT, cap, formatDate, numberFmt, seasonLabel } from "@/lib/text";
import { intlLocale, useUi } from "@/lib/ui";
import { cn } from "@/lib/utils";
import { ClaimMessage } from "./ClaimMessage";
import { Gauge, RangeGauge, Row } from "./slip-parts";

const WINDOW_MS = 72 * 3600_000;

export function LossRecordPanel({ rec, lang }: { rec: LossRecord; lang: string }) {
  const { t } = useUi();
  const loc = intlLocale(lang);
  const when = rec.photo?.taken_at || rec.created_at;
  const whenText = formatDate(loc, when, { dateStyle: "medium", timeStyle: "short" });
  const place = rec.location;
  const sourceKey = place?.source === "photo" ? "loss_where_photo" : place?.source === "device" ? "loss_where_device" : "loss_where_district";
  const coord = (v: number) => v.toFixed(5);
  const helpline = (rec.helpline || "14447").replace(/[^\d+]/g, "");
  const season = seasonLabel(rec.season, when);
  const dmg = rec.damage_pct;

  return (
    <section aria-labelledby="loss-title" className="grid min-w-0 grid-cols-1 gap-x-10 gap-y-6 lg:grid-cols-12">
      <div className="min-w-0 lg:col-span-5">
        <h3 id="loss-title" className="t-h3">
          {t("loss_title")}
        </h3>
        <p className="mt-1 text-ink-soft">{t("loss_lead")}</p>
        <ReportBy iso={rec.report_by} lang={lang} />
        <div className="mt-5 flex flex-col gap-2">
          <a href={`tel:${helpline}`} className="btn btn-line justify-start self-start text-left">
            <Phone className="size-5 shrink-0" aria-hidden="true" />
            <span>{t("loss_call")}</span>
          </a>
          {rec.evidence_pdf_url && (
            <a href={rec.evidence_pdf_url} download className="btn btn-line justify-start self-start text-left">
              <FileDown className="size-5 shrink-0" aria-hidden="true" />
              <span>{t("loss_download")}</span>
            </a>
          )}
        </div>
        {rec.intimation && <ClaimMessage m={rec.intimation} />}
      </div>

      <div className="min-w-0 lg:col-span-7">
        <dl className="ruled border-y border-rule">
          <Row label={t("loss_record_id")}>
            <span className="t-num tracking-[0.02em]" lang="en">
              {rec.record_id}
            </span>
          </Row>
          {whenText && (
            <Row label={t("loss_when")}>
              <span className="t-num font-medium">{whenText}</span>
            </Row>
          )}
          {place && (
            <Row label={t("loss_where")}>
              <span className="block text-right">
                <span className="t-num font-medium" lang="en">
                  {coord(place.lat)}, {coord(place.lon)}
                </span>
                <span className="block text-[15px] leading-snug text-ink-soft">
                  {t(sourceKey)}
                  {place.accuracy_m != null && <span className="t-num font-normal"> · ±{numberFmt(lang, place.accuracy_m)} m</span>}
                </span>
              </span>
            </Row>
          )}
          {rec.crop && (
            <Row label={t("crop")}>
              <span className="font-medium" lang="en">
                {cap(rec.crop)}
                {season && <span className="font-normal text-ink-soft"> · {season}</span>}
              </span>
            </Row>
          )}
          <Row label={t("loss_cause")}>
            <span className="font-medium">{rec.cause?.name || "—"}</span>
          </Row>
          <Row label={t("loss_damage")}>
            {dmg ? (
              <RangeGauge low={dmg.low} high={dmg.high} label={`${numberFmt(lang, dmg.low)}–${numberFmt(lang, dmg.high)}%`} />
            ) : (
              <span className="t-num text-ink-soft">—</span>
            )}
          </Row>
          {rec.ai_confidence != null && rec.ai_confidence > 0 && (
            <Row label={t("confidence")}>
              <Gauge value={rec.ai_confidence * 100} label={`${numberFmt(lang, rec.ai_confidence * 100)}%`} tone="ink" />
            </Row>
          )}
        </dl>
        <p className="mt-3 flex items-start gap-2 text-[15px] leading-snug text-ink-soft">
          <Info className="mt-0.5 size-[18px] shrink-0" aria-hidden="true" />
          <span>{t("loss_disclaimer")}</span>
        </p>
      </div>
    </section>
  );
}

/** "Report by": the deadline, ticking down live once it is inside the 72-hour window. */
function ReportBy({ iso, lang }: { iso: string; lang: string }) {
  const { t } = useUi();
  const loc = intlLocale(lang);
  const due = new Date(iso).getTime();
  const [now, setNow] = useState(() => Date.now());
  const left = due - now;
  const live = Number.isFinite(due) && left > 0 && left <= WINDOW_MS;
  useEffect(() => {
    if (!live) return;
    const id = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(id);
  }, [live]);
  if (!Number.isFinite(due)) return null;
  const late = left <= 0;
  return (
    <div className="mt-5 border-t border-rule pt-4">
      <p className="text-[15px] leading-snug text-ink-soft">{t("loss_report_by")}</p>
      <p className={cn("t-h2 t-num mt-0.5", late && "text-laterite")}>
        {formatDate(loc, iso, REPORT_BY_FORMAT)}
      </p>
      {live && (
        <p className="mt-1.5 flex items-center gap-2">
          <Timer className="size-5 shrink-0 text-ink-soft" aria-hidden="true" />
          <span role="timer" className="t-num text-[19px]">
            {countdown(loc, left)}
          </span>
        </p>
      )}
      <p className="mt-2 text-[15px] leading-snug text-ink-soft">{t("loss_report_note")}</p>
    </div>
  );
}

type DurationFormatCtor = new (loc: string, o: Record<string, string>) => { format: (d: Record<string, number>) => string };

function countdown(loc: string, ms: number): string {
  const s = Math.max(0, Math.floor(ms / 1000));
  const parts = { hours: Math.floor(s / 3600), minutes: Math.floor((s % 3600) / 60), seconds: s % 60 };
  const DF = (Intl as unknown as { DurationFormat?: DurationFormatCtor }).DurationFormat;
  if (DF) {
    try {
      return new DF(loc, { style: "narrow", numberingSystem: "latn" }).format(parts);
    } catch {
      /* fall through */
    }
  }
  const p2 = (n: number) => String(n).padStart(2, "0");
  return `${parts.hours}:${p2(parts.minutes)}:${p2(parts.seconds)}`;
}

/* ── The "Crop loss" section ───────────────────────────────────────────── */
/** The newest record as a printed stub, earlier ones from this session below it; an empty state before any photo. */
export function LossSection(props: { records: LossRecord[]; lang: string; onTakePhoto: () => void; headingRef: Ref<HTMLHeadingElement> }) {
  const { records, lang, onTakePhoto, headingRef } = props;
  const { t } = useUi();
  const loc = intlLocale(lang);
  const [latest, ...earlier] = records;
  return (
    <section aria-labelledby="sec-loss" className="pt-6 lg:pt-10">
      <h1 id="sec-loss" ref={headingRef} tabIndex={-1} className="t-display focus-quiet">
        {t("nav_loss")}
      </h1>
      {latest ? (
        <>
          <div className="slip mt-8 px-5 pb-6 md:px-8 md:pb-7">
            <LossRecordPanel rec={latest} lang={lang} />
          </div>
          {earlier.length > 0 && (
            <ul className="ruled mt-8 border-y border-rule">
              {earlier.map((r) => (
                <li key={r.record_id}>
                  <details className="group">
                    <summary className="flex min-h-14 cursor-pointer list-none items-center gap-3 py-3 [&::-webkit-details-marker]:hidden">
                      <span className="min-w-0 flex-1">
                        <span className="t-num block font-semibold" lang="en">
                          {r.record_id}
                        </span>
                        <span className="block text-[15px] leading-snug text-ink-soft">
                          {r.crop && <span lang="en">{cap(r.crop)} · </span>}
                          <span className="t-num font-normal">{formatDate(loc, r.photo?.taken_at || r.created_at, { dateStyle: "medium", timeStyle: "short" })}</span>
                        </span>
                      </span>
                      <ChevronDown className="size-5 shrink-0 text-ink-soft transition-transform group-open:rotate-180" aria-hidden="true" />
                    </summary>
                    <div className="pb-6 pt-2">
                      <LossRecordPanel rec={r} lang={lang} />
                    </div>
                  </details>
                </li>
              ))}
            </ul>
          )}
        </>
      ) : (
        <div className="mt-8 grid grid-cols-1 gap-6 lg:grid-cols-12">
          <div className="rounded-md border-[1.5px] border-dashed border-field bg-card px-5 py-6 md:px-8 md:py-7 lg:col-span-7">
            <span className="grid size-14 place-items-center rounded-full bg-ink text-paper">
              <ClipboardCheck className="size-7" aria-hidden="true" />
            </span>
            <h2 className="t-h2 mt-4">{t("loss_empty_title")}</h2>
            <p className="mt-2 max-w-[52ch] text-ink-soft">{t("loss_empty_body")}</p>
            <button type="button" className="btn btn-primary mt-5" onClick={onTakePhoto}>
              <Camera className="size-5" aria-hidden="true" />
              <span>{t("loss_empty_cta")}</span>
            </button>
          </div>
          {/* How to report: the 72-hour rule and the helpline. */}
          <div className="rounded-md border border-rule bg-card px-5 py-6 md:px-8 md:py-7 lg:col-span-5">
            <p className="t-h3">{t("loss_report_note")}</p>
            <p className="mt-2 text-ink-soft">{t("loss_lead")}</p>
            <a href="tel:14447" className="btn btn-line mt-5 justify-start text-left">
              <Phone className="size-5 shrink-0" aria-hidden="true" />
              <span>{t("loss_call")}</span>
            </a>
          </div>
        </div>
      )}
    </section>
  );
}
