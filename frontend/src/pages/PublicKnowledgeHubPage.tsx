import { PublicHeader } from "@/components/PublicHeader";
import { usePageMeta } from "@/lib/seo";

type TopicKey = "hub" | "car" | "bike" | "glossary" | "comparison";

const TOPIC_META: Record<
  TopicKey,
  {
    title: string;
    description: string;
    canonicalPath: string;
    heading: string;
    intro: string;
    sections: { heading: string; body: string }[];
    faqs: { q: string; a: string }[];
  }
> = {
  hub: {
    title: "Insurance Knowledge Hub — AutoInsure AI",
    description:
      "Explore plain-language guides on Indian car insurance, two-wheeler insurance, policy comparison, claims workflows, and motor insurance terminology.",
    canonicalPath: "/knowledge-hub",
    heading: "Motor Insurance Knowledge Hub",
    intro:
      "Clear, transparent guidance to help Indian vehicle owners understand coverage, deductibles, claims, and renewals before buying or renewing a policy.",
    sections: [
      {
        heading: "Car & Two-Wheeler Coverage Basics",
        body: "Under India's Motor Vehicles Act, third-party liability insurance is mandatory for all vehicles on public roads. Comprehensive own-damage policies additionally cover accidental damage, theft, fire, and natural calamities.",
      },
      {
        heading: "Claims & Cashless Garage Network",
        body: "When an incident occurs, policyholders can file a claim digitally, upload inspection photos, and choose a verified cashless repair garage for direct insurer settlement minus applicable deductibles.",
      },
    ],
    faqs: [
      {
        q: "What is Insured Declared Value (IDV)?",
        a: "IDV is the maximum sum insured fixed by the insurer for your vehicle in case of total loss or theft, based on manufacturer listed selling price minus age-based depreciation.",
      },
      {
        q: "How does No Claim Bonus (NCB) work?",
        a: "NCB is a renewal discount earned on the own-damage premium for every claim-free policy year, starting at 20% and scaling up to 50% over five consecutive claim-free years.",
      },
    ],
  },
  car: {
    title: "Car Insurance Guide (IDV, Add-ons & Claims) — AutoInsure AI",
    description:
      "Learn how private car insurance works in India, including third-party liability, comprehensive own-damage cover, Zero Depreciation, and Return to Invoice add-ons.",
    canonicalPath: "/car-insurance",
    heading: "Private Car Insurance Guide",
    intro:
      "Understand how IDV, compulsory deductibles, and key add-ons protect your car against road accidents, theft, and weather damage.",
    sections: [
      {
        heading: "Third-Party vs Comprehensive Car Insurance",
        body: "Third-party cover pays for injury or property damage caused to others. Comprehensive cover adds protection for your own car's repair or replacement.",
      },
      {
        heading: "Popular Car Insurance Add-ons",
        body: "Common add-ons include Zero Depreciation (Bumper-to-Bumper), Engine & Gearbox Protection, Return to Invoice (RTI), and 24x7 Roadside Assistance.",
      },
    ],
    faqs: [
      {
        q: "Does Zero Depreciation cover 100% of repair bills?",
        a: "Zero Depreciation waives standard depreciation deductions on replaced rubber, plastic, and metal parts during approved claims, though compulsory deductibles still apply.",
      },
    ],
  },
  bike: {
    title: "Bike & Two-Wheeler Insurance Guide — AutoInsure AI",
    description:
      "Understand two-wheeler insurance requirements in India, multi-year third-party policies, own-damage protection, and pillion rider cover.",
    canonicalPath: "/bike-insurance",
    heading: "Two-Wheeler & Bike Insurance Guide",
    intro:
      "Keep your scooter or motorcycle legally compliant and financially protected against accidents, theft, and third-party liabilities.",
    sections: [
      {
        heading: "Mandatory Two-Wheeler Coverage",
        body: "Every registered two-wheeler requires valid third-party liability insurance. New two-wheelers carry a mandatory 5-year third-party cover at purchase.",
      },
      {
        heading: "Own-Damage & Personal Accident Cover",
        body: "Own-damage policies cover theft and accidental repairs for your bike, while Personal Accident (PA) cover protects the owner-driver.",
      },
    ],
    faqs: [
      {
        q: "Can I renew an expired bike insurance policy online?",
        a: "Yes. Expired policies typically require a quick digital self-inspection before the insurer activates renewed own-damage coverage.",
      },
    ],
  },
  comparison: {
    title: "Motor Policy Comparison Checklist — AutoInsure AI",
    description:
      "Compare motor insurance policies objectively by IDV, deductible structure, cashless garage coverage, NCB retention, and add-on inclusions.",
    canonicalPath: "/policy-comparison",
    heading: "How to Compare Motor Insurance Policies",
    intro:
      "Evaluating quotes on more than just the headline premium helps avoid surprises during a claim.",
    sections: [
      {
        heading: "Check IDV & Deductibles Together",
        body: "A lower premium often reflects a lower IDV or higher voluntary deductible. Always compare quotes at matching IDV and deductible amounts.",
      },
      {
        heading: "Verify Cashless Garage Proximity",
        body: "Check whether authorized service centres and multi-brand workshops near your city offer cashless claim settlement.",
      },
    ],
    faqs: [
      {
        q: "Should I pick the lowest premium quote?",
        a: "Not necessarily. Compare IDV, zero-depreciation eligibility, voluntary deductible, and claim settlement terms alongside price.",
      },
    ],
  },
  glossary: {
    title: "Motor Insurance Glossary (IDV, NCB, Deductibles) — AutoInsure AI",
    description:
      "Plain-English definitions of essential Indian motor insurance terms including IDV, NCB, Compulsory Deductible, Zero Depreciation, and Cashless Claims.",
    canonicalPath: "/glossary",
    heading: "Motor Insurance Glossary",
    intro:
      "Quick, jargon-free definitions for terms you will see on motor policy schedules and claim forms.",
    sections: [
      {
        heading: "IDV (Insured Declared Value)",
        body: "The current market value assigned to your vehicle for insurance purposes and the maximum payout in a total loss or theft claim.",
      },
      {
        heading: "NCB (No Claim Bonus)",
        body: "A progressive discount on your own-damage renewal premium for each consecutive claim-free year.",
      },
      {
        heading: "Compulsory Deductible",
        body: "The fixed minimum amount you pay out of pocket on every own-damage claim as mandated by motor tariff rules.",
      },
    ],
    faqs: [
      {
        q: "Does NCB stay with the owner or the vehicle?",
        a: "NCB belongs to the policyholder, not the vehicle, and can be transferred when you buy a new vehicle.",
      },
    ],
  },
};

export function PublicKnowledgeHubPage({ topic }: { topic: TopicKey }) {
  const meta = TOPIC_META[topic];

  usePageMeta({
    title: meta.title,
    description: meta.description,
    canonicalPath: meta.canonicalPath,
    jsonLd: [
      {
        "@context": "https://schema.org",
        "@type": "WebSite",
        name: "AutoInsure AI",
        url: "https://autolnsure-al.vercel.app",
      },
      {
        "@context": "https://schema.org",
        "@type": "FAQPage",
        mainEntity: meta.faqs.map((item) => ({
          "@type": "Question",
          name: item.q,
          acceptedAnswer: {
            "@type": "Answer",
            text: item.a,
          },
        })),
      },
    ],
  });

  return (
    <div className="min-h-screen bg-background text-foreground">
      <PublicHeader />

      <main className="mx-auto max-w-5xl space-y-8 px-4 py-10">
        <section className="space-y-3">
          <h1 className="text-3xl font-bold tracking-tight">{meta.heading}</h1>
          <p className="max-w-3xl text-base text-muted-foreground">{meta.intro}</p>
        </section>

        <section className="grid gap-6 md:grid-cols-2">
          {meta.sections.map((sec) => (
            <article key={sec.heading} className="rounded-lg border bg-card p-6 shadow-sm">
              <h2 className="text-lg font-semibold">{sec.heading}</h2>
              <p className="mt-2 text-sm leading-relaxed text-muted-foreground">{sec.body}</p>
            </article>
          ))}
        </section>

        <section className="space-y-4">
          <h2 className="text-xl font-semibold">Frequently Asked Questions</h2>
          <div className="space-y-3">
            {meta.faqs.map((faq) => (
              <div key={faq.q} className="rounded-lg border bg-card p-5">
                <h3 className="text-base font-medium">{faq.q}</h3>
                <p className="mt-1.5 text-sm text-muted-foreground">{faq.a}</p>
              </div>
            ))}
          </div>
        </section>
      </main>
    </div>
  );
}
