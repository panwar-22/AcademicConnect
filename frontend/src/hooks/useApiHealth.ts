import { useQuery } from "@tanstack/react-query";
import { fetchApiHealth } from "@/services/apiClient";

export function useApiHealth() {
  return useQuery({
    queryKey: ["system", "health"],
    queryFn: fetchApiHealth,
    retry: 0,
  });
}
