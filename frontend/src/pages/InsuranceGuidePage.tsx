import { InsuranceGuideLayout } from "@/components/insurance/InsuranceGuideLayout";
import { BIKE_INSURANCE_GUIDES } from "@/data/insuranceBike";
import { CAR_INSURANCE_GUIDES } from "@/data/insuranceCar";

export function InsuranceGuidePage({
  vehicleKind,
  topic,
}: {
  vehicleKind: "car" | "bike";
  topic: "hub" | "third-party" | "comprehensive" | "own-damage" | "zero-depreciation";
}) {
  const data =
    vehicleKind === "car"
      ? CAR_INSURANCE_GUIDES[topic]
      : BIKE_INSURANCE_GUIDES[topic];

  return <InsuranceGuideLayout data={data} />;
}
