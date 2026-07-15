import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MotionConfig } from "framer-motion";
import { RouterProvider } from "react-router-dom";
import { router } from "./router";
import { CurrentUserProvider } from "@/admin/auth";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: { retry: 1, refetchOnWindowFocus: false },
  },
});

export function App() {
  return (
    <QueryClientProvider client={queryClient}>
      {/* 全局尊重 prefers-reduced-motion */}
      <MotionConfig reducedMotion="user">
        <CurrentUserProvider>
          <RouterProvider router={router} />
        </CurrentUserProvider>
      </MotionConfig>
    </QueryClientProvider>
  );
}
