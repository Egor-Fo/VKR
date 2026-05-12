import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import UserBar from "../components/UserBar.jsx";
import * as metaApi from "../api/meta.js";
import * as quizzesApi from "../api/quizzes.js";

function quizTypeLabel(catalog, id) {
  return catalog?.quiz_types?.find((x) => x.id === id)?.label ?? id;
}

function formatUpdatedAt(iso) {
  if (!iso) return "—";
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? String(iso) : d.toLocaleString();
}

export default function QuizListPage() {
  const navigate = useNavigate();
  const [items, setItems] = useState([]);
  const [catalog, setCatalog] = useState(null);
  const [title, setTitle] = useState("");
  const [quizType, setQuizType] = useState("standard");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  async function load() {
    setError(null);
    setLoading(true);
    try {
      const [list, cat] = await Promise.all([quizzesApi.listQuizzes(), metaApi.getQuizCatalog()]);
      setItems(list);
      setCatalog(cat);
      if (cat?.quiz_types?.length && !cat.quiz_types.some((x) => x.id === quizType)) {
        setQuizType(cat.quiz_types[0].id);
      }
    } catch (e) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    load();
  }, []);

  async function handleCreate(e) {
    e.preventDefault();
    const t = title.trim();
    if (!t) return;
    setError(null);
    try {
      const q = await quizzesApi.createQuiz({ title: t, quiz_type: quizType });
      setTitle("");
      await load();
      navigate(`/quiz/${q.id}`);
    } catch (e) {
      setError(e.message);
    }
  }

  return (
    <div className="page">
      <UserBar />
      <h1>Квизы</h1>
      <p className="muted">Создайте квиз или откройте существующий для редактирования.</p>

      <form className="card" onSubmit={handleCreate}>
        <div className="stack">
          <label>
            Название нового квиза
            <input
              type="text"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="Например: Контрольная неделя 1"
              style={{ width: "100%", marginTop: "0.25rem", padding: "0.4rem" }}
            />
          </label>
          {catalog && (
            <label>
              Тип квиза
              <select
                value={quizType}
                onChange={(e) => setQuizType(e.target.value)}
                style={{ width: "100%", marginTop: "0.25rem", padding: "0.4rem" }}
              >
                {catalog.quiz_types.map((qt) => (
                  <option key={qt.id} value={qt.id}>
                    {qt.label}
                  </option>
                ))}
              </select>
            </label>
          )}
          <button type="submit">Создать</button>
        </div>
      </form>

      {error && <p className="err">{error}</p>}
      {loading && <p className="muted">Загрузка…</p>}

      {!loading && items.length === 0 && <p className="muted">Пока нет ни одного квиза.</p>}

      <ul style={{ listStyle: "none", padding: 0 }}>
        {items.map((q) => (
          <li key={q.id} className="card">
            <Link to={`/quiz/${q.id}`}>{q.title}</Link>
            <div
              className="muted"
              style={{
                marginTop: "0.5rem",
                fontSize: "0.9rem",
                display: "flex",
                flexWrap: "wrap",
                gap: "0.65rem 1rem",
                alignItems: "baseline",
              }}
            >
              <span>{quizTypeLabel(catalog, q.quiz_type)}</span>
              <span>
                Вопросов: <strong>{q.question_count ?? 0}</strong>
              </span>
              <span>Изменён: {formatUpdatedAt(q.updated_at)}</span>
            </div>
          </li>
        ))}
      </ul>
    </div>
  );
}
