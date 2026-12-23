import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bell, CheckCheck } from "lucide-react";
import { DashboardLayout } from "@/components/shared/DashboardLayout";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import { collaborationApi } from "@/services/collaborationApi";

export function NotificationsPage() {
  const queryClient = useQueryClient();
  const [actionError, setActionError] = useState<string | null>(null);
  const notifQuery = useQuery({
    queryKey: ["notifications"],
    queryFn: collaborationApi.notifications,
  });

  const readMutation = useMutation({
    mutationFn: (id: string) => collaborationApi.markRead(id),
    onSuccess: () => {
      setActionError(null);
      queryClient.invalidateQueries({ queryKey: ["notifications"] });
    },
    onError: () => setActionError("Could not mark notification as read."),
  });

  const readAllMutation = useMutation({
    mutationFn: collaborationApi.markAllRead,
    onSuccess: () => {
      setActionError(null);
      queryClient.invalidateQueries({ queryKey: ["notifications"] });
    },
    onError: () => setActionError("Could not mark notifications as read."),
  });

  const items = notifQuery.data?.items ?? [];
  const unread = notifQuery.data?.unread_count ?? 0;

  return (
    <DashboardLayout
      title="Notifications"
      subtitle="Stay updated on applications, invitations, connections, and account activity."
    >
      <div className="space-y-4">
        {actionError && (
          <div
            role="alert"
            className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700"
          >
            {actionError}
          </div>
        )}
        {notifQuery.isLoading && (
          <p className="text-sm text-slate-500">Loading notifications…</p>
        )}
        {notifQuery.isError && (
          <div
            role="alert"
            className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700"
          >
            <span>Unable to load notifications.</span>
            <Button variant="outline" size="sm" onClick={() => void notifQuery.refetch()}>
              Retry
            </Button>
          </div>
        )}
        {unread > 0 && (
          <div className="flex justify-end">
            <Button
              variant="outline"
              size="sm"
              disabled={readAllMutation.isPending}
              onClick={() => readAllMutation.mutate()}
            >
              <CheckCheck className="h-4 w-4" />
              Mark all as read ({unread})
            </Button>
          </div>
        )}

        <div className="space-y-2.5">
          {!notifQuery.isLoading && !notifQuery.isError && items.length === 0 ? (
            <div className="rounded-xl border border-slate-200 bg-white p-8 text-center text-sm text-slate-500">
              <Bell className="mx-auto mb-2 h-6 w-6 text-slate-300" />
              You&apos;re all caught up.
            </div>
          ) : (
            items.map((n) => (
              <div
                key={n.id}
                className={cn(
                  "flex flex-wrap items-start justify-between gap-3 rounded-xl border p-4",
                  n.is_read
                    ? "border-slate-200 bg-white"
                    : "border-emerald-200 bg-emerald-50/40",
                )}
              >
                <div>
                  <p className="text-sm font-semibold text-navy-900">{n.title}</p>
                  <p className="mt-0.5 text-sm text-slate-600">{n.body}</p>
                </div>
                {!n.is_read && (
                  <Button
                    variant="ghost"
                    size="sm"
                    disabled={readMutation.isPending}
                    onClick={() => readMutation.mutate(n.id)}
                  >
                    Mark read
                  </Button>
                )}
              </div>
            ))
          )}
        </div>
      </div>
    </DashboardLayout>
  );
}
