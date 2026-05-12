import { useState } from "react";
import { Link, Navigate, useNavigate } from "react-router-dom";
import * as authApi from "../api/auth.js";
import { getAccessToken } from "../auth/token.js";

export default function LoginPage() {
  const navigate = useNavigate();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState(null);
  const [loading, setLoading] = useState(false);

  if (getAccessToken()) {
    return <Navigate to="/" replace />;
  }

  async function handleSubmit(e) {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      await authApi.login(username.trim(), password);
      navigate("/", { replace: true });
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="page">
      <h1>Вход</h1>
      <p className="muted">Логин и пароль. Нет аккаунта — зарегистрируйтесь.</p>

      <form className="card" onSubmit={handleSubmit}>
        <div className="stack">
          <label>
            Логин
            <input
              type="text"
              autoComplete="username"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              style={{ width: "100%", marginTop: "0.25rem", padding: "0.4rem" }}
              required
            />
          </label>
          <label>
            Пароль
            <input
              type="password"
              autoComplete="current-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              style={{ width: "100%", marginTop: "0.25rem", padding: "0.4rem" }}
              required
            />
          </label>
          {error && <p className="err">{error}</p>}
          <button type="submit" disabled={loading}>
            {loading ? "Вход…" : "Войти"}
          </button>
        </div>
      </form>

      <p>
        <Link to="/register">Регистрация</Link>
      </p>
    </div>
  );
}
