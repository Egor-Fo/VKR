import { apiClient } from "./client.js";

export async function listQuizzes() {
  const { data } = await apiClient.get("/quizzes");
  return data;
}

export async function createQuiz(payload) {
  const { data } = await apiClient.post("/quizzes", payload);
  return data;
}

export async function getQuiz(quizId) {
  const { data } = await apiClient.get(`/quizzes/${quizId}`);
  return data;
}

export async function updateQuiz(quizId, payload) {
  const { data } = await apiClient.patch(`/quizzes/${quizId}`, payload);
  return data;
}

export async function deleteQuiz(quizId) {
  await apiClient.delete(`/quizzes/${quizId}`);
}

export async function updateQuizStructure(quizId, structure) {
  const { data } = await apiClient.put(`/quizzes/${quizId}/structure`, { structure });
  return data;
}

export async function aiGenerateQuestions(quizId, prompt, files = [], sourceUrl = "") {
  const formData = new FormData();
  formData.append("prompt", prompt);
  const u = (sourceUrl || "").trim();
  if (u) {
    formData.append("source_url", u);
  }
  for (const file of files) {
    formData.append("files", file);
  }
  const { data } = await apiClient.post(`/quizzes/${quizId}/ai-generate`, formData, {
    headers: { "Content-Type": "multipart/form-data" },
  });
  return data;
}
