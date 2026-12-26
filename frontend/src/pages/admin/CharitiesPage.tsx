import { useCallback, useState, type FormEvent } from "react";
import { adminApi } from "../../api/endpoints";
import { Button, Card, ErrorMessage, Input, Select } from "../../components/ui";
import { formatDateTime, label } from "../../format";
import { useAction, useResource } from "../../hooks";
import type { AdminCharity, VerificationStatus } from "../../types";

const FILTERS = [
  { value: "pending", text: "Waiting for a decision" },
  { value: "verified", text: "Verified" },
  { value: "rejected", text: "Rejected" },
  { value: "all", text: "All" },
];

export const statusStyle: Record<VerificationStatus, string> = {
  pending: "bg-amber-100 text-amber-900",
  verified: "bg-emerald-100 text-emerald-900",
  rejected: "bg-red-100 text-red-900",
};

function CharityCard({ charity, onChanged }: { charity: AdminCharity; onChanged: () => void }) {
  const { run, busy, error } = useAction();
  const [rejecting, setRejecting] = useState(false);
  const [reason, setReason] = useState("");

  const verify = () => {
    const warning =
      `Verify ${charity.name}? It will see which shops have surplus food and where.\n\n` +
      `Registration number ${charity.registration_number ?? "none"}. ` +
      "Have you checked it against the official register?";
    if (!window.confirm(warning)) return;
    void run(async () => {
      await adminApi.verify(charity.id);
      onChanged();
    });
  };

  const reject = (event: FormEvent) => {
    event.preventDefault();
    void run(async () => {
      await adminApi.reject(charity.id, reason);
      setRejecting(false);
      setReason("");
      onChanged();
    });
  };

  const withdrawing = charity.status === "verified";

  return (
    <Card>
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h3 className="font-semibold">{charity.name}</h3>
          <p className="text-sm text-stone-600">
            {charity.address}, {charity.city}
          </p>
        </div>
        <span
          className={`rounded-full px-2 py-0.5 text-xs font-medium ${statusStyle[charity.status]}`}
        >
          {label(charity.status)}
        </span>
      </div>

      <dl className="mt-2 grid gap-x-6 gap-y-1 text-sm sm:grid-cols-2">
        <div>
          <dt className="inline text-stone-500">Registration number: </dt>
          <dd className="inline font-medium">{charity.registration_number ?? "not given"}</dd>
        </div>
        <div>
          <dt className="inline text-stone-500">Contact: </dt>
          <dd className="inline break-all">
            {charity.contact_name}, {charity.contact_email}
          </dd>
        </div>
        <div>
          <dt className="inline text-stone-500">Registered: </dt>
          <dd className="inline">{formatDateTime(charity.registered_at)}</dd>
        </div>
        {charity.decided_at && (
          <div>
            <dt className="inline text-stone-500">Decided: </dt>
            <dd className="inline">{formatDateTime(charity.decided_at)}</dd>
          </div>
        )}
      </dl>

      {charity.same_number > 0 && (
        <p className="mt-2 rounded-md bg-amber-50 px-3 py-2 text-sm text-amber-900">
          {charity.same_number} other {charity.same_number === 1 ? "account gave" : "accounts gave"}{" "}
          the same registration number. Only one of them can be the real organisation.
        </p>
      )}
      {charity.note && (
        <p className="mt-2 text-sm">
          <span className="text-stone-500">Reason given: </span>
          {charity.note}
        </p>
      )}
      {charity.holding > 0 && (
        <p className="mt-2 text-sm text-stone-600">
          Holds {charity.holding} accepted {charity.holding === 1 ? "donation" : "donations"}.
          Withdrawing verification does not take {charity.holding === 1 ? "it" : "them"} away.
        </p>
      )}

      <ErrorMessage message={error} />
      {rejecting ? (
        <form onSubmit={reject} className="mt-3 space-y-2">
          <Input
            label="Reason (the charity will be shown this)"
            required
            maxLength={255}
            value={reason}
            onChange={(e) => setReason(e.target.value)}
          />
          <div className="flex gap-2">
            <Button type="submit" variant="danger" disabled={busy || !reason.trim()}>
              {withdrawing ? "Withdraw verification" : "Reject"}
            </Button>
            <Button variant="secondary" onClick={() => setRejecting(false)}>
              Cancel
            </Button>
          </div>
        </form>
      ) : (
        <div className="mt-3 flex flex-wrap gap-2">
          {charity.status !== "verified" && (
            <Button disabled={busy} onClick={verify}>
              Verify
            </Button>
          )}
          {charity.status !== "rejected" && (
            <Button variant="danger" disabled={busy} onClick={() => setRejecting(true)}>
              {withdrawing ? "Withdraw verification" : "Reject"}
            </Button>
          )}
        </div>
      )}
    </Card>
  );
}

export default function CharitiesPage({ onChanged }: { onChanged: () => void }) {
  const [filter, setFilter] = useState("pending");
  const load = useCallback(() => adminApi.charities(filter), [filter]);
  const { data, error, reload } = useResource(load);

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <p className="max-w-xl text-sm text-stone-600">
          A charity sees no donations until verified. Compare its registration number with the
          official register, and check that the contact is who they say. FoodLoop does not check
          either for you.
        </p>
        <div className="w-56">
          <Select
            label="Show"
            options={FILTERS}
            value={filter}
            onChange={(e) => setFilter(e.target.value)}
          />
        </div>
      </div>
      <ErrorMessage message={error} />
      {data?.length === 0 && <p className="text-sm text-stone-500">No charities to show.</p>}
      {data?.map((charity) => (
        <CharityCard
          key={charity.id}
          charity={charity}
          onChanged={() => {
            void reload();
            onChanged();
          }}
        />
      ))}
    </div>
  );
}
