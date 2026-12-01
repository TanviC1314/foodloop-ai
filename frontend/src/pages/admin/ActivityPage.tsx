import { adminApi } from "../../api/endpoints";
import { Card, ErrorMessage, Table } from "../../components/ui";
import { formatDateTime } from "../../format";
import { useResource } from "../../hooks";

/** The record of administrators' decisions, newest first. */
export default function ActivityPage() {
  const { data, error } = useResource(adminApi.auditLog);

  return (
    <Card title="Decisions">
      <ErrorMessage message={error} />
      {data?.length === 0 && (
        <p className="text-sm text-stone-500">Nothing has been decided yet.</p>
      )}
      {!!data?.length && (
        <Table headings={["When", "Who", "What"]}>
          {data.map((entry) => (
            <tr key={entry.id}>
              <td className="whitespace-nowrap">{formatDateTime(entry.created_at)}</td>
              <td>{entry.actor_name}</td>
              <td className="break-words">{entry.detail}</td>
            </tr>
          ))}
        </Table>
      )}
    </Card>
  );
}
