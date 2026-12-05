import { LABEL_CLASS, HELP_CLASS, ERROR_CLASS, INPUT_CLASS } from "./setupFields";

// Step 1 fields. Controlled: the parent keeps the values and the errors.
// customHeader: a quotation header an admin set up in Print Settings. Shown read-only in place of the
// City field; saving here never changes it.
export default function BusinessFields({ values, onChange, errors = {}, disabled = false, showErrors = false, customHeader = null }) {
  const set = (key) => (e) => onChange({ ...values, [key]: e.target.value });
  // An error shows once the field has text, or after a submit attempt.
  const err = (key) => ((showErrors || String(values[key] || "").length > 0) && errors[key]
    ? <p className={ERROR_CLASS}>{errors[key]}</p> : null);

  return (
    <div className="space-y-4">
      <div>
        <label className={LABEL_CLASS} htmlFor="biz-name">Business name *</label>
        <input id="biz-name" className={INPUT_CLASS} value={values.businessName || ""} onChange={set("businessName")}
          placeholder="e.g. Shree Electricals" autoComplete="organization" disabled={disabled} />
        {err("businessName")}
      </div>

      <div>
        <label className={LABEL_CLASS} htmlFor="biz-phone">Mobile *</label>
        <div className="flex">
          <span className="inline-flex items-center px-3 h-12 rounded-l-lg border border-r-0 border-neutral-300 bg-neutral-50 text-neutral-700 text-base">+91</span>
          <input id="biz-phone" className={`${INPUT_CLASS} rounded-l-none`} value={values.phone || ""} onChange={set("phone")}
            placeholder="98765 43210" inputMode="numeric" autoComplete="tel-national" maxLength={16} disabled={disabled} />
        </div>
        {err("phone")}
      </div>

      <div>
        <label className={LABEL_CLASS} htmlFor="biz-address">Address</label>
        <textarea id="biz-address" className={`${INPUT_CLASS} h-auto py-3 min-h-[80px]`} value={values.address || ""}
          onChange={set("address")} placeholder="Shop number, street, area" autoComplete="street-address" disabled={disabled} />
      </div>

      {customHeader ? (
        <div>
          <p className={LABEL_CLASS} id="biz-header-label">Header on your quotations</p>
          <div aria-labelledby="biz-header-label" aria-readonly="true" data-testid="custom-header"
            className="whitespace-pre-line rounded-lg border border-neutral-200 bg-neutral-50 px-4 py-3 text-sm text-neutral-700">
            {customHeader}
          </div>
          <p className={HELP_CLASS}>Set up by our team. Saving here will not change it. Message us to update it.</p>
        </div>
      ) : (
        <div>
          <label className={LABEL_CLASS} htmlFor="biz-city">City / State</label>
          <input id="biz-city" className={INPUT_CLASS} value={values.cityState || ""} onChange={set("cityState")}
            placeholder="e.g. Bengaluru, Karnataka" disabled={disabled} />
        </div>
      )}

      <div>
        <label className={LABEL_CLASS} htmlFor="biz-gstin">GSTIN (optional)</label>
        <input id="biz-gstin" className={`${INPUT_CLASS} uppercase`} value={values.gstin || ""}
          onChange={(e) => onChange({ ...values, gstin: e.target.value.toUpperCase() })}
          placeholder="29ABCDE1234F1Z5" maxLength={15} autoCapitalize="characters" disabled={disabled} />
        {err("gstin")}
        {!err("gstin") && <p className={HELP_CLASS}>Leave empty if you are not registered for GST.</p>}
      </div>
    </div>
  );
}
