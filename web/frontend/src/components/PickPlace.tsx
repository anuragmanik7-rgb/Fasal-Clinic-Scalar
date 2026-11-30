// Shown on location-based pages until the farmer has chosen a state and district.
import { MapPin } from "lucide-react";
import { useUi } from "@/lib/ui";

export function PickPlace() {
  const { t } = useUi();
  return (
    <p className="mt-8 flex max-w-2xl items-start gap-3 rounded-md border border-dashed border-rule bg-card px-5 py-5">
      <MapPin className="mt-1 size-5 shrink-0 text-ink-soft" aria-hidden="true" />
      <span className="t-h3">{t("pick_place")}</span>
    </p>
  );
}
