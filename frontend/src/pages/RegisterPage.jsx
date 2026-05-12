import { useState } from "react";
import { Link, Navigate, useNavigate } from "react-router-dom";
import * as authApi from "../api/auth.js";
import { getAccessToken } from "../auth/token.js";

export default function RegisterPage() {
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
      await authApi.register(username.trim(), password);
      navigate("/", { replace: true });
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="page">
      <h1>Регистрация</h1>
      <p className="muted">Логин: буквы, цифры, символы _ и -. Пароль: не меньше 6 символов.</p>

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
              minLength={3}
              pattern="[a-zA-Z0-9_-]+"
              title="Буквы, цифры, подчёркивание, дефис"
            />
          </label>
          <label>
            Пароль
            <input
              type="password"
              autoComplete="new-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              style={{ width: "100%", marginTop: "0.25rem", padding: "0.4rem" }}
              required
              minLength={6}
            />
          </label>
          {error && <p className="err">{error}</p>}
          <button type="submit" disabled={loading}>
            {loading ? "Создание…" : "Создать аккаунт"}
          </button>
        </div>
      </form>

      <p>
        <Link to="/login">Уже есть аккаунт</Link>
      </p>
    </div>
  );
}
