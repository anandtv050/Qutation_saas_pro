import { test } from "node:test";
import assert from "node:assert/strict";
import { fnNormaliseHex } from "../src/components/setup/setupFields.js";

test("accepts any #RRGGBB and lowercases it", () => {
  assert.equal(fnNormaliseHex("#FFFF00"), "#ffff00");
  assert.equal(fnNormaliseHex("  #1F2A67 "), "#1f2a67");
});

test("rejects anything that is not #RRGGBB", () => {
  for (const v of ["#abc", "red", "#gggggg", "#1f2a6700", "", null, undefined]) {
    assert.equal(fnNormaliseHex(v), null, String(v));
  }
});

import { fnBusinessPayload, fnDirtyFields, fnPaymentPayload } from "../src/components/setup/setupFields.js";

test("dirty fields: only what changed is sent", () => {
  const saved = fnBusinessPayload({ businessName: "Shree", phone: "9876543210", address: "12 Road", cityState: "", gstin: "" });
  assert.deepEqual(fnDirtyFields(fnBusinessPayload({ businessName: " Shree ", phone: "+91 98765 43210", address: "12 Road", cityState: "", gstin: "" }), saved), {});
  assert.deepEqual(fnDirtyFields(fnBusinessPayload({ businessName: "Shree", phone: "9876543210", address: "12 Road", cityState: "", gstin: "32abcde1234f1z5" }), saved), { gstin: "32ABCDE1234F1Z5" });
});

test("dirty fields: cleared payment field is sent as null, untouched fields are not sent", () => {
  const saved = fnPaymentPayload({ upiId: "a@upi", bankDetails: "Bank: SBI", terms: "T", footerNote: "F" });
  assert.deepEqual(fnDirtyFields(fnPaymentPayload({ upiId: "a@upi", bankDetails: "", terms: "T", footerNote: "F" }), saved), { bankDetails: null });
});
