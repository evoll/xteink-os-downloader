// Bound the entire request, including response body parsing. An aborted or
// superseded request cannot keep the interface in a busy state indefinitely.
export function withDeadline(operation, parent, milliseconds = 20000) {
  return new Promise((resolve, reject) => {
    const controller = new AbortController();
    let settled = false;
    const finish = (callback, value) => {
      if (settled) return;
      settled = true;
      clearTimeout(timer);
      parent?.removeEventListener("abort", cancel);
      callback(value);
    };
    const cancel = () => {
      controller.abort();
      finish(reject, new DOMException("Operation cancelled", "AbortError"));
    };
    const timer = setTimeout(() => {
      controller.abort();
      const error = new Error("Сервер не ответил вовремя. Повторите проверку.");
      error.name = "TimeoutError";
      finish(reject, error);
    }, milliseconds);
    if (parent?.aborted) { cancel(); return; }
    parent?.addEventListener("abort", cancel, { once: true });
    Promise.resolve().then(() => {
      if (controller.signal.aborted) return;
      return operation(controller.signal);
    }).then(value => finish(resolve, value), error => finish(reject, error));
  });
}
