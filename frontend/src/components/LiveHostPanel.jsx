import { useCallback, useEffect, useRef, useState } from "react";
import { absMediaUrl } from "../api/client.js";
import * as playApi from "../api/play.js";

function playUiOrigin() {
  const raw = import.meta.env.VITE_PLAY_UI_ORIGIN;
  if (typeof raw === "string" && raw.trim()) return raw.trim().replace(/\/$/, "");
  if (import.meta.env.DEV) return "http://localhost:5174";
  return `${window.location.protocol}//${window.location.hostname}:8081`;
}

function buildWsUrl(code) {
  const proto = window.location.protocol === "https:" ? "wss" : "ws";
  return `${proto}://${window.location.host}/ws/play/${encodeURIComponent(code)}`;
}

const PHASE_RU = {
  idle: "ожидание",
  connecting: "подключение…",
  lobby: "лобби",
  question: "вопрос",
  results: "итоги",
  finished: "игра окончена",
};

export default function LiveHostPanel({ quizId, quizTitle, questionCount }) {
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState(null);
  const [code, setCode] = useState(null);
  const [phase, setPhase] = useState("idle");
  const [players, setPlayers] = useState([]);
  const [questionMeta, setQuestionMeta] = useState(null);
  const [questionHost, setQuestionHost] = useState(null);
  const [results, setResults] = useState(null);
  const [timeLeft, setTimeLeft] = useState(null);
  const wsRef = useRef(null);
  const questionEndsAtRef = useRef(null);

  const disconnect = useCallback(() => {
    if (wsRef.current) {
      try {
        wsRef.current.close();
      } catch {
        void 0;
      }
      wsRef.current = null;
    }
    questionEndsAtRef.current = null;
    setTimeLeft(null);
  }, []);

  const applyMessage = useCallback((msg) => {
    const t = msg?.type;
    if (t === "welcome" || t === "lobby") {
      setPhase(msg.phase === "lobby" ? "lobby" : msg.phase || "lobby");
      setPlayers(Array.isArray(msg.players) ? msg.players : []);
      setQuestionHost(null);
      setResults(null);
      questionEndsAtRef.current = null;
      setTimeLeft(null);
      return;
    }
    if (t === "question_host") {
      setPhase("question");
      setQuestionMeta({ index: msg.index, total: msg.total, time_limit_sec: msg.time_limit_sec ?? 10 });
      setQuestionHost(msg.question ?? null);
      setResults(null);
      const lim = Number(msg.time_limit_sec ?? 10);
      questionEndsAtRef.current = Date.now() + lim * 1000;
      return;
    }
    if (t === "question") {
      return;
    }
    if (t === "question_results") {
      setPhase("results");
      setQuestionHost(null);
      questionEndsAtRef.current = null;
      setTimeLeft(null);
      setResults(msg);
      setPlayers(Array.isArray(msg.players) ? msg.players : []);
      return;
    }
    if (t === "game_over") {
      setPhase("finished");
      setQuestionHost(null);
      questionEndsAtRef.current = null;
      setTimeLeft(null);
      setResults(null);
      setPlayers(Array.isArray(msg.players) ? msg.players : []);
      return;
    }
    if (t === "error") {
      setErr(typeof msg.detail === "string" ? msg.detail : "Ошибка сервера");
    }
  }, []);

  const connectWs = useCallback(
    (roomCode) => {
      disconnect();
      setErr(null);
      setPhase("connecting");
      const token = localStorage.getItem("quiz_editor_access_token");
      if (!token) {
        setErr("Нет токена — войдите снова.");
        setPhase("idle");
        return;
      }
      const ws = new WebSocket(buildWsUrl(roomCode));
      wsRef.current = ws;
      ws.onopen = () => {
        ws.send(JSON.stringify({ type: "hello", role: "host", token: `Bearer ${token}` }));
      };
      ws.onmessage = (ev) => {
        try {
          applyMessage(JSON.parse(ev.data));
        } catch {
          void 0;
        }
      };
      ws.onerror = () => {
        setErr("WebSocket: ошибка соединения");
      };
      ws.onclose = () => {
        if (wsRef.current === ws) wsRef.current = null;
      };
    },
    [applyMessage, disconnect],
  );

  useEffect(() => {
    if (phase !== "question" || !questionEndsAtRef.current) return;
    const tick = () => {
      const end = questionEndsAtRef.current;
      if (!end) return;
      const left = Math.max(0, (end - Date.now()) / 1000);
      setTimeLeft(left);
    };
    tick();
    const id = window.setInterval(tick, 200);
    return () => window.clearInterval(id);
  }, [phase, questionMeta]);

  useEffect(() => () => disconnect(), [disconnect]);

  async function createRoom() {
    setBusy(true);
    setErr(null);
    try {
      if (!questionCount) {
        setErr("Добавьте хотя бы один вопрос.");
        return;
      }
      const data = await playApi.createPlayRoom(quizId);
      setCode(data.code);
      connectWs(data.code);
    } catch (e) {
      setErr(e.message || "Не удалось создать комнату");
      setPhase("idle");
    } finally {
      setBusy(false);
    }
  }

  function send(msg) {
    if (wsRef.current?.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify(msg));
    }
  }

  const origin = playUiOrigin();
  const playerLink = code ? `${origin}/?code=${encodeURIComponent(code)}` : null;
  const phaseRu = PHASE_RU[phase] ?? phase;

  return (
    <div className="card" style={{ marginBottom: "1rem", border: "1px solid var(--border, #ccc)" }}>
      <h2 style={{ marginTop: 0, fontSize: "1.15rem" }}>Игра</h2>
      <p className="muted" style={{ marginTop: 0 }}>
        Игроки открывают страницу игры, вводят <strong>код комнаты</strong> и имя. Ниже вы создаёте комнату и ведёте раунды.
      </p>
      {err && <p className="err">{err}</p>}
      <div className="row" style={{ flexWrap: "wrap", gap: "0.75rem", alignItems: "center" }}>
        <button type="button" onClick={createRoom} disabled={busy || !questionCount}>
          {code ? "Новая комната" : "Создать комнату"}
        </button>
        {code && (
          <>
            <span>
              Код: <strong style={{ letterSpacing: "0.12em" }}>{code}</strong>
            </span>
            {playerLink && (
              <a href={playerLink} target="_blank" rel="noreferrer">
                Страница для игроков
              </a>
            )}
          </>
        )}
      </div>
      {code && (
        <div style={{ marginTop: "1rem" }}>
          <p className="muted" style={{ margin: "0 0 0.35rem" }}>
            Статус: {phaseRu}
            {timeLeft != null && phase === "question" ? ` · ${timeLeft.toFixed(1)} с` : ""}
          </p>
          <div className="row" style={{ flexWrap: "wrap", gap: "0.5rem" }}>
            <button type="button" onClick={() => send({ type: "start_game" })} disabled={phase !== "lobby"}>
              Начать игру
            </button>
            <button type="button" onClick={() => send({ type: "end_question_now" })} disabled={phase !== "question"}>
              Завершить вопрос сейчас
            </button>
            <button type="button" onClick={() => send({ type: "next_question" })} disabled={phase !== "results"}>
              Следующий вопрос
            </button>
          </div>
          <h3 style={{ fontSize: "1rem", marginBottom: "0.35rem" }}>Игроки и счёт</h3>
          <ul style={{ margin: 0, paddingLeft: "1.2rem" }}>
            {players.length === 0 && <li className="muted">Пока никто не подключился</li>}
            {players.map((p) => (
              <li key={p.id}>
                {p.nickname}: <strong>{p.score}</strong>
              </li>
            ))}
          </ul>
          {questionHost && questionMeta && (
            <div style={{ marginTop: "0.75rem" }}>
              <p className="muted" style={{ margin: "0 0 0.25rem" }}>
                Вопрос {questionMeta.index + 1} / {questionMeta.total} · {quizTitle}
              </p>
              <p style={{ margin: "0.25rem 0" }}>{questionHost.text}</p>
              {questionHost.image_url ? (
                <img
                  src={absMediaUrl(questionHost.image_url)}
                  alt=""
                  style={{
                    marginTop: "0.35rem",
                    maxWidth: "100%",
                    maxHeight: "16rem",
                    objectFit: "contain",
                    borderRadius: "6px",
                    border: "1px solid var(--border, #ccc)",
                  }}
                />
              ) : null}
            </div>
          )}
          {results?.reveal && (
            <p className="muted" style={{ marginTop: "0.75rem" }}>
              Правильные ответы: {(results.reveal.correct_answer_texts || []).join("; ") || "—"}
            </p>
          )}
          {phase === "finished" && <p style={{ marginTop: "0.75rem" }}>Игра завершена.</p>}
        </div>
      )}
    </div>
  );
}
