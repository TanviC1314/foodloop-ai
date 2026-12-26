import { Button } from "./ui";

export const PAGE_SIZE = 25;

/** Previous and next for a list the server hands out a page at a time. */
export default function Pager({
  offset,
  total,
  onChange,
}: {
  offset: number;
  total: number;
  onChange: (offset: number) => void;
}) {
  if (total <= PAGE_SIZE) return null;
  const last = Math.min(offset + PAGE_SIZE, total);
  return (
    <div className="flex items-center justify-between gap-3 text-sm text-stone-600">
      <Button
        variant="secondary"
        disabled={offset === 0}
        onClick={() => onChange(offset - PAGE_SIZE)}
      >
        Previous
      </Button>
      <span>
        {offset + 1}–{last} of {total}
      </span>
      <Button
        variant="secondary"
        disabled={last >= total}
        onClick={() => onChange(offset + PAGE_SIZE)}
      >
        Next
      </Button>
    </div>
  );
}
