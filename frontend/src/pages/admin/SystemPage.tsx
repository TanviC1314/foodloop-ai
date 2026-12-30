import { adminApi } from "../../api/endpoints";
import { Button, Card, ErrorMessage, Table } from "../../components/ui";
import { formatDateTime } from "../../format";
import { useResource } from "../../hooks";

const milliseconds = (value: number | null) => (value === null ? "—" : `${value} ms`);

/** Whether the server is healthy, from what it has counted since it last started. */
export default function SystemPage() {
  const { data, error, reload } = useResource(adminApi.system);

  return (
    <div className="space-y-3">
      <div className="flex items-start justify-between gap-3">
        <p className="max-w-xl text-sm text-stone-600">
          Counted in memory since the server last started, and lost when it restarts.
        </p>
        <Button variant="secondary" onClick={() => void reload()}>
          Refresh
        </Button>
      </div>
      <ErrorMessage message={error} />
      {data && (
        <>
          <Card title="Since the last start">
            <dl className="grid gap-x-6 gap-y-2 text-sm sm:grid-cols-2">
              {[
                ["Started", formatDateTime(data.started_at)],
                ["Requests", String(data.requests)],
                ["Server errors", String(data.by_status["5xx"] ?? 0)],
                ["Refused requests (4xx)", String(data.by_status["4xx"] ?? 0)],
                ["Typical response", milliseconds(data.median_ms)],
                ["95% answered within", milliseconds(data.p95_ms)],
                ["Database round trip", milliseconds(data.database_ms)],
              ].map(([term, value]) => (
                <div key={term}>
                  <dt className="inline text-stone-500">{term}: </dt>
                  <dd className="inline font-medium">{value}</dd>
                </div>
              ))}
            </dl>
          </Card>
          <Card title="Where server errors happened">
            {data.failing_routes.length === 0 ? (
              <p className="text-sm text-stone-500">None since the last start.</p>
            ) : (
              <Table headings={["Route", "Failures"]}>
                {data.failing_routes.map((item) => (
                  <tr key={item.route}>
                    <td className="break-all">{item.route}</td>
                    <td>{item.failures}</td>
                  </tr>
                ))}
              </Table>
            )}
          </Card>
        </>
      )}
    </div>
  );
}
