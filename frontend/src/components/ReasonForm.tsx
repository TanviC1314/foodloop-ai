import { useState, type FormEvent } from "react";
import { Button, Input } from "./ui";

/** Ask why before doing something that others will be told about. */
export default function ReasonForm({
  label,
  action,
  danger,
  busy,
  onSubmit,
  onCancel,
}: {
  label: string;
  action: string;
  danger?: boolean;
  busy: boolean;
  onSubmit: (reason: string) => void;
  onCancel: () => void;
}) {
  const [reason, setReason] = useState("");

  const submit = (event: FormEvent) => {
    event.preventDefault();
    onSubmit(reason);
  };

  return (
    <form onSubmit={submit} className="mt-3 space-y-2">
      <Input
        label={label}
        required
        autoFocus
        maxLength={255}
        value={reason}
        onChange={(e) => setReason(e.target.value)}
      />
      <div className="flex gap-2">
        <Button
          type="submit"
          variant={danger ? "danger" : "primary"}
          disabled={busy || !reason.trim()}
        >
          {action}
        </Button>
        <Button variant="secondary" onClick={onCancel}>
          Back
        </Button>
      </div>
    </form>
  );
}
