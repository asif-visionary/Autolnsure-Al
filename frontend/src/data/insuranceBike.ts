import type { InsuranceGuideData } from "@/components/insurance/InsuranceGuideLayout";

export const BIKE_INSURANCE_GUIDES: Record<
  "hub" | "third-party" | "comprehensive" | "own-damage" | "zero-depreciation",
  InsuranceGuideData
> = {
  hub: {
    vehicleKind: "bike",
    canonicalPath: "/insurance/bike",
    seoTitle: "Bike & Two-Wheeler Insurance in India: Scooters, Motorcycles & EVs | AutoInsure AI",
    seoDescription:
      "Complete guide to bike, scooter, moped, and electric two-wheeler insurance in India: 5-year Third-Party, Comprehensive, Standalone OD, Zero Dep, IDV, and claims.",
    breadcrumbs: [
      { label: "Home", to: "/" },
      { label: "Knowledge Hub", to: "/knowledge-hub" },
      { label: "Bike Insurance", to: "/insurance/bike" },
    ],
    badge: "Two-Wheeler Insurance Hub",
    title: "Bike & Two-Wheeler Insurance — Motorcycles, Scooters, Mopeds & EVs",
    subtitle:
      "Understand mandatory 5-year third-party compliance, own-damage protection, electric two-wheeler battery/motor coverage, pillion PA cover, and cashless two-wheeler claims.",
    calculatorMode: "bike-od",
    calculatorTitle: "Two-Wheeler IDV & Own-Damage Estimator",
    overviewSections: [
      {
        id: "what-is-bike-insurance",
        title: "What Is Two-Wheeler Insurance?",
        paragraphs: [
          "Two-wheeler insurance protects motorcycles, gearless scooters, mopeds, and electric two-wheelers against legal liabilities to third parties as well as accidental damage, theft, fire, and natural calamities.",
          "Under Section 146 of the Motor Vehicles Act, 1988, every two-wheeler used on public Indian roads must hold an active Third-Party policy. Brand-new two-wheelers require a mandatory 5-year Third-Party policy at registration.",
        ],
      },
      {
        id: "ev-and-scooters",
        title: "Motorcycles, Scooters, Mopeds & Electric Two-Wheelers",
        paragraphs: [
          "Internal combustion two-wheelers are rated by engine cubic capacity (≤75cc, 75–150cc, 150–350cc, >350cc), whereas electric two-wheelers (EV scooters and e-bikes) are classified by motor kilowatt (kW) rating.",
          "For electric two-wheelers, check whether the Comprehensive/OD policy and add-ons explicitly cover the traction battery pack, onboard charger, and motor controller against short-circuit or water ingression.",
        ],
      },
    ],
    features: [
      {
        title: "5-Year New-Bike TP Compliance",
        description: "Satisfies the statutory 5-year Third-Party mandate for newly registered two-wheelers.",
        condition: "Renewals after the 5-year term are typically 1-year or multi-year.",
      },
      {
        title: "Theft & Accident Protection",
        description: "Two-wheelers face higher urban theft exposure; Comprehensive/OD cover indemnifies up to IDV.",
        condition: "Requires prompt police FIR and RTO notification in theft cases.",
      },
      {
        title: "Pillion Rider Personal Accident",
        description: "Optional add-on extending accidental death and disability protection to the pillion passenger.",
        condition: "Limited to one pillion passenger as per registered seating capacity.",
      },
    ],
    coveredItems: [
      "Accidental collision, skidding, and overturning damage (Comprehensive / OD)",
      "Theft, fire, explosion, flood, cyclone, and vandalism (Comprehensive / OD)",
      "Third-party bodily injury, death, and property damage up to ₹7.5 lakh",
      "₹15 lakh Compulsory Personal Accident cover for individual owner-driver",
    ],
    excludedItems: [
      "Riding without a valid two-wheeler driving licence or under intoxication",
      "Consequential mechanical/electrical failure or normal tyre wear",
      "Racing, reliability trials, or commercial delivery use on a private two-wheeler policy",
      "Part depreciation (50% on plastic/rubber/fibre panels) unless Zero Dep is added",
    ],
    comparison: {
      title: "Two-Wheeler Policy Types Compared",
      headers: ["Parameter", "Third-Party Only", "Standalone Own-Damage", "Comprehensive"],
      rows: [
        ["Legal Mandate (MV Act Sec 146)", "Yes", "No (requires active 5-yr/1-yr TP)", "Yes"],
        ["Own Bike / Scooter Theft & Damage", "No", "Yes (up to IDV)", "Yes (up to IDV)"],
        ["Third-Party Liability", "Yes", "No", "Yes"],
        ["EV Battery / Zero Dep Add-ons", "No", "Available", "Available"],
        ["NCB Discount (20%–50%)", "No", "Yes", "Yes (on OD part)"],
      ],
    },
    premiumSections: [
      {
        id: "bike-premium",
        title: "How Two-Wheeler Premiums Are Calculated",
        paragraphs: [
          "Two-wheeler Third-Party base tariffs are fixed by MoRTH/IRDAI across four engine CC slabs (≤75cc, 75–150cc, 150–350cc, >350cc) or EV kW slabs, plus optional ₹750 CPA and 18% GST. Own-Damage premiums depend on IDV, RTO zone, vehicle age, NCB %, and add-ons.",
        ],
      },
    ],
    regulatoryFactIds: ["mva-s146", "bike-tp-slabs", "cpa-15l", "tppd-limit", "gst-motor"],
    claimSteps: [
      { step: 1, title: "Document & Intimate", detail: "Capture photos of bike damage/location and notify your insurer immediately." },
      { step: 2, title: "Inspection", detail: "Complete digital self-inspection or workshop surveyor assessment." },
      { step: 3, title: "Repair & Settle", detail: "Collect your two-wheeler after paying ₹100 compulsory deductible and applicable depreciation." },
    ],
    documentGroups: [
      {
        category: "Two-Wheeler Claim Checklist",
        items: [
          "Policy schedule, Registration Certificate (RC), and Driving Licence",
          "Claim Form and FIR (for theft or third-party injury)",
          "Original repair invoice & payment receipt (for reimbursement)",
        ],
      },
    ],
    terminology: [
      { term: "Compulsory Deductible (Two-Wheeler)", meaning: "Standard ₹100 minimum share paid by the owner on every Own-Damage bike claim." },
      { term: "Pillion Rider Cover", meaning: "Optional PA rider covering accidental injury/death of the pillion passenger." },
      { term: "Long-Term TP Policy", meaning: "Mandatory 5-year Third-Party policy issued on new two-wheelers." },
    ],
    faqs: [
      { category: "EV", question: "Does bike insurance cover electric scooters and EV batteries?", answer: "Comprehensive and OD policies cover accidental and fire damage to EVs; check policy wording or battery-protect add-ons for waterlogging or charger coverage." },
      { category: "Legal", question: "Why do new bikes come with 5-year third-party insurance?", answer: "IRDAI/Supreme Court directives mandated 5-year TP cover for new two-wheelers to prevent uninsured riding after Year 1." },
      { category: "Claims", question: "What is the compulsory deductible on a bike claim?", answer: "Standard motor tariff sets the compulsory deductible for two-wheelers at ₹100 per Own-Damage claim." },
    ],
    relatedLinks: [
      { title: "Third-Party Bike Insurance", description: "Statutory CC slabs, MACT claims, and 5-year rules.", to: "/insurance/bike/third-party" },
      { title: "Comprehensive Bike Insurance", description: "Full theft, accident, and two-wheeler add-on protection.", to: "/insurance/bike/comprehensive" },
      { title: "Car Insurance Hub", description: "Explore private car insurance guides.", to: "/insurance/car" },
    ],
  },

  "third-party": {
    vehicleKind: "bike",
    canonicalPath: "/insurance/bike/third-party",
    seoTitle: "Third-Party Bike Insurance: CC Slabs, 5-Year Rule & MACT | AutoInsure AI",
    seoDescription:
      "Detailed guide to Third-Party Two-Wheeler Insurance in India: mandatory 5-year cover, CC/kW slabs, MACT claims, TPPD limits, and owner-driver CPA.",
    breadcrumbs: [
      { label: "Home", to: "/" },
      { label: "Bike Insurance", to: "/insurance/bike" },
      { label: "Third-Party Bike Insurance", to: "/insurance/bike/third-party" },
    ],
    badge: "Mandatory Liability Cover",
    title: "Third-Party Bike & Scooter Insurance",
    subtitle:
      "Statutory protection covering legal liability for third-party injury, death, and property damage caused by your motorcycle, scooter, or electric two-wheeler.",
    calculatorMode: "bike-tp",
    calculatorTitle: "Two-Wheeler Third-Party Base Estimator",
    overviewSections: [
      {
        id: "bike-tp-overview",
        title: "What Is Third-Party Bike Insurance?",
        paragraphs: [
          "Third-Party two-wheeler insurance covers legal liabilities toward external victims (pedestrians, other motorists, property owners) if your bike or scooter causes an accident. It does not pay for repairs or theft of your own two-wheeler.",
          "Under Section 146 of the Motor Vehicles Act, riding without valid third-party insurance is illegal. New two-wheelers must carry a 5-year TP policy from day one.",
        ],
      },
    ],
    features: [
      {
        title: "Four Engine CC Slabs",
        description: "Tariff slabs scale cleanly by engine size: ≤75cc (mopeds), 75–150cc, 150–350cc, and >350cc.",
        condition: "Uniform across all IRDAI-licensed insurers.",
      },
      {
        title: "₹15 Lakh Owner-Driver CPA",
        description: "Covers registered owner-driver against accidental death or permanent total disability.",
        condition: "Requires valid two-wheeler licence; optional if covered by an existing ₹15L standalone PA policy.",
      },
    ],
    coveredItems: [
      "Third-party bodily injury and death compensation awarded by MACT",
      "Third-party property damage up to ₹7,50,000",
      "Compulsory Personal Accident cover of ₹15 lakh for individual owner-driver (when opted)",
    ],
    excludedItems: [
      "Own bike/scooter accidental repairs or theft",
      "Riding without a valid two-wheeler driving licence",
      "Commercial delivery/courier use on a private two-wheeler policy",
    ],
    comparison: {
      title: "Third-Party vs. Comprehensive Bike Insurance",
      headers: ["Parameter", "Third-Party Only", "Comprehensive"],
      rows: [
        ["Legal Compliance", "Yes", "Yes"],
        ["Own Bike Theft / Crash Repair", "No", "Yes"],
        ["Third-Party Injury / Property", "Yes", "Yes"],
        ["Zero Dep / RSA / Pillion Add-ons", "No", "Yes"],
      ],
    },
    premiumSections: [
      {
        id: "bike-tp-pricing",
        title: "Two-Wheeler Third-Party Premium Structure",
        paragraphs: [
          "Annual TP base tariffs are notified by MoRTH/IRDAI by engine cc (or kW for electric scooters). Multi-year 5-year new-bike TP policies bundle five years of liability cover upfront plus 18% GST.",
        ],
      },
    ],
    regulatoryFactIds: ["mva-s146", "bike-tp-slabs", "cpa-15l", "tppd-limit", "gst-motor"],
    claimSteps: [
      { step: 1, title: "Lodge FIR & Notify Insurer", detail: "Report third-party accident immediately to police and insurer." },
      { step: 2, title: "Submit MACT & Driver Proof", detail: "Share policy certificate, RC, and valid licence for MACT proceedings." },
      { step: 3, title: "Tribunal Settlement", detail: "Insurer pays MACT-awarded compensation directly to claimant." },
    ],
    documentGroups: [
      {
        category: "Third-Party Bike Claim Documents",
        items: ["Active TP Policy Certificate", "FIR / Police Report", "RC & Driving Licence", "MACT Notice / Medical Bills"],
      },
    ],
    terminology: [
      { term: "TPPD", meaning: "Third-Party Property Damage capped at ₹7.5 lakh." },
      { term: "MACT", meaning: "Motor Accident Claims Tribunal adjudicating third-party compensation." },
    ],
    faqs: [
      { category: "Coverage", question: "Does third-party bike insurance cover theft of my scooter?", answer: "No. Theft of your own bike or scooter requires Comprehensive or Standalone Own-Damage insurance." },
      { category: "Transfer", question: "Can I transfer third-party bike insurance when selling my bike?", answer: "Yes, apply to the insurer within 14 days of RC transfer with buyer KYC and Form 29/30." },
    ],
    relatedLinks: [
      { title: "Bike Insurance Hub", description: "Overview of motorcycles, scooters, and EVs.", to: "/insurance/bike" },
      { title: "Comprehensive Bike Insurance", description: "Protect your own bike against theft and accidents.", to: "/insurance/bike/comprehensive" },
      { title: "Standalone Own-Damage Bike", description: "Pair OD cover with your 5-year TP policy.", to: "/insurance/bike/own-damage" },
    ],
  },

  comprehensive: {
    vehicleKind: "bike",
    canonicalPath: "/insurance/bike/comprehensive",
    seoTitle: "Comprehensive Bike Insurance: Theft, Own-Damage & Add-ons | AutoInsure AI",
    seoDescription:
      "Full guide to Comprehensive Two-Wheeler Insurance: theft, crash damage, flood/fire, EV battery, pillion cover, Zero Dep, and cashless bike claims.",
    breadcrumbs: [
      { label: "Home", to: "/" },
      { label: "Bike Insurance", to: "/insurance/bike" },
      { label: "Comprehensive Bike Insurance", to: "/insurance/bike/comprehensive" },
    ],
    badge: "Complete Two-Wheeler Protection",
    title: "Comprehensive Bike & Scooter Insurance",
    subtitle:
      "All-in-one protection combining mandatory Third-Party Liability with Own-Damage cover for theft, accidents, fire, floods, and two-wheeler add-ons.",
    calculatorMode: "bike-od",
    calculatorTitle: "Comprehensive Two-Wheeler OD & IDV Estimator",
    overviewSections: [
      {
        id: "bike-comp-overview",
        title: "What Is Comprehensive Bike Insurance?",
        paragraphs: [
          "Comprehensive two-wheeler insurance covers both statutory third-party liabilities and financial loss to your own motorcycle, scooter, or electric bike from road accidents, theft, fire, and natural calamities.",
          "It also enables valuable two-wheeler add-ons including Zero Depreciation, Roadside Assistance (flatbed towing/puncture help), Engine/Battery Protection, Return to Invoice, and Pillion Rider Personal Accident cover.",
        ],
      },
    ],
    features: [
      {
        title: "Theft & Total Loss Indemnity",
        description: "Pays the bike's IDV if stolen and unrecovered, or if repair cost exceeds 75% of IDV.",
        condition: "Requires police FIR and non-traceable report for theft claims.",
      },
      {
        title: "Cashless Two-Wheeler Workshops",
        description: "Authorized service centres and network garages settle approved bills directly.",
        condition: "Subject to ₹100 compulsory deductible and part depreciation if Zero Dep is absent.",
      },
    ],
    coveredItems: [
      "Accidental crash, skid, and collision damage to your bike or scooter",
      "Theft, fire, lightning, flood, cyclone, and riot damage",
      "Third-party injury, death, and property damage (up to ₹7.5 lakh)",
      "Owner-driver CPA (₹15 lakh) when opted",
    ],
    excludedItems: [
      "Normal wear and tear, chain/sprocket/brake pad ageing",
      "Riding without a valid licence or helmet-violation exclusions if specified by law",
      "Consequential engine/EV battery damage outside covered perils unless protected by add-on",
    ],
    addons: [
      {
        name: "Zero Depreciation (Two-Wheeler)",
        purpose: "Waives 50% plastic/fibre/rubber depreciation on fairings, mudguards, and headlamps.",
        coverage: "Full approved part replacement cost minus ₹100 compulsory deductible.",
        limitations: "Typically capped by bike age (≤5 years) and annual claim count.",
        premiumImpact: "Small addition to OD premium; high value for faired bikes and scooters.",
      },
      {
        name: "Roadside Assistance (Two-Wheeler)",
        purpose: "On-road towing, flat tyre repair, and battery jumpstart support.",
        coverage: "Emergency roadside support within insurer service radius.",
        limitations: "Towing distance caps apply.",
        premiumImpact: "Very low annual add-on cost.",
      },
      {
        name: "Pillion Rider Personal Accident",
        purpose: "Protects the pillion passenger against accidental death or disability.",
        coverage: "Fixed capital sum insured per policy terms.",
        limitations: "Covers 1 pillion rider only.",
        premiumImpact: "Nominal annual charge.",
      },
      {
        name: "Return to Invoice (RTI)",
        purpose: "Pays original invoice value on theft or total loss instead of depreciated IDV.",
        coverage: "On-road invoice gap protection.",
        limitations: "Available for newer two-wheelers (typically ≤3 years).",
        premiumImpact: "Low-to-moderate OD add-on cost.",
      },
    ],
    comparison: {
      title: "Comprehensive vs. Third-Party Two-Wheeler Insurance",
      headers: ["Feature", "Comprehensive", "Third-Party Only"],
      rows: [
        ["Own Bike Theft & Crash", "Covered up to IDV", "Not Covered"],
        ["Third-Party Liability", "Covered", "Covered"],
        ["Zero Dep / Pillion / RSA Add-ons", "Available", "Not Available"],
        ["NCB Renewal Discount", "20%–50% on OD", "None"],
      ],
    },
    premiumSections: [
      {
        id: "bike-comp-pricing",
        title: "Comprehensive Two-Wheeler Premium Factors",
        paragraphs: [
          "Premium depends on IDV, engine cc / EV kW, RTO city, bike age, NCB %, and chosen add-ons, plus regulated TP slab and 18% GST.",
        ],
      },
    ],
    regulatoryFactIds: ["mva-s146", "bike-tp-slabs", "cpa-15l", "gst-motor"],
    claimSteps: [
      { step: 1, title: "Intimate Claim", detail: "Notify insurer with policy number, incident location, and photos." },
      { step: 2, title: "Workshop Estimate", detail: "Take the two-wheeler to a network workshop for digital/surveyor approval." },
      { step: 3, title: "Settle & Ride", detail: "Pay ₹100 deductible (plus applicable depreciation) at delivery." },
    ],
    documentGroups: [
      {
        category: "Claim Documents",
        items: ["Policy copy, RC, and valid two-wheeler Driving Licence", "Claim Form & FIR (for theft/major accidents)", "Repair bill and receipt (for reimbursement)"],
      },
    ],
    terminology: [
      { term: "IDV", meaning: "Insured Declared Value — maximum theft/total-loss payout." },
      { term: "NCB", meaning: "20%–50% discount on Own-Damage renewal premium for claim-free years." },
    ],
    faqs: [
      { category: "Coverage", question: "Is theft covered under comprehensive bike insurance?", answer: "Yes, verified unrecovered theft is covered up to the policy's IDV." },
      { category: "NCB", question: "Does my NCB transfer if I upgrade to a new bike?", answer: "Yes. NCB belongs to you, not the bike, and can be transferred to a new two-wheeler policy." },
    ],
    relatedLinks: [
      { title: "Bike Zero Depreciation", description: "Protect expensive scooter panels and bike fairings.", to: "/insurance/bike/zero-depreciation" },
      { title: "Standalone Own-Damage Bike", description: "Pair OD cover with your 5-year TP policy.", to: "/insurance/bike/own-damage" },
      { title: "Bike Insurance Hub", description: "Compare all two-wheeler plans.", to: "/insurance/bike" },
    ],
  },

  "own-damage": {
    vehicleKind: "bike",
    canonicalPath: "/insurance/bike/own-damage",
    seoTitle: "Standalone Own-Damage Bike Insurance: 5-Year TP Companion | AutoInsure AI",
    seoDescription:
      "How Standalone Own-Damage (OD) bike insurance works alongside a mandatory 5-year Third-Party two-wheeler policy, coverage, NCB, and claims.",
    breadcrumbs: [
      { label: "Home", to: "/" },
      { label: "Bike Insurance", to: "/insurance/bike" },
      { label: "Own-Damage Bike Insurance", to: "/insurance/bike/own-damage" },
    ],
    badge: "5-Year TP Companion",
    title: "Standalone Own-Damage (OD) Bike & Scooter Insurance",
    subtitle:
      "Protects your own motorcycle or scooter against accidents, theft, fire, and calamities while your 5-year Third-Party policy remains active.",
    calculatorMode: "bike-od",
    calculatorTitle: "Standalone Bike Own-Damage Estimator",
    overviewSections: [
      {
        id: "bike-od-overview",
        title: "What Is Standalone Own-Damage Bike Insurance?",
        paragraphs: [
          "Because new two-wheelers carry a mandatory 5-year Third-Party policy, owners can renew Own-Damage (OD) protection annually via a Standalone OD policy without duplicating the 5-year TP cover.",
          "Important: Standalone Own-Damage bike insurance does NOT replace your mandatory Third-Party Liability policy. You must maintain an active TP policy concurrently to ride legally.",
        ],
      },
    ],
    features: [
      {
        title: "Ideal for Years 2–5 of New Bikes",
        description: "Keep your 5-year TP policy with the original insurer and choose any insurer for annual OD.",
        condition: "Requires active TP policy number and expiry date.",
      },
      {
        title: "NCB & Add-On Eligible",
        description: "Retain 20%–50% NCB and attach Zero Depreciation, RTI, or Roadside Assistance.",
        condition: "Pre-inspection required if OD policy has lapsed.",
      },
    ],
    coveredItems: [
      "Accidental collision and skid damage to your bike/scooter",
      "Theft, fire, lightning, flood, cyclone, and vandalism",
    ],
    excludedItems: [
      "Third-party injury, death, or property damage (covered by your separate 5-year TP policy)",
      "Riding without an active underlying Third-Party policy",
    ],
    comparison: {
      title: "Third-Party vs. Standalone OD vs. Comprehensive (Bikes)",
      headers: ["Aspect", "Third-Party Only", "Standalone OD", "Comprehensive"],
      rows: [
        ["Legal Alone?", "Yes", "No (needs active TP)", "Yes"],
        ["Own Bike Theft & Repair", "No", "Yes", "Yes"],
        ["Third-Party Liability", "Yes", "No", "Yes"],
      ],
    },
    premiumSections: [
      {
        id: "bike-od-pricing",
        title: "Calculating Standalone Bike OD Premium",
        paragraphs: [
          "Calculated from IDV × insurer OD rate minus NCB% plus selected add-ons and 18% GST.",
        ],
      },
    ],
    regulatoryFactIds: ["mva-s146", "gst-motor"],
    claimSteps: [
      { step: 1, title: "Intimate OD Insurer", detail: "Report own-bike damage or theft with active OD and TP policy details." },
      { step: 2, title: "Repair & Settle", detail: "Complete cashless or reimbursement repair minus ₹100 deductible." },
    ],
    documentGroups: [
      {
        category: "Required Details",
        items: ["Active 5-year TP Policy Number", "RC, Driving Licence, and previous OD policy"],
      },
    ],
    terminology: [
      { term: "Standalone OD", meaning: "Own-damage-only policy paired with an existing active Third-Party policy." },
    ],
    faqs: [
      { category: "Legal", question: "Does Standalone OD bike insurance satisfy traffic police checks?", answer: "Only when paired with your active Third-Party policy certificate. Standalone OD alone is not legally sufficient." },
    ],
    relatedLinks: [
      { title: "Third-Party Bike Insurance", description: "Mandatory 5-year/1-year liability cover.", to: "/insurance/bike/third-party" },
      { title: "Comprehensive Bike Insurance", description: "Combined TP + OD protection.", to: "/insurance/bike/comprehensive" },
      { title: "Bike Zero Depreciation", description: "Waive plastic/fibre depreciation on bike repairs.", to: "/insurance/bike/zero-depreciation" },
    ],
  },

  "zero-depreciation": {
    vehicleKind: "bike",
    canonicalPath: "/insurance/bike/zero-depreciation",
    seoTitle: "Zero Depreciation Bike Insurance: Fairings, Panels & Limits | AutoInsure AI",
    seoDescription:
      "Learn how Zero Depreciation works for motorcycles and scooters, depreciation deductions on plastic/fibre parts, deductibles, and illustrative claim savings.",
    breadcrumbs: [
      { label: "Home", to: "/" },
      { label: "Bike Insurance", to: "/insurance/bike" },
      { label: "Zero Depreciation Bike Insurance", to: "/insurance/bike/zero-depreciation" },
    ],
    badge: "Two-Wheeler OD Add-On",
    title: "Zero Depreciation Two-Wheeler Insurance",
    subtitle:
      "An add-on to Comprehensive or Standalone OD bike policies that waives standard depreciation on replaced plastic fairings, metal panels, and fibre parts.",
    calculatorMode: "zero-dep",
    calculatorTitle: "Two-Wheeler Zero Dep Illustrative Claim Calculator",
    overviewSections: [
      {
        id: "bike-zerodep-overview",
        title: "Why Zero Depreciation Matters for Motorcycles & Scooters",
        paragraphs: [
          "Modern scooters, sportbikes, and electric two-wheelers rely heavily on painted ABS plastic fairings, LED headlamp assemblies, and digital clusters — components that attract up to 50% standard depreciation under a regular policy.",
          "Attaching Zero Depreciation to your Comprehensive or Standalone OD policy waives part depreciation on approved repairs. Note that Zero Depreciation is an add-on (not a standalone policy) and does not eliminate the ₹100 compulsory deductible or cover consumables/normal wear.",
        ],
      },
    ],
    features: [
      {
        title: "Protects Plastic & Fibre Fairings",
        description: "Waives 50% plastic/rubber and 30% fibre depreciation on approved replacements.",
        condition: "Available as an add-on to eligible Comprehensive/OD policies (typically ≤5 years old).",
      },
    ],
    coveredItems: [
      "Full approved replacement cost of plastic, metal, rubber, and glass bike parts (minus ₹100 deductible)",
    ],
    excludedItems: [
      "₹100 compulsory deductible",
      "Engine oil, coolants, normal tyre wear, and mechanical breakdown",
      "Total loss / theft (settled at IDV, or RTI if held)",
    ],
    comparison: {
      title: "Standard Bike Comprehensive vs. Zero Depreciation",
      headers: ["Component", "Standard Comprehensive", "With Zero Dep Add-On"],
      rows: [
        ["ABS Plastic Fairings / Panels", "50% borne by owner", "0% depreciation"],
        ["Compulsory Deductible", "₹100 paid by owner", "₹100 still paid by owner"],
        ["Standalone Purchase?", "Yes", "No (Add-on to OD/Comp only)"],
      ],
    },
    premiumSections: [
      {
        id: "bike-zerodep-math",
        title: "Illustrative Two-Wheeler Claim Comparison",
        paragraphs: [
          "On an ₹18,000 approved scooter repair involving ₹10,000 in plastic body panels (50% depreciation = ₹5,000) plus ₹100 compulsory deductible, a standard policy pays ₹12,900 while Zero Depreciation pays ₹17,900.",
        ],
      },
    ],
    regulatoryFactIds: ["mva-s146", "gst-motor"],
    claimSteps: [
      { step: 1, title: "Intimate Claim", detail: "Report accident to your Comprehensive/OD insurer." },
      { step: 2, title: "Verify Zero Dep & Settle", detail: "Surveyor waives part depreciation; pay ₹100 deductible at pickup." },
    ],
    documentGroups: [
      {
        category: "Claim Checklist",
        items: ["Policy showing Zero Dep add-on", "RC, Driving Licence, and workshop invoice"],
      },
    ],
    terminology: [
      { term: "Depreciation Waiver", meaning: "Add-on benefit eliminating age/material deductions on replaced repair parts." },
    ],
    faqs: [
      { category: "Scope", question: "Does Zero Dep cover bike engine oil or tyres?", answer: "No. Routine consumables and normal tyre wear are excluded unless covered by dedicated consumables/tyre clauses." },
    ],
    relatedLinks: [
      { title: "Comprehensive Bike Insurance", description: "Base two-wheeler package policy.", to: "/insurance/bike/comprehensive" },
      { title: "Car Zero Depreciation", description: "How Zero Dep works for private cars.", to: "/insurance/car/zero-depreciation" },
    ],
  },
};
