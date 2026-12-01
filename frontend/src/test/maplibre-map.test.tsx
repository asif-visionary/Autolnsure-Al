import { act, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { isValidCoordinate, MapLibreMap } from "@/components/maps/MapLibreMap";

const handlers: Record<string, Array<() => void>> = {};
const mockMap = {
  addControl: vi.fn(),
  on: vi.fn((event: string, cb: () => void) => {
    handlers[event] = handlers[event] || [];
    handlers[event].push(cb);
  }),
  resize: vi.fn(),
  remove: vi.fn(),
  setCenter: vi.fn(),
  setZoom: vi.fn(),
  fitBounds: vi.fn(),
  getLayer: vi.fn().mockReturnValue(null),
  removeLayer: vi.fn(),
  getSource: vi.fn().mockReturnValue(null),
  removeSource: vi.fn(),
  addSource: vi.fn(),
  addLayer: vi.fn(),
};

const mockMarker = {
  setLngLat: vi.fn().mockReturnThis(),
  setPopup: vi.fn().mockReturnThis(),
  addTo: vi.fn().mockReturnThis(),
  remove: vi.fn(),
  getElement: vi.fn(() => document.createElement("div")),
};

const mockPopup = {
  setText: vi.fn().mockReturnThis(),
};

vi.mock("maplibre-gl", () => {
  return {
    Map: vi.fn(function () {
      return mockMap;
    }),
    NavigationControl: vi.fn(function () {
      return {};
    }),
    Marker: vi.fn(function () {
      return mockMarker;
    }),
    Popup: vi.fn(function () {
      return mockPopup;
    }),
    LngLatBounds: vi.fn(function () {
      return {
        extend: vi.fn(),
      };
    }),
  };
});

describe("MapLibreMap integration", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    Object.keys(handlers).forEach((k) => delete handlers[k]);
  });

  it("validates coordinates cleanly", () => {
    expect(isValidCoordinate(13.0827, 80.2707)).toBe(true);
    expect(isValidCoordinate(95, 80.27)).toBe(false);
    expect(isValidCoordinate(13.08, 200)).toBe(false);
    expect(isValidCoordinate(Number.NaN, 80)).toBe(false);
  });

  it("renders empty state when no valid coordinates exist", () => {
    render(
      <MapLibreMap
        markers={[
          { id: "bad", label: "Invalid", latitude: 120, longitude: 300 },
        ]}
      />
    );
    expect(screen.getByText(/no valid coordinates available/i)).toBeInTheDocument();
  });

  it("initializes MapLibre with OpenFreeMap, renders markers/popups/route, handles tile error, and cleans up on unmount", () => {
    const { unmount } = render(
      <MapLibreMap
        markers={[
          { id: "g1", label: "Chennai Cashless Garage", description: "Chennai", latitude: 13.0827, longitude: 80.2707 },
          { id: "g2", label: "Adyar Motors", latitude: 13.0012, longitude: 80.2565 },
        ]}
        routeCoordinates={[
          [80.2707, 13.0827],
          [80.2565, 13.0012],
        ]}
      />
    );

    expect(mockMap.addControl).toHaveBeenCalledTimes(1);
    expect(mockMarker.setLngLat).toHaveBeenCalledTimes(2);
    expect(mockPopup.setText).toHaveBeenCalledWith("Chennai Cashless Garage — Chennai");
    expect(mockMap.fitBounds).toHaveBeenCalledTimes(1);

    act(() => {
      handlers.load?.forEach((fn) => fn());
    });
    expect(mockMap.addSource).toHaveBeenCalledWith(
      "autoinsure-route",
      expect.objectContaining({ type: "geojson" })
    );
    expect(mockMap.addLayer).toHaveBeenCalled();

    act(() => {
      handlers.error?.forEach((fn) => fn());
    });
    expect(screen.getByText(/map tiles are temporarily unavailable/i)).toBeInTheDocument();

    unmount();
    expect(mockMarker.remove).toHaveBeenCalledTimes(2);
    expect(mockMap.remove).toHaveBeenCalledTimes(1);
  });
});
