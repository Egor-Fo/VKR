import { apiClient } from "./client.js";

function apiBase() {
  return apiClient.defaults.baseURL ?? "";
}

export async function createQuestion(quizId, payload) {
  const { data } = await apiClient.post(`/quizzes/${quizId}/questions`, payload);
  return data;
}

export async function updateQuestion(quizId, questionId, payload) {
  const { data } = await apiClient.patch(`/quizzes/${quizId}/questions/${questionId}`, payload);
  return data;
}

export async function deleteQuestion(quizId, questionId) {
  await apiClient.delete(`/quizzes/${quizId}/questions/${questionId}`);
}

export async function uploadQuestionImage(quizId, questionId, file) {
  const token = localStorage.getItem("quiz_editor_access_token");
  const url = `${apiBase()}/quizzes/${quizId}/questions/${questionId}/image`;
  const form = new FormData();
  form.append("file", file);
  const headers = {};
  if (token) headers.Authorization = `Bearer ${token}`;
  const res = await fetch(url, { method: "POST", headers, body: form });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const detail = data?.detail;
    const text = Array.isArray(detail)
      ? detail.map((m) => m.msg || m).join("; ")
      : typeof detail === "string"
        ? detail
        : res.statusText;
    throw new Error(text || "Upload failed");
  }
  return data;
}

export async function clearQuestionImage(quizId, questionId) {
  const { data } = await apiClient.delete(`/quizzes/${quizId}/questions/${questionId}/image`);
  return data;
}
