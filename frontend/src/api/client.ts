import axios from "axios";

const TOKEN_KEY = "foodloop.token";

export const tokenStore = {
  get: () => localStorage.getItem(TOKEN_KEY),
  set: (token: string) => localStorage.setItem(TOKEN_KEY, token),
  clear: () => localStorage.removeItem(TOKEN_KEY),
};

export const http = axios.create({ baseURL: "/api/v1", timeout: 15_000 });

let onSessionExpired = () => {};
export function setSessionExpiredHandler(handler: () => void) {
  onSessionExpired = handler;
}

http.interceptors.request.use((config) => {
  const token = tokenStore.get();
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});

http.interceptors.response.use(undefined, (error) => {
  // A 401 with a stored token means the session ended; a failed sign-in has no token.
  if (axios.isAxiosError(error) && error.response?.status === 401 && tokenStore.get()) {
    tokenStore.clear();
    onSessionExpired();
  }
  return Promise.reject(error);
});

interface ValidationIssue {
  loc: (string | number)[];
  msg: string;
}

/** Turn any request failure into a sentence a shop owner can act on. */
export function errorMessage(error: unknown): string {
  if (!axios.isAxiosError(error)) return "Something went wrong.";
  if (error.code === "ECONNABORTED" || error.code === "ETIMEDOUT") {
    return "The server took too long to answer. Check whether it worked before trying again.";
  }
  const detail: unknown = error.response?.data?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return (detail as ValidationIssue[])
      .map(({ loc, msg }) => {
        const field = loc.filter((part) => part !== "body").join(" ");
        return field ? `${field.replaceAll("_", " ")}: ${msg}` : msg;
      })
      .join("; ");
  }
  if (!error.response) return "Cannot reach the server.";
  // Answered by something in front of the application, so there is no explanation to show.
  const { status } = error.response;
  if (status === 413) return "That file is too large.";
  if (status >= 502 && status <= 504) return "The server is unavailable. Try again shortly.";
  return "The server could not complete the request.";
}
