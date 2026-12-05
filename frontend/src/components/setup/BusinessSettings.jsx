import { useEffect, useState } from "react";
import { Loader2, Eye } from "lucide-react";
import onboardingService from "@/services/onboardingService";
import BusinessFields from "./BusinessFields";
import LookFields from "./LookFields";
import PaymentFields from "./PaymentFields";
import {
  DEFAULT_FOOTER_NOTE, DEFAULT_TERMS, fnBusinessPayload, fnDirtyFields, fnPaymentPayload, fnValidateBusiness, fnValidateUpi,
} from "./setupFields";

const BTN = "h-10 px-4 text-sm font-semibold bg-black text-white rounded-lg hover:bg-neutral-800 disabled:bg-neutral-400 flex items-center justify-center gap-2";
const GHOST = "h-10 px-4 text-sm font-medium rounded-lg border border-neutral-300 bg-white hover:border-neutral-500 disabled:opacity-50 flex items-center justify-center gap-2";

// Profile → "Business settings". Same components and the same save endpoints as the setup wizard,
// so it works for every account (trial users included; this is not behind the print-settings module).
export default function BusinessSettings() {
  const [isLoading, setIsLoading] = useState(true);
  const [isBusy, setIsBusy] = useState("");
  const [message, setMessage] = useState(null); // { type, text }
  const [business, setBusiness] = useState({ businessName: "", phone: "", address: "", cityState: "", gstin: "" });
  const [showErrors, setShowErrors] = useState(false);
  const [colour, setColour] = useState("");
  const [logoAdded, setLogoAdded] = useState(false);
  const [logoProblem, setLogoProblem] = useState("");
  const [payment, setPayment] = useState({ upiId: "", bankDetails: "", terms: DEFAULT_TERMS, footerNote: DEFAULT_FOOTER_NOTE });
  // What the server has saved, in the shape the save endpoints take. Save sends only what differs from it,
  // so settings our team made (a custom header, footer text) are never overwritten from here.
  const [savedBusiness, setSavedBusiness] = useState(null);
  const [savedPayment, setSavedPayment] = useState(null);
  const [customHeader, setCustomHeader] = useState(null);

  useEffect(() => {
    let blnActive = true;
    onboardingService.getState().then((s) => {
      if (!blnActive) return;
      const dctBusiness = { businessName: s.strBusinessName || "", phone: s.strPhone || "", address: s.strAddress || "", cityState: s.strCityState || "", gstin: s.strGstin || "" };
      setBusiness(dctBusiness);
      setSavedBusiness(fnBusinessPayload(dctBusiness));
      setPayment({
        upiId: s.strUpiId || "",
        bankDetails: s.strBankDetails || "",
        terms: s.strTerms ?? DEFAULT_TERMS,
        footerNote: s.strFooterNote ?? DEFAULT_FOOTER_NOTE,
      });
      setSavedPayment(fnPaymentPayload({ upiId: s.strUpiId, bankDetails: s.strBankDetails, terms: s.strTerms, footerNote: s.strFooterNote }));
      setCustomHeader(s.blnCustomHeader ? s.strCustomHeader : null);
      setLogoAdded(!!s.dctChecklist?.blnLogo);
    }).catch((e) => blnActive && setMessage({ type: "error", text: e.message }))
      .finally(() => blnActive && setIsLoading(false));
    return () => { blnActive = false; };
  }, []);

  const run = async (key, fn, okText) => {
    setIsBusy(key);
    setMessage(null);
    try {
      await fn();
      setMessage({ type: "success", text: okText });
    } catch (e) {
      setMessage({ type: "error", text: e.message });
    } finally {
      setIsBusy("");
    }
  };

  const saveBusiness = () => {
    if (Object.keys(fnValidateBusiness(business)).length) return setShowErrors(true);
    const dctDirty = fnDirtyFields(fnBusinessPayload(business), savedBusiness);
    if (!Object.keys(dctDirty).length) return setMessage({ type: "success", text: "No changes to save" });
    return run("business", async () => {
      await onboardingService.saveBusiness(dctDirty);
      setSavedBusiness((prev) => ({ ...prev, ...dctDirty }));
    }, "Business details saved");
  };

  const saveLook = () => {
    if (!colour) return;
    return run("look", () => onboardingService.saveLook(colour), "Colour saved");
  };

  const uploadLogo = async (objFile, strProblem) => {
    if (strProblem) return setLogoProblem(strProblem);
    setLogoProblem("");
    return run("logo", async () => {
      await onboardingService.uploadLogo(objFile);
      setLogoAdded(true);
    }, "Logo saved");
  };

  const savePayment = () => {
    if (fnValidateUpi(payment.upiId)) return setShowErrors(true);
    const dctDirty = fnDirtyFields(fnPaymentPayload(payment), savedPayment);
    if (!Object.keys(dctDirty).length) return setMessage({ type: "success", text: "No changes to save" });
    return run("payment", async () => {
      await onboardingService.savePayment(dctDirty);
      setSavedPayment((prev) => ({ ...prev, ...dctDirty }));
    }, "Payment and terms saved");
  };

  const openPreview = () => run("preview", async () => {
    const strUrl = await onboardingService.previewPdfUrl();
    window.open(strUrl, "_blank", "noopener");
  }, "Preview opened");

  if (isLoading) return <div className="flex justify-center py-6"><Loader2 className="w-5 h-5 animate-spin text-neutral-500" /></div>;

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <h2 className="text-base font-semibold text-neutral-900">Business settings</h2>
        <button type="button" onClick={openPreview} disabled={!!isBusy} className={GHOST}>
          {isBusy === "preview" ? <Loader2 className="w-4 h-4 animate-spin" /> : <Eye className="w-4 h-4" />} Preview PDF
        </button>
      </div>

      {message && (
        <p className={`text-sm ${message.type === "error" ? "text-red-600" : "text-emerald-700"}`} role="status">{message.text}</p>
      )}

      <section className="bg-white border border-neutral-200 rounded-xl p-4 sm:p-5 space-y-4">
        <h3 className="text-sm font-semibold text-neutral-900">Business</h3>
        <BusinessFields values={business} onChange={setBusiness} errors={fnValidateBusiness(business)} showErrors={showErrors} disabled={!!isBusy}
          customHeader={customHeader} />
        <button type="button" onClick={saveBusiness} disabled={!!isBusy} className={BTN}>
          {isBusy === "business" && <Loader2 className="w-4 h-4 animate-spin" />} Save business
        </button>
      </section>

      <section className="bg-white border border-neutral-200 rounded-xl p-4 sm:p-5 space-y-4">
        <h3 className="text-sm font-semibold text-neutral-900">Look</h3>
        <LookFields colour={colour} onColour={setColour} logoAdded={logoAdded} onUploadLogo={uploadLogo} disabled={!!isBusy} />
        {logoProblem && <p className="text-sm text-red-600">{logoProblem}</p>}
        <button type="button" onClick={saveLook} disabled={!!isBusy || !colour} className={BTN}>
          {isBusy === "look" && <Loader2 className="w-4 h-4 animate-spin" />} Save colour
        </button>
      </section>

      <section className="bg-white border border-neutral-200 rounded-xl p-4 sm:p-5 space-y-4">
        <h3 className="text-sm font-semibold text-neutral-900">Payment and terms</h3>
        <PaymentFields values={payment} onChange={setPayment} disabled={!!isBusy}
          upiError={showErrors ? fnValidateUpi(payment.upiId) : null} />
        <button type="button" onClick={savePayment} disabled={!!isBusy} className={BTN}>
          {isBusy === "payment" && <Loader2 className="w-4 h-4 animate-spin" />} Save payment and terms
        </button>
      </section>
    </div>
  );
}
