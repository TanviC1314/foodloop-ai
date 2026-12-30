import { useState, type FormEvent } from "react";
import { Link } from "react-router";
import { authApi } from "../api/endpoints";
import { useAuth } from "../auth/AuthContext";
import { Button, Card, ErrorMessage, Input } from "../components/ui";
import { useAction } from "../hooks";

const EMPTY = { current: "", next: "", repeat: "" };

export default function AccountPage() {
  const { user, signIn } = useAuth();
  const { run, busy, error } = useAction();
  const [form, setForm] = useState(EMPTY);
  const [outcome, setOutcome] = useState<"" | "differ" | "changed">("");

  const set = (field: keyof typeof form) => (event: { target: { value: string } }) => {
    setForm({ ...form, [field]: event.target.value });
    setOutcome("");
  };

  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (form.next !== form.repeat) {
      setOutcome("differ");
      return;
    }
    void run(async () => {
      signIn(await authApi.changePassword(form.current, form.next));
      setForm(EMPTY);
      setOutcome("changed");
    });
  };

  return (
    <div className="max-w-sm space-y-3">
      <Link to="/" className="text-sm text-emerald-800 underline">
        Back
      </Link>
      <Card title="Change password">
        <form onSubmit={submit} className="space-y-3">
          <p className="text-sm text-stone-600">
            For {user?.email}. Everywhere else you are signed in will be signed out.
          </p>
          <Input
            label="Current password"
            type="password"
            required
            maxLength={72}
            autoComplete="current-password"
            value={form.current}
            onChange={set("current")}
          />
          <Input
            label="New password"
            type="password"
            required
            minLength={8}
            maxLength={72}
            autoComplete="new-password"
            value={form.next}
            onChange={set("next")}
          />
          <Input
            label="New password again"
            type="password"
            required
            maxLength={72}
            autoComplete="new-password"
            value={form.repeat}
            onChange={set("repeat")}
          />
          <ErrorMessage
            message={outcome === "differ" ? "The new passwords are not the same" : error}
          />
          {outcome === "changed" && (
            <p role="status" className="text-sm text-emerald-800">
              Password changed.
            </p>
          )}
          <Button type="submit" disabled={busy}>
            Change password
          </Button>
        </form>
      </Card>
    </div>
  );
}
