import { useMemo, useState } from "react";
import { Calculator, Info } from "lucide-react";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

export type CalculatorMode =
  | "car-tp"
  | "car-od"
  | "car-comp"
  | "bike-tp"
  | "bike-od"
  | "idv"
  | "zero-dep";

const DEPRECIATION_BY_AGE: Record<number, number> = {
  0: 0.05,
  1: 0.15,
  2: 0.2,
  3: 0.3,
  4: 0.4,
  5: 0.5,
};

function formatInr(amount: number): string {
  return `₹${Math.round(amount).toLocaleString("en-IN")}`;
}

export function InsuranceCalculator({
  mode,
  title,
}: {
  mode: CalculatorMode;
  title?: string;
}) {
  const isBike = mode.startsWith("bike");
  const [exShowroom, setExShowroom] = useState<string>(isBike ? "115000" : "950000");
  const [vehicleAgeYears, setVehicleAgeYears] = useState<string>("2");
  const [ccSlab, setCcSlab] = useState<string>(isBike ? "150" : "1200");
  const [ncbPercent, setNcbPercent] = useState<string>("20");
  const [includeCpa, setIncludeCpa] = useState<boolean>(true);
  const [includeZeroDep, setIncludeZeroDep] = useState<boolean>(mode === "zero-dep");
  const [repairBill, setRepairBill] = useState<string>(isBike ? "18000" : "65000");

  const result = useMemo(() => {
    const price = Number(exShowroom);
    const age = Number(vehicleAgeYears);
    const cc = Number(ccSlab);
    const ncb = Number(ncbPercent);
    const claimBill = Number(repairBill);

    if (!Number.isFinite(price) || price <= 0 || price > 100_000_000) {
      return { error: "Enter a valid ex-showroom price greater than ₹0." };
    }
    if (!Number.isFinite(age) || age < 0 || age > 20) {
      return { error: "Enter vehicle age between 0 and 20 years." };
    }
    if (!Number.isFinite(ncb) || ncb < 0 || ncb > 50) {
      return { error: "Select a valid NCB percentage between 0% and 50%." };
    }

    const depRate = DEPRECIATION_BY_AGE[Math.min(Math.floor(age), 5)] ?? 0.5;
    const estimatedIdv = Math.round(price * (1 - depRate));

    const tpBase = isBike
      ? cc <= 75
        ? 538
        : cc <= 150
          ? 714
          : cc <= 350
            ? 1366
            : 2804
      : cc <= 1000
        ? 2094
        : cc <= 1500
          ? 3416
          : 7897;

    const odBaseRate = isBike ? 0.0175 : 0.022;
    const grossOd = Math.round(estimatedIdv * odBaseRate);
    const ncbDiscount = Math.round(grossOd * (ncb / 100));
    const netOd = Math.max(0, grossOd - ncbDiscount);
    const zeroDepAddon = includeZeroDep ? Math.round(estimatedIdv * 0.0045) : 0;
    const cpaCharge = includeCpa ? 750 : 0;

    let subtotal = 0;
    const lines: { label: string; value: string }[] = [];

    if (mode === "idv") {
      lines.push(
        { label: "Ex-Showroom Price", value: formatInr(price) },
        { label: `Standard Age Depreciation (${Math.round(depRate * 100)}%)`, value: `-${formatInr(price * depRate)}` },
        { label: "Illustrative IDV", value: formatInr(estimatedIdv) }
      );
      return { error: null, lines, totalLabel: "Estimated IDV", totalValue: formatInr(estimatedIdv) };
    }

    if (mode === "zero-dep") {
      const validBill = Number.isFinite(claimBill) && claimBill > 0 ? claimBill : 50000;
      const partsDepDeduction = Math.round(validBill * 0.3);
      const compulsoryDeductible = isBike ? 100 : cc > 1500 ? 2000 : 1000;
      const standardPayout = Math.max(0, validBill - partsDepDeduction - compulsoryDeductible);
      const zeroDepPayout = Math.max(0, validBill - compulsoryDeductible);
      lines.push(
        { label: "Illustrative Approved Repair Bill", value: formatInr(validBill) },
        { label: "Typical Plastic/Metal Parts Depreciation (30% avg)", value: `-${formatInr(partsDepDeduction)}` },
        { label: "Compulsory Deductible", value: `-${formatInr(compulsoryDeductible)}` },
        { label: "Standard Policy Illustrative Settlement", value: formatInr(standardPayout) },
        { label: "With Zero Dep Add-on (Illustrative)", value: formatInr(zeroDepPayout) }
      );
      return {
        error: null,
        lines,
        totalLabel: "Illustrative Depreciation Savings",
        totalValue: formatInr(zeroDepPayout - standardPayout),
      };
    }

    if (mode === "car-tp" || mode === "bike-tp") {
      subtotal = tpBase + cpaCharge;
      lines.push(
        { label: "Statutory Third-Party Base Premium", value: formatInr(tpBase) },
        { label: "Owner-Driver CPA (₹15L cover, optional if standalone PA held)", value: formatInr(cpaCharge) }
      );
    } else if (mode === "car-od" || mode === "bike-od") {
      subtotal = netOd + zeroDepAddon;
      lines.push(
        { label: "Illustrative IDV", value: formatInr(estimatedIdv) },
        { label: "Base Own-Damage Estimate", value: formatInr(grossOd) },
        { label: `No Claim Bonus (${ncb}%)`, value: `-${formatInr(ncbDiscount)}` }
      );
      if (zeroDepAddon > 0) {
        lines.push({ label: "Zero Depreciation Add-on (Illustrative)", value: formatInr(zeroDepAddon) });
      }
    } else {
      subtotal = tpBase + netOd + zeroDepAddon + cpaCharge;
      lines.push(
        { label: "Illustrative IDV", value: formatInr(estimatedIdv) },
        { label: "Third-Party Liability Base", value: formatInr(tpBase) },
        { label: "Net Own-Damage (after NCB)", value: formatInr(netOd) }
      );
      if (zeroDepAddon > 0) {
        lines.push({ label: "Zero Depreciation Add-on (Illustrative)", value: formatInr(zeroDepAddon) });
      }
      if (cpaCharge > 0) {
        lines.push({ label: "Owner-Driver CPA", value: formatInr(cpaCharge) });
      }
    }

    const gst = Math.round(subtotal * 0.18);
    const total = subtotal + gst;
    lines.push({ label: "GST (18%)", value: formatInr(gst) });

    return {
      error: null,
      lines,
      totalLabel: "Illustrative Annual Estimate",
      totalValue: formatInr(total),
    };
  }, [ccSlab, exShowroom, includeCpa, includeZeroDep, isBike, mode, ncbPercent, repairBill, vehicleAgeYears]);

  return (
    <Card id="calculator" className="border-primary/20">
      <CardHeader>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2 text-primary">
            <Calculator className="h-5 w-5" aria-hidden="true" />
            <CardTitle className="text-lg">
              {title || "Educational Premium & IDV Estimator"}
            </CardTitle>
          </div>
          <Badge variant="outline">Illustrative estimate — not an insurer quotation</Badge>
        </div>
        <CardDescription>
          Adjust vehicle parameters to see how IDV, engine capacity, NCB, and GST affect motor
          insurance math.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-5">
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {mode !== "car-tp" && mode !== "bike-tp" && (
            <>
              <div className="space-y-1.5">
                <Label htmlFor="calc-price">Ex-Showroom Price (₹)</Label>
                <Input
                  id="calc-price"
                  type="number"
                  min={10000}
                  step={5000}
                  value={exShowroom}
                  onChange={(e) => setExShowroom(e.target.value)}
                />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor="calc-age">Vehicle Age (Years)</Label>
                <Input
                  id="calc-age"
                  type="number"
                  min={0}
                  max={20}
                  value={vehicleAgeYears}
                  onChange={(e) => setVehicleAgeYears(e.target.value)}
                />
              </div>
            </>
          )}

          {mode !== "idv" && (
            <div className="space-y-1.5">
              <Label htmlFor="calc-cc">Engine Capacity (cc)</Label>
              <select
                id="calc-cc"
                value={ccSlab}
                onChange={(e) => setCcSlab(e.target.value)}
                className="flex h-10 w-full rounded-md border border-input bg-background px-3 py-2 text-sm"
              >
                {isBike ? (
                  <>
                    <option value="70">Up to 75 cc</option>
                    <option value="125">75 cc – 150 cc</option>
                    <option value="250">150 cc – 350 cc</option>
                    <option value="500">Above 350 cc</option>
                  </>
                ) : (
                  <>
                    <option value="998">Up to 1000 cc</option>
                    <option value="1200">1001 cc – 1500 cc</option>
                    <option value="1998">Above 1500 cc</option>
                  </>
                )}
              </select>
            </div>
          )}

          {(mode === "car-od" || mode === "car-comp" || mode === "bike-od") && (
            <div className="space-y-1.5">
              <Label htmlFor="calc-ncb">No Claim Bonus (NCB %)</Label>
              <select
                id="calc-ncb"
                value={ncbPercent}
                onChange={(e) => setNcbPercent(e.target.value)}
                className="flex h-10 w-full rounded-md border border-input bg-background px-3 py-2 text-sm"
              >
                <option value="0">0% (New / Claim made)</option>
                <option value="20">20% (1 claim-free year)</option>
                <option value="25">25% (2 claim-free years)</option>
                <option value="35">35% (3 claim-free years)</option>
                <option value="45">45% (4 claim-free years)</option>
                <option value="50">50% (5+ claim-free years)</option>
              </select>
            </div>
          )}

          {mode === "zero-dep" && (
            <div className="space-y-1.5">
              <Label htmlFor="calc-bill">Illustrative Repair Bill (₹)</Label>
              <Input
                id="calc-bill"
                type="number"
                min={1000}
                step={1000}
                value={repairBill}
                onChange={(e) => setRepairBill(e.target.value)}
              />
            </div>
          )}
        </div>

        {(mode === "car-tp" || mode === "bike-tp" || mode === "car-comp") && (
          <div className="flex flex-wrap gap-4 text-sm">
            <label className="flex items-center gap-2">
              <input
                type="checkbox"
                checked={includeCpa}
                onChange={(e) => setIncludeCpa(e.target.checked)}
              />
              <span>Include Compulsory Personal Accident (₹750)</span>
            </label>
            {mode === "car-comp" && (
              <label className="flex items-center gap-2">
                <input
                  type="checkbox"
                  checked={includeZeroDep}
                  onChange={(e) => setIncludeZeroDep(e.target.checked)}
                />
                <span>Include Zero Depreciation Add-on</span>
              </label>
            )}
          </div>
        )}

        {result.error ? (
          <Alert variant="destructive">
            <AlertDescription>{result.error}</AlertDescription>
          </Alert>
        ) : (
          <div className="rounded-lg border bg-muted/40 p-4 space-y-2">
            {result.lines?.map((line) => (
              <div key={line.label} className="flex items-center justify-between text-sm">
                <span className="text-muted-foreground">{line.label}</span>
                <span className="font-mono font-medium">{line.value}</span>
              </div>
            ))}
            <div className="flex items-center justify-between border-t pt-2 text-base font-bold">
              <span>{result.totalLabel}</span>
              <span className="font-mono text-primary">{result.totalValue}</span>
            </div>
          </div>
        )}

        <Alert variant="info">
          <Info className="h-4 w-4" aria-hidden="true" />
          <AlertTitle>Illustrative estimate — not an insurer quotation</AlertTitle>
          <AlertDescription className="text-xs">
            Actual own-damage rates vary by insurer, RTO zone, vehicle model, claim history, and
            underwriting rules. AutoInsure AI does not issue policies directly.
          </AlertDescription>
        </Alert>
      </CardContent>
    </Card>
  );
}
