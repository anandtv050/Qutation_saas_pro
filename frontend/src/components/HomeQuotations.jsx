import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowRight, FileText, Loader2 } from "lucide-react";
import quotationService from "@/services/quotationService";

// "My quotations" on Home: the five newest saved quotations. The full list (search, dates, delete) is in Reports.
const SHOW_COUNT = 5;

function formatCurrency(amount) {
  return new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 0 }).format(amount || 0);
}

function formatDate(dateStr) {
  if (!dateStr) return "-";
  return new Date(dateStr).toLocaleDateString("en-IN", { day: "2-digit", month: "short", year: "numeric" });
}

export default function HomeQuotations({ canReports }) {
  const [lstQuotations, setLstQuotations] = useState([]);
  const [isLoading, setIsLoading] = useState(true);
  const [strError, setStrError] = useState("");

  useEffect(() => {
    let blnActive = true;
    quotationService
      .getList()
      .then((response) => {
        if (!blnActive) return;
        if (response.intStatus === 1) setLstQuotations((response.lstQuotation || []).slice(0, SHOW_COUNT));
        else if (response.intStatus !== -1) setStrError(response.strMessage || "Could not load your quotations.");
      })
      .catch((e) => { if (blnActive) setStrError(e.message || "Could not load your quotations."); })
      .finally(() => { if (blnActive) setIsLoading(false); });
    return () => { blnActive = false; };
  }, []);

  return (
    <section className="mt-6" aria-label="My quotations">
      <div className="flex items-center justify-between mb-2">
        <h2 className="text-sm font-semibold text-neutral-800">My quotations</h2>
        {canReports && (
          <Link to="/reports" className="text-xs font-medium text-neutral-600 hover:text-neutral-900">See all</Link>
        )}
      </div>

      <div className="rounded-2xl bg-white border border-neutral-200 overflow-hidden">
        {isLoading && (
          <div className="flex items-center gap-2 p-4 text-sm text-neutral-500">
            <Loader2 className="w-4 h-4 animate-spin" /> Loading…
          </div>
        )}
        {!isLoading && strError && <p className="p-4 text-sm text-red-600" role="alert">{strError}</p>}
        {!isLoading && !strError && lstQuotations.length === 0 && (
          <p className="p-4 text-sm text-neutral-500">No quotations yet. Make your first one above.</p>
        )}
        {!isLoading && !strError && lstQuotations.map((q) => (
          <Link key={q.intPkQuotationId} to={`/quotations/edit/${q.intPkQuotationId}`}
            className="flex items-center gap-3 px-4 py-3 border-t first:border-t-0 border-neutral-100 hover:bg-neutral-50">
            <div className="w-9 h-9 rounded-lg bg-neutral-100 flex items-center justify-center flex-shrink-0">
              <FileText className="w-4 h-4 text-neutral-600" />
            </div>
            <div className="flex-1 min-w-0">
              <p className="text-sm font-medium text-neutral-900 truncate">
                {q.strQuotationNumber}
                {q.strCustomerName ? <span className="font-normal text-neutral-500"> · {q.strCustomerName}</span> : null}
              </p>
              <p className="text-xs text-neutral-500">{formatDate(q.datQuotationDate)}</p>
            </div>
            <p className="text-sm font-semibold text-neutral-900 flex-shrink-0">{formatCurrency(q.dblTotalAmount)}</p>
            <ArrowRight className="w-4 h-4 text-neutral-300 flex-shrink-0" />
          </Link>
        ))}
      </div>
    </section>
  );
}
