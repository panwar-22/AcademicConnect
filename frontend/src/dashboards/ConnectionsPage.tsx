import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Lock, Mail } from "lucide-react";
import { DashboardLayout } from "@/components/shared/DashboardLayout";
import { Button } from "@/components/ui/button";
import { ApiError } from "@/services/apiClient";
import { collaborationApi } from "@/services/collaborationApi";
import type { ConnectionStatus } from "@/types/api";

export function ConnectionsPage() {
  const queryClient = useQueryClient();
  const [actionError, setActionError] = useState<string | null>(null);
  const connsQuery = useQuery({
    queryKey: ["connections"],
    queryFn: collaborationApi.connections,
  });

  const respondMutation = useMutation({
    mutationFn: ({ id, status }: { id: string; status: ConnectionStatus }) =>
      collaborationApi.respondConnection(id, status),
    onSuccess: async () => {
      setActionError(null);
      await queryClient.invalidateQueries({ queryKey: ["connections"] });
      await queryClient.invalidateQueries({ queryKey: ["notifications"] });
    },
    onError: (err) => {
      setActionError(
        err instanceof ApiError ? err.message : "Could not update connection request.",
      );
    },
  });

  return (
    <DashboardLayout
      title="Connections"
      subtitle="Contact emails are strictly hidden until a connection request is mutually accepted."
    >
      <div className="space-y-3">
        {actionError && (
          <div
            role="alert"
            className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700"
          >
            {actionError}
          </div>
        )}
        {connsQuery.isLoading && (
          <p className="text-sm text-slate-500">Loading connections…</p>
        )}
        {connsQuery.isError && (
          <div
            role="alert"
            className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700"
          >
            <span>Unable to load connections.</span>
            <Button variant="outline" size="sm" onClick={() => void connsQuery.refetch()}>
              Retry
            </Button>
          </div>
        )}
        {!connsQuery.isLoading && !connsQuery.isError && (connsQuery.data ?? []).length === 0 ? (
          <div className="rounded-xl border border-slate-200 bg-white p-8 text-center text-sm text-slate-500">
            No connection requests yet.
          </div>
        ) : (
          (connsQuery.data ?? []).map((conn) => (
            <div
              key={conn.id}
              className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-slate-200 bg-white p-5"
            >
              <div>
                <p className="font-semibold text-navy-900">
                  {conn.peer_name}{" "}
                  <span className="ml-2 rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-medium text-slate-600">
                    {conn.status}
                  </span>
                </p>
                {conn.peer_email ? (
                  <p className="mt-1 inline-flex items-center gap-1.5 text-sm text-emerald-700">
                    <Mail className="h-4 w-4" />
                    {conn.peer_email}
                  </p>
                ) : (
                  <p className="mt-1 inline-flex items-center gap-1.5 text-xs text-slate-500">
                    <Lock className="h-3.5 w-3.5" />
                    Contact email hidden until accepted
                  </p>
                )}
              </div>
              {conn.direction === "RECEIVED" && conn.status === "PENDING" && (
                <div className="flex gap-2">
                  <Button
                    variant="accent"
                    size="sm"
                    disabled={respondMutation.isPending}
                    onClick={() => respondMutation.mutate({ id: conn.id, status: "ACCEPTED" })}
                  >
                    Accept
                  </Button>
                  <Button
                    variant="outline"
                    size="sm"
                    disabled={respondMutation.isPending}
                    onClick={() => respondMutation.mutate({ id: conn.id, status: "REJECTED" })}
                  >
                    Reject
                  </Button>
                </div>
              )}
            </div>
          ))
        )}
      </div>
    </DashboardLayout>
  );
}
