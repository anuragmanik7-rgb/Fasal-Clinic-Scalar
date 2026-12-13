import * as Dialog from "@radix-ui/react-dialog";
import { Camera, ImagePlus, RefreshCw, X } from "lucide-react";
import { forwardRef, useEffect, useImperativeHandle, useRef, useState } from "react";
import { useUi } from "@/lib/ui";

export interface PhotoWellHandle {
  pick: () => void;
}

interface Props {
  previewUrl: string | null;
  onFile: (f: File | null) => void;
}

const canUseCamera = () =>
  typeof navigator !== "undefined" &&
  !!navigator.mediaDevices?.getUserMedia &&
  window.matchMedia("(pointer: fine)").matches;

export const PhotoWell = forwardRef<PhotoWellHandle, Props>(function PhotoWell({ previewUrl, onFile }, ref) {
  const { t } = useUi();
  const input = useRef<HTMLInputElement>(null);
  const [camOpen, setCamOpen] = useState(false);
  const desktopCam = canUseCamera();
  useImperativeHandle(ref, () => ({ pick: () => input.current?.click() }), []);

  return (
    <div>
      <span className="t-label mb-2 block" id="photo-label">
        {t("photo_label")}
      </span>
      {/* One input, always mounted, so "Change photo" and the retake action keep working across re-renders. */}
      <input
        ref={input}
        id="photo-input"
        type="file"
        accept="image/*"
        capture="environment"
        className="peer sr-only"
        aria-labelledby="photo-label"
        aria-describedby="photo-hint"
        tabIndex={previewUrl ? -1 : 0}
        onChange={(e) => {
          const f = e.target.files?.[0] ?? null;
          if (f) onFile(f);
          e.target.value = "";
        }}
      />
      {previewUrl ? (
        <div className="fade-in">
          <div className="overflow-hidden rounded-md border border-rule bg-card">
            <img src={previewUrl} alt={t("photo_label")} className="aspect-[4/3] w-full object-cover" />
          </div>
          <div className="mt-2 flex flex-wrap gap-2">
            <button type="button" className="btn btn-line" onClick={() => input.current?.click()}>
              <RefreshCw className="size-5" aria-hidden="true" />
              <span>{t("photo_change")}</span>
            </button>
            <button type="button" className="btn btn-quiet" onClick={() => onFile(null)}>
              <X className="size-5" aria-hidden="true" />
              <span>{t("photo_remove")}</span>
            </button>
          </div>
        </div>
      ) : (
        <>
          <label
            htmlFor="photo-input"
            className="flex min-h-[148px] cursor-pointer items-center gap-4 rounded-md border-[1.5px] border-dashed border-field bg-card px-5 py-5 transition-colors hover:border-ink peer-focus-visible:outline peer-focus-visible:outline-[3px] peer-focus-visible:outline-offset-2 peer-focus-visible:outline-haldi lg:min-h-[176px]"
          >
            <span className="grid size-14 shrink-0 place-items-center rounded-full bg-ink text-paper">
              <ImagePlus className="size-7" aria-hidden="true" />
            </span>
            <span className="min-w-0">
              <span className="t-h3 block">{t("photo_cta")}</span>
              <span id="photo-hint" className="t-label mt-1 block font-normal text-ink-soft">
                {t("photo_hint")}
              </span>
              <span className="mt-1.5 block text-[15px] leading-snug text-ink-soft">{t("leaf_crops")}</span>
            </span>
          </label>
          {desktopCam && (
            <button type="button" className="btn btn-line mt-2" onClick={() => setCamOpen(true)}>
              <Camera className="size-5" aria-hidden="true" />
              <span>{t("camera")}</span>
            </button>
          )}
        </>
      )}
      {desktopCam && (
        <CameraDialog
          open={camOpen}
          onClose={() => setCamOpen(false)}
          onShot={(f) => {
            setCamOpen(false);
            onFile(f);
          }}
        />
      )}
    </div>
  );
});

function CameraDialog({ open, onClose, onShot }: { open: boolean; onClose: () => void; onShot: (f: File) => void }) {
  const { t } = useUi();
  const video = useRef<HTMLVideoElement>(null);
  const [stream, setStream] = useState<MediaStream | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    if (!open) return;
    let live: MediaStream | null = null;
    let cancelled = false;
    setFailed(false);
    navigator.mediaDevices
      .getUserMedia({ video: { facingMode: "environment", width: { ideal: 1600 } }, audio: false })
      .then((s) => {
        if (cancelled) return s.getTracks().forEach((tr) => tr.stop());
        live = s;
        setStream(s);
        if (video.current) video.current.srcObject = s;
      })
      .catch(() => setFailed(true));
    return () => {
      cancelled = true;
      live?.getTracks().forEach((tr) => tr.stop());
      setStream(null);
    };
  }, [open]);

  const shoot = () => {
    const v = video.current;
    if (!v || !v.videoWidth) return;
    const c = document.createElement("canvas");
    c.width = v.videoWidth;
    c.height = v.videoHeight;
    c.getContext("2d")?.drawImage(v, 0, 0);
    c.toBlob((b) => b && onShot(new File([b], "camera.jpg", { type: "image/jpeg" })), "image/jpeg", 0.9);
  };

  return (
    <Dialog.Root open={open} onOpenChange={(o) => !o && onClose()}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-40 bg-ink/50" />
        <Dialog.Content className="fixed left-1/2 top-1/2 z-50 w-[min(720px,94vw)] -translate-x-1/2 -translate-y-1/2 rounded-lg bg-card p-4 text-ink shadow-[0_0_0_1px_hsl(var(--rule))]">
          <Dialog.Title className="t-h3 mb-3">{t("camera")}</Dialog.Title>
          <Dialog.Description className="t-label mb-3 font-normal text-ink-soft">{t("photo_hint")}</Dialog.Description>
          <div className="overflow-hidden rounded-md bg-ink">
            {failed ? (
              <p className="p-6 text-paper">{t("error_generic")}</p>
            ) : (
              <video ref={video} autoPlay playsInline muted className="aspect-[4/3] w-full object-cover" />
            )}
          </div>
          <div className="mt-4 flex flex-wrap justify-end gap-2">
            <Dialog.Close className="btn btn-quiet">
              <X className="size-5" aria-hidden="true" />
              <span>{t("camera_cancel")}</span>
            </Dialog.Close>
            <button type="button" className="btn btn-primary" onClick={shoot} disabled={!stream}>
              <Camera className="size-5" aria-hidden="true" />
              <span>{t("camera_capture")}</span>
            </button>
          </div>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
