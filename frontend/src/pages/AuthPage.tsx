import { useState, type FormEvent } from "react";
import { authApi } from "../api/endpoints";
import { useAuth } from "../auth/AuthContext";
import { Button, Card, ErrorMessage, Input, Select } from "../components/ui";
import { useAction } from "../hooks";

export default function AuthPage() {
  const { signIn } = useAuth();
  const { run, busy, error } = useAction();
  const [registering, setRegistering] = useState(false);
  const [role, setRole] = useState<"owner" | "charity">("owner");
  const [form, setForm] = useState({ email: "", password: "", full_name: "" });

  const set = (field: keyof typeof form) => (event: { target: { value: string } }) =>
    setForm({ ...form, [field]: event.target.value });

  const submit = (event: FormEvent) => {
    event.preventDefault();
    void run(async () => {
      const session = registering
        ? await authApi.register({ ...form, role })
        : await authApi.login(form.email, form.password);
      signIn(session);
    });
  };

  return (
    <main className="mx-auto max-w-sm space-y-4 p-6">
      <h1 className="text-2xl font-bold text-emerald-800">FoodLoop AI</h1>
      <p className="text-sm text-stone-600">Spot surplus food early and get it to people.</p>
      <Card title={registering ? "Create an account" : "Sign in"}>
        <form onSubmit={submit} className="space-y-3">
          {registering && (
            <Select
              label="I am a"
              options={[
                { value: "owner", text: "Shop, café or bakery" },
                { value: "charity", text: "Charity or collection partner" },
              ]}
              value={role}
              onChange={(e) => setRole(e.target.value as typeof role)}
            />
          )}
          {registering && (
            <Input
              label="Your name"
              required
              maxLength={120}
              value={form.full_name}
              onChange={set("full_name")}
            />
          )}
          <Input
            label="Email"
            type="email"
            required
            autoComplete="email"
            value={form.email}
            onChange={set("email")}
          />
          <Input
            label="Password"
            type="password"
            required
            minLength={registering ? 8 : undefined}
            maxLength={72}
            autoComplete={registering ? "new-password" : "current-password"}
            value={form.password}
            onChange={set("password")}
          />
          <ErrorMessage message={error} />
          <Button type="submit" disabled={busy} className="w-full">
            {registering ? "Create account" : "Sign in"}
          </Button>
        </form>
      </Card>
      <button
        type="button"
        className="text-sm text-emerald-800 underline"
        onClick={() => setRegistering(!registering)}
      >
        {registering ? "I already have an account" : "Create an account"}
      </button>
    </main>
  );
}
