import { describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import { PincodeInput } from "@/components/location/PincodeInput";
import { apiRequest, ApiClientError } from "@/lib/api";

vi.mock("@/lib/api", () => ({
  ApiClientError: class ApiClientError extends Error {
    status: number;
    code: string;
    constructor(status: number, code: string, message: string) {
      super(message);
      this.status = status;
      this.code = code;
    }
  },
  apiRequest: vi.fn(),
}));

describe("PincodeInput component", () => {
  it("resolves 6-digit PIN code, shows district/state and allows selecting post office", async () => {
    vi.mocked(apiRequest).mockResolvedValueOnce({
      pincode: "110001",
      state: "DELHI",
      district: "NEW DELHI",
      cached: false,
      offices: [
        { name: "Baroda House SO", type: "PO", delivery_status: "Non Delivery", latitude: 28.61, longitude: 77.21 },
        { name: "Supreme Court SO", type: "PO", delivery_status: "Delivery", latitude: null, longitude: null },
      ],
      source: {
        name: "India Pincode API",
        url: "https://aniket-thapa.github.io/india-pincode-api",
        licence: "CC BY-NC 4.0",
        attribution_note: "Attribution",
      },
    });

    const onResolved = vi.fn();
    render(<PincodeInput value="110001" onChange={vi.fn()} onResolved={onResolved} />);

    expect(await screen.findByText(/NEW DELHI, DELHI/i)).toBeTruthy();
    expect(onResolved).toHaveBeenCalledWith(
      expect.objectContaining({ pincode: "110001", state: "DELHI", district: "NEW DELHI" })
    );

    const select = screen.getByLabelText(/Post Office/i);
    fireEvent.change(select, { target: { value: "Supreme Court SO" } });
    expect(onResolved).toHaveBeenLastCalledWith(
      expect.objectContaining({
        office: expect.objectContaining({ name: "Supreme Court SO" }),
      })
    );
  });

  it("shows fallback notice on provider failure without blocking manual entry", async () => {
    const MockErr = ApiClientError as unknown as new (s: number, c: string, m: string) => Error;
    vi.mocked(apiRequest).mockRejectedValueOnce(new MockErr(503, "PINCODE_PROVIDER_UNAVAILABLE", "Down"));

    render(<PincodeInput value="600001" onChange={vi.fn()} />);
    expect(await screen.findByText(/PIN lookup unavailable right now/i)).toBeTruthy();
  });
});
