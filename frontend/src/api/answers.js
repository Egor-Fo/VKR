import { apiClient } from "./client.js";

export async function createAnswer(quizId, questionId, payload) {
  const { data } = await apiClient.post(`/quizzes/${quizId}/questions/${questionId}/answers`, payload);
  return data;
}

export async function updateAnswer(quizId, questionId, answerId, payload) {
  const { data } = await apiClient.patch(
    `/quizzes/${quizId}/questions/${questionId}/answers/${answerId}`,
    payload,
  );
  return data;
}

export async function deleteAnswer(quizId, questionId, answerId) {
  await apiClient.delete(`/quizzes/${quizId}/questions/${questionId}/answers/${answerId}`);
}
