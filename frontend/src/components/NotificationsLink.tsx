import { NavLink } from "react-router";
import { navClass } from "../navigation";

export default function NotificationsLink({ unread }: { unread: number }) {
  return (
    <NavLink to="/notifications" className={navClass}>
      Notifications
      {unread > 0 && (
        <span className="ml-1.5 rounded-full bg-emerald-700 px-1.5 py-0.5 text-xs font-semibold text-white">
          {unread > 99 ? "99+" : unread}
          <span className="sr-only"> unread</span>
        </span>
      )}
    </NavLink>
  );
}
