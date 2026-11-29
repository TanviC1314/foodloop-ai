import { useCallback } from "react";
import { useNavigate } from "react-router";
import { notificationApi } from "../api/endpoints";
import { Button, ErrorMessage } from "../components/ui";
import { formatDateTime } from "../format";
import { useAction, useResource } from "../hooks";
import type { AppNotification } from "../types";

export interface Destination {
  to: string;
  text: string;
}

export default function NotificationsPage({
  unread,
  onRead,
  destination,
}: {
  unread: number;
  onRead: () => Promise<void>;
  /** Where each notification leads, which differs between shops and charities. */
  destination: (notification: AppNotification) => Destination;
}) {
  // A changed badge means something arrived or was read, so the list is fetched again.
  const fetcher = useCallback(() => notificationApi.list(), [unread]);
  const { data, error, reload } = useResource(fetcher);
  const action = useAction();
  const navigate = useNavigate();

  const apply = (change: () => Promise<unknown>) =>
    action.run(async () => {
      await change();
      await Promise.all([reload(), onRead()]);
    });

  const open = async (notification: AppNotification) => {
    if (!notification.read && !(await apply(() => notificationApi.read(notification.id)))) return;
    navigate(destination(notification).to);
  };

  return (
    <div className="space-y-3">
      <div className="flex items-start justify-between gap-3">
        <p className="text-sm text-stone-600">
          The latest 50, newest first. They appear here only: nothing is emailed.
        </p>
        {!!data?.unread_count && (
          <Button
            variant="secondary"
            className="shrink-0"
            disabled={action.busy}
            onClick={() => void apply(() => notificationApi.readAll(data.notifications[0].id))}
          >
            Mark all as read
          </Button>
        )}
      </div>
      <ErrorMessage message={action.error || error} />
      {data?.notifications.length === 0 && (
        <p className="text-sm text-stone-500">No notifications yet.</p>
      )}
      <ul className="space-y-2">
        {data?.notifications.map((notification) => {
          const gone = notification.still_available === false;
          return (
            <li
              key={notification.id}
              className={`rounded-lg border bg-white p-3 ${
                notification.read ? "border-stone-200" : "border-l-4 border-emerald-600"
              }`}
            >
              <p className={`text-sm ${notification.read ? "font-medium" : "font-bold"}`}>
                {notification.title}
                {!notification.read && <span className="ml-2 text-xs text-emerald-800">New</span>}
              </p>
              <p className="text-sm break-words text-stone-700">{notification.body}</p>
              <p className="mt-1 text-xs text-stone-500">
                {formatDateTime(notification.created_at)}
                {gone && " · No longer available"}
              </p>
              <div className="mt-2 flex flex-wrap gap-2">
                {!gone && (
                  <Button
                    variant="secondary"
                    disabled={action.busy}
                    onClick={() => void open(notification)}
                  >
                    {destination(notification).text}
                  </Button>
                )}
                {!notification.read && (
                  <Button
                    variant="secondary"
                    disabled={action.busy}
                    onClick={() => void apply(() => notificationApi.read(notification.id))}
                  >
                    Mark as read
                  </Button>
                )}
              </div>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
