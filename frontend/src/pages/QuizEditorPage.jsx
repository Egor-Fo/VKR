import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { absMediaUrl } from "../api/client.js";
import LiveHostPanel from "../components/LiveHostPanel.jsx";
import UserBar from "../components/UserBar.jsx";
import * as answersApi from "../api/answers.js";
import * as metaApi from "../api/meta.js";
import * as questionsApi from "../api/questions.js";
import * as quizzesApi from "../api/quizzes.js";

function aiHistoryStorageKey(quizId) {
  return `quiz-ai-history-${quizId}`;
}

function questionTypeOptions(catalog, quizTypeId) {
  if (!catalog?.quiz_types) return [];
  return catalog.quiz_types.find((x) => x.id === quizTypeId)?.question_types ?? [];
}

function quizTypeLabel(catalog, quizTypeId) {
  return catalog?.quiz_types?.find((x) => x.id === quizTypeId)?.label ?? quizTypeId;
}

function normalizeQuizTypeId(raw) {
  const t = String(raw ?? "standard").trim().toLowerCase();
  return t || "standard";
}

function isAiEnabledForQuizType(quizTypeRaw) {
  const t = normalizeQuizTypeId(quizTypeRaw);
  return t === "standard" || t === "jeopardy";
}

export default function QuizEditorPage() {
  const { quizId } = useParams();
  const navigate = useNavigate();
  const id = Number(quizId);

  const [quiz, setQuiz] = useState(null);
  const [catalog, setCatalog] = useState(null);
  const [titleDraft, setTitleDraft] = useState("");
  const [quizTypeDraft, setQuizTypeDraft] = useState("standard");
  const [newQuestionType, setNewQuestionType] = useState("mcq");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [aiModalOpen, setAiModalOpen] = useState(false);
  const [aiPrompt, setAiPrompt] = useState("");
  const [aiSourceUrl, setAiSourceUrl] = useState("");
  const [aiFiles, setAiFiles] = useState([]);
  const [aiLoading, setAiLoading] = useState(false);
  const [aiHistory, setAiHistory] = useState([]);
  const [draggedQuestionId, setDraggedQuestionId] = useState(null);
  const [jeopardyRound, setJeopardyRound] = useState("Раунд 1");
  const [jeopardyCategory, setJeopardyCategory] = useState("Тема");

  const loadAiHistory = useCallback(() => {
    if (!Number.isFinite(id)) return;
    try {
      const raw = sessionStorage.getItem(aiHistoryStorageKey(id));
      if (raw) setAiHistory(JSON.parse(raw));
    } catch {
      void 0;
    }
  }, [id]);

  const appendAiHistory = useCallback(
    (entry) => {
      setAiHistory((prev) => {
        const next = [entry, ...prev];
        try {
          sessionStorage.setItem(aiHistoryStorageKey(id), JSON.stringify(next));
        } catch {
          void 0;
        }
        return next;
      });
    },
    [id],
  );

  const refresh = useCallback(async () => {
    if (!Number.isFinite(id)) return;
    setError(null);
    try {
      const [data, cat] = await Promise.all([quizzesApi.getQuiz(id), metaApi.getQuizCatalog()]);
      setQuiz(data);
      setCatalog(cat);
      setTitleDraft(data.title);
      setQuizTypeDraft(data.quiz_type || "standard");
      const opts = questionTypeOptions(cat, normalizeQuizTypeId(data.quiz_type));
      if (opts.length) {
        setNewQuestionType((prev) => (opts.some((o) => o.id === prev) ? prev : opts[0].id));
      }
    } catch (e) {
      setError(e.message);
    }
  }, [id]);

  useEffect(() => {
    if (!Number.isFinite(id)) return;
    setLoading(true);
    refresh().finally(() => setLoading(false));
  }, [id, refresh]);

  useEffect(() => {
    loadAiHistory();
  }, [loadAiHistory]);

  useEffect(() => {
    if (!aiModalOpen) return;
    function onKey(e) {
      if (e.key === "Escape") setAiModalOpen(false);
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [aiModalOpen]);

  async function saveTitle() {
    setError(null);
    try {
      await quizzesApi.updateQuiz(id, { title: titleDraft.trim() || quiz.title });
      await refresh();
    } catch (e) {
      setError(e.message);
    }
  }

  async function saveQuizType(next) {
    if (!quiz || quiz.structure.questions.length > 0) return;
    setError(null);
    try {
      await quizzesApi.updateQuiz(id, { quiz_type: next });
      await refresh();
    } catch (e) {
      setError(e.message);
    }
  }

  async function addQuestion() {
    setError(null);
    const qt = normalizeQuizTypeId(quiz.quiz_type);
    const opts = questionTypeOptions(catalog, qt);
    const qType = qt === "standard" ? newQuestionType : opts[0]?.id || "mcq";
    try {
      const payload = { text: "Новый вопрос", type: qType, difficulty: "medium" };
      if (qt === "jeopardy") {
        payload.round_title = jeopardyRound.trim() || "Раунд 1";
        payload.category_title = jeopardyCategory.trim() || "Тема";
      }
      await questionsApi.createQuestion(id, payload);
      await refresh();
      window.scrollTo({ top: 0, behavior: "smooth" });
    } catch (e) {
      setError(e.message);
    }
  }

  async function changeQuestionKind(questionId, nextType) {
    setError(null);
    try {
      await questionsApi.updateQuestion(id, questionId, { type: nextType });
      await refresh();
    } catch (e) {
      setError(e.message);
    }
  }

  async function updateQuestionPrompt(questionId, text) {
    setError(null);
    try {
      await questionsApi.updateQuestion(id, questionId, { text });
      await refresh();
    } catch (e) {
      setError(e.message);
    }
  }

  async function updateJeopardyPoints(questionId, points) {
    setError(null);
    try {
      await questionsApi.updateQuestion(id, questionId, { points });
      await refresh();
    } catch (e) {
      setError(e.message);
    }
  }

  async function updateJeopardyMeta(questionId, fields) {
    setError(null);
    try {
      await questionsApi.updateQuestion(id, questionId, fields);
      await refresh();
    } catch (e) {
      setError(e.message);
    }
  }

  async function removeQuestion(questionId) {
    if (!window.confirm("Удалить этот вопрос?")) return;
    setError(null);
    try {
      await questionsApi.deleteQuestion(id, questionId);
      await refresh();
    } catch (e) {
      setError(e.message);
    }
  }

  async function addAnswer(questionId) {
    setError(null);
    try {
      await answersApi.createAnswer(id, questionId, { text: "Ответ", is_correct: false });
      await refresh();
    } catch (e) {
      setError(e.message);
    }
  }

  async function updateAnswerText(questionId, answerId, text) {
    setError(null);
    try {
      await answersApi.updateAnswer(id, questionId, answerId, { text });
      await refresh();
    } catch (e) {
      setError(e.message);
    }
  }

  async function updateAnswerPoints(questionId, answerId, points) {
    setError(null);
    try {
      await answersApi.updateAnswer(id, questionId, answerId, { points });
      await refresh();
    } catch (e) {
      setError(e.message);
    }
  }

  async function setCorrectAnswer(questionId, answerId, checked) {
    setError(null);
    try {
      await answersApi.updateAnswer(id, questionId, answerId, { is_correct: checked });
      await refresh();
    } catch (e) {
      setError(e.message);
    }
  }

  async function uploadQuestionImageFile(questionId, file) {
    setError(null);
    try {
      await questionsApi.uploadQuestionImage(id, questionId, file);
      await refresh();
    } catch (e) {
      setError(e.message);
    }
  }

  async function removeQuestionImage(questionId) {
    setError(null);
    try {
      await questionsApi.clearQuestionImage(id, questionId);
      await refresh();
    } catch (e) {
      setError(e.message);
    }
  }

  async function removeAnswer(questionId, answerId) {
    setError(null);
    try {
      await answersApi.deleteAnswer(id, questionId, answerId);
      await refresh();
    } catch (e) {
      setError(e.message);
    }
  }

  async function generateWithAI() {
    if (!aiPrompt.trim()) return;
    setError(null);
    setAiLoading(true);
    try {
      const promptText = aiPrompt.trim();
      const usedFiles = aiFiles.map((f) => f.name);
      const result = await quizzesApi.aiGenerateQuestions(id, promptText, aiFiles, aiSourceUrl);
      appendAiHistory({
        id: crypto.randomUUID(),
        prompt: promptText,
        files: usedFiles,
        url: aiSourceUrl.trim() || undefined,
        added: result.questions_added ?? 0,
        timestamp: new Date().toLocaleString(),
      });
      setAiPrompt("");
      setAiSourceUrl("");
      setAiFiles([]);
      await refresh();
    } catch (e) {
      setError(e.message);
    } finally {
      setAiLoading(false);
    }
  }

  async function reorderQuestions(fromId, toId) {
    if (!quiz || fromId === toId) return;
    const questions = [...quiz.structure.questions];
    const fromIdx = questions.findIndex((q) => q.id === fromId);
    const toIdx = questions.findIndex((q) => q.id === toId);
    if (fromIdx < 0 || toIdx < 0) return;
    const [moved] = questions.splice(fromIdx, 1);
    questions.splice(toIdx, 0, moved);
    setError(null);
    try {
      const updated = await quizzesApi.updateQuizStructure(id, { questions });
      setQuiz(updated);
    } catch (e) {
      setError(e.message);
      await refresh();
    }
  }

  async function deleteQuiz() {
    if (!window.confirm("Удалить весь квиз?")) return;
    setError(null);
    try {
      await quizzesApi.deleteQuiz(id);
      navigate("/");
    } catch (e) {
      setError(e.message);
    }
  }

  const canChangeQuizType = quiz && quiz.structure.questions.length === 0;
  const allowAi = isAiEnabledForQuizType(quiz?.quiz_type);
  const qTypesForQuiz = questionTypeOptions(catalog, normalizeQuizTypeId(quiz?.quiz_type));

  const displayQuestions = useMemo(() => {
    const list = quiz?.structure?.questions ?? [];
    if (normalizeQuizTypeId(quiz?.quiz_type) !== "jeopardy") return list;
    return [...list].sort((a, b) => {
      const r = (a.round_title || "Раунд 1").localeCompare(b.round_title || "Раунд 1", "ru");
      if (r !== 0) return r;
      const c = (a.category_title || "Тема").localeCompare(b.category_title || "Тема", "ru");
      if (c !== 0) return c;
      return (a.points ?? 0) - (b.points ?? 0);
    });
  }, [quiz]);

  const jeopardyDrag = normalizeQuizTypeId(quiz?.quiz_type) !== "jeopardy";

  if (!Number.isFinite(id)) {
    return (
      <div className="page">
        <p className="err">Некорректный id квиза.</p>
        <Link to="/">На список</Link>
      </div>
    );
  }

  return (
    <div className="page">
      <UserBar />
      <p>
        <Link to="/">← Все квизы</Link>
      </p>

      {loading && <p className="muted">Загрузка…</p>}
      {error && <p className="err">{error}</p>}

      {quiz && (
        <>
          <div className="card">
            <h1 style={{ marginTop: 0 }}>Редактирование квиза</h1>
            <p className="muted" style={{ marginTop: 0 }}>
              Тип: <strong>{quizTypeLabel(catalog, normalizeQuizTypeId(quiz.quiz_type))}</strong>
            </p>
            <div className="stack">
              <label>
                Название
                <input
                  type="text"
                  value={titleDraft}
                  onChange={(e) => setTitleDraft(e.target.value)}
                  style={{ width: "100%", marginTop: "0.25rem", padding: "0.4rem" }}
                />
              </label>
              {canChangeQuizType && catalog && (
                <label>
                  Тип квиза (только пока нет вопросов)
                  <select
                    value={quizTypeDraft}
                    onChange={(e) => {
                      const v = e.target.value;
                      setQuizTypeDraft(v);
                      saveQuizType(v);
                    }}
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
              <div className="row">
                <button
                  type="button"
                  className="icon-btn"
                  onClick={saveTitle}
                  onMouseDown={(e) => e.stopPropagation()}
                  title="Сохранить название"
                >
                  ✓
                </button>
                <button
                  type="button"
                  className="icon-btn"
                  onClick={() => allowAi && setAiModalOpen(true)}
                  onMouseDown={(e) => e.stopPropagation()}
                  title={allowAi ? "ИИ: сгенерировать вопросы" : "ИИ недоступен для «100 к 1»"}
                  disabled={!allowAi}
                  style={{ opacity: allowAi ? 1 : 0.4 }}
                >
                  ✨
                </button>
                <button
                  type="button"
                  className="icon-btn"
                  onClick={deleteQuiz}
                  onMouseDown={(e) => e.stopPropagation()}
                  title="Удалить квиз"
                >
                  🗑
                </button>
              </div>
            </div>
          </div>

          <LiveHostPanel quizId={id} quizTitle={quiz.title} questionCount={quiz.structure?.questions?.length ?? 0} />

          {normalizeQuizTypeId(quiz.quiz_type) === "jeopardy" && (
            <div className="card" style={{ marginBottom: "1rem", background: "var(--card-alt, rgba(0,0,0,0.03))" }}>
              <div className="row" style={{ justifyContent: "space-between", alignItems: "flex-start", flexWrap: "wrap", gap: "0.75rem" }}>
                <strong>Новые вопросы</strong>
                <button
                  type="button"
                  className="icon-btn"
                  onClick={() => setAiModalOpen(true)}
                  onMouseDown={(e) => e.stopPropagation()}
                  title="ИИ: вопросы для «Своя игра»"
                  style={{ width: "auto", minWidth: "2rem", padding: "0 0.6rem", gap: "0.35rem" }}
                >
                  ✨ <span style={{ fontSize: "0.85rem", whiteSpace: "nowrap" }}>ИИ</span>
                </button>
              </div>
              <p className="muted" style={{ margin: "0.35rem 0 0.5rem", fontSize: "0.9rem" }}>
                Укажите раунд и тему для таблицы. Список ниже: раунд → тема → номинал (перетаскивание отключено).
              </p>
              <div className="row" style={{ gap: "1rem", flexWrap: "wrap" }}>
                <label style={{ flex: "1 1 10rem" }}>
                  Раунд
                  <input
                    value={jeopardyRound}
                    onChange={(e) => setJeopardyRound(e.target.value)}
                    placeholder="Раунд 1"
                    style={{ display: "block", width: "100%", marginTop: "0.25rem", padding: "0.4rem" }}
                  />
                </label>
                <label style={{ flex: "1 1 10rem" }}>
                  Тема
                  <input
                    value={jeopardyCategory}
                    onChange={(e) => setJeopardyCategory(e.target.value)}
                    placeholder="Название темы"
                    style={{ display: "block", width: "100%", marginTop: "0.25rem", padding: "0.4rem" }}
                  />
                </label>
              </div>
            </div>
          )}

          <div className="row" style={{ marginBottom: "1rem", flexWrap: "wrap", gap: "0.5rem" }}>
            {normalizeQuizTypeId(quiz.quiz_type) === "standard" && qTypesForQuiz.length > 0 && (
              <label className="muted" style={{ display: "flex", alignItems: "center", gap: "0.35rem" }}>
                Тип нового вопроса
                <select
                  value={newQuestionType}
                  onChange={(e) => setNewQuestionType(e.target.value)}
                  style={{ padding: "0.35rem" }}
                >
                  {qTypesForQuiz.map((o) => (
                    <option key={o.id} value={o.id}>
                      {o.label}
                    </option>
                  ))}
                </select>
              </label>
            )}
            <button
              type="button"
              className="icon-btn"
              onClick={addQuestion}
              onMouseDown={(e) => e.stopPropagation()}
              title="Добавить вопрос"
            >
              +
            </button>
            {jeopardyDrag && <span className="muted">Перетащите карточку вопроса, чтобы изменить порядок</span>}
          </div>

          {displayQuestions.map((q) => (
            <div
              key={q.id}
              className={`card ${draggedQuestionId === q.id ? "dragging" : ""}`}
              draggable={jeopardyDrag}
              onDragStart={() => jeopardyDrag && setDraggedQuestionId(q.id)}
              onDragOver={(e) => e.preventDefault()}
              onDrop={() => {
                if (!jeopardyDrag) return;
                const fromId = draggedQuestionId;
                setDraggedQuestionId(null);
                if (fromId) reorderQuestions(fromId, q.id);
              }}
              onDragEnd={() => setDraggedQuestionId(null)}
            >
              <div className="row" style={{ justifyContent: "space-between", flexWrap: "wrap", gap: "0.5rem" }}>
                <strong>↕ Вопрос</strong>
                <div className="row" style={{ gap: "0.5rem", flexWrap: "wrap" }}>
                  {normalizeQuizTypeId(quiz.quiz_type) === "standard" && qTypesForQuiz.length > 1 && (
                    <select
                      value={q.type}
                      onChange={(e) => changeQuestionKind(q.id, e.target.value)}
                      onMouseDown={(e) => e.stopPropagation()}
                      style={{ padding: "0.35rem" }}
                    >
                      {qTypesForQuiz.map((o) => (
                        <option key={o.id} value={o.id}>
                          {o.label}
                        </option>
                      ))}
                    </select>
                  )}
                  {normalizeQuizTypeId(quiz.quiz_type) !== "standard" && qTypesForQuiz[0] && (
                    <span className="muted" style={{ fontSize: "0.9rem" }}>
                      {qTypesForQuiz[0].label}
                    </span>
                  )}
                  <button
                    type="button"
                    className="icon-btn"
                    onClick={() => removeQuestion(q.id)}
                    onMouseDown={(e) => e.stopPropagation()}
                    title="Удалить вопрос"
                  >
                    🗑
                  </button>
                </div>
              </div>
              <textarea
                defaultValue={q.text}
                key={`${q.id}-${q.text}`}
                rows={3}
                style={{ width: "100%", marginTop: "0.5rem", padding: "0.4rem" }}
                onBlur={(e) => {
                  const next = e.target.value.trim();
                  if (next && next !== q.text) updateQuestionPrompt(q.id, next);
                }}
              />

              <div
                className="row"
                style={{ marginTop: "0.5rem", gap: "0.5rem", alignItems: "center", flexWrap: "wrap" }}
              >
                {q.image_url ? (
                  <img
                    src={absMediaUrl(q.image_url)}
                    alt=""
                    style={{
                      maxWidth: "100%",
                      maxHeight: "14rem",
                      objectFit: "contain",
                      borderRadius: "6px",
                      border: "1px solid var(--border, #ddd)",
                    }}
                  />
                ) : null}
                <input
                  type="file"
                  accept="image/jpeg,image/png,image/webp,image/gif"
                  id={`qimg-in-${q.id}`}
                  style={{ display: "none" }}
                  onChange={(e) => {
                    const f = e.target.files?.[0];
                    e.target.value = "";
                    if (f) uploadQuestionImageFile(q.id, f);
                  }}
                />
                <label htmlFor={`qimg-in-${q.id}`} className="muted" style={{ cursor: "pointer", textDecoration: "underline" }}>
                  {q.image_url ? "Заменить картинку" : "Прикрепить картинку"}
                </label>
                {q.image_url ? (
                  <button
                    type="button"
                    className="icon-btn"
                    onClick={() => removeQuestionImage(q.id)}
                    onMouseDown={(e) => e.stopPropagation()}
                    title="Убрать картинку"
                  >
                    ⊗
                  </button>
                ) : null}
              </div>

              {q.type === "jeopardy" && (
                <div style={{ marginTop: "0.75rem" }}>
                  <div className="row" style={{ flexWrap: "wrap", gap: "0.75rem 1rem", alignItems: "flex-end" }}>
                    <label style={{ flex: "1 1 8rem" }}>
                      Раунд
                      <input
                        type="text"
                        defaultValue={q.round_title || "Раунд 1"}
                        key={`rt-${q.id}-${q.round_title}`}
                        style={{ display: "block", width: "100%", marginTop: "0.25rem", padding: "0.35rem" }}
                        onBlur={(e) => {
                          const v = e.target.value.trim() || "Раунд 1";
                          const prev = (q.round_title || "Раунд 1").trim();
                          if (v !== prev) updateJeopardyMeta(q.id, { round_title: v });
                        }}
                      />
                    </label>
                    <label style={{ flex: "1 1 8rem" }}>
                      Тема
                      <input
                        type="text"
                        defaultValue={q.category_title || "Тема"}
                        key={`ct-${q.id}-${q.category_title}`}
                        style={{ display: "block", width: "100%", marginTop: "0.25rem", padding: "0.35rem" }}
                        onBlur={(e) => {
                          const v = e.target.value.trim() || "Тема";
                          const prev = (q.category_title || "Тема").trim();
                          if (v !== prev) updateJeopardyMeta(q.id, { category_title: v });
                        }}
                      />
                    </label>
                    <label style={{ flex: "0 1 auto" }}>
                      Номинал
                      <input
                        type="number"
                        min={1}
                        defaultValue={q.points ?? 200}
                        key={`jp-${q.id}-${q.points}`}
                        style={{ display: "block", width: "6rem", marginTop: "0.25rem", padding: "0.35rem" }}
                        onBlur={(e) => {
                          const v = parseInt(e.target.value, 10);
                          if (Number.isFinite(v) && v >= 1 && v !== (q.points ?? 200)) {
                            updateJeopardyPoints(q.id, v);
                          }
                        }}
                      />
                    </label>
                  </div>
                </div>
              )}

              {q.type === "hundred_to_one" && (
                <p className="muted" style={{ margin: "0.75rem 0 0.25rem" }}>
                  6 ответов — у каждого своя стоимость (очки). Удаление строк недоступно.
                </p>
              )}

              {q.type === "open_single" && (
                <p className="muted" style={{ margin: "0.75rem 0 0.25rem" }}>
                  Один эталонный ответ для проверки (открытый вопрос).
                </p>
              )}

              {q.type === "mcq" && (
                <p className="muted" style={{ margin: "0.75rem 0 0.25rem" }}>
                  Варианты ответа — отметьте один верный.
                </p>
              )}

              <div className="stack">
                {q.answers.map((a) => (
                  <div key={a.id} className="row" style={{ alignItems: "flex-start", flexWrap: "wrap", gap: "0.35rem" }}>
                    {q.type === "mcq" && (
                      <input
                        type="radio"
                        name={`correct-${q.id}`}
                        checked={a.is_correct}
                        onChange={() => setCorrectAnswer(q.id, a.id, true)}
                        title="Верный ответ"
                      />
                    )}
                    {q.type === "hundred_to_one" && (
                      <input
                        type="number"
                        min={0}
                        defaultValue={a.points ?? 0}
                        key={`pts-${a.id}-${a.points}`}
                        style={{ width: "5rem", padding: "0.35rem" }}
                        title="Стоимость"
                        onBlur={(e) => {
                          const v = parseInt(e.target.value, 10);
                          if (Number.isFinite(v) && v >= 0 && v !== (a.points ?? -1)) {
                            updateAnswerPoints(q.id, a.id, v);
                          }
                        }}
                      />
                    )}
                    <input
                      type="text"
                      defaultValue={a.text}
                      key={`${a.id}-${a.text}`}
                      style={{ flex: 1, minWidth: "12rem", padding: "0.35rem" }}
                      onBlur={(e) => {
                        const next = e.target.value.trim();
                        if (next && next !== a.text) updateAnswerText(q.id, a.id, next);
                      }}
                    />
                    {q.type === "mcq" && (
                      <button
                        type="button"
                        className="icon-btn"
                        onClick={() => removeAnswer(q.id, a.id)}
                        onMouseDown={(e) => e.stopPropagation()}
                        title="Удалить вариант"
                      >
                        −
                      </button>
                    )}
                  </div>
                ))}
                {q.type === "mcq" && (
                  <button
                    type="button"
                    className="icon-btn"
                    onClick={() => addAnswer(q.id)}
                    onMouseDown={(e) => e.stopPropagation()}
                    title="Добавить вариант"
                  >
                    +
                  </button>
                )}
              </div>
            </div>
          ))}
        </>
      )}

      {aiModalOpen && quiz && (
        <div
          className="modal-backdrop"
          role="presentation"
          onClick={() => setAiModalOpen(false)}
        >
          <div
            className="modal-panel card"
            role="dialog"
            aria-modal="true"
            aria-labelledby="ai-modal-title"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="row" style={{ justifyContent: "space-between", alignItems: "flex-start" }}>
              <div>
                <h2 id="ai-modal-title" style={{ marginTop: 0 }}>
                  ИИ: генерация вопросов
                </h2>
                <p className="muted" style={{ marginTop: 0 }}>
                  Квиз: {quiz.title}
                </p>
              </div>
              <button type="button" className="icon-btn" onClick={() => setAiModalOpen(false)} title="Закрыть">
                ✕
              </button>
            </div>
            <p className="muted">
              Промпт; при необходимости файлы (.txt, .pdf, .doc, .docx, .pptx) и/или ссылка на страницу в интернете.
              {normalizeQuizTypeId(quiz.quiz_type) === "jeopardy" && (
                <>
                  {" "}
                  Для «Своя игра» модель получит инструкции про раунды, темы (категории) и номиналы.
                </>
              )}
            </p>
            <div className="stack">
              <textarea
                rows={5}
                value={aiPrompt}
                onChange={(e) => setAiPrompt(e.target.value)}
                placeholder="Например: сгенерируй 10 вопросов по теме …"
                style={{ width: "100%", padding: "0.4rem" }}
              />
              <input
                type="url"
                value={aiSourceUrl}
                onChange={(e) => setAiSourceUrl(e.target.value)}
                placeholder="https://… (необязательно, страница как источник)"
                style={{ width: "100%", padding: "0.4rem" }}
              />
              <input
                type="file"
                accept=".txt,.pdf,.doc,.docx,.pptx,text/plain,application/pdf"
                multiple
                onChange={(e) => setAiFiles(Array.from(e.target.files || []))}
              />
              <div className="row">
                <button
                  type="button"
                  className="icon-btn"
                  onClick={generateWithAI}
                  disabled={aiLoading}
                  title="Сгенерировать"
                >
                  ✨
                </button>
                {aiFiles.length > 0 && <span className="muted">Выбрано файлов: {aiFiles.length}</span>}
                {aiLoading && <span className="muted">Генерация…</span>}
              </div>
              {aiHistory.length > 0 && (
                <div>
                  <strong>История</strong>
                  {aiHistory.map((item) => (
                    <div key={item.id} className="ai-history-item">
                      <div className="muted">{item.timestamp}</div>
                      <div>{item.prompt}</div>
                      <div className="muted">
                        +{item.added} вопр.
                        {item.files.length ? ` | файлы: ${item.files.join(", ")}` : ""}
                        {item.url ? ` | ссылка: ${item.url}` : ""}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
