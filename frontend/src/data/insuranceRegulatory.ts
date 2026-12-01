export interface RegulatoryFact {
  id: string;
  label: string;
  value: string;
  vehicleCategory: string;
  effectiveDate: string;
  sourceTitle: string;
  sourceUrl: string;
  lastVerified: string;
  notes: string;
}

export const REGULATORY_DISCLAIMER =
  "Statutory third-party base premiums, personal accident limits, and tax rates are governed by Government of India (MoRTH) / IRDAI notifications and GST Council rules. Figures below reflect verified reference schedules and may change with subsequent Gazette notifications or insurer policy wordings.";

export const REGULATORY_FACTS: RegulatoryFact[] = [
  {
    id: "mva-s146",
    label: "Mandatory Third-Party Insurance",
    value: "Required for all motor vehicles in public places",
    vehicleCategory: "All Motor Vehicles (Cars & Two-Wheelers)",
    effectiveDate: "1989-07-01",
    sourceTitle: "Motor Vehicles Act, 1988 — Chapter XI, Sections 146 & 147 (India Code)",
    sourceUrl: "https://www.indiacode.nic.in/handle/123456789/1798",
    lastVerified: "2026-12-01",
    notes: "Operating an uninsured motor vehicle in a public place is an offence under Section 196.",
  },
  {
    id: "cpa-15l",
    label: "Compulsory Personal Accident (CPA) Cover",
    value: "₹15,00,000 Capital Sum Insured (₹750/year standard tariff)",
    vehicleCategory: "Individual Owner-Drivers (Cars & Two-Wheelers)",
    effectiveDate: "2019-01-01",
    sourceTitle: "IRDAI Circular on Compulsory Personal Accident Cover (GR 36)",
    sourceUrl: "https://www.irdai.gov.in",
    lastVerified: "2026-12-01",
    notes:
      "Applies to individual registered owners holding a valid driving licence; optional if covered under an existing ₹15 lakh standalone PA policy.",
  },
  {
    id: "car-tp-slabs",
    label: "Private Car Annual Third-Party Base Slabs",
    value: "≤1000cc: ₹2,094 | 1001–1500cc: ₹3,416 | >1500cc: ₹7,897 (excl. 18% GST)",
    vehicleCategory: "Private Cars (ICE)",
    effectiveDate: "2022-06-01",
    sourceTitle: "MoRTH / IRDAI Motor Third-Party Tariff Notification",
    sourceUrl: "https://www.irdai.gov.in",
    lastVerified: "2026-12-01",
    notes:
      "New private cars require a 3-year third-party policy at initial registration. EV slabs are notified separately by kW rating.",
  },
  {
    id: "bike-tp-slabs",
    label: "Two-Wheeler Annual Third-Party Base Slabs",
    value: "≤75cc: ₹538 | 75–150cc: ₹714 | 150–350cc: ₹1,366 | >350cc: ₹2,804 (excl. 18% GST)",
    vehicleCategory: "Two-Wheelers (Motorcycles & Scooters)",
    effectiveDate: "2022-06-01",
    sourceTitle: "MoRTH / IRDAI Motor Third-Party Tariff Notification",
    sourceUrl: "https://www.irdai.gov.in",
    lastVerified: "2026-12-01",
    notes:
      "New two-wheelers require a 5-year third-party policy at initial registration. Electric two-wheelers carry distinct kW-based tariff slabs.",
  },
  {
    id: "tppd-limit",
    label: "Third-Party Property Damage (TPPD) Statutory Limit",
    value: "Up to ₹7,50,000 per incident (standard package/TP limit)",
    vehicleCategory: "Private Cars & Two-Wheelers",
    effectiveDate: "1989-07-01",
    sourceTitle: "Motor Vehicles Act, 1988 — Section 147(2)",
    sourceUrl: "https://www.indiacode.nic.in/handle/123456789/1798",
    lastVerified: "2026-12-01",
    notes: "Third-party bodily injury and death compensation has no statutory cap and is adjudicated by MACT.",
  },
  {
    id: "gst-motor",
    label: "Goods and Services Tax (GST) on Motor Insurance",
    value: "18% on Own-Damage, Add-ons & Standard Third-Party Premiums",
    vehicleCategory: "All Motor Policies",
    effectiveDate: "2017-07-01",
    sourceTitle: "GST Council Services Rate Schedule",
    sourceUrl: "https://www.gst.gov.in",
    lastVerified: "2026-12-01",
    notes: "Applied over base net premium.",
  },
];
