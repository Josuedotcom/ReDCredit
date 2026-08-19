import { QueryClientProvider } from "@tanstack/react-query";

import { Login } from "@/features/login/Login";
import { useIsAuthenticated } from "@/shared/auth";
import { queryClient } from "@/shared/queryClient";
import { Shell } from "@/shared/Shell";

/**
 * No client-side router (ARCHITECTURE-SPINE.md > Consistency Conventions):
 * a token in `localStorage` is the entire gate between Login and the app
 * shell. `useIsAuthenticated` is reactive (AD-11's single 401 interceptor
 * clears the token, which flips this straight back to Login).
 */
function Gate() {
  const isAuthenticated = useIsAuthenticated();
  return isAuthenticated ? <Shell /> : <Login />;
}

export function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <Gate />
    </QueryClientProvider>
  );
}

export default App;
