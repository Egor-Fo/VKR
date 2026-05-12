import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import * as authApi from "../api/auth.js";

export default function UserBar() {
  const navigate = useNavigate();
  const [user, setUser] = useState(null);

  useEffect(() => {
    let cancelled = false;
    authApi
      .me()
      .then((u) => {
        if (!cancelled) setUser(u);
      })
      .catch(() => {
        if (!cancelled) setUser(null);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  function handleLogout() {
    authApi.logout();
    navigate("/login", { replace: true });
  }

  return (
    <div className="user-bar row" style={{ justifyContent: "flex-end", marginBottom: "1rem", gap: "0.75rem" }}>
      {user && (
        <span className="muted">
          Вы вошли как <strong>{user.username}</strong>
        </span>
      )}
      <button type="button" onClick={handleLogout}>
        Выйти
      </button>
    </div>
  );
}
