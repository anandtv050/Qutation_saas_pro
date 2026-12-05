import { useEffect, useMemo, useState } from "react";
import { Navigate, useNavigate, useSearchParams } from "react-router-dom";
import { ArrowLeft, Check, Loader2 } from "lucide-react";
import onboardingService from "@/services/onboardingService";
import { funnelEvent, getSignupContext } from "@/marketing/leadHelper/leadLog";
import BusinessFields from "@/components/setup/BusinessFields";
import LookFields from "@/components/setup/LookFields";
import PaymentFields from "@/components/setup/PaymentFields";
import SetupPreview from "@/components/setup/SetupPreview";
import { GST_RATES } from "@/components/setup/setupFields";
import quotationService from "@/services/quotationService";
import {
  DEFAULT_FOOTER_NOTE, DEFAULT_TERMS, fnBusinessPayload, fnDirtyFields, fnPaymentPayload, fnValidateBusiness, fnValidateUpi,
} from "@/components/setup/setupFields";

const PRIMARY_BTN = `w-full h-12 text-sm font-semibold bg-black text-white rounded-lg
  hover:bg-neutral-800 active:scale-[0.99] disabled:bg-neutral-400 disabled:cursor-not-allowed
  transition-all duration-200 flex items-center justify-center gap-2`;
const LINK_BTN = "w-full h-11 text-sm font-medium text-neutral-600 hover:text-black disabled:opacity-50";

// Saved by "Make a quotation" when the user has no quotation yet. The same sample the live preview draws
// (backend/app/api/onboarding/service.py: _fnPreviewRequest), so the saved quotation matches the picture.
const SAMPLE_QUOTATION = {
  strCustomerName: "Sample Customer",
  strCustomerAddress: "Sample address, City",
  dblTaxPercent: 18,
  strStatus: "draft",
  lstItems: [
    { strItemName: "Sample item one", dblQuantity: 4, dblUnitPrice: 3200 },
    { strItemName: "Sample item two", dblQuantity: 1, dblUnitPrice: 7800 },
    { strItemName: "Sample item three", dblQuantity: 2, dblUnitPrice: 1450 },
  ],
};

const STEP_TITLES = {
  business: "Your business",
  trade: "What do you sell?",
  look: "Your look",
  payment: "Payment and terms",
  ready: "Your quotation is ready",
};


// Clears the cached flag, so the dashboard does not send the user back to the setup screen.
function fnMarkSetupDone() {
  try {
    const objInfo = JSON.parse(localStorage.getItem("userInfo") || "{}");
    localStorage.setItem("userInfo", JSON.stringify({ ...objInfo, blnNeedsOnboarding: false }));
  } catch {
    // ignore
  }
}

// First-run setup after a Google sign-in (and after a website save). Step 1 is required; the rest can be
// skipped. The preview is the real quotation PDF, refreshed after every save.
export default function Welcome() {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const intQuotationId = Number(searchParams.get("q")) || null;

  const [isLoading, setIsLoading] = useState(true);
  const [isBusy, setIsBusy] = useState(false);
  const [error, setError] = useState("");
  const [redirectTo, setRedirectTo] = useState("");
  const [serverState, setServerState] = useState(null);

  const [stepKey, setStepKey] = useState("business");
  const [previewVersion, setPreviewVersion] = useState(0);
  const [showErrors, setShowErrors] = useState(false);

  const [business, setBusiness] = useState({ businessName: "", phone: "", address: "", cityState: "", gstin: "" });
  const [businessSaved, setBusinessSaved] = useState(false);
  // What the server has saved, in the shape the save endpoints take. Next sends only what differs from it.
  const [savedBusiness, setSavedBusiness] = useState(null);
  const [savedPayment, setSavedPayment] = useState(null);
  const [trade, setTrade] = useState("");
  const [tradeDone, setTradeDone] = useState(false);
  const [colour, setColour] = useState("");
  const [colourDone, setColourDone] = useState(false);
  const [logoAdded, setLogoAdded] = useState(false);
  const [logoProblem, setLogoProblem] = useState("");
  const [payment, setPayment] = useState({ upiId: "", bankDetails: "", terms: DEFAULT_TERMS, footerNote: DEFAULT_FOOTER_NOTE });
  const [paymentDone, setPaymentDone] = useState(false);
  const [quoteInfo, setQuoteInfo] = useState(null); // { number, customerName, total, taxPercent } of the saved quote

  // Steps shown: the trade step only for accounts with no inventory yet.
  const lstSteps = useMemo(
    () => ["business", ...(serverState?.blnNeedsTrade ? ["trade"] : []), "look", "payment", "ready"],
    [serverState],
  );
  const intIndex = Math.max(0, lstSteps.indexOf(stepKey));
  const strProgress = `${Math.round(((intIndex + 1) / lstSteps.length) * 100)}%`;

  // Prefill from the server. A user who is already set up goes to the dashboard.
  useEffect(() => {
    let blnActive = true;
    onboardingService
      .getState()
      .then((state) => {
        if (!blnActive) return;
        // Finished accounts with a phone number have no reason to be here (a banner can bring them back).
        if (!state.blnNeedsOnboarding && state.strPhone && !intQuotationId) {
          try {
            const objInfo = JSON.parse(localStorage.getItem("userInfo") || "{}");
            localStorage.setItem("userInfo", JSON.stringify({ ...objInfo, blnNeedsOnboarding: false }));
          } catch {
            // ignore
          }
          return setRedirectTo("/dashboard");
        }
        let strGoogleName = "";
        try {
          strGoogleName = JSON.parse(localStorage.getItem("userInfo") || "{}").strUserName || "";
        } catch {
          // ignore
        }
        setServerState(state);
        setBusiness({
          businessName: state.strBusinessName || strGoogleName,
          phone: state.strPhone || "",
          address: state.strAddress || "",
          cityState: state.strCityState || "",
          gstin: state.strGstin || "",
        });
        // Show the saved payment and terms, so pressing Next does not overwrite them with blanks.
        setPayment({
          upiId: state.strUpiId || "",
          bankDetails: state.strBankDetails || "",
          terms: state.strTerms ?? DEFAULT_TERMS,
          footerNote: state.strFooterNote ?? DEFAULT_FOOTER_NOTE,
        });
        setSavedBusiness(fnBusinessPayload({
          businessName: state.strBusinessName, phone: state.strPhone, address: state.strAddress,
          cityState: state.strCityState, gstin: state.strGstin,
        }));
        setSavedPayment(fnPaymentPayload({
          upiId: state.strUpiId, bankDetails: state.strBankDetails, terms: state.strTerms, footerNote: state.strFooterNote,
        }));
        setBusinessSaved(!!state.strPhone);
        setTrade(state.strTrade || getSignupContext().industry || "");
        setLogoAdded(!!state.dctChecklist?.blnLogo);
        setIsLoading(false);
      })
      .catch((err) => {
        if (!blnActive) return;
        setError(err.message);
        setIsLoading(false);
      });
    return () => { blnActive = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // The saved quotation the last step is about: its number, total and GST. Setup is closed later,
  // when the PDF is downloaded or shared (not just by reaching this step).
  useEffect(() => {
    if (stepKey !== "ready" || !intQuotationId) return undefined;
    let blnActive = true;
    quotationService
      .get(intQuotationId)
      .then((res) => {
        if (!blnActive || res?.intStatus !== 1) return;
        const d = res.data;
        setQuoteInfo({
          number: d.strQuotationNumber,
          customerName: d.strCustomerName,
          total: d.dblTotalAmount,
          taxPercent: d.dblTaxPercent,
        });
      })
      .catch(() => {});
    return () => { blnActive = false; };
  }, [stepKey, intQuotationId]);

  if (redirectTo) return <Navigate to={redirectTo} replace />;

  const goNext = (strDone) => {
    funnelEvent("onboarding_step", { question: stepKey, answer: strDone });
    setError("");
    setShowErrors(false);
    const intNext = intIndex + 1;
    setStepKey(lstSteps[Math.min(intNext, lstSteps.length - 1)]);
  };
  const goBack = () => {
    setError("");
    setShowErrors(false);
    setStepKey(lstSteps[Math.max(0, intIndex - 1)]);
  };
  const bump = () => setPreviewVersion((v) => v + 1);

  // Step 1
  const submitBusiness = async (e) => {
    e.preventDefault();
    const errors = fnValidateBusiness(business);
    if (Object.keys(errors).length) {
      setShowErrors(true);
      return;
    }
    setIsBusy(true);
    setError("");
    try {
      // Only the changed fields: anything else, like a header our team set up, keeps its saved value.
      const dctDirty = fnDirtyFields(fnBusinessPayload(business), savedBusiness);
      if (Object.keys(dctDirty).length) {
        await onboardingService.saveBusiness(dctDirty);
        setSavedBusiness((prev) => ({ ...prev, ...dctDirty }));
      }
      setBusinessSaved(true);
      bump();
      goNext("done");
    } catch (err) {
      setError(err.message);
    } finally {
      setIsBusy(false);
    }
  };

  // Step 1 exit: open the saved quotation's PDF straight away.
  const downloadNow = async () => {
    setIsBusy(true);
    try {
      await onboardingService.finish();
      fnMarkSetupDone();
    } catch {
      // the server flag stays set; the setup can open again on the next sign-in
    }
    navigate(intQuotationId ? `/quotations/edit/${intQuotationId}?saved=new` : "/dashboard");
  };

  // Trade (optional)
  const submitTrade = async (blnSkip) => {
    if (!blnSkip && trade) {
      setIsBusy(true);
      setError("");
      try {
        await onboardingService.selectTrade(trade);
        setTradeDone(true);
        bump();
      } catch (err) {
        setError(err.message);
        setIsBusy(false);
        return;
      }
      setIsBusy(false);
    }
    goNext(blnSkip ? "skipped" : "done");
  };

  // Look (optional)
  const submitLook = async (blnSkip) => {
    if (!blnSkip && colour) {
      setIsBusy(true);
      setError("");
      try {
        await onboardingService.saveLook(colour);
        setColourDone(true);
        bump();
      } catch (err) {
        setError(err.message);
        setIsBusy(false);
        return;
      }
      setIsBusy(false);
    }
    goNext(blnSkip ? "skipped" : "done");
  };

  const uploadLogo = async (objFile, strProblem) => {
    if (strProblem) {
      setLogoProblem(strProblem);
      return;
    }
    setLogoProblem("");
    setIsBusy(true);
    try {
      await onboardingService.uploadLogo(objFile);
      setLogoAdded(true);
      bump();
    } catch (err) {
      setLogoProblem(err.message);
    } finally {
      setIsBusy(false);
    }
  };

  // Payment and terms (optional)
  const submitPayment = async (blnSkip) => {
    if (!blnSkip) {
      const strUpiError = fnValidateUpi(payment.upiId);
      if (strUpiError) {
        setShowErrors(true);
        return;
      }
      setIsBusy(true);
      setError("");
      try {
        const dctDirty = fnDirtyFields(fnPaymentPayload(payment), savedPayment);
        if (Object.keys(dctDirty).length) {
          await onboardingService.savePayment(dctDirty);
          setSavedPayment((prev) => ({ ...prev, ...dctDirty }));
        }
        setPaymentDone(true);
        bump();
      } catch (err) {
        setError(err.message);
        setIsBusy(false);
        return;
      }
      setIsBusy(false);
    }
    goNext(blnSkip ? "skipped" : "done");
  };

  // Ready
  const fnRupees = (dbl) => `Rs. ${Number(dbl || 0).toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;

  // GST on the saved quotation: recomputes its stored tax and total on the server.
  const changeGst = async (dblRate) => {
    if (!intQuotationId) return;
    setIsBusy(true);
    setError("");
    try {
      const res = await onboardingService.setQuoteTax(intQuotationId, dblRate);
      setQuoteInfo((q) => ({ ...(q || {}), taxPercent: res.dblTaxPercent, total: res.dblTotalAmount }));
    } catch (err) {
      setError(err.message);
    } finally {
      setIsBusy(false);
    }
  };

  // The one finish button. With no quotation yet, it first saves the sample the preview shows, so the user
  // always lands on a saved quotation. Then setup is closed (finish call) and the saved view opens, where the
  // one-time coach tips show (?saved=new).
  const finishSetup = async () => {
    setIsBusy(true);
    setError("");
    let intId = intQuotationId;
    if (!intId) {
      try {
        const res = await quotationService.add(SAMPLE_QUOTATION);
        intId = res?.intStatus === 1 ? res.data?.intPkQuotationId : null;
        if (!intId) throw new Error(res?.strMessage || "Could not save your quotation. Please try again.");
      } catch (err) {
        setError(err.message);
        setIsBusy(false);
        return;
      }
    }
    try {
      await onboardingService.finish();
    } catch {
      // the server flag stays set; the setup can open again on the next sign-in
    }
    fnMarkSetupDone();
    navigate(`/quotations/edit/${intId}?saved=new`);
  };

  if (isLoading) {
    return (
      <div className="min-h-screen flex items-center justify-center">
        <Loader2 className="w-6 h-6 animate-spin text-neutral-500" />
      </div>
    );
  }
  if (error && !serverState) {
    return <div className="min-h-screen flex items-center justify-center p-6 text-sm text-red-600">{error}</div>;
  }

  const showBack = intIndex > 0 && stepKey !== "ready";

  // What the live preview draws: the typed values, saved or not. Next is what saves them.
  const previewDraft = {
    businessName: business.businessName,
    phone: business.phone,
    address: business.address,
    cityState: business.cityState,
    gstin: business.gstin,
    primaryColor: colour,
    upiId: payment.upiId,
    bankDetails: payment.bankDetails,
    terms: payment.terms,
    footerNote: payment.footerNote,
  };

  return (
    <div className="min-h-screen bg-neutral-50">
      <div className="mx-auto w-full max-w-5xl px-4 py-6 sm:py-10 lg:grid lg:grid-cols-2 lg:gap-8">
        <div>
          <div className="h-1.5 w-full rounded-full bg-neutral-200 overflow-hidden" aria-hidden="true">
            <div className="h-full bg-black transition-all duration-300" style={{ width: strProgress }} />
          </div>
          <p className="mt-2 text-xs text-neutral-500">Step {intIndex + 1} of {lstSteps.length}</p>

          <div className="mt-4 bg-white rounded-2xl border border-neutral-200 p-5 sm:p-7 shadow-sm">
            <div className="flex items-start gap-3">
              {showBack && (
                <button type="button" onClick={goBack} disabled={isBusy} aria-label="Back"
                  className="mt-1 p-1.5 -ml-1.5 rounded-md text-neutral-600 hover:bg-neutral-100 disabled:opacity-50">
                  <ArrowLeft className="w-5 h-5" />
                </button>
              )}
              <h1 className="text-xl font-semibold text-neutral-900">{STEP_TITLES[stepKey]}</h1>
            </div>

            {error && <p className="mt-4 text-sm text-red-600" role="alert">{error}</p>}

            {stepKey === "business" && (
              <form onSubmit={submitBusiness} className="mt-5 space-y-5" noValidate>
                <p className="text-sm text-neutral-600">These details appear on every quotation you send.</p>
                <BusinessFields values={business} onChange={setBusiness} errors={fnValidateBusiness(business)}
                  showErrors={showErrors} disabled={isBusy}
                  customHeader={serverState?.blnCustomHeader ? serverState.strCustomHeader : null} />
                <button type="submit" disabled={isBusy || Object.keys(fnValidateBusiness(business)).length > 0} className={PRIMARY_BTN}>
                  {isBusy && <Loader2 className="w-4 h-4 animate-spin" />} Next
                </button>
                {businessSaved && intQuotationId && (
                  <button type="button" onClick={downloadNow} disabled={isBusy} className={LINK_BTN}>
                    Download now
                  </button>
                )}
              </form>
            )}

            {stepKey === "trade" && (
              <div className="mt-5 space-y-5">
                <p className="text-sm text-neutral-600">Pick what you sell. We add a starter list of items and rates you can edit.</p>
                <div className="flex flex-wrap gap-2" role="radiogroup" aria-label="Business type">
                  {(serverState?.lstTrades || []).map((t) => {
                    const blnOn = trade === t.strKey;
                    return (
                      <button key={t.strKey} type="button" role="radio" aria-checked={blnOn} onClick={() => setTrade(t.strKey)}
                        className={`px-3.5 h-10 rounded-full border text-sm ${blnOn ? "border-black bg-black text-white" : "border-neutral-300 bg-white hover:border-neutral-500"}`}>
                        {t.strLabel}
                      </button>
                    );
                  })}
                </div>
                <button type="button" onClick={() => submitTrade(false)} disabled={isBusy || !trade} className={PRIMARY_BTN}>
                  {isBusy && <Loader2 className="w-4 h-4 animate-spin" />} Next
                </button>
                <button type="button" onClick={() => submitTrade(true)} disabled={isBusy} className={LINK_BTN}>Skip for now</button>
              </div>
            )}

            {stepKey === "look" && (
              <div className="mt-5 space-y-5">
                <LookFields colour={colour} onColour={setColour} logoAdded={logoAdded}
                  onUploadLogo={uploadLogo} disabled={isBusy} />
                {logoProblem && <p className="text-sm text-red-600" role="alert">{logoProblem}</p>}
                <button type="button" onClick={() => submitLook(false)} disabled={isBusy} className={PRIMARY_BTN}>
                  {isBusy && <Loader2 className="w-4 h-4 animate-spin" />} Next
                </button>
                <button type="button" onClick={() => submitLook(true)} disabled={isBusy} className={LINK_BTN}>Skip for now</button>
              </div>
            )}

            {stepKey === "payment" && (
              <form onSubmit={(e) => { e.preventDefault(); submitPayment(false); }} className="mt-5 space-y-5" noValidate>
                <PaymentFields values={payment} onChange={setPayment} disabled={isBusy}
                  upiError={showErrors ? fnValidateUpi(payment.upiId) : null} />
                <button type="submit" disabled={isBusy} className={PRIMARY_BTN}>
                  {isBusy && <Loader2 className="w-4 h-4 animate-spin" />} Next
                </button>
                <button type="button" onClick={() => submitPayment(true)} disabled={isBusy} className={LINK_BTN}>Skip for now</button>
              </form>
            )}

            {stepKey === "ready" && (
              <div className="mt-5 space-y-5">
                <ul className="space-y-2 text-sm">
                  <SetupCheckItem done label="Business details" />
                  <SetupCheckItem done={tradeDone} skipped={!tradeDone} label="Items for your trade" hidden={!serverState?.blnNeedsTrade} />
                  <SetupCheckItem done={colourDone} skipped={!colourDone} label="Colour" />
                  <SetupCheckItem done={logoAdded} skipped={!logoAdded} label="Logo" />
                  <SetupCheckItem done={paymentDone} skipped={!paymentDone} label="UPI QR and terms" />
                </ul>
                {intQuotationId && quoteInfo && (
                  <label className="flex flex-wrap items-center gap-2 text-sm text-neutral-700">
                    <span>GST on this quote:</span>
                    <select
                      value={String(quoteInfo.taxPercent ?? 0)}
                      onChange={(e) => changeGst(Number(e.target.value))}
                      disabled={isBusy}
                      className="h-10 px-3 rounded-lg border border-neutral-300 bg-white text-sm text-neutral-900 focus:outline-none focus:border-black"
                    >
                      {GST_RATES.map((r) => (
                        <option key={r} value={r}>{r === 0 ? "No GST" : `${r}%`}</option>
                      ))}
                    </select>
                    <span className="ml-auto font-semibold text-neutral-900 tabular-nums">Total {fnRupees(quoteInfo.total)}</span>
                  </label>
                )}
                <button type="button" onClick={finishSetup} disabled={isBusy} className={PRIMARY_BTN}>
                  {isBusy && <Loader2 className="w-4 h-4 animate-spin" />} {intQuotationId ? "Open my quotation" : "Make a quotation"}
                </button>
              </div>
            )}
          </div>
        </div>

        <div className="mt-6 lg:mt-4">
          <SetupPreview draft={previewDraft} version={previewVersion} />
        </div>
      </div>
    </div>
  );
}

function SetupCheckItem({ done, skipped, label, hidden }) {
  if (hidden) return null;
  return (
    <li className="flex items-center gap-2">
      {done ? <Check className="w-4 h-4 text-emerald-600" /> : <span className="w-4 h-4 rounded-full border border-neutral-300 inline-block" />}
      <span className={done ? "text-neutral-900" : "text-neutral-500"}>{label}{!done && skipped ? " (skipped)" : ""}</span>
    </li>
  );
}
