import { Link } from "react-router";
import type { Charity } from "../../types";

/** An administrator's reason may lack its full stop. */
const sentence = (text: string | null) =>
  text && !/[.!?]$/.test(text.trim()) ? `${text.trim()}.` : (text ?? "");

/** What a charity that is not verified is told, on every screen of its area. */
export default function VerificationNotice({ charity }: { charity: Charity }) {
  if (charity.verification_status === "verified") return null;

  if (charity.verification_status === "pending") {
    return (
      <p role="status" className="rounded-md bg-amber-50 px-3 py-2 text-sm text-amber-900">
        <strong>Waiting for verification.</strong> An administrator will check your registration
        number against the official register. Until then you cannot see or accept donations. You
        will be notified of the decision.
      </p>
    );
  }
  return (
    <p role="status" className="rounded-md bg-red-50 px-3 py-2 text-sm text-red-900">
      <strong>Not verified.</strong> {sentence(charity.verification_note)}{" "}
      <Link to="/profile" className="font-medium underline">
        Correct your name or registration number
      </Link>{" "}
      to have it checked again.
    </p>
  );
}
