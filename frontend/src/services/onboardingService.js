import api from "@/lib/api";

// FastAPI sends a string for our errors and a list for validation errors.
const toMessage = (error, strFallback) => {
    const detail = error.response?.data?.detail;
    if (typeof detail === "string") return detail;
    if (Array.isArray(detail) && detail[0]?.msg) return String(detail[0].msg).replace(/^Value error,\s*/, "");
    return strFallback;
};

const onboardingService = {
    // Setup state: prefill, checklist flags, whether the trade step is needed
    getState: async () => {
        try {
            const response = await api.post("/onboarding/state");
            return response.data;
        } catch (error) {
            throw new Error(toMessage(error, "Could not load your setup"));
        }
    },

    // Old name/phone-only save (website import and older callers)
    saveProfile: async ({ businessName, phone }) => {
        try {
            const response = await api.post("/onboarding/profile", { businessName, phone: phone || null });
            return response.data;
        } catch (error) {
            throw new Error(toMessage(error, "Enter your business name"));
        }
    },

    // Step 1 (required): { businessName, phone, address, cityState, gstin }
    saveBusiness: async (dctFields) => {
        try {
            const response = await api.post("/onboarding/business", dctFields);
            return response.data;
        } catch (error) {
            throw new Error(toMessage(error, "Could not save your business details"));
        }
    },

    // Trade step: seeds the catalogue for the trade (safe to repeat)
    selectTrade: async (strTrade) => {
        try {
            const response = await api.post("/onboarding/trade", { strTrade });
            return response.data;
        } catch (error) {
            throw new Error(toMessage(error, "Could not add items for this trade"));
        }
    },

    // Look step: one of the six colour presets
    saveLook: async (strPrimaryColor) => {
        try {
            const response = await api.post("/onboarding/look", { primaryColor: strPrimaryColor });
            return response.data;
        } catch (error) {
            throw new Error(toMessage(error, "Could not save the colour"));
        }
    },

    // Logo upload (PNG/JPG/WEBP, max 2 MB)
    uploadLogo: async (file) => {
        try {
            const form = new FormData();
            form.append("objFile", file);
            // The api instance defaults to JSON, which would make axios stringify the FormData.
            const response = await api.post("/onboarding/logo", form, {
                headers: { "Content-Type": "multipart/form-data" },
            });
            return response.data;
        } catch (error) {
            throw new Error(toMessage(error, "Could not upload the logo"));
        }
    },

    // Payment and terms step: { upiId, bankDetails, terms, footerNote }
    savePayment: async (dctFields) => {
        try {
            const response = await api.post("/onboarding/payment", dctFields);
            return response.data;
        } catch (error) {
            throw new Error(toMessage(error, "Could not save payment details"));
        }
    },

    // The real quotation PDF with the user's current settings, as a blob URL for an iframe.
    // Caller must revoke the URL when it is replaced.
    previewPdfUrl: async () => {
        try {
            const response = await api.post("/onboarding/preview", null, { responseType: "blob" });
            return URL.createObjectURL(response.data);
        } catch {
            throw new Error("Could not load the preview. Please try again.");
        }
    },

    // Live preview: page 1 of the real quotation as a PNG, drawn with the unsaved wizard values (nothing is
    // saved). If no picture could be made, the server sends the PDF instead: isPdf tells the caller which.
    // Caller must revoke the URL when it is replaced.
    previewUrl: async (dctDraft) => {
        try {
            const response = await api.post("/onboarding/preview-draft", dctDraft, { responseType: "blob" });
            const isPdf = response.data.type === "application/pdf";
            return { url: URL.createObjectURL(response.data), isPdf };
        } catch {
            throw new Error("Could not update the preview.");
        }
    },

    // GST % on one of the user's saved quotations (the wizard's last step)
    setQuoteTax: async (intQuotationId, dblTaxPercent) => {
        try {
            const response = await api.post("/onboarding/quote-tax", { intQuotationId, dblTaxPercent });
            return response.data;
        } catch (error) {
            throw new Error(toMessage(error, "Could not change the GST"));
        }
    },

    // Marks setup done and alerts support once. Safe to call more than once.
    finish: async () => {
        try {
            const response = await api.post("/onboarding/finish");
            return response.data;
        } catch (error) {
            throw new Error(toMessage(error, "Something went wrong. Please try again."));
        }
    },
};

export default onboardingService;
