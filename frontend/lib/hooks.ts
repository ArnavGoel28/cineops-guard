"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { createContext, useContext } from "react";
import { api, query, type Job, type Me, type Production, type SafetyRule, type Scene } from "./api";

export const useMe = () => useQuery({ queryKey: ["me"], queryFn: () => api<Me>("/auth/me"), retry: false, staleTime: 60_000 });

/** For showing or hiding buttons. The API makes the real decision. */
export function useCan() {
  const { data } = useMe();
  return (permission: string) => data?.permissions.includes(permission) ?? false;
}

export const ProductionContext = createContext<{ production: Production; select: (id: string) => void } | null>(null);
export function useProduction() {
  const value = useContext(ProductionContext);
  if (!value) throw new Error("useProduction needs an open production");
  return value.production;
}

export const useProductions = () =>
  useQuery({ queryKey: ["productions"], queryFn: () => api<Production[]>("/productions") });

export function useScenes() {
  const { id } = useProduction();
  return useQuery({
    queryKey: ["scenes", id],
    queryFn: async () => {
      const all: Scene[] = [];
      for (;;) {
        const page = await api<Scene[]>(`/scenes${query({ production_id: id, limit: 500, offset: all.length })}`);
        all.push(...page);
        if (page.length < 500) return all;
      }
    },
  });
}

export const useRules = () => useQuery({ queryKey: ["rules"], queryFn: () => api<SafetyRule[]>("/safety-rules") });

export function useJob<T>(id: string | null | undefined) {
  return useQuery({
    queryKey: ["job", id],
    queryFn: () => api<Job<T>>(`/jobs/${id}`),
    enabled: Boolean(id),
    refetchInterval: (q) => (q.state.data && ["complete", "failed"].includes(q.state.data.status) ? false : 2000),
  });
}

/** A change that refreshes everything on screen when it succeeds. */
export function useChange<TInput = void, TResult = unknown>(
  change: (input: TInput) => Promise<TResult>, onSuccess?: (result: TResult) => void,
) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: change,
    onSuccess: async (result) => {
      onSuccess?.(result);
      await client.invalidateQueries();
    },
  });
}
