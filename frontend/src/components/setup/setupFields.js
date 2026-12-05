// Shared by the setup wizard (/welcome) and the Profile "Business settings" section.
// Checks mirror the backend (app/api/onboarding/schema.py); the server still has the last word.

export const INPUT_CLASS = `w-full h-12 px-4 text-base bg-white rounded-lg border border-neutral-300
  text-black placeholder:text-neutral-400
  focus:outline-none focus:border-black focus:ring-2 focus:ring-black/10
  hover:border-neutral-400 disabled:bg-neutral-50 disabled:cursor-not-allowed
  transition-all duration-200`;
export const TEXTAREA_CLASS = `${INPUT_CLASS} h-auto py-3 min-h-[96px] leading-relaxed`;
export const LABEL_CLASS = "block text-sm font-medium text-neutral-800 mb-1.5";
export const HELP_CLASS = "mt-1 text-xs text-neutral-500";
export const ERROR_CLASS = "mt-1 text-xs text-red-600";

// The six colour presets. Names only: the hex value is never shown to users.
export const COLOUR_PRESETS = [
  { hex: "#1f2a67", name: "Navy" },
  { hex: "#111111", name: "Black" },
  { hex: "#0b4f8a", name: "Blue" },
  { hex: "#0f766e", name: "Teal" },
  { hex: "#7c2d12", name: "Brown" },
  { hex: "#9d174d", name: "Plum" },
];

// Any colour the user picks: #RRGGBB. Same rule as the backend (app/core/colours.py).
export const fnNormaliseHex = (value) => {
  const strValue = String(value ?? "").trim().toLowerCase();
  return /^#[0-9a-f]{6}$/.test(strValue) ? strValue : null;
};

// The logo's most common brand-like colour, sampled in the browser. Skips transparent, near-white,
// near-black and grey pixels. Returns null when the logo has no clear colour.
export async function fnDominantColour(objFile) {
  const bitmap = await createImageBitmap(objFile);
  const intSize = 64;
  const canvas = document.createElement("canvas");
  canvas.width = intSize;
  canvas.height = intSize;
  const ctx = canvas.getContext("2d", { willReadFrequently: true });
  const dblScale = Math.min(intSize / bitmap.width, intSize / bitmap.height);
  ctx.drawImage(bitmap, 0, 0, bitmap.width * dblScale, bitmap.height * dblScale);
  bitmap.close?.();

  const { data } = ctx.getImageData(0, 0, intSize, intSize);
  const buckets = new Map(); // 8 levels per channel
  for (let i = 0; i < data.length; i += 4) {
    const [r, g, b, a] = [data[i], data[i + 1], data[i + 2], data[i + 3]];
    if (a < 128) continue;
    const intMax = Math.max(r, g, b);
    const intMin = Math.min(r, g, b);
    if (intMin > 235) continue; // near white
    if (intMax < 40) continue; // near black
    if (intMax - intMin < 40) continue; // grey
    const strKey = `${r >> 5},${g >> 5},${b >> 5}`;
    const dctBucket = buckets.get(strKey) || { n: 0, r: 0, g: 0, b: 0 };
    dctBucket.n += 1;
    dctBucket.r += r;
    dctBucket.g += g;
    dctBucket.b += b;
    buckets.set(strKey, dctBucket);
  }
  let dctBest = null;
  for (const dctBucket of buckets.values()) {
    if (!dctBest || dctBucket.n > dctBest.n) dctBest = dctBucket;
  }
  if (!dctBest || dctBest.n < 20) return null;
  const hex = (v) => Math.round(v / dctBest.n).toString(16).padStart(2, "0");
  return `#${hex(dctBest.r)}${hex(dctBest.g)}${hex(dctBest.b)}`;
}

export const DEFAULT_TERMS = [
  "Quotation valid for 10 days.",
  "50% advance with order, balance on completion.",
  "Warranty as per manufacturer.",
].join("\n");
export const DEFAULT_FOOTER_NOTE = "Thank you for your business.";

export const LOGO_MAX_BYTES = 2 * 1024 * 1024;
export const LOGO_TYPES = ["image/png", "image/jpeg", "image/webp"];

const GSTIN_RE = /^\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]$/;
const UPI_RE = /^[A-Za-z0-9.\-_]{2,}@[A-Za-z]{2,}$/;

// "+91 98765 43210", "09876543210" or "9876543210" -> "9876543210", or null.
export function fnMobileDigits(strRaw) {
  let s = String(strRaw || "").replace(/[\s\-().]/g, "");
  s = s.replace(/^\+?91(?=\d{10}$)/, "").replace(/^0(?=\d{10}$)/, "");
  return /^[6-9]\d{9}$/.test(s) ? s : null;
}

export function fnValidateBusiness(v) {
  const e = {};
  if (!String(v.businessName || "").trim()) e.businessName = "Enter your business name";
  if (!fnMobileDigits(v.phone)) e.phone = "Enter a valid 10-digit mobile number";
  const strGstin = String(v.gstin || "").trim().toUpperCase();
  if (strGstin && !GSTIN_RE.test(strGstin)) e.gstin = "GSTIN must be 15 characters, like 29ABCDE1234F1Z5";
  return e;
}

export function fnValidateUpi(strUpi) {
  const s = String(strUpi || "").trim();
  if (!s) return null;
  return UPI_RE.test(s) ? null : "UPI ID looks wrong. It should be like name@bank";
}

export function fnValidateLogoFile(objFile) {
  if (!LOGO_TYPES.includes(objFile.type)) return "Use a PNG, JPG or WEBP image.";
  if (objFile.size > LOGO_MAX_BYTES) return "The image is larger than 2 MB. Choose a smaller one.";
  return null;
}

// GST % choices for a quotation (the same five the backend accepts).
export const GST_RATES = [0, 5, 12, 18, 28];

// What the server receives from the business and payment forms. The saved values go through the same
// function, so "changed" means the same thing for both.
export const fnBusinessPayload = (b) => ({
  businessName: String(b?.businessName || "").trim(),
  phone: fnMobileDigits(b?.phone),
  address: String(b?.address || "").trim() || null,
  cityState: String(b?.cityState || "").trim() || null,
  gstin: String(b?.gstin || "").trim().toUpperCase() || null,
});

export const fnPaymentPayload = (p) => ({
  upiId: String(p?.upiId || "").trim() || null,
  bankDetails: p?.bankDetails || null,
  terms: p?.terms || null,
  footerNote: p?.footerNote || null,
});

// Only the fields the user changed. The server saves only the keys it receives, so anything not changed
// here (including settings an admin made) keeps its saved value.
export function fnDirtyFields(dctNow, dctSaved) {
  const dctOut = {};
  for (const [strKey, value] of Object.entries(dctNow)) {
    if ((value ?? null) !== (dctSaved?.[strKey] ?? null)) dctOut[strKey] = value;
  }
  return dctOut;
}
