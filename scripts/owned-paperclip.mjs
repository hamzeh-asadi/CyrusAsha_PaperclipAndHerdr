import { fileURLToPath } from "node:url";
import { createInterface } from "node:readline";

// Use the pinned CLI's native graceful SIGINT handler; never simulate a stop
// until the server has installed that handler (including during cold boot).
let stopped = false;
function stop() {
  if (stopped) return;
  stopped = true;
  const timer = setInterval(() => {
    if (process.listenerCount("SIGINT") > 0) {
      clearInterval(timer);
      process.emit("SIGINT");
    }
  }, 150);
  timer.unref();
}
const pipe = createInterface({ input: process.stdin, terminal: false });
pipe.on("line", line => { if (line === "stop") stop(); });
pipe.once("close", stop);
const cli = new URL("../node_modules/paperclipai/dist/index.js", import.meta.url);
process.argv = [process.execPath, fileURLToPath(cli), ...process.argv.slice(2)];
await import(cli.href);