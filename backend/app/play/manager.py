"""In-memory play rooms (single process; scale-out would need Redis)."""

from __future__ import annotations

import asyncio
import secrets
import string
import time
import uuid
from dataclasses import dataclass, field
from typing import Any

from fastapi import WebSocket

from app.play.constants import QUESTION_TIME_SEC
from app.play.engine import (
    is_answer_correct,
    points_for_correct,
    question_for_clients,
    reveal_question,
)

CODE_ALPHABET = string.ascii_uppercase.replace("O", "").replace("I", "") + "23456789"
CODE_LEN = 6


def _random_code() -> str:
    return "".join(secrets.choice(CODE_ALPHABET) for _ in range(CODE_LEN))


@dataclass
class PlayPlayer:
    id: str
    nickname: str
    score: int = 0
    websocket: WebSocket | None = None


@dataclass
class PlayRoom:
    code: str
    room_id: str
    quiz_id: int
    quiz_title: str
    quiz_type: str
    owner_user_id: int
    questions: list[dict[str, Any]]
    phase: str = "lobby"  # lobby | question | results | finished
    current_index: int = -1
    question_started_at: float | None = None
    players: dict[str, PlayPlayer] = field(default_factory=dict)
    host_websocket: WebSocket | None = None
    answers_this_round: dict[str, dict[str, Any]] = field(default_factory=dict)
    timer_task: asyncio.Task | None = None


class PlayManager:
    _inst: PlayManager | None = None

    def __init__(self) -> None:
        self._rooms: dict[str, PlayRoom] = {}
        self._lock = asyncio.Lock()

    @classmethod
    def get(cls) -> PlayManager:
        if cls._inst is None:
            cls._inst = PlayManager()
        return cls._inst

    def _new_unique_code(self) -> str:
        for _ in range(40):
            c = _random_code()
            if c not in self._rooms:
                return c
        raise RuntimeError("Could not allocate room code")

    async def create_room(
        self,
        *,
        owner_user_id: int,
        quiz_id: int,
        quiz_title: str,
        quiz_type: str,
        questions: list[dict[str, Any]],
    ) -> PlayRoom:
        async with self._lock:
            if not questions:
                raise ValueError("В квизе нет вопросов — комнату создать нельзя.")
            code = self._new_unique_code()
            room = PlayRoom(
                code=code,
                room_id=str(uuid.uuid4()),
                quiz_id=quiz_id,
                quiz_title=quiz_title,
                quiz_type=quiz_type,
                owner_user_id=owner_user_id,
                questions=questions,
            )
            self._rooms[code] = room
            return room

    async def get_room(self, code: str) -> PlayRoom | None:
        async with self._lock:
            return self._rooms.get(code.strip().upper())

    async def _broadcast(self, room: PlayRoom, message: dict[str, Any]) -> None:
        if room.host_websocket:
            try:
                await room.host_websocket.send_json(message)
            except Exception:
                pass
        for p in room.players.values():
            if p.websocket:
                try:
                    await p.websocket.send_json(message)
                except Exception:
                    pass

    def _lobby_payload(self, room: PlayRoom) -> dict[str, Any]:
        return {
            "type": "lobby",
            "code": room.code,
            "quiz_title": room.quiz_title,
            "quiz_type": room.quiz_type,
            "players": [{"id": p.id, "nickname": p.nickname, "score": p.score} for p in room.players.values()],
            "question_count": len(room.questions),
            "phase": room.phase,
        }

    async def attach_host(self, room: PlayRoom, ws: WebSocket, user_id: int) -> None:
        async with self._lock:
            if room.owner_user_id != user_id:
                raise PermissionError("not_owner")
            room.host_websocket = ws
        await ws.send_json({"type": "welcome", "role": "host", **self._lobby_payload(room)})

    async def attach_player(self, room: PlayRoom, ws: WebSocket, nickname: str) -> PlayPlayer:
        nick = (nickname or "").strip()[:40] or "Игрок"
        async with self._lock:
            if room.phase != "lobby":
                raise RuntimeError("game_started")
            pid = str(uuid.uuid4())
            player = PlayPlayer(id=pid, nickname=nick, websocket=ws)
            room.players[pid] = player
        await self._broadcast(room, self._lobby_payload(room))
        await ws.send_json({"type": "welcome", "role": "player", "player_id": pid, **self._lobby_payload(room)})
        return player

    async def detach(self, room: PlayRoom, *, host: bool, player_id: str | None) -> None:
        async with self._lock:
            if host:
                room.host_websocket = None
            elif player_id and player_id in room.players:
                room.players[player_id].websocket = None
        await self._broadcast(room, self._lobby_payload(room))

    async def host_start_game(self, room: PlayRoom) -> None:
        async with self._lock:
            if room.phase != "lobby":
                return
            room.phase = "question"
            room.current_index = 0
            room.answers_this_round = {}
        await self._emit_question(room)

    async def host_next_question(self, room: PlayRoom) -> None:
        """After results: go to next question or finish."""
        should_emit = False
        game_over_payload: dict[str, Any] | None = None
        async with self._lock:
            if room.phase != "results":
                return
            if room.current_index + 1 < len(room.questions):
                room.current_index += 1
                room.phase = "question"
                room.answers_this_round = {}
                if room.timer_task and not room.timer_task.done():
                    room.timer_task.cancel()
                room.timer_task = None
                should_emit = True
            else:
                room.phase = "finished"
                game_over_payload = {"type": "game_over", "players": self._scores_list(room)}
        if game_over_payload:
            await self._broadcast(room, game_over_payload)
        elif should_emit:
            await self._emit_question(room)

    async def _emit_question(self, room: PlayRoom) -> None:
        async with self._lock:
            idx = room.current_index
            q_full = room.questions[idx]
            room.question_started_at = time.monotonic()
            room.answers_this_round = {}
        q_player = question_for_clients(q_full, host=False)
        q_host = question_for_clients(q_full, host=True)
        await self._broadcast(
            room,
            {
                "type": "question",
                "index": idx,
                "total": len(room.questions),
                "time_limit_sec": QUESTION_TIME_SEC,
                "question": q_player,
            },
        )
        if room.host_websocket:
            try:
                await room.host_websocket.send_json(
                    {
                        "type": "question_host",
                        "index": idx,
                        "total": len(room.questions),
                        "time_limit_sec": QUESTION_TIME_SEC,
                        "question": q_host,
                    }
                )
            except Exception:
                pass

        async def deadline() -> None:
            await asyncio.sleep(QUESTION_TIME_SEC)
            await self._resolve_question(room)

        async with self._lock:
            if room.timer_task and not room.timer_task.done():
                room.timer_task.cancel()
            room.timer_task = asyncio.create_task(deadline())

    async def player_answer(self, room: PlayRoom, player_id: str, payload: dict[str, Any]) -> None:
        async with self._lock:
            if room.phase != "question":
                return
            if player_id not in room.players:
                return
            if player_id in room.answers_this_round:
                return
            room.answers_this_round[player_id] = payload

    async def _resolve_question(self, room: PlayRoom) -> None:
        async with self._lock:
            if room.phase != "question":
                return
            idx = room.current_index
            q_full = room.questions[idx]
            started = room.question_started_at or time.monotonic()
            room.phase = "results"
            if room.timer_task and not room.timer_task.done():
                room.timer_task.cancel()
            room.timer_task = None
            now = time.monotonic()
            reveal = reveal_question(q_full)
            round_detail: list[dict[str, Any]] = []
            for pid, player in room.players.items():
                payload = room.answers_this_round.get(pid)
                elapsed = now - started
                if payload is None:
                    round_detail.append(
                        {
                            "player_id": pid,
                            "nickname": player.nickname,
                            "correct": False,
                            "points": 0,
                            "answered": False,
                        }
                    )
                    continue
                ok = is_answer_correct(q_full, payload)
                pts = points_for_correct(elapsed) if ok else 0
                if ok:
                    player.score += pts
                round_detail.append(
                    {
                        "player_id": pid,
                        "nickname": player.nickname,
                        "correct": ok,
                        "points": pts,
                        "answered": True,
                    }
                )
            players_scores = self._scores_list(room)
            out_msg = {
                "type": "question_results",
                "index": idx,
                "total": len(room.questions),
                "reveal": reveal,
                "round": round_detail,
                "players": players_scores,
            }
        await self._broadcast(room, out_msg)

    def _scores_list(self, room: PlayRoom) -> list[dict[str, Any]]:
        rows = [{"id": p.id, "nickname": p.nickname, "score": p.score} for p in room.players.values()]
        rows.sort(key=lambda x: (-x["score"], x["nickname"]))
        return rows

    async def host_force_resolve(self, room: PlayRoom) -> None:
        t: asyncio.Task | None = None
        async with self._lock:
            if room.phase != "question":
                return
            t = room.timer_task
            room.timer_task = None
        if t and not t.done():
            t.cancel()
            try:
                await t
            except asyncio.CancelledError:
                pass
        await self._resolve_question(room)
