import { useState } from "react";
import { X } from "lucide-react";

// Three tips shown once, on the first quotation page after the PDF is downloaded.
// Dismissing (or "Got it") stores a flag in localStorage, so they do not come back.
const STORAGE_KEY = "coachMarks:v1";

function readShown() {
  try {
    return localStorage.getItem(STORAGE_KEY) === "1";
  } catch {
    return true; // storage blocked: do not nag
  }
}

export default function CoachMarks() {
  const [blnOpen, setBlnOpen] = useState(() => !readShown());

  if (!blnOpen) return null;

  const dismiss = () => {
    try {
      localStorage.setItem(STORAGE_KEY, "1");
    } catch {
      // storage blocked: the tips simply close for this visit
    }
    setBlnOpen(false);
  };

  return (
    <div role="dialog" aria-label="Quick tips" className="mt-3 rounded-2xl border border-blue-200 bg-blue-50 p-4">
      <div className="flex items-start justify-between gap-3">
        <p className="text-sm font-semibold text-blue-900">Three quick tips</p>
        <button type="button" onClick={dismiss} aria-label="Dismiss tips" className="p-1 rounded-md text-blue-900 hover:bg-blue-100">
          <X className="w-4 h-4" />
        </button>
      </div>
      <ul className="mt-2 space-y-1.5 text-sm text-blue-900">
        <li><span className="font-semibold">Copy</span> → next quote in 10 seconds</li>
        <li><span className="font-semibold">New Quote</span> → your items are saved</li>
        <li><span className="font-semibold">Items</span> → your catalogue</li>
      </ul>
      <button type="button" onClick={dismiss} className="mt-3 h-9 px-4 rounded-lg bg-blue-900 text-sm font-semibold text-white">
        Got it
      </button>
    </div>
  );
}
