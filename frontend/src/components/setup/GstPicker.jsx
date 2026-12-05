import { GST_RATES } from "./setupFields";

// GST % for a quotation. Options are the only rates offered. "No GST" is 0 (no tax rows on the PDF).
export default function GstPicker({ value, onChange, disabled = false }) {
  return (
    <label className="inline-flex items-center gap-2 text-xs text-neutral-600">
      <span>GST</span>
      <select
        value={String(value)}
        onChange={(e) => onChange(Number(e.target.value))}
        disabled={disabled}
        className="h-8 px-2 rounded-md border border-neutral-300 bg-white text-xs text-neutral-900 focus:outline-none focus:border-black"
      >
        {GST_RATES.map((r) => (
          <option key={r} value={r}>{r === 0 ? "No GST" : `${r}%`}</option>
        ))}
      </select>
    </label>
  );
}
