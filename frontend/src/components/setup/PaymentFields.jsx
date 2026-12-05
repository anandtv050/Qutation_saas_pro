import { HELP_CLASS, INPUT_CLASS, LABEL_CLASS, TEXTAREA_CLASS } from "./setupFields";

// Step 4 fields. Controlled by the parent. The UPI QR is made from the UPI ID automatically.
export default function PaymentFields({ values, onChange, upiError = null, disabled = false }) {
  const set = (key) => (e) => onChange({ ...values, [key]: e.target.value });
  return (
    <div className="space-y-4">
      <div>
        <label className={LABEL_CLASS} htmlFor="pay-upi">UPI ID</label>
        <input id="pay-upi" className={INPUT_CLASS} value={values.upiId || ""} onChange={set("upiId")}
          placeholder="name@bank" autoCapitalize="none" autoComplete="off" disabled={disabled} />
        {upiError ? <p className="mt-1 text-xs text-red-600">{upiError}</p>
          : <p className={HELP_CLASS}>We make a payment QR from this and print it on your quotation.</p>}
      </div>

      <div>
        <label className={LABEL_CLASS} htmlFor="pay-bank">Bank details</label>
        <textarea id="pay-bank" className={TEXTAREA_CLASS} value={values.bankDetails || ""} onChange={set("bankDetails")}
          placeholder={"Bank: HDFC Bank\nA/c: 1234567890\nIFSC: HDFC0001234"} disabled={disabled} />
      </div>

      <div>
        <label className={LABEL_CLASS} htmlFor="pay-terms">Terms (one per line)</label>
        <textarea id="pay-terms" className={TEXTAREA_CLASS} value={values.terms || ""} onChange={set("terms")} disabled={disabled} />
      </div>

      <div>
        <label className={LABEL_CLASS} htmlFor="pay-thanks">Thank-you line</label>
        <input id="pay-thanks" className={INPUT_CLASS} value={values.footerNote || ""} onChange={set("footerNote")}
          placeholder="Thank you for your business." disabled={disabled} />
      </div>
    </div>
  );
}
