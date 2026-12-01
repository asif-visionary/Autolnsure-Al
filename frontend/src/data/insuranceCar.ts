import type { InsuranceGuideData } from "@/components/insurance/InsuranceGuideLayout";

export const CAR_INSURANCE_GUIDES: Record<
  "hub" | "third-party" | "comprehensive" | "own-damage" | "zero-depreciation",
  InsuranceGuideData
> = {
  hub: {
    vehicleKind: "car",
    canonicalPath: "/insurance/car",
    seoTitle: "Car Insurance in India: Types, Coverage, IDV, Premium & Claims | AutoInsure AI",
    seoDescription:
      "Complete guide to car insurance in India: Third-Party vs Comprehensive vs Standalone Own-Damage, Zero Depreciation add-ons, IDV, NCB, cashless garages, and claim steps.",
    breadcrumbs: [
      { label: "Home", to: "/" },
      { label: "Knowledge Hub", to: "/knowledge-hub" },
      { label: "Car Insurance", to: "/insurance/car" },
    ],
    badge: "Car Insurance Hub",
    title: "Car Insurance in India — Coverage, Premiums & Claims Guide",
    subtitle:
      "Understand how private car insurance protects you financially against road accidents, theft, natural calamities, and statutory third-party liabilities under Indian motor law.",
    calculatorMode: "car-comp",
    calculatorTitle: "Illustrative Car Comprehensive & IDV Estimator",
    overviewSections: [
      {
        id: "what-is-car-insurance",
        title: "What Is Car Insurance?",
        paragraphs: [
          "Car insurance (motor insurance for private four-wheelers) is a financial contract between a vehicle owner and an IRDAI-licensed insurer. In exchange for an annual or multi-year premium, the insurer absorbs defined financial losses arising from road accidents, theft, fire, natural calamities, or legal liabilities to third parties.",
          "Under Section 146 of the Motor Vehicles Act, 1988, every motor vehicle operating in a public place in India must carry at least an active Third-Party Liability policy. Beyond statutory compliance, Comprehensive and Standalone Own-Damage policies protect the owner's own capital invested in the car.",
        ],
      },
      {
        id: "types-of-policies",
        title: "Different Types of Car Insurance Policies",
        paragraphs: [
          "Indian car owners choose between three primary policy structures depending on vehicle age, loan status, and risk appetite:",
        ],
        bullets: [
          "Third-Party Liability Only: Covers bodily injury, death, and property damage caused by your car to another person or property. Mandatory by law; excludes damage to your own car.",
          "Comprehensive (Package) Policy: Combines mandatory Third-Party Liability with Own-Damage (OD) cover for accidents, theft, fire, floods, and vandalism, plus optional add-ons.",
          "Standalone Own-Damage (OD) Policy: Covers only damage/theft of your own car. Designed for owners who already hold an active 3-year or 1-year Third-Party policy.",
        ],
      },
      {
        id: "how-to-buy-renew",
        title: "How to Buy, Renew & Choose a Car Insurance Plan",
        paragraphs: [
          "For brand-new cars, regulations mandate a 3-year Third-Party cover at registration, paired with either a 1-year or 3-year Own-Damage cover. When renewing, compare matching Insured Declared Value (IDV), applicable deductibles, cashless garage density in your city, and add-on eligibility rather than headline price alone.",
          "Ensure you renew before policy expiry to preserve your accumulated No Claim Bonus (NCB) and avoid mandatory physical/video vehicle inspection for lapsed policies.",
        ],
      },
      {
        id: "cashless-garage-process",
        title: "Cashless Garage Network vs. Reimbursement Claims",
        paragraphs: [
          "In a cashless claim, you take your car to an insurer-empanelled network workshop. After surveyor inspection and approval, the insurer settles approved repair charges directly with the garage, leaving you to pay only compulsory/voluntary deductibles, applicable depreciation (if no Zero Dep add-on), and non-covered consumables.",
          "In a reimbursement claim at a non-network workshop, you pay the repair bill upfront and submit itemized invoices, payment receipts, and repair photos for post-repair settlement.",
        ],
      },
    ],
    features: [
      {
        title: "Statutory Third-Party Protection",
        description:
          "Shields the owner from open-ended court awards for third-party injury or fatality and statutory property damage claims.",
        condition: "Requires valid driving licence and active policy at the time of incident.",
      },
      {
        title: "Own-Damage & Theft Indemnity",
        description:
          "Covers accidental collision, fire, lightning, flood, cyclone, riot, and total loss/theft up to the declared IDV.",
        condition: "Available only in Comprehensive or Standalone Own-Damage policies.",
      },
      {
        title: "No Claim Bonus (NCB) Discount",
        description:
          "Rewards claim-free years with progressive 20% to 50% discounts on the Own-Damage portion of renewal premiums.",
        condition: "Applies only to Own-Damage premium; resets if an OD claim is paid (unless NCB Protect applies).",
      },
      {
        title: "Add-On Customization",
        description:
          "Enhance base coverage with Zero Depreciation, Engine Protection, Return to Invoice, Consumables, and Roadside Assistance.",
        condition: "Eligibility typically depends on vehicle age (often up to 5–7 years for Zero Dep).",
      },
      {
        title: "Compulsory Personal Accident (CPA)",
        description:
          "Provides ₹15 lakh owner-driver accidental death and permanent disability cover across India.",
        condition: "Waived if the individual owner already holds an active ₹15L+ standalone PA policy.",
      },
      {
        title: "Cashless Workshop Access",
        description:
          "Reduces upfront out-of-pocket repair burden through direct insurer-to-workshop claim settlement.",
        condition: "Subject to network availability and surveyor approval prior to repairs.",
      },
    ],
    coveredItems: [
      "Accidental collision damage, overturning, or external impact (Comprehensive / OD)",
      "Fire, explosion, self-ignition, and lightning damage",
      "Theft, burglary, and total loss up to Insured Declared Value (IDV)",
      "Natural calamities: flood, cyclone, earthquake, landslide, hailstorm",
      "Man-made events: riot, strike, malicious act, and transit damage",
      "Third-party bodily injury, death, and third-party property damage up to ₹7.5 lakh",
    ],
    excludedItems: [
      "Normal mechanical/electrical wear and tear or ageing breakdown",
      "Driving without a valid driving licence or under the influence of alcohol/intoxicants",
      "Consequential damage (e.g., driving through deep water after engine stalls without Engine Protect)",
      "Depreciation on rubber, plastic, nylon, glass, and metal parts (unless Zero Dep add-on is active)",
      "Commercial/hire-and-reward use on a private car policy",
      "War, nuclear perils, or driving outside the geographical boundary specified in the policy",
    ],
    comparison: {
      title: "Car Insurance Policy Types Compared",
      headers: ["Parameter", "Third-Party Only", "Standalone Own-Damage", "Comprehensive Package"],
      rows: [
        ["Legal Mandate (MV Act Sec 146)", "Satisfies mandate", "Does NOT satisfy alone", "Satisfies mandate"],
        ["Own Car Accident / Theft", "Not Covered", "Covered up to IDV", "Covered up to IDV"],
        ["Third-Party Injury / Property", "Covered", "Not Covered", "Covered"],
        ["Add-Ons (Zero Dep, Engine, RTI)", "Not Available", "Available", "Available"],
        ["No Claim Bonus (NCB) Eligible", "No", "Yes", "Yes (on OD part)"],
        ["Pricing Basis", "Fixed MoRTH/IRDAI CC slab", "Insurer OD rate × IDV", "TP slab + OD + Add-ons"],
      ],
    },
    premiumSections: [
      {
        id: "how-car-premium-calculated",
        title: "How Car Insurance Premium Is Calculated",
        paragraphs: [
          "A Comprehensive car insurance premium equals: (Third-Party Base Tariff) + (Net Own-Damage Premium after NCB & deductibles) + (Selected Add-ons + ₹750 CPA if applicable) + 18% GST.",
          "Key factors influencing the Own-Damage component include Insured Declared Value (IDV), vehicle make/model/fuel type, RTO registration city (Zone A metros vs Zone B rest of India), vehicle age, NCB %, and voluntary deductible choice.",
        ],
      },
      {
        id: "idv-explained",
        title: "Understanding Insured Declared Value (IDV)",
        paragraphs: [
          "IDV represents the maximum sum insured your insurer will pay if your car is stolen or declared a Constructive Total Loss (repair cost exceeding 75% of IDV). It is calculated from the manufacturer's listed ex-showroom price minus standard age-based depreciation (5% up to 6 months, 15% for 6m–1yr, 20% for 1–2yr, 30% for 2–3yr, 40% for 3–4yr, 50% for 4–5yr).",
        ],
      },
    ],
    regulatoryFactIds: ["mva-s146", "cpa-15l", "car-tp-slabs", "tppd-limit", "gst-motor"],
    claimSteps: [
      {
        step: 1,
        title: "Ensure Safety & Document Scene",
        detail: "Move passengers to safety, call emergency services if anyone is hurt, and photograph damage and registration plates.",
      },
      {
        step: 2,
        title: "Notify Insurer Immediately",
        detail: "Register claim intimation via insurer helpline/portal with policy number, date, time, and location of incident.",
      },
      {
        step: 3,
        title: "Surveyor Inspection & Estimate",
        detail: "Move the vehicle to a cashless garage or complete digital inspection so the surveyor can approve repair scope.",
      },
      {
        step: 4,
        title: "Repair, Deductible & Settlement",
        detail: "Pay compulsory deductible and non-covered items at delivery; insurer settles approved bill with the garage.",
      },
    ],
    documentGroups: [
      {
        category: "Purchase & Renewal Documents",
        items: [
          "Registration Certificate (RC) copy",
          "Previous policy copy (for renewal & NCB verification)",
          "KYC (PAN / Aadhaar / Address proof as per IRDAI KYC norms)",
          "Pre-inspection photos/video if renewing a lapsed policy",
        ],
      },
      {
        category: "Claim Documents",
        items: [
          "Duly filled Claim Form & active Policy Schedule",
          "Copy of Registration Certificate (RC) and Driver's valid Driving Licence",
          "FIR / Police Panchnama (mandatory for theft, third-party injury, or major accidents)",
          "Original repair estimate, itemized tax invoice, and payment receipt (for reimbursement)",
        ],
      },
    ],
    terminology: [
      { term: "IDV (Insured Declared Value)", meaning: "Current market value of the car used as maximum payout for theft or total loss." },
      { term: "NCB (No Claim Bonus)", meaning: "20%–50% renewal discount on Own-Damage premium for consecutive claim-free years." },
      { term: "Compulsory Deductible", meaning: "Fixed minimum share paid by the policyholder on every OD claim (₹1,000 for ≤1500cc; ₹2,000 for >1500cc)." },
      { term: "Voluntary Deductible", meaning: "Extra deductible chosen by the owner to lower OD premium in exchange for higher self-retention." },
      { term: "Constructive Total Loss (CTL)", meaning: "When approved repair cost exceeds 75% of the car's IDV." },
      { term: "MACT", meaning: "Motor Accident Claims Tribunal — judicial body adjudicating third-party injury/death compensation." },
    ],
    faqs: [
      {
        category: "General",
        question: "Is car insurance mandatory in India?",
        answer: "Yes. Under Section 146 of the Motor Vehicles Act, 1988, at least an active Third-Party Liability policy is legally mandatory before driving any car in a public place.",
      },
      {
        category: "Coverage",
        question: "Does car insurance cover damage to my own car in an accident?",
        answer: "Only Comprehensive and Standalone Own-Damage policies cover damage to your own car. Third-Party Liability policies cover only injuries or property damage caused to others.",
      },
      {
        category: "Renewal",
        question: "What happens if I miss my car insurance renewal date?",
        answer: "Driving with an expired policy is illegal and leaves you uninsured. If lapsed beyond 90 days, accumulated No Claim Bonus (NCB) is forfeited and insurers require a vehicle inspection before reactivation.",
      },
      {
        category: "Claims",
        question: "Will filing a minor claim affect my No Claim Bonus?",
        answer: "Yes, unless you hold an NCB Protection add-on, any settled Own-Damage claim resets your NCB to 0% at the next renewal.",
      },
    ],
    relatedLinks: [
      {
        title: "Third-Party Car Insurance",
        description: "Statutory coverage, MACT claims, CC slabs, and legal compliance.",
        to: "/insurance/car/third-party",
      },
      {
        title: "Comprehensive Car Insurance",
        description: "Full accident, theft, calamity protection plus 11 add-on covers.",
        to: "/insurance/car/comprehensive",
      },
      {
        title: "Zero Depreciation Insurance",
        description: "How depreciation deductions work and when Zero Dep saves claim money.",
        to: "/insurance/car/zero-depreciation",
      },
    ],
  },

  "third-party": {
    vehicleKind: "car",
    canonicalPath: "/insurance/car/third-party",
    seoTitle: "Third-Party Car Insurance: Coverage, MACT Claims, Slabs & FAQs | AutoInsure AI",
    seoDescription:
      "Detailed guide to Third-Party Car Insurance in India: statutory mandate, First/Second/Third Party roles, CC-based tariff slabs, MACT claim process, exclusions, and FAQs.",
    breadcrumbs: [
      { label: "Home", to: "/" },
      { label: "Car Insurance", to: "/insurance/car" },
      { label: "Third-Party Insurance", to: "/insurance/car/third-party" },
    ],
    badge: "Statutory Liability Cover",
    title: "Third-Party Car Insurance — Legal Mandate, Coverage & MACT Claims",
    subtitle:
      "Mandatory liability-only protection that indemnifies you against legal claims for third-party bodily injury, fatality, or property damage caused by your car.",
    calculatorMode: "car-tp",
    calculatorTitle: "Car Third-Party Base Premium Estimator",
    overviewSections: [
      {
        id: "what-is-tp",
        title: "What Is Third-Party Car Insurance & Who Are the Three Parties?",
        paragraphs: [
          "Third-Party (TP) car insurance — officially termed a 'Liability Only' policy — protects the vehicle owner against financial liability owed to external victims injured or harmed by the insured vehicle.",
          "In motor insurance law: the First Party is the policyholder/vehicle owner; the Second Party is the insurance company issuing the contract; and the Third Party is any external person (pedestrian, other driver, passenger, or property owner) affected by an accident involving the insured car.",
        ],
      },
      {
        id: "why-required",
        title: "Why Third-Party Insurance Is Legally Required",
        paragraphs: [
          "Section 146 of the Motor Vehicles Act, 1988 prohibits operating any motor vehicle in a public place without valid third-party insurance. Court-awarded compensation for fatal or disabling road accidents can reach tens of lakhs of rupees; statutory TP cover ensures accident victims receive compensation without forcing families into financial ruin.",
          "Driving without valid TP cover attracts statutory fines, potential imprisonment for repeat offences under Section 196, and personal out-of-pocket liability for any accident damages.",
        ],
      },
      {
        id: "petrol-diesel-ev",
        title: "Petrol/Diesel vs. Electric Car Third-Party Categories",
        paragraphs: [
          "For internal combustion (petrol, diesel, CNG) private cars, MoRTH/IRDAI classifies annual third-party base premiums strictly by engine cubic capacity (cc): up to 1000cc, 1001cc–1500cc, and above 1500cc. All licensed insurers charge the exact same notified base tariff for a given slab.",
          "For Electric Vehicles (EVs), tariffs are categorized by motor kilowatt (kW) capacity (e.g., ≤30 kW, 30–65 kW, >65 kW) and historically carry a statutory EV discount to promote clean mobility.",
        ],
      },
      {
        id: "mact-process",
        title: "Motor Accident Claims Tribunal (MACT) Process",
        paragraphs: [
          "Unlike Own-Damage claims settled directly between owner and insurer, third-party claims are adjudicated through a Motor Accident Claims Tribunal (MACT) under the Motor Vehicles Act. The claimant files a petition before the MACT having jurisdiction over the accident site, claimant residence, or defendant residence.",
          "The vehicle owner must immediately notify their insurer, submit the FIR, policy copy, RC, and driving licence, and cooperate in MACT proceedings so the insurer steps in to indemnify the court award.",
        ],
      },
    ],
    features: [
      {
        title: "Affordable Statutory Premium",
        description:
          "Base third-party premiums are uniform across all insurers and regulated by MoRTH/IRDAI notifications.",
        condition: "18% GST is added to the base tariff.",
      },
      {
        title: "Unlimited Bodily Injury / Death Cover",
        description:
          "No upper statutory cap on compensation awarded by MACT for third-party death or permanent injury.",
        condition: "Subject to MACT adjudication and valid driver/policy compliance.",
      },
      {
        title: "Third-Party Property Damage (TPPD)",
        description:
          "Covers damage to another person's vehicle, wall, shop, or public property up to ₹7.5 lakh.",
        condition: "Policyholders may optionally restrict TPPD to ₹6,000 in some tariffs, though ₹7.5 lakh is standard.",
      },
      {
        title: "Owner-Driver Personal Accident (CPA)",
        description:
          "₹15 lakh accidental death/disability cover for an individual registered owner-driver.",
        condition: "Requires valid driving licence; optional if covered by an existing ₹15L+ standalone PA policy.",
      },
    ],
    coveredItems: [
      "Third-party bodily injury and medical expenses awarded by MACT",
      "Third-party death compensation awarded to legal heirs",
      "Third-party vehicle or fixed property damage up to ₹7,50,000",
      "Compulsory Personal Accident cover of ₹15,00,000 for individual owner-driver (when opted)",
    ],
    excludedItems: [
      "Damage to your own car from accidents, collision, or overturning",
      "Theft of your own car or natural/man-made calamity damage to your vehicle",
      "Accidents while driving without a valid driving licence or under intoxication",
      "Contractual liability or consequential mechanical breakdown",
    ],
    comparison: {
      title: "Third-Party vs. Comprehensive Car Insurance",
      headers: ["Feature", "Third-Party Liability", "Comprehensive Package"],
      rows: [
        ["Legal Compliance (MV Act)", "Yes", "Yes"],
        ["Own Car Repair / Theft", "No", "Yes (up to IDV)"],
        ["Third-Party Injury / Death", "Yes (MACT award)", "Yes (MACT award)"],
        ["Third-Party Property Damage", "Up to ₹7.5 lakh", "Up to ₹7.5 lakh"],
        ["Add-on Covers (Zero Dep, RSA)", "No", "Yes"],
        ["IDV Selection", "Not Applicable", "Yes"],
      ],
    },
    premiumSections: [
      {
        id: "tp-factors",
        title: "Factors Affecting Third-Party Premium",
        paragraphs: [
          "Unlike Own-Damage policies, third-party premiums do NOT depend on your car's IDV, age, city, or claim history (NCB does not apply to TP). They depend solely on vehicle class (private car vs commercial), engine cubic capacity (cc) or EV motor power (kW), policy duration (1-year renewal vs mandatory 3-year new car policy), and whether ₹750 CPA is included.",
        ],
      },
    ],
    regulatoryFactIds: ["mva-s146", "car-tp-slabs", "tppd-limit", "cpa-15l", "gst-motor"],
    claimSteps: [
      {
        step: 1,
        title: "File Police FIR & Intimate Insurer",
        detail: "Lodge an FIR at the local police station and notify your insurer in writing immediately with incident details.",
      },
      {
        step: 2,
        title: "MACT Petition Filing",
        detail: "The injured third party (or legal heirs) files a compensation petition before the Motor Accident Claims Tribunal.",
      },
      {
        step: 3,
        title: "Submit Policy & Driver Proof",
        detail: "Provide valid policy certificate, RC, driving licence, and FIR/charge sheet to your insurer's legal team.",
      },
      {
        step: 4,
        title: "Tribunal Award & Settlement",
        detail: "Upon MACT order, the insurer directly compensates the claimant up to statutory/policy limits.",
      },
    ],
    documentGroups: [
      {
        category: "Required Third-Party Claim Documents",
        items: [
          "Copy of active Third-Party / Comprehensive Insurance Certificate",
          "Police FIR and Charge Sheet / Panchnama",
          "Registration Certificate (RC) and Driver's Driving Licence",
          "Medical/hospital bills, disability certificate, or death certificate (for injury/death claims)",
          "MACT Summons / Petition copy and Surveyor property damage assessment (for TPPD)",
        ],
      },
    ],
    terminology: [
      { term: "First / Second / Third Party", meaning: "Owner (First), Insurer (Second), and external victim/property owner (Third)." },
      { term: "MACT", meaning: "Motor Accident Claims Tribunal established under the Motor Vehicles Act for accident compensation." },
      { term: "TPPD", meaning: "Third-Party Property Damage — capped at ₹7.5 lakh under standard motor liability policies." },
    ],
    faqs: [
      { category: "Coverage", question: "What does third-party car insurance cover?", answer: "It covers legal liability for third-party bodily injury, death, and third-party property damage (up to ₹7.5 lakh) caused by your insured car." },
      { category: "Coverage", question: "Is own-vehicle damage included in third-party insurance?", answer: "No. Third-party insurance never pays for repairs to or theft of your own car." },
      { category: "Legal", question: "What are the legal requirements for third-party car insurance?", answer: "Section 146 of the Motor Vehicles Act, 1988 requires every car in a public place to hold valid third-party cover at all times." },
      { category: "Ownership", question: "What happens to third-party insurance when selling a vehicle?", answer: "Under Section 157 of the MV Act, the third-party certificate is deemed transferred with the vehicle, but you must apply to the insurer within 14 days of RC transfer to formally endorse the policy transfer." },
      { category: "Ownership", question: "Can I transfer my policy to the new buyer?", answer: "Yes. Submit the updated RC/Form 29-30 sale proof and buyer KYC to the insurer within 14 days so both TP and OD sections reflect the new owner." },
      { category: "Policy", question: "What if I accidentally have duplicate policies on the same car?", answer: "You cannot claim twice for the same loss. Contact one insurer with proof of the active policy to request cancellation/refund of the duplicate cover." },
      { category: "Comparison", question: "How is third-party different from comprehensive insurance?", answer: "Third-party covers only external victims/property; comprehensive covers both external third-party liability and damage/theft of your own car." },
      { category: "Duration", question: "What is the duration of a third-party car policy?", answer: "New private cars require a mandatory 3-year TP policy at initial purchase; subsequent renewals are typically 1 year." },
      { category: "Pricing", question: "How is third-party car insurance premium calculated?", answer: "It is fixed by MoRTH/IRDAI notifications based on engine cc (or kW for EVs), plus optional ₹750 CPA and 18% GST." },
      { category: "Pricing", question: "Is GST applicable on third-party car insurance?", answer: "Yes, 18% GST applies to the net third-party premium." },
      { category: "Claims", question: "How are accident and injury claims handled under TP?", answer: "Through a formal MACT petition supported by FIR, medical records, and insurer legal representation." },
      { category: "Claims", question: "What is the property-damage liability limit?", answer: "Standard third-party property damage liability is capped at ₹7.5 lakh per incident." },
      { category: "Personal Accident", question: "Does TP include owner-driver personal accident cover?", answer: "Yes, ₹15 lakh Compulsory Personal Accident (CPA) cover is required for individual owner-drivers unless they already hold a ₹15L+ standalone PA policy." },
      { category: "Claims", question: "What is the MACT process?", answer: "The claimant files a petition at the Motor Accident Claims Tribunal, which evaluates fault, medical/income loss, and orders the insurer to pay compensation." },
      { category: "Documents", question: "What documents are required for a third-party claim?", answer: "FIR, charge sheet, active policy copy, RC, valid driving licence, medical/repair bills, and MACT notice." },
    ],
    relatedLinks: [
      { title: "Car Insurance Hub", description: "Complete overview of Indian car insurance.", to: "/insurance/car" },
      { title: "Standalone Own-Damage", description: "Add own-car protection alongside an existing TP policy.", to: "/insurance/car/own-damage" },
      { title: "Comprehensive Car Insurance", description: "Combine TP and Own-Damage with add-on covers.", to: "/insurance/car/comprehensive" },
    ],
  },

  comprehensive: {
    vehicleKind: "car",
    canonicalPath: "/insurance/car/comprehensive",
    seoTitle: "Comprehensive Car Insurance: Full Coverage, 11 Add-ons & Claims | AutoInsure AI",
    seoDescription:
      "Complete guide to Comprehensive Car Insurance in India: accident, theft, fire, flood, third-party cover, IDV, deductibles, and all 11 add-on covers explained.",
    breadcrumbs: [
      { label: "Home", to: "/" },
      { label: "Car Insurance", to: "/insurance/car" },
      { label: "Comprehensive Insurance", to: "/insurance/car/comprehensive" },
    ],
    badge: "All-Round Protection",
    title: "Comprehensive Car Insurance — Own-Damage, Liability & Add-Ons",
    subtitle:
      "Combines mandatory Third-Party Liability with Own-Damage protection against collisions, theft, fire, floods, and customizable add-on covers.",
    calculatorMode: "car-comp",
    calculatorTitle: "Comprehensive Car Insurance Estimator",
    overviewSections: [
      {
        id: "what-is-comp",
        title: "What Is Comprehensive Car Insurance?",
        paragraphs: [
          "Comprehensive (Package) car insurance is the most complete motor policy structure available in India. It satisfies the statutory Third-Party Liability mandate under the Motor Vehicles Act while simultaneously protecting your own car against accidental collisions, theft, fire, natural disasters, and man-made perils.",
          "It also unlocks optional add-on riders — such as Zero Depreciation, Engine Protection, and Return to Invoice — that significantly reduce out-of-pocket expenses during repairs or total loss.",
        ],
      },
      {
        id: "idv-and-deductibles",
        title: "Why IDV, Deductibles & Comprehensive Coverage Matter",
        paragraphs: [
          "Your Insured Declared Value (IDV) caps your total-loss or theft payout. Choosing an artificially low IDV lowers your premium slightly but leaves you under-insured if your car is stolen or totalled.",
          "Every comprehensive policy carries a Compulsory Deductible (₹1,000 up to 1500cc; ₹2,000 above 1500cc) that you pay on each Own-Damage claim. You may optionally select a Voluntary Deductible for an OD discount, though it increases your out-of-pocket share at claim time.",
        ],
      },
    ],
    features: [
      {
        title: "Accident & Rollover Damage",
        description: "Covers collision repairs, external impact, and overturning at cashless or reimbursement garages.",
        condition: "Subject to deductibles and part depreciation unless Zero Dep is opted.",
      },
      {
        title: "Natural & Man-Made Calamities",
        description: "Protects against floods, cyclones, earthquakes, landslides, riots, strikes, and vandalism.",
        condition: "Consequential waterlogging engine damage requires the Engine Protection add-on.",
      },
      {
        title: "Fire, Explosion & Theft",
        description: "Covers fire/self-ignition damage and pays IDV in verified unrecovered theft or total loss.",
        condition: "Theft requires prompt police FIR and RTO intimation.",
      },
      {
        title: "Transit Damage Cover",
        description: "Covers damage while the vehicle is being transported by road, rail, inland waterway, or lift.",
        condition: "Applies within India as per standard Indian Motor Tariff package wording.",
      },
    ],
    coveredItems: [
      "Accidental collision, external impact, and overturning",
      "Fire, explosion, self-ignition, and lightning",
      "Flood, cyclone, storm, earthquake, rockslide, and hailstorm",
      "Riot, strike, malicious act, and terrorist act",
      "Theft and Constructive Total Loss up to IDV",
      "Transit by road, rail, inland waterway, lift, or elevator",
      "Third-party injury, death, and property damage (up to ₹7.5 lakh)",
      "Owner-driver CPA (₹15 lakh) when opted",
    ],
    excludedItems: [
      "Normal mechanical/electrical breakdown and routine servicing",
      "Driving under intoxication or without an effective driving licence",
      "Consequential engine damage after driving through waterlogged roads (unless Engine Protect is added)",
      "Tyre/tube punctures or cuts without concurrent accidental vehicle damage",
      "Loss outside India or during commercial/racing use",
    ],
    addons: [
      {
        name: "Zero Depreciation (Bumper-to-Bumper)",
        purpose: "Waives depreciation deductions on replaced metal, plastic, rubber, and glass parts.",
        coverage: "Pays full approved part replacement cost minus deductibles.",
        limitations: "Usually limited by vehicle age (e.g., ≤5–7 years) and claim count per year.",
        premiumImpact: "Moderate increase to OD premium; high savings on modern body/bumper repairs.",
      },
      {
        name: "Engine & Gearbox Protection",
        purpose: "Covers internal engine/gearbox damage caused by water ingression or oil leakage.",
        coverage: "Hydrostatic lock, connecting rod, crankshaft, and gearbox assembly repairs.",
        limitations: "Cranking the engine repeatedly in water may still face scrutiny; check wording.",
        premiumImpact: "Small OD add-on cost; vital in flood-prone cities.",
      },
      {
        name: "Return to Invoice (RTI)",
        purpose: "Bridges the gap between depreciated IDV and original on-road invoice price.",
        coverage: "Pays on-road price (including road tax & registration) on theft or total loss.",
        limitations: "Typically offered only for newer cars (first 2–3 years).",
        premiumImpact: "Moderate add-on cost; eliminates depreciation gap on total loss.",
      },
      {
        name: "Consumables Cover",
        purpose: "Covers small items excluded by standard policies during accidental repairs.",
        coverage: "Engine oil, coolant, brake fluid, nuts, bolts, washers, AC gas, and grease.",
        limitations: "Applies only alongside an admissible Own-Damage claim.",
        premiumImpact: "Low add-on cost; prevents surprise ₹3,000–₹8,000 workshop bills.",
      },
      {
        name: "NCB Protection",
        purpose: "Preserves your accumulated No Claim Bonus discount even after filing a claim.",
        coverage: "Protects NCB slab (typically up to 1–2 claims in a policy year).",
        limitations: "Usually available only if you already hold 20%+ NCB and renew with the same insurer.",
        premiumImpact: "Low-to-moderate cost; worthwhile at 35%–50% NCB.",
      },
      {
        name: "Key & Lock Replacement",
        purpose: "Covers high cost of replacing smart keys, transponders, and locksets.",
        coverage: "Replacement of lost/stolen/damaged keys and reprogrammed lock cylinders.",
        limitations: "Usually requires FIR/GD entry for stolen keys and has a per-claim cap.",
        premiumImpact: "Very low add-on cost; smart keys can cost ₹15,000+.",
      },
      {
        name: "Outstation Emergency Cover",
        purpose: "Helps with hotel/travel expenses if your car breaks down far from home.",
        coverage: "Allowance for emergency stay or alternate travel beyond a specified radius (e.g. 100 km).",
        limitations: "Subject to fixed daily/per-incident monetary caps.",
        premiumImpact: "Nominal add-on cost for frequent highway travellers.",
      },
      {
        name: "24x7 Roadside Assistance (RSA)",
        purpose: "On-spot breakdown and towing support anywhere within coverage area.",
        coverage: "Flatbed/wheel-lift towing, battery jumpstart, flat tyre help, emergency fuel.",
        limitations: "Free towing distance is capped (e.g., 25–50 km); extra km billed separately.",
        premiumImpact: "Low annual fee; AutoInsure AI also provides roadside request workflows.",
      },
      {
        name: "Passenger Personal Accident Cover",
        purpose: "Extends accidental death and disability cover to co-passengers.",
        coverage: "Fixed capital sum insured per seat (e.g., ₹1–₹2 lakh per passenger).",
        limitations: "Limited to the car's registered seating capacity.",
        premiumImpact: "Very low cost per seat.",
      },
      {
        name: "Electrical Accessories Cover",
        purpose: "Covers factory-non-standard electrical fittings declared on the policy.",
        coverage: "Aftermarket infotainment, dashcams, fog lamps, and audio amplifiers.",
        limitations: "Requires declared invoice value; undeclared accessories are excluded.",
        premiumImpact: "Calculated as a small percentage of declared accessory value.",
      },
      {
        name: "Non-Electrical Accessories Cover",
        purpose: "Covers non-electrical aftermarket fittings attached to the vehicle.",
        coverage: "Alloy wheels, seat covers, roof carriers, CNG/LPG kits (with RC endorsement).",
        limitations: "CNG/LPG kits must be endorsed on the RC.",
        premiumImpact: "Calculated on declared accessory value.",
      },
    ],
    comparison: {
      title: "Comprehensive vs. Third-Party Car Insurance",
      headers: ["Parameter", "Comprehensive Package", "Third-Party Only"],
      rows: [
        ["Own-Car Accident & Theft", "Covered up to IDV", "Not Covered"],
        ["Natural & Man-Made Disasters", "Covered", "Not Covered"],
        ["Third-Party Liability", "Covered", "Covered"],
        ["11 Optional Add-on Covers", "Available", "Not Available"],
        ["NCB Eligibility", "20%–50% on OD", "Not Applicable"],
      ],
    },
    premiumSections: [
      {
        id: "comp-premium",
        title: "How Comprehensive Car Insurance Premium Is Calculated",
        paragraphs: [
          "Comprehensive premium combines the regulated Third-Party base slab with an insurer-priced Own-Damage component (IDV × OD rate − NCB% − Voluntary Deductible discount) plus selected add-on premiums, ₹750 CPA (if applicable), and 18% GST.",
        ],
      },
    ],
    regulatoryFactIds: ["mva-s146", "car-tp-slabs", "cpa-15l", "tppd-limit", "gst-motor"],
    claimSteps: [
      { step: 1, title: "Intimate Claim", detail: "Report the accident or theft promptly with policy number and photos." },
      { step: 2, title: "Inspection", detail: "Complete digital or surveyor inspection at a cashless garage." },
      { step: 3, title: "Approval & Repair", detail: "Insurer issues repair authorization; garage completes bodywork/parts replacement." },
      { step: 4, title: "Settlement", detail: "Pay deductibles/depreciation; insurer settles cashless bill or reimburses bank account." },
    ],
    documentGroups: [
      {
        category: "Cashless & Reimbursement Documents",
        items: [
          "Policy schedule, RC copy, and valid Driving Licence",
          "Signed Claim Form and KYC verification",
          "Police FIR (mandatory for theft, third-party injury, or major crash)",
          "Original repair invoice and payment receipt (for reimbursement claims)",
        ],
      },
    ],
    terminology: [
      { term: "Cashless Claim", meaning: "Insurer settles approved repair costs directly with a network workshop." },
      { term: "Reimbursement Claim", meaning: "Owner pays the non-network garage and claims approved costs afterwards." },
      { term: "Hydrostatic Lock", meaning: "Engine damage caused by water entering cylinders — covered only with Engine Protection." },
    ],
    faqs: [
      { category: "Coverage", question: "Does comprehensive car insurance cover theft?", answer: "Yes, verified unrecovered theft is covered up to the policy's IDV (or invoice value if Return to Invoice is active)." },
      { category: "Add-ons", question: "Is Zero Depreciation included automatically in comprehensive insurance?", answer: "No. Standard comprehensive policies deduct part depreciation; Zero Depreciation must be selected as an optional add-on." },
      { category: "Claims", question: "Can I use any garage for a comprehensive claim?", answer: "Yes, though cashless settlement is only available at insurer-network garages; non-network garages require reimbursement." },
    ],
    relatedLinks: [
      { title: "Zero Depreciation Cover", description: "See how Zero Dep eliminates part depreciation deductions.", to: "/insurance/car/zero-depreciation" },
      { title: "Standalone Own-Damage", description: "Buy OD cover separately if you already hold a 3-year TP policy.", to: "/insurance/car/own-damage" },
      { title: "Car Insurance Hub", description: "Compare all car insurance plans.", to: "/insurance/car" },
    ],
  },

  "own-damage": {
    vehicleKind: "car",
    canonicalPath: "/insurance/car/own-damage",
    seoTitle: "Standalone Own-Damage Car Insurance: Coverage, Eligibility & FAQs | AutoInsure AI",
    seoDescription:
      "Learn how Standalone Own-Damage (OD) car insurance works alongside an active Third-Party policy, who should buy it, coverage, add-ons, NCB, and claims.",
    breadcrumbs: [
      { label: "Home", to: "/" },
      { label: "Car Insurance", to: "/insurance/car" },
      { label: "Own-Damage Insurance", to: "/insurance/car/own-damage" },
    ],
    badge: "Own-Vehicle Protection",
    title: "Standalone Own-Damage (OD) Car Insurance",
    subtitle:
      "Protects your own car against accidents, theft, fire, and calamities when you already hold an active multi-year Third-Party Liability policy.",
    calculatorMode: "car-od",
    calculatorTitle: "Standalone Car Own-Damage Premium Estimator",
    overviewSections: [
      {
        id: "what-is-od",
        title: "What Is Standalone Own-Damage Insurance?",
        paragraphs: [
          "Standalone Own-Damage (OD) insurance covers physical damage to or theft of your own car, without bundling the Third-Party Liability section. It was introduced after IRDAI mandated 3-year Third-Party policies for new private cars while allowing owners to renew Own-Damage cover annually with any insurer.",
          "Important: Standalone Own-Damage insurance does NOT replace the legally required Third-Party Liability cover. You must always hold a valid active Third-Party policy concurrently to drive legally on Indian roads.",
        ],
      },
      {
        id: "who-should-buy",
        title: "Who Should Consider Standalone Own-Damage Cover?",
        paragraphs: [
          "Standalone OD is ideal for new car owners entering Year 2 or Year 3 of their mandatory 3-year Third-Party policy, owners who want to switch insurers for better cashless garages or add-ons without cancelling their existing TP cover, and owners of high-value cars seeking tailored OD add-ons.",
        ],
      },
    ],
    features: [
      {
        title: "Insurer Flexibility",
        description: "Choose a different insurer for Own-Damage while keeping your existing multi-year TP policy intact.",
        condition: "Requires providing your active Third-Party policy number and insurer details.",
      },
      {
        title: "Full Add-On Compatibility",
        description: "Pair with Zero Depreciation, Engine Protect, Return to Invoice, and Roadside Assistance.",
        condition: "Same age and underwriting eligibility applies.",
      },
      {
        title: "No Claim Bonus (NCB)",
        description: "Earn and transfer 20%–50% NCB discounts on your OD premium.",
        condition: "Verified via previous OD policy copy.",
      },
    ],
    coveredItems: [
      "Accidental collision, overturning, and external impact to your car",
      "Fire, explosion, self-ignition, and lightning",
      "Natural calamities (flood, cyclone, earthquake, landslide)",
      "Man-made events (riots, strikes, vandalism)",
      "Theft and Constructive Total Loss up to IDV",
    ],
    excludedItems: [
      "Third-party bodily injury, death, or third-party property damage (covered by your separate TP policy)",
      "Driving without an active underlying Third-Party policy",
      "Normal mechanical/electrical wear and tear",
      "Driving without a valid licence or under intoxication",
    ],
    comparison: {
      title: "Third-Party vs. Standalone Own-Damage vs. Comprehensive",
      headers: ["Aspect", "Third-Party Only", "Standalone Own-Damage", "Comprehensive"],
      rows: [
        ["Legal Compliance Alone", "Yes", "No (requires active TP)", "Yes"],
        ["Own-Car Damage / Theft", "No", "Yes", "Yes"],
        ["Third-Party Liability", "Yes", "No", "Yes"],
        ["Add-ons & NCB", "No", "Yes", "Yes"],
      ],
    },
    premiumSections: [
      {
        id: "od-premium",
        title: "How Own-Damage Premium Is Calculated & Reduced",
        paragraphs: [
          "OD premium depends on IDV, RTO zone, vehicle make/model/age, NCB %, and add-ons. You can lower OD premium legitimately by accumulating NCB, installing ARAI-approved anti-theft devices, or opting for a modest voluntary deductible.",
        ],
      },
    ],
    regulatoryFactIds: ["mva-s146", "gst-motor"],
    claimSteps: [
      { step: 1, title: "Intimate OD Insurer", detail: "Report own-car damage to your Standalone OD insurer (or TP insurer if third-party is involved)." },
      { step: 2, title: "Surveyor Inspection", detail: "Inspect the car at a network cashless garage or via digital upload." },
      { step: 3, title: "Cashless / Reimbursement", detail: "Approve estimate and settle deductibles upon repair completion." },
    ],
    documentGroups: [
      {
        category: "Required for Purchase & Claims",
        items: [
          "Active Third-Party Policy Number & Expiry Date",
          "RC copy, previous OD policy (for NCB), and valid Driving Licence",
          "Pre-inspection video if there was a break in OD coverage",
        ],
      },
    ],
    terminology: [
      { term: "Underlying TP Policy", meaning: "The active 3-year or 1-year Third-Party policy required before buying Standalone OD." },
      { term: "NCB Retention", meaning: "No Claim Bonus earned strictly on the Own-Damage portion of motor insurance." },
    ],
    faqs: [
      { category: "Legal", question: "Can I drive legally with only a Standalone Own-Damage policy?", answer: "No. Standalone OD only covers your own car and does not satisfy Section 146 of the Motor Vehicles Act. You must hold an active Third-Party policy concurrently." },
      { category: "Purchase", question: "Can my OD insurer differ from my TP insurer?", answer: "Yes. You can purchase Standalone OD from a different insurer by providing your active TP policy details." },
    ],
    relatedLinks: [
      { title: "Third-Party Car Insurance", description: "Mandatory liability policy required alongside Standalone OD.", to: "/insurance/car/third-party" },
      { title: "Comprehensive Car Insurance", description: "Single combined policy for both TP and OD.", to: "/insurance/car/comprehensive" },
      { title: "Zero Depreciation", description: "Maximize OD claim payouts on new and mid-age cars.", to: "/insurance/car/zero-depreciation" },
    ],
  },

  "zero-depreciation": {
    vehicleKind: "car",
    canonicalPath: "/insurance/car/zero-depreciation",
    seoTitle: "Zero Depreciation Car Insurance: How It Works, Limits & Claim Math | AutoInsure AI",
    seoDescription:
      "Understand Zero Depreciation (Bumper-to-Bumper) car insurance add-on: standard depreciation rates, illustrative claim calculation, age limits, deductibles, and exclusions.",
    breadcrumbs: [
      { label: "Home", to: "/" },
      { label: "Car Insurance", to: "/insurance/car" },
      { label: "Zero Depreciation", to: "/insurance/car/zero-depreciation" },
    ],
    badge: "Popular OD Add-On",
    title: "Zero Depreciation (Bumper-to-Bumper) Car Insurance",
    subtitle:
      "An add-on to Comprehensive or Own-Damage policies that waives standard part depreciation deductions during approved repair claims.",
    calculatorMode: "zero-dep",
    calculatorTitle: "Zero Depreciation Illustrative Claim Savings Calculator",
    overviewSections: [
      {
        id: "what-is-zerodep",
        title: "What Is Zero Depreciation & How Does Motor Depreciation Work?",
        paragraphs: [
          "Under a standard Comprehensive or Own-Damage car policy, insurers deduct statutory depreciation on replaced parts based on part material and vehicle age — commonly 50% on rubber, nylon, and plastic parts (bumpers, headlamps, trims), 30% on fibreglass, and 0%–50% on metal parts depending on age.",
          "Zero Depreciation is an optional add-on (not a standalone policy) that waives these part-depreciation deductions on approved partial-loss repairs. Important: Zero Depreciation does not promise zero out-of-pocket expenses or unlimited compensation — compulsory deductibles, non-covered consumables, and policy claim-count caps still apply.",
        ],
      },
      {
        id: "eligibility-and-ctl",
        title: "Vehicle Age Eligibility & Total Loss Treatment",
        paragraphs: [
          "Most insurers offer Zero Depreciation for private cars up to 5 years old (some up to 7 years). In a theft or Constructive Total Loss claim, settlement is governed by IDV (or Return to Invoice if held), not by Zero Depreciation, because Zero Dep applies to partial repair part replacements.",
          "Tyres, tubes, and batteries are typically subject to 50% depreciation unless explicitly damaged in an accident and covered by specific tyre/consumable riders.",
        ],
      },
    ],
    features: [
      {
        title: "Higher Partial-Claim Payout",
        description: "Eliminates the 30%–50% depreciation cut on plastic bumpers, panels, and headlamps.",
        condition: "Applies only to approved Own-Damage repair claims.",
      },
      {
        title: "Ideal for New & Luxury Cars",
        description: "Modern cars use expensive sensors, LED headlamps, and composite bumpers that attract 50% standard depreciation.",
        condition: "Must be attached to an active Comprehensive or Standalone OD policy.",
      },
    ],
    coveredItems: [
      "100% approved replacement cost of metal, plastic, nylon, rubber, and glass parts (minus deductibles)",
      "Applicable across cashless and reimbursement OD claims within annual limit",
    ],
    excludedItems: [
      "Compulsory and voluntary deductibles",
      "Consumables (oils, coolants, nuts, bolts) unless Consumables Cover is also held",
      "Normal wear and tear, mechanical breakdown, and uninsured perils",
      "Tyres/batteries unless damaged in an accident (check insurer sub-limits)",
    ],
    comparison: {
      title: "Standard Comprehensive vs. Zero Depreciation Add-On",
      headers: ["Claim Component", "Standard Comprehensive", "With Zero Depreciation Add-On"],
      rows: [
        ["Plastic / Rubber Parts (e.g. Bumper)", "50% deducted by owner", "0% depreciation deducted"],
        ["Fibreglass Parts", "30% deducted by owner", "0% depreciation deducted"],
        ["Metal Parts (Age-dependent)", "5%–50% deducted", "0% depreciation deducted"],
        ["Compulsory Deductible", "Paid by owner", "Still paid by owner"],
        ["Standalone Purchase Allowed?", "Yes (Package)", "No (Add-on to OD/Comp only)"],
      ],
    },
    premiumSections: [
      {
        id: "zerodep-math",
        title: "Illustrative Claim Calculation Example",
        paragraphs: [
          "Suppose an approved accident repair bill is ₹60,000, comprising ₹30,000 in plastic/rubber parts (50% depreciation = ₹15,000) and ₹30,000 in metal/labour (say ₹3,000 metal depreciation), plus a ₹1,000 compulsory deductible. Under a standard policy, the insurer pays ₹60,000 − ₹18,000 − ₹1,000 = ₹41,000. With Zero Depreciation, the insurer pays ₹60,000 − ₹1,000 = ₹59,000.",
        ],
      },
    ],
    regulatoryFactIds: ["mva-s146", "gst-motor"],
    claimSteps: [
      { step: 1, title: "File OD Claim", detail: "Intimate your Comprehensive/OD insurer immediately after an accident." },
      { step: 2, title: "Verify Add-on & Deductible", detail: "Surveyor approves part replacements without applying part depreciation." },
      { step: 3, title: "Pay Deductible Only", detail: "Pay compulsory deductible and non-covered consumables at garage delivery." },
    ],
    documentGroups: [
      {
        category: "Standard Claim Checklist",
        items: ["Active Policy showing Zero Dep endorsement", "RC, Driving Licence, Claim Form, and repair invoice"],
      },
    ],
    terminology: [
      { term: "Zero Depreciation", meaning: "Add-on waiving age/material depreciation on replaced vehicle parts during OD repairs." },
      { term: "Total Loss", meaning: "Stolen or irreparably damaged vehicle settled at IDV rather than part replacement." },
    ],
    faqs: [
      { category: "Scope", question: "Does Zero Depreciation mean I pay ₹0 at the garage?", answer: "No. You still pay the compulsory deductible (₹1,000/₹2,000), any voluntary deductible, and consumables (unless Consumables Cover is also held)." },
      { category: "Eligibility", question: "Can I buy Zero Depreciation on its own without a base policy?", answer: "No. It is an add-on that can only be attached to an eligible Comprehensive or Standalone Own-Damage policy." },
    ],
    relatedLinks: [
      { title: "Comprehensive Car Insurance", description: "Base policy plus 11 add-on covers.", to: "/insurance/car/comprehensive" },
      { title: "Standalone Own-Damage", description: "Pair Zero Dep with Standalone OD.", to: "/insurance/car/own-damage" },
      { title: "Bike Zero Depreciation", description: "How Zero Dep works for two-wheelers.", to: "/insurance/bike/zero-depreciation" },
    ],
  },
};
