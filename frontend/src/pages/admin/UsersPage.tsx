import { useCallback, useState, type FormEvent } from "react";
import { useSearchParams } from "react-router";
import { adminApi } from "../../api/endpoints";
import Pager, { PAGE_SIZE } from "../../components/Pager";
import ReasonForm from "../../components/ReasonForm";
import { Button, Card, ErrorMessage, Input, Select } from "../../components/ui";
import { formatDateTime, label } from "../../format";
import { useAction, useResource } from "../../hooks";
import type { AdminAccount } from "../../types";

const ROLES = [
  { value: "all", text: "All roles" },
  { value: "owner", text: "Shop owners" },
  { value: "charity", text: "Charities" },
  { value: "admin", text: "Administrators" },
];

const consequence: Record<AdminAccount["role"], string> = {
  owner: "Its unfinished listings will be cancelled.",
  charity: "Donations it has accepted and not collected will be freed for others.",
  admin: "It will lose access to these screens.",
};

function AccountCard({ account, onChanged }: { account: AdminAccount; onChanged: () => void }) {
  const { run, busy, error } = useAction();
  const [suspending, setSuspending] = useState(false);

  const suspend = (reason: string) =>
    void run(async () => {
      await adminApi.suspend(account.id, reason);
      setSuspending(false);
      onChanged();
    });

  const restore = () => {
    if (!window.confirm(`Let ${account.full_name} sign in again?`)) return;
    void run(async () => {
      await adminApi.restore(account.id);
      onChanged();
    });
  };

  return (
    <Card>
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h3 className="font-semibold">
            {account.full_name}
            {account.is_self && <span className="font-normal text-stone-500"> (you)</span>}
          </h3>
          <p className="text-sm break-all text-stone-600">{account.email}</p>
          <p className="text-sm text-stone-600">
            {label(account.role)}
            {account.organisation && ` · ${account.organisation}`} · registered{" "}
            {formatDateTime(account.registered_at)}
          </p>
        </div>
        <span
          className={`rounded-full px-2 py-0.5 text-xs font-medium ${
            account.active ? "bg-emerald-100 text-emerald-900" : "bg-red-100 text-red-900"
          }`}
        >
          {account.active ? "Active" : "Suspended"}
        </span>
      </div>
      <ErrorMessage message={error} />
      {suspending ? (
        <>
          <p className="mt-3 text-sm text-amber-900">
            It takes effect at once. {consequence[account.role]}
          </p>
          <ReasonForm
            label="Reason (kept in the activity record)"
            action="Suspend account"
            danger
            busy={busy}
            onSubmit={suspend}
            onCancel={() => setSuspending(false)}
          />
        </>
      ) : (
        !account.is_self && (
          <div className="mt-3">
            {account.active ? (
              <Button variant="danger" onClick={() => setSuspending(true)}>
                Suspend
              </Button>
            ) : (
              <Button variant="secondary" disabled={busy} onClick={restore}>
                Restore
              </Button>
            )}
          </div>
        )
      )}
    </Card>
  );
}

export default function UsersPage() {
  const [params] = useSearchParams();
  const [role, setRole] = useState("all");
  const [typed, setTyped] = useState(params.get("q") ?? "");
  const [search, setSearch] = useState(typed);
  const [offset, setOffset] = useState(0);
  const load = useCallback(
    () =>
      adminApi.users({
        role: role === "all" ? undefined : role,
        q: search || undefined,
        limit: PAGE_SIZE,
        offset,
      }),
    [role, search, offset],
  );
  const { data, error, reload } = useResource(load);

  const submit = (event: FormEvent) => {
    event.preventDefault();
    setSearch(typed.trim());
    setOffset(0);
  };

  return (
    <div className="space-y-3">
      <form onSubmit={submit} className="flex flex-wrap items-end gap-3">
        <div className="min-w-48 flex-1">
          <Input
            label="Name, email or organisation"
            type="search"
            maxLength={120}
            value={typed}
            onChange={(e) => setTyped(e.target.value)}
          />
        </div>
        <div className="w-44">
          <Select
            label="Role"
            options={ROLES}
            value={role}
            onChange={(e) => {
              setRole(e.target.value);
              setOffset(0);
            }}
          />
        </div>
        <Button type="submit" variant="secondary">
          Search
        </Button>
      </form>
      <ErrorMessage message={error} />
      {data?.total === 0 && <p className="text-sm text-stone-500">No accounts match.</p>}
      {data?.items.map((account) => (
        <AccountCard key={account.id} account={account} onChanged={() => void reload()} />
      ))}
      {data && <Pager offset={offset} total={data.total} onChange={setOffset} />}
    </div>
  );
}
