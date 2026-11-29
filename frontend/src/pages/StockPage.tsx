import { Fragment, useState } from "react";
import { Link } from "react-router";
import { inventoryApi, productApi, stockImportApi } from "../api/endpoints";
import AddStockForm from "../components/AddStockForm";
import BatchEditor from "../components/BatchEditor";
import CsvImport from "../components/CsvImport";
import { Button, Card, ErrorMessage, Table } from "../components/ui";
import { formatUnit } from "../format";
import { useResource } from "../hooks";
import type { Batch } from "../types";

const badge = {
  expired: "bg-red-100 text-red-800",
  expiring_soon: "bg-amber-100 text-amber-900",
  fresh: "bg-emerald-100 text-emerald-800",
};

function expiryText({ days_to_expiry: days }: Batch) {
  if (days < 0) return "Expired";
  if (days === 0) return "Expires today";
  return `${days} day${days === 1 ? "" : "s"} left`;
}

export default function StockPage() {
  const batches = useResource(inventoryApi.list);
  const products = useResource(productApi.list);
  const [openId, setOpenId] = useState<number | null>(null);

  const refresh = () => {
    setOpenId(null);
    void batches.reload();
  };

  // An import can create products as well as batches.
  const afterImport = () => Promise.all([batches.reload(), products.reload()]);

  const atRisk = batches.data?.filter((b) => b.expiry_status !== "fresh").length ?? 0;

  return (
    <div className="space-y-4">
      <ErrorMessage message={batches.error || products.error} />
      {products.data?.length === 0 && (
        <Card>
          <p className="text-sm">
            <Link to="/products" className="text-emerald-800 underline">
              Add a product
            </Link>{" "}
            before recording stock, or import a stock file below.
          </p>
        </Card>
      )}
      {!!products.data?.length && (
        <AddStockForm key={products.data.length} products={products.data} onAdded={refresh} />
      )}

      <Card title="Stock on the shelf">
        {batches.data && atRisk > 0 && (
          <p className="mb-3 text-sm text-amber-900">
            {atRisk} {atRisk === 1 ? "batch needs" : "batches need"} attention.
          </p>
        )}
        {batches.data?.length === 0 && <p className="text-sm text-stone-500">No stock yet.</p>}
        {!!batches.data?.length && (
          <Table headings={["Product", "Quantity", "Expires", "Status", ""]}>
            {batches.data.map((batch) => (
              <Fragment key={batch.id}>
                <tr>
                  <td className="font-medium">{batch.product.name}</td>
                  <td>{formatUnit(batch.quantity, batch.product.unit)}</td>
                  <td>{batch.expiry_date}</td>
                  <td>
                    <span
                      className={`rounded-full px-2 py-0.5 text-xs ${badge[batch.expiry_status]}`}
                    >
                      {expiryText(batch)}
                    </span>
                  </td>
                  <td className="text-right">
                    <Button
                      variant="secondary"
                      aria-expanded={openId === batch.id}
                      onClick={() => setOpenId(openId === batch.id ? null : batch.id)}
                    >
                      {openId === batch.id ? "Close" : "Manage"}
                    </Button>
                  </td>
                </tr>
                {openId === batch.id && (
                  <tr>
                    <td colSpan={5}>
                      <BatchEditor batch={batch} onDone={refresh} />
                    </td>
                  </tr>
                )}
              </Fragment>
            ))}
          </Table>
        )}
      </Card>

      <CsvImport title="Import stock" api={stockImportApi} onImported={afterImport}>
        Adds new stock from a CSV file with the columns <code>product_name</code>,{" "}
        <code>quantity</code>, <code>received_date</code> and <code>expiry_date</code> (YYYY-MM-DD).
        For products you do not have yet, also give <code>category</code>, <code>unit</code>,{" "}
        <code>unit_price</code> and <code>storage</code>. A batch already recorded is not added
        again.
      </CsvImport>
    </div>
  );
}
