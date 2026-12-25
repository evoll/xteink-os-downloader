import { collectHistory } from "./history.js";

try {
  const result = await collectHistory();
  console.log(JSON.stringify({ event: "history-collection-complete", ...result }));
} catch (error) {
  console.error(JSON.stringify({ event: "history-collection-failed", error: error?.message || "collector failed" }));
  process.exitCode = 1;
}
