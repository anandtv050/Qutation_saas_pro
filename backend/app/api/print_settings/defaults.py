"""Default print settings for QUOTATION, used when a user has no saved row.

One source for everything that needs defaults: the PDF service when no row exists, and the
onboarding code when it creates a row. Keys are the tbl_print_model_settings column names.
Values here are the defaults for a NEW row; existing saved rows are never touched.
"""
import copy

DEFAULT_TERMS_TEXT = (
    "Quotation valid for 10 days.\n"
    "50% advance with order, balance on completion.\n"
    "Warranty as per manufacturer."
)
DEFAULT_FOOTER_NOTE = "Thank you for your business."

# Column widths are percentages of the table, stored in jsonb_columns. Hidden columns stay in the
# list so the user can turn them on later.
DEFAULT_COLUMNS = [
    {"key": "item_code", "visible": False, "order": 1, "widthPct": 14},
    {"key": "item_name", "visible": True, "order": 2, "widthPct": 50},
    {"key": "unit", "visible": False, "order": 3, "widthPct": 10},
    {"key": "qty", "visible": True, "order": 4, "widthPct": 10},
    {"key": "unit_price", "visible": True, "order": 5, "widthPct": 15},
    {"key": "amount", "visible": True, "order": 6, "widthPct": 15},
]

DEFAULT_PRINT_SETTINGS = {
    "vchr_primary_color": "#1f2a67",
    "vchr_accent_color": "#0ea5a4",
    "vchr_header_title": "QUOTATION",
    "bln_show_company_name": True,
    "bln_show_phone": True,
    "bln_show_email": True,
    "bln_show_address": True,
    "vchr_logo_url": None,
    "int_logo_width": 160,
    "int_logo_height": 64,
    "txt_header_custom_html": None,
    "jsonb_columns": DEFAULT_COLUMNS,
    "bln_show_subtotal": True,
    "bln_show_tax": True,
    "bln_show_discount": False,
    "bln_show_grand_total": True,
    "txt_terms_text": DEFAULT_TERMS_TEXT,
    "txt_footer_note": DEFAULT_FOOTER_NOTE,
    "bln_show_signature": True,  # new rows print the signature block; saved rows keep their own value
    "vchr_signature_url": None,
    "int_signature_width": 180,
    "int_signature_height": 56,
    "bln_qr_enabled": False,
    "vchr_qr_link": None,
    "vchr_qr_label": "Scan to Pay",
    "txt_footer_custom_html": None,
    "vchr_qr_image_path": None,
    "txt_footer_side_html": None,
}


def fnDefaultPrintSettings(blnGoogleOnly: bool = False) -> dict:
    """A fresh copy, so callers can change it without touching the shared constant.

    A Google-only account (no password) gets its sign-in email hidden on documents by default, and the
    phone number shows instead. Accounts with a password keep the shared default.
    """
    dctRow = copy.deepcopy(DEFAULT_PRINT_SETTINGS)
    if blnGoogleOnly:
        dctRow["bln_show_email"] = False
    return dctRow
