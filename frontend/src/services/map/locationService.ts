export interface CustomerLocationResult {
  latitude: number;
  longitude: number;
}

export function requestBrowserLocation(): Promise<CustomerLocationResult> {
  return new Promise((resolve, reject) => {
    if (typeof navigator === "undefined" || !navigator.geolocation) {
      reject(new Error("Browser geolocation is unavailable. Enter a PIN code or coordinates manually."));
      return;
    }

    navigator.geolocation.getCurrentPosition(
      (pos) => {
        resolve({
          latitude: Number(pos.coords.latitude.toFixed(6)),
          longitude: Number(pos.coords.longitude.toFixed(6)),
        });
      },
      (err) => {
        if (err.code === err.PERMISSION_DENIED) {
          reject(new Error("Location permission was denied. You can still search by PIN code or enter coordinates."));
          return;
        }
        reject(new Error("Unable to determine your current location. Please enter coordinates or PIN code manually."));
      },
      { enableHighAccuracy: false, timeout: 8000, maximumAge: 60_000 }
    );
  });
}
