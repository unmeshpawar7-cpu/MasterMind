// Small lists many screens need (categories, agents), fetched once per page load.
import { api, session } from "./api.js";

let categories = null;
let agents = null;

export async function getCategories() {
  categories = categories || api("/categories");
  try { return await categories; } catch (error) { categories = null; throw error; }
}

export async function getAgents() {
  if (!session.hasRole("clerk")) return [];
  agents = agents || api("/users/assignable");
  try { return await agents; } catch (error) { agents = null; throw error; }
}

export function forgetLookups() {
  categories = null;
  agents = null;
}

window.addEventListener("session-changed", forgetLookups);
