import { claimApi } from "../../api/endpoints";
import ClaimCard from "../../components/ClaimCard";
import { Button, ErrorMessage } from "../../components/ui";
import { useResource } from "../../hooks";

export default function ClaimsPage() {
  const claims = useResource(claimApi.list);

  return (
    <div className="space-y-3">
      <div className="flex items-start justify-between gap-3">
        <p className="text-sm text-stone-600">
          Donations you have accepted. Schedule a collection time, then confirm once you have the
          food.
        </p>
        <Button variant="secondary" onClick={() => void claims.reload()}>
          Refresh
        </Button>
      </div>
      <ErrorMessage message={claims.error} />
      {claims.data?.length === 0 && (
        <p className="text-sm text-stone-500">You have not accepted anything yet.</p>
      )}
      {claims.data?.map((claim) => (
        <ClaimCard
          // A change of state starts the form again from the new values.
          key={`${claim.id}-${claim.request_status}-${claim.status}-${claim.scheduled_at}`}
          claim={claim}
          onChanged={claims.reload}
        />
      ))}
    </div>
  );
}
