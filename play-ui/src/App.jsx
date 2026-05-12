import { useCallback, useEffect, useMemo, useRef, useState } from "react";

function buildWsUrl(code) {
  const proto = window.location.protocol === "https:" ? "wss" : "ws";
  return `${proto}://${window.location.host}/ws/play/${encodeURIComponent(code)}`;
}

function readInitialCode() {
  try {
    const q = new URLSearchParams(window.location.search).get("code");
    return (q || "").trim().toUpperCase();
  } catch {
    return "";
  }
}

function playMediaUrl(path) {
  if (!path || typeof path !== "string") return "";
  if (/^https?:\/\//i.test(path)) return path;
  const p = path.startsWith("/") ? path : `/${path}`;
  return `${window.location.origin}${p}`;
}

export default function App() {
  const initialCode = useMemo(readInitialCode, []);
  const [code, setCode] = useState(initialCode);
  const [nickname, setNickname] = useState("");
  const [joined, setJoined] = useState(false);
  const [err, setErr] = useState(null);
  const [phase, setPhase] = useState("idle");
  const [players, setPlayers] = useState([]);
  const [question, setQuestion] = useState(null);
  const [qmeta, setQmeta] = useState(null);
  const [results, setResults] = useState(null);
  const [answered, setAnswered] = useState(false);
  const [timeLeft, setTimeLeft] = useState(null);
  const [openText, setOpenText] = useState("");
  const wsRef = useRef(null);
  const endsAtRef = useRef(null);

  const disconnect = useCallback(() => {
    if (wsRef.current) {
      try {
        wsRef.current.close();
      } catch {
        /* ignore */
      }
      wsRef.current = null;
    }
    endsAtRef.current = null;
    setTimeLeft(null);
  }, []);

  const applyMessage = useCallback((msg) => {
    const t = msg?.type;
    if (t === "welcome" || t === "lobby") {
      setPhase(msg.phase || "lobby");
      setPlayers(Array.isArray(msg.players) ? msg.players : []);
      setQuestion(null);
      setQmeta(null);
      setResults(null);
      setAnswered(false);
      setOpenText("");
      endsAtRef.current = null;
      setTimeLeft(null);
      return;
    }
    if (t === "question") {
      setPhase("question");
      setQuestion(msg.question);
      setQmeta({ index: msg.index, total: msg.total, time_limit_sec: msg.time_limit_sec ?? 10 });
      setResults(null);
      setAnswered(false);
      setOpenText("");
      const lim = Number(msg.time_limit_sec ?? 10);
      endsAtRef.current = Date.now() + lim * 1000;
      return;
    }
    if (t === "question_results") {
      setPhase("results");
      setQuestion(null);
      setQmeta(null);
      endsAtRef.current = null;
      setTimeLeft(null);
      setResults(msg);
      setPlayers(Array.isArray(msg.players) ? msg.players : []);
      return;
    }
    if (t === "game_over") {
      setPhase("finished");
      setQuestion(null);
      setQmeta(null);
      setResults(null);
      setPlayers(Array.isArray(msg.players) ? msg.players : []);
      return;
    }
    if (t === "error") {
      setErr(typeof msg.detail === "string" ? msg.detail : "Ошибка");
    }
  }, []);

  const join = useCallback(() => {
    setErr(null);
    const c = code.trim().toUpperCase();
    const n = nickname.trim();
    if (!c || c.length < 4) {
      setErr("Введите код комнаты (не короче 4 символов)");
      return;
    }
    if (!n) {
      setErr("Введите имя");
      return;
    }
    disconnect();
    setJoined(true);
    const ws = new WebSocket(buildWsUrl(c));
    wsRef.current = ws;
    ws.onopen = () => {
      ws.send(JSON.stringify({ type: "hello", role: "player", nickname: n }));
    };
    ws.onmessage = (ev) => {
      try {
        applyMessage(JSON.parse(ev.data));
      } catch {
        /* ignore */
      }
    };
    ws.onerror = () => setErr("Нет соединения с сервером");
    ws.onclose = () => {
      if (wsRef.current === ws) wsRef.current = null;
    };
  }, [code, nickname, applyMessage, disconnect]);

  useEffect(() => {
    if (phase !== "question" || !endsAtRef.current) return;
    const tick = () => {
      const e = endsAtRef.current;
      if (!e) return;
      setTimeLeft(Math.max(0, (e - Date.now()) / 1000));
    };
    tick();
    const id = window.setInterval(tick, 200);
    return () => window.clearInterval(id);
  }, [phase, qmeta]);

  useEffect(() => () => disconnect(), [disconnect]);

  function sendAnswer(payload) {
    if (answered || phase !== "question") return;
    setAnswered(true);
    wsRef.current?.send(JSON.stringify({ type: "answer", ...payload }));
  }

  function renderQuestionBody() {
    if (!question) return null;
    const qtype = question.type;
    const answers = question.answers || [];

    if (qtype === "mcq") {
      return (
        <div style={{ marginTop: "0.75rem" }}>
          {answers.map((a) => (
            <button
              key={a.id || a.text}
              type="button"
              className="choice"
              disabled={answered}
              onClick={() => sendAnswer({ answer_id: a.id })}
            >
              {a.text}
            </button>
          ))}
        </div>
      );
    }

    if (qtype === "hundred_to_one") {
      return (
        <div style={{ marginTop: "0.75rem" }}>
          {answers.map((a) => (
            <button
              key={a.id || a.text}
              type="button"
              className="choice"
              disabled={answered}
              onClick={() => sendAnswer({ answer_id: a.id })}
            >
              {a.points != null ? `${a.text} (${a.points})` : a.text}
            </button>
          ))}
        </div>
      );
    }

    if (qtype === "open_single" || qtype === "jeopardy") {
      return (
        <div className="stack" style={{ marginTop: "0.75rem" }}>
          <input
            type="text"
            value={openText}
            onChange={(e) => setOpenText(e.target.value)}
            placeholder="Ваш ответ"
            disabled={answered}
          />
          <button
            type="button"
            className="btn"
            disabled={answered || !openText.trim()}
            onClick={() => sendAnswer({ text: openText.trim() })}
          >
            Отправить
          </button>
        </div>
      );
    }

    return <p className="muted">Неизвестный тип вопроса ({qtype})</p>;
  }

  if (!joined) {
    return (
      <div className="page">
        <div className="card">
          <h1>Введите код</h1>
          <p className="muted">Код сообщает ведущий. Введите код комнаты и своё имя, затем нажмите «Войти в игру».</p>
          {err && <p className="err">{err}</p>}
          <div className="stack">
            <label>
              Код комнаты
              <input type="text" value={code} onChange={(e) => setCode(e.target.value.toUpperCase())} autoComplete="off" />
            </label>
            <label>
              Ваше имя
              <input type="text" value={nickname} onChange={(e) => setNickname(e.target.value)} autoComplete="nickname" />
            </label>
            <button type="button" className="btn" onClick={join}>
              Войти в игру
            </button>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="page">
      <div className="card">
        {err && <p className="err">{err}</p>}
        {phase === "lobby" && (
          <>
            <h1>Лобби</h1>
            <p className="muted">Ожидаем начала игры…</p>
            <p>
              Код: <strong style={{ letterSpacing: "0.1em" }}>{code}</strong>
            </p>
          </>
        )}
        {phase === "question" && question && (
          <>
            <p className="muted" style={{ margin: 0 }}>
              Вопрос {(qmeta?.index ?? 0) + 1} / {qmeta?.total ?? "?"}
              {timeLeft != null && (
                <>
                  {" "}
                  · <span className="timer">{timeLeft.toFixed(1)}</span> с
                </>
              )}
            </p>
            <h1 style={{ fontSize: "1.25rem", marginTop: "0.35rem" }}>{question.text}</h1>
            {question.image_url ? (
              <img
                src={playMediaUrl(question.image_url)}
                alt=""
                style={{
                  marginTop: "0.5rem",
                  width: "100%",
                  maxHeight: "40vh",
                  objectFit: "contain",
                  borderRadius: "8px",
                }}
              />
            ) : null}
            {answered && <p className="muted">Ответ отправлен</p>}
            {renderQuestionBody()}
          </>
        )}
        {phase === "results" && results && (
          <>
            <h1>Итог раунда</h1>
            <p className="muted">
              Правильно: {(results.reveal?.correct_answer_texts || []).join("; ") || "—"}
            </p>
            <ul style={{ paddingLeft: "1.2rem", margin: "0.75rem 0 0" }}>
              {(results.round || []).map((r) => (
                <li key={r.player_id}>
                  {r.nickname}: {r.correct ? `+${r.points}` : r.answered ? "неверно" : "нет ответа"}
                </li>
              ))}
            </ul>
          </>
        )}
        {phase === "finished" && (
          <>
            <h1>Игра окончена</h1>
            <ol style={{ paddingLeft: "1.2rem" }}>
              {players.map((p) => (
                <li key={p.id}>
                  {p.nickname}: {p.score}
                </li>
              ))}
            </ol>
          </>
        )}
      </div>
    </div>
  );
}
