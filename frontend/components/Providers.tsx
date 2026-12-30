"use client";

import { QueryCache, QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useState } from "react";
import { ApiError } from "@/lib/api";

export function Providers({ children }: { children: React.ReactNode }) {
  const [client] = useState(() => {
    const created: QueryClient = new QueryClient({
      queryCache: new QueryCache({
        // The session ended while a page was open: re-checking who is signed in sends them to the sign-in page.
        onError: (error, q) => {
          if (error instanceof ApiError && error.status === 401 && q.queryKey[0] !== "me") {
            created.invalidateQueries({ queryKey: ["me"] });
          }
        },
      }),
      defaultOptions: {
        queries: {
          staleTime: 30_000,
          retry: (count, error) => count < 2 && !(error instanceof ApiError && error.status >= 400 && error.status < 500),
        },
      },
    });
    return created;
  });
  return <QueryClientProvider client={client}>{children}</QueryClientProvider>;
}
