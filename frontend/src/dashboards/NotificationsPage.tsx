import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bell, CheckCheck } from "lucide-react";
import { DashboardLayout } from "@/components/shared/DashboardLayout";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import { collaborationApi } from "@/services/collaborationApi";

export function NotificationsPage() {
  const queryClient = useQueryClient();
  const notifQuery = useQuery({
    queryKey: ["notifications"],
    queryFn: collaborationApi.notifications,
  });

  const readMutation = useMutation({
    mutationFn: (id: string) => collaborationApi.markRead(id),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["notifications"] }),
  });

  const readAllMutation = useMutation({
    mutationFn: collaborationApi.markAllRead,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["notifications"] }),
  });

  const items = notifQuery.data?.items ?? [];
  const unread = notifQuery.data?.unread_count ?? 0;

  return (
    <DashboardLayout
      title="Notifications"
      subtitle="Stay updated on applications, invitations, connections, and account activity."
    >
      <div className="space-y-4">
        {unread > 0 && (
          <div className="flex justify-end">
            <Button variant="outline" size="sm" onClick={() => readAllMutation.mutate()}>
              <CheckCheck className="h-4 w-4" />
              Mark all as read ({unread})
            </Button>
          </div>
        )}

        <div className="space-y-2.5">
          {items.length === 0 ? (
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
