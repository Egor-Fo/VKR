import { apiClient } from "./client.js";

export async function getQuizCatalog() {
  const { data } = await apiClient.get("/meta/quiz-catalog");
  return data;
}
