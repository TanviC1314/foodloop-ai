import { Link } from "react-router";

/** Shown where matching happens, to someone who has not saved a location. */
export default function LocationHint() {
  return (
    <p className="rounded-md bg-amber-50 px-3 py-2 text-sm text-amber-900">
      Matching is going by city name only.{" "}
      <Link to="/profile" className="font-medium underline">
        Add your location
      </Link>{" "}
      so that it can go by distance.
    </p>
  );
}
