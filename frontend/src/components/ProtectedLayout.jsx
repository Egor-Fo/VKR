import { Navigate, Outlet } from "react-router-dom";
import { getAccessToken } from "../auth/token.js";

export default function ProtectedLayout() {
  if (!getAccessToken()) {
    return <Navigate to="/login" replace />;
  }
  return <Outlet />;
}
