import { apiClient } from "./client.js";

/** @param {number} quizId */
export async function createPlayRoom(quizId) {
  const { data } = await apiClient.post("/play/rooms", { quiz_id: quizId });
  return data;
}
