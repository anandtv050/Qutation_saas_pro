import { useRef, useState } from "react";
import {
  COLOUR_PRESETS, ERROR_CLASS, HELP_CLASS, INPUT_CLASS, LABEL_CLASS,
  fnDominantColour, fnNormaliseHex, fnValidateLogoFile,
} from "./setupFields";

// Step 3 fields: logo upload (existing endpoint, passed in as onUploadLogo), colour presets,
// a custom colour (native picker and hex box) and, when the logo has a clear colour, a shortcut to use it.
export default function LookFields({ colour, onColour, logoAdded, onUploadLogo, disabled = false }) {
  const refInput = useRef(null);
  const refColour = useRef(null);
  const [strTyped, setTyped] = useState(colour || "");
  const [strLogoColour, setLogoColour] = useState(null);

  // Keep the hex box in step with the colour when it changes from a swatch or the picker
  // (adjusting state while rendering, not in an effect).
  const [strSeenColour, setSeenColour] = useState(colour);
  if (colour !== strSeenColour) {
    setSeenColour(colour);
    setTyped(colour || "");
  }

  const blnPreset = COLOUR_PRESETS.some((c) => c.hex === colour);
  const blnCustom = !!colour && !blnPreset;
  const blnTypedBad = strTyped.trim() !== "" && !fnNormaliseHex(strTyped);

  const pick = async (e) => {
    const objFile = e.target.files?.[0];
    e.target.value = "";
    if (!objFile) return;
    const strProblem = fnValidateLogoFile(objFile);
    if (strProblem) return onUploadLogo(null, strProblem);
    setLogoColour(null);
    fnDominantColour(objFile).then(setLogoColour).catch(() => setLogoColour(null));
    onUploadLogo(objFile, null);
  };

  const onHexType = (e) => {
    const strValue = e.target.value;
    setTyped(strValue);
    const strHex = fnNormaliseHex(strValue);
    if (strHex) onColour(strHex);
  };

  const openPicker = () => {
    const el = refColour.current;
    if (!el) return;
    if (typeof el.showPicker === "function") el.showPicker();
    else el.click();
  };

  return (
    <div className="space-y-6">
      <div>
        <p className={LABEL_CLASS}>Your logo</p>
        <div className="flex flex-wrap items-center gap-3">
          <button type="button" disabled={disabled}
            onClick={() => refInput.current?.click()}
            className="h-11 px-4 rounded-lg border border-neutral-300 bg-white text-sm font-medium hover:border-neutral-500 disabled:opacity-50">
            {logoAdded ? "Change logo" : "Upload logo"}
          </button>
          {logoAdded && <span className="text-sm text-emerald-700">Logo added</span>}
          {strLogoColour && (
            <button type="button" disabled={disabled} onClick={() => onColour(strLogoColour)}
              className="h-11 px-3 rounded-lg border border-neutral-300 bg-white text-sm font-medium hover:border-neutral-500 disabled:opacity-50 flex items-center gap-2">
              <span className="block w-5 h-5 rounded-full border border-neutral-300" style={{ backgroundColor: strLogoColour }} />
              Use logo colour
            </button>
          )}
        </div>
        <input ref={refInput} type="file" accept="image/png,image/jpeg,image/webp" className="hidden" onChange={pick} />
        <p className={HELP_CLASS}>PNG, JPG or WEBP, up to 2 MB.</p>
      </div>

      <div>
        <p className={LABEL_CLASS}>Colour</p>
        <div className="grid grid-cols-3 gap-3 sm:grid-cols-7" role="radiogroup" aria-label="Quotation colour">
          {COLOUR_PRESETS.map((c) => {
            const blnOn = colour === c.hex;
            return (
              <button key={c.hex} type="button" role="radio" aria-checked={blnOn} aria-label={c.name}
                disabled={disabled} onClick={() => onColour(c.hex)}
                className={`flex flex-col items-center gap-1.5 p-2 rounded-lg border-2 transition ${blnOn ? "border-black" : "border-transparent hover:border-neutral-300"}`}>
                <span className="block w-10 h-10 rounded-full" style={{ backgroundColor: c.hex }} />
                <span className="text-xs text-neutral-700">{c.name}</span>
              </button>
            );
          })}
          <button type="button" role="radio" aria-checked={blnCustom} aria-label="Custom colour"
            disabled={disabled} onClick={openPicker}
            className={`flex flex-col items-center gap-1.5 p-2 rounded-lg border-2 transition ${blnCustom ? "border-black" : "border-transparent hover:border-neutral-300"}`}>
            <span className="block w-10 h-10 rounded-full border border-neutral-300"
              style={{ background: blnCustom ? colour : "conic-gradient(red, yellow, lime, cyan, blue, magenta, red)" }} />
            <span className="text-xs text-neutral-700">Custom</span>
          </button>
          <input ref={refColour} type="color" aria-label="Pick a custom colour" tabIndex={-1}
            value={blnCustom ? colour : "#1f2a67"} disabled={disabled}
            onChange={(e) => onColour(e.target.value)}
            className="sr-only" />
        </div>

        <div className="mt-4 max-w-xs">
          <label htmlFor="colour-hex" className={LABEL_CLASS}>Colour code</label>
          <input id="colour-hex" type="text" value={strTyped} disabled={disabled}
            onChange={onHexType} placeholder="#1f2a67" maxLength={7} spellCheck={false}
            className={INPUT_CLASS} aria-invalid={blnTypedBad} />
          {blnTypedBad
            ? <p className={ERROR_CLASS}>Use the form #RRGGBB, for example #1f2a67.</p>
            : <p className={HELP_CLASS}>Pick any colour, or type its code.</p>}
        </div>
      </div>
    </div>
  );
}
