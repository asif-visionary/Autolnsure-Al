import { apiRequest, ApiClientError } from "@/lib/api";
import type {
  PolicyListResponse,
  PolicySummaryItem,
  VehicleItem,
  VehicleListResponse,
} from "@/types/insurance";

function extractItemsList<T extends { id: string }>(
  payload: unknown,
  resourceLabel: string
): T[] {
  if (payload === null || payload === undefined) {
    throw new ApiClientError(
      "INVALID_RESPONSE",
      `Unexpected empty response from ${resourceLabel} API.`,
      502
    );
  }

  let rawItems: unknown;
  if (Array.isArray(payload)) {
    rawItems = payload;
  } else if (
    typeof payload === "object" &&
    "items" in payload &&
    Array.isArray((payload as { items: unknown }).items)
  ) {
    rawItems = (payload as { items: unknown[] }).items;
  } else {
    throw new ApiClientError(
      "INVALID_RESPONSE",
      `Unexpected response format from ${resourceLabel} API: expected items array.`,
      502
    );
  }

  const items = rawItems as unknown[];
  const valid = items.every(
    (entry) =>
      entry !== null &&
      typeof entry === "object" &&
      typeof (entry as { id?: unknown }).id === "string"
  );
  if (!valid) {
    throw new ApiClientError(
      "INVALID_RESPONSE",
      `Unexpected item shape in ${resourceLabel} API response.`,
      502
    );
  }

  return items as T[];
}

export async function fetchCustomerPolicies(
  querySuffix = ""
): Promise<PolicySummaryItem[]> {
  const payload = await apiRequest<PolicyListResponse | PolicySummaryItem[]>(
    `/customer/policies${querySuffix}`
  );
  return extractItemsList<PolicySummaryItem>(payload, "policies");
}

export async function fetchCustomerVehicles(
  querySuffix = ""
): Promise<VehicleItem[]> {
  const payload = await apiRequest<VehicleListResponse | VehicleItem[]>(
    `/customer/vehicles${querySuffix}`
  );
  return extractItemsList<VehicleItem>(payload, "vehicles");
}
