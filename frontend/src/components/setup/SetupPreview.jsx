import { useEffect, useRef, useState } from "react";
import { Loader2 } from "lucide-react";
import onboardingService from "@/services/onboardingService";

// The live quotation picture: page 1 of the real PDF, drawn with what the user has typed so far.
// It follows the typed values 800 ms after the last change. Nothing is saved by the preview; Next saves.
// Shown as a picture (not an iframe), so it also shows on Android Chrome.
export default function SetupPreview({ draft, version }) {
  const strKey = JSON.stringify({ draft, version });
  const [result, setResult] = useState(null); // { key, url, error }
  const refUrl = useRef("");

  useEffect(() => {
    let blnActive = true;
    const intTimer = setTimeout(() => {
      onboardingService
        .previewUrl(draft)
        .then(({ url: strNew, isPdf }) => {
          if (!blnActive) {
            URL.revokeObjectURL(strNew);
            return;
          }
          if (refUrl.current) URL.revokeObjectURL(refUrl.current);
          refUrl.current = strNew;
          setResult({ key: strKey, url: strNew, isPdf, error: "" });
        })
        .catch((e) => {
          if (blnActive) setResult((prev) => ({ key: strKey, url: prev?.url || "", isPdf: !!prev?.isPdf, error: e.message }));
        });
    }, 800);
    return () => {
      blnActive = false;
      clearTimeout(intTimer);
    };
    // The effect is keyed on strKey (the typed values and the save version), so it runs when those change.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [strKey]);

  useEffect(() => () => { if (refUrl.current) URL.revokeObjectURL(refUrl.current); }, []);

  const isLoading = !result || result.key !== strKey;
  const strUrl = result?.url || "";
  const blnIsPdf = !!result?.isPdf;
  const strError = !isLoading ? result.error : "";

  return (
    <div className="rounded-xl border border-neutral-200 bg-white overflow-hidden">
      <div className="flex items-center justify-between gap-3 px-4 py-2 border-b border-neutral-200">
        <span className="text-sm font-medium text-neutral-800">Your quotation</span>
      </div>
      <div className="relative bg-neutral-100 min-h-[420px] sm:min-h-[520px] flex items-start justify-center">
        {isLoading && (
          <div className="absolute inset-x-0 top-0 z-10 flex items-center justify-center gap-2 bg-white/70 py-2 text-sm text-neutral-600">
            <Loader2 className="w-4 h-4 animate-spin" /> Updating preview…
          </div>
        )}
        {!isLoading && strError && (
          <div className="absolute inset-0 flex items-center justify-center p-6 text-center text-sm text-red-600">{strError}</div>
        )}
        {strUrl && !blnIsPdf && (
          <img src={strUrl} alt="Your quotation preview" className="w-full h-auto" />
        )}
        {strUrl && blnIsPdf && (
          <>
            {/* Desktop: the PDF itself, in a frame */}
            <iframe src={strUrl} title="Your quotation preview" className="hidden md:block w-full h-[560px] bg-white" />
            {/* Phones: many cannot show a PDF in a frame, so a button opens it */}
            <div className="md:hidden w-full bg-white p-6 text-center">
              <p className="text-sm text-neutral-600">Your quotation is ready to view.</p>
              <button type="button" onClick={() => window.open(strUrl, "_blank")}
                className="mt-3 h-10 px-4 rounded-lg bg-neutral-900 text-sm font-semibold text-white">
                Open preview
              </button>
            </div>
          </>
        )}
      </div>
      <p className="px-4 py-2 text-xs text-neutral-500 border-t border-neutral-200">
        The picture updates as you type. Press Next to save these details.
      </p>
    </div>
  );
}
