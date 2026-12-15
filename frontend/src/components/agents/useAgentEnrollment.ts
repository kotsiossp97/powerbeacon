import { useCallback, useEffect, useState } from "react";
import { configApi } from "@/api/config";
import type { AgentEnrollment } from "@/types";

/**
 * Loads the key agents need to register. Users who may not see it
 * (anyone below admin) get `forbidden` instead of an error.
 */
export const useAgentEnrollment = () => {
  const [enrollment, setEnrollment] = useState<AgentEnrollment | null>(null);
  const [loading, setLoading] = useState(true);
  const [forbidden, setForbidden] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    configApi
      .getAgentEnrollment()
      .then((response) => {
        if (!cancelled) setEnrollment(response.data);
      })
      .catch((err: { response?: { status?: number } }) => {
        if (cancelled) return;
        if (err.response?.status === 403) {
          setForbidden(true);
        } else {
          setError("Failed to load the agent enrollment key");
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const rotate = useCallback(async () => {
    const response = await configApi.rotateAgentEnrollment();
    setEnrollment(response.data);
    return response.data;
  }, []);

  return { enrollment, loading, forbidden, error, rotate };
};
