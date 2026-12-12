// Barge-in: while a reply is playing, keep the mic open (with the browser's echo cancellation) and stop the reply
// the moment the farmer starts talking, so the app never talks over them.
//
// The threshold is calibrated on the first 300 ms of playback (what the speaker's echo sounds like through the
// mic), never below 0.04 RMS: threshold = max(0.04, 2.5 x calibration RMS). It then rises slowly with louder echo
// heard later in the reply. Speech must stay above it for 350 ms in a row (not a cough or a click).

const CALIBRATE_MS = 300;
const SUSTAIN_MS = 350;
const TICK_MS = 40;
const MIN_THRESHOLD = 0.04;

export interface BargeIn {
  stop: () => void;
}

/** Starts listening for the farmer's voice; calls onSpeech once, then stops itself. Never throws. */
export function startBargeIn(onSpeech: () => void): BargeIn {
  let stopped = false;
  let stream: MediaStream | null = null;
  let ctx: AudioContext | null = null;
  let timer = 0;

  const stop = () => {
    if (stopped) return;
    stopped = true;
    window.clearInterval(timer);
    void ctx?.close().catch(() => {});
    ctx = null;
    stream?.getTracks().forEach((tr) => tr.stop());
    stream = null;
  };

  const AC = window.AudioContext ?? (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
  if (!AC || !navigator.mediaDevices?.getUserMedia) return { stop };

  void navigator.mediaDevices
    .getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true } })
    .then((s) => {
      if (stopped) {
        s.getTracks().forEach((tr) => tr.stop());
        return;
      }
      stream = s;
      try {
        ctx = new AC();
        const an = ctx.createAnalyser();
        an.fftSize = 1024;
        ctx.createMediaStreamSource(s).connect(an);
        const buf = new Float32Array(an.fftSize);
        const t0 = performance.now();
        let calSum = 0;
        let calN = 0;
        let threshold = MIN_THRESHOLD;
        let echoPeak = 0;
        let loudSince = 0;
        timer = window.setInterval(() => {
          if (stopped || !ctx) return;
          an.getFloatTimeDomainData(buf);
          let sum = 0;
          for (let i = 0; i < buf.length; i++) sum += buf[i] * buf[i];
          const rms = Math.sqrt(sum / buf.length);
          const now = performance.now();
          if (now - t0 < CALIBRATE_MS) {
            calSum += rms;
            calN++;
            threshold = Math.max(MIN_THRESHOLD, 2.5 * (calSum / calN));
            return;
          }
          if (rms > threshold) {
            if (!loudSince) loudSince = now;
            if (now - loudSince >= SUSTAIN_MS) {
              stop();
              onSpeech();
            }
          } else {
            loudSince = 0;
            // echo heard later in the reply (louder words) lifts the bar a little
            echoPeak = Math.max(echoPeak * 0.97, rms);
            threshold = Math.max(threshold, Math.min(0.25, 1.8 * echoPeak));
          }
        }, TICK_MS);
      } catch {
        stop();
      }
    })
    .catch(() => {
      /* mic refused: tapping still interrupts */
    });

  return { stop };
}
