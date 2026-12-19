import axios from "axios";

// Backend URL from Vercel environment variables
const BACKEND_URL = (
  import.meta.env.VITE_API_BASE_URL ||
  "https://insider-threat-backend-x8m2.onrender.com"
)
  .trim()
  .replace(/\/+$/, "");

// Automatically handle /api prefix
const API_BASE_URL = BACKEND_URL.endsWith("/api")
  ? BACKEND_URL
  : `${BACKEND_URL}/api`;

// Create Axios instance
const api = axios.create({
  baseURL: API_BASE_URL,
  timeout: 90000,
});

// Request interceptor
api.interceptors.request.use(
  (config) => {
    const token = localStorage.getItem("token");

    if (token) {
      config.headers.Authorization = `Bearer ${token}`;
    }

    return config;
  },
  (error) => Promise.reject(error),
);

// Clear expired authentication data
const clearSession = () => {
  localStorage.removeItem("token");
  localStorage.removeItem("refresh_token");

  if (
    !window.location.pathname.includes("/login") &&
    !window.location.pathname.includes("/register")
  ) {
    window.location.href = "/login";
  }
};

// Prevent multiple simultaneous token refresh requests
let refreshPromise = null;

// Response interceptor
api.interceptors.response.use(
  (response) => response,

  async (error) => {
    const originalRequest = error.config;

    // Handle network errors
    if (!error.response) {
      console.error("Backend connection failed:", error.message);

      return Promise.reject(error);
    }

    // Handle expired access tokens
    if (
      error.response.status === 401 &&
      originalRequest &&
      !originalRequest._retry &&
      originalRequest.headers?.Authorization
    ) {
      originalRequest._retry = true;

      const refresh = localStorage.getItem("refresh_token");

      if (!refresh) {
        clearSession();
        return Promise.reject(error);
      }

      try {
        if (!refreshPromise) {
          refreshPromise = axios
            .post(
              `${API_BASE_URL}/auth/refresh-token`,
              {
                refresh_token: refresh,
              },
              {
                timeout: 90000,
              },
            )
            .then((res) => {
              const newToken = res.data.access_token;

              if (!newToken) {
                throw new Error("Missing access token");
              }

              localStorage.setItem("token", newToken);

              if (res.data.refresh_token) {
                localStorage.setItem("refresh_token", res.data.refresh_token);
              }

              return newToken;
            })
            .finally(() => {
              refreshPromise = null;
            });
        }

        const newToken = await refreshPromise;

        originalRequest.headers.Authorization = `Bearer ${newToken}`;

        return api(originalRequest);
      } catch (refreshError) {
        // Clear session only when refresh credentials are rejected
        if ([400, 401, 403].includes(refreshError.response?.status)) {
          clearSession();
        }

        return Promise.reject(refreshError);
      }
    }

    return Promise.reject(error);
  },
);

export default api;
