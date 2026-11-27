import { inventoryApi } from "../api/endpoints";
import { Card, ErrorMessage, Table } from "../components/ui";
import { formatQuantity, label } from "../format";
import { useResource } from "../hooks";

export default function HistoryPage() {
  const movements = useResource(inventoryApi.movements);

  return (
    <Card title="Latest stock movements">
      <ErrorMessage message={movements.error} />
      {movements.data?.length === 0 && <p className="text-sm text-stone-500">Nothing yet.</p>}
      {!!movements.data?.length && (
        <Table headings={["When", "Product", "Type", "Change", "Left", "Reason"]}>
          {movements.data.map((movement) => (
            <tr key={movement.id}>
              <td className="whitespace-nowrap">
                {new Date(movement.created_at).toLocaleString()}
              </td>
              <td>{movement.product_name}</td>
              <td>{label(movement.movement_type)}</td>
              <td>
                {Number(movement.quantity_delta) > 0 && "+"}
                {formatQuantity(movement.quantity_delta)}
              </td>
              <td>{formatQuantity(movement.quantity_after)}</td>
              <td>{movement.reason}</td>
            </tr>
          ))}
        </Table>
      )}
    </Card>
  );
}
