import { useState } from "react";
import { Button, Input } from "./ui";

export interface Location {
  latitude?: number | null;
  longitude?: number | null;
}

// A reading this vague is usually worked out from the internet connection.
const ROUGH_METRES = 500;
// About 11 metres: enough for travel distances, and no more precise than needed.
const PLACES = 4;

/** "53.7997, -1.5492", the form map applications copy. Null if it is not a location. */
function parse(text: string): Required<Location> | null {
  if (!text.trim()) return { latitude: null, longitude: null };
  const match = /^\s*(-?\d+(?:\.\d+)?)\s*[,\s]\s*(-?\d+(?:\.\d+)?)\s*$/.exec(text);
  if (!match) return null;
  const latitude = Number(match[1]);
  const longitude = Number(match[2]);
  if (Math.abs(latitude) > 90 || Math.abs(longitude) > 180) return null;
  return { latitude, longitude };
}

/** An optional location, typed or taken from the device. No address is sent anywhere. */
export default function LocationField({
  value,
  onChange,
}: {
  value: Location;
  onChange: (location: Required<Location>) => void;
}) {
  const [text, setText] = useState(() =>
    value.latitude != null && value.longitude != null
      ? `${value.latitude}, ${value.longitude}`
      : "",
  );
  const [note, setNote] = useState("");
  const [finding, setFinding] = useState(false);

  const change = (next: string) => {
    setText(next);
    const location = parse(next);
    if (location) onChange(location);
  };

  const useDevice = () => {
    if (!navigator.geolocation) {
      setNote("This browser cannot report a location. Type it instead.");
      return;
    }
    setFinding(true);
    setNote("");
    navigator.geolocation.getCurrentPosition(
      ({ coords }) => {
        setFinding(false);
        change(`${coords.latitude.toFixed(PLACES)}, ${coords.longitude.toFixed(PLACES)}`);
        const metres = Math.round(coords.accuracy);
        setNote(
          metres > ROUGH_METRES
            ? `Only accurate to about ${metres.toLocaleString()} m. Check it against a map before saving.`
            : `Accurate to about ${metres} m. Press Save to keep it.`,
        );
      },
      () => {
        setFinding(false);
        setNote("The location could not be read. Allow access, or type it instead.");
      },
      { enableHighAccuracy: true, timeout: 15_000 },
    );
  };

  return (
    <div className="space-y-1">
      <div className="flex flex-wrap items-end gap-2">
        <div className="min-w-56 flex-1">
          <Input
            label="Location: latitude, longitude (optional)"
            placeholder="53.7997, -1.5492"
            value={text}
            // Stops the form being saved with a location that would be silently ignored.
            ref={(input) => {
              input?.setCustomValidity(
                parse(text) ? "" : "Enter latitude, longitude, for example 53.7997, -1.5492",
              );
            }}
            onChange={(e) => change(e.target.value)}
          />
        </div>
        <Button variant="secondary" disabled={finding} onClick={useDevice}>
          {finding ? "Finding…" : "Use my current location"}
        </Button>
      </div>
      <p className="text-xs text-stone-500">
        Used to work out distances between shops and charities. The numbers are not shown to them.
        Use the button only while you are at your premises, or copy them from a map.
      </p>
      {note && (
        <p role="status" className="text-sm text-stone-700">
          {note}
        </p>
      )}
    </div>
  );
}
