import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { X } from "lucide-react";
import onboardingService from "@/services/onboardingService";

const DISMISS_KEY = "setupBannerDismissed:v1";

// Shown to accounts with no mobile number yet: their quotations go out without business details.
// Dismissible; the dismissal is remembered in this browser.
export default function SetupBanner() {
  const [blnShow, setBlnShow] = useState(false);

  useEffect(() => {
    if (localStorage.getItem(DISMISS_KEY) === "1") return;
    let blnActive = true;
    onboardingService
      .getState()
      .then((state) => {
        if (blnActive && !state.strPhone) setBlnShow(true);
      })
      .catch(() => {});
    return () => { blnActive = false; };
  }, []);

  if (!blnShow) return null;

  const dismiss = () => {
    localStorage.setItem(DISMISS_KEY, "1");
    setBlnShow(false);
  };

  return (
    <div className="mb-4 flex items-start gap-3 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3">
      <p className="flex-1 text-sm text-amber-900">
        Add your business details so they appear on your quotations.{" "}
        <Link to="/welcome" className="font-semibold underline">Add details</Link>
      </p>
      <button type="button" onClick={dismiss} aria-label="Dismiss" className="p-1 text-amber-800 hover:bg-amber-100 rounded">
        <X className="w-4 h-4" />
      </button>
    </div>
  );
}
